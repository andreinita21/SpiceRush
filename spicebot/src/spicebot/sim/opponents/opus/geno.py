"""``opus-geno``: a board-game strategist. Zones are Monopoly colour sets, stores that serve two zones are
Catan settlements on an intersection, and the classic heuristics of both games become algorithms.

Written from the organizers' rules alone, without SpiceBot's strategies; tuned only against the
development opponents, the other Opus bots and copies of itself.

Buying (the auction)
  * **Colour sets.** After every round Geno re-plans the best *pair* of stores it could still hold:
    every pair among the most promising stores left (plus the one on offer) is valued as a whole,
    which captures the Monopoly case of holding every store a zone will actually have (unsold stores
    take no customers): the zone's customers are all ours and no rival drags its price down. It bids
    on the store on offer only if that store is in its plan, or nearly as good, and never pays more
    than the amount at which the plan with the store stops beating the best plan without it.
  * **Counting pips.** A store's customers are summed over its zones like the dice odds of the tiles
    around a Catan settlement. For each zone the number of rival owners is a sum of independent
    chances (owned rivals for sure, unsold stores by their odds of finding an owner), so its exact
    distribution gives the expected customers *and* their variance; portfolios are scored by
    expectation minus a risk penalty, so spread beats a single crowded zone.
  * **Price per customer.** What stores sell for is a straight line in the customers they bring,
    fitted online by weighted least squares (recent rounds weigh more, two assumed points before
    data). A bid is the line's prediction plus a safety margin in units of the residual spread.
  * **Pushing prices** (a Monopoly auction tactic). On a store Geno does not want, while a rich rival
    is clearly going to snipe it, Geno bids early and visibly: the sniper now has to clear that
    price, and the cash it spends is cash it will not have for the stores Geno does want. Geno pushes
    only up to an amount at which winning the store would still be a fair deal for itself.

Running the stores
  * **Houses.** Each tick a budget of margin is invested in rating, one credit of price cut at a time,
    always where the next credit buys the most: the store whose rating point draws the most customers
    from its rivals. Monopoly zones (no rival owner) need no houses: their price is simply the most
    profitable one.
  * **The robber.** In zones shared with the current score leader (scores are public), rating is worth
    more to Geno while the leader is ahead: customers taken there are taken from the team to beat.
  * **Supply.** Forecast sales plus a small cover, from each supplier ranked by list price plus the
    congestion Geno has met there; contracts as long as the cash allows (the cash shared out between
    the stores first), rolled one tick before their last delivery.
"""

from __future__ import annotations

import heapq
import math
import random
import statistics
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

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
    willing_units,
    zone_rows,
)
from spicebot.strategy.forecast import best_price, peak_profit_per_customer

LIVE_CONTRACT_LIMIT = 256
TOTAL_CONTRACT_LIMIT = 5_000


@dataclass(frozen=True, slots=True)
class _Lot:
    """A store as a piece of a plan: where it sells and what it is expected to cost."""

    key: int  # store id, or a negative number for a stand-in for stores whose zones are not published
    zones: tuple[int, ...]
    alone: float  # customers on its own (equal ratings), for the price line
    price: float  # predicted clearing price
    spread: float  # residual spread of the price line


class _PriceLine:
    """Closing price = a + b x customers + c x pressure (rival slots per store left), by weighted least
    squares with recency decay. Late in an auction rivals run out of slots and cash, and prices fall
    with them: the pressure term is what lets the plan expect that."""

    def __init__(self) -> None:
        self.points: list[tuple[float, float, float]] = []  # (customers, pressure, price), oldest first

    def fit(
        self, prior: Sequence[tuple[float, float, float, float]], decay: float
    ) -> tuple[tuple[float, float, float], float]:
        rows = list(prior)
        n = len(self.points)
        rows += [(c, q, p, decay ** (n - 1 - i)) for i, (c, q, p) in enumerate(self.points)]
        # Normal equations of the weighted fit, solved by Gaussian elimination.
        m = [[0.0] * 4 for _ in range(3)]
        for c, q, p, w in rows:
            x = (1.0, c, q)
            for i in range(3):
                for j in range(3):
                    m[i][j] += w * x[i] * x[j]
                m[i][3] += w * x[i] * p
        coef = _solve(m)
        if coef is None:
            sw = sum(w for *_, w in rows)
            coef = (sum(w * p for _, _, p, w in rows) / sw, 0.0, 0.0)
        a, b, c_ = coef
        b = max(0.0, b)
        sw = sum(w for *_, w in rows)
        resid = sum(w * (p - a - b * c - c_ * q) ** 2 for c, q, p, w in rows) / sw
        return (a, b, c_), math.sqrt(max(0.0, resid))


def _solve(m: list[list[float]]) -> tuple[float, float, float] | None:
    n = 3
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[pivot][col]) < 1e-9:
            return None
        m[col], m[pivot] = m[pivot], m[col]
        for r in range(n):
            if r != col:
                f = m[r][col] / m[col][col]
                for k in range(col, n + 1):
                    m[r][k] -= f * m[col][k]
    return m[0][3] / m[0][0], m[1][3] / m[1][1], m[2][3] / m[2][2]


class OpusGeno(BaseOpponent):
    name = "opus-geno"
    description = (
        "Opus board-game strategist: plans store pairs as Monopoly colour sets, counts Catan pips with "
        "risk, pushes rivals' prices, invests in rating like houses, robs the leader's zones"
    )

    # --- buying
    prior_ticks = 500  # game length assumed while it is unknown (the organizers: about 500)
    candidates = 16  # stores considered for the plan, by expected customers
    contested_share = 0.85  # profit per customer in a zone with rivals, vs one held alone
    risk = 0.25  # penalty per standard deviation of customers
    future_trust = 0.5  # a store still to come counts at least at this share (it may be lost) ...
    alike = 0.9  # ... more when other stores this good are still to come
    tolerance = 0.05  # bid on stores within this share of the best plan's value
    safety_z = 0.6  # bid this many residual spreads above the predicted price
    decay = 0.9  # recency weight of past closing prices
    prior_weight = 1.5  # weight of each assumed point of the price line
    prior_price = 0.3  # assumed price of a typical store, as a share of the budget, while slots abound
    later_pressure = 0.5  # stores still to come are priced at this share of today's pressure
    reserve_share = 0.08  # of the starting budget, kept for the first contracts
    push_share = 0.7  # pushing bids stay under this share of the predicted price
    push_min_quality = 0.6  # ... and only on stores at least this good (share of the best)
    dnq_share = 0.95  # cash a first store may take when ending without one looms
    floor_reserve = 0.03  # ... always leaving this share of the budget to stock it
    danger_ratio = 4.0  # without a store, act once fewer stores than this per storeless team are left
    danger_z = 1.5  # ... bidding this many residual spreads above the predicted price
    # --- running the stores
    horizon = 150.0  # ticks over which a rating point keeps paying
    persistence = 0.8  # share of that horizon it is worth
    invest_share = 0.3  # at most this share of the tick's best profit goes into rating
    max_cut = 18  # deepest price cut below the most profitable price
    robber_boost = 0.5  # extra weight of rating in zones shared with the leader
    robber_gap = 0.05  # ... while the leader is this far ahead of us
    endgame_ticks = 5.0  # last ticks: profit only
    cover = 0.08  # shelf cover kept after a tick's sales
    min_margin = 0.05  # never below cost x (1 + this)
    min_order = 3  # smallest top-up, in units per tick
    congestion_penalty = 2.0  # credits added to a supplier's price after our order waited there
    congestion_memory = 25  # ticks that memory lasts
    queue_patience = 3  # cancel an order still queued after this many ticks
    premium = 1  # over list price when retaking our own capacity at a full supplier

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._line = _PriceLine()
        self._seen: dict[int, tuple[float, float]] = {}  # store -> (customers alone, pressure) at its round
        self._learned: set[int] = set()
        self._pushed: set[int] = set()
        self._cache: tuple[object, object] | None = None
        self._watch = SalesWatch()
        self._avg: dict[int, float] = {}
        self._queued_since: dict[int, int] = {}
        self._congested: dict[int, int] = {}  # supplier -> tick our order last waited there
        self._judged: set[int] = set()
        self._submitted = 0
        self._shut: set[int] = set()

    # ================================================================== who will own what

    def _typical_zone_size(self, obs: Observation) -> float:
        known = [len(z.store_ids) for z in obs.zones.values() if z.complete]
        return statistics.fmean(known) if known else 1.25 * len(obs.stores) / max(1, len(obs.zones))

    def _appeal(self, obs: Observation, store_id: int) -> float:
        typical = self._typical_zone_size(obs)
        zones = store_zones(obs, store_id)
        if not zones:
            pops = [z.population for z in obs.zones.values()]
            return statistics.fmean(pops) / typical if pops else 0.0
        out = 0.0
        for zid in zones:
            z = obs.zones.get(zid)
            if z is not None:
                out += z.population / max(
                    1.0, len(z.store_ids) if z.complete else max(typical, len(z.store_ids))
                )
        return out

    def _odds(self, obs: Observation) -> dict[int, float]:
        """Chance each unsold store finds an owner: rivals take the most appealing stores first, so the
        odds fall along the ranking around the number of sales still to happen (a logistic step),
        scaled so they add up to that number."""
        unsold = [
            sid for sid, s in obs.stores.items() if sid not in obs.auctioned_store_ids and s.owner is None
        ]
        if not unsold:
            return {}
        sales = min(float(len(unsold)), float(self.rival_open_slots(obs) + self.slots_left(obs)))
        ranked = sorted(unsold, key=lambda sid: -self._appeal(obs, sid))
        width = max(1.0, 0.25 * sales)
        raw = {sid: 1.0 / (1.0 + math.exp((i + 0.5 - sales) / width)) for i, sid in enumerate(ranked)}
        total = sum(raw.values())
        scale = sales / total if total > 0 else 0.0
        return {sid: min(1.0, p * scale) for sid, p in raw.items()}

    @staticmethod
    def _rival_count(chances: Iterable[float], sure: int) -> list[float]:
        """Distribution of the number of rival owners: ``sure`` of them plus independent chances."""
        dist = [0.0] * sure + [1.0]
        for p in chances:
            nxt = [0.0] * (len(dist) + 1)
            for k, q in enumerate(dist):
                nxt[k] += q * (1.0 - p)
                nxt[k + 1] += q * p
            dist = nxt
        return dist

    # ================================================================== valuing a portfolio

    def _zone_outlook(
        self, obs: Observation, zone_id: int, ours: frozenset[int], odds: dict[int, float]
    ) -> tuple[float, float]:
        """(expected, variance of) profit-weighted customers we get from a zone if we hold ``ours``."""
        zone = obs.zones.get(zone_id)
        if zone is None:
            return 0.0, 0.0
        mine = sum(1 for sid in ours if sid >= 0 and sid in zone.store_ids)
        if mine == 0:
            return 0.0, 0.0
        sure, chances = 0, []
        for sid in zone.store_ids:
            if sid in ours or sid not in obs.stores:
                continue
            owner = obs.stores[sid].owner
            if owner is not None and owner != obs.me:
                sure += 1
            elif owner is None and sid not in obs.auctioned_store_ids:
                chances.append(odds.get(sid, 0.0))
        if not zone.complete:
            unseen = max(0.0, self._typical_zone_size(obs) - len(zone.store_ids))
            mean = statistics.fmean(odds.values()) if odds else 0.0
            chances += [mean] * round(unseen)
        mean = var = 0.0
        for n, q in enumerate(self._rival_count(chances, sure)):
            if q <= 0:
                continue
            value = zone.population * mine / (mine + n) * (1.0 if n == 0 else self.contested_share)
            mean += q * value
            var += q * value * value
        return mean, max(0.0, var - mean * mean)

    def _portfolio(self, obs: Observation, lots: Sequence[_Lot], odds: dict[int, float]) -> float:
        """Risk-adjusted profit-weighted customers of our stores plus ``lots``."""
        ours = frozenset(obs.my_store_ids) | {lot.key for lot in lots}
        zones: set[int] = set()
        for sid in obs.my_store_ids:
            zones.update(store_zones(obs, sid))
        for lot in lots:
            zones.update(lot.zones)
        mean = var = 0.0
        for zid in zones:
            m, v = self._zone_outlook(obs, zid, ours, odds)
            mean += m
            var += v
        for lot in lots:  # stand-ins for unseen stores: their customers, with a generic spread
            if lot.key < 0:
                mean += lot.alone * self.contested_share
                var += (0.5 * lot.alone) ** 2
        return mean - self.risk * math.sqrt(var)

    # ================================================================== prices of stores

    def _learn(self, obs: Observation) -> None:
        for sid, price in obs.closing_prices.items():
            if sid in self._learned or sid not in self._seen:
                continue
            self._learned.add(sid)
            alone, pressure = self._seen[sid]
            self._line.points.append((alone, pressure, float(price)))

    def _alone(
        self, obs: Observation, store_id: int | None, zone_names: Sequence[str], odds: dict[int, float]
    ) -> float:
        """Customers a store has on its own (equal ratings), its zones' rivals counted by their odds."""
        zones = store_zones(obs, store_id, zone_names)
        if not zones:
            return self._appeal(obs, -1)
        out = 0.0
        for zid in zones:
            zone = obs.zones.get(zid)
            if zone is None:
                continue
            others = 0.0
            for sid in zone.store_ids:
                if sid == store_id or sid not in obs.stores:
                    continue
                if obs.stores[sid].owner is not None:
                    others += 1.0
                elif sid not in obs.auctioned_store_ids:
                    others += odds.get(sid, 0.0)
            out += zone.population / (1.0 + others)
        return out

    def _pressure(self, obs: Observation) -> float:
        """Rival slots still open per store still to be auctioned."""
        left = sum(
            1 for sid, st in obs.stores.items() if sid not in obs.auctioned_store_ids and st.owner is None
        )
        return self.rival_open_slots(obs) / max(1.0, float(left))

    def _price_model(
        self, obs: Observation, odds: dict[int, float]
    ) -> tuple[tuple[float, float, float], float]:
        """Coefficients of the price line and its residual spread. Assumed points before data: a
        store of typical customers fetches 30% of the budget while slots are plentiful, nothing once
        nobody has a slot left."""
        rules = obs.auction
        budget = float(rules.starting_balance) if rules else float(obs.balance)
        unsold = [
            sid for sid, s in obs.stores.items() if sid not in obs.auctioned_store_ids and s.owner is None
        ]
        typical = statistics.median([self._alone(obs, sid, (), odds) for sid in unsold]) if unsold else 100.0
        start = max(0.3, self._pressure(obs))
        w = self.prior_weight
        prior = [
            (0.0, start, 0.02 * budget, w),
            (typical, start, self.prior_price * budget, w),
            (typical, 0.0, 0.0, w),
        ]
        coef, spread = self._line.fit(prior, self.decay)
        return coef, max(spread, 0.05 * budget)

    @staticmethod
    def _predict(coef: tuple[float, float, float], customers: float, pressure: float) -> float:
        a, b, c = coef
        return max(1.0, a + b * customers + c * pressure)

    # ================================================================== the plan

    def _lots(self, obs: Observation, odds: dict[int, float]) -> tuple[dict[int, _Lot], list[_Lot]]:
        """The stores on offer now, and the most promising stores still to come (stand-ins for the
        ones whose zones are not published yet)."""
        coef, spread = self._price_model(obs, odds)
        pressure = self._pressure(obs)
        later_pressure = pressure * self.later_pressure
        now: dict[int, _Lot] = {}
        for rnd in obs.open_rounds:
            if rnd.store_id is None:
                continue
            alone = self._alone(obs, rnd.store_id, rnd.zone_names, odds)
            zones = tuple(store_zones(obs, rnd.store_id, rnd.zone_names))
            price = max(rnd.high_bid + 1.0, self._predict(coef, alone, pressure))
            now[rnd.round_id] = _Lot(rnd.store_id, zones, alone, price, spread)
        open_ids = {lot.key for lot in now.values()}
        later: list[_Lot] = []
        unseen = 0
        for sid, s in obs.stores.items():
            if sid in obs.auctioned_store_ids or s.owner is not None or sid in open_ids:
                continue
            if s.zone_ids is None:
                unseen += 1
                continue
            alone = self._alone(obs, sid, (), odds)
            price = self._predict(coef, alone, later_pressure)
            later.append(_Lot(sid, tuple(sorted(s.zone_ids)), alone, price, spread))
        if unseen:
            typical = self._typical_zone_size(obs)
            shares = sorted((z.population / typical for z in obs.zones.values()), reverse=True)
            for k in range(min(unseen, 4)):  # the best few unseen stores, as quantiles of zone shares
                alone = shares[min(len(shares) - 1, k * max(1, len(shares) // 4))] if shares else 0.0
                later.append(_Lot(-1 - k, (), alone, self._predict(coef, alone, later_pressure), spread))
        later.sort(key=lambda lot: -lot.alone)
        return now, later[: self.candidates]

    def _evaluate(self, obs: Observation) -> dict[int, tuple[int | None, float, bool, float]]:
        """For every open round: (amount to bid at the final call, plan value with it, whether it is in
        the plan, and the price at which buying it would be exactly as good as the best plan)."""
        key = (
            obs.rounds_closed,
            obs.balance,
            len(obs.my_store_ids),
            tuple((r.round_id, r.high_bid, r.leader) for r in obs.open_rounds),
        )
        if self._cache is not None and self._cache[0] == key:
            return self._cache[1]  # type: ignore[return-value]
        out: dict[int, tuple[int | None, float, bool, float]] = {}
        self._cache = (key, out)
        rules = obs.auction
        slots = self.slots_left(obs)
        if rules is None or slots <= 0:
            return out
        odds = self._odds(obs)
        ticks = Horizon.of(obs, self.prior_ticks).remaining(obs.tick)
        cost = self.cheapest_price(obs) * 1.03
        per_customer = peak_profit_per_customer(obs.params, obs.wholesale_mean, cost) * max(0.0, ticks - 2.0)
        if per_customer <= 0:
            return out
        danger = self.owned(obs) == 0 and self._danger(obs)
        # Even a store that saves us from ending without one is worthless without cash for its stock.
        share = self.floor_reserve if danger else self.reserve_share
        reserve = share * rules.starting_balance
        spendable = max(0.0, obs.balance - reserve)
        now, later = self._lots(obs, odds)
        base = self._portfolio(obs, (), odds)
        # "There are other properties of that colour": a store still to come is as sure as the chance
        # of landing it or one of the stores about as good, each bid at the planned margin.
        win = 0.5 * (1.0 + math.erf(self.safety_z / math.sqrt(2.0)))
        trusts: dict[int, float] = {}
        for lot in later:
            alike = sum(1 for other in later if other.alone >= self.alike * lot.alone)
            trusts[lot.key] = max(self.future_trust, 1.0 - (1.0 - win) ** alike)

        def worth(lots: Sequence[_Lot]) -> float:
            return (self._portfolio(obs, lots, odds) - base) * per_customer

        def plan_value(lots: Sequence[_Lot], current: _Lot | None, paid: float) -> float:
            """Value of holding ``lots`` (one of them possibly the store on offer, bought at ``paid``):
            customers' worth less prices, stores still to come trusted only in part."""
            cash = spendable - paid
            total = worth(lots) - paid
            for lot in lots:
                if lot is current:
                    continue
                if lot.price > cash:
                    return -math.inf
                cash -= lot.price
                total -= lot.price
            future = [lot for lot in lots if lot is not current]
            if future:
                # The uncertain part: what the plan adds through stores not yet won.
                held = worth([lot for lot in lots if lot is current]) - paid if current is not None else 0.0
                trust = statistics.fmean(trusts.get(lot.key, self.future_trust) for lot in future)
                total = held + trust * (total - held)
            return total

        # Best plan without anything on offer now.
        best_without = 0.0
        for i, x in enumerate(later):
            best_without = max(best_without, plan_value([x], None, 0.0))
            if slots >= 2:
                for y in later[i + 1 :]:
                    best_without = max(best_without, plan_value([x, y], None, 0.0))
        dnq_cost = self.dnq_share * rules.starting_balance if danger else 0.0
        best_overall = best_without
        plans: dict[int, float] = {}
        for rid, lot in now.items():
            best = plan_value([lot], lot, lot.price)
            if slots >= 2:
                for y in later:
                    best = max(best, plan_value([lot, y], lot, lot.price))
            plans[rid] = best
            best_overall = max(best_overall, best)
        ceiling = rival_cash_ceiling(obs)
        for rid, value in plans.items():
            lot = now[rid]
            # The most we would pay: until the plan with this store stops beating the best without it.
            limit = lot.price + value - best_without + dnq_cost
            target = lot.price + (self.danger_z if danger else self.safety_z) * lot.spread
            amount = min(target, limit, spendable)
            if ceiling > 0:
                amount = min(amount, ceiling + 1.0)
            in_plan = value >= best_overall - self.tolerance * abs(best_overall) or danger
            rnd = next(r for r in obs.open_rounds if r.round_id == rid)
            bid = int(amount) if in_plan and amount > rnd.high_bid else None
            out[rid] = (bid, value, in_plan, lot.price - (best_overall - value))
        return out

    def _danger(self, obs: Observation) -> bool:
        rounds = sum(1 for sid in obs.stores if sid not in obs.auctioned_store_ids)
        storeless = sum(
            1
            for _, slots, _ in teams_with_slots(obs)
            if obs.auction and slots == obs.auction.max_stores_per_team
        )
        # Patient bots wait for the same cheap late stores: the first store is secured while there
        # are still a few stores left for every team that has none.
        return rounds <= max(3.0, self.danger_ratio * (storeless + 1))

    # ================================================================== bidding

    def _note(self, obs: Observation, rnd: RoundInfo) -> None:
        if rnd.store_id is not None and rnd.store_id not in self._seen:
            alone = self._alone(obs, rnd.store_id, rnd.zone_names, self._odds(obs))
            self._seen[rnd.store_id] = (alone, self._pressure(obs))

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if obs.auction is None or self.slots_left(obs) <= 0:
            return None
        self._learn(obs)
        self._note(obs, rnd)
        if rnd.leader == obs.me:
            return None
        plans = self._evaluate(obs)
        if final:
            ranked = sorted(
                (
                    r
                    for r in obs.open_rounds
                    if r.leader != obs.me and plans.get(r.round_id, (None,))[0] is not None
                ),
                key=lambda r: -plans[r.round_id][1],
            )
            if not ranked or ranked[0].round_id != rnd.round_id:
                return None
            amount = plans[rnd.round_id][0]
            return None if amount is None else self.legal_bid(obs, rnd, amount)
        return self._push(obs, rnd, plans)

    def _push(
        self, obs: Observation, rnd: RoundInfo, plans: dict[int, tuple[int | None, float, bool, float]]
    ) -> int | None:
        """An early, visible bid on a store we do not plan to buy, which a rich rival is set to snipe:
        it raises what the sniper pays, and is never above the price at which winning the store would
        be as good for us as our own plan."""
        if rnd.store_id is None or rnd.store_id in self._pushed:
            return None
        plan = plans.get(rnd.round_id)
        if plan is None or plan[2]:
            return None  # a store we want is bid on at the final call, where nobody can answer
        odds = self._odds(obs)
        coef, _ = self._price_model(obs, odds)
        alone = self._alone(obs, rnd.store_id, rnd.zone_names, odds)
        unsold = [
            sid for sid, s in obs.stores.items() if sid not in obs.auctioned_store_ids and s.owner is None
        ]
        best = max((self._alone(obs, sid, (), odds) for sid in unsold), default=alone)
        if best <= 0 or alone < self.push_min_quality * best:
            return None
        predicted = self._predict(coef, alone, self._pressure(obs))
        if rival_cash_ceiling(obs) < predicted:
            return None  # nobody can snipe it at that price
        # Never above the price at which winning it would be as good as our own plan.
        amount = min(self.push_share * predicted, plan[3])
        bid = self.legal_bid(obs, rnd, amount)
        if bid is not None:
            self._pushed.add(rnd.store_id)
        return bid

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        out: list[Action] = []
        for sid in obs.my_store_ids:
            own = obs.own.get(sid)
            if own is not None and own.stock <= 0:
                out += self.set_price(obs, sid, self.closed(obs))
        return out

    # ================================================================== running the stores

    def _rating_change(
        self, obs: Observation, rows: Sequence[ZoneRow], price: int, stock: int
    ) -> tuple[int, float]:
        """(units sold, rating change) at ``price`` with ``stock`` on the shelf, from the zone averages
        inferred so far (the rivals' level is treated as fixed for one tick)."""
        wanted = willing_per_zone(rows, price, obs)
        willing = sum(wanted)
        sold = min(willing, stock)
        change = fulfillment_delta(willing, sold, obs.params)
        if sold > 0:
            by_zone = allocate_stock(sold, wanted)
            for row, units in zip(rows, by_zone, strict=True):
                if not row.rival_ids or units <= 0:
                    continue
                avg = self._avg.get(row.zone_id)
                if avg is None:
                    cost = self.cheapest_price(obs)
                    avg = (reservation(obs) + cost) / 2.0
                change += (units / sold) * ((avg - price) / avg) * obs.params.rating_delta_scale
        return sold, change

    def _rating_worth(
        self, obs: Observation, rows: Sequence[ZoneRow], rating: float, cost: float, left: float, robbed: bool
    ) -> float:
        if left <= self.endgame_ticks:
            return 0.0
        slope = rating_share_slope(rows, rating)
        per_customer = peak_profit_per_customer(obs.params, obs.wholesale_mean, cost)
        worth = slope * per_customer * min(left - self.endgame_ticks, self.horizon) * self.persistence
        return worth * (1.0 + self.robber_boost) if robbed else worth

    def _leader_zones(self, obs: Observation) -> set[int]:
        """Zones where the current leader holds a store, while it is clearly ahead of us."""
        if not obs.standings:
            return set()
        leader = max(obs.standings, key=lambda s: s.score)
        if leader.team == obs.me:
            return set()
        mine = next((s.score for s in obs.standings if s.team == obs.me), 0)
        if leader.score <= mine * (1.0 + self.robber_gap):
            return set()
        zones: set[int] = set()
        for s in obs.stores.values():
            if s.owner == leader.team and s.zone_ids:
                zones.update(s.zone_ids)
        return zones

    def _prices(
        self, obs: Observation, books: dict[int, tuple[list[ZoneRow], int, float, int]], left: float
    ) -> dict[int, int]:
        """Prices for every store: each starts at its most profitable price (or a shut shelf if selling
        a thin stock would cost more rating than it earns); then the rating budget is spent one credit
        of price cut at a time where it buys the most rating worth per credit of profit given up."""
        p = obs.params
        robbed_zones = self._leader_zones(obs)
        state: dict[int, list] = {}
        prices: dict[int, int] = {}
        budget = 0.0
        heap: list[tuple[float, int]] = []
        for sid, (rows, stock, cost, free) in books.items():
            if stock <= 0:
                prices[sid] = self.closed(obs)
                continue
            plan = best_price(
                [r.pool for r in rows],
                stock=stock,
                unit_cost=cost,
                params=p,
                wholesale_mean=obs.wholesale_mean,
                max_price=MAX_RETAIL_PRICE,
            )
            if plan is None:
                prices[sid] = self.closed(obs)
                continue
            rating = obs.stores[sid].rating
            robbed = any(r.zone_id in robbed_zones for r in rows if r.rival_ids)
            worth = self._rating_worth(obs, rows, rating, cost, left, robbed)

            def score(
                price: int,
                rows: list[ZoneRow] = rows,
                stock: int = stock,
                cost: float = cost,
                free: int = free,
                rating: float = rating,
                worth: float = worth,
            ) -> tuple[float, float]:
                sold, change = self._rating_change(obs, rows, price, stock)
                profit = sold * price - cost * max(0, sold - free)
                new = min(p.max_rating, max(p.min_rating, rating + change))
                return profit, worth * (new - rating)

            start = plan[0]
            profit, gain = score(start)
            if profit + gain < 0:  # a thin shelf sold dear hurts the rating more than it earns
                prices[sid] = self.closed(obs)
                continue
            floor = max(1, math.ceil(cost * (1.0 + self.min_margin)))
            budget += self.invest_share * max(0.0, profit)
            state[sid] = [start, profit, gain, score, max(floor, start - self.max_cut)]
            prices[sid] = start
            self._push_step(heap, sid, state[sid])
        while heap and budget > 0:
            ratio, sid = heapq.heappop(heap)
            st = state[sid]
            price, profit, gain, score, floor = st
            if -ratio <= 1.0 or price - 1 < floor:
                continue
            new_profit, new_gain = score(price - 1)
            spend = profit - new_profit
            if spend > budget:
                continue
            budget -= max(0.0, spend)
            st[0], st[1], st[2] = price - 1, new_profit, new_gain
            prices[sid] = price - 1
            self._push_step(heap, sid, st)
        return {sid: self.clamp_price(v) for sid, v in prices.items()}

    def _push_step(self, heap: list[tuple[float, int]], sid: int, st: list) -> None:
        price, profit, gain, score, floor = st
        if price - 1 < floor:
            return
        new_profit, new_gain = score(price - 1)
        spend = profit - new_profit
        benefit = new_gain - gain
        if benefit <= 0:
            return
        ratio = benefit / spend if spend > 1e-9 else 1e9
        heapq.heappush(heap, (-ratio, sid))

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
        for reading in self._watch.read(obs).values():
            for zid, avg in reading.zone_average.items():
                old = self._avg.get(zid)
                self._avg[zid] = avg if old is None else 0.5 * old + 0.5 * avg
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
        books: dict[int, tuple[list[ZoneRow], int, float, int]] = {}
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
            stock = min(own.capacity, own.stock + coming[sid])
            after = arriving(obs, sid, 2, cancelled | retiring)
            free = max(0, stock + after - own.capacity)
            books[sid] = (rows, stock, unit_cost, free)
        prices = self._prices(obs, books, left)
        for sid, price in prices.items():
            acts += self.set_price(obs, sid, price)
        wants: list[tuple[int, int]] = []
        if duration is not None and left > 2:
            full = {sid: (rows, obs.own[sid].capacity, cost, 0) for sid, (rows, _, cost, _) in books.items()}
            open_prices = self._prices(obs, full, left)
            for sid, (rows, stock, _, _) in books.items():
                own = obs.own[sid]
                expected = willing_units(rows, open_prices.get(sid, prices[sid]), obs)
                target = math.ceil(expected * (1.0 + self.cover))
                queued = sum(
                    c.qty
                    for c in obs.contracts
                    if c.store_id == sid and not c.active and c.id not in cancelled
                )
                have = arriving(obs, sid, 2, cancelled | retiring) + queued
                left_after = stock - min(stock, willing_units(rows, prices[sid], obs))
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
