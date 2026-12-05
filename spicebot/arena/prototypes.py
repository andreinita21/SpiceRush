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
from spicebot.strategy.adaptive import AdaptiveAgent, AdaptiveConfig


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
    description = "SpiceBot, but at the rating ceiling it raises the price step by step until the rating gives"

    surf_step = 1
    surf_hold = 25

    def __init__(self, cfg: AdaptiveConfig, **knobs: float) -> None:
        super().__init__(cfg, **knobs)
        self._surf: dict[int, tuple[int, int]] = {}      # store -> (tick decided, price)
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
    description = "SpiceBot's shop, but an auction that spends the whole budget on the stores that add most customers"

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
            sid for sid, s in obs.stores.items()
            if s.owner is None and sid not in obs.auctioned_store_ids and s.zone_ids
        ]
        owners = {z.id: sum(1 for sid in z.store_ids if sid in obs.stores and obs.stores[sid].owner is not None)
                  for z in obs.zones.values()}
        entered: set[int] = set()
        for _ in range(min(self._rival_open_slots(obs), len(candidates))):
            best, best_value = None, 0.0
            for sid in candidates:
                if sid in entered:
                    continue
                value = sum(obs.zones[z].population / (1 + owners[z]) for z in obs.stores[sid].zone_ids or () if z in obs.zones)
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
                1 for sid in zone.store_ids
                if sid not in mine and sid in obs.stores
                and (obs.stores[sid].owner not in (None, obs.me) or sid in rival_entries)
            )
            total += zone.population * ours / (ours + others) * (self.contested_worth if others else 1.0)
        return total

    def _adds(self, obs: Observation, store_id: int, entries: set[int]) -> float:
        """Customers our portfolio gains by owning ``store_id``, against a rival owning it if
        rivals were expected to buy it. Covers a second store in a zone we are already in and a
        store bought to keep a rival out."""
        mine = set(obs.my_store_ids)
        return self._portfolio(obs, mine | {store_id}, entries - {store_id}) - self._portfolio(obs, mine, entries)

    # ------------------------------------------------------------------ the auction

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        rules = obs.auction
        if rules is None:
            return None
        store = obs.stores.get(rnd.store_id) if rnd.store_id is not None else None
        owned = len(obs.my_store_ids)
        if (len(obs.open_rounds) > 1 or store is None or not store.zone_ids
                or (owned == 0 and self._first_store_at_risk(obs))):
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
            (self._adds(obs, sid, entries) for sid, s in obs.stores.items()
             if sid != store.id and s.owner is None and sid not in obs.auctioned_store_ids and s.zone_ids),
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
        elif (free >= 2 and self.bargain_share > 0 and future
              and value >= self.bargain_quality * future[len(future) // 2]
              and rnd.high_bid <= self.bargain_share * obs.balance):
            amount = min(math.floor(self.bargain_share * obs.balance), spendable)
            amount = max(amount, rnd.high_bid + max(1, round(self.cfg.raise_fraction * amount)))
            amount = min(amount, math.floor(2 * self.bargain_share * obs.balance), spendable)
        else:
            return None
        amount = self._within_rival_cash(obs, int(min(amount, rules.max_bid, obs.balance)))
        if amount < rules.min_bid or amount <= rnd.high_bid:
            return None
        return amount


class PrizeAndSurf(CapSurfPricing, PrizeAuction):
    """Both changes together."""

    name = "prize_surf"
    description = "SpiceBot with the full-budget auction and the price search at the rating ceiling"


PROTOTYPES: Mapping[str, type[AdaptiveAgent]] = {
    cls.name: cls for cls in (PrizeAuction, CapSurfPricing, PrizeAndSurf)
}


def build_prototype(spec: Mapping[str, Any], table: Mapping[str, Any]) -> AdaptiveAgent:
    """A prototype from an arena spec ``{"kind": "prototype", "name": ..., "set": {...}, "knobs": {...}}``.
    ``set`` changes keys of ``[strategy.adaptive]`` as for SpiceBot; ``knobs`` are the prototype's own."""
    name = spec.get("name")
    if name not in PROTOTYPES:
        raise ValueError(f"prototip necunoscut: {name!r}")
    return PROTOTYPES[name](AdaptiveConfig.from_strategy(table), **(spec.get("knobs") or {}))
