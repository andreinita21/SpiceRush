"""Prototypes: candidate changes to SpiceBot, measured before anyone decides to adopt them.

Nothing here is part of the bot. A prototype is SpiceBot (the ``adaptive`` strategy, with its
shipped configuration) with one decision replaced, so that a duel between the two isolates that
decision. They are played through the arena (``kind: "prototype"``) and through ``arena/duel.py``.

``prize_auction`` replaces the auction. What it does differently, and why (campaign `concurs-a`,
docs in the X-ray report):

  * SpiceBot caps a bid at a share of its cash (35% for a first store, 25% of what is left for a
    second) and bids on a store only if it is within 85% of the best one still to come. In a game
    of hundreds of ticks a customer is worth thousands of credits and the whole budget is worth
    a handful of customers, so cash left over after the auction is worth almost nothing, while
    every customer missed is missed for the whole game.
  * The prototype therefore treats cash as something to turn into customers. It values every
    store by the customers it adds to our portfolio once rivals have filled their own slots (a
    greedy entry model, see :meth:`_entries`), goes for the stores in the top tier of what is still
    obtainable, and bids what it has for them: 40-70% of it while two slots are free (more for a
    store without equal), up to everything but the seed money for the last slot.
  * It applies to one-store-at-a-time auctions on a map whose zones are published. With several
    rounds open at once, on an unknown map, and for a first store that may be the only way to
    avoid a DNQ, SpiceBot's own logic decides, with its two ceilings raised to 60% (E32, E33).

``cap_surf`` changes one pricing decision. It is kept because the case it was written for is real
(E31), but it showed no measurable gain (E32): not a candidate as it stands.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

from spicebot.core.model import Observation, RoundInfo
from spicebot.rules.formulas import reservation_price
from spicebot.strategy.adaptive import AdaptiveAgent, AdaptiveConfig
from spicebot.strategy.baseline import BaselineAgent


class _Prototype(AdaptiveAgent):
    """SpiceBot plus named knobs that a spec can override (``"knobs": {...}``)."""

    def __init__(self, cfg: AdaptiveConfig, **knobs: float) -> None:
        super().__init__(cfg)
        for key, value in knobs.items():
            if not hasattr(type(self), key) or key.startswith("_"):
                raise ValueError(f"{self.name}: unknown knob {key!r}")
            setattr(self, key, value)


class CapSurfPricing(_Prototype):
    """SpiceBot with one change in pricing: at the rating ceiling it finds the highest price the
    ceiling allows by trying it, instead of trusting an estimate that can no longer be updated.

    Why (X-ray of the 1,800-tick games): a store that serves all its demand gains rating every
    tick, so it can charge up to about 8% more than the zone's average and still not lose rating;
    and a rating at the ceiling cannot rise further, so anything below that price is given away.
    SpiceBot reads what rivals charge from how its own rating moves. At the ceiling the rating
    does not move, the reading stops, and the last estimate, taken while everybody was still
    cutting prices to climb, stays in force for the rest of the game: in `concurs-a` a store sat
    at rating 5.0 selling at 35 for a thousand ticks beside rivals at 39-40.

    Here, while the rating is at the ceiling, the price goes up one step per tick, never above
    the one-tick best price. The first tick on which the rating comes off the ceiling shows where
    the limit is: SpiceBot's own logic takes over again (its reading works below the ceiling) and
    that price is not tried again for ``surf_hold`` ticks."""

    name = "cap_surf"
    description = (
        "SpiceBot, but at the rating ceiling it raises the price step by step until the rating gives"
    )

    surf_step = 1
    surf_hold = 25

    def __init__(self, cfg: AdaptiveConfig, **knobs: float) -> None:
        super().__init__(cfg, **knobs)
        self._surf: dict[int, tuple[int, int]] = {}  # store -> (tick decided, price)
        self._surf_limit: dict[int, tuple[int, int]] = {}  # store -> (price that cost rating, tick it did)

    def _best_for_rating(self, obs, store_id, pools, stock, unit_cost, plan, rivals, value):  # type: ignore[no-untyped-def]
        base = super()._best_for_rating(obs, store_id, pools, stock, unit_cost, plan, rivals, value)
        store = obs.stores[store_id]
        own = obs.own.get(store_id)
        at_ceiling = store.rating >= obs.params.max_rating - 1e-9
        last = self._surf.get(store_id)
        if not at_ceiling:
            if last is not None and last[0] == obs.tick - 1:
                self._surf_limit[store_id] = (last[1], obs.tick)  # that price took us off the ceiling
            if last is None or last[0] != obs.tick:
                self._surf.pop(store_id, None)
            return base
        if last is not None and last[0] == obs.tick:
            price = last[1]  # the same tick asks twice: once to size supply, once to price the shelf
        else:
            current = own.price if own is not None and own.price is not None else base[0]
            price = max(base[0], min(current, plan[0]) + self.surf_step)
            limit = self._surf_limit.get(store_id)
            if limit is not None and obs.tick - limit[1] < self.surf_hold:
                price = min(price, limit[0] - self.surf_step)
        price = max(base[0], min(price, plan[0]))
        self._surf[store_id] = (obs.tick, price)
        if price <= base[0]:
            return base
        units = _willing(obs, pools, price)
        if stock is not None:
            units = min(units, stock)
        return (price, units, units * (price - unit_cost)) if units > 0 else base


def _willing(obs: Observation, pools: Sequence[int], price: int) -> int:
    from spicebot.strategy.forecast import total_willing

    return total_willing(pools, price, obs.params, obs.wholesale_mean)


class PrizeAuction(_Prototype):
    """SpiceBot with the auction replaced by full-budget bidding on the best customer bases."""

    name = "prize_auction"
    description = (
        "SpiceBot's shop, but an auction that spends the whole budget on the stores that add most customers"
    )

    #: Cash kept per store for its first contracts, as a share of the starting budget. Sales refill
    #: it within a few ticks (the X-ray shows first sales on tick 2 with 2% of the budget).
    seed_share = 0.03
    #: While two slots are free, a store gets this share of what can be spent, moved towards
    #: ``split_high`` when nothing as good is still to come and towards ``split_low`` when better is.
    split_low = 0.40
    split_high = 0.70
    #: A store counts as "about as good" if it adds at least this share of the customers.
    similar = 0.85
    #: With two free slots, a clearly above-average store whose round is about to close almost
    #: unbid is taken for this share of the cash at most (0 = never).
    bargain_share = 0.04
    bargain_quality = 1.15
    #: A customer shared with rivals is worth less than one we have alone: rivals who price for
    #: rating pull the zone's price down (X-ray of the long games: 9 credits per customer and
    #: tick in a contested zone against 11.7 in a zone of our own).
    contested_worth = 0.8
    #: For the last slot: everything when no store about as good is still to come, this share of
    #: it when ``plenty`` or more are (losing then costs little: the next one takes the same cash).
    patient_share = 0.6
    plenty = 4
    #: Where this auction does not apply (several rounds open at once, a map whose zones are not
    #: published, a first store that may be the only way to avoid a DNQ) SpiceBot's own logic
    #: decides, with these ceilings in place of 35% and 25% (measured in E32).
    fallback_share = 0.6

    def __init__(self, cfg: AdaptiveConfig, **knobs: float) -> None:
        super().__init__(cfg, **knobs)
        self.cfg = replace(self.cfg, share_first=self.fallback_share, share_next=self.fallback_share)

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
            total += zone.population * ours / (ours + others) * (self.contested_worth if others else 1.0)
        return total

    def _adds(self, obs: Observation, store_id: int, entries: set[int]) -> float:
        """Customers our portfolio gains by owning ``store_id``, against a rival owning it if
        rivals were expected to buy it. Covers a second store in a zone we are already in and a
        store bought to keep a rival out."""
        mine = set(obs.my_store_ids)
        return self._portfolio(obs, mine | {store_id}, entries - {store_id}) - self._portfolio(
            obs, mine, entries
        )

    # ------------------------------------------------------------------ the auction

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        rules = obs.auction
        if rules is None:
            return None
        store = obs.stores.get(rnd.store_id) if rnd.store_id is not None else None
        owned = len(obs.my_store_ids)
        if (
            len(obs.open_rounds) > 1
            or store is None
            or not store.zone_ids
            or (owned == 0 and self._first_store_at_risk(obs))
        ):
            # Batches, unknown maps, and a first store that must not be missed: SpiceBot's own
            # logic, which prices such a bid from what stores have just sold for instead of
            # paying everything (live match `concurs-b`: 97,000 for one store of 113 customers).
            return super().auction_bid(obs, rnd, final=final)
        if not final or rnd.leader == obs.me:
            return None
        free = rules.max_stores_per_team - owned
        if free <= 0:
            return None

        entries = self._entries(obs)
        value = self._adds(obs, store.id, entries)
        if value <= 0:
            return None
        future = sorted(
            (
                self._adds(obs, sid, entries)
                for sid, s in obs.stores.items()
                if sid != store.id and s.owner is None and sid not in obs.auctioned_store_ids and s.zone_ids
            ),
            reverse=True,
        )
        seed = math.floor(self.seed_share * rules.starting_balance)
        spendable = max(0, obs.balance - seed * (owned + 1))

        # Is it worth a slot? It is if it is among the best we can still fill our slots with:
        # with two free slots the third best still to come is what passing would leave us with.
        fallback = future[free] if len(future) > free else 0.0
        if value >= self.similar * fallback or len(future) < free:
            if free == 1:
                # The last slot: cash has no other use. Short of everything only while losing is
                # cheap, that is while several stores as good are still to come.
                alike = sum(1 for v in future if v >= self.similar * value)
                ease = min(1.0, alike / self.plenty)
                limit = math.floor(spendable * (1.0 - (1.0 - self.patient_share) * ease))
            else:
                partner = future[0] if future else 0.0
                share = value / (value + partner) if partner > 0 else self.split_high
                limit = math.floor(spendable * max(self.split_low, min(self.split_high, share)))
            # Never more than a share of what the store should earn (SpiceBot's own ceiling; it
            # binds only where a store earns little against the budget: short games, tiny markets).
            worth = self._worth(obs, rnd)
            amount = limit if worth is None else min(limit, worth)
        elif (
            free >= 2
            and self.bargain_share > 0
            and future
            and value >= self.bargain_quality * future[len(future) // 2]
            and rnd.high_bid <= self.bargain_share * obs.balance
        ):
            amount = min(math.floor(self.bargain_share * obs.balance), spendable)
            amount = max(amount, rnd.high_bid + max(1, round(self.cfg.raise_fraction * amount)))
            amount = min(amount, math.floor(2 * self.bargain_share * obs.balance), spendable)
        else:
            return None
        amount = self._within_rival_cash(obs, int(min(amount, rules.max_bid, obs.balance)))
        if amount < rules.min_bid or amount <= rnd.high_bid:
            return None
        return amount


class EnhancedV2(PrizeAuction):
    """`enhanced` v2: version 1, with its own logic where several rounds are open together.

    One round at a time (sequential auction) it is version 1 to the credit: its two-slot budget
    is what gives the second store its money (live, 5 December: a second store of 258 customers
    for 38,000, where SpiceBot's had 189 for 15,500).

    Rounds open together (zone-parallel auction) are what version 1 hands to SpiceBot's own
    logic, and where SpiceBot is weakest (live rank 12.0). Here one bid per batch goes to the
    store that adds most customers, where:
    - a zone-mate that nobody has bid on by the final call is expected to stay unsold (how often
      that holds is learned during the auction), and a rival that leads more rounds than it has
      slots is not expected to own them all;
    - stores about as good count as the same store, and the one cheapest to win is taken;
    - a slot is kept for a later batch unless this store is as good as what is still to come;
    - the ceiling is version 1's, and the bid moves between what stores have cost in this auction
      and that ceiling, by how hard the store is to replace.

    Tried and dropped: the same shading of the bid in the sequential auction. In the simulator
    it changed nothing (five duels within noise); live, in the same matches as version 1, it lost
    the store both wanted to the bot that bid its whole ceiling (v1 ahead in 4 of 6 games).
    """

    name = "enhanced_v2"
    description = "enhanced v1, with its own logic for rounds open together (zone-parallel auction)"

    #: The price to beat: this far above the dearest of the last ``market_memory`` stores sold,
    #: and this far above the bid visible at the final call. Replayed on the 518 rounds for good
    #: stores of the live games, 1.1 times the dearest of five wins 88% of them at 45,000 on
    #: average; the whole ceiling wins 95% at 60,000.
    market_markup = 1.1
    market_memory = 5
    visible_markup = 1.05
    #: Before any store has been sold there is nothing to go by: this share of the ceiling.
    blind_share = 0.75
    #: Chance that a store nobody has bid on at the final call is sold all the same, before this
    #: auction has shown its own figure (weighed as ``late_sale_weight`` rounds).
    late_sale_prior = 0.35
    late_sale_weight = 4.0
    #: In a batch, a store is worth a slot if it adds this share of what the best store still to
    #: come is expected to add (the second best while two slots are free).
    parallel_bar = 0.9

    def __init__(self, cfg: AdaptiveConfig, **knobs: float) -> None:
        super().__init__(cfg, **knobs)
        self._v2_closed = 0
        self._final_seen: dict[int, int] = {}  # store id -> bid visible at its final call
        self._unbid_seen = 0  # rounds with no bid at the final call ...
        self._unbid_sold = 0  # ... that a rival won all the same
        self._late_prices: list[int] = []  # what those cost
        self._batch_choice: tuple[frozenset[int], int | None, int] | None = None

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
        weight = self.late_sale_weight
        return (self.late_sale_prior * weight + self._unbid_sold) / (weight + self._unbid_seen)

    def _price_to_beat(self, obs: Observation, rnd: RoundInfo, limit: int) -> int:
        """What it takes to win this round, as far as this auction has shown: above the bid in
        view and above what stores have just sold for."""
        step = max(1, round(self.cfg.raise_fraction * limit))
        need = max(rnd.high_bid + step, math.ceil(self.visible_markup * rnd.high_bid))
        sold = [b for b in obs.closing_bids if b > 0][-self.market_memory :]
        if sold:
            need = max(need, math.ceil(self.market_markup * max(sold)))
        else:
            need = max(need, math.floor(self.blind_share * limit))
        return min(need, limit)

    def _shaded(self, need: int, limit: int, alike: int) -> int:
        """Between the price to beat and the ceiling: the ceiling when nothing as good is still to
        come, the price to beat when ``plenty`` are (losing then costs one round)."""
        urgency = 1.0 - min(1.0, alike / self.plenty)
        return math.floor(need + (limit - need) * urgency)

    # ------------------------------------------------------------------ the auction

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        rules = obs.auction
        if rules is None:
            return None
        self._watch(obs, final=final)
        map_known = all(
            s.zone_ids
            for sid, s in obs.stores.items()
            if s.owner is None and sid not in obs.auctioned_store_ids
        )
        if not map_known:
            # Zones published only as rounds open: SpiceBot's own logic, which estimates the stores
            # it has not seen (version 1 takes whatever is in front of it at its full ceiling).
            return AdaptiveAgent.auction_bid(self, obs, rnd, final=final)
        if len(obs.open_rounds) <= 1:
            return super().auction_bid(obs, rnd, final=final)  # one round at a time: version 1, unchanged
        store = obs.stores.get(rnd.store_id) if rnd.store_id is not None else None
        owned = len(obs.my_store_ids)
        if store is None or (owned == 0 and self._first_store_at_risk(obs)):
            # A first store that must not be missed: SpiceBot's own logic.
            return AdaptiveAgent.auction_bid(self, obs, rnd, final=final)
        if not final or rnd.leader == obs.me:
            return None
        free = rules.max_stores_per_team - owned
        if free <= 0:
            return None
        return self._batch_bid(obs, rnd, free)

    def _ceiling(self, obs: Observation, value: float, future: Sequence[float], free: int) -> tuple[int, int]:
        """(ceiling, stores about as good still to come), as version 1 sets them."""
        assert obs.auction is not None
        seed = math.floor(self.seed_share * obs.auction.starting_balance)
        owned = len(obs.my_store_ids)
        spendable = max(0, obs.balance - seed * (owned + 1))
        alike = sum(1 for v in future if v >= self.similar * value)
        if free == 1:
            ease = min(1.0, alike / self.plenty)
            limit = math.floor(spendable * (1.0 - (1.0 - self.patient_share) * ease))
        else:
            partner = future[0] if future else 0.0
            share = value / (value + partner) if partner > 0 else self.split_high
            limit = math.floor(spendable * max(self.split_low, min(self.split_high, share)))
        return limit, alike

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
            shared = 1.0 - (1.0 - self.contested_worth) * min(1.0, others)
            total += zone.population * ours / (ours + others) * shared
        return total

    def _batch_bid(self, obs: Observation, rnd: RoundInfo, free: int) -> int | None:
        key = frozenset(r.round_id for r in obs.open_rounds)
        if self._batch_choice is None or self._batch_choice[0] != key:
            self._batch_choice = (key, *self._choose_in_batch(obs, free))
        _, round_id, amount = self._batch_choice
        return amount if round_id == rnd.round_id and amount > rnd.high_bid else None

    def _choose_in_batch(self, obs: Observation, free: int) -> tuple[int | None, int]:
        """(round, amount) of the one bid this batch gets, or (None, 0)."""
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
        mine = set(obs.my_store_ids)
        base = self._expected(obs, mine, chance)

        def adds(sid: int) -> float:
            return self._expected(obs, mine | {sid}, chance) - base

        future = sorted((adds(sid) for sid in to_come), reverse=True)
        # A slot is kept for later unless this store is about as good as the best still to come:
        # what a later batch turns out to be worth is seen at its own final call, as now.
        bar = self.parallel_bar * (future[free - 1] if len(future) >= free else 0.0)
        seed = math.floor(self.seed_share * rules.starting_balance)
        spendable = max(0, obs.balance - seed * (len(mine) + 1))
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
                opening = math.floor(self.bargain_share * obs.balance)
                need = max(
                    rules.min_bid,
                    opening,
                    math.ceil(self.market_markup * max(self._late_prices[-self.market_memory :], default=0)),
                )
                need = min(need, limit)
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
        value, need, round_id, amount = min(
            (o for o in offers if o[0] >= self.similar * best), key=lambda o: (o[1], -o[0])
        )
        return round_id, amount


class PrizeAndSurf(CapSurfPricing, PrizeAuction):
    """Both changes together."""

    name = "prize_surf"
    description = "SpiceBot with the full-budget auction and the price search at the rating ceiling"


class QueueJump(EnhancedV2):
    """`enhanced_v2` whose supplier premium is not capped at the next dearer supplier's list price
    when that supplier has no free room (E41).

    The shop offers ``queue_premium`` over list at suppliers the market is likely to fill, but never
    more than the list price of the next dearer supplier: past that, the dearer supplier would be
    cheaper. Against the round-2 OpenAI bots, which pay +2..+7 and lock the cheap capacity with
    24-50 tick contracts, the dearer supplier is usually full as well, and the cap leaves our
    requests behind theirs in every queue. Here the cap counts only dearer suppliers with room."""

    name = "queue_jump"
    description = "enhanced_v2 with the supplier premium capped only by dearer suppliers that still have room"

    def _order(self, obs, store_id, qty, duration, budget, claimed, held, share, market):  # type: ignore[no-untyped-def]
        from spicebot.core.model import SubmitContract

        orders: list = []
        spent = 0
        left = qty
        ladder = sorted(obs.suppliers.values(), key=lambda s: (s.price, s.id))
        cheaper_capacity = 0
        for i, sup in enumerate(ladder):
            contested = cheaper_capacity < market * self.cfg.contention_factor
            cheaper_capacity += sup.capacity
            if left < self.cfg.min_order_qty:
                break
            room = sup.free - claimed.get(sup.id, 0)
            fair = math.floor(sup.capacity * share * self.cfg.fair_share_factor) - held.get(sup.id, 0)
            chunk = min(left, room, fair)
            offer = sup.price
            if contested and self.cfg.queue_premium > 0:
                dearer = [s.price for s in ladder[i + 1 :] if s.price > sup.price and s.free - claimed.get(s.id, 0) > 0]
                ceiling = min(dearer) if dearer else sup.price + self.cfg.queue_premium
                offer = max(sup.price, min(sup.price + self.cfg.queue_premium, ceiling))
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


class PremiumOnEvidence(EnhancedV2):
    """`enhanced_v2` that raises its premium at a supplier only after a contract of ours stayed in
    that supplier's queue (E41).

    A fixed premium of 5 instead of 1 wins against the round-2 OpenAI bots (they pay +2..+7) and
    loses against rivals who pay list price (strong19: worse in 74 of 80 games). The evidence that
    list + 1 loses a queue is our own: a contract still QUEUED a tick after it could first have
    activated. That supplier then gets ``high_premium`` for ``memory`` ticks (capped, as always, at
    the next dearer supplier's list price, unless ``jump`` lifts that cap for full dearer ones)."""

    name = "premium_on_evidence"
    description = "enhanced_v2 whose supplier premium rises to 5 for 50 ticks at a supplier where our contract stayed queued"

    high_premium = 5
    memory = 50
    jump = 0

    def __init__(self, cfg: AdaptiveConfig, **knobs: float) -> None:
        super().__init__(cfg, **knobs)
        self._hot: dict[int, int] = {}  # supplier id -> last tick it held one of our contracts in the queue

    def _order(self, obs, store_id, qty, duration, budget, claimed, held, share, market):  # type: ignore[no-untyped-def]
        from spicebot.core.model import SubmitContract

        for c in obs.contracts:
            signed = c.end_tick - c.duration
            if not c.active and obs.tick >= signed + 2:
                self._hot[c.supplier_id] = obs.tick
        orders: list = []
        spent = 0
        left = qty
        ladder = sorted(obs.suppliers.values(), key=lambda s: (s.price, s.id))
        cheaper_capacity = 0
        for i, sup in enumerate(ladder):
            contested = cheaper_capacity < market * self.cfg.contention_factor
            cheaper_capacity += sup.capacity
            if left < self.cfg.min_order_qty:
                break
            room = sup.free - claimed.get(sup.id, 0)
            fair = math.floor(sup.capacity * share * self.cfg.fair_share_factor) - held.get(sup.id, 0)
            chunk = min(left, room, fair)
            offer = sup.price
            hot = obs.tick - self._hot.get(sup.id, -10**9) <= self.memory
            premium = int(self.high_premium) if hot else self.cfg.queue_premium
            if contested and premium > 0:
                dearer = [s.price for s in ladder[i + 1 :] if s.price > sup.price
                          and (not self.jump or s.free - claimed.get(s.id, 0) > 0)]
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


class GrowthStart(EnhancedV2):
    """`enhanced_v2` with a cash-poor start that grows faster (E44).

    In the first practice match (E42) the bot left the auction with 12,741 and spent 60 ticks on
    3-tick contracts: the shop's choice of length values every unit at the reservation price, so
    with little cash it always takes the shortest contract that buys all the units, at 1.4-1.5
    times the list price per unit delivered. The rivals that grew twice as fast bought fewer units
    on 5-10 tick contracts. Two changes, both only while cash cannot pay for all the units:

      * the length is the one with the highest return on the cash it ties up (profit of its
        deliveries at today's selling price, over the prepayment and the ticks it is held), unless
        a longer one still pays for every unit;
      * the cash is split between the stores in proportion to what each lacks, instead of the
        first store taking it all (in E42 the smaller store stood closed for 12 ticks).

    ``set``: use {"evidence_premium": 5} to measure it on top of `enhanced_v3`."""

    name = "growth_start"
    description = "enhanced_v2 whose cash-poor start picks contract lengths by return on cash and shares the cash between its stores"

    def __init__(self, cfg: AdaptiveConfig, **knobs: float) -> None:
        super().__init__(cfg, **knobs)
        self._share = 1.0

    def _selling_price(self, obs: Observation) -> float:
        closed = reservation_price(obs.params.demand_elasticity_k, obs.wholesale_mean)
        prices = [o.price for o in obs.own.values() if o.price is not None and o.price < closed]
        # No store priced to sell yet: the one-tick profit price at the cheapest list price.
        cheapest = min(s.price for s in obs.suppliers.values())
        return sum(prices) / len(prices) if prices else (closed + cheapest) / 2.0

    def _duration(self, obs: Observation, units_per_tick: int = 0, budget: int = 0) -> int | None:
        self._share = 1.0
        longest = BaselineAgent._duration(self, obs, units_per_tick, budget)
        if longest is None or not self.cfg.cash_aware_duration or units_per_tick <= 0 or not obs.suppliers:
            return longest
        price = min(s.price for s in obs.suppliers.values()) + self.cfg.queue_premium
        whole = budget // (units_per_tick * price)  # the longest contract that still buys every unit
        if whole >= longest:
            return longest
        sell = self._selling_price(obs)

        def growth(length: int) -> tuple[float, int]:
            overhead = self._overhead(obs, length)
            rolled = overhead < length / (length - 1) - 1e-9
            deliveries = length - 2 if rolled else length - 1
            if deliveries < 1:
                return -1.0, length
            gain = deliveries * (sell - price * overhead)
            return gain / (price * length) / (deliveries + 1), length

        best = max(range(self.cfg.min_duration, longest + 1), key=growth)
        if growth(best)[0] <= 0:
            return super()._duration(obs, units_per_tick, budget)
        chosen = max(best, min(whole, longest))
        self._share = min(1.0, budget / (units_per_tick * price * chosen))
        return chosen

    def _order(self, obs, store_id, qty, duration, budget, claimed, held, share, market):  # type: ignore[no-untyped-def]
        if self._share < 1.0:
            qty = max(self.cfg.min_order_qty, math.floor(qty * self._share))
        return super()._order(obs, store_id, qty, duration, budget, claimed, held, share, market)


PROTOTYPES: Mapping[str, type[AdaptiveAgent]] = {
    cls.name: cls
    for cls in (PrizeAuction, CapSurfPricing, PrizeAndSurf, EnhancedV2, QueueJump, PremiumOnEvidence, GrowthStart)
}


def build_prototype(spec: Mapping[str, Any], table: Mapping[str, Any]) -> AdaptiveAgent:
    """A prototype from an arena spec ``{"kind": "prototype", "name": ..., "set": {...}, "knobs": {...}}``.
    ``set`` changes keys of ``[strategy.adaptive]`` as for SpiceBot; ``knobs`` are the prototype's own."""
    name = spec.get("name")
    if name not in PROTOTYPES:
        raise ValueError(f"prototip necunoscut: {name!r}")
    return PROTOTYPES[name](AdaptiveConfig.from_strategy(table), **(spec.get("knobs") or {}))
