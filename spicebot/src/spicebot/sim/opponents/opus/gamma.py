"""``opus-gamma``: the game theorist. It assumes its rivals are as rational as itself, computes how such
a field would play, and answers that; what the real field does enters as data.

Written from the organizers' rules alone, without SpiceBot's strategies; tuned only against the
development opponents, the other Opus bots and copies of itself.

Buying (the auction): equilibrium bidding
  * **A policy class.** A bidding policy is four numbers: the share of its cash a team bids on the
    best store still to come, how steeply its bids fall with a store's quality relative to that best,
    the share it keeps back while it has a second slot to fill, and the quality below which it does
    not bid. A team still without a store bids most of its cash on the last few stores.
  * **Mean-field equilibrium by fictitious play.** On the real map and the real state (every team's
    cash and slots, the stores left, their order when it is known), the rest of the auction is
    simulated with every rival drawing its policy from the population's mixture. Every policy of
    the class is then scored as a single deviator on the same simulated auctions (common random
    numbers): its final stores' customers under the final owner counts of their zones, times the
    profit per customer and the ticks left, plus cash (with a liquidity term), and the worst of all
    outcomes is ending without a store. The best reply joins the mixture with weight 1/n, so the
    mixture is the running average of best replies: fictitious play. It is computed before the
    first round from nothing but the rules and the map, and refreshed warm as rounds close.
  * **Cognitive hierarchy and fictitious play with data.** Before any data the field is a cognitive
    hierarchy: mostly level-0 players (any policy of the class), the rest playing the equilibrium.
    Each closed round is then a sample of the field's real play: its closing price and winner have
    a likelihood under every policy of the class, and the belief moves to that evidence as rounds
    accumulate. The log ratios of real closing prices to the simulated predictions are kept too, and
    later simulated prices are moved by them, so the best reply answers the field the theory got
    wrong.
  * **The bid.** At the final call (sealed), on the store on offer: the bid that maximises the
    chance of winning times the outcome with the store plus the chance of losing times the outcome
    without it, each branch continued with whichever of the best replies serves it best (one-step
    deviation principle). Never above what the richest rival could pay; never below a cash floor,
    and cash under what runs both stores at full speed costs profit by the halving. With several
    rounds open (ZONE_PARALLEL) one bid fits in the final slice: the round with the largest gain
    gets it. Hidden zone membership: zones whose store list is incomplete count the unseen stores
    as expected owners.

Running the stores: repeated-game pricing
  * Customers split by rating, not by price, so price affects a rival only through the rating war:
    a cut below the zone's average buys rating that the others lose. Jointly the war is zero-sum,
    and the cooperative price is each store's own most profitable one; alone, each store is tempted
    to undercut (the stage game's best reply values the rating it buys), which is a prisoner's
    dilemma repeated every tick.
  * Cooperation is only worth offering where it can be enforced. Gamma infers each contested zone's
    rival price from its own rating change (the zone's sales-weighted average, with its own sales
    taken out) and calls a rival reciprocating when that price follows its own a couple of ticks
    later. With a reciprocating rival it cooperates: it prices for profit and fulfilment only, and a
    rival found undercutting is answered with the stage game's best reply to its price for a few
    ticks (tit for tat), after which cooperation is offered again (forgiveness). With a rival that
    does not answer there is no shadow of the future, and the stage best reply (which values the
    rating a cut buys) rules. Zones without a rival are priced for profit alone; thin shelves are
    priced so customers do not outnumber the stock; empty shelves are shut.
  * Supply: forecast sales plus a small cover from the cheapest suppliers, with the congestion met
    there as a surcharge; contracts as long as the cash allows (the cash shared out between the
    stores first), rolled one tick before their last delivery, queued orders cancelled when stale.
"""

from __future__ import annotations

import bisect
import math
import random
import statistics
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
from spicebot.rules.formulas import allocate_stock, fulfillment_delta
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.sim.opponents.opus.kit import (
    Horizon,
    SalesWatch,
    ZoneRow,
    arriving,
    cost_per_delivery,
    rating_share_slope,
    reservation,
    rival_cash_ceiling,
    store_zones,
    teams_with_slots,
    willing_per_zone,
    zone_rows,
)
from spicebot.strategy.forecast import peak_profit_per_customer

LIVE_CONTRACT_LIMIT = 256
TOTAL_CONTRACT_LIMIT = 5_000

#: The policy class: (share of cash on the best store left, share kept while two slots are open,
#: lowest relative quality bid on, how steeply bids fall with quality).
SHARES = (0.1, 0.2, 0.35, 0.5, 0.7, 0.9, 1.2)
HOLDS = (0.3, 0.55, 0.8, 1.0)
CUTOFFS = (0.0, 0.6, 0.8)
TILTS = (0.5, 1.0, 2.0)
Policy = tuple[float, float, float, float]
GRID: tuple[Policy, ...] = tuple((s, h, c, k) for s in SHARES for h in HOLDS for c in CUTOFFS for k in TILTS)
_SQRT2 = math.sqrt(2.0)
_LOG_FLOOR = math.log(1e-4)


def _phi(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / _SQRT2))


def policy_bid(policy: Policy, cash: float, slots: int, quality: float, desperate: float) -> float:
    """What a team following ``policy`` bids (before noise). ``desperate`` > 0 is the share of cash a
    team still without a store bids on the last few stores."""
    if desperate > 0.0:
        return cash * desperate
    share, hold, cutoff, tilt = policy
    if quality < cutoff:
        return 0.0
    s = share * quality**tilt * (hold if slots > 1 else 1.0)
    return cash * (s if s < 1.0 else 1.0)


@dataclass(slots=True)
class _Setup:
    """The auction as it stands, in plain lists for the simulations."""

    pop: list[float]  # population per zone index
    rest: list[int]  # stores still to come (indices into zones/appeal), front first
    front: int  # how many of ``rest`` are open right now (auctioned before the others)
    batch: list[int] | None  # batch rank per store index (ZONE_PARALLEL with a known map), else None
    zones: list[tuple[int, ...]]  # zone indices per store index
    appeal: list[float]  # customers on equal terms per store index
    current: int | None  # store index on offer, if a decision is being made
    rivals: list[tuple[float, int, bool]]  # (cash, slots, already holds a store)
    cash: float
    slots: int
    mine: list[tuple[int, ...]]  # zone indices of the stores we hold
    base: list[float]  # owned stores per zone index now (plus expected owners of unseen stores)
    per_customer: float  # profit per customer over the rest of the game
    unknown: float  # customers of a store whose zones are not published
    contested: float
    dnq: float
    working: float  # cash that runs our stores at full speed from the first tick ...
    doubling: float  # ... and the profit lost per halving of the cash below it
    floor: float  # cash never spent at auction


@dataclass(slots=True)
class _Path:
    """One simulated rest of the auction: the store order, the relative quality of each store when it
    comes up, and the rivals' play (best bid, winner and the final owner counts per zone)."""

    seq: list[int]
    rel: list[float]
    bids: list[int]
    winners: list[int]
    counts: list[float]
    raw_top: int = 0  # the first store's best rival bid before calibration


@dataclass(slots=True)
class _Note:
    """The state a round was played in, for the likelihood of its outcome."""

    quality: float
    left: int
    rivals: list[tuple[str, float, int, bool]]


class OpusGamma(BaseOpponent):
    name = "opus-gamma"
    description = (
        "Opus game theorist: equilibrium bidding by fictitious play over simulated auctions, blended "
        "with the field's observed play; cooperative pricing enforced by tit for tat"
    )

    # --- buying
    prior_ticks = 500  # game length assumed while it is unknown (the organizers: about 500)
    fp_start = 16  # fictitious-play iterations before the first bid
    fp_step = 2  # ... and at every later decision
    fp_paths = 16  # simulated auctions per iteration
    bid_paths = 48  # simulated auctions behind the bid on the store on offer
    memory = 0.7  # weight of past iterations in each policy's score
    noise = 0.25  # spread (log) of simulated rivals' bids around their policy
    obs_noise = 0.5  # spread (log) assumed when scoring the field's real bids
    temper = 2.0  # evidence is divided by this (the policy class is only an approximation)
    naive_share = 0.95  # share of the field assumed to play any policy at random (level 0)
    data_weight = 6.0  # rounds of evidence that weigh as much as the equilibrium
    bandwidth = 0.15  # log-price smoothing of the chance of winning
    min_gain = 0.002  # a bid must be worth at least this share of the starting budget
    branch_policies = 24  # policies tried on each branch of the bid (the best replies of the class)
    residual_prior = 3.0  # rounds of residuals that weigh as much as the model's own predictions
    residual_memory = 15  # latest residuals kept
    value_share = 0.9  # share of a store's peak profit counted (ramp-up, rating wars, misjudgement)
    contested_share = 0.85  # profit per customer in a zone with rivals, vs one held alone
    dnq_penalty = 1.0  # ending without a store, in starting budgets
    working_ticks = 12.0  # cash for this many ticks of supply runs the stores at full speed ...
    doubling_ticks = 8.0  # ... below it every halving of the cash costs this many ticks of profit
    floor_share = 0.03  # of the starting budget, never spent at auction (the first contracts)
    unseen_owners = True  # zones with unseen stores count their expected owners
    desperate_left = 3  # a team without a store bids hard on the last this many stores ...
    desperate_share = 0.9  # ... this share of its cash
    # --- running the stores
    cooperate = True  # repeated-game pricing with reciprocating rivals; False: stage best reply always
    reciprocity = 0.3  # a rival whose price follows ours by this share (two ticks on) reciprocates ...
    reciprocity_window = 40  # ... over this many ticks ...
    reciprocity_moves = 16.0  # ... in which our price moved at least this much (sum of squares) ...
    reciprocity_memory = 100  # ... and keeps counting as such for this many ticks
    tolerance = 0.05  # a rival price this far under the cooperative one is a defection
    punish_ticks = 8  # ticks of best replies after a defection (then cooperation is offered again)
    horizon = 250.0  # ticks over which a rating point keeps paying
    persistence = 0.8  # share of that horizon it is worth
    endgame_ticks = 5.0  # last ticks: profit only
    cover = 0.05  # shelf cover kept after a tick's sales
    min_margin = 0.05  # never below cost x (1 + this)
    min_order = 3  # smallest top-up, in units per tick
    congestion_penalty = 2.0  # credits added to a supplier's price after our order waited there
    congestion_memory = 25  # ticks that memory lasts
    queue_patience = 3  # cancel an order still queued after this many ticks
    premium = 1  # over list price when retaking our own capacity at a full supplier

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        n = len(GRID)
        self._eq = [1.0 / n] * n  # the equilibrium mixture (running average of best replies)
        self._fp_n = 0
        self._scores: list[float] | None = None
        self._loglik = [0.0] * n
        self._evidence = 0
        self._notes: dict[int, _Note] = {}
        self._predicted: dict[int, float] = {}  # store -> median predicted best rival bid
        self._residuals: list[float] = []  # log(actual / predicted) closing prices, latest last
        self._learned: set[int] = set()
        self._plan_cache: tuple[object, dict[int, tuple[int | None, float]]] | None = None
        self._batches: dict[int, int] | None = None
        # shop
        self._watch = SalesWatch()
        self._rival_price: dict[int, float] = {}
        self._punish_until: dict[int, int] = {}
        # zone -> tick until which its rival counts as reciprocating; (our price, rival price) per tick
        self._reactive_until: dict[int, int] = {}
        self._history: dict[int, list[tuple[float, float]]] = {}
        self._queued_since: dict[int, int] = {}
        self._congested: dict[int, int] = {}
        self._judged: set[int] = set()
        self._submitted = 0
        self._shut: set[int] = set()

    # ================================================================== the map

    def _typical_zone_size(self, obs: Observation) -> float:
        known = [len(z.store_ids) for z in obs.zones.values() if z.complete]
        return statistics.fmean(known) if known else 1.25 * len(obs.stores) / max(1, len(obs.zones))

    def _appeal(self, obs: Observation, zones: Sequence[int], typical: float) -> float:
        out = 0.0
        for zid in zones:
            z = obs.zones.get(zid)
            if z is not None:
                size = len(z.store_ids) if z.complete else max(typical, len(z.store_ids))
                out += z.population / max(1.0, size)
        return out

    def _batch_ranks(self, obs: Observation) -> dict[int, int] | None:
        """ZONE_PARALLEL auctions a zone's stores at once, zones in id order (each store with its
        lowest zone, single-store batches merged into the next): the order is public."""
        if self._batches is not None:
            return self._batches or None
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
        self._batches = {sid: rank for rank, batch in enumerate(batches) for sid in batch}
        return self._batches

    def _setup(self, obs: Observation, current: RoundInfo | None) -> _Setup:
        rules = obs.auction
        assert rules is not None
        budget = float(rules.starting_balance)
        typical = self._typical_zone_size(obs)
        zone_ids = sorted(obs.zones)
        index = {zid: i for i, zid in enumerate(zone_ids)}
        pop = [float(obs.zones[zid].population) for zid in zone_ids]
        base = [0.0] * len(zone_ids)
        mine: list[tuple[int, ...]] = []
        for sid, s in obs.stores.items():
            if s.owner is None:
                continue
            zs = tuple(index[z] for z in store_zones(obs, sid) if z in index)
            for z in zs:
                base[z] += 1
            if s.owner == obs.me:
                mine.append(zs)
        known = [
            self._appeal(obs, store_zones(obs, sid), typical)
            for sid, s in obs.stores.items()
            if s.zone_ids is not None
        ]
        mean_appeal = statistics.fmean(known) if known else statistics.fmean(pop or [0.0]) / typical
        zones: list[tuple[int, ...]] = []
        appeal: list[float] = []

        def add(store_id: int | None, names: Sequence[str]) -> int:
            zs = store_zones(obs, store_id, names)
            zones.append(tuple(index[z] for z in zs if z in index))
            appeal.append(self._appeal(obs, zs, typical) if zs else mean_appeal)
            return len(zones) - 1

        cur = add(current.store_id, current.zone_names) if current is not None else None
        open_ids = {r.store_id for r in obs.open_rounds}
        front: list[int] = []
        for r in obs.open_rounds:
            if current is not None and r.round_id == current.round_id:
                continue
            front.append(add(r.store_id, r.zone_names))
        later: list[tuple[int, int]] = []  # (store index, store id)
        for sid, s in obs.stores.items():
            if sid in obs.auctioned_store_ids or s.owner is not None or sid in open_ids:
                continue
            later.append((add(sid, ()), sid))
        ranks = self._batch_ranks(obs) if len(obs.open_rounds) > 1 or self._batches else None
        batch: list[int] | None = None
        if ranks is not None:
            batch = [0] * len(zones)
            for k, sid in later:
                batch[k] = ranks.get(sid, 1 << 20)
        rivals = [
            (float(cash), slots, slots < rules.max_stores_per_team)
            for _, slots, cash in teams_with_slots(obs)
            if cash >= max(1, rules.min_bid)
        ]
        if self.unseen_owners and later:
            # Hidden membership: stores not yet seen cannot be placed in their zones, so a zone whose
            # list is incomplete gets its missing stores as expected owners (the share of the stores
            # left that slots can still absorb).
            slots_open = sum(r[1] for r in rivals) + self.slots_left(obs)
            sold = min(1.0, slots_open / max(1.0, float(len(later) + len(front) + (cur is not None))))
            for zid, k in index.items():
                z = obs.zones[zid]
                if not z.complete:
                    base[k] += max(0.0, typical - len(z.store_ids)) * sold
        ticks = Horizon.of(obs, self.prior_ticks).remaining(obs.tick)
        cost = self.cheapest_price(obs) * 1.06
        per_tick = peak_profit_per_customer(obs.params, obs.wholesale_mean, cost)
        per_customer = per_tick * ticks * self.value_share
        return _Setup(
            pop=pop,
            rest=front + [k for k, _ in later],
            front=len(front),
            batch=batch,
            zones=zones,
            appeal=appeal,
            current=cur,
            rivals=rivals,
            cash=float(obs.balance),
            slots=self.slots_left(obs),
            mine=mine,
            base=base,
            per_customer=per_customer,
            unknown=mean_appeal,
            contested=self.contested_share,
            dnq=self.dnq_penalty * budget,
            working=max(
                1.0, 2.0 * mean_appeal * obs.params.demand_per_customer * 0.33 * cost * self.working_ticks
            ),
            doubling=self.doubling_ticks * per_tick * 2.0 * mean_appeal,
            floor=self.floor_share * budget,
        )

    # ================================================================== simulated auctions

    def _sequence(self, st: _Setup, rng: random.Random) -> list[int]:
        front = st.rest[: st.front]
        later = st.rest[st.front :]
        rng.shuffle(front)
        if st.batch is not None:
            keyed = [(st.batch[k], rng.random(), k) for k in later]
            keyed.sort()
            later = [k for _, _, k in keyed]
        else:
            later = list(later)
            rng.shuffle(later)
        return front + later

    def _path(self, st: _Setup, cum: list[float], *, taken: bool) -> tuple[_Path, _Path | None]:
        """One rest of the auction, the store on offer first (if any). With ``taken`` it is also run
        with that store already ours (the rivals' later play differs: nobody paid for it)."""
        rng = self.rng
        seq = self._sequence(st, rng)
        if st.current is not None:
            seq = [st.current, *seq]
        n = len(seq)
        rel = [0.0] * n
        best = 0.0
        for t in range(n - 1, -1, -1):
            a = st.appeal[seq[t]]
            if a > best:
                best = a
            rel[t] = a / best if best > 0 else 0.0
        pols = [GRID[min(len(GRID) - 1, bisect.bisect_left(cum, rng.random()))] for _ in st.rivals]
        sigma = self.noise
        mults = [[rng.lognormvariate(0.0, sigma) for _ in st.rivals] for _ in range(n)]
        lose = self._rivals(st, seq, rel, pols, mults, skip_first=False)
        win = self._rivals(st, seq, rel, pols, mults, skip_first=True) if taken else None
        if self._residuals:
            # The field's real prices against the model's predictions: each simulated price is
            # moved by a residual drawn from the record, with the weight of its size.
            w = len(self._residuals) / (len(self._residuals) + self.residual_prior)
            shifts = [
                math.exp(self._residuals[rng.randrange(len(self._residuals))]) if rng.random() < w else 1.0
                for _ in range(n)
            ]
            for path in (lose, win):
                if path is not None:
                    path.bids = [int((b + 1.0) * f - 1.0) for b, f in zip(path.bids, shifts, strict=True)]
        return lose, win

    def _rivals(
        self,
        st: _Setup,
        seq: list[int],
        rel: list[float],
        pols: list[Policy],
        mults: list[list[float]],
        *,
        skip_first: bool,
    ) -> _Path:
        cash = [r[0] for r in st.rivals]
        slots = [r[1] for r in st.rivals]
        has = [r[2] for r in st.rivals]
        n = len(seq)
        bids = [0] * n
        winners = [-1] * n
        counts = list(st.base)
        desperate_left = self.desperate_left
        desperate_share = self.desperate_share
        rivals = range(len(cash))
        for t in range(n):
            zs = st.zones[seq[t]]
            if skip_first and t == 0:
                for z in zs:
                    counts[z] += 1
                continue
            q = rel[t]
            hard = n - t <= desperate_left
            row = mults[t]
            best, who = 0.0, -1
            for r in rivals:
                c = cash[r]
                if slots[r] <= 0 or c < 1.0:
                    continue
                if hard and not has[r]:
                    b = c * desperate_share
                else:
                    share, hold, cutoff, tilt = pols[r]
                    if q < cutoff:
                        continue
                    s = share * q**tilt * (hold if slots[r] > 1 else 1.0)
                    b = c * (s if s < 1.0 else 1.0)
                b *= row[r]
                if b > c:
                    b = c
                if b > best:
                    best, who = b, r
            if who >= 0 and best >= 1.0:
                amount = int(best)
                cash[who] -= amount
                slots[who] -= 1
                has[who] = True
                bids[t] = amount
                winners[t] = who
                for z in zs:
                    counts[z] += 1
        return _Path(seq, rel, bids, winners, counts, bids[0] if bids else 0)

    def _play(
        self,
        st: _Setup,
        path: _Path,
        policy: Policy,
        cash: float,
        slots: int,
        has: bool,
        start: int,
        held: Sequence[int] = (),
    ) -> float:
        """Our outcome on ``path`` following ``policy`` from position ``start`` on, ``held`` being
        positions of the path already ours."""
        bids = path.bids
        rel = path.rel
        n = len(path.seq)
        share, hold, cutoff, tilt = policy
        bought: list[int] = []
        for t in range(start, n):
            if slots <= 0:
                break
            if not has and n - t <= self.desperate_left:
                b = cash * self.desperate_share
            else:
                q = rel[t]
                if q < cutoff:
                    continue
                s = share * q**tilt * (hold if slots > 1 else 1.0)
                b = cash * (s if s < 1.0 else 1.0)
            if b > cash - st.floor:
                b = cash - st.floor
            if b >= 1.0 and int(b) > bids[t]:
                cash -= int(b)
                slots -= 1
                has = True
                bought.append(t)
        return self._outcome(st, path, cash, held, bought)

    def _outcome(
        self, st: _Setup, path: _Path, cash: float, held: Sequence[int], bought: Sequence[int]
    ) -> float:
        """Profit-weighted customers of our final stores, plus cash. ``held`` positions are already
        counted in the path's owner counts; ``bought`` ones add an owner where no rival bought."""
        counts = path.counts
        extra: dict[int, int] = {}
        stores = list(st.mine)
        for t in held:
            stores.append(st.zones[path.seq[t]])
        for t in bought:
            zs = st.zones[path.seq[t]]
            stores.append(zs)
            if path.winners[t] < 0:
                for z in zs:
                    extra[z] = extra.get(z, 0) + 1
        customers = 0.0
        pop = st.pop
        for zs in stores:
            if not zs:
                customers += st.unknown * st.contested
                continue
            for z in zs:
                n = counts[z] + extra.get(z, 0)
                if n <= 1:
                    customers += pop[z]
                else:
                    customers += pop[z] / n * st.contested
        value = customers * st.per_customer + cash
        if cash < st.working:  # a thin wallet grows the business by doublings: each one costs ticks
            value -= st.doubling * math.log2(st.working / max(cash, st.working / 1024.0))
        if not stores:
            value -= st.dnq
        return value

    # ================================================================== fictitious play

    def _belief(self) -> list[float]:
        """The field as a cognitive hierarchy (a share of naive players, any policy of the class
        equally likely, the rest playing the equilibrium mixture), blended with the evidence of the
        field's real play."""
        n = len(GRID)
        nu = self.naive_share
        prior = [(1.0 - nu) * e + nu / n for e in self._eq]
        if self._evidence == 0:
            return prior
        top = max(self._loglik)
        raw = [math.exp((ll - top) / self.temper) for ll in self._loglik]
        total = sum(raw)
        w = self._evidence / (self._evidence + self.data_weight)
        return [(1.0 - w) * e + w * r / total for e, r in zip(prior, raw, strict=True)]

    def _fictitious_play(self, st: _Setup, iterations: int) -> Policy:
        if self._scores is None:
            self._scores = [0.0] * len(GRID)
        for _ in range(iterations):
            belief = self._belief()
            cum = list(_cumulative(belief))
            paths = [self._path(st, cum, taken=False)[0] for _ in range(self.fp_paths)]
            has = bool(st.mine)
            first = self._fp_n == 0
            best_k, best_v = 0, -math.inf
            for k, pol in enumerate(GRID):
                v = 0.0
                for p in paths:
                    v += self._play(st, p, pol, st.cash, st.slots, has, 0)
                v /= len(paths)
                score = v if first else self.memory * self._scores[k] + (1.0 - self.memory) * v
                self._scores[k] = score
                if score > best_v:
                    best_k, best_v = k, score
            self._fp_n += 1
            step = 1.0 / (self._fp_n + 1.0)
            self._eq = [(1.0 - step) * w for w in self._eq]
            self._eq[best_k] += step
        return GRID[max(range(len(GRID)), key=lambda k: self._scores[k])]  # type: ignore[index]

    # ================================================================== the field's real play

    def _note(self, obs: Observation, rnd: RoundInfo) -> None:
        sid = rnd.store_id
        if sid is None or sid in self._notes or obs.auction is None:
            return
        typical = self._typical_zone_size(obs)
        mine = self._appeal(obs, store_zones(obs, sid, rnd.zone_names), typical)
        left = [
            self._appeal(obs, store_zones(obs, other), typical)
            for other, s in obs.stores.items()
            if other not in obs.auctioned_store_ids and s.owner is None and s.zone_ids is not None
        ]
        best = max([mine, *left]) if left else mine
        count = sum(1 for o, s in obs.stores.items() if o not in obs.auctioned_store_ids and s.owner is None)
        cap = obs.auction.max_stores_per_team
        rivals = [(team, float(cash), slots, slots < cap) for team, slots, cash in teams_with_slots(obs)]
        self._notes[sid] = _Note(mine / best if best > 0 else 1.0, max(1, count), rivals)

    def _learn(self, obs: Observation) -> None:
        for sid, price in obs.closing_prices.items():
            if sid in self._learned or sid not in self._notes:
                continue
            self._learned.add(sid)
            note = self._notes[sid]
            owner = obs.stores[sid].owner if sid in obs.stores else None
            predicted = self._predicted.get(sid)
            if predicted is not None and (owner is not None or price == 0):
                self._residuals.append(math.log((price + 1.0) / (predicted + 1.0)))
                del self._residuals[: -self.residual_memory]
            if not note.rivals:
                continue
            if owner is None and price > 0:
                continue  # nobody able to pay: the closing price says nothing about wishes
            self._evidence += 1
            for k, pol in enumerate(GRID):
                self._loglik[k] += self._likelihood(pol, note, owner, float(price), obs.me)

    def _likelihood(self, pol: Policy, note: _Note, owner: str | None, price: float, me: str) -> float:
        sigma = self.obs_noise
        hard = note.left <= self.desperate_left
        ll = 0.0
        if owner is None:  # nobody bid: every rival must have stayed out
            for _, cash, slots, has in note.rivals:
                b = policy_bid(
                    pol, cash, slots, note.quality, self.desperate_share if hard and not has else 0.0
                )
                if b >= 1.0:
                    ll += _LOG_FLOOR
            return ll
        log_price = math.log(max(1.0, price))
        for team, cash, slots, has in note.rivals:
            b = policy_bid(pol, cash, slots, note.quality, self.desperate_share if hard and not has else 0.0)
            if team == owner:
                if b < 1.0:
                    ll += _LOG_FLOOR
                else:
                    z = (log_price - math.log(b)) / sigma
                    ll += max(_LOG_FLOOR, -0.5 * z * z - math.log(sigma))
                continue
            if b < 1.0 or price >= cash:
                continue  # stayed out, or could not have topped the price: consistent either way
            ll += max(_LOG_FLOOR, math.log(max(1e-12, _phi((log_price - math.log(b)) / sigma))))
        return ll

    # ================================================================== the bid

    def _plans(self, obs: Observation) -> dict[int, tuple[int | None, float]]:
        key = (
            obs.rounds_closed,
            obs.balance,
            len(obs.my_store_ids),
            tuple((r.round_id, r.high_bid, r.leader) for r in obs.open_rounds),
        )
        if self._plan_cache is not None and self._plan_cache[0] == key:
            return self._plan_cache[1]
        out: dict[int, tuple[int | None, float]] = {}
        self._plan_cache = (key, out)
        base = self._setup(obs, None)
        policy = self._fictitious_play(base, self.fp_start if self._fp_n == 0 else self.fp_step)
        for rnd in obs.open_rounds:
            if rnd.store_id is None or rnd.leader == obs.me:
                continue
            out[rnd.round_id] = self._decide(obs, rnd, policy)
        return out

    def _decide(self, obs: Observation, rnd: RoundInfo, policy: Policy) -> tuple[int | None, float]:
        """(bid, gain over not bidding) for the store on offer."""
        st = self._setup(obs, rnd)
        cum = list(_cumulative(self._belief()))
        has = bool(st.mine)
        pairs = [self._path(st, cum, taken=True) for _ in range(self.bid_paths)]
        floor = float(rnd.high_bid) if rnd.leader not in (None, obs.me) else 0.0
        tops = [max(float(lose.bids[0]), floor) for lose, _ in pairs]
        if rnd.store_id is not None:
            raw = sorted(self._raw_top(pairs))
            self._predicted[rnd.store_id] = raw[len(raw) // 2]
        # Each branch continues with the policy that serves it best among the best replies found by
        # fictitious play: a single rigid policy would undervalue waiting against buying now.
        scores = self._scores or [0.0] * len(GRID)
        ranked_policies = sorted(range(len(GRID)), key=lambda k: -scores[k])
        policies = [policy] + [GRID[k] for k in ranked_policies[: max(0, self.branch_policies - 1)]]

        def branch(path_of: int, cash: float, slots: int, owns: bool, held: tuple[int, ...]) -> float:
            return max(
                statistics.fmean(
                    self._play(st, pair[path_of], pol, cash, slots, owns, 1, held=held)  # type: ignore[arg-type]
                    for pair in pairs
                )
                for pol in policies
            )

        lost = branch(0, st.cash, st.slots, has, ())
        rules = obs.auction
        assert rules is not None
        lowest = max(rules.min_bid, rnd.high_bid + 1)
        ceiling = rival_cash_ceiling(obs)  # nobody can pay more than this: bidding over it is waste
        cap = min(int(obs.balance - st.floor), rules.max_bid, ceiling + 1)
        if cap < lowest:
            return None, 0.0
        ranked = sorted(tops)
        candidates = {lowest, cap}
        for q in (0.1, 0.25, 0.4, 0.55, 0.7, 0.8, 0.9, 0.95):
            candidates.add(int(ranked[min(len(ranked) - 1, int(q * len(ranked)))]) + 1)
        cur = st.current if st.current is not None else 0
        best_appeal = max(st.appeal[k] for k in [cur, *st.rest])
        quality = st.appeal[cur] / best_appeal if best_appeal > 0 else 1.0
        candidates.add(int(policy_bid(policy, st.cash, st.slots, quality, 0.0)))
        best_bid, best_value = None, lost + self.min_gain * rules.starting_balance
        h = self.bandwidth
        logs = [math.log(t) if t >= 1.0 else None for t in tops]
        for b in sorted(c for c in candidates if lowest <= c <= cap):
            lb = math.log(b)
            chance = (
                1.0
                if b > ceiling
                else statistics.fmean(1.0 if lg is None else _phi((lb - lg) / h) for lg in logs)
            )
            if chance <= 0.0:
                continue
            won = branch(1, st.cash - b, st.slots - 1, True, (0,))
            value = chance * won + (1.0 - chance) * lost
            if value > best_value:
                best_bid, best_value = b, value
        return best_bid, (best_value - lost) if best_bid is not None else 0.0

    @staticmethod
    def _raw_top(pairs: list[tuple[_Path, _Path | None]]) -> list[float]:
        return [float(lose.raw_top) for lose, _ in pairs]

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if obs.auction is None or self.slots_left(obs) <= 0:
            return None
        self._note(obs, rnd)
        self._learn(obs)
        if not final or rnd.leader == obs.me:
            return None
        plans = self._plans(obs)
        ranked = sorted(
            (r for r in obs.open_rounds if plans.get(r.round_id, (None, 0.0))[0] is not None),
            key=lambda r: -plans[r.round_id][1],
        )
        if not ranked or ranked[0].round_id != rnd.round_id:
            return None
        amount = plans[rnd.round_id][0]
        return None if amount is None else self.legal_bid(obs, rnd, amount)

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        if obs.auction is not None and self.slots_left(obs) > 0:
            self._learn(obs)
        out: list[Action] = []
        for sid in obs.my_store_ids:
            own = obs.own.get(sid)
            if own is not None and own.stock <= 0:
                out += self.set_price(obs, sid, self.closed(obs))
        return out

    # ================================================================== prices: the repeated game

    def _read_rivals(self, obs: Observation) -> None:
        """Each contested zone's rival price, from our rating change: the zone's sales-weighted
        average with our own sales taken out."""
        res = reservation(obs)
        dpc = obs.params.demand_per_customer
        readings = self._watch.read(obs)
        if res <= 0:
            return
        for sid, reading in readings.items():
            rows = zone_rows(obs, sid)
            if rows is None or not reading.zone_average or reading.sold <= 0:
                continue
            for row, units in zip(rows, reading.sold_by_zone, strict=False):
                avg = reading.zone_average.get(row.zone_id)
                if avg is None or units <= 0:
                    continue
                others = max(0.0, float(row.population - row.customers)) * dpc
                guess = avg
                for _ in range(6):
                    q = others * max(0.0, 1.0 - guess / res)
                    if q <= 1e-6:
                        break
                    solved = (avg * (units + q) - units * reading.price) / q
                    guess = 0.5 * guess + 0.5 * min(res, max(1.0, solved))
                old = self._rival_price.get(row.zone_id)
                self._rival_price[row.zone_id] = guess if old is None else 0.5 * old + 0.5 * guess

    def _rating_change(
        self, obs: Observation, rows: Sequence[ZoneRow], price: int, stock: int, default: float
    ) -> tuple[int, float, float]:
        """(units sold, fulfilment part, price part) of next tick's rating change at ``price``."""
        p = obs.params
        res = reservation(obs)
        wanted = willing_per_zone(rows, price, obs)
        willing = sum(wanted)
        sold = min(stock, willing)
        fd = fulfillment_delta(willing, sold, p)
        if sold <= 0:
            return 0, fd, 0.0
        by_zone = allocate_stock(sold, wanted)
        pd = 0.0
        for row, units in zip(rows, by_zone, strict=True):
            if not row.rival_ids or units <= 0:
                continue
            rp = self._rival_price.get(row.zone_id, default)
            others = max(0.0, float(row.population - row.customers)) * p.demand_per_customer
            q = others * max(0.0, 1.0 - rp / res)
            avg = (units * price + q * rp) / (units + q) if units + q > 0 else price
            if avg > 0:
                pd += (units / sold) * ((avg - price) / avg) * p.rating_delta_scale
        return sold, fd, pd

    def _price(
        self, obs: Observation, sid: int, rows: list[ZoneRow], stock: int, cost: float, left: float
    ) -> int:
        """Cooperative price while the zone's rivals cooperate, else the stage game's best reply to
        their price; both pay for fulfilment and never let the shelf run dry against demand."""
        p = obs.params
        res = reservation(obs)
        if stock <= 0 or res <= 0:
            return self.closed(obs)
        rating = obs.stores[sid].rating
        contested = [r for r in rows if r.rival_ids]
        worth = 0.0
        if contested and left > self.endgame_ticks:
            per_customer = peak_profit_per_customer(p, obs.wholesale_mean, cost)
            horizon = min(left - self.endgame_ticks, self.horizon)
            worth = rating_share_slope(rows, rating) * per_customer * horizon * self.persistence
        floor = max(1, math.ceil(cost * (1.0 + self.min_margin)))
        top = max(floor + 1, math.ceil(res))
        coop_default = (res + cost) / 2.0
        # Cooperation is offered only where it can be enforced: in zones whose rivals answer our
        # prices. Elsewhere there is no shadow of the future, and the stage game's best reply rules.
        fight = not self.cooperate or any(
            self._punish_until.get(r.zone_id, -1) >= obs.tick
            or self._reactive_until.get(r.zone_id, -1) < obs.tick
            for r in contested
        )
        best, best_score = None, -math.inf
        for price in range(floor, top + 1):
            sold, fd, pd = self._rating_change(obs, rows, price, stock, coop_default)
            change = fd + (pd if fight else 0.0)
            new = min(p.max_rating, max(p.min_rating, rating + change))
            score = sold * (price - cost) + worth * (new - rating)
            if score > best_score:
                best, best_score = price, score
        return self.closed(obs) if best is None else best

    def _judge(self, obs: Observation, rows: list[ZoneRow], coop: int, ours: int | None) -> None:
        """Is the zone's rival reciprocating (its price follows ours, a tick or two later)? And is it
        pricing clearly under our cooperative price (a defection, answered for a while)?"""
        for r in rows:
            if not r.rival_ids:
                continue
            rp = self._rival_price.get(r.zone_id)
            if rp is not None and ours is not None:
                hist = self._history.setdefault(r.zone_id, [])
                hist.append((float(ours), rp))
                del hist[: -self.reciprocity_window]
                if len(hist) >= 8:
                    sxy = sxx = 0.0
                    for i in range(3, len(hist)):
                        moved = hist[i - 2][0] - hist[i - 3][0]  # our change ...
                        answer = hist[i][1] - hist[i - 1][1]  # ... and the rival's, two ticks on
                        sxy += moved * answer
                        sxx += moved * moved
                    if sxx >= self.reciprocity_moves and sxy / sxx >= self.reciprocity:
                        self._reactive_until[r.zone_id] = obs.tick + self.reciprocity_memory
            rp = self._rival_price.get(r.zone_id)
            if rp is not None and rp < coop * (1.0 - self.tolerance):
                self._punish_until[r.zone_id] = obs.tick + self.punish_ticks

    # ================================================================== supply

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

    def _note_queues(self, obs: Observation) -> None:
        for c in obs.contracts:
            if c.id in self._judged:
                continue
            signed = c.end_tick - c.duration
            if c.active:
                self._judged.add(c.id)
            elif obs.tick >= signed + 1:
                self._judged.add(c.id)
                self._congested[c.supplier_id] = obs.tick

    def _effective_price(self, obs: Observation, sup: SupplierInfo) -> float:
        last = self._congested.get(sup.id)
        if last is not None and obs.tick - last < self.congestion_memory:
            return sup.price + self.congestion_penalty
        return float(sup.price)

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        self._read_rivals(obs)
        self._note_queues(obs)
        horizon = Horizon.of(obs, self.prior_ticks)
        left = horizon.remaining(obs.tick)
        penalty = obs.params.contract_cancel_penalty_percent
        acts: list[Action] = list(self._stale(obs))
        cancelled = {a.contract_id for a in acts if isinstance(a, CancelContract)}

        def rolls(duration: int) -> bool:
            return cost_per_delivery(duration, penalty, cancel_early=True) < cost_per_delivery(
                duration, penalty, cancel_early=False
            )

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
        ranked = sorted(self.by_price(obs), key=lambda s: (self._effective_price(obs, s), s.id))
        supply_price = self._effective_price(obs, ranked[0]) if ranked else 0.0
        unit_cost = supply_price * (
            cost_per_delivery(duration, penalty, cancel_early=True) if duration else 1.0
        )
        if duration is None or left <= 2:
            unit_cost = float(ranked[0].price) if ranked else 0.0  # what stock is worth at the end
        res = reservation(obs)
        coop = max(1, round((res + unit_cost) / 2.0))
        prices: dict[int, int] = {}
        coming: dict[int, int] = {}
        books: dict[int, tuple[list[ZoneRow], int]] = {}
        for sid in obs.my_store_ids:
            own = obs.own.get(sid)
            rows = zone_rows(obs, sid)
            if own is None or rows is None:
                if sid not in self._shut and (own is None or own.price != self.closed(obs)):
                    acts.append(SetPrice(sid, self.closed(obs)))
                self._shut.add(sid)
                continue
            self._shut.discard(sid)
            self._judge(obs, rows, coop, own.price)
            coming[sid] = arriving(obs, sid, 1, cancelled)
            stock = min(own.capacity, own.stock + coming[sid])
            books[sid] = (rows, stock)
            prices[sid] = self._price(obs, sid, rows, stock, unit_cost, left)
            acts += self.set_price(obs, sid, prices[sid])
        wants: list[tuple[int, int]] = []
        if duration is not None and left > 2:
            for sid, (rows, stock) in books.items():
                own = obs.own[sid]
                full = self._price(obs, sid, rows, own.capacity, unit_cost, left)
                expected = sum(willing_per_zone(rows, full, obs))
                target = math.ceil(expected * (1.0 + self.cover))
                queued = sum(
                    c.qty
                    for c in obs.contracts
                    if c.store_id == sid and not c.active and c.id not in cancelled
                )
                have = arriving(obs, sid, 2, cancelled | retiring) + queued
                sells = min(stock, sum(willing_per_zone(rows, prices[sid], obs)))
                left_after = stock - sells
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
        """Orders for every store's need, the cash shared out first: a shorter contract for everyone
        (never under three ticks if longer ones are allowed) rather than one store left empty."""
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


def _cumulative(weights: Sequence[float]) -> list[float]:
    total = sum(weights) or 1.0
    out, acc = [], 0.0
    for w in weights:
        acc += w / total
        out.append(acc)
    if out:
        out[-1] = 1.0
    return out
