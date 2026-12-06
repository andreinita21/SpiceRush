"""``opus-beta``: the Bayesian. It keeps a belief about every rival and plays the best reply to it.

Written from the organizers' rules alone, without SpiceBot's strategies; tuned only against the
development opponents, the other Opus bots and copies of itself.

Buying (the auction)
  * **A type for every rival.** A rival's bid on a store is modelled as a share of its cash that
    depends on the store's quality and on whether it still has more than one slot to fill, with a
    chance of not bidding at all and log-normal noise. Each rival has a posterior over a grid of
    such types. Every round is evidence: a rival seen leading at ``h`` was willing to pay at least
    ``h``; the winner paid at least the price; a rival that still had a slot and the cash and lost
    bid less than the price; a round nobody bid on says nobody took part. Rivals' cash and free
    slots at the time of the round are public (standings and owners).
  * **Empirical Bayes.** A rival's prior is the population of types, estimated by EM from all rivals'
    evidence at once (mixed with a weak base prior), so a rival never seen bidding still gets a
    sensible belief, and one that has shown its hand gets its own.
  * **Two levels.** Individual beliefs are diffuse early on, and the highest of twenty diffuse bids
    runs high; a market-level posterior (a shift of every log-bid and a factor on every chance of
    bidding) is fitted to the highest rival bid of each round, as predicted before the round.
  * **The best reply.** The chance that a bid ``b`` wins is the product over rivals of their
    posterior-predictive chance of bidding less. Beta bids, at the final call only, the ``b`` that
    maximises ``F(b) (V - b + C(k - 1, c - b)) + (1 - F(b)) C(k, c)``, where ``C`` is the value of
    the stores still to come with ``k`` slots and cash ``c``. ``C`` comes from backward induction
    over the rounds still to come (in random order), with each future store's win chances from the
    same beliefs, thinned as the rivals' slots fill up (a mean-field forecast of the slots the
    rivals will still have) and raised once fewer stores than free rival slots are left. Ending
    the auction without a store is heavily penalised.
  * **Values** are expected customers, with the odds that every other store of a zone finds an
    owner taken from the same forecast, times the peak profit per customer and the ticks to come.

Running the stores
  * **Kalman filter on rival prices.** Rivals' prices are never published, but their ratings are.
    The price part of Beta's own rating change is a sales-weighted mix of its price against every
    contested zone's average, so it measures the rivals' prices there; a rival's own rating change
    (its fulfilment plus its price against the zone average) measures its price alone. An extended
    Kalman filter keeps a mean and a variance for every rival store's price, with Huber-robust
    corrections so that an outlier moves it only a little.
  * **A belief about how each rival reacts.** Hypotheses: it keeps its price, it follows the zone
    average, or it undercuts the zone average. Their posterior comes from the filtered price track.
  * **The best response.** Beta's price is chosen by simulating its zones a few ticks ahead, the
    rivals reacting as the posterior predicts: a cut pays where rivals do not follow and does not
    where they match; a zone held alone is simply priced for profit.
  * **Supply.** Forecast sales at the chosen price plus a small cover, the cash shared out between
    stores first, contracts rolled a tick before their last delivery when that is cheaper, orders
    left waiting in a supplier's queue cancelled.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass, field

from spicebot.api.contract import MAX_RETAIL_PRICE
from spicebot.core.model import (
    Action,
    CancelContract,
    Observation,
    RoundInfo,
    SetPrice,
    SubmitContract,
    SupplierInfo,
)
from spicebot.rules.formulas import (
    allocate_stock,
    customers_for,
    demand_fraction,
    demand_pool,
    fulfillment_delta,
    jround,
)
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.sim.opponents.opus.kit import (
    Horizon,
    SalesWatch,
    TickReading,
    ZoneRow,
    arriving,
    cost_per_delivery,
    reservation,
    sell_out_price,
    store_zones,
    teams_with_slots,
    willing_units,
    zone_rows,
)
from spicebot.strategy.forecast import best_price, peak_profit_per_customer

LIVE_CONTRACT_LIMIT = 256
TOTAL_CONTRACT_LIMIT = 5_000
_SQRT2 = math.sqrt(2.0)


def _ncdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / _SQRT2))


# =========================================================================== bidding types

#: Share of its cash a rival bids on a store of average quality.
SHARES = (0.03, 0.06, 0.11, 0.18, 0.27, 0.4, 0.58, 0.85, 1.25)
#: Exponent of the store's quality (relative to the map's average store) in that share.
TILTS = (0.0, 0.75, 1.5)
#: Multiplier of the share while the rival still has more than one slot to fill.
HOLDS = (0.5, 1.0)
#: Chance that the rival bids on a store at all.
JOINS = (0.15, 0.5, 0.9)
#: A winner's bid is taken to be its price (up to this log-bracket) with this probability.
WIN_BRACKET = math.log(1.15)
#: The market as a whole: a shift of every rival's log-bid and a factor on every chance of bidding.
#: Individual beliefs are diffuse early on and their maximum over many rivals runs high; this
#: second level is fitted to what matters, the highest rival bid of every round.
SHIFTS = tuple(math.log(x) for x in (0.35, 0.5, 0.65, 0.8, 1.0, 1.25))
TAKE_PARTS = (0.35, 0.6, 1.0)
CALIBRATIONS = tuple((a, b) for a in SHIFTS for b in TAKE_PARTS)


def _calibration_prior() -> list[float]:
    return [-0.5 * (a / 0.6) ** 2 - 0.5 * ((1.0 - b) / 0.6) ** 2 for a, b in CALIBRATIONS]


@dataclass(frozen=True, slots=True)
class BidType:
    share: float
    tilt: float
    hold: float
    join: float

    def log_scale(self, cash: float, slots: int, quality: float) -> float:
        """Log of the median bid of a rival of this type (the bid never exceeds its cash)."""
        s = self.share * max(quality, 1e-3) ** self.tilt * (self.hold if slots > 1 else 1.0)
        return math.log(max(1.0, cash * min(1.0, s)))


TYPES: tuple[BidType, ...] = tuple(
    BidType(a, t, h, j) for a in SHARES for t in TILTS for h in HOLDS for j in JOINS
)


def _base_prior() -> list[float]:
    """Weak prior over types: moderate shares, a fair chance of taking part."""
    join_w = {0.15: 0.25, 0.5: 0.4, 0.9: 0.35}
    out = []
    for t in TYPES:
        z = (math.log(t.share) - math.log(0.25)) / 1.1
        out.append(math.exp(-0.5 * z * z) * join_w[t.join])
    total = sum(out)
    return [w / total for w in out]


class Beliefs:
    """Per-rival evidence over :data:`TYPES` and the empirical-Bayes population prior."""

    def __init__(self) -> None:
        self.base = _base_prior()
        self.population = list(self.base)
        self.loglik: dict[str, list[float]] = {}
        self._cache: dict[str, list[tuple[float, BidType]]] = {}

    def add(self, team: str, likelihoods: Sequence[float]) -> None:
        ll = self.loglik.setdefault(team, [0.0] * len(TYPES))
        for i, v in enumerate(likelihoods):
            ll[i] += math.log(max(v, 1e-12))
        self._cache.clear()

    def refresh(self, weight: float, em_rounds: int) -> None:
        """EM for the population prior: the average of every rival's posterior under the current
        prior, mixed (``weight``) with the base prior."""
        pi = list(self.base)
        if self.loglik:
            for _ in range(em_rounds):
                acc = [0.0] * len(TYPES)
                for ll in self.loglik.values():
                    post = _normalised(pi, ll)
                    for i, v in enumerate(post):
                        acc[i] += v
                n = len(self.loglik)
                pi = [weight * a / n + (1.0 - weight) * b for a, b in zip(acc, self.base, strict=True)]
        self.population = pi
        self._cache.clear()

    def posterior(self, team: str) -> list[tuple[float, BidType]]:
        """The rival's posterior over types, pruned of negligible ones."""
        hit = self._cache.get(team)
        if hit is not None:
            return hit
        ll = self.loglik.get(team)
        post = _normalised(self.population, ll) if ll is not None else list(self.population)
        top = max(post)
        kept = [(w, TYPES[i]) for i, w in enumerate(post) if w >= 1e-3 * top]
        total = sum(w for w, _ in kept)
        out = [(w / total, t) for w, t in kept]
        self._cache[team] = out
        return out

    def mean_join(self, team: str) -> float:
        return sum(w * t.join for w, t in self.posterior(team))


def _normalised(prior: Sequence[float], loglik: Sequence[float]) -> list[float]:
    top = max(loglik)
    w = [p * math.exp(v - top) for p, v in zip(prior, loglik, strict=True)]
    total = sum(w) or 1.0
    return [x / total for x in w]


class RivalBid:
    """Posterior-predictive distribution of one rival's bid on one store.

    ``urgency`` (0 to 1) raises every type's chance of bidding toward certainty: rivals with free
    slots bid on whatever is left once few stores remain, whatever they did before."""

    __slots__ = ("cash", "join", "parts")

    def __init__(
        self,
        post: Sequence[tuple[float, BidType]],
        cash: float,
        slots: int,
        quality: float,
        calibration: tuple[float, float] = (0.0, 1.0),
    ) -> None:
        shift, take_part = calibration
        self.cash = cash
        self.parts = [(w, t.join * take_part, t.log_scale(cash, slots, quality) + shift) for w, t in post]
        self.join = sum(w * j for w, j, _ in self.parts)

    def split(self, y: float, noise: float) -> tuple[float, float]:
        """``(sum w G, sum w join G)`` at ``y``, with ``G`` the chance that a bid, if made, is below ``y``."""
        if y > self.cash:
            return 1.0, self.join
        if y <= 0:
            return 0.0, 0.0
        ly = math.log(y)
        a = b = 0.0
        for w, j, ls in self.parts:
            g = w * _ncdf((ly - ls) / noise)
            a += g
            b += j * g
        return a, b

    def cdf(self, y: float, noise: float, urgency: float = 0.0) -> float:
        """Chance that the rival's bid is below ``y`` (not bidding counts as below)."""
        a, b = self.split(y, noise)
        return mix(self.join, a, b, urgency)


def mix(join: float, a: float, b: float, urgency: float) -> float:
    """The bid's distribution function from :meth:`RivalBid.split`, every type's chance of bidding
    ``j`` raised to ``urgency + (1 - urgency) j``."""
    return (1.0 - urgency) * (1.0 - join) + urgency * a + (1.0 - urgency) * b


def type_likelihoods(
    kind: str,
    cash: float,
    slots: int,
    quality: float,
    price: float,
    lead: float,
    noise: float,
    urgency: float = 0.0,
) -> list[float]:
    """Likelihood of one round's evidence about one rival under every type.

    ``kind``: ``won`` (it paid ``price``), ``lost`` (it bid less than ``price``, at least ``lead`` if
    it was seen leading) or ``absent`` (nobody bid on the store)."""
    out = []
    lp = math.log(price) if price > 0 else 0.0
    ll = math.log(lead) if lead > 0 else 0.0
    for t in TYPES:
        join = urgency + (1.0 - urgency) * t.join
        if kind == "absent":
            out.append(1.0 - join + 1e-6)
            continue
        ls = t.log_scale(cash, slots, quality)
        if kind == "won":
            # first price: the price is the winner's bid (density over a small bracket above it)
            near = _ncdf((lp + WIN_BRACKET - ls) / noise) - _ncdf((lp - ls) / noise)
            out.append(join * near + 1e-6)
        elif lead > 0:
            out.append(join * max(0.0, _ncdf((lp - ls) / noise) - _ncdf((ll - ls) / noise)) + 1e-6)
        else:
            out.append(1.0 - join + join * _ncdf((lp - ls) / noise))
    return out


def urgency_of(remaining: float, rival_slots: float, ratio: float) -> float:
    """How pressed rivals are to bid at all: 0 while stores are plentiful, rising to 1 as the
    stores left fall toward nothing relative to the rivals' free slots."""
    if rival_slots <= 0:
        return 0.0
    return min(1.0, max(0.0, 1.0 - remaining / (ratio * rival_slots)))


@dataclass(slots=True)
class _Note:
    """A round as it looked when it opened."""

    quality: float
    rivals: dict[str, tuple[int, int]]  # team -> (cash, free slots)
    urgency: float
    lead: dict[str, int] = field(default_factory=dict)  # team -> highest visible bid it led with


# =========================================================================== rival prices

#: How a rival sets its price: ``hold`` keeps it, ``follow`` moves toward the zone average,
#: ``undercut`` moves toward a price below the zone average.
RESPONSES = ("hold", "follow", "undercut")


@dataclass(slots=True)
class _PriceTrack:
    mean: float
    var: float
    rating: float | None = None
    prev_mean: float | None = None
    prev_avg: float | None = None
    loglik: list[float] = field(default_factory=lambda: [0.0] * len(RESPONSES))

    def weights(self) -> list[float]:
        top = max(self.loglik)
        w = [math.exp(v - top) for v in self.loglik]
        total = sum(w)
        return [x / total for x in w]


# =========================================================================== the bot


class OpusBeta(BaseOpponent):
    name = "opus-beta"
    description = (
        "Opus Bayesian: a posterior over every rival's bidding type and price response, and the best "
        "reply to it"
    )

    prior_ticks = 500  # game length assumed while it is unknown
    # ---- auction beliefs
    noise = 0.35  # log-sd of a rival's bid around its type's median
    population_weight = 0.85  # weight of the estimated population in a rival's prior
    em_rounds = 4
    market_memory = 0.97  # weight kept by older rounds in the market-level posterior
    # ---- values
    efficiency = 0.75  # share of the ideal profit a store really earns (ramp-up, rating war)
    contested = 0.85  # profit per customer in a zone shared with rivals, relative to one held alone
    dnq = 1.5  # ending the auction without a store costs this many average stores
    reserve_share = 0.04  # of the starting budget, kept to stock the stores
    groups = 8  # future stores are grouped by value for the continuation
    cash_buckets = 9
    bid_levels = 14
    sale_rate = 0.9  # assumed share of rounds sold while rivals still have slots
    liquidity = 0.0  # extra profit per credit of working capital missing after the auction
    liquidity_ticks = 6.0  # working capital: this many ticks of supply for the stores to hold
    urgency_ratio = 1.0  # rivals grow pressed once fewer stores than this per free rival slot are left
    # ---- shop
    mpc_ticks = 6  # ticks simulated ahead when choosing a price
    tail = 120.0  # ticks over which a rating gained is assumed to keep paying
    persistence = 0.9  # share of a rating gain still paying over the tail
    walk = 0.02  # sd of a rival's price change per tick, as a share of the reservation price
    fulfil_mean = 1.0  # assumed fulfilment change of a rival, as a share of the full-service reward
    fulfil_sd = 0.003
    signal_sd = 0.01  # error of our price signal (price change of our rating / rating scale)
    gate = 3.0  # rating readings further than this many sds from the belief are ignored
    react = 0.3  # speed of a rival that follows or undercuts the zone average
    undercut = 0.1
    forget = 0.95  # memory of the response posterior
    response_sd = 0.015  # sd of a rival's price change beyond its hypothesis, as a share of the reservation
    cover = 0.03  # supply above the forecast sales (it is delivered for the whole contract)
    longest_contract = 0  # cap on contract length (0: the server's limit)
    cash_ticks = 3.0  # cash for fewer ticks of full supply than this: shelves with stock stay open
    min_margin = 0.05
    endgame_ticks = 4
    min_order = 3
    queue_patience = 3
    premium = 1

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._beliefs = Beliefs()
        self._notes: dict[int, _Note] = {}
        self._learned: set[int] = set()
        self._plan_key: tuple | None = None
        self._plan: dict[int, tuple[int | None, float]] = {}
        self._sold_rounds = 0
        self._contested_rounds = 0
        self._watch = SalesWatch()
        self._tracks: dict[int, _PriceTrack] = {}
        self._my_last_price: dict[int, int] = {}
        self._queued_since: dict[int, int] = {}
        self._submitted = 0
        self._shut: set[int] = set()
        self._levels: list[float] = [0.0, 1.0]
        self._tiebreak: dict[int, float] = {}
        self._market = _calibration_prior()
        self._calibration: tuple[float, float] = (0.0, 1.0)

    # ================================================================== auction: evidence

    def _qualities(self, obs: Observation) -> dict[int, float]:
        """Every store's customers on equal terms if all stores of its zones were owned, relative to
        the average store: the quality rivals' bids are modelled on."""
        n_stores = len(obs.stores)
        memberships = sum(len(z.store_ids) for z in obs.zones.values())
        typical = max(1.0, memberships / max(1, len(obs.zones))) if obs.zones else 3.0
        raw: dict[int, float] = {}
        for sid, s in obs.stores.items():
            if s.zone_ids is None:
                continue
            q = 0.0
            for zid in s.zone_ids:
                zone = obs.zones.get(zid)
                if zone is None:
                    continue
                n = len(zone.store_ids) if zone.complete else max(len(zone.store_ids), typical)
                q += zone.population / max(1.0, n)
            raw[sid] = q
        mean = sum(raw.values()) / len(raw) if raw else 1.0
        out = {sid: q / mean for sid, q in raw.items()} if mean > 0 else {}
        if len(out) < n_stores:
            for sid in obs.stores:
                out.setdefault(sid, 1.0)
        return out

    def _round_quality(self, obs: Observation, rnd: RoundInfo, quality: dict[int, float]) -> float:
        if rnd.store_id is not None and obs.stores.get(rnd.store_id) is not None:
            s = obs.stores[rnd.store_id]
            if s.zone_ids is not None:
                return quality.get(rnd.store_id, 1.0)
        zones = store_zones(obs, rnd.store_id, rnd.zone_names)
        if not zones:
            return 1.0
        raw = 0.0
        for zid in zones:
            zone = obs.zones[zid]
            raw += zone.population / max(1, len(zone.store_ids))
        known = [
            sum(
                obs.zones[z].population / max(1, len(obs.zones[z].store_ids))
                for z in s.zone_ids
                if z in obs.zones
            )
            for s in obs.stores.values()
            if s.zone_ids
        ]
        mean = sum(known) / len(known) if known else raw
        return raw / mean if mean > 0 else 1.0

    def _observe_auction(self, obs: Observation) -> None:
        quality = self._qualities(obs)
        for rnd in obs.open_rounds:
            sid = rnd.store_id
            if sid is None:
                continue
            note = self._notes.get(sid)
            if note is None:
                rivals = {
                    team: (cash, slots)
                    for team, slots, cash in teams_with_slots(obs)
                    if obs.auction and cash >= obs.auction.min_bid
                }
                remaining = sum(1 for x in obs.stores if x not in obs.auctioned_store_ids)
                pressed = urgency_of(remaining, sum(k for _, k in rivals.values()), self.urgency_ratio)
                note = _Note(self._round_quality(obs, rnd, quality), rivals, pressed)
                self._notes[sid] = note
            if rnd.leader and rnd.leader != obs.me and rnd.high_bid > 0:
                note.lead[rnd.leader] = max(note.lead.get(rnd.leader, 0), rnd.high_bid)
        self._learn(obs)

    def _learn(self, obs: Observation) -> None:
        changed = False
        for sid, price in obs.closing_prices.items():
            if sid in self._learned:
                continue
            self._learned.add(sid)
            note = self._notes.get(sid)
            store = obs.stores.get(sid)
            if note is None or store is None or not note.rivals:
                continue
            owner = store.owner
            if price > 0 and owner is None:
                continue  # nobody could pay: the bids are not what they seem
            self._contested_rounds += 1
            if owner is not None and owner != obs.me:
                self._sold_rounds += 1
            self._calibrate(note, price, owner, obs.me)
            for team, (cash, slots) in note.rivals.items():
                lead = note.lead.get(team, 0)
                if price <= 0:
                    kind = "absent"
                elif owner == team:
                    kind = "won"
                else:
                    if cash < price:
                        continue  # it could not have outbid: nothing learned
                    kind = "lost"
                self._beliefs.add(
                    team,
                    type_likelihoods(kind, cash, slots, note.quality, price, lead, self.noise, note.urgency),
                )
                changed = True
        if changed:
            self._beliefs.refresh(self.population_weight, self.em_rounds)

    def _calibrate(self, note: _Note, price: int, owner: str | None, me: str) -> None:
        """Update the market-level posterior with the round's highest rival bid, as predicted by the
        individual beliefs held before the round."""
        rivals = [(team, cash, slots) for team, (cash, slots) in note.rivals.items()]
        posts = {team: self._beliefs.posterior(team) for team, _, _ in rivals}
        bracket = math.exp(WIN_BRACKET)
        for g, cal in enumerate(CALIBRATIONS):
            models = [RivalBid(posts[t], c, k, note.quality, cal) for t, c, k in rivals]

            def top_below(y: float, models: list[RivalBid] = models) -> float:
                out = 1.0
                for m in models:
                    out *= m.cdf(y, self.noise, note.urgency)
                return out

            if price <= 0:
                lik = top_below(0.0)
            elif owner == me:
                lik = top_below(float(price))
            else:
                lik = top_below(price * bracket) - top_below(float(price))
            self._market[g] = self.market_memory * self._market[g] + math.log(max(lik, 1e-9))
        top = max(self._market)
        w = [math.exp(v - top) for v in self._market]
        total = sum(w)
        shift = sum(wi * a for wi, (a, _) in zip(w, CALIBRATIONS, strict=True)) / total
        take = sum(wi * b for wi, (_, b) in zip(w, CALIBRATIONS, strict=True)) / total
        self._calibration = (shift, take)

    # ================================================================== auction: decision

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if obs.auction is None:
            return None
        self._observe_auction(obs)
        if not final or self.slots_left(obs) <= 0 or rnd.leader == obs.me:
            return None
        plans = self._plans(obs)
        ranked = sorted(
            (
                r
                for r in obs.open_rounds
                if r.leader != obs.me and plans.get(r.round_id, (None,))[0] is not None
            ),
            key=lambda r: (-plans[r.round_id][1], self._tiebreak.get(r.round_id, 0.0)),
        )
        if not ranked or ranked[0].round_id != rnd.round_id:
            return None
        amount = plans[rnd.round_id][0]
        return None if amount is None else self.legal_bid(obs, rnd, amount)

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        if obs.auction is not None:
            self._observe_auction(obs)
        out: list[Action] = []
        for sid in obs.my_store_ids:
            own = obs.own.get(sid)
            if own is not None and own.stock <= 0:
                out += self.set_price(obs, sid, self.closed(obs))
        return out

    def _plans(self, obs: Observation) -> dict[int, tuple[int | None, float]]:
        key = (
            obs.rounds_closed,
            tuple((r.round_id, r.high_bid, r.leader) for r in obs.open_rounds),
            obs.balance,
            len(obs.my_store_ids),
        )
        if key != self._plan_key:
            self._plan_key = key
            self._plan = self._decide(obs)
            # equal stores of one batch: pick among them at random, not where every bot looks first
            self._tiebreak = {r.round_id: self.rng.random() for r in obs.open_rounds}
        return self._plan

    def _slot_forecast(
        self, obs: Observation, rivals: list[tuple[str, int, int]], n: int
    ) -> tuple[list[float], float]:
        """Mean-field forecast over the next ``n + 1`` rounds (the first is the store on offer now):
        the share of the rivals' free slots still open when each store comes up, and how many of
        those stores the rivals are expected to buy."""
        s0 = float(sum(slots for _, slots, _ in rivals))
        if s0 <= 0:
            return [0.0] * (n + 1), 0.0
        nobody = 1.0
        for team, _, _ in rivals:
            nobody *= 1.0 - self._beliefs.mean_join(team)
        rate = self._sold_rounds / self._contested_rounds if self._contested_rounds >= 5 else self.sale_rate
        out = []
        s = s0
        bought = 0.0
        for _ in range(n + 1):
            f = max(0.0, s / s0)
            out.append(f)
            sold = min(rate, 1.0 - nobody**f) if f > 0 else 0.0
            sold = min(sold, s)
            bought += sold
            s -= sold
        return out, bought

    def _decide(self, obs: Observation) -> dict[int, tuple[int | None, float]]:
        rules = obs.auction
        assert rules is not None
        cash = float(obs.balance)
        slots = self.slots_left(obs)
        owned = len(obs.my_store_ids)
        rivals = [(t, k, c) for t, k, c in teams_with_slots(obs) if c >= rules.min_bid and k > 0]
        quality = self._qualities(obs)
        unsold = [
            sid for sid, s in obs.stores.items() if sid not in obs.auctioned_store_ids and s.owner is None
        ]
        # The other stores of a ZONE_PARALLEL batch close together with this one: they are
        # alternatives now, not chances later.
        open_ids = {r.store_id for r in obs.open_rounds if r.store_id is not None}
        later = [sid for sid in unsold if sid not in open_ids]
        n_open = max(1, len(unsold) - len(later))
        n_future = len(later)
        forecast, bought = self._slot_forecast(obs, rivals, n_future + n_open - 1)
        thinning = forecast[n_open - 1 :]
        # odds that another unsold store finds an owner (a rival, or ourselves with a spare slot)
        odds = min(1.0, (bought + max(0, slots - 1)) / max(1, len(unsold) - 1)) if len(unsold) > 1 else 0.0
        horizon = Horizon.of(obs, self.prior_ticks)
        ticks = horizon.remaining(obs.tick)
        unit = float(self.cheapest_price(obs)) * 1.03
        per_customer = peak_profit_per_customer(obs.params, obs.wholesale_mean, unit)
        scale = per_customer * ticks * self.efficiency

        values: dict[int, float] = {}
        for sid in unsold:
            zones = store_zones(obs, sid)
            if zones:
                values[sid] = self._marginal(obs, sid, zones, odds) * scale
        typical = sum(values.values()) / len(values) if values else 0.0
        if not values:
            typical = scale * sum(z.population for z in obs.zones.values()) / max(1, len(obs.stores))
        posts = {team: self._beliefs.posterior(team) for team, _, _ in rivals}
        reserve = self.reserve_share * rules.starting_balance
        spendable = max(0.0, cash - reserve)

        # ---- the continuation: future stores grouped by value
        future = [(values.get(sid, typical), quality.get(sid, 1.0)) for sid in later]
        future.sort()
        groups: list[tuple[float, float, float]] = []  # (weight, value, quality)
        if future:
            g = max(1, min(self.groups, len(future)))
            for i in range(g):
                chunk = future[i * len(future) // g : (i + 1) * len(future) // g]
                if chunk:
                    groups.append(
                        (
                            len(chunk) / len(future),
                            sum(v for v, _ in chunk) / len(chunk),
                            sum(q for _, q in chunk) / len(chunk),
                        )
                    )
        bids = self._bid_grid(cash, rules.min_bid)
        splits = []  # per group: per rival: (join, [(A, B) per bid])
        for _, _, q in groups:
            row = []
            for t, k, c in rivals:
                m = RivalBid(posts[t], c, k, q, self._calibration)
                row.append((m.join, [m.split(b, self.noise) for b in bids]))
            splits.append(row)
        cache: dict[float, list[list[float]]] = {}

        def log_win(u: float) -> list[list[float]]:
            key = round(u, 1)
            hit = cache.get(key)
            if hit is None:
                hit = []
                for row in splits:
                    lw = [0.0] * len(bids)
                    for join, ab in row:
                        for i, (a, b) in enumerate(ab):
                            lw[i] += math.log(max(1e-12, mix(join, a, b, key)))
                    hit.append(lw)
                cache[key] = hit
            return hit

        s0 = float(sum(k for _, k, _ in rivals))
        chances = []
        for step in range(n_future):
            f = thinning[1 + step]
            u = urgency_of(n_future - step, s0 * f, self.urgency_ratio)
            table = log_win(u)
            chances.append([[math.exp(f * x) if f > 0 else 1.0 for x in lw] for lw in table])
        penalty = self.dnq * max(typical, 1.0)
        # Cash left after the auction stocks the stores: short of a few ticks' supply for them, every
        # credit missing slows the start and costs ``liquidity`` credits of profit on top of itself.
        price = round((reservation(obs) + unit) / 2.0)
        frac = demand_fraction(price, obs.params.demand_elasticity_k, obs.wholesale_mean)
        stores = max(1.0, owned + slots - 0.5)
        working = (
            (typical / scale if scale > 0 else 0.0) * stores * obs.params.demand_per_customer * frac * unit
        )
        working *= self.liquidity_ticks
        liquid = [self.liquidity * min(c, working) for c in self._cash_levels(cash)]
        tables = self._continuation(groups, chances, bids, cash, spendable, slots, owned, penalty, liquid)
        now_urgency = urgency_of(len(unsold), s0, self.urgency_ratio)

        out: dict[int, tuple[int | None, float]] = {}
        for rnd in obs.open_rounds:
            if rnd.leader == obs.me:
                continue
            zones = store_zones(obs, rnd.store_id, rnd.zone_names)
            sid = rnd.store_id
            v = self._marginal(obs, sid, zones, odds) * scale if zones and sid is not None else typical
            q = self._round_quality(obs, rnd, quality)
            models = [RivalBid(posts[t], c, k, q, self._calibration) for t, k, c in rivals]
            lead = rnd.high_bid if rnd.leader and rnd.leader != obs.me else 0
            out[rnd.round_id] = self._best_bid(
                obs, rnd, v, models, lead, now_urgency, tables, cash, spendable, slots, owned
            )
        return out

    def _marginal(self, obs: Observation, sid: int, zones: Sequence[int], odds: float) -> float:
        """Expected extra customers (contested ones discounted) from owning ``sid``, with every other
        unsold store of its zones finding an owner with probability ``odds``."""
        total = 0.0
        for zid in zones:
            zone = obs.zones.get(zid)
            if zone is None:
                continue
            mine = certain = unsure = 0
            for other in zone.store_ids:
                if other == sid:
                    continue
                st = obs.stores.get(other)
                if st is None:
                    continue
                if st.owner == obs.me:
                    mine += 1
                elif st.owner is not None:
                    certain += 1
                elif other not in obs.auctioned_store_ids:
                    unsure += 1
            for extra in range(unsure + 1):
                p = math.comb(unsure, extra) * odds**extra * (1.0 - odds) ** (unsure - extra)
                n = certain + extra
                total += p * (
                    self._share(zone.population, mine + 1, n) - self._share(zone.population, mine, n)
                )
        return total

    def _share(self, population: int, mine: int, others: int) -> float:
        if mine <= 0:
            return 0.0
        part = population * mine / (mine + others)
        return part if others == 0 else part * self.contested

    def _bid_grid(self, cash: float, min_bid: int) -> list[float]:
        top = max(float(min_bid), cash)
        low = max(float(min_bid), 0.005 * top)
        n = max(2, self.bid_levels - 1)
        grid = [float(min_bid)] + [low * (top / low) ** (i / (n - 1)) for i in range(n)]
        return sorted(set(grid))

    def _cash_levels(self, cash: float) -> list[float]:
        nb = max(2, self.cash_buckets)
        return [cash * j / (nb - 1) for j in range(nb)]

    def _continuation(
        self,
        groups: list[tuple[float, float, float]],
        chances: list[list[list[float]]],
        bids: list[float],
        cash: float,
        spendable: float,
        slots: int,
        owned: int,
        penalty: float,
        liquid: list[float],
    ) -> dict[tuple[bool, int], list[float]]:
        """Value of the stores still to come, by backward induction over the rounds (each one a store
        drawn from the groups at random; ``chances[step][group][bid]`` the chance of winning it): for
        ``(holds a store, slots)`` a list over cash buckets."""
        n = len(chances)
        nb = max(2, self.cash_buckets)
        levels = self._cash_levels(cash)
        reserve = cash - spendable
        need: list[tuple[bool, int]] = []
        for k in range(1, slots):
            need.append((True, k))
        need.append((owned > 0, slots))
        tables: dict[tuple[bool, int], list[float]] = {}
        # winning drops to (True, k - 1): fill the tables from the fewest slots up
        for has, k in sorted(set(need), key=lambda x: (x[1], x[0])):
            cur = [(0.0 if has else -penalty) + x for x in liquid]
            lower = tables.get((True, k - 1)) if k > 1 else None
            after = [
                [_interp(levels, lower, levels[j] - b) if lower is not None else 0.0 for b in bids]
                for j in range(nb)
            ]
            affordable = [sum(1 for b in bids if b <= levels[j] - reserve) for j in range(nb)]
            for step in range(n - 1, -1, -1):
                table = chances[step]
                nxt = []
                for j in range(nb):
                    stay = cur[j]
                    total = 0.0
                    reach = affordable[j]
                    aj = after[j]
                    for (w, v, _), probs in zip(groups, table, strict=True):
                        best = stay
                        for i in range(reach):
                            p = probs[i]
                            value = stay + p * (v - bids[i] + aj[i] - stay)
                            if value > best:
                                best = value
                        total += w * best
                    nxt.append(total)
                cur = nxt
            tables[(has, k)] = cur
        tables[(True, 0)] = list(liquid)
        self._levels = levels
        return tables

    def _best_bid(
        self,
        obs: Observation,
        rnd: RoundInfo,
        value: float,
        models: list[RivalBid],
        lead: int,
        urgency: float,
        tables: dict[tuple[bool, int], list[float]],
        cash: float,
        spendable: float,
        slots: int,
        owned: int,
    ) -> tuple[int | None, float]:
        levels = self._levels
        lose = _interp(levels, tables[(owned > 0, slots)], cash)
        win_table = tables[(True, slots - 1)]

        def win_chance(b: float) -> float:
            p = 1.0
            for m in models:
                p *= m.cdf(b, self.noise, urgency)
            if lead > 0:
                base = 1.0
                for m in models:
                    base *= m.cdf(lead, self.noise, urgency)
                p = max(0.0, (p - base) / max(1e-9, 1.0 - base))
            return p

        top = min(spendable, float(obs.balance))
        floor = float(max(obs.auction.min_bid if obs.auction else 1, rnd.high_bid + 1))
        # nobody can pay more than its cash: one credit above the richest rival always wins
        top = min(top, max((m.cash for m in models), default=0.0) + 1.0)
        top = max(top, min(floor, spendable))
        if top < floor:
            return None, 0.0
        candidates = {floor, top}
        grid_n = 40
        for i in range(grid_n + 1):
            candidates.add(floor * (top / floor) ** (i / grid_n))
        best_b, best_v = None, lose
        for b in sorted(candidates):
            p = win_chance(b)
            if p <= 0:
                continue
            v = p * (value - b + _interp(levels, win_table, cash - b)) + (1.0 - p) * lose
            if v > best_v:
                best_b, best_v = b, v
        if best_b is None:
            return None, 0.0
        return math.ceil(best_b), best_v - lose

    # ================================================================== shop: rival prices

    def _rival_ids(self, obs: Observation) -> set[int]:
        out: set[int] = set()
        for sid in obs.my_store_ids:
            st = obs.stores.get(sid)
            if st is None or st.zone_ids is None:
                continue
            for zid in st.zone_ids:
                zone = obs.zones.get(zid)
                if zone is None:
                    continue
                for other in zone.store_ids:
                    o = obs.stores.get(other)
                    if o is not None and o.owner not in (None, obs.me):
                        out.add(other)
        return out

    def _track_prices(self, obs: Observation, readings: dict[int, TickReading]) -> None:
        """One step of every rival store's price filter (an extended Kalman filter): predict, then
        correct with the price part of our own rating changes (a sales-weighted mix of our price
        against every contested zone's average) and with each rival's own rating change; then update
        each rival's response posterior."""
        p = obs.params
        res = reservation(obs)
        cost = float(self.cheapest_price(obs))
        full = (1.0 - p.fulfillment_target) * p.fulfillment_reward_scale
        walk = (self.walk * res) ** 2
        rivals = self._rival_ids(obs)
        for rid in rivals:
            track = self._tracks.get(rid)
            if track is None:
                track = _PriceTrack((res + cost) / 2.0, (0.15 * res) ** 2)
                self._tracks[rid] = track
            track.var += walk

        def volumes(zid: int) -> list[tuple[_PriceTrack, float]]:
            """Rival stores of a zone with the units they sell at their believed price."""
            zone = obs.zones[zid]
            owned = [obs.stores[i] for i in zone.store_ids if obs.stores[i].owner is not None]
            ratings = {
                st.id: (self._tracks[st.id].rating or st.rating) if st.id in self._tracks else st.rating
                for st in owned
            }
            total = sum(ratings.values())
            out = []
            for st in owned:
                track = self._tracks.get(st.id)
                if st.owner == obs.me or track is None:
                    continue
                pool = demand_pool(
                    customers_for(zone.population, ratings[st.id], total, len(owned)), p.demand_per_customer
                )
                out.append(
                    (
                        track,
                        pool * demand_fraction(round(track.mean), p.demand_elasticity_k, obs.wholesale_mean),
                    )
                )
            return out

        sold_in: dict[int, tuple[int, int]] = {}  # zone -> (our units, our price) last tick
        for sid, reading in readings.items():
            mine = obs.stores.get(sid)
            if mine is None or mine.zone_ids is None:
                continue
            order = sorted(mine.zone_ids)
            for i, zid in enumerate(order):
                if i < len(reading.sold_by_zone):
                    sold_in[zid] = (reading.sold_by_zone[i], reading.price)
            if (
                reading.price_delta is None
                or reading.sold <= 0
                or reading.price <= 0
                or p.rating_delta_scale <= 0
            ):
                continue
            # our price signal: sum over contested zones of (units share) * (1 - price / average)
            guess = 0.0
            slopes: dict[int, list] = {}
            for i, zid in enumerate(order):
                ours = reading.sold_by_zone[i] if i < len(reading.sold_by_zone) else 0
                parts = volumes(zid) if ours > 0 else []
                vol = sum(q for _, q in parts)
                if vol <= 0:
                    continue
                avg = (ours * reading.price + sum(q * t.mean for t, q in parts)) / (ours + vol)
                share = ours / reading.sold
                guess += share * (1.0 - reading.price / avg)
                for t, q in parts:
                    slope = share * reading.price * q / (avg * avg * (ours + vol))
                    entry = slopes.setdefault(id(t), [t, 0.0])
                    entry[1] += slope
            if not slopes:
                continue
            parts_h = [(t, h) for t, h in slopes.values()]
            y = reading.price_delta / p.rating_delta_scale - guess + sum(h * t.mean for t, h in parts_h)
            self._correct(parts_h, y, self.signal_sd**2)
        averages: dict[int, float] = {}
        for zid, (ours, price) in sold_in.items():
            parts = volumes(zid)
            vol = sum(q for _, q in parts)
            if vol + ours > 0:
                averages[zid] = (ours * price + sum(q * t.mean for t, q in parts)) / (ours + vol)
        for rid in rivals:
            store = obs.stores[rid]
            track = self._tracks[rid]
            known = [averages[z] for z in store.zone_ids or () if z in averages]
            # its own rating change: fulfilment (assumed) plus its price against the zone average
            if (
                known
                and track.rating is not None
                and p.rating_delta_scale > 0
                and p.min_rating + 1e-6 < track.rating < p.max_rating - 1e-6
                and p.min_rating + 1e-6 < store.rating < p.max_rating - 1e-6
            ):
                avg = sum(known) / len(known)
                change = store.rating - track.rating - self.fulfil_mean * full
                z = avg * (1.0 - change / p.rating_delta_scale)
                r = (avg * self.fulfil_sd / p.rating_delta_scale) ** 2
                self._correct([(track, 1.0)], z, r)
            track.mean = min(max(track.mean, 1.0), res)
            # response posterior: how the price moved against each hypothesis
            if track.prev_mean is not None and track.prev_avg is not None:
                sd2 = track.var + (self.response_sd * res) ** 2
                for h, guess in enumerate(self._responses(track.prev_mean, track.prev_avg)):
                    d = track.mean - guess
                    track.loglik[h] = self.forget * track.loglik[h] - 0.5 * d * d / sd2
            track.prev_mean = track.mean
            if known:
                track.prev_avg = sum(known) / len(known)
            track.rating = store.rating

    def _correct(self, parts: list[tuple[_PriceTrack, float]], y: float, r: float) -> None:
        """Kalman correction of independent price beliefs with the measurement ``sum h p = y``
        (noise variance ``r``). A reading further than ``gate`` sds from the belief is trusted only
        as much as one at ``gate`` sds (Huber): an outlier moves the belief a little, and a belief
        that has gone wrong still finds its way back."""
        guess = sum(h * t.mean for t, h in parts)
        prior = sum(h * h * t.var for t, h in parts)
        spread = prior + r
        miss = y - guess
        if abs(miss) > self.gate * math.sqrt(spread):
            spread = (miss / self.gate) ** 2
        for t, h in parts:
            gain = t.var * h / spread
            t.mean += gain * miss
            t.var = max(1e-6, t.var - gain * h * t.var)

    def _responses(self, price: float, avg: float) -> tuple[float, float, float]:
        return (
            price,
            price + self.react * (avg - price),
            price + self.react * (min(price, avg * (1.0 - self.undercut)) - price),
        )

    # ================================================================== shop: pricing

    def _simulate(
        self,
        obs: Observation,
        rows: Sequence[ZoneRow],
        rating: float,
        plan: Sequence[int],
        shelf: int | None,
        cost: float,
        ticks: int,
        tail: float,
        per_customer: float,
    ) -> float:
        """Profit of a price plan (``plan[t]`` for tick ``t``, the last repeated) over ``ticks``
        ticks, plus what the rating it leaves is worth, rivals reacting as believed."""
        p = obs.params
        res = reservation(obs)
        k, wm = p.demand_elasticity_k, obs.wholesale_mean
        full = (1.0 - p.fulfillment_target) * p.fulfillment_reward_scale * self.fulfil_mean
        zones = []
        for r in rows:
            rivals = []
            for rid in r.rival_ids:
                st = obs.stores[rid]
                track = self._tracks.get(rid)
                price = track.mean if track is not None else (res + cost) / 2.0
                w = track.weights() if track is not None else [1.0, 0.0, 0.0]
                rivals.append([st.rating, price, w])
            zones.append((r.population, rivals))
        profit = 0.0
        for t in range(ticks):
            price = plan[min(t, len(plan) - 1)]
            frac = demand_fraction(price, k, wm)
            units = []
            for pop, rivals in zones:
                total = rating + sum(rv[0] for rv in rivals)
                cust = customers_for(pop, rating, total, len(rivals) + 1)
                pool = demand_pool(cust, p.demand_per_customer)
                units.append(min(jround(pool * frac), pool))
            willing = sum(units)
            if t == 0 and shelf is not None and shelf < willing:
                sold_z = allocate_stock(shelf, units)
            else:
                sold_z = units
            sold = sum(sold_z)
            profit += sold * (price - cost)
            delta = fulfillment_delta(willing, sold, p)
            for (pop, rivals), mine in zip(zones, sold_z, strict=True):
                if not rivals:
                    continue
                total = rating + sum(rv[0] for rv in rivals)
                q_r = []
                for rv in rivals:
                    c = customers_for(pop, rv[0], total, len(rivals) + 1)
                    q_r.append(demand_pool(c, p.demand_per_customer) * demand_fraction(round(rv[1]), k, wm))
                vol = mine + sum(q_r)
                if vol <= 0:
                    continue
                avg = (mine * price + sum(q * rv[1] for q, rv in zip(q_r, rivals, strict=True))) / vol
                if avg <= 0:
                    continue
                if mine > 0 and sold > 0:
                    delta += (mine / sold) * (avg - price) / avg * p.rating_delta_scale
                for rv in rivals:
                    rv[0] = min(
                        p.max_rating,
                        max(p.min_rating, rv[0] + full + (avg - rv[1]) / avg * p.rating_delta_scale),
                    )
                    guesses = self._responses(rv[1], avg)
                    rv[1] = min(res, max(1.0, sum(w * g for w, g in zip(rv[2], guesses, strict=True))))
            rating = min(p.max_rating, max(p.min_rating, rating + delta))
        if tail > 0:
            cust = 0.0
            for pop, rivals in zones:
                total = rating + sum(rv[0] for rv in rivals)
                cust += pop * rating / total if total > 0 else 0.0
            profit += cust * per_customer * tail * self.persistence
        return profit

    def _price(
        self,
        obs: Observation,
        sid: int,
        rows: list[ZoneRow],
        shelf: int,
        cost: float,
        left: float,
        must_sell: bool = False,
    ) -> tuple[int, int]:
        """(price for the next tick, planned price once the shelf is restocked). With ``must_sell``
        (cash too short to restock) a thin shelf is never closed: its revenue pays for the next order."""
        res = reservation(obs)
        if not any(r.rival_ids for r in rows):
            pools = [r.pool for r in rows]
            plan = best_price(
                pools,
                stock=None,
                unit_cost=cost,
                params=obs.params,
                wholesale_mean=obs.wholesale_mean,
                max_price=MAX_RETAIL_PRICE,
            )
            planned = plan[0] if plan else self.closed(obs)
            now = best_price(
                pools,
                stock=shelf,
                unit_cost=cost,
                params=obs.params,
                wholesale_mean=obs.wholesale_mean,
                max_price=MAX_RETAIL_PRICE,
            )
            return (now[0] if now else self.closed(obs)), planned
        rating = obs.stores[sid].rating
        ticks = max(1, min(self.mpc_ticks, int(left)))
        tail = max(0.0, min(left - ticks - self.endgame_ticks, self.tail))
        per_customer = peak_profit_per_customer(obs.params, obs.wholesale_mean, cost)
        low = max(1, math.ceil(cost * (1.0 + self.min_margin)))
        high = max(low + 1, math.floor(res) - 1)
        step = max(1, (high - low) // 20)
        candidates = sorted(set(range(low, high + 1, step)) | {high})
        best, best_v = candidates[-1], -math.inf
        for c in candidates:
            v = self._simulate(obs, rows, rating, [c], None, cost, ticks, tail, per_customer)
            if v > best_v:
                best, best_v = c, v
        for c in range(max(low, best - step + 1), min(high, best + step - 1) + 1):
            v = self._simulate(obs, rows, rating, [c], None, cost, ticks, tail, per_customer)
            if v > best_v:
                best, best_v = c, v
        planned = best
        if shelf >= willing_units(rows, planned, obs):
            return planned, planned
        # thin shelf: choose tomorrow's price with the plan after it
        firsts = {planned, sell_out_price(rows, shelf, obs)}
        if not must_sell:
            firsts.add(self.closed(obs))
        firsts |= {planned + d for d in (2, 5, 10)}
        best_first, best_v = planned, -math.inf
        for c in sorted(firsts):
            v = self._simulate(obs, rows, rating, [c, planned], shelf, cost, ticks, tail, per_customer)
            if v > best_v:
                best_first, best_v = c, v
        return best_first, planned

    # ================================================================== shop: supply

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
        self._track_prices(obs, self._watch.read(obs))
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
        if longest is not None and self.longest_contract:
            longest = min(longest, self.longest_contract)
        duration = min(longest, horizon.high - obs.tick) if longest is not None else None
        if duration is not None and duration < 2:
            duration = None
        ranked = self.by_price(obs)
        list_price = float(ranked[0].price) if ranked else 0.0
        unit_cost = list_price * (
            cost_per_delivery(duration, penalty, cancel_early=True) if duration else 1.0
        )
        if duration is None or left <= 2:
            unit_cost = list_price  # what a unit left on the shelf is worth at the end
        prices: dict[int, int] = {}
        plans: dict[int, int] = {}
        # short of cash: less than a few ticks of supply for every store's full demand
        want = 0
        for sid in obs.my_store_ids:
            rows = zone_rows(obs, sid)
            if rows is not None:
                want += willing_units(rows, round((reservation(obs) + list_price) / 2.0), obs)
        short = obs.balance < want * list_price * self.cash_ticks
        books: dict[int, tuple[list[ZoneRow], int]] = {}
        coming: dict[int, int] = {}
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
            books[sid] = (rows, shelf)
            if shelf <= 0:
                prices[sid] = self.closed(obs)
                plans[sid] = self._price(obs, sid, rows, own.capacity, unit_cost, left)[1]
            else:
                prices[sid], plans[sid] = self._price(obs, sid, rows, shelf, unit_cost, left, short)
        for sid, price in prices.items():
            acts += self.set_price(obs, sid, price)
        wants: list[tuple[int, int]] = []
        if duration is not None and left > 2:
            for sid, (rows, shelf) in books.items():
                own = obs.own[sid]
                expected = willing_units(rows, plans[sid], obs)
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
            acts += self._order(obs, wants, duration, ranked)
        self._watch.remember(obs, prices, coming)
        return acts

    def _order(
        self,
        obs: Observation,
        wants: list[tuple[int, int]],
        duration: int,
        ranked: Sequence[SupplierInfo],
    ) -> list[SubmitContract]:
        """Orders for every store's need, the cash shared out first: shorter contracts for everyone
        (never under three ticks when longer ones are allowed) rather than one store left empty."""
        budget = max(0, obs.balance)
        price = float(ranked[0].price) if ranked else 1.0
        total = sum(n for _, n in wants)
        d = duration
        floor = min(duration, 3)
        while d > floor and total * price * d > budget:
            d -= 1
        scale = min(1.0, budget / (total * price * d)) if total else 0.0
        claimed: dict[int, int] = {}
        out: list[SubmitContract] = []
        for sid, need in sorted(wants, key=lambda w: -w[1]):
            left = int(need * scale)
            if left < self.min_order:
                continue
            for sup in ranked:
                if left <= 0:
                    break
                # Our own contracts that retire next tick free their room only after the new order
                # would have needed it: counting it would leave the shelf empty for a tick.
                room = sup.free - claimed.get(sup.id, 0)
                chunk = min(left, room)
                if chunk <= 0:
                    continue
                offer = sup.price
                if chunk * offer * d > budget:
                    chunk = budget // max(1, offer * d)
                if chunk <= 0:
                    continue
                order = SubmitContract(sup.id, sid, chunk, offer, d)
                out.append(order)
                budget -= order.cost
                claimed[sup.id] = claimed.get(sup.id, 0) + chunk
                left -= chunk
            if left >= self.min_order and ranked:
                # every supplier is full: wait in the cheapest one's queue, ahead of list-price offers
                sup = ranked[0]
                offer = sup.price + self.premium
                chunk = min(left, sup.capacity, budget // max(1, offer * d))
                if chunk >= self.min_order:
                    order = SubmitContract(sup.id, sid, chunk, offer, d)
                    out.append(order)
                    budget -= order.cost
        self._submitted += len(out)
        return out


def _interp(levels: Sequence[float], values: Sequence[float], x: float) -> float:
    """Piecewise-linear interpolation over increasing ``levels`` (clamped at both ends)."""
    if x <= levels[0]:
        return values[0]
    if x >= levels[-1]:
        return values[-1]
    step = levels[1] - levels[0]
    if step <= 0:
        return values[-1]
    i = min(len(levels) - 2, int((x - levels[0]) / step))
    t = (x - levels[i]) / step
    return values[i] + t * (values[i + 1] - values[i])
