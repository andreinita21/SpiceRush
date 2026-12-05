"""``opus-panther``: every decision is the one with the best expected payoff, from the rules up.

Written from the organizers' rules alone, without SpiceBot's strategies, and tuned only against the
development opponents and copies of itself (never against SpiceBot or the held-out set).

Auction
  * A store is worth the customers it adds to the portfolio (each unsold store of its zones counted
    by its odds of finding an owner, given how many slots are still open and how attractive it is)
    times the profit a customer brings per tick, times the ticks expected to remain.
  * The last moment of a round is a sealed-bid, first-price auction: nobody can answer. What rivals
    pay is learned as it happens: every closing price, relative to the cash rivals still hold, is a
    point on a curve against how good the store was compared with the ones left. That gives a win
    probability for every amount (and a certainty above what the richest rival could pay).
  * Buying now is weighed against keeping the slot: the stores still to come arrive in random order,
    so the value of a free slot is the expected surplus of the first one won among those worth
    trying, computed exactly for that order. Ending without a store costs a heavy penalty (the
    combined standings put such a team below every classified one), which makes the bot bolder the
    fewer chances remain.
  * Cash is kept to stock the shelves from the first tick: an empty shelf in a short game costs more
    than a slightly dearer store.
  * Parallel auctions: one sealed bid at the final call on the round with the best expected payoff;
    at the opening, cheap bids on other good rounds, which win when nobody bids or when the leader
    is skipped at closing because it is full or out of cash (the server then gives the round to the
    next bidder).

Shop
  * Price: the one that maximises this tick's profit plus what the rating change is worth. A rating
    point is worth the extra customers it draws from the rivals of each zone (ratings are public)
    times the profit per customer over the ticks that remain. The rating change for any candidate
    price is computed with the server's formulas; the rivals' average price, which enters it, is
    inferred from our own rating changes. At the top rating only losses count, so the price rises
    to the highest level the rating survives; near the end rating is worth nothing and the price is
    the most profitable one.
  * Supply: forecast sales plus a small cover, on contracts whose cost per delivered unit is lowest
    (long ones, cancelled one tick before their last delivery), from the cheapest suppliers with
    room; at a full supplier our own expiring capacity is retaken with a small premium. While cash
    is short the contracts are shorter rather than the shelves empty.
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
from spicebot.rules.formulas import allocate_stock, demand_fraction, fulfillment_delta, jround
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
from spicebot.strategy.forecast import peak_profit_per_customer

LIVE_CONTRACT_LIMIT = 256
TOTAL_CONTRACT_LIMIT = 5_000
#: Gauss-Legendre nodes and weights on [0, 1] for the random-order integrals (exact for polynomials
#: of degree 15, and the integrands are products of a few linear factors).
_NODES = (
    0.0052995325041750,
    0.0277124884633837,
    0.0671843988060841,
    0.1222977958224985,
    0.1910618777986781,
    0.2709916111713863,
    0.3591982246103705,
    0.4524937450811813,
    0.5475062549188188,
    0.6408017753896295,
    0.7290083888286137,
    0.8089381222013219,
    0.8777022041775016,
    0.9328156011939159,
    0.9722875115366163,
    0.9947004674958250,
)
_WEIGHTS = (
    0.0135762297058770,
    0.0311267619693240,
    0.0475792558412464,
    0.0623144856277669,
    0.0747979944082884,
    0.0845782596975013,
    0.0913017075224618,
    0.0947253052275343,
    0.0947253052275343,
    0.0913017075224618,
    0.0845782596975013,
    0.0747979944082884,
    0.0623144856277669,
    0.0475792558412464,
    0.0311267619693240,
    0.0135762297058770,
)


@dataclass(frozen=True, slots=True)
class _Prospect:
    """A store as a bidding opportunity: its worth to us and how good it is among those left."""

    store_id: int | None
    worth: float
    quality: float  # percentile among the stores not yet auctioned (1 = best)


@dataclass(frozen=True, slots=True)
class _Point:
    quality: float
    ratio: float  # closing price / reference rival cash (0 = nobody bid)
    weight: float


class _Curve:
    """The distribution of the price rivals pay for a store of one quality, as a weighted sample of
    ratios to the reference cash; cumulative weights make every probability a binary search."""

    __slots__ = ("cum", "ratios", "total")

    def __init__(self, pts: Sequence[tuple[float, float]]) -> None:
        ordered = sorted(pts)
        self.ratios = [r for r, _ in ordered]
        self.cum: list[float] = []
        run = 0.0
        for _, w in ordered:
            run += w
            self.cum.append(run)
        self.total = run

    def below(self, ratio: float) -> float:
        """Share of the weight strictly below ``ratio``."""
        i = bisect.bisect_left(self.ratios, ratio)
        return self.cum[i - 1] / self.total if i > 0 and self.total > 0 else 0.0


class OpusPanther(BaseOpponent):
    name = "opus-panther"
    description = (
        "Opus, independent: expected-payoff bids against a learned price curve and the value of a "
        "free slot, liquidity kept for the shelves, rating priced as future customers, cheapest supply"
    )

    # --- auction
    prior_ticks = 500  # game length assumed while it is unknown (the organizers: about 500)
    odds_power = 1.5  # how strongly better stores are more likely to find an owner
    dnq_penalty = 0.6  # cost of ending without a store, as a share of the starting budget
    reserve_ticks = 3.0  # cash kept to stock this many ticks of expected sales
    reserve_cap = 0.25  # ... but never more than this share of the starting budget
    bandwidth = 0.2  # smoothing of the price curve along store quality
    prior_weight = 0.6  # weight of each assumed point before real closing prices
    won_discount = 0.9  # our own winning price says rivals paid less: count it this much
    future_haircut = 1.0  # surplus of later rounds is counted at this share (they are uncertain)
    split_share = 0.75  # with two slots, one future store may take this share of cash
    bid_grid = 24  # evenly spaced candidate amounts per decision (plus the curve's own)
    cash_buckets = 10  # cash levels at which the value of the remaining slot is computed
    anchor_share = 0.25  # opening bids in parallel rounds, as a share of the expected price
    anchor_rounds = 2  # at most this many opening bids per batch
    # --- shop
    horizon_cap = 160.0  # ticks over which a rating gain is assumed to keep paying
    persistence = 1.0  # share of that horizon a gain is worth (rivals react, ratings cap)
    endgame_ticks = 4.0  # the last ticks: price only for profit
    cover = 0.05  # shelf cover kept after a tick's sales, as a share of the sales
    min_margin = 0.05  # never price below cost times (1 + this)
    premium = 1  # credits over list price to retake capacity at a full supplier
    patience = 2  # cancel a contract stuck in a queue after at least this many ticks
    queue_wait = 0.5  # ... or this share of the ticks whose deliveries would equal the penalty
    max_premium = 4  # the most we ever add over a supplier's list price
    calm_runs = 3  # orders served at once before the premium there is lowered
    max_supply_share = 0.6  # never pay more per delivered unit than this share of the reservation price
    full_shelf = 0.85  # a shelf this full, with deliveries above sales, gives contracts back
    trim_min_life = 4  # ... only contracts with more than this many ticks to run
    min_order = 3  # smallest top-up order (units per tick)
    min_top_up = 0.08  # ... and at least this share of the expected sales

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._seen: dict[int, tuple[float, float]] = {}  # store -> (quality, reference cash) at its round
        self._learned: set[int] = set()
        self._points: list[_Point] = []
        self._batch: tuple[int, ...] = ()
        self._anchored: set[int] = set()
        self._cache: tuple[object, dict[int, tuple[int | None, float, float]]] | None = None
        self._opening: tuple[tuple[int, ...], dict[int, tuple[int | None, float, float]]] | None = None
        self._watch = SalesWatch()
        self._last_rows: dict[int, list[ZoneRow]] = {}
        self._rival_price: dict[int, float] = {}  # zone -> sales-weighted price of the rivals
        self._queued_since: dict[int, int] = {}
        self._submitted = 0
        self._shut: set[int] = set()
        self._premium: dict[int, int] = {}  # supplier -> credits over list price it has needed
        self._calm: dict[int, int] = {}
        self._judged: set[int] = set()

    # ================================================================== store valuation

    def _per_customer(self, obs: Observation) -> float:
        return peak_profit_per_customer(obs.params, obs.wholesale_mean, self.cheapest_price(obs) * 1.03)

    def _ticks(self, obs: Observation) -> float:
        return Horizon.of(obs, self.prior_ticks).remaining(obs.tick)

    def _typical_zone_size(self, obs: Observation) -> float:
        known = [len(z.store_ids) for z in obs.zones.values() if z.complete]
        if known:
            return statistics.fmean(known)
        return 1.25 * len(obs.stores) / max(1, len(obs.zones))

    def _appeal(self, obs: Observation, store_id: int | None, typical: float) -> float:
        """Customers a store would have with every store of its zones owned: how attractive it looks."""
        zones = store_zones(obs, store_id)
        if not zones:
            pops = [z.population for z in obs.zones.values()]
            return statistics.fmean(pops) / typical if pops else 0.0
        total = 0.0
        for zid in zones:
            zone = obs.zones.get(zid)
            if zone is not None:
                size = len(zone.store_ids) if zone.complete else max(len(zone.store_ids), typical)
                total += zone.population / max(1.0, size)
        return total

    def _odds(self, obs: Observation) -> dict[int, float]:
        """Chance that each store not yet auctioned ends up with an owner: the open slots are shared
        out by appeal, no store above certainty (water-filling)."""
        future = [
            sid for sid, s in obs.stores.items() if sid not in obs.auctioned_store_ids and s.owner is None
        ]
        if not future:
            return {}
        typical = self._typical_zone_size(obs)
        sales = max(0.0, min(float(self.rival_open_slots(obs) + self.slots_left(obs)), float(len(future))))
        free = {sid: max(1e-6, self._appeal(obs, sid, typical)) ** self.odds_power for sid in future}
        odds = dict.fromkeys(future, 0.0)
        left = sales
        while free and left > 1e-9:
            total = sum(free.values())
            capped = [sid for sid, w in free.items() if left * w / total >= 1.0]
            if not capped:
                for sid, w in free.items():
                    odds[sid] = left * w / total
                break
            for sid in capped:
                odds[sid] = 1.0
                left -= 1.0
                del free[sid]
        return odds

    def _customers(
        self,
        obs: Observation,
        store_id: int | None,
        zone_names: Sequence[str],
        odds: dict[int, float],
        *,
        mine: bool = True,
    ) -> float:
        """Customers the store adds to our portfolio (``mine``), or would have on its own, once the
        auction is over: owned rivals count fully, unsold stores by their odds of finding an owner."""
        typical = self._typical_zone_size(obs)
        zones = store_zones(obs, store_id, zone_names)
        if not zones:
            return self._appeal(obs, None, typical)
        mean_odds = statistics.fmean(odds.values()) if odds else 0.0
        total = 0.0
        for zid in zones:
            zone = obs.zones.get(zid)
            if zone is None:
                continue
            ours, others = 0, 0.0
            for sid in zone.store_ids:
                if sid == store_id or sid not in obs.stores:
                    continue
                owner = obs.stores[sid].owner
                if owner == obs.me and mine:
                    ours += 1
                elif owner is not None:
                    others += 1.0
                else:
                    others += odds.get(sid, 0.0)
            if not zone.complete:
                unseen = typical - len(zone.store_ids) - (0 if store_id in zone.store_ids else 1)
                others += max(0.0, unseen) * mean_odds
            after = zone.population * (1 + ours) / (1 + ours + others)
            before = zone.population * ours / (ours + others) if ours else 0.0
            total += after - before
        return total

    def _quality(self, value: float, pool: Sequence[float]) -> float:
        if not pool:
            return 0.5
        return (sum(1 for v in pool if v < value) + 0.5 * sum(1 for v in pool if v == value)) / len(pool)

    # ================================================================== what rivals pay

    def _reference_cash(self, obs: Observation) -> float:
        cash = sorted((c for _, _, c in teams_with_slots(obs)), reverse=True)
        if not cash:
            return float(obs.auction.starting_balance if obs.auction else max(1, obs.balance))
        top = cash[: max(1, len(cash) // 3)]
        return max(1.0, statistics.fmean(top))

    def _learn(self, obs: Observation) -> None:
        for sid, price in obs.closing_prices.items():
            if sid in self._learned or sid not in self._seen:
                continue
            self._learned.add(sid)
            quality, cash = self._seen[sid]
            ratio = price / cash
            store = obs.stores.get(sid)
            if store is not None and store.owner == obs.me:
                ratio *= self.won_discount  # rivals stayed below our price
            self._points.append(_Point(quality, ratio, 1.0))

    def _curve(self, quality: float) -> _Curve:
        pts: list[tuple[float, float]] = []
        for p in self._points:
            w = p.weight * math.exp(-0.5 * ((p.quality - quality) / self.bandwidth) ** 2)
            if w > 1e-4:
                pts.append((p.ratio, w))
        # Assumed points: dearer stores fetch more; the worst ones often find no bidder at all.
        for q in (0.0, 0.25, 0.5, 0.75, 1.0):
            w = self.prior_weight * math.exp(-0.5 * ((q - quality) / self.bandwidth) ** 2)
            pts.append((0.05 + 0.45 * q**1.5, w))
            if q < 0.5:
                pts.append((0.0, w * (1.0 - 2 * q)))
        return _Curve(pts)

    @staticmethod
    def _win_chance(curve: _Curve, amount: float, cash: float, floor: float, ceiling: int) -> float:
        """P(no rival beats ``amount``), given a rival already bid ``floor`` and none can pay above ``ceiling``."""
        if ceiling > 0 and amount > ceiling:
            return 1.0
        if amount <= floor:
            return 0.0
        below = curve.below(amount / cash)
        if floor <= 0:
            return below
        base = curve.below(floor / cash)
        if base >= 1.0 - 1e-9:
            return 1.0
        return max(0.0, (below - base) / (1.0 - base))

    def _amounts(self, curve: _Curve, cash: float, floor: float, top: float) -> list[int]:
        """Candidate bids: one credit above every price on the curve, an even grid, the extremes."""
        out = {int(floor) + 1, int(top)}
        out.update(int(r * cash) + 1 for r in curve.ratios if floor < r * cash < top)
        step = (top - floor) / self.bid_grid
        out.update(int(floor + step * i) for i in range(1, self.bid_grid))
        return sorted(a for a in out if floor < a <= top)

    # ================================================================== the value of a free slot

    def _slot_value(self, options: Sequence[tuple[float, float]], slots: int, penalty: float) -> float:
        """Expected surplus of the later rounds with ``slots`` free slots.

        ``options`` are (win chance, surplus if won) of every later store, each bid at its best
        amount; stores come in random order. Give each store a uniform arrival time: a store arriving
        at time x finds a slot free if fewer than ``slots`` of the others tried before it were won,
        and each of those came earlier with chance x, independently. Trying the best m stores (by
        expected surplus) is evaluated for every m and the best kept. ``penalty`` is charged if no
        store at all is won."""
        if slots <= 0:
            return 0.0
        ranked = sorted((o for o in options if o[0] > 0 and o[1] > 0), key=lambda o: -o[0] * o[1])[:20]
        best = -penalty
        for m in range(1, len(ranked) + 1):
            chosen = ranked[:m]
            value = 0.0
            for x, wx in zip(_NODES, _WEIGHTS, strict=True):
                probs = [min(0.999999, x * c) for c, _ in chosen]
                none = 1.0
                for q in probs:
                    none *= 1.0 - q
                odds_sum = sum(q / (1.0 - q) for q in probs) if slots > 1 else 0.0
                for (c, s), q in zip(chosen, probs, strict=True):
                    rest_none = none / (1.0 - q)
                    free = rest_none if slots == 1 else rest_none * (1.0 + odds_sum - q / (1.0 - q))
                    value += wx * c * s * free
            miss = 1.0
            for c, _ in chosen:
                miss *= 1.0 - c
            best = max(best, self.future_haircut * value - penalty * miss)
        return best

    # ================================================================== auction decision

    def _reserve(self, obs: Observation, customers: float) -> float:
        """Cash kept back to stock the shelves of a portfolio of ``customers`` from the start."""
        rules = obs.auction
        if rules is None:
            return 0.0
        cost = self.cheapest_price(obs)
        r = reservation(obs)
        price = round((r + cost) / 2) if r > cost else cost
        share = demand_fraction(price, obs.params.demand_elasticity_k, obs.wholesale_mean)
        need = customers * obs.params.demand_per_customer * share * cost * self.reserve_ticks
        return min(need, self.reserve_cap * rules.starting_balance)

    def _danger(self, obs: Observation) -> bool:
        """Ending without a store has become a real possibility."""
        if self.owned(obs) > 0:
            return False
        rounds = sum(1 for sid in obs.stores if sid not in obs.auctioned_store_ids)
        storeless = sum(
            1
            for _, slots, _ in teams_with_slots(obs)
            if obs.auction is not None and slots == obs.auction.max_stores_per_team
        )
        return rounds <= max(3, storeless + 2)

    def _decide(self, obs: Observation) -> dict[int, tuple[int | None, float, float]]:
        """For every open round: (amount to bid at the final call or None, expected payoff of that
        bid over keeping the slot, expected clearing price)."""
        key = (
            obs.rounds_closed,
            obs.balance,
            len(obs.my_store_ids),
            tuple((r.round_id, r.high_bid, r.leader) for r in obs.open_rounds),
        )
        if self._cache is not None and self._cache[0] == key:
            return self._cache[1]
        out: dict[int, tuple[int | None, float, float]] = {}
        self._cache = (key, out)
        rules = obs.auction
        slots = self.slots_left(obs)
        if rules is None or slots <= 0:
            return out
        odds = self._odds(obs)
        per_customer = self._per_customer(obs) * max(0.0, self._ticks(obs) - 2.0)
        open_ids = {r.store_id for r in obs.open_rounds if r.store_id is not None}
        unsold = [
            sid for sid, s in obs.stores.items() if sid not in obs.auctioned_store_ids and s.owner is None
        ]
        alone = {sid: self._customers(obs, sid, (), odds, mine=False) for sid in unsold}
        pool = list(alone.values())
        cash_ref = self._reference_cash(obs)
        ceiling = rival_cash_ceiling(obs)
        penalty = self.dnq_penalty * rules.starting_balance if self.owned(obs) == 0 else 0.0

        # Later stores: their worth, curve and the best surplus reachable under any cash cap.
        later: list[tuple[list[int], list[float], list[float]]] = []  # (amounts, chance, gain) prefix-best
        for sid in unsold:
            if sid in open_ids:
                continue
            worth = self._customers(obs, sid, (), odds) * per_customer
            if worth <= 0:
                continue
            curve = self._curve(self._quality(alone[sid], pool))
            amounts = self._amounts(curve, cash_ref, 0.0, min(float(obs.balance), worth))
            best_c, best_g, chances, gains = 0.0, 0.0, [], []
            for a in amounts:
                c = self._win_chance(curve, a, cash_ref, 0.0, ceiling)
                g = c * (worth - a)
                if g > best_g:
                    best_c, best_g = c, g
                chances.append(best_c)
                gains.append(best_g)
            if amounts:
                later.append((amounts, chances, gains))

        def options(cash: float, k: int) -> list[tuple[float, float]]:
            cap = cash if k <= 1 else cash * self.split_share
            out_: list[tuple[float, float]] = []
            for amounts, chances, gains in later:
                i = bisect.bisect_right(amounts, cap) - 1
                if i >= 0 and chances[i] > 0:
                    out_.append((chances[i], gains[i] / chances[i]))
            return out_

        best_worth = max((self._customers(obs, sid, (), odds) for sid in open_ids), default=0.0)
        owned = sum(self._customers(obs, sid, (), {}, mine=False) for sid in obs.my_store_ids)
        reserve = self._reserve(obs, owned + best_worth)
        danger = penalty > 0 and self._danger(obs)
        spendable = float(obs.balance) if danger else max(0.0, obs.balance - reserve)
        keep = self._slot_value(options(spendable, slots), slots, penalty)
        grid = [spendable * i / self.cash_buckets for i in range(self.cash_buckets + 1)]
        after = (
            [self._slot_value(options(g, slots - 1), slots - 1, 0.0) for g in grid]
            if slots > 1
            else [0.0] * len(grid)
        )

        def after_win(cash_left: float) -> float:
            if slots <= 1 or spendable <= 0:
                return 0.0
            pos = max(0.0, min(float(self.cash_buckets), cash_left / spendable * self.cash_buckets))
            i = min(self.cash_buckets - 1, int(pos))
            return after[i] + (after[i + 1] - after[i]) * (pos - i)

        for rnd in obs.open_rounds:
            sid = rnd.store_id
            worth = self._customers(obs, sid, rnd.zone_names, odds) * per_customer
            standalone = alone.get(sid) if sid is not None else None
            if standalone is None:
                standalone = self._customers(obs, sid, rnd.zone_names, odds, mine=False)
            curve = self._curve(self._quality(standalone, pool))
            floor = float(rnd.high_bid) if rnd.leader not in (None, obs.me) else 0.0
            top = min(spendable, float(obs.balance))
            if ceiling > 0:
                top = min(top, ceiling + 1.0)
            best: tuple[int | None, float, float] = (None, 0.0, 0.0)
            expected_price = 0.0
            for a in self._amounts(curve, cash_ref, floor, top):
                chance = self._win_chance(curve, a, cash_ref, floor, ceiling)
                if chance <= 0:
                    continue
                if expected_price == 0.0 and chance >= 0.5:
                    expected_price = float(a)
                payoff = chance * (worth - a + after_win(spendable - a) - keep)
                if payoff > best[1]:
                    best = (a, payoff, 0.0)
            out[rnd.round_id] = (best[0], best[1], expected_price or float(best[0] or 0))
        return out

    def _note(self, obs: Observation, rnd: RoundInfo) -> None:
        batch = tuple(sorted(r.round_id for r in obs.open_rounds))
        if batch != self._batch:
            self._batch, self._anchored, self._opening = batch, set(), None
        if rnd.store_id is not None and rnd.store_id not in self._seen:
            odds = self._odds(obs)
            unsold = [
                sid for sid, s in obs.stores.items() if sid not in obs.auctioned_store_ids and s.owner is None
            ]
            mine = self._customers(obs, rnd.store_id, rnd.zone_names, odds, mine=False)
            pool = [self._customers(obs, sid, (), odds, mine=False) for sid in unsold]
            self._seen[rnd.store_id] = (self._quality(mine, pool), self._reference_cash(obs))

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if obs.auction is None or self.slots_left(obs) <= 0:
            return None
        self._learn(obs)
        self._note(obs, rnd)
        if rnd.leader == obs.me:
            return None
        if final:
            plans = self._decide(obs)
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
        if len(obs.open_rounds) <= 1:
            return None
        return self._anchor(obs, rnd)

    def _anchor(self, obs: Observation, rnd: RoundInfo) -> int | None:
        """An opening bid in a parallel round: cheap, so that the round is ours if nobody else wants
        it or if whoever outbids us is skipped at closing (full or out of cash)."""
        if rnd.round_id in self._anchored or len(self._anchored) >= self.anchor_rounds:
            return None
        if self._opening is None or self._opening[0] != self._batch:
            self._opening = (self._batch, dict(self._decide(obs)))
        plans = self._opening[1]
        ranked = sorted((rid for rid, p in plans.items() if p[0] is not None), key=lambda rid: -plans[rid][1])
        if not ranked or rnd.round_id == ranked[0] or rnd.round_id not in ranked:
            return None  # the best round is bid on at the final call, where nobody can answer
        leading = sum(1 for r in obs.open_rounds if r.leader == obs.me)
        if leading >= self.slots_left(obs):
            return None
        plan, primary = plans[rnd.round_id], plans[ranked[0]]
        if self.slots_left(obs) < 2 and plan[1] < 0.8 * primary[1]:
            return None  # with one slot an anchor could cost the better round
        amount = max(rnd.high_bid + 1, int(self.anchor_share * plan[2]))
        if primary[0] is not None:
            amount = min(amount, int(primary[0]) - 1)
        bid = self.legal_bid(obs, rnd, amount)
        if bid is not None:
            self._anchored.add(rnd.round_id)
        return bid

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        out: list[Action] = []
        for sid in obs.my_store_ids:
            own = obs.own.get(sid)
            if own is not None and own.stock <= 0:
                out += self.set_price(obs, sid, self.closed(obs))
        return out

    # ================================================================== shop: what rivals charge

    def _update_rivals(self, obs: Observation) -> None:
        readings = self._watch.read(obs)
        for sid, reading in readings.items():
            rows = self._last_rows.get(sid)
            if not rows:
                continue
            for row, sold in zip(rows, reading.sold_by_zone, strict=False):
                avg = reading.zone_average.get(row.zone_id)
                if avg is None:
                    continue
                rival_price = self._solve_rival_price(obs, row, sold, reading.price, avg)
                if rival_price is None:
                    continue
                old = self._rival_price.get(row.zone_id)
                self._rival_price[row.zone_id] = rival_price if old is None else 0.4 * old + 0.6 * rival_price

    def _rival_pool(self, obs: Observation, row: ZoneRow) -> int:
        return jround(max(0, row.population - row.customers) * obs.params.demand_per_customer)

    def _solve_rival_price(
        self, obs: Observation, row: ZoneRow, sold: int, price: int, avg: float
    ) -> float | None:
        """The rivals' sales-weighted price that, with our ``sold`` units at ``price``, gives ``avg``."""
        pool = self._rival_pool(obs, row)
        if pool <= 0:
            return None
        if sold <= 0:
            return avg
        best, err = None, math.inf
        top = math.ceil(reservation(obs))
        for p in range(1, max(2, top)):
            units = jround(pool * demand_fraction(p, obs.params.demand_elasticity_k, obs.wholesale_mean))
            if units <= 0:
                continue
            implied = (sold * price + units * p) / (sold + units)
            e = abs(implied - avg)
            if e < err:
                best, err = float(p), e
        return best

    # ================================================================== shop: price

    def _rating_value(
        self, obs: Observation, rows: Sequence[ZoneRow], rating: float, cost: float, left: float
    ) -> float:
        """Credits one rating point is worth: extra customers from the zones' rivals, times the
        profit per customer and tick, over the ticks it keeps paying."""
        if left <= self.endgame_ticks:
            return 0.0
        slope = rating_share_slope(rows, rating)
        per_customer = peak_profit_per_customer(obs.params, obs.wholesale_mean, cost)
        horizon = min(left - self.endgame_ticks, self.horizon_cap)
        return slope * per_customer * horizon * self.persistence

    def _price_delta(
        self, obs: Observation, rows: Sequence[ZoneRow], price: int, sold_by_zone: Sequence[int]
    ) -> float:
        total = sum(sold_by_zone)
        if total <= 0:
            return 0.0
        delta = 0.0
        for row, sold in zip(rows, sold_by_zone, strict=True):
            if not row.rival_ids or sold <= 0:
                continue
            rival_price = self._rival_price.get(row.zone_id)
            if rival_price is None:
                rival_price = self._default_rival_price(obs)
            pool = self._rival_pool(obs, row)
            units = jround(
                pool * demand_fraction(round(rival_price), obs.params.demand_elasticity_k, obs.wholesale_mean)
            )
            if units <= 0:
                continue
            avg = (sold * price + units * rival_price) / (sold + units)
            if avg <= 0:
                continue
            delta += (sold / total) * ((avg - price) / avg) * obs.params.rating_delta_scale
        return delta

    def _default_rival_price(self, obs: Observation) -> float:
        cost = self.cheapest_price(obs)
        return (reservation(obs) + cost) / 2.0

    def _choose_price(
        self,
        obs: Observation,
        store_id: int,
        rows: list[ZoneRow],
        stock: int,
        cost: float,
        left: float,
        free_units: int = 0,
    ) -> int:
        """The price with the best payoff: this tick's profit plus the worth of the rating change.
        ``free_units`` are units that would be thrown away if not sold (the shelf cannot take the
        next delivery otherwise): selling them costs nothing."""
        if stock <= 0:
            return self.closed(obs)
        r = reservation(obs)
        top = max(1, math.ceil(r))
        floor = max(1, math.ceil(cost * (1.0 + self.min_margin)))
        if floor >= top:
            return self.closed(obs)
        rating = obs.stores[store_id].rating
        p = obs.params
        value = self._rating_value(obs, rows, rating, cost, left)
        # A shut shelf (nobody willing to buy) sells nothing and leaves the rating where it is.
        best_price, best_score = self.closed(obs), 0.0
        for price in range(floor, top + 1):
            wanted = willing_per_zone(rows, price, obs)
            willing = sum(wanted)
            if willing <= 0:
                break
            sold = min(willing, stock)
            score = sold * price - cost * max(0, sold - free_units)
            if value > 0:
                by_zone = allocate_stock(sold, wanted) if willing else [0] * len(rows)
                change = fulfillment_delta(willing, sold, p) + self._price_delta(obs, rows, price, by_zone)
                new = min(p.max_rating, max(p.min_rating, rating + change))
                score += value * (new - rating)
            if score > best_score + 1e-9:
                best_price, best_score = price, score
        return self.clamp_price(best_price)

    # ================================================================== shop: supply

    def _supply_cost(self, obs: Observation) -> tuple[float, SupplierInfo | None]:
        ranked = [s for s in self.by_price(obs) if s.free > 0]
        if not ranked:
            ranked = self.by_price(obs)
        if not ranked:
            return 0.0, None
        return float(ranked[0].price), ranked[0]

    def _duration(self, obs: Observation, horizon: Horizon) -> int | None:
        longest = obs.max_contract_duration
        if longest is None or longest < 2:
            return None
        d = min(longest, horizon.high - obs.tick)
        return d if d >= 2 else None

    def _cancel_pays(self, duration: int, obs: Observation) -> bool:
        return cost_per_delivery(
            duration, obs.params.contract_cancel_penalty_percent, cancel_early=True
        ) < cost_per_delivery(duration, obs.params.contract_cancel_penalty_percent, cancel_early=False)

    def _stale(self, obs: Observation) -> list[CancelContract]:
        """Cancel contracts stuck in a supplier queue. Cancelling a queued contract returns all but the
        penalty; each tick of waiting loses one delivery. So a long contract is worth waiting for
        (until its lost deliveries would match the penalty), a short one is not."""
        live = {c.id for c in obs.contracts}
        for cid in [k for k in self._queued_since if k not in live]:
            del self._queued_since[cid]
        penalty = obs.params.contract_cancel_penalty_percent / 100.0
        out: list[CancelContract] = []
        for c in obs.contracts:
            if c.active:
                self._queued_since.pop(c.id, None)
                continue
            since = self._queued_since.setdefault(c.id, obs.tick)
            patience = max(self.patience, round(self.queue_wait * penalty * c.duration))
            if obs.tick - since >= patience or c.end_tick - obs.tick <= 2:
                out.append(CancelContract(c.id))
        return out

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        self._update_rivals(obs)
        self._learn_queues(obs)
        horizon = Horizon.of(obs, self.prior_ticks)
        left = horizon.remaining(obs.tick)
        acts: list[Action] = list(self._stale(obs))
        cancelled = {a.contract_id for a in acts if isinstance(a, CancelContract)}
        for c in obs.contracts:
            if c.id in cancelled or not c.active or c.end_tick != obs.tick + 1:
                continue
            if self._cancel_pays(c.duration, obs):
                acts.append(CancelContract(c.id))
                cancelled.add(c.id)
        retiring = {
            c.id
            for c in obs.contracts
            if c.active and c.end_tick == obs.tick + 2 and self._cancel_pays(c.duration, obs)
        }
        ranked = self.by_price(obs)
        min_list = float(ranked[0].price) if ranked else 0.0
        claimed: dict[int, int] = {}
        prices: dict[int, int] = {}
        arrivals: dict[int, int] = {}
        self._last_rows = {}
        duration = self._duration(obs, horizon)
        replenish = duration is not None and left > 2
        wants: list[tuple[int, int, float]] = []  # (store, units per tick to order, offer guess)
        for sid in obs.my_store_ids:
            own = obs.own.get(sid)
            rows = zone_rows(obs, sid)
            if own is None or rows is None:
                if sid not in self._shut and (own is None or own.price != self.closed(obs)):
                    acts.append(SetPrice(sid, self.closed(obs)))
                self._shut.add(sid)
                continue
            self._shut.discard(sid)
            self._last_rows[sid] = rows
            coming = arriving(obs, sid, 1, cancelled)
            stock_next = min(own.capacity, own.stock + coming)
            after = arriving(obs, sid, 2, cancelled | retiring)
            overflow = max(0, stock_next + after - own.capacity)
            supply_price, _ = self._supply_cost(obs)
            d_eff = (
                cost_per_delivery(duration, obs.params.contract_cancel_penalty_percent, cancel_early=True)
                if duration
                else 1.0
            )
            unit_cost = supply_price * min(d_eff, 2.0) if replenish else min_list
            price = self._choose_price(obs, sid, rows, stock_next, unit_cost, left, overflow)
            acts += self.set_price(obs, sid, price)
            prices[sid], arrivals[sid] = price, coming
            if not replenish or duration is None:
                continue
            # The price we would charge with a full shelf sets the sales to supply.
            open_price = self._choose_price(obs, sid, rows, own.capacity, unit_cost, left)
            expected = willing_units(rows, open_price, obs)
            target = math.ceil(expected * (1.0 + self.cover))
            queued = sum(
                c.qty for c in obs.contracts if c.store_id == sid and not c.active and c.id not in cancelled
            )
            have = arriving(obs, sid, 2, cancelled | retiring) + queued
            sells_next = min(stock_next, willing_units(rows, price, obs))
            left_after = stock_next - sells_next
            spare = max(0, left_after - math.ceil(self.cover * expected))
            need = target - have - spare
            need = min(need, own.capacity - left_after - have)
            if need >= max(self.min_order, math.ceil(self.min_top_up * expected)):
                wants.append((sid, need, supply_price))
            elif stock_next >= self.full_shelf * own.capacity and after > expected:
                # Deliveries keep beating sales on a nearly full shelf: give back what overflows.
                trims = self._trim(obs, sid, after - expected, cancelled | retiring)
                cancelled |= {t.contract_id for t in trims}
                acts += trims
        if (
            wants
            and len(obs.contracts) < LIVE_CONTRACT_LIMIT - 8
            and self._submitted < TOTAL_CONTRACT_LIMIT * 0.9
        ):
            assert duration is not None
            budget = max(0, obs.balance)
            # Short of cash: every store gets its share, on contracts as long as the cash allows
            # (shorter ones cost more per unit but keep the shelves going), never below three ticks
            # unless that is all the server allows.
            shortest = min(duration, 3)
            cost_at = lambda d: sum(n * p * d for _, n, p in wants)  # noqa: E731
            d = duration
            while d > shortest and cost_at(d) > budget:
                d -= 1
            scale = min(1.0, budget / cost_at(d)) if cost_at(d) > 0 else 0.0
            for sid, need, _ in wants:
                qty = int(need * scale)
                if qty < self.min_order:
                    continue
                orders = self._orders(obs, sid, qty, d, budget, claimed, ranked, retiring)
                budget -= sum(o.cost for o in orders)
                self._submitted += len(orders)
                acts += orders
        self._watch.remember(obs, prices, arrivals)
        return acts

    def _trim(self, obs: Observation, store_id: int, surplus: int, skip: set[int]) -> list[CancelContract]:
        """Cancel active contracts whose deliveries only overflow the shelf, never more than the
        surplus per tick, so that deliveries still cover sales afterwards (no reorder follows). The
        refund keeps four fifths of what is left; an overflowing delivery keeps nothing."""
        out: list[CancelContract] = []
        live = sorted(
            (c for c in obs.contracts if c.store_id == store_id and c.active and c.id not in skip),
            key=lambda c: (-c.qty, -c.end_tick),
        )
        for c in live:
            if c.qty <= surplus and c.end_tick - obs.tick > self.trim_min_life:
                out.append(CancelContract(c.id))
                surplus -= c.qty
        return out

    def _learn_queues(self, obs: Observation) -> None:
        """Learn, per supplier, what it takes to be served at once: an order of ours that waited in
        the queue raises the premium we offer there; a run of orders served at once lowers it."""
        for c in obs.contracts:
            if c.id in self._judged:
                continue
            signed = c.end_tick - c.duration
            sup = c.supplier_id
            if c.active:
                self._judged.add(c.id)
                if c.start_tick == signed + 1:
                    calm = self._calm.get(sup, 0) + 1
                    if calm >= self.calm_runs and self._premium.get(sup, 0) > 0:
                        self._premium[sup] -= 1
                        calm = 0
                    self._calm[sup] = calm
            elif obs.tick >= signed + 1:
                self._judged.add(c.id)
                self._premium[sup] = min(self.max_premium, self._premium.get(sup, 0) + 1)
                self._calm[sup] = 0

    def _offer(self, sup: SupplierInfo) -> int:
        return sup.price + self._premium.get(sup.id, 0)

    def _orders(
        self,
        obs: Observation,
        store_id: int,
        need: int,
        duration: int,
        budget: int,
        claimed: dict[int, int],
        ranked: Sequence[SupplierInfo],
        retiring: set[int],
    ) -> list[SubmitContract]:
        """Orders for ``need`` units per tick, cheapest first by what we would actually pay (list
        price plus the premium each supplier has been found to need)."""
        out: list[SubmitContract] = []
        left = need
        freeing: dict[int, int] = {}
        for c in obs.contracts:
            if c.id in retiring:
                freeing[c.supplier_id] = freeing.get(c.supplier_id, 0) + c.qty
        penalty = obs.params.contract_cancel_penalty_percent
        ceiling = reservation(obs) * self.max_supply_share
        for sup in sorted(ranked, key=lambda s: (self._offer(s), s.id)):
            if left <= 0:
                break
            offer = self._offer(sup)
            if offer > ceiling:
                break
            mine = freeing.get(sup.id, 0)
            room = sup.free + mine - claimed.get(sup.id, 0)
            chunk = min(left, room)
            if chunk <= 0:
                continue
            if mine and sup.free < chunk:
                offer += self.premium  # retake our own capacity ahead of the list-price queue
            d = duration
            # Short of cash: a shorter contract (dearer per unit) rather than an empty shelf.
            while chunk * offer * d > budget and d > 2:
                d -= 1
            if chunk * offer * d > budget:
                chunk = budget // max(1, offer * d)
            if chunk <= 0 or d < 2:
                continue
            if d < duration and cost_per_delivery(d, penalty, cancel_early=True) * offer > ceiling:
                continue
            order = SubmitContract(sup.id, store_id, chunk, offer, d)
            out.append(order)
            budget -= order.cost
            claimed[sup.id] = claimed.get(sup.id, 0) + chunk
            left -= chunk
        return out
