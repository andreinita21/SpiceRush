"""`gemini-carbon`: long-horizon (500-tick) master strategy built on ``EnhancedV2Agent``.

Designed for 500-tick competition games (``strategy.name = "gemini-carbon"``), combining
``enhanced_v2``'s marginal portfolio auction (both ``SEQUENTIAL`` and ``ZONE_PARALLEL``) with six
code-verified 500-tick upgrades, each controlled by its own switch in ``[strategy.gemini-carbon]``:

1. **Shelf-Aware & Secure-Zone Portfolio Valuation + Deterministic Tie-Breaking:**
   Caps what a store is worth in credits (``_store_value``, the ceiling behind ``_worth``) by the
   profit its physical ``shelfCapacity`` can serve, without changing how stores rank, and
   rewards zones locked 100% against rival entry (``secure_zone_worth``), plus deterministic
   ``1..tie_spread`` team-hash credits to break clone/round-number ties.
2. **Early ``FALLBACK`` Seed Traps in ``ZONE_PARALLEL``:**
   When a parallel batch opens and multi-round rival bidders may exhaust store slots or cash on
   higher-bid rounds (``AuctionService.closeRound`` settles highest-bid-first with ``FALLBACK``),
   places a small early seed bid on a store at least as good as the best one still to come (any
   store in the final batch), so a seed that wins never costs a slot a later batch fills better.
   One round at a time, the bid is the full ceiling unless plenty of equal stores remain and the
   closing prices so far show a frugal field.
3. **``zone-stats`` Unclamped Rival Price Tomography (Fixes ``5.0`` Rating-Cap Blindness):**
   When our own store reaches the ``5.0`` rating ceiling, ``AdaptiveAgent`` stops updating
   ``_rival_price``. ``GeminiCarbonAgent`` reads unclamped single-zone rivals' public rating
   movements from ``zone-stats`` to keep tracking live rival prices and surf the ``+8%``
   self-weighted zero-decay boundary up to full monopoly margins.
4. **Uncapped Free Cheap Spice After Tick 1:**
   Once Tick 1's initial supplier rush has settled into ``usedCapacity``, ``sup.free`` is real
   unclaimed capacity; removes artificial ``fair_share_factor`` self-rationing on ``18/19``
   suppliers from ``uncap_free_after_tick`` onward; a contested supplier is offered
   ``cliff_queue_premium`` only right below a price cliff, ``queue_premium`` elsewhere.
5. **Atomic Same-Tick Slot-Handoff Rolling on Full Cheap Suppliers:**
   Because ``SimulationEngine.processSupplierQueue`` runs before ``expireContracts`` and standard
   ``end_tick - 2`` replacement sees ``sup.free == 0`` on our own occupied cheap supplier (causing
   ``adaptive`` to migrate onto ``22-24`` suppliers every 50 ticks), holds full cheap-supplier
   contracts until ``end_tick - 1`` and executes ``CancelContract`` + ``SubmitContract`` on the
   same cheap supplier in one tick while the ``1.25``-tick shelf buffer serves shopping.
6. **Penultimate-Tick (``T - 1``) Cancellation Arbitrage & ``c_min`` Final-Tick Liquidation:**
   On ``tick == playing_ticks - 1`` (when game length is exact), cancels ``QUEUED`` contracts and
   any ``ACTIVE`` contract whose immediate refund exceeds its marginal final-tick revenue + salvage
   contribution, and prices final-tick stock against ``c_min`` salvage cost. Contracts signed
   near the end stop at the last tick, and the last ticks keep no shelf buffer.
"""

from __future__ import annotations

import math
import zlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from spicebot.api.contract import MAX_RETAIL_PRICE, PHASE_PLAYING
from spicebot.config import parse_section, setting
from spicebot.core.model import (
    Action,
    ContractInfo,
    Observation,
    RoundInfo,
    SubmitContract,
)
from spicebot.rules.formulas import (
    FIRST_DELIVERY_AFTER_TICKS,
    SHORTEST_DELIVERING_DURATION,
    allocate_stock,
    contract_refund,
    customers_for,
    demand_fraction,
    demand_pool,
    jround,
    max_contract_duration,
    reservation_price,
)
from spicebot.strategy.adaptive import _EPS, _ROLL_CANCEL_BEFORE_END, _coarse_to_fine, _Memo
from spicebot.strategy.enhanced_v2 import _BARGAIN_RAISE_LIMIT, _MIDDLE, EnhancedV2Agent, EnhancedV2Config
from spicebot.strategy.forecast import best_price, peak_profit_per_customer, zone_pools

#: Minimum positive demand-per-customer guard when translating shelf capacity to customers.
_MIN_DPC_GUARD = 0.05
#: Minimum tolerance in credits when comparing immediate refund vs final-tick hold value.
_ARBITRAGE_MIN_GAIN = 1.0


@dataclass(frozen=True, slots=True)
class GeminiCarbonConfig(EnhancedV2Config):
    shelf_aware_valuation: bool = setting()
    secure_zone_worth: float = setting(ge=1)
    tie_spread: int = setting(ge=0)
    parallel_seed_share: float = setting(ge=0, le=1)
    parallel_seed_bar: float = setting(ge=0)
    seq_shade_min_alike: int = setting(ge=0)
    seq_shade_min_sales: int = setting(ge=0)
    seq_shade_max_price_share: float = setting(ge=0, le=1)
    cliff_queue_premium: int = setting(ge=0)
    cliff_gap: int = setting(ge=1)
    unpressured_free_ratio: float = setting(ge=0)
    rival_tomography: bool = setting()
    uncap_free_after_tick: int = setting(ge=0)
    atomic_slot_roll: bool = setting()
    endgame_arbitrage: bool = setting()
    endgame_exact_duration: bool = setting()
    endgame_drain_ticks: int = setting(ge=0)

    @classmethod
    def from_strategy(cls, strategy: Mapping[str, Any]) -> GeminiCarbonConfig:
        """``[strategy.gemini-carbon]`` (plus env ``gemini_carbon``) over ``enhanced_v2`` over ``adaptive``."""
        merged = {
            **strategy.get("baseline", {}),
            **strategy.get("adaptive", {}),
            **strategy.get("enhanced_v2", {}),
            **strategy.get("gemini-carbon", {}),
            **strategy.get("gemini_carbon", {}),
        }
        return parse_section("strategy.gemini-carbon", cls, merged)


class GeminiCarbonAgent(EnhancedV2Agent):
    name = "gemini-carbon"

    def __init__(self, cfg: GeminiCarbonConfig) -> None:
        super().__init__(cfg)
        self.cfg: GeminiCarbonConfig = cfg
        self._tie_offset: int | None = None
        self._seeded_batches: set[frozenset[int]] = set()
        self._prev_ratings: dict[int, float] = {}
        self._prev_ratings_tick: int = -1
        self._atomic_freed: dict[int, int] = {}

    # ------------------------------------------------------------------ 1. shelf & monopoly valuation

    def _effective_store_customers(self, obs: Observation, store_id: int, raw_customers: float) -> float:
        """Convert raw customer count on ``store_id`` into profit-equivalent unconstrained customers
        when ``shelfCapacity`` binds."""
        if not self.cfg.shelf_aware_valuation or raw_customers <= 0:
            return raw_customers
        store = obs.stores.get(store_id)
        cap = store.capacity if store is not None else None
        if cap is None or cap <= 0 or obs.wholesale_mean <= 0:
            return raw_customers
        dpc = max(_MIN_DPC_GUARD, obs.params.demand_per_customer)
        frac = self._myopic_demand_fraction(obs)
        if frac <= 0 or raw_customers * dpc * frac <= cap:
            return raw_customers
        ticks = obs.playing_ticks if obs.playing_ticks is not None else self.cfg.assumed_ticks
        longest = max_contract_duration(ticks, obs.params.max_contract_duration_fraction)
        # Saturation is judged at the cost we can reach: the cheapest supplier on rolled contracts.
        cheapest = min((s.price for s in obs.suppliers.values()), default=obs.wholesale_mean)
        cost = cheapest * self._overhead(obs, longest)
        per_cust = peak_profit_per_customer(obs.params, obs.wholesale_mean, cost)
        if per_cust <= 0:
            return raw_customers
        pool = demand_pool(round(raw_customers), dpc)
        capped_plan = best_price(
            (pool,),
            stock=cap,
            unit_cost=cost,
            params=obs.params,
            wholesale_mean=obs.wholesale_mean,
            max_price=MAX_RETAIL_PRICE,
        )
        if capped_plan is None:
            return raw_customers
        return min(raw_customers, capped_plan[2] / per_cust)

    def _zone_is_locked(self, obs: Observation, zid: int, mine: set[int]) -> bool:
        """True if every store in ``zid`` is either in ``mine`` or already closed without an owner."""
        zone = obs.zones.get(zid)
        if zone is None or not zone.complete:
            return False
        for sid in zone.store_ids:
            if sid in mine:
                continue
            s = obs.stores.get(sid)
            if s is None or s.owner is not None or sid not in obs.auctioned_store_ids:
                return False
        return True

    def _portfolio(self, obs: Observation, mine: set[int], rival_entries: set[int]) -> float:
        """Shelf-capped portfolio value when rivals own what they own plus ``rival_entries``."""
        if not mine:
            return 0.0
        per_store_raw: dict[int, float] = dict.fromkeys(mine, 0.0)
        per_store_mult: dict[int, float] = dict.fromkeys(mine, 0.0)
        zones = {z for sid in mine for z in (obs.stores[sid].zone_ids or ()) if z in obs.zones}
        for zid in zones:
            zone = obs.zones[zid]
            our_sids = [sid for sid in zone.store_ids if sid in mine]
            ours = len(our_sids)
            if ours == 0:
                continue
            others = sum(
                1
                for sid in zone.store_ids
                if sid not in mine
                and sid in obs.stores
                and (obs.stores[sid].owner not in (None, obs.me) or sid in rival_entries)
            )
            if others > 0:
                mult = self.cfg.contested_worth
            elif self.cfg.secure_zone_worth > 1.0 and self._zone_is_locked(obs, zid, mine):
                mult = self.cfg.secure_zone_worth
            else:
                mult = 1.0
            share_each = zone.population / (ours + others)
            for sid in our_sids:
                per_store_raw[sid] += share_each
                per_store_mult[sid] += share_each * mult
        # Rankings use the customers as they are: the shelf limits what a store is worth in
        # credits (``_store_value``), not how it compares with other stores.
        return sum(per_store_mult.values())

    def _expected(self, obs: Observation, mine: set[int], chance: Mapping[int, float]) -> float:
        """Shelf-capped expected portfolio customers in ``ZONE_PARALLEL``."""
        if not mine:
            return 0.0
        per_store_raw: dict[int, float] = dict.fromkeys(mine, 0.0)
        per_store_mult: dict[int, float] = dict.fromkeys(mine, 0.0)
        zones = {z for sid in mine for z in (obs.stores[sid].zone_ids or ()) if z in obs.zones}
        for zid in zones:
            zone = obs.zones[zid]
            our_sids = [sid for sid in zone.store_ids if sid in mine]
            ours = len(our_sids)
            if ours == 0:
                continue
            others = 0.0
            for sid in zone.store_ids:
                if sid in mine or sid not in obs.stores:
                    continue
                owner = obs.stores[sid].owner
                others += 1.0 if owner not in (None, obs.me) else chance.get(sid, 0.0)
            if others <= _EPS and self.cfg.secure_zone_worth > 1.0 and self._zone_is_locked(obs, zid, mine):
                shared = self.cfg.secure_zone_worth
            else:
                shared = 1.0 - (1.0 - self.cfg.contested_worth) * min(1.0, others)
            share_each = zone.population / (ours + others)
            for sid in our_sids:
                per_store_raw[sid] += share_each
                per_store_mult[sid] += share_each * shared
        # Rankings use the customers as they are: the shelf limits what a store is worth in
        # credits (``_store_value``), not how it compares with other stores.
        return sum(per_store_mult.values())

    def _store_value(self, obs: Observation, rnd: RoundInfo) -> float | None:
        """The credit worth behind ``_worth``: the customers the store adds to our portfolio, as far
        as its shelf can turn them into profit, over the game."""
        store = obs.stores.get(rnd.store_id) if rnd.store_id is not None else None
        if (
            not self.cfg.shelf_aware_valuation
            or store is None
            or not store.zone_ids
            or obs.wholesale_mean <= 0
            or not self._map_known(obs)
        ):
            return super()._store_value(obs, rnd)
        mine = set(obs.my_store_ids)
        parallel = len(obs.open_rounds) > 1
        chance: dict[int, float] = {}
        entries: set[int] = set()
        if parallel:  # the occupancy model of ``_choose_in_batch``
            chance, _ = self._owner_chances(obs)
            added = self._expected(obs, mine | {store.id}, chance) - self._expected(obs, mine, chance)
        else:
            entries = self._entries(obs) - {store.id}
            added = self._portfolio(obs, mine | {store.id}, entries) - self._portfolio(obs, mine, entries)
        if added <= 0:
            return 0.0
        own = 0.0  # the store's own customers in that portfolio
        for zid in store.zone_ids:
            zone = obs.zones.get(zid)
            if zone is None:
                continue
            ours = sum(1 for sid in zone.store_ids if sid in mine or sid == store.id)
            others = 0.0
            for sid in zone.store_ids:
                if sid in mine or sid == store.id or sid not in obs.stores:
                    continue
                if obs.stores[sid].owner not in (None, obs.me):
                    others += 1.0
                elif parallel:
                    others += chance.get(sid, 0.0)
                elif sid in entries:
                    others += 1.0
            own += zone.population / (ours + others)
        lost = max(0.0, own - self._effective_store_customers(obs, store.id, own))
        ticks = obs.playing_ticks if obs.playing_ticks is not None else self.cfg.assumed_ticks
        longest = max_contract_duration(ticks, obs.params.max_contract_duration_fraction)
        cost = obs.wholesale_mean * self._overhead(obs, longest)
        per_customer_tick = peak_profit_per_customer(obs.params, obs.wholesale_mean, cost)
        return max(0.0, added - lost) * per_customer_tick * ticks

    # ------------------------------------------------------------------ 2. auction & parallel FALLBACK seeds

    def _add_tie_offset(self, obs: Observation, rnd: RoundInfo, amount: int | None) -> int | None:
        if amount is None or self.cfg.tie_spread <= 0 or obs.auction is None:
            return amount
        if self._tie_offset is None:
            self._tie_offset = 1 + zlib.crc32(obs.me.encode("utf-8")) % self.cfg.tie_spread
        bumped = min(amount + self._tie_offset, obs.auction.max_bid, obs.balance)
        bumped = self._within_rival_cash(obs, bumped)
        return bumped if bumped > rnd.high_bid and bumped >= obs.auction.min_bid else amount

    def _early_parallel_seed(self, obs: Observation, rnd: RoundInfo, free: int) -> int | None:
        """Place at most one small opening ``FALLBACK`` trap bid per parallel batch when safe."""
        rules = obs.auction
        assert rules is not None
        if self.cfg.parallel_seed_share <= 0 or rnd.high_bid > 0 or rnd.leader is not None:
            return None
        key = frozenset(r.round_id for r in obs.open_rounds)
        if key in self._seeded_batches or any(r.leader == obs.me for r in obs.open_rounds):
            return None
        store = obs.stores.get(rnd.store_id) if rnd.store_id is not None else None
        if store is None or not store.zone_ids:
            return None

        chance, to_come = self._owner_chances(obs)
        mine = set(obs.my_store_ids)
        base = self._expected(obs, mine, chance)

        def adds(sid: int) -> float:
            return self._expected(obs, mine | {sid}, chance) - base

        future = sorted((adds(sid) for sid in to_come), reverse=True)
        # Slot-safe: a seed that wins must not cost a slot a later batch would fill better.
        bar = self.cfg.parallel_seed_bar * (future[0] if future else 0.0)

        candidates: list[tuple[float, int, tuple[int, ...]]] = []
        for r in obs.open_rounds:
            s = obs.stores.get(r.store_id) if r.store_id is not None else None
            if s is None or not s.zone_ids or r.high_bid > 0 or r.leader is not None:
                continue
            val = adds(s.id)
            if val > 0 and val >= bar:
                candidates.append((val, r.round_id, s.zone_ids))
        if not candidates:
            return None
        candidates.sort(reverse=True)
        best_val, _, best_zones = candidates[0]

        target_rid: int | None = None
        if free == 1:
            iso = [c for c in candidates if c[0] >= self.cfg.similar * best_val]
            target_rid = iso[1][1] if len(iso) > 1 else iso[0][1]
        else:
            bset = set(best_zones)
            disjoint = [
                c for c in candidates[1:] if c[0] >= self.cfg.similar * best_val and bset.isdisjoint(c[2])
            ]
            if disjoint:
                target_rid = disjoint[0][1]

        if target_rid != rnd.round_id:
            return None
        spendable = self._spendable(obs)
        seed_amt = math.floor(self.cfg.parallel_seed_share * rules.starting_balance)
        worth = self._worth(obs, rnd)
        if worth is not None:
            seed_amt = min(seed_amt, worth)
        amount = self._within_rival_cash(obs, int(min(seed_amt, spendable, rules.max_bid, obs.balance)))
        if amount < rules.min_bid or amount <= rnd.high_bid:
            return None
        self._seeded_batches.add(key)
        return self._add_tie_offset(obs, rnd, amount)

    def _single_bid(self, obs: Observation, rnd: RoundInfo, store_id: int, free: int) -> int | None:
        """``enhanced_v2``'s bid for one round at a time: the full ceiling for a scarce store. Only
        with ``seq_shade_min_alike`` stores about as good still to come, and once
        ``seq_shade_min_sales`` stores have shown that this field pays little (no recent closing
        price above ``seq_shade_max_price_share`` of our limit), the bid is shaded to the
        market (``_shaded`` over ``_price_to_beat``), which leaves the cash for the other slot."""
        rules = obs.auction
        assert rules is not None
        entries = self._entries(obs)
        value = self._adds(obs, store_id, entries)
        if value <= 0:
            return None
        future = sorted(
            (
                self._adds(obs, sid, entries)
                for sid, s in obs.stores.items()
                if sid != store_id and s.owner is None and sid not in obs.auctioned_store_ids and s.zone_ids
            ),
            reverse=True,
        )
        spendable = self._spendable(obs)
        fallback = future[free] if len(future) > free else 0.0
        if value >= self.cfg.similar * fallback or len(future) < free:
            limit, alike = self._ceiling(obs, value, future, free)
            worth = self._worth(obs, rnd)
            if worth is not None:
                limit = min(limit, worth)
            amount = limit
            sold_bids = [b for b in obs.closing_bids if b > 0]
            recent_max = max(sold_bids[-self.cfg.market_memory :], default=0)
            if (
                self.cfg.seq_shade_min_alike > 0
                and alike >= self.cfg.seq_shade_min_alike
                and len(sold_bids) >= self.cfg.seq_shade_min_sales
                and recent_max <= self.cfg.seq_shade_max_price_share * limit
            ):
                amount = self._shaded(self._price_to_beat(obs, rnd, limit), limit, alike)
        elif (
            free > 1
            and self.cfg.bargain_share > 0
            and future
            and value >= self.cfg.bargain_quality * future[len(future) // _MIDDLE]
            and rnd.high_bid <= self.cfg.bargain_share * obs.balance
        ):
            bargain = math.floor(self.cfg.bargain_share * obs.balance)
            amount = min(bargain, spendable)
            amount = max(amount, rnd.high_bid + max(1, round(self.cfg.raise_fraction * amount)))
            raised = math.floor(_BARGAIN_RAISE_LIMIT * self.cfg.bargain_share * obs.balance)
            amount = min(amount, raised, spendable)
        else:
            return None
        amount = self._within_rival_cash(obs, int(min(amount, rules.max_bid, obs.balance)))
        if amount < rules.min_bid or amount <= rnd.high_bid:
            return None
        return amount

    def _choose_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if obs.rounds_closed < self._v2_closed:
            self._seeded_batches.clear()
        rules = obs.auction
        assert rules is not None
        store = obs.stores.get(rnd.store_id) if rnd.store_id is not None else None
        owned = len(obs.my_store_ids)
        if store is None or not self._map_known(obs) or (owned == 0 and self._first_store_at_risk(obs)):
            return self._add_tie_offset(obs, rnd, super()._choose_bid(obs, rnd, final=final))

        free = rules.max_stores_per_team - owned
        if free <= 0 or rnd.leader == obs.me:
            return None
        if not final:
            if len(obs.open_rounds) > 1:
                self._watch(obs, final=False)
                return self._early_parallel_seed(obs, rnd, free)
            return None
        return self._add_tie_offset(obs, rnd, super()._choose_bid(obs, rnd, final=True))

    # ------------------------------------------------------------------ 3. zone-stats rival tomography

    def actions(self, obs: Observation) -> Sequence[Any]:
        if obs.phase == PHASE_PLAYING and obs.tick < self._last_tick:
            self._prev_ratings.clear()
            self._prev_ratings_tick = -1
            self._atomic_freed.clear()
        self._atomic_freed = {}
        usual, self.cfg = self.cfg, self._tick_cfg(obs)
        try:
            result = super().actions(obs)
        finally:
            self.cfg = usual
        if obs.phase == PHASE_PLAYING:
            self._prev_ratings = {sid: s.rating for sid, s in obs.stores.items()}
            self._prev_ratings_tick = obs.tick
        return result

    def _tick_cfg(self, obs: Observation) -> GeminiCarbonConfig:
        """The settings in force on this tick: in the last ``endgame_drain_ticks`` of a game of
        known length, no shelf buffer and no supply margin (section 7)."""
        cfg = self.cfg
        if (
            obs.phase == PHASE_PLAYING
            and cfg.endgame_drain_ticks > 0
            and obs.playing_ticks is not None
            and obs.playing_ticks_exact
            and obs.tick >= obs.playing_ticks - cfg.endgame_drain_ticks
        ):
            cfg = replace(cfg, buffer_ticks=0.0, supply_margin=0.0)
        return cfg

    def _duration(self, obs: Observation, units_per_tick: int = 0, budget: int = 0) -> int | None:
        """Section 7: with the game length known, no contract runs past the last tick and none is
        signed once nothing ordered could still be worth its two paid ticks."""
        duration = super()._duration(obs, units_per_tick, budget)
        if not self.cfg.endgame_exact_duration or obs.playing_ticks is None or not obs.playing_ticks_exact:
            return duration
        left = obs.playing_ticks - obs.tick
        if duration is None or left <= FIRST_DELIVERY_AFTER_TICKS:
            return None
        duration = min(duration, left)
        return duration if duration >= SHORTEST_DELIVERING_DURATION else None

    def _learn_rival_prices(self, obs: Observation, memos: Mapping[int, _Memo]) -> None:
        super()._learn_rival_prices(obs, memos)
        if not self.cfg.rival_tomography or self.cfg.rating_weight <= 0 or self._exploring():
            return
        if self._prev_ratings_tick + 1 != obs.tick or obs.wholesale_mean <= 0:
            return
        p = obs.params
        top = math.ceil(reservation_price(p.demand_elasticity_k, obs.wholesale_mean))
        if top <= 1 or p.rating_delta_scale <= 0:
            return
        full_bonus = (1.0 - p.fulfillment_target) * p.fulfillment_reward_scale

        for store_id, memo in memos.items():
            own, store = obs.own.get(store_id), obs.stores.get(store_id)
            if own is None or store is None or memo.tick + 1 != obs.tick or own.price != memo.price:
                continue
            if p.min_rating + _EPS < store.rating < p.max_rating - _EPS:
                continue
            fraction = demand_fraction(memo.price, p.demand_elasticity_k, obs.wholesale_mean)
            demand = [min(jround(pool * fraction), pool) for pool in memo.pools]
            sold = memo.stock - own.stock
            if sold <= 0:
                continue
            our_by_zone = allocate_stock(sold, demand)
            sorted_zids = sorted(store.zone_ids or ())
            if len(sorted_zids) != len(our_by_zone):
                continue

            observations: list[tuple[int, float, int]] = []
            for z_idx, zid in enumerate(sorted_zids):
                if our_by_zone[z_idx] <= 0 or zid not in obs.zones:
                    continue
                zone = obs.zones[zid]
                open_prev = [
                    obs.stores[i]
                    for i in zone.store_ids
                    if i in obs.stores and obs.stores[i].owner is not None and i in self._prev_ratings
                ]
                total_prev_r = sum(self._prev_ratings[s.id] for s in open_prev)
                for r_store in open_prev:
                    if r_store.owner in (None, obs.me) or r_store.zone_ids != (zid,):
                        continue
                    if not (p.min_rating + _EPS < r_store.rating < p.max_rating - _EPS):
                        continue
                    prev_r = self._prev_ratings[r_store.id]
                    obs_price_term = (r_store.rating - prev_r) - full_bonus
                    if abs(obs_price_term) > p.rating_delta_scale:
                        continue
                    r_cust = customers_for(zone.population, prev_r, total_prev_r, len(open_prev))
                    r_pool = demand_pool(r_cust, p.demand_per_customer)
                    if r_pool > 0:
                        observations.append((z_idx, obs_price_term, r_pool))

            if not observations:
                continue
            previous = self._rival_price.get(store_id, float(memo.price))

            def rival_misfit(
                candidate: int,
                memo: _Memo = memo,
                our_by_zone: list[int] = our_by_zone,
                observations: list[tuple[int, float, int]] = observations,
                previous: float = previous,
            ) -> tuple[float, float]:
                cand_f = float(candidate)
                cand_frac = demand_fraction(candidate, p.demand_elasticity_k, obs.wholesale_mean)
                err = 0.0
                for z_idx, obs_term, _ in observations:
                    units = float(our_by_zone[z_idx])
                    val = units * memo.price
                    for rv in memo.rivals[z_idx]:
                        rp = cand_f if rv.price is None else float(rv.price)
                        rf = cand_frac if rv.price is None else demand_fraction(
                            rv.price, p.demand_elasticity_k, obs.wholesale_mean
                        )
                        ru = min(rv.pool, jround(rv.pool * rf))
                        if ru > 0:
                            units += ru
                            val += ru * rp
                    avg = val / units if units > 0 else 0.0
                    pred_term = ((avg - cand_f) / avg * p.rating_delta_scale) if avg > 0 else 0.0
                    err += abs(pred_term - obs_term)
                return err, abs(candidate - previous)

            fitted = _coarse_to_fine(range(1, top + 1), rival_misfit)
            keep = self.cfg.rival_price_memory if store_id in self._rival_price else 0.0
            self._rival_price[store_id] = keep * previous + (1.0 - keep) * fitted

    # ------------------------------------------------------------------ 4 & 5. atomic roll & uncapped cheap spice

    def _is_full_cheap_contract(self, obs: Observation, c: ContractInfo) -> bool:
        if not self.cfg.atomic_slot_roll or not c.active or obs.wholesale_mean <= 0:
            return False
        sup = obs.suppliers.get(c.supplier_id)
        if sup is None or sup.price >= obs.wholesale_mean:
            return False
        return sup.free < c.qty

    def _retiring(self, obs: Observation, c: ContractInfo, ticks_before_end: int) -> bool:
        if (
            ticks_before_end == FIRST_DELIVERY_AFTER_TICKS
            and self._is_full_cheap_contract(obs, c)
            and c.end_tick - obs.tick == FIRST_DELIVERY_AFTER_TICKS
        ):
            own = obs.own.get(c.store_id)
            pools = zone_pools(obs, c.store_id)
            if own is not None and pools is not None:
                mine = [x for x in obs.contracts if x.store_id == c.store_id]
                plan = self._price_plan(obs, c.store_id, pools, None, self._unit_cost(obs, mine))
                need = (plan[1] if plan else 0) * (1.0 - self.cfg.reorder_tolerance)
                if own.stock >= need:
                    return False
        return super()._retiring(obs, c, ticks_before_end)

    def _retire(self, obs: Observation, already_cancelled: set[int]) -> list[int]:
        out: list[int] = []
        cancelled_now = set(already_cancelled)

        for store_id in obs.my_store_ids:
            own = obs.own.get(store_id)
            mine = [c for c in obs.contracts if c.store_id == store_id and c.id not in cancelled_now]
            leaving = [c for c in mine if self._retiring(obs, c, _ROLL_CANCEL_BEFORE_END)]
            if own is None or not leaving:
                continue
            pools = zone_pools(obs, store_id)
            if pools is None:
                continue
            plan = self._price_plan(obs, store_id, pools, None, self._unit_cost(obs, mine))
            need = (plan[1] if plan else 0) * (1.0 - self.cfg.reorder_tolerance)
            arriving = sum(c.qty for c in mine if c.active and c.end_tick >= obs.tick + 1)
            for c in sorted(leaving, key=lambda c: (c.qty, c.id)):
                if own.stock + arriving - c.qty >= need:
                    out.append(c.id)
                    cancelled_now.add(c.id)
                    arriving -= c.qty
                    if self._is_full_cheap_contract(obs, c):
                        self._atomic_freed[c.supplier_id] = self._atomic_freed.get(c.supplier_id, 0) + c.qty

        if (
            self.cfg.endgame_arbitrage
            and obs.playing_ticks_exact
            and obs.playing_ticks is not None
            and obs.tick == obs.playing_ticks - 1
        ):
            c_min = min((s.price for s in obs.suppliers.values()), default=0)
            pen = obs.params.contract_cancel_penalty_percent
            for c in obs.contracts:
                if not c.active and c.id not in cancelled_now:
                    out.append(c.id)
                    cancelled_now.add(c.id)
            for store_id in obs.my_store_ids:
                own = obs.own.get(store_id)
                pools = zone_pools(obs, store_id)
                if own is None or pools is None:
                    continue
                actives = [
                    c
                    for c in obs.contracts
                    if c.store_id == store_id
                    and c.active
                    and c.id not in cancelled_now
                    and c.end_tick >= obs.tick + 1
                ]
                actives.sort(
                    key=lambda c: contract_refund(
                        offered_price=c.price,
                        quantity_per_tick=c.qty,
                        duration_ticks=c.duration,
                        start_tick=c.start_tick,
                        end_tick=c.end_tick,
                        current_tick=obs.tick,
                        penalty_percent=pen,
                    )
                    / max(1, c.qty),
                    reverse=True,
                )
                for cand in actives:
                    other_arriving = sum(
                        c.qty for c in actives if c.id != cand.id and c.id not in cancelled_now
                    )
                    s_wo = min(own.capacity, own.stock + other_arriving)
                    s_w = min(own.capacity, own.stock + other_arriving + cand.qty)
                    v_wo = self._salvage_tick_value(obs, pools, s_wo, c_min)
                    v_w = self._salvage_tick_value(obs, pools, s_w, c_min)
                    end_ref = (
                        0
                        if (obs.tick + 1) >= cand.end_tick
                        else contract_refund(
                            offered_price=cand.price,
                            quantity_per_tick=cand.qty,
                            duration_ticks=cand.duration,
                            start_tick=cand.start_tick,
                            end_tick=cand.end_tick,
                            current_tick=obs.tick + 1,
                            penalty_percent=pen,
                        )
                    )
                    ref_now = contract_refund(
                        offered_price=cand.price,
                        quantity_per_tick=cand.qty,
                        duration_ticks=cand.duration,
                        start_tick=cand.start_tick,
                        end_tick=cand.end_tick,
                        current_tick=obs.tick,
                        penalty_percent=pen,
                    )
                    if ref_now > (v_w - v_wo) + end_ref + _ARBITRAGE_MIN_GAIN:
                        out.append(cand.id)
                        cancelled_now.add(cand.id)
        return out

    @staticmethod
    def _salvage_tick_value(obs: Observation, pools: Sequence[int], stock: int, c_min: int) -> float:
        if stock <= 0:
            return 0.0
        plan = best_price(
            pools,
            stock=stock,
            unit_cost=float(c_min),
            params=obs.params,
            wholesale_mean=obs.wholesale_mean,
            max_price=MAX_RETAIL_PRICE,
        )
        if plan is None:
            return float(stock * c_min)
        price, units, _ = plan
        return float(units * price + (stock - units) * c_min)

    def _price_plan(
        self, obs: Observation, store_id: int, pools: Sequence[int], stock: int | None, unit_cost: float
    ) -> tuple[int, int, float] | None:
        if (
            self.cfg.endgame_arbitrage
            and stock is not None
            and obs.playing_ticks_exact
            and obs.playing_ticks is not None
            and obs.tick == obs.playing_ticks - 1
            and obs.suppliers
        ):
            c_min = float(min(s.price for s in obs.suppliers.values()))
            return best_price(
                pools,
                stock=stock,
                unit_cost=c_min,
                params=obs.params,
                wholesale_mean=obs.wholesale_mean,
                max_price=MAX_RETAIL_PRICE,
            )
        return super()._price_plan(obs, store_id, pools, stock, unit_cost)

    def _pressed(self, obs: Observation, supplier_id: int) -> bool:
        """Whether a supplier that shows room to spare has a queue to jump all the same. Never,
        here: a strategy built on this one may know better (`4:44_comeback` does, from the queues
        its own contracts lost)."""
        return False

    def _order(
        self,
        obs: Observation,
        store_id: int,
        qty: int,
        duration: int,
        budget: int,
        claimed: dict[int, int],
        held: dict[int, int],
        share: float,
        market: int,
    ) -> tuple[list[Action], int]:
        """Ticks 0-1: the baseline's ladder and its fair share. From ``uncap_free_after_tick`` on,
        whatever a supplier has free is taken, cheapest first. A contested supplier is offered
        ``queue_premium`` over its price, never above the next dearer one; right below a jump of
        ``cliff_gap`` credits or more it is offered ``cliff_queue_premium``. From that tick on, a
        supplier with ``unpressured_free_ratio`` times the room we still need has no queue to
        jump: it is offered its list price."""
        uncapped = self.cfg.uncap_free_after_tick > 0 and obs.tick >= self.cfg.uncap_free_after_tick
        orders: list[Action] = []
        spent = 0
        left = qty
        ladder = sorted(obs.suppliers.values(), key=lambda s: (s.price, s.id))
        cheaper_capacity = 0
        for i, sup in enumerate(ladder):
            contested = cheaper_capacity < market * self.cfg.contention_factor
            cheaper_capacity += sup.capacity
            if left < self.cfg.min_order_qty:
                break
            freed = self._atomic_freed.get(sup.id, 0)
            room = sup.free + freed - claimed.get(sup.id, 0)
            if uncapped or freed > 0:
                chunk = min(left, room)
            else:
                fair = math.floor(sup.capacity * share * self.cfg.fair_share_factor) - held.get(sup.id, 0)
                chunk = min(left, room, fair)
            if chunk < self.cfg.min_order_qty:
                continue
            offer = sup.price
            tight = (
                not uncapped
                or freed > 0
                or self.cfg.unpressured_free_ratio <= 0
                or room < self.cfg.unpressured_free_ratio * max(left, chunk)
                or self._pressed(obs, sup.id)
            )
            if (contested or freed > 0) and tight:
                dearer = [s.price for s in ladder[i + 1 :] if s.price > sup.price]
                if dearer and self.cfg.cliff_queue_premium > 0 and min(dearer) - sup.price >= self.cfg.cliff_gap:
                    offer = min(sup.price + self.cfg.cliff_queue_premium, min(dearer) - 1)
                elif self._premium(obs, sup.id) > 0:
                    premium = self._premium(obs, sup.id)  # queue_premium, or more on evidence (E41)
                    ceiling = min(dearer) if dearer else sup.price + premium
                    offer = max(sup.price, min(sup.price + premium, ceiling))
            affordable = (budget - spent) // (offer * duration) if offer > 0 else chunk
            chunk = min(chunk, affordable)
            if chunk < self.cfg.min_order_qty:
                continue
            order = SubmitContract(sup.id, store_id, chunk, offer, duration)
            orders.append(order)
            spent += order.cost
            claimed[sup.id] = claimed.get(sup.id, 0) + chunk
            held[sup.id] = held.get(sup.id, 0) + chunk
            left -= chunk
        return orders, spent
