"""``opus-alpha``: the planner. It decides by simulating what comes next.

Written from the organizers' rules alone, without SpiceBot's strategies; tuned only against the
development opponents, the other Opus bots and copies of itself.

Buying (the auction): a rollout algorithm
  * **A model of the field, fitted by maximum likelihood.** A rival bids a share of its cash that
    grows with the store's quality (less while it still has two slots to fill), with log-normal
    noise, and takes part in a round with some probability; some rivals are selective (little for an
    ordinary store, a lot for a good one, at any stage). The model is fitted online over a grid from
    every closed round, older rounds weighing less, with the cash and open slots every rival had when
    the round opened: the likelihood is that of the best rival bid (a rival winner gives the density
    of its price and every other rival bidding less; a round Alpha won says every rival bid less than
    its price; a round without bids says nobody took part). Alpha's chance of winning is then
    recalibrated by where past prices fell in the model's own distributions.
  * **Rollouts of the rest of the auction.** At the final call (bids there are sealed) Alpha plays
    the rest of the auction many times: the stores still to come in a random order (in a
    ZONE_PARALLEL auction the batch order follows the zone ids and is known), rivals bidding by the
    model, their cash and slots running down, so late stores get cheap or go unsold. Its own later
    bids follow a simple base policy (a store about as good as the best left, at the predicted price
    plus a margin). Each path ends in a score: Alpha's customers under the path's final owners of
    every zone times the profit per customer for the rest of the game, plus what its cash is worth.
  * **One-step improvement.** For every candidate bid ``b`` (quantiles of the model's distribution of
    the best rival bid) the value is ``F(b) x W(b) + (1 - F(b)) x L``: ``F`` the exact chance that
    ``b`` wins, ``W`` the mean rollout after winning at ``b``, ``L`` after losing. Rollouts share
    their random numbers (common random numbers), so the comparison between bids is sharp. Alpha
    bids the best candidate, or nothing if no bid beats losing.

Running the stores: model-predictive control
  * Every tick, for every store, the next twenty ticks are simulated with the game's formulas:
    customers by rating share, demand, fulfilment and price rating changes with their clamps, and
    the rivals' ratings moving with their own price against the zone average (their price is
    inferred from the zone average the store's rating change reveals). The plan price is the one
    with the best profit over the horizon plus the customers it leaves at the end, valued for the
    rest of the game; the price for the next tick is then chosen for the shelf actually there.
  * Supply covers the demand the plan expects, with contracts rolled one tick before their last
    delivery, queued orders cancelled when they wait, and the cash shared across the stores.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from spicebot.core.model import (
    Action,
    CancelContract,
    Observation,
    RoundInfo,
    SetPrice,
    SubmitContract,
    SupplierInfo,
)
from spicebot.rules.formulas import customers_for, demand_fraction
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.sim.opponents.opus.kit import (
    Horizon,
    SalesWatch,
    ZoneRow,
    arriving,
    cost_per_delivery,
    reservation,
    store_zones,
    teams_with_slots,
    willing_units,
    zone_rows,
)
from spicebot.strategy.forecast import peak_profit_per_customer

LIVE_CONTRACT_LIMIT = 256
TOTAL_CONTRACT_LIMIT = 5_000
_SQRT2 = math.sqrt(2.0)


def _ncdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / _SQRT2))


# =========================================================================== the rival model


SHARP = 3.0  # how steeply a selective rival's bid rises with the store's quality


@dataclass(frozen=True, slots=True)
class _Theta:
    """How the field bids. A rival with cash ``c`` takes part with probability ``join`` and bids
    ``min(c, c x min(1, share x u^tilt x hold?))`` times a log-normal factor of spread ``noise``;
    ``hold`` applies while it still has more than one slot to fill. Two kinds of rival: a share
    ``keen`` are selective (their bids rise with quality as u^SHARP: little for an ordinary store,
    a lot for a good one, at any stage); the others' bids shrink as the rivals' slots fill (``fade``,
    ``fill`` = share of the slots still open), since the keenest of them buy first. In a rollout every
    rival is drawn to be of one kind for the whole path, so the selective ones are the rivals left
    when the auction runs down, and the good stores still fetch a price late."""

    share: float
    tilt: float
    hold: float
    join: float
    noise: float
    fade: float
    keen: float = 0.0

    def fraction(self, quality: float, slots: int, fill: float, selective: bool = False) -> float:
        if selective:
            s = self.share * quality**SHARP
        else:
            s = self.share * quality**self.tilt
            if self.fade:
                s *= fill**self.fade
        if slots > 1:
            s *= self.hold
        return min(1.0, s)

    def _one(
        self, y: float, cash: float, slots: int, quality: float, fill: float, selective: bool
    ) -> tuple[float, float]:
        """(chance of a bid below ``y``, density of the log bid at ``y``) for one kind of rival. A
        selective rival looks at every store (for an ordinary one its bid is small)."""
        join = 1.0 if selective else self.join
        if y <= 0:
            return 1.0 - join, 0.0
        if y > cash * 1.0001:
            return 1.0, 0.0
        scale = cash * self.fraction(quality, slots, fill, selective)
        if scale <= 0:
            return 1.0, 0.0
        if y >= 0.995 * cash:  # all in: the bid was capped at its cash
            tail = 1.0 - _ncdf(math.log(0.995 * cash / scale) / self.noise)
            return 1.0 - join * tail, join * tail
        z = math.log(y / scale) / self.noise
        return 1.0 - join + join * _ncdf(z), join * math.exp(-0.5 * z * z) / self.noise

    def both(self, y: float, cash: float, slots: int, quality: float, fill: float) -> tuple[float, float]:
        """(cdf, log-density) of one rival's bid, mixing the two kinds."""
        f, g = self._one(y, cash, slots, quality, fill, False)
        if not self.keen:
            return f, g
        fs, gs = self._one(y, cash, slots, quality, fill, True)
        k = self.keen
        return (1.0 - k) * f + k * fs, (1.0 - k) * g + k * gs

    def cdf(self, y: float, cash: float, slots: int, quality: float, fill: float) -> float:
        """Chance that a rival bids less than ``y`` (or not at all)."""
        if y >= cash:
            return 1.0
        return self.both(y, cash, slots, quality, fill)[0]


SHARES = (0.04, 0.07, 0.12, 0.2, 0.32, 0.5, 0.8, 1.25)
TILTS = (0.0, 1.0, 2.5)
HOLDS = (0.5, 1.0)
JOINS = (0.2, 0.45, 0.75)
NOISES = (0.5, 0.8, 1.2, 1.8, 2.5)
FADES = (0.0, 1.0)
KEENS = (0.0, 0.1, 0.2)
GRID = tuple(
    _Theta(a, b, h, j, s, f, k)
    for a in SHARES
    for b in TILTS
    for h in HOLDS
    for j in JOINS
    for s in NOISES
    for f in FADES
    for k in KEENS
)


@dataclass(frozen=True, slots=True)
class _Record:
    """A closed round as evidence: the store's quality, every rival's (cash, open slots) when the
    round opened, the closing price and the index of the rival that won it (``None``: we won, or
    nobody bid)."""

    quality: float
    rivals: tuple[tuple[float, int], ...]
    price: float
    winner: int | None
    fill: float


def _loglik(theta: _Theta, rec: _Record) -> float:
    """Log-likelihood of a closed round under ``theta``, as evidence about the best rival bid (what a
    bid has to beat): who the winner was is left out, so the fit goes to the distribution of the
    maximum rather than to the behaviour of single rivals."""
    total = 0.0
    hazard = 0.0  # sum over rivals of density / cdf at the price
    won_by_rival = rec.winner is not None and rec.price > 0
    for cash, slots in rec.rivals:
        f, g = theta.both(rec.price, cash, slots, rec.quality, rec.fill)
        total += math.log(max(f, 1e-12))
        if won_by_rival:
            hazard += g / max(f, 1e-12)
    if won_by_rival:
        total += math.log(max(hazard, 1e-12))
    return total


class _Field:
    """Log-likelihood of every grid point, accumulated round by round."""

    def __init__(self, prior_weight: float, fades: Sequence[float] = FADES, memory: float = 1.0) -> None:
        self.memory = memory
        allowed = set(fades)
        self.ll = [
            -prior_weight
            * 0.5
            * (
                math.log(t.share / 0.2) ** 2
                + (t.tilt - 1.0) ** 2 / 1.5
                + ((t.hold - 0.75) / 0.3) ** 2
                + ((t.fade - 0.5) / 1.0) ** 2
                + ((t.keen - 0.1) / 0.15) ** 2
                + ((t.join - 0.45) / 0.3) ** 2
                + (math.log(t.noise / 0.6) / 0.5) ** 2
            )
            if t.fade in allowed
            else -math.inf
            for t in GRID
        ]
        self.rounds = 0
        self._best: _Theta | None = None
        #: Where every price a rival paid fell in the distribution the model gave it beforehand.
        self.pits: list[float] = []

    def add(self, rec: _Record) -> None:
        if not rec.rivals:
            return
        if self.rounds >= 2 and rec.winner is not None and rec.price > 0:
            theta = self.best()
            f = 1.0
            for cash, slots in rec.rivals:
                f *= theta.cdf(rec.price, cash, slots, rec.quality, rec.fill)
            self.pits.append(f)
        # Older rounds count less: the field changes as the auction runs down (the keen bidders
        # buy first), and a fit that follows it predicts the next price far better.
        decay = self.memory
        for i, theta in enumerate(GRID):
            if self.ll[i] != -math.inf:
                self.ll[i] = self.ll[i] * decay + _loglik(theta, rec)
        self.rounds += 1
        self._best = None

    def best(self) -> _Theta:
        if self._best is None:
            self._best = GRID[max(range(len(GRID)), key=self.ll.__getitem__)]
        return self._best

    def calibrated(self, f: float, weight: float) -> float:
        """Recalibration: the share of past prices that fell below the model's ``f`` quantile, shrunk
        towards ``f`` itself by ``weight`` pseudo-observations. Whatever the model gets wrong about
        the field, its chances of winning are then right on average."""
        if not self.pits or weight < 0:
            return f
        below = sum(1 for u in self.pits if u <= f)
        return (below + weight * f) / (len(self.pits) + weight)


# =========================================================================== the rollouts


@dataclass(slots=True)
class _Trajectory:
    """The rest of the auction among the rivals alone, along one path."""

    price: list[int]  # what the rivals' best bid was for the store at each step (0: nobody bid)
    sold: list[bool]  # whether a rival bought it
    expect: list[float]  # the highest bid a rival would place without noise, at each step
    counts: dict[int, int]  # owners per zone at the end (us excluded for stores we buy later)


@dataclass(slots=True)
class _Setup:
    """What every rollout of one decision shares."""

    theta: _Theta
    rivals: list[tuple[float, int]]
    pop: dict[int, int]
    counts: dict[int, int]  # owned stores per zone now
    mine: list[tuple[int, ...]]  # zones of the stores we own
    keys: list[int]  # remaining stores (ids), in the order of the arrays below
    zones: list[tuple[int, ...]]
    quality: list[float]  # static quality, for the rival model
    worth: list[float]  # customers if bought now, for our base policy
    batches: list[list[int]] | None  # ZONE_PARALLEL: indices of the remaining stores by batch
    per_customer: float  # profit per customer and tick over the rest of the game
    mean_customers: float  # for stores whose zones are unknown
    cash0: float  # the cash that keeps the shelves full from the first tick
    liquidity: float  # profit lost per halving of the cash below that
    reserve: float  # cash never spent at the auction
    min_bid: int
    slot_total: float  # the rivals' slots when the auction began
    fill: float  # share of them still open


@dataclass(frozen=True, slots=True)
class _Book:
    """One store's inventory and economics for the price simulation."""

    stock: int  # on the shelf now
    deliveries: tuple[int, ...]  # units the contracts already signed deliver on each tick ahead
    capacity: int
    cost: float  # what a new unit costs
    end_value: float  # what a unit left on the shelf at the horizon is worth
    ticks: int  # horizon
    tail: float  # ticks after the horizon the customers left there are valued for
    peak: float  # profit per customer and tick at the best price
    res: float  # reservation price
    default_rival: float  # rivals' price where it was never observed
    flow: float  # units a tick that new supply can add, given the cash


class OpusAlpha(BaseOpponent):
    name = "opus-alpha"
    description = (
        "Opus planner: fits a model of the field to every closed round, plays out the rest of the "
        "auction in rollouts to pick its sealed bid, and prices by simulating the rating war ahead"
    )

    # --- auction
    prior_ticks = 500  # game length assumed while it is not known
    paths = 120  # rollouts per decision
    prior_weight = 1.0  # strength of the assumed field before any round has closed
    fades = FADES  # allowed shrinking of the field's bids as its slots fill
    memory = 0.85  # weight of a closed round in the fit falls by this factor with every newer round
    calibration = 4.0  # pseudo-rounds of trust in the model's own chances (negative: no recalibration)
    contested = 0.85  # profit per customer in a zone shared with rivals, relative to a zone held alone
    efficiency = 0.75  # share of the ideal profit a store really earns over the game
    markup = 1.15  # base policy: bid this multiple of the predicted price ...
    future_trust = 1.0  # a store the rollout buys later counts at this share of its value
    choosy = 0.85  # ... on a store at least this share as good as the k-th best left
    split = 0.6  # base policy: with two slots open, at most this share of cash on one store
    reserve_share = 0.04  # cash never spent at the auction (share of the starting budget)
    danger_ratio = 2.0  # without a store, always bid once fewer stores than this per storeless team are left
    stock_ticks = 8.0  # ticks of supply the cash should pay for when play starts
    doubling_ticks = 2.0  # below that, the shop grows from its revenue: ticks lost per halving

    # --- shop
    mpc_ticks = 20  # horizon of the price simulation
    tail_cap = 150.0  # ticks after the horizon the customers left there are valued for
    persistence = 0.8  # share of that value that is trusted
    price_steps = 16  # candidate prices on the coarse grid of every search
    min_margin = 0.03  # new supply is never planned below cost plus this margin
    sunk_floor = 0.7  # units already paid for may go as low as this share of the cheapest list price
    cover = 0.08  # supply above the planned demand
    endgame_ticks = 3  # last ticks: no new contracts
    roll_min = 6  # contracts at least this long are cancelled a tick before their last delivery
    flow_ticks = 2.0  # short of cash, new supply is limited to cash / (this x unit cost) a tick
    min_order = 3
    queue_patience = 3
    premium = 1

    def __init__(self, rng) -> None:  # type: ignore[no-untyped-def]
        super().__init__(rng)
        self._field: _Field | None = None
        self._noted: dict[int, tuple[float, tuple[tuple[str, float, int], ...], float]] = {}
        self._learned: set[int] = set()
        self._plans: tuple[object, dict[int, tuple[int | None, float]]] | None = None
        self._parallel = False
        self._batches_cache: list[list[int]] | None = None
        # shop
        self._watch = SalesWatch()
        self._rival_price: dict[int, float] = {}
        self._queued_since: dict[int, int] = {}
        self._submitted = 0
        self._shut: set[int] = set()

    # ================================================================== auction: evidence

    def _model(self) -> _Field:
        if self._field is None:
            self._field = _Field(self.prior_weight, self.fades, self.memory)
        return self._field

    @staticmethod
    def _zone_sizes(obs: Observation) -> dict[int, float]:
        """Stores per zone: the published count, or a fair guess while the map hides membership."""
        complete = [len(z.store_ids) for z in obs.zones.values() if z.complete]
        if complete:
            typical = sum(complete) / len(complete)
        else:
            typical = 1.21 * len(obs.stores) / max(1, len(obs.zones))
        return {
            z.id: float(len(z.store_ids)) if z.complete else max(float(len(z.store_ids)), typical, 1.0)
            for z in obs.zones.values()
        }

    def _static_quality(self, obs: Observation) -> tuple[dict[int, float], float]:
        """Customers a store's zones offer per store in them, for every store whose zones are known,
        and their mean (a store of unknown zones counts as average)."""
        sizes = self._zone_sizes(obs)
        out: dict[int, float] = {}
        for sid, s in obs.stores.items():
            if s.zone_ids is None:
                continue
            out[sid] = sum(obs.zones[z].population / sizes.get(z, 1.0) for z in s.zone_ids if z in obs.zones)
        mean = sum(out.values()) / len(out) if out else 1.0
        return out, max(mean, 1e-9)

    def _quality_of(self, obs: Observation, sid: int | None, names: Sequence[str]) -> float:
        raw, mean = self._static_quality(obs)
        if sid is not None and sid in raw:
            return raw[sid] / mean
        zones = store_zones(obs, sid, names)
        if not zones:
            return 1.0
        sizes = self._zone_sizes(obs)
        return sum(obs.zones[z].population / sizes.get(z, 1.0) for z in zones) / mean

    def _note(self, obs: Observation, rnd: RoundInfo) -> None:
        if rnd.store_id is None or rnd.store_id in self._noted:
            return
        rivals = tuple(
            (team, float(cash), slots)
            for team, slots, cash in teams_with_slots(obs)
            if obs.auction is not None and cash >= obs.auction.min_bid
        )
        self._noted[rnd.store_id] = (
            self._quality_of(obs, rnd.store_id, rnd.zone_names),
            rivals,
            self._fill(obs),
        )

    @staticmethod
    def _slot_total(obs: Observation) -> float:
        return float(max(1, (obs.team_count - 1) * (obs.auction.max_stores_per_team if obs.auction else 1)))

    def _fill(self, obs: Observation) -> float:
        """Share of the rivals' slots still open."""
        return min(1.0, sum(k for _, k, _ in teams_with_slots(obs)) / self._slot_total(obs))

    def _learn(self, obs: Observation) -> None:
        for sid, price in obs.closing_prices.items():
            if sid in self._learned or sid not in self._noted:
                continue
            self._learned.add(sid)
            quality, rivals, fill = self._noted[sid]
            owner = obs.stores[sid].owner if sid in obs.stores else None
            winner: int | None = None
            if owner is not None and owner != obs.me:
                winner = next((i for i, r in enumerate(rivals) if r[0] == owner), None)
                if winner is None or rivals[winner][1] < price:
                    continue  # a fallback or a rival we did not see: no clean evidence
            elif owner is None and price > 0:
                continue  # the bidders could not pay: nothing clean to learn
            self._model().add(
                _Record(quality, tuple((c, k) for _, c, k in rivals), float(price), winner, fill)
            )

    # ================================================================== auction: decisions

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if obs.auction is None:
            return None
        if len(obs.open_rounds) > 1:
            self._parallel = True
        self._learn(obs)
        self._note(obs, rnd)
        if not final or self.slots_left(obs) <= 0 or rnd.leader == obs.me:
            return None
        plans = self._decisions(obs)
        best = max(
            (r for r in obs.open_rounds if r.leader != obs.me and plans.get(r.round_id, (None, 0.0))[0]),
            key=lambda r: plans[r.round_id][1],
            default=None,
        )
        if best is None or best.round_id != rnd.round_id:
            return None
        amount = plans[rnd.round_id][0]
        return None if amount is None else self.legal_bid(obs, rnd, amount)

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        self._learn(obs)
        out: list[Action] = []
        for sid in obs.my_store_ids:
            own = obs.own.get(sid)
            if own is not None and own.stock <= 0:
                out += self.set_price(obs, sid, self.closed(obs))
        return out

    def _decisions(self, obs: Observation) -> dict[int, tuple[int | None, float]]:
        key = (
            obs.rounds_closed,
            obs.balance,
            tuple((r.round_id, r.high_bid, r.leader) for r in obs.open_rounds),
        )
        if self._plans is not None and self._plans[0] == key:
            return self._plans[1]
        setup = self._setup(obs)
        out: dict[int, tuple[int | None, float]] = {}
        for rnd in obs.open_rounds:
            if rnd.leader == obs.me:
                continue
            out[rnd.round_id] = self._decide(obs, setup, rnd)
        self._plans = (key, out)
        return out

    def _parallel_batches(self, obs: Observation) -> list[list[int]] | None:
        """The server's ZONE_PARALLEL batches (GameService.calculateBatches), when the map is known."""
        if self._batches_cache is not None:
            return self._batches_cache
        if not obs.zones or not all(z.complete for z in obs.zones.values()):
            return None
        assigned: set[int] = set()
        batches: list[list[int]] = []
        for zone in sorted(obs.zones.values(), key=lambda z: z.id):
            batch = [sid for sid in zone.store_ids if sid in obs.stores and sid not in assigned]
            assigned.update(batch)
            if batch:
                batches.append(batch)
        leftover = [sid for sid in sorted(obs.stores) if sid not in assigned]
        if leftover:
            batches.append(leftover)
        changed = True
        while changed and len(batches) > 1:
            changed = False
            for i, batch in enumerate(batches):
                if len(batch) == 1:
                    target = i + 1 if i + 1 < len(batches) else i - 1
                    batches[target].extend(batch)
                    del batches[i]
                    changed = True
                    break
        self._batches_cache = batches
        return batches

    def _setup(self, obs: Observation) -> _Setup:
        rules = obs.auction
        assert rules is not None
        theta = self._model().best()
        rivals = [(float(cash), slots) for _, slots, cash in teams_with_slots(obs) if cash >= rules.min_bid]
        pop = {z.id: z.population for z in obs.zones.values()}
        counts: dict[int, int] = {}
        for s in obs.stores.values():
            if s.owner is not None and s.zone_ids:
                for z in s.zone_ids:
                    counts[z] = counts.get(z, 0) + 1
        mine = [tuple(store_zones(obs, sid)) for sid in obs.my_store_ids]
        open_ids = {r.store_id for r in obs.open_rounds if r.store_id is not None}
        raw, mean = self._static_quality(obs)
        keys, zones, quality, worth = [], [], [], []
        for sid, s in sorted(obs.stores.items()):
            if sid in obs.auctioned_store_ids or s.owner is not None:
                continue
            zs = tuple(sorted(s.zone_ids)) if s.zone_ids is not None else ()
            keys.append(sid)
            zones.append(zs)
            quality.append(raw[sid] / mean if sid in raw else 1.0)
            worth.append(sum(pop.get(z, 0) / (counts.get(z, 0) + 1.0) for z in zs))
        known = [w for w, zs in zip(worth, zones, strict=True) if zs]
        mean_customers = sum(known) / len(known) if known else 100.0
        worth = [w if zs else mean_customers for w, zs in zip(worth, zones, strict=True)]
        # Stores of the open rounds go first in every path; then, in a parallel auction, the
        # batches in their known order.
        batches: list[list[int]] | None = None
        index = {sid: i for i, sid in enumerate(keys)}
        if self._parallel:
            full = self._parallel_batches(obs)
            if full is not None:
                batches = [[index[sid] for sid in open_ids if sid in index]]
                for batch in full:
                    rest = [index[sid] for sid in batch if sid in index and sid not in open_ids]
                    if rest:
                        batches.append(rest)
        cost = self.cheapest_price(obs) * 1.05
        per_customer = peak_profit_per_customer(obs.params, obs.wholesale_mean, cost)
        ticks = Horizon.of(obs, self.prior_ticks).remaining(obs.tick)
        res = reservation(obs)
        typical = 2.0 * mean_customers
        units = (
            typical * obs.params.demand_per_customer * max(0.0, (res - cost) / (2.0 * res))
            if res > 0
            else 0.0
        )
        return _Setup(
            theta=theta,
            rivals=rivals,
            pop=pop,
            counts=counts,
            mine=mine,
            keys=keys,
            zones=zones,
            quality=quality,
            worth=worth,
            batches=batches,
            per_customer=per_customer * ticks * self.efficiency,
            mean_customers=mean_customers,
            cash0=max(1.0, self.stock_ticks * units * cost),
            liquidity=self.doubling_ticks * typical * per_customer,
            reserve=self.reserve_share * rules.starting_balance,
            min_bid=rules.min_bid,
            slot_total=self._slot_total(obs),
            fill=self._fill(obs),
        )

    # ------------------------------------------------------------------ one round

    def _max_cdf(self, setup: _Setup, y: float, quality: float) -> float:
        out = 1.0
        for cash, slots in setup.rivals:
            out *= setup.theta.cdf(y, cash, slots, quality, setup.fill)
            if out <= 0.0:
                return 0.0
        return out

    def _decide(self, obs: Observation, setup: _Setup, rnd: RoundInfo) -> tuple[int | None, float]:
        """(bid, gain over not bidding) for one open round."""
        sid = rnd.store_id
        quality = self._quality_of(obs, sid, rnd.zone_names)
        zs = tuple(store_zones(obs, sid, rnd.zone_names))
        index = setup.keys.index(sid) if sid in setup.keys else None
        high = float(rnd.high_bid) if rnd.leader not in (None, obs.me) else 0.0
        floor_f = self._max_cdf(setup, high, quality) if high > 0 else 0.0

        field = self._model()
        if high > 0:
            floor_f = field.calibrated(floor_f, self.calibration)

        def win_chance(b: float) -> float:
            if b <= high:
                return 0.0
            f = field.calibrated(self._max_cdf(setup, b, quality), self.calibration)
            if high <= 0:
                return f
            if floor_f >= 1.0 - 1e-6:  # the model did not expect that bid: a spread around it
                return _ncdf(math.log(b / high) / 0.3)
            return max(0.0, (f - floor_f) / (1.0 - floor_f))

        cash = float(obs.balance)
        spendable = cash - setup.reserve
        top = max((c for c, _ in setup.rivals), default=0.0)
        candidates: set[int] = set()
        lo, hi = max(high, 1.0), max(top, high + 1.0)
        for q in (0.05, 0.15, 0.3, 0.45, 0.6, 0.72, 0.82, 0.9, 0.95, 0.98, 0.995):
            a, b = lo, hi
            if win_chance(b) < q:
                y = b
            else:
                for _ in range(28):
                    mid = math.sqrt(a * b)
                    if win_chance(mid) >= q:
                        b = mid
                    else:
                        a = mid
                y = b
            candidates.add(int(y) + 1)
        candidates.add(int(spendable))
        bids = sorted(b for b in candidates if setup.min_bid <= b <= spendable and b > high)
        if not bids:
            return None, 0.0
        slots = self.slots_left(obs)
        others = [i for i in range(len(setup.keys)) if i != index]
        win_total = [0.0] * len(bids)
        lose_total = 0.0
        rng = self.rng
        theta = setup.theta
        for _ in range(self.paths):
            order = self._path_order(setup, others)
            nr = len(setup.rivals)
            kinds = [rng.random() < theta.keen for _ in range(nr)]  # selective rivals in this path
            draws = [self._draw(rng, theta, nr) for _ in order]
            here = self._draw(rng, theta, nr)
            # The store on offer, among the rivals alone.
            best, who = 0.0, -1
            for r, (c, k) in enumerate(setup.rivals):
                m = here[r]
                if m < 0.0:
                    if not kinds[r]:
                        continue
                    m = -m
                bid = min(c, c * theta.fraction(quality, k, setup.fill, kinds[r]) * m)
                if bid > best:
                    best, who = bid, r
            rivals_lost = list(setup.rivals)
            sold_here = who >= 0 and best >= setup.min_bid
            if sold_here:
                c, k = rivals_lost[who]
                rivals_lost[who] = (c - int(best), k - 1)
            won = self._rivals_play(setup, setup.rivals, kinds, order, draws, dict(setup.counts), zs)
            lose_counts = dict(setup.counts)
            if sold_here:
                for z in zs:
                    lose_counts[z] = lose_counts.get(z, 0) + 1
            lose_traj = self._rivals_play(setup, rivals_lost, kinds, order, draws, lose_counts, ())
            lose_total += self._continue(setup, order, lose_traj, cash, slots, setup.mine)
            mine_won = [*setup.mine, zs]
            for i, b in enumerate(bids):
                win_total[i] += self._continue(setup, order, won, cash - b, slots - 1, mine_won)
        n = float(self.paths)
        lose = lose_total / n
        # Without a store while few are left, the rollouts' hope of a late bargain is not trusted:
        # some bid is placed (several patient bidders like this one would otherwise all wait).
        best_value, best_bid = (-math.inf, None) if self._danger(obs) else (lose, None)
        for b, w in zip(bids, win_total, strict=True):
            p = win_chance(b)
            value = p * (w / n) + (1.0 - p) * lose
            if value > best_value:
                best_value, best_bid = value, b
        return best_bid, best_value - lose

    def _danger(self, obs: Observation) -> bool:
        if obs.my_store_ids or obs.auction is None:
            return False
        left = sum(1 for sid in obs.stores if sid not in obs.auctioned_store_ids)
        storeless = sum(
            1 for _, slots, _ in teams_with_slots(obs) if slots == obs.auction.max_stores_per_team
        )
        return left <= self.danger_ratio * (storeless + 1)

    def _path_order(self, setup: _Setup, others: list[int]) -> list[int]:
        if setup.batches is None:
            order = list(others)
            self.rng.shuffle(order)
            return order
        keep = set(others)
        order = []
        for batch in setup.batches:
            part = [i for i in batch if i in keep]
            self.rng.shuffle(part)
            order += part
        seen = set(order)
        rest = [i for i in others if i not in seen]
        self.rng.shuffle(rest)
        return order + rest

    @staticmethod
    def _draw(rng, theta: _Theta, n: int) -> list[float]:  # type: ignore[no-untyped-def]
        """Each rival's bid factor for one store, negative if an ordinary rival would stay out."""
        return [
            (1.0 if rng.random() < theta.join else -1.0) * math.exp(theta.noise * rng.gauss(0.0, 1.0))
            for _ in range(n)
        ]

    def _rivals_play(
        self,
        setup: _Setup,
        rivals: Sequence[tuple[float, int]],
        kinds: list[bool],
        order: list[int],
        draws: list[list[float]],
        counts: dict[int, int],
        extra_zones: tuple[int, ...],
    ) -> _Trajectory:
        """The rest of the auction among the rivals. ``extra_zones``: zones of the store on offer when
        it ends up ours in this trajectory (so it counts among the owners)."""
        theta = setup.theta
        cash = [c for c, _ in rivals]
        slots = [k for _, k in rivals]
        n = len(order)
        price = [0] * n
        sold = [False] * n
        expect = [0.0] * n
        open_total = float(sum(slots))
        for z in extra_zones:
            counts[z] = counts.get(z, 0) + 1
        nr = len(cash)
        open_slots = sum(1 for k in slots if k > 0)
        for t, j in enumerate(order):
            if open_slots == 0:
                break
            q = setup.quality[j]
            fill = min(1.0, open_total / setup.slot_total)
            fractions = (
                (theta.fraction(q, 1, fill), theta.fraction(q, 2, fill)),
                (theta.fraction(q, 1, fill, True), theta.fraction(q, 2, fill, True)),
            )
            row = draws[t]
            best, who, top = 0.0, -1, 0.0
            for r in range(nr):
                k = slots[r]
                if k <= 0:
                    continue
                c = cash[r]
                scale = c * fractions[kinds[r]][k > 1]
                if scale > top:
                    top = scale
                m = row[r]
                if m < 0.0:
                    if not kinds[r]:
                        continue
                    m = -m
                bid = scale * m
                if bid > c:
                    bid = c
                if bid > best:
                    best, who = bid, r
            expect[t] = top
            if who >= 0 and best >= setup.min_bid:
                paid = int(best)
                price[t] = paid
                sold[t] = True
                cash[who] -= paid
                slots[who] -= 1
                open_total -= 1.0
                if slots[who] == 0:
                    open_slots -= 1
                for z in setup.zones[j]:
                    counts[z] = counts.get(z, 0) + 1
        return _Trajectory(price, sold, expect, counts)

    def _continue(
        self,
        setup: _Setup,
        order: list[int],
        traj: _Trajectory,
        cash: float,
        slots: int,
        mine: list[tuple[int, ...]],
    ) -> float:
        """Our base policy over the rest of one path, and the score it ends with."""
        ours = list(mine)
        fixed = len(ours)  # stores already ours in this path; the rest are hopes
        extra: dict[int, int] = {}
        if slots > 0 and order:
            # The k-th best store still to come, from every step on.
            n = len(order)
            best1 = [0.0] * (n + 1)
            best2 = [0.0] * (n + 1)
            for t in range(n - 1, -1, -1):
                w = setup.worth[order[t]]
                b1, b2 = best1[t + 1], best2[t + 1]
                if w > b1:
                    best1[t], best2[t] = w, b1
                else:
                    best1[t], best2[t] = b1, max(b2, w)
            reserve = setup.reserve
            for t, j in enumerate(order):
                if slots <= 0:
                    break
                left = n - t
                desperate = left <= slots + 1
                bar = best1[t] if slots == 1 else best2[t]
                if not desperate and setup.worth[j] < self.choosy * bar:
                    continue
                bid = max(float(setup.min_bid), traj.expect[t] * self.markup + 1.0)
                cap = cash * self.split if slots > 1 else cash - reserve
                if bid > cap:
                    if not desperate:
                        continue
                    bid = cap
                if bid < setup.min_bid or bid <= traj.price[t]:
                    continue
                cash -= bid
                slots -= 1
                ours.append(setup.zones[j])
                if not traj.sold[t]:
                    for z in setup.zones[j]:
                        extra[z] = extra.get(z, 0) + 1
        return self._worth(setup, ours, fixed, traj.counts, extra) + self._cash_value(setup, cash)

    def _worth(
        self,
        setup: _Setup,
        ours: list[tuple[int, ...]],
        fixed: int,
        counts: dict[int, int],
        extra: dict[int, int],
    ) -> float:
        """Value of our stores at the end of a path; a store the path still has to buy for us counts at
        ``future_trust``: the model of the field never sees the rivals that wait for the same bargains."""
        customers = 0.0
        for i, zs in enumerate(ours):
            weight = 1.0 if i < fixed else self.future_trust
            if not zs:
                customers += weight * setup.mean_customers
                continue
            for z in zs:
                owners = counts.get(z, 0) + extra.get(z, 0)
                share = setup.pop.get(z, 0) / max(1, owners)
                customers += weight * (share if owners <= 1 else share * self.contested)
        return customers * setup.per_customer

    @staticmethod
    def _cash_value(setup: _Setup, cash: float) -> float:
        """Cash is score, and short of ``cash0`` the shop starts slowly: it grows from its own revenue,
        doubling every couple of ticks, so each halving below costs a few ticks of profit."""
        if cash >= setup.cash0:
            return cash
        return cash - setup.liquidity * math.log2(setup.cash0 / max(cash, setup.reserve, 1.0))

    # ================================================================== shop

    def _learn_prices(self, obs: Observation) -> None:
        """The rivals' average price in each contested zone, from the zone average our rating change
        revealed and our own sales there."""
        res = reservation(obs)
        floor = 0.5 * self.cheapest_price(obs)
        d = obs.params.demand_per_customer
        for sid, reading in self._watch.read(obs).items():
            rows = zone_rows(obs, sid)
            if rows is None or len(rows) != len(reading.sold_by_zone):
                continue
            for row, mine in zip(rows, reading.sold_by_zone, strict=True):
                avg = reading.zone_average.get(row.zone_id)
                if avg is None or not row.rival_ids:
                    continue
                rival_customers = max(0, row.population - row.customers)
                guess = avg
                for _ in range(6):
                    q_r = rival_customers * d * max(0.0, 1.0 - guess / res)
                    if q_r <= 1e-9:
                        break
                    guess = (avg * (mine + q_r) - mine * reading.price) / q_r
                    guess = min(res, max(floor, guess))
                old = self._rival_price.get(row.zone_id)
                self._rival_price[row.zone_id] = guess if old is None else 0.6 * old + 0.4 * guess

    def _simulate(
        self,
        obs: Observation,
        rows: Sequence[ZoneRow],
        rating: float,
        first: int,
        plan: int,
        book: _Book,
        *,
        fresh: bool,
    ) -> float:
        """Profit of selling at ``first`` next tick and ``plan`` after it, over the horizon, plus what
        the customers and the stock left at its end are worth.

        With ``fresh`` every unit is bought at the unit cost (the price that new supply should be
        planned for). Otherwise the shelf and the deliveries already contracted are used first: they
        are paid for, so selling them costs nothing, and only the shortfall is bought (from the tick
        after next, when a new contract can first deliver)."""
        p = obs.params
        res = book.res
        d = p.demand_per_customer
        k, wm = p.demand_elasticity_k, obs.wholesale_mean
        lo, hi = p.min_rating, p.max_rating
        target, reward, penalty = p.fulfillment_target, p.fulfillment_reward_scale, p.stockout_penalty_scale
        scale = p.rating_delta_scale
        rival_fd = (1.0 - target) * reward if target < 1 else 0.0
        floor_ = math.floor
        rho = rating
        pops = [r.population for r in rows]
        sums = [r.rival_rating for r in rows]
        counts = [len(r.rival_ids) for r in rows]
        rprice = [self._rival_price.get(r.zone_id, book.default_rival) for r in rows]
        zones = range(len(rows))
        stock = 0.0 if fresh else float(book.stock)
        total = 0.0
        for t in range(book.ticks):
            price = first if t == 0 else plan
            frac = demand_fraction(price, k, wm)
            custs, wants = [], []
            for i in zones:
                # customers_for, demand_pool and the willing demand, inlined (the same rounding).
                both = rho + sums[i]
                x = pops[i] * rho / both if both > 0 else None
                c = (
                    (floor_(x) + (1 if x - floor_(x) >= 0.5 else 0))
                    if x is not None
                    else pops[i] // (counts[i] + 1)
                )
                x = c * d
                pool = floor_(x) + (1 if x - floor_(x) >= 0.5 else 0)
                x = pool * frac
                w = floor_(x) + (1 if x - floor_(x) >= 0.5 else 0)
                custs.append(c)
                wants.append(w if w < pool else pool)
            willing = sum(wants)
            shelf = 0.0 if fresh else min(book.capacity, stock + book.deliveries[t])
            if fresh or t > 0:
                bought = min(max(0.0, willing - shelf), book.flow)
                sold = min(float(willing), shelf + bought)
            else:
                bought = 0.0
                sold = min(shelf, float(willing))
            total += sold * price - bought * book.cost
            stock = shelf + bought - sold
            if willing > 0:  # fulfillment_delta, with the integer units the server sells
                done = int(sold) / willing
                change = (done - target) * reward if done >= target else -(target - done) * penalty
            else:
                change = 0.0
            if sold > 0:
                part = sold / willing if willing else 0.0
                for i in zones:
                    if not counts[i]:
                        continue
                    mine = wants[i] * part
                    if mine <= 0:
                        continue
                    pr = rprice[i]
                    theirs = max(0.0, (pops[i] - custs[i]) * d * (1.0 - pr / res))
                    avg = (mine * price + theirs * pr) / (mine + theirs)
                    if avg > 0:
                        change += (mine / sold) * ((avg - price) / avg) * scale
                        step = rival_fd + scale * (avg - pr) / avg
                        sums[i] = min(counts[i] * hi, max(counts[i] * lo, sums[i] + counts[i] * step))
            rho = min(hi, max(lo, rho + change))
        total += stock * book.end_value
        if book.tail > 0:
            end = 0.0
            for i in zones:
                end += customers_for(pops[i], rho, rho + sums[i], counts[i] + 1)
            total += book.tail * end * book.peak
        return total

    def _search(self, score, lo: int, hi: int) -> int:  # type: ignore[no-untyped-def]
        """Best integer price in [lo, hi]: a coarse grid, then every price around the best point."""
        step = max(1, (hi - lo) // self.price_steps)
        values = {pr: score(pr) for pr in range(lo, hi + 1, step)}
        values.setdefault(hi, score(hi))
        best = max(values, key=values.__getitem__)
        for pr in range(max(lo, best - step + 1), min(hi, best + step - 1) + 1):
            if pr not in values:
                values[pr] = score(pr)
        return max(values, key=values.__getitem__)

    def _price(self, obs: Observation, sid: int, rows: Sequence[ZoneRow], book: _Book) -> tuple[int, int]:
        """(price for the next tick, price new supply is planned for) for one store."""
        rating = obs.stores[sid].rating
        lo = max(1, math.ceil(book.cost * (1.0 + self.min_margin)))
        hi = max(lo, math.floor(book.res) - 1)
        supply = self._search(lambda pr: self._simulate(obs, rows, rating, pr, pr, book, fresh=True), lo, hi)
        if min(book.capacity, book.stock + book.deliveries[0]) <= 0:
            return self.closed(obs), supply
        # What is on the shelf or on its way is paid for. Where more of it is coming than the shelf
        # can hold and customers want at the planned price, the surplus would be wasted: then, and
        # only then, it may be sold below the unit cost.
        floor = lo
        wanted = willing_units(rows, supply, obs) * book.ticks
        if book.stock + sum(book.deliveries) > wanted + book.capacity:
            floor = max(1, math.ceil(self.cheapest_price(obs) * self.sunk_floor))
        plan = self._search(
            lambda pr: self._simulate(obs, rows, rating, pr, pr, book, fresh=False), floor, hi
        )
        shelf = min(book.capacity, book.stock + book.deliveries[0])
        if floor == lo and willing_units(rows, plan, obs) <= shelf:
            return plan, supply  # the shelf covers the plan: nothing to decide for the next tick alone
        first = self._search(
            lambda pr: self._simulate(obs, rows, rating, pr, plan, book, fresh=False), floor, max(hi, plan)
        )
        return first, supply

    # ------------------------------------------------------------------ supply

    def _stale(self, obs: Observation) -> list[CancelContract]:
        live = {c.id for c in obs.contracts}
        for cid in [k for k in self._queued_since if k not in live]:
            del self._queued_since[cid]
        out = []
        for c in obs.contracts:
            if c.active:
                self._queued_since.pop(c.id, None)
                continue
            since = self._queued_since.setdefault(c.id, obs.tick)
            if obs.tick - since >= self.queue_patience or c.end_tick - obs.tick <= 2:
                out.append(CancelContract(c.id))
        return out

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        if not obs.suppliers or reservation(obs) <= 0:  # nothing to sell: keep every shelf shut
            out: list[Action] = []
            for sid in obs.my_store_ids:
                out += self.set_price(obs, sid, self.closed(obs))
            return out
        self._learn_prices(obs)
        horizon = Horizon.of(obs, self.prior_ticks)
        left = horizon.remaining(obs.tick)
        penalty = obs.params.contract_cancel_penalty_percent
        acts: list[Action] = list(self._stale(obs))
        cancelled = {a.contract_id for a in acts if isinstance(a, CancelContract)}

        def rolls(duration: int) -> bool:
            # A short contract cancelled early gives up a delivery for a small saving: kept.
            return duration >= self.roll_min and cost_per_delivery(
                duration, penalty, cancel_early=True
            ) < cost_per_delivery(duration, penalty, cancel_early=False)

        for c in obs.contracts:
            if c.id not in cancelled and c.active and c.end_tick == obs.tick + 1 and rolls(c.duration):
                acts.append(CancelContract(c.id))
                cancelled.add(c.id)
        retiring = {
            c.id for c in obs.contracts if c.active and c.end_tick == obs.tick + 2 and rolls(c.duration)
        }
        longest = obs.max_contract_duration
        duration = min(longest, horizon.high - obs.tick) if longest is not None else None
        if duration is not None and duration < 2:
            duration = None
        ranked = self.by_price(obs)
        list_price = float(ranked[0].price) if ranked else 0.0
        unit_cost = list_price * (
            cost_per_delivery(duration, penalty, cancel_early=True) if duration else 1.0
        )
        if duration is None or left <= self.endgame_ticks:
            unit_cost = list_price  # what stock left on the shelf is worth at the end
        prices: dict[int, int] = {}
        plans: dict[int, tuple[list[ZoneRow], int, int]] = {}
        coming: dict[int, int] = {}
        # The cash is shared between the stores by their demand at a middle price.
        middle = round((reservation(obs) + list_price) / 2.0)
        demand = {}
        for sid in obs.my_store_ids:
            rows = zone_rows(obs, sid)
            demand[sid] = max(1, willing_units(rows, middle, obs)) if rows else 1
        all_demand = sum(demand.values()) or 1
        for sid in obs.my_store_ids:
            own = obs.own.get(sid)
            rows = zone_rows(obs, sid)
            if own is None or rows is None:
                if sid not in self._shut and (own is None or own.price != self.closed(obs)):
                    acts.append(SetPrice(sid, self.closed(obs)))
                self._shut.add(sid)
                continue
            self._shut.discard(sid)
            coming[sid] = arriving(obs, sid, 1, cancelled)
            shelf = min(own.capacity, own.stock + coming[sid])
            ticks = max(1, min(self.mpc_ticks, int(left)))
            book = _Book(
                stock=own.stock,
                deliveries=tuple(arriving(obs, sid, t + 1, cancelled) for t in range(ticks)),
                capacity=own.capacity,
                cost=unit_cost,
                end_value=unit_cost if left > ticks + self.endgame_ticks else float(self.cheapest_price(obs)),
                ticks=ticks,
                tail=max(0.0, min(left - ticks, self.tail_cap)) * self.persistence,
                peak=peak_profit_per_customer(obs.params, obs.wholesale_mean, unit_cost),
                res=reservation(obs),
                default_rival=(reservation(obs) + unit_cost) / 2.0,
                flow=max(0.0, obs.balance)
                * demand[sid]
                / all_demand
                / max(1e-9, self.flow_ticks * list_price),
            )
            first, plan = self._price(obs, sid, rows, book)
            prices[sid] = first
            plans[sid] = (rows, shelf, plan)
            acts += self.set_price(obs, sid, first)
        wants: list[tuple[int, int]] = []
        if duration is not None and left > self.endgame_ticks:
            for sid, (rows, shelf, plan) in plans.items():
                own = obs.own[sid]
                expected = willing_units(rows, plan, obs)
                target = math.ceil(expected * (1.0 + self.cover))
                queued = sum(
                    c.qty
                    for c in obs.contracts
                    if c.store_id == sid and not c.active and c.id not in cancelled
                )
                have = arriving(obs, sid, 2, cancelled | retiring) + queued
                left_after = shelf - min(shelf, willing_units(rows, prices[sid], obs))
                need = target - have - max(0, left_after - math.ceil(self.cover * expected))
                need = min(need, own.capacity - left_after - have)
                if need >= max(self.min_order, math.ceil(0.08 * expected)):
                    wants.append((sid, need))
        room = len(obs.contracts) < LIVE_CONTRACT_LIMIT - 8 and self._submitted < TOTAL_CONTRACT_LIMIT * 0.9
        if wants and duration is not None and room:
            acts += self._order(obs, wants, duration, ranked, retiring)
        self._watch.remember(obs, prices, coming)
        return acts

    def _order(
        self,
        obs: Observation,
        wants: list[tuple[int, int]],
        duration: int,
        ranked: Sequence[SupplierInfo],
        retiring: set[int],
    ) -> list[SubmitContract]:
        """Every store's need, the cash shared out first: a shorter contract for everyone (never under
        three ticks if longer ones are allowed) rather than one store left empty."""
        budget = max(0, obs.balance)
        price = float(ranked[0].price) if ranked else 1.0
        total = sum(n for _, n in wants)
        d = duration
        floor = min(duration, 3)
        while d > floor and total * price * d > budget:
            d -= 1
        scale = min(1.0, budget / (total * price * d)) if total else 0.0
        freeing: dict[int, int] = {}
        for c in obs.contracts:
            if c.id in retiring:
                freeing[c.supplier_id] = freeing.get(c.supplier_id, 0) + c.qty
        claimed: dict[int, int] = {}
        out: list[SubmitContract] = []
        for sid, need in wants:
            left = int(need * scale)
            if left < self.min_order:
                continue
            for sup in ranked:
                if left <= 0:
                    break
                mine = freeing.get(sup.id, 0)
                room = sup.free + mine - claimed.get(sup.id, 0)
                chunk = min(left, room)
                if chunk <= 0:
                    continue
                offer = sup.price + (self.premium if mine and sup.free < chunk else 0)
                if chunk * offer * d > budget:
                    chunk = budget // max(1, offer * d)
                if chunk <= 0:
                    continue
                order = SubmitContract(sup.id, sid, chunk, offer, d)
                out.append(order)
                budget -= order.cost
                claimed[sup.id] = claimed.get(sup.id, 0) + chunk
                left -= chunk
        self._submitted += len(out)
        return out
