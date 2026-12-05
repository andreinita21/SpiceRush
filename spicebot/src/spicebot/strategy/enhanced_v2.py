"""`enhanced_v2`: the adaptive strategy's shop with an auction that buys customers, not bargains.

The shop (prices, supply, contracts) is the adaptive strategy's, unchanged. The auction differs.

**One round at a time (sequential auction).** The prize auction first played as the arena
prototype ``prize_auction`` (`enhanced` v1):

* a store is worth the customers it adds to our portfolio once rivals have filled their free
  slots with the best stores still to come; a customer shared with rivals counts for less than
  one we have alone;
* with two free slots a store gets a share of what can be spent that follows how good it is
  against the best store still to come; the last slot gets everything but seed money, less only
  while several stores about as good are still to come;
* one bid, at the final call, never above what the richest rival with a free slot can pay;
* a first store that may be the only way to avoid a DNQ, and a map whose zones are not
  published, are left to the adaptive strategy's own logic.

**Rounds open together (zone-parallel auction).** One bid fits before the deadline of a batch.
It goes to the store that adds most customers, where:

* a zone-mate that nobody has bid on by the final call is expected to stay unsold (how often
  that holds is learned during the auction), and a rival that leads more rounds than it has
  slots is not expected to own them all;
* stores about as good count as the same store, and the one cheapest to win is taken;
* a slot is kept for a later batch unless this store is about as good as the best still to come;
* the bid moves between what stores have cost in this auction and the ceiling of the sequential
  logic, by how hard the store is to replace.

Measured in docs/EXPERIMENTS.md (E33, E37) and described in docs/BOT_MODELS.md.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from spicebot.config import parse_section, setting
from spicebot.core.model import Observation, RoundInfo
from spicebot.strategy.adaptive import AdaptiveAgent, AdaptiveConfig

#: A raised bargain bid stops at this many times the bargain sum.
_BARGAIN_RAISE_LIMIT = 2
#: Divisor that picks the middle of a sorted list (the median store still to come).
_MIDDLE = 2


@dataclass(frozen=True, slots=True)
class EnhancedV2Config(AdaptiveConfig):
    seed_share: float = setting(ge=0, le=1)
    split_low: float = setting(gt=0, le=1)
    split_high: float = setting(gt=0, le=1)
    similar: float = setting(gt=0, le=1)
    bargain_share: float = setting(ge=0, le=1)
    bargain_quality: float = setting(ge=1)
    contested_worth: float = setting(gt=0, le=1)
    patient_share: float = setting(gt=0, le=1)
    plenty: int = setting(ge=1)
    market_markup: float = setting(ge=1)
    market_memory: int = setting(ge=1)
    visible_markup: float = setting(ge=1)
    blind_share: float = setting(gt=0, le=1)
    late_sale_prior: float = setting(ge=0, le=1)
    late_sale_weight: float = setting(gt=0)
    parallel_bar: float = setting(ge=0, le=1)

    @classmethod
    def from_strategy(cls, strategy: Mapping[str, Any]) -> EnhancedV2Config:
        """``[strategy.enhanced_v2]`` laid over ``[strategy.adaptive]`` laid over ``[strategy.baseline]``."""
        merged = {
            **strategy.get("baseline", {}),
            **strategy.get("adaptive", {}),
            **strategy.get("enhanced_v2", {}),
        }
        return parse_section("strategy.enhanced_v2", cls, merged)


class EnhancedV2Agent(AdaptiveAgent):
    name = "enhanced_v2"

    def __init__(self, cfg: EnhancedV2Config) -> None:
        super().__init__(cfg)
        self.cfg: EnhancedV2Config = cfg
        self._v2_closed = 0
        self._final_seen: dict[int, int] = {}  # store id -> rival bid visible at its final call
        self._unbid_seen = 0  # rounds with no rival bid at the final call ...
        self._unbid_sold = 0  # ... that a rival won all the same
        self._late_prices: list[int] = []  # what those cost
        self._batch_choice: tuple[frozenset[int], int | None, int] | None = None

    # ------------------------------------------------------------------ what a store adds

    def _entries(self, obs: Observation) -> set[int]:
        """Stores rivals are expected to end up buying among those not sold yet.

        Rivals have a known number of free slots. They are assumed to fill them with the stores
        that bring most customers, one at a time, each purchase making its zone-mates less
        attractive: the way a field of sensible bidders spreads over a map."""
        candidates = [
            sid
            for sid, s in obs.stores.items()
            if s.owner is None and sid not in obs.auctioned_store_ids and s.zone_ids
        ]
        owners = {
            z.id: sum(1 for sid in z.store_ids if sid in obs.stores and obs.stores[sid].owner is not None)
            for z in obs.zones.values()
        }
        entered: set[int] = set()
        for _ in range(min(self._rival_open_slots(obs), len(candidates))):
            best, best_value = None, 0.0
            for sid in candidates:
                if sid in entered:
                    continue
                value = sum(
                    obs.zones[z].population / (1 + owners[z])
                    for z in obs.stores[sid].zone_ids or ()
                    if z in obs.zones
                )
                if value > best_value:
                    best, best_value = sid, value
            if best is None:
                break
            entered.add(best)
            for z in obs.stores[best].zone_ids or ():
                if z in owners:
                    owners[z] += 1
        return entered

    def _portfolio(self, obs: Observation, mine: set[int], rival_entries: set[int]) -> float:
        """Customers of a set of stores when rivals own what they own plus ``rival_entries``."""
        total = 0.0
        zones = {z for sid in mine for z in (obs.stores[sid].zone_ids or ()) if z in obs.zones}
        for zid in zones:
            zone = obs.zones[zid]
            ours = sum(1 for sid in zone.store_ids if sid in mine)
            others = sum(
                1
                for sid in zone.store_ids
                if sid not in mine
                and sid in obs.stores
                and (obs.stores[sid].owner not in (None, obs.me) or sid in rival_entries)
            )
            total += zone.population * ours / (ours + others) * (self.cfg.contested_worth if others else 1.0)
        return total

    def _adds(self, obs: Observation, store_id: int, entries: set[int]) -> float:
        """Customers our portfolio gains by owning ``store_id``, against a rival owning it if
        rivals were expected to buy it."""
        mine = set(obs.my_store_ids)
        return self._portfolio(obs, mine | {store_id}, entries - {store_id}) - self._portfolio(
            obs, mine, entries
        )

    # ------------------------------------------------------------------ what the auction has shown

    def _watch(self, obs: Observation, *, final: bool) -> None:
        if obs.rounds_closed < self._v2_closed:  # a new auction
            self._final_seen, self._unbid_seen, self._unbid_sold = {}, 0, 0
            self._late_prices, self._batch_choice = [], None
        self._v2_closed = obs.rounds_closed
        for sid in [s for s in self._final_seen if s in obs.auctioned_store_ids]:
            visible = self._final_seen.pop(sid)
            store = obs.stores.get(sid)
            if visible > 0 or store is None or store.owner == obs.me:
                continue
            self._unbid_seen += 1
            if store.owner is not None:
                self._unbid_sold += 1
                price = obs.closing_prices.get(sid, 0)
                if price > 0:
                    self._late_prices.append(price)
        if final:
            for r in obs.open_rounds:
                if r.store_id is not None and r.store_id not in self._final_seen:
                    self._final_seen[r.store_id] = 0 if r.leader in (None, obs.me) else r.high_bid

    def _late_sale(self) -> float:
        """Chance that a store nobody has bid on at the final call is sold all the same."""
        weight = self.cfg.late_sale_weight
        return (self.cfg.late_sale_prior * weight + self._unbid_sold) / (weight + self._unbid_seen)

    def _price_to_beat(self, obs: Observation, rnd: RoundInfo, limit: int) -> int:
        """What it takes to win this round, as far as this auction has shown: above the bid in
        view and above what stores have just sold for."""
        step = max(1, round(self.cfg.raise_fraction * limit))
        need = max(rnd.high_bid + step, math.ceil(self.cfg.visible_markup * rnd.high_bid))
        sold = [b for b in obs.closing_bids if b > 0][-self.cfg.market_memory :]
        if sold:
            need = max(need, math.ceil(self.cfg.market_markup * max(sold)))
        else:
            need = max(need, math.floor(self.cfg.blind_share * limit))
        return min(need, limit)

    def _shaded(self, need: int, limit: int, alike: int) -> int:
        """Between the price to beat and the ceiling: the ceiling when nothing as good is still to
        come, the price to beat when ``plenty`` are (losing then costs one round)."""
        urgency = 1.0 - min(1.0, alike / self.cfg.plenty)
        return math.floor(need + (limit - need) * urgency)

    @staticmethod
    def _map_known(obs: Observation) -> bool:
        """Whether the zones of every store still to be sold are published. Where a store's zones
        are learned only when its round opens, "the best store still to come" cannot be judged,
        and this auction would take whatever is in front of it at the full ceiling."""
        return all(
            s.zone_ids
            for sid, s in obs.stores.items()
            if s.owner is None and sid not in obs.auctioned_store_ids
        )

    def _spendable(self, obs: Observation) -> int:
        """Cash but seed money: a little per store for its first contracts, which sales refill
        within a few ticks."""
        assert obs.auction is not None
        seed = math.floor(self.cfg.seed_share * obs.auction.starting_balance)
        return max(0, obs.balance - seed * (len(obs.my_store_ids) + 1))

    def _ceiling(self, obs: Observation, value: float, future: Sequence[float], free: int) -> tuple[int, int]:
        """(ceiling, stores about as good still to come)."""
        spendable = self._spendable(obs)
        alike = sum(1 for v in future if v >= self.cfg.similar * value)
        if free == 1:
            # The last slot: cash has no other use. Short of everything only while losing is
            # cheap, that is while several stores as good are still to come.
            ease = min(1.0, alike / self.cfg.plenty)
            limit = math.floor(spendable * (1.0 - (1.0 - self.cfg.patient_share) * ease))
        else:
            partner = future[0] if future else 0.0
            share = value / (value + partner) if partner > 0 else self.cfg.split_high
            limit = math.floor(spendable * max(self.cfg.split_low, min(self.cfg.split_high, share)))
        return limit, alike

    # ------------------------------------------------------------------ the auction

    def _choose_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        rules = obs.auction
        assert rules is not None
        self._watch(obs, final=final)
        store = obs.stores.get(rnd.store_id) if rnd.store_id is not None else None
        owned = len(obs.my_store_ids)
        if store is None or not self._map_known(obs) or (owned == 0 and self._first_store_at_risk(obs)):
            # Unknown maps, and a first store that must not be missed: the adaptive logic, which
            # estimates the stores it has not seen and prices such a bid from what stores have
            # just sold for instead of paying everything.
            return super()._choose_bid(obs, rnd, final=final)
        if not final or rnd.leader == obs.me:
            return None
        free = rules.max_stores_per_team - owned
        if free <= 0:
            return None
        if len(obs.open_rounds) > 1:
            return self._batch_bid(obs, rnd, free)
        return self._single_bid(obs, rnd, store.id, free)

    def _single_bid(self, obs: Observation, rnd: RoundInfo, store_id: int, free: int) -> int | None:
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
        # Is it worth a slot? It is if it is among the best we can still fill our slots with:
        # with two free slots the third best still to come is what passing would leave us with.
        fallback = future[free] if len(future) > free else 0.0
        if value >= self.cfg.similar * fallback or len(future) < free:
            limit, _ = self._ceiling(obs, value, future, free)
            # Never more than a share of what the store should earn (it binds only where a store
            # earns little against the budget: short games, tiny markets).
            worth = self._worth(obs, rnd)
            amount = limit if worth is None else min(limit, worth)
        elif (
            free > 1
            and self.cfg.bargain_share > 0
            and future
            and value >= self.cfg.bargain_quality * future[len(future) // _MIDDLE]
            and rnd.high_bid <= self.cfg.bargain_share * obs.balance
        ):
            # Clearly above average and about to close almost unbid: taken for a small sum.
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

    # ------------------------------------------------------------------ rounds open together

    def _expected(self, obs: Observation, mine: set[int], chance: Mapping[int, float]) -> float:
        """Customers of ``mine`` when each other store has the given chance of a rival owner."""
        total = 0.0
        zones = {z for sid in mine for z in (obs.stores[sid].zone_ids or ()) if z in obs.zones}
        for zid in zones:
            zone = obs.zones[zid]
            ours = sum(1 for sid in zone.store_ids if sid in mine)
            others = 0.0
            for sid in zone.store_ids:
                if sid in mine or sid not in obs.stores:
                    continue
                owner = obs.stores[sid].owner
                others += 1.0 if owner not in (None, obs.me) else chance.get(sid, 0.0)
            shared = 1.0 - (1.0 - self.cfg.contested_worth) * min(1.0, others)
            total += zone.population * ours / (ours + others) * shared
        return total

    def _batch_bid(self, obs: Observation, rnd: RoundInfo, free: int) -> int | None:
        key = frozenset(r.round_id for r in obs.open_rounds)
        if self._batch_choice is None or self._batch_choice[0] != key:
            self._batch_choice = (key, *self._choose_in_batch(obs, free))
        _, round_id, amount = self._batch_choice
        return amount if round_id == rnd.round_id and amount > rnd.high_bid else None

    def _owner_chances(self, obs: Observation) -> tuple[dict[int, float], list[int]]:
        """(store id -> chance of a rival owner, stores of later batches) at the final call."""
        rules = obs.auction
        assert rules is not None
        open_ids = {r.store_id for r in obs.open_rounds if r.store_id is not None}
        late = self._late_sale()
        # A rival can win no more rounds than it has free slots; the server then gives the others
        # to the next bidder if there is one, so a round it leads beyond its slots is about as
        # likely to find an owner as a round nobody leads.
        owned_by: dict[str, int] = {}
        for s in obs.stores.values():
            if s.owner is not None:
                owned_by[s.owner] = owned_by.get(s.owner, 0) + 1
        leads: dict[str, int] = {}
        for r in obs.open_rounds:
            if r.store_id is not None and r.leader not in (None, obs.me):
                leads[r.leader] = leads.get(r.leader, 0) + 1
        chance: dict[int, float] = {}
        taken = 0.0
        for r in obs.open_rounds:
            if r.store_id is None:
                continue
            if r.leader in (None, obs.me):
                chance[r.store_id] = late
                continue
            room = max(0, rules.max_stores_per_team - owned_by.get(r.leader, 0))
            wins = min(1.0, room / leads[r.leader])
            chance[r.store_id] = wins + (1.0 - wins) * late
            taken += wins
        to_come = [
            sid
            for sid, s in obs.stores.items()
            if s.owner is None and sid not in obs.auctioned_store_ids and sid not in open_ids and s.zone_ids
        ]
        slots = max(0.0, self._rival_open_slots(obs) - taken)
        fill = min(1.0, slots / max(1, len(to_come)))
        for sid in to_come:
            chance[sid] = fill
        return chance, to_come

    def _choose_in_batch(self, obs: Observation, free: int) -> tuple[int | None, int]:
        """(round, amount) of the one bid this batch gets, or (None, 0)."""
        rules = obs.auction
        assert rules is not None
        chance, to_come = self._owner_chances(obs)
        mine = set(obs.my_store_ids)
        base = self._expected(obs, mine, chance)

        def adds(sid: int) -> float:
            return self._expected(obs, mine | {sid}, chance) - base

        future = sorted((adds(sid) for sid in to_come), reverse=True)
        # A slot is kept for later unless this store is about as good as the best still to come:
        # what a later batch turns out to be worth is seen at its own final call, as now.
        bar = self.cfg.parallel_bar * (future[free - 1] if len(future) >= free else 0.0)
        spendable = self._spendable(obs)
        offers: list[tuple[float, int, int, int]] = []  # (customers added, price to beat, round, amount)
        for r in obs.open_rounds:
            store = obs.stores.get(r.store_id) if r.store_id is not None else None
            if store is None or not store.zone_ids or r.leader == obs.me:
                continue
            value = adds(store.id)
            if value <= 0 or value < bar:
                continue
            limit, alike = self._ceiling(obs, value, future, free)
            worth = self._worth(obs, r)
            if worth is not None:
                limit = min(limit, worth)
            if r.leader is None:
                # Nobody in view. Others may still come in the last moment, as we do: above what
                # such stores have cost here, or a small opening sum when none has been seen.
                opening = math.floor(self.cfg.bargain_share * obs.balance)
                seen = max(self._late_prices[-self.cfg.market_memory :], default=0)
                need = min(max(rules.min_bid, opening, math.ceil(self.cfg.market_markup * seen)), limit)
            else:
                need = self._price_to_beat(obs, r, limit)
            amount = self._within_rival_cash(
                obs, int(min(self._shaded(need, limit, alike), rules.max_bid, obs.balance, spendable))
            )
            if amount >= rules.min_bid and amount > r.high_bid:
                offers.append((value, need, r.round_id, amount))
        if not offers:
            return None, 0
        best = max(o[0] for o in offers)
        # Stores about as good are the same store: take the one that is cheapest to win.
        _, _, round_id, amount = min(
            (o for o in offers if o[0] >= self.cfg.similar * best), key=lambda o: (o[1], -o[0])
        )
        return round_id, amount
