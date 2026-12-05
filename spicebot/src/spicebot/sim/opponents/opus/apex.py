"""``opus-apex``: the first Opus draft, played as it was proposed.

Auction
  * A store is worth money: the customers it adds to the portfolio (rivals are expected to fill
    their open slots) times the profit a customer brings per tick, times the ticks still to play.
  * At the final call nobody can answer a bid, so the round is a sealed-bid, first-price auction.
    Apex learns from the rounds already closed what stores sell for per expected customer and bids
    a little above that for this store, never above a share of the store's worth.
  * Never more than the richest rival that can still buy could pay.
  * Parallel auctions: the final bid goes on the round with the best expected surplus; earlier, a
    modest bid on rounds whose leader leads more rounds than it has free slots, because the server
    gives such a round to the next bidder when the leader fills up elsewhere.
  * A first store is protected: without one and with few rounds left, nearly all the cash.

Shop
  * Where rivals share a zone, the price is an investment in rating: below the zone's average
    (worked out from our own rating changes) until the rating reaches the top, then just under the
    level at which full service still holds it there. Alone in a zone, or near the end, the price
    that earns most.
  * Contracts of the longest legal length on the cheapest suppliers with room, one credit over list
    price where a supplier is nearly full; each contract is replaced before it ends and cancelled
    one tick before its last delivery, which returns two ticks' worth less the penalty.
"""

from __future__ import annotations

import math
import random
import statistics
from collections.abc import Sequence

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
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.sim.opponents.opus.kit import (
    Horizon,
    SalesWatch,
    ZoneRow,
    arriving,
    rival_cash_ceiling,
    sell_out_price,
    store_zones,
    teams_with_slots,
    willing_units,
    zone_rows,
)
from spicebot.strategy.forecast import best_price, peak_profit_per_customer

#: Contract budgets of the server (docs/GAME_RULES.md, section 6).
LIVE_CONTRACT_LIMIT = 256
TOTAL_CONTRACT_LIMIT = 5_000


class OpusApex(BaseOpponent):
    name = "opus-apex"
    description = (
        "Opus draft: money value per store, final-call bids at the learned clearing price, rival-cash "
        "cap, fallback backup bids in parallel auctions, rating-investment pricing, rolled contracts"
    )

    # --- auction
    prior_ticks = 500  # game length assumed while it is unknown (the organizers' hint)
    reserve_share = 0.05  # share of the starting budget kept for the first contracts
    first_share = 0.55  # of spendable cash, for the first of two stores
    value_share = 0.5  # never bid more than this share of a store's money value
    shade_quantile = 0.7  # quantile of learned price-per-customer the final bid aims at
    shade_markup = 1.05  # ... and this much above it
    history = 12  # closed rounds remembered for that
    min_history = 3  # before this many, bid a share of the cap instead
    opening_share = 0.7  # that share
    pick_ratio = 0.8  # skip stores below this share of the best one still to come
    backup_share = 0.5  # backup bids stay under this share of the store's cap
    dnq_share = 0.9  # cash for a first store when ending without one becomes possible
    # --- shop
    undercut = 0.08  # below the zone average while the rating climbs
    hold = 1.06  # above the zone average once the rating is at the top
    top_margin = 0.02  # "at the top" = within this of the maximum rating
    endgame_ticks = 10  # last ticks: the most profitable price, rating no longer matters
    min_margin = 0.15  # never price below cost times (1 + this)
    buffer = 1.05  # units ordered per unit expected to sell
    premium = 1  # credits over list price at a nearly full supplier
    busy_util = 0.85  # "nearly full"
    patience = 2  # cancel a contract stuck in a queue after this many ticks
    min_duration = 3  # shorter contracts cost too much per delivery (unless forced)

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._seen_customers: dict[int, float] = {}
        self._learned: set[int] = set()
        self._ratios: list[float] = []
        self._my_bids: dict[int, int] = {}
        self._batch: tuple[int, ...] = ()
        self._plan_cache: tuple[object, dict[int, tuple[int | None, float]]] | None = None
        self._watch = SalesWatch()
        self._zone_avg: dict[int, float] = {}
        self._queued_since: dict[int, int] = {}
        self._submitted = 0
        self._shut: set[int] = set()

    # ================================================================== valuation

    def _sale_chance(self, obs: Observation) -> float:
        """Chance that a store not yet auctioned ends up with an owner."""
        to_come = sum(1 for sid in obs.stores if sid not in obs.auctioned_store_ids)
        slots = self.rival_open_slots(obs) + max(0, self.slots_left(obs) - 1)
        return min(1.0, slots / max(1, to_come - 1))

    def _typical_zone_size(self, obs: Observation) -> float:
        known = [len(z.store_ids) for z in obs.zones.values() if z.complete]
        if known:
            return statistics.fmean(known)
        return 1.25 * len(obs.stores) / max(1, len(obs.zones))

    def _customers(self, obs: Observation, store_id: int | None, zone_names: Sequence[str]) -> float:
        """Customers this store would add to our portfolio once the auction is over."""
        zones = store_zones(obs, store_id, zone_names)
        if not zones:
            pops = [z.population for z in obs.zones.values()]
            return statistics.fmean(pops) / max(1.0, self._typical_zone_size(obs)) if pops else 0.0
        sale = self._sale_chance(obs)
        typical = self._typical_zone_size(obs)
        total = 0.0
        for zid in zones:
            zone = obs.zones.get(zid)
            if zone is None:
                continue
            mine, others = 0, 0.0
            for sid in zone.store_ids:
                if sid == store_id or sid not in obs.stores:
                    continue
                owner = obs.stores[sid].owner
                if owner == obs.me:
                    mine += 1
                elif owner is not None:
                    others += 1.0
                elif sid not in obs.auctioned_store_ids:
                    others += sale
            if not zone.complete:
                others += max(0.0, typical - len(zone.store_ids) - 1) * sale
            after = zone.population * (1 + mine) / (1 + mine + others)
            before = zone.population * mine / (mine + others) if mine else 0.0
            total += after - before
        return total

    def _per_customer(self, obs: Observation) -> float:
        cost = 1.05 * self.cheapest_price(obs)
        return peak_profit_per_customer(obs.params, obs.wholesale_mean, cost)

    def _value(self, obs: Observation, customers: float) -> float:
        ticks = Horizon.of(obs, self.prior_ticks).remaining(obs.tick)
        return customers * self._per_customer(obs) * max(0.0, ticks - 2)

    # ================================================================== learning prices

    def _learn(self, obs: Observation) -> None:
        for sid, price in obs.closing_prices.items():
            if sid in self._learned or sid not in self._seen_customers:
                continue
            self._learned.add(sid)
            customers = self._seen_customers[sid]
            if price > 0 and customers > 0:
                self._ratios.append(price / customers)
        self._ratios = self._ratios[-self.history :]

    def _predicted_price(self, customers: float) -> float | None:
        if len(self._ratios) < self.min_history:
            return None
        ordered = sorted(self._ratios)
        k = min(len(ordered) - 1, max(0, math.ceil(self.shade_quantile * len(ordered)) - 1))
        return ordered[k] * customers * self.shade_markup

    # ================================================================== auction

    def _rounds_left(self, obs: Observation) -> int:
        return sum(1 for sid in obs.stores if sid not in obs.auctioned_store_ids)

    def _urgent(self, obs: Observation) -> bool:
        if self.owned(obs) > 0:
            return False
        storeless = sum(
            1
            for _, slots, _ in teams_with_slots(obs)
            if obs.auction and slots == obs.auction.max_stores_per_team
        )
        rounds = self._rounds_left(obs)
        return rounds <= 4 or rounds <= storeless + 2

    def _cap(self, obs: Observation, value: float) -> int:
        rules = obs.auction
        assert rules is not None
        spendable = max(0.0, obs.balance - self.reserve_share * rules.starting_balance)
        urgent = self._urgent(obs)
        share = self.first_share if self.owned(obs) == 0 and self.slots_left(obs) >= 2 else 1.0
        cap = share * spendable
        cap = min(cap, self.value_share * value) if not urgent else max(cap, self.dnq_share * obs.balance)
        ceiling = rival_cash_ceiling(obs)
        if ceiling > 0:
            cap = min(cap, ceiling + 1)
        return int(min(cap, obs.balance))

    def _worth_it(self, obs: Observation, store_id: int | None, customers: float) -> bool:
        if self._urgent(obs):
            return True
        to_come = [
            sid
            for sid in obs.stores
            if sid not in obs.auctioned_store_ids and sid != store_id and obs.stores[sid].owner is None
        ]
        slots = max(1, self.slots_left(obs))
        if len(to_come) <= 2 * slots:
            return True
        known = [sid for sid in to_come if obs.stores[sid].zone_ids is not None]
        best = max((self._customers(obs, sid, ()) for sid in known), default=0.0)
        if len(known) < len(to_come):
            best = max(best, self._best_unseen(obs))
        relax = min(1.0, len(to_come) / (4.0 * slots))
        return customers >= self.pick_ratio * relax * best

    def _best_unseen(self, obs: Observation) -> float:
        """The best store whose zones are not published yet could be: one in the most populous zone,
        or one serving it and the next one (a quarter of stores serve two zones), shared as usual."""
        crowd = 1.0 + (self._typical_zone_size(obs) - 1.0) * self._sale_chance(obs)
        shares = sorted((z.population / crowd for z in obs.zones.values()), reverse=True)
        if not shares:
            return 0.0
        return shares[0] + (0.5 * shares[1] if len(shares) > 1 else 0.0)

    def _plan(self, obs: Observation, rnd: RoundInfo) -> tuple[int | None, float]:
        """The final-call bid for ``rnd`` and its expected surplus (value minus price)."""
        if self.slots_left(obs) <= 0 or obs.auction is None:
            return None, 0.0
        customers = self._customers(obs, rnd.store_id, rnd.zone_names)
        if customers <= 0 or not self._worth_it(obs, rnd.store_id, customers):
            return None, 0.0
        value = self._value(obs, customers)
        cap = self._cap(obs, value)
        predicted = self._predicted_price(customers)
        target = cap * self.opening_share if predicted is None else predicted
        amount = int(min(cap, max(rnd.high_bid + 1, target)))
        bid = self.legal_bid(obs, rnd, amount)
        return bid, value - (bid or 0)

    def _plans(self, obs: Observation) -> dict[int, tuple[int | None, float]]:
        key = (
            obs.rounds_closed,
            obs.balance,
            tuple((r.round_id, r.high_bid, r.leader) for r in obs.open_rounds),
            len(obs.my_store_ids),
        )
        if self._plan_cache is not None and self._plan_cache[0] == key:
            return self._plan_cache[1]
        plans = {r.round_id: self._plan(obs, r) for r in obs.open_rounds}
        self._plan_cache = (key, plans)
        return plans

    def _note(self, obs: Observation, rnd: RoundInfo) -> None:
        batch = tuple(sorted(r.round_id for r in obs.open_rounds))
        if batch != self._batch:
            self._batch, self._my_bids = batch, {}
        if rnd.store_id is not None and rnd.store_id not in self._seen_customers:
            self._seen_customers[rnd.store_id] = self._customers(obs, rnd.store_id, rnd.zone_names)

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        self._learn(obs)
        self._note(obs, rnd)
        if self.slots_left(obs) <= 0 or rnd.leader == obs.me:
            return None
        if len(obs.open_rounds) <= 1:
            return self._plan(obs, rnd)[0] if final else None
        plans = self._plans(obs)
        ranked = sorted(
            (r for r in obs.open_rounds if plans[r.round_id][0] is not None and r.leader != obs.me),
            key=lambda r: -plans[r.round_id][1],
        )
        primary = ranked[0] if ranked else None
        if final:
            if primary is None or rnd.round_id != primary.round_id:
                return None
            amount = plans[rnd.round_id][0]
            assert amount is not None
            backups = [v for rid, v in self._my_bids.items() if rid != rnd.round_id]
            if backups and amount <= max(backups):
                amount = self.legal_bid(obs, rnd, max(backups) + 1) or amount
            self._my_bids[rnd.round_id] = amount
            return amount
        return self._backup(obs, rnd, plans, primary)

    def _backup(
        self,
        obs: Observation,
        rnd: RoundInfo,
        plans: dict[int, tuple[int | None, float]],
        primary: RoundInfo | None,
    ) -> int | None:
        """A modest early bid where the leader is likely to be skipped at closing."""
        if primary is not None and rnd.round_id == primary.round_id:
            return None
        leading = sum(1 for r in obs.open_rounds if r.leader == obs.me)
        if leading >= self.slots_left(obs) or rnd.leader is None or plans[rnd.round_id][0] is None:
            return None
        slots = {team: s for team, s, _ in teams_with_slots(obs)}
        cash = {team: c for team, _, c in teams_with_slots(obs)}
        leads = [r for r in obs.open_rounds if r.leader == rnd.leader]
        overcommitted = len(leads) > slots.get(rnd.leader, 0) or sum(r.high_bid for r in leads) > cash.get(
            rnd.leader, 0
        )
        if not overcommitted:
            return None
        customers = self._customers(obs, rnd.store_id, rnd.zone_names)
        cap = self.backup_share * self._cap(obs, self._value(obs, customers))
        if primary is not None and plans[primary.round_id][0] is not None:
            cap = min(cap, plans[primary.round_id][0] - 1)
        step = max(1, int(0.02 * rnd.high_bid))
        amount = self.legal_bid(obs, rnd, min(cap, rnd.high_bid + step))
        if amount is not None:
            self._my_bids[rnd.round_id] = amount
        return amount

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        out: list[Action] = []
        for sid in obs.my_store_ids:
            own = obs.own.get(sid)
            if own is not None and own.stock <= 0:
                out += self.set_price(obs, sid, self.closed(obs))
        return out

    # ================================================================== shop

    def _update_averages(self, obs: Observation) -> None:
        for reading in self._watch.read(obs).values():
            for zid, avg in reading.zone_average.items():
                old = self._zone_avg.get(zid)
                self._zone_avg[zid] = avg if old is None else 0.5 * old + 0.5 * avg

    def _average(self, rows: Sequence[ZoneRow]) -> float | None:
        known = [
            (self._zone_avg[r.zone_id], r.pool) for r in rows if r.rival_ids and r.zone_id in self._zone_avg
        ]
        weight = sum(w for _, w in known)
        if not known or weight <= 0:
            return None
        return sum(a * w for a, w in known) / weight

    def _unit_cost(self, obs: Observation, store_id: int) -> float:
        live = [c for c in obs.contracts if c.store_id == store_id]
        qty = sum(c.qty for c in live)
        if qty:
            return sum(c.price * c.qty for c in live) / qty
        return float(self.cheapest_price(obs))

    def _price(
        self, obs: Observation, store_id: int, rows: list[ZoneRow], stock: int, cost: float, left: float
    ) -> int:
        if stock <= 0:
            return self.closed(obs)
        plan = best_price(
            [r.pool for r in rows],
            stock=stock,
            unit_cost=cost,
            params=obs.params,
            wholesale_mean=obs.wholesale_mean,
            max_price=MAX_RETAIL_PRICE,
        )
        if plan is None:
            return self.closed(obs)
        best = float(plan[0])
        price = best
        contested = any(r.rival_ids for r in rows)
        if contested and left > self.endgame_ticks:
            rating = obs.stores[store_id].rating
            avg = self._average(rows)
            at_top = rating >= obs.params.max_rating - self.top_margin
            if avg is None:
                price = best * (1.0 if at_top else 1.0 - self.undercut)
            else:
                price = min(best, avg * (self.hold if at_top else 1.0 - self.undercut))
        price = max(price, cost * (1.0 + self.min_margin))
        price = max(price, sell_out_price(rows, stock, obs))
        return self.clamp_price(price)

    def _offer(self, sup: SupplierInfo, ranked: Sequence[SupplierInfo]) -> int:
        util = sup.used / sup.capacity if sup.capacity else 1.0
        if util < self.busy_util or self.premium <= 0:
            return sup.price
        dearer = [s.price for s in ranked if s.price > sup.price]
        ceiling = min(dearer) - 1 if dearer else sup.price + self.premium
        return max(sup.price, min(sup.price + self.premium, ceiling))

    def _duration(self, obs: Observation, horizon: Horizon) -> int | None:
        longest = obs.max_contract_duration
        if longest is None or longest < 2:
            return None
        last = horizon.high - obs.tick  # a contract signed now and this long delivers up to the end
        d = min(longest, last)
        if d < 2:
            return None
        return d

    def _roll_pays(self, duration: int, obs: Observation) -> bool:
        if duration < 3:
            return False
        penalty = obs.params.contract_cancel_penalty_percent / 100.0
        return penalty < (duration - 2) / (2 * (duration - 1))

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        self._update_averages(obs)
        horizon = Horizon.of(obs, self.prior_ticks)
        left = horizon.remaining(obs.tick)
        acts: list[Action] = list(self.stale_queued(obs, self.patience, self._queued_since))
        cancelled = {a.contract_id for a in acts if isinstance(a, CancelContract)}
        # The last delivery is worth less than the refund for giving it up (a replacement was ordered
        # a tick ago, when this contract was left out of the coverage).
        for c in obs.contracts:
            if (
                c.id in cancelled
                or not c.active
                or c.end_tick != obs.tick + 1
                or not self._roll_pays(c.duration, obs)
            ):
                continue
            acts.append(CancelContract(c.id))
            cancelled.add(c.id)
        retiring = {
            c.id
            for c in obs.contracts
            if c.active and c.end_tick == obs.tick + 2 and self._roll_pays(c.duration, obs)
        }
        ranked = self.by_price(obs)
        budget = max(0, obs.balance)
        claimed: dict[int, int] = {}
        prices: dict[int, int] = {}
        arrivals: dict[int, int] = {}
        for sid in obs.my_store_ids:
            own = obs.own.get(sid)
            rows = zone_rows(obs, sid)
            if own is None or rows is None:
                # Without our own books or the store's zones nothing can be forecast: keep it shut.
                if sid not in self._shut and (own is None or own.price != self.closed(obs)):
                    acts.append(SetPrice(sid, self.closed(obs)))
                self._shut.add(sid)
                continue
            self._shut.discard(sid)
            cost = self._unit_cost(obs, sid)
            coming = arriving(obs, sid, 1, cancelled)
            stock_next = min(own.capacity, own.stock + coming)
            price = self._price(obs, sid, rows, stock_next, cost, left)
            acts += self.set_price(obs, sid, price)
            prices[sid], arrivals[sid] = price, coming
            if len(obs.contracts) >= LIVE_CONTRACT_LIMIT - 8 or self._submitted >= TOTAL_CONTRACT_LIMIT * 0.9:
                continue
            duration = self._duration(obs, horizon)
            if duration is None:
                continue
            # Demand at the price we would charge with a full shelf.
            open_price = self._price(obs, sid, rows, own.capacity, cost, left)
            target = math.ceil(willing_units(rows, open_price, obs) * self.buffer)
            queued = sum(
                c.qty for c in obs.contracts if c.store_id == sid and not c.active and c.id not in cancelled
            )
            have = arriving(obs, sid, 2, cancelled | retiring) + queued
            left_after = max(0, stock_next - willing_units(rows, price, obs))
            need = target - have - max(0, left_after - target // 4)
            need = min(need, own.capacity - left_after - have)
            if need < max(2, math.ceil(0.05 * target)):
                continue
            orders = self._orders(obs, sid, need, duration, budget, claimed, ranked, retiring)
            budget -= sum(o.cost for o in orders)
            self._submitted += len(orders)
            acts += orders
        self._watch.remember(obs, prices, arrivals)
        return acts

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
        out: list[SubmitContract] = []
        left = need
        # Capacity our own retiring contracts give back next tick can be taken again (we queue first).
        freeing: dict[int, int] = {}
        for c in obs.contracts:
            if c.id in retiring:
                freeing[c.supplier_id] = freeing.get(c.supplier_id, 0) + c.qty
        for sup in ranked:
            if left <= 0:
                break
            room = sup.free + freeing.get(sup.id, 0) - claimed.get(sup.id, 0)
            chunk = min(left, room)
            if chunk <= 0:
                continue
            offer = self._offer(sup, ranked)
            d = duration
            while chunk * offer * d > budget and d > self.min_duration:
                d -= 1
            if chunk * offer * d > budget:
                chunk = budget // max(1, offer * d)
            if chunk <= 0 or d < 2:
                continue
            order = SubmitContract(sup.id, store_id, chunk, offer, d)
            out.append(order)
            budget -= order.cost
            claimed[sup.id] = claimed.get(sup.id, 0) + chunk
            left -= chunk
        return out
