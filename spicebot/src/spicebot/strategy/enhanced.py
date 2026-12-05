"""SpiceBot enhanced: the adaptive strategy with an auction that turns cash into customers.

A separate strategy (``strategy.name = "enhanced"``); ``adaptive`` stays exactly as shipped. The shop
(prices, contracts, rating) is the adaptive strategy's, unchanged. What changes is the auction:

* **Prize auction** (Fable's ``prize_auction`` prototype, ``arena/prototypes.py``, measured in
  docs/EXPERIMENTS.md E32 and E33). In a game of hundreds of ticks a customer is worth thousands of
  credits and the whole budget is worth a handful of customers: cash left after the auction buys
  almost nothing, a customer missed is missed for the whole game. So every store is valued by the
  customers it adds to our portfolio once rivals have filled their own slots (a greedy entry model),
  only stores in the top tier of what is still obtainable get a bid, and the bid is most of the
  cash: a share between ``prize_split_low`` and ``prize_split_high`` while two slots are free, up
  to everything but the seed money for the last slot. Never above the adaptive strategy's ceiling
  of what the store should earn (``value_bid_share``), which binds in short games.
  Where it does not apply (several rounds open at once, a map whose zones are not published, a
  first store that may be the only way to avoid a DNQ) the adaptive strategy's own auction decides.
* **Secure zones** (docs/VISION.md, switch A: the monopolist's lesson). A zone where we would hold
  every store can never be entered by a rival: its customers are ours for the whole game and its
  price is not pulled down by anyone. ``secure_zone_worth`` weighs such a zone above one we merely
  hold alone for now (1 = off).
* **Tie-break** (E31, ``concurs-a-m004``: bids identical to the credit, the earliest wins). Every
  bid of ours gets a few credits that depend on our team name, so that another bot computing the
  same amount, or a rival bidding a round number, does not take the store on arrival order
  (``tie_spread``; 0 = off).

Every addition has its own key in ``[strategy.enhanced]``.
"""

from __future__ import annotations

import math
import zlib
from collections.abc import Mapping
from dataclasses import dataclass

from spicebot.config import parse_section, setting
from spicebot.core.model import Observation, RoundInfo
from spicebot.strategy.adaptive import AdaptiveAgent, AdaptiveConfig

#: A clearly good store that nobody is bidding for is taken with two slots free for at most this
#: many times ``prize_bargain_share`` of the cash: one raise over the cheap bid, not a contest.
BARGAIN_STRETCH = 2


@dataclass(frozen=True, slots=True)
class EnhancedConfig(AdaptiveConfig):
    prize_auction: bool = setting()
    prize_seed_share: float = setting(ge=0, le=1)
    prize_split_low: float = setting(ge=0, le=1)
    prize_split_high: float = setting(ge=0, le=1)
    prize_similar: float = setting(gt=0, le=1)
    prize_bargain_share: float = setting(ge=0, le=1)
    prize_bargain_quality: float = setting(ge=0)
    prize_contested_worth: float = setting(gt=0, le=1)
    prize_patient_share: float = setting(ge=0, le=1)
    prize_plenty: int = setting(ge=1)
    secure_zone_worth: float = setting(ge=1)
    tie_spread: int = setting(ge=0)

    @classmethod
    def from_strategy(cls, strategy: Mapping[str, object]) -> EnhancedConfig:
        """``[strategy.enhanced]`` over ``[strategy.adaptive]`` over ``[strategy.baseline]``."""
        merged = {
            **dict(strategy.get("baseline", {}) or {}),  # type: ignore[call-overload]
            **dict(strategy.get("adaptive", {}) or {}),  # type: ignore[call-overload]
            **dict(strategy.get("enhanced", {}) or {}),  # type: ignore[call-overload]
        }
        return parse_section("strategy.enhanced", cls, merged)


class EnhancedAgent(AdaptiveAgent):
    name = "enhanced"

    def __init__(self, cfg: EnhancedConfig) -> None:
        super().__init__(cfg)
        self.cfg: EnhancedConfig = cfg
        self._tie: int | None = None

    # ------------------------------------------------------------------ auction

    def _choose_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        rules = obs.auction
        assert rules is not None
        store = obs.stores.get(rnd.store_id) if rnd.store_id is not None else None
        if (not self.cfg.prize_auction or len(obs.open_rounds) > 1 or store is None or not store.zone_ids
                or (not obs.my_store_ids and self._first_store_at_risk(obs))):
            # Batches, unknown maps, and a first store that must not be missed: the adaptive auction,
            # which prices such a bid from what stores have just sold for instead of paying everything
            # (live match `concurs-b`: 97,000 for one store of 113 customers).
            return self._tie_break(obs, super()._choose_bid(obs, rnd, final=final))
        if not final or rnd.leader == obs.me:
            return None
        return self._prize_bid(obs, rnd, store.id)

    def _prize_bid(self, obs: Observation, rnd: RoundInfo, store_id: int) -> int | None:
        rules = obs.auction
        assert rules is not None
        owned = len(obs.my_store_ids)
        free = rules.max_stores_per_team - owned
        if free <= 0:
            return None
        entries = self._entries(obs)
        value = self._adds(obs, store_id, entries)
        if value <= 0:
            return None
        future = sorted(
            (self._adds(obs, sid, entries) for sid in self._unsold(obs) if sid != store_id),
            reverse=True,
        )
        seed = math.floor(self.cfg.prize_seed_share * rules.starting_balance)
        spendable = max(0, obs.balance - seed * (owned + 1))

        # Worth a slot if it is among the best we can still fill our slots with: with two free
        # slots, the third best still to come is what passing would leave us with.
        fallback = future[free] if len(future) > free else 0.0
        if value >= self.cfg.prize_similar * fallback or len(future) < free:
            if free == 1:
                # The last slot: cash has no other use. Short of everything only while losing is
                # cheap, that is while several stores as good are still to come.
                alike = sum(1 for v in future if v >= self.cfg.prize_similar * value)
                ease = min(1.0, alike / self.cfg.prize_plenty)
                limit = math.floor(spendable * (1.0 - (1.0 - self.cfg.prize_patient_share) * ease))
            else:
                partner = future[0] if future else 0.0
                share = value / (value + partner) if partner > 0 else self.cfg.prize_split_high
                limit = math.floor(spendable * max(self.cfg.prize_split_low, min(self.cfg.prize_split_high, share)))
            worth = self._worth(obs, rnd)
            amount = limit if worth is None else min(limit, worth)
        elif (free > 1 and self.cfg.prize_bargain_share > 0 and future
              and value >= self.cfg.prize_bargain_quality * future[len(future) // 2]
              and rnd.high_bid <= self.cfg.prize_bargain_share * obs.balance):
            cheap = math.floor(self.cfg.prize_bargain_share * obs.balance)
            amount = min(cheap, spendable)
            amount = max(amount, rnd.high_bid + max(1, round(self.cfg.raise_fraction * amount)))
            amount = min(amount, BARGAIN_STRETCH * cheap, spendable)
        else:
            return None
        amount = self._tie_break(obs, int(amount))
        assert amount is not None
        amount = self._within_rival_cash(obs, int(min(amount, rules.max_bid, obs.balance)))
        if amount < rules.min_bid or amount <= rnd.high_bid:
            return None
        return amount

    def _tie_break(self, obs: Observation, amount: int | None) -> int | None:
        """``amount`` plus a few credits of our own, within what we may bid."""
        if amount is None or self.cfg.tie_spread <= 0 or obs.auction is None:
            return amount
        if self._tie is None:
            self._tie = 1 + zlib.crc32(obs.me.encode("utf-8")) % self.cfg.tie_spread
        return min(amount + self._tie, obs.auction.max_bid, obs.balance)

    # ------------------------------------------------------------------ what a store adds

    @staticmethod
    def _unsold(obs: Observation) -> list[int]:
        return [
            sid for sid, s in obs.stores.items()
            if s.owner is None and sid not in obs.auctioned_store_ids and s.zone_ids
        ]

    def _entries(self, obs: Observation) -> set[int]:
        """Stores rivals are expected to end up buying among those not sold yet: they fill their
        free slots with the stores that bring most customers, one at a time, each purchase making
        its zone-mates less attractive (the way a field of sensible bidders spreads over a map)."""
        candidates = self._unsold(obs)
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
                    obs.zones[z].population / (1 + owners[z]) for z in obs.stores[sid].zone_ids or () if z in obs.zones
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
        """Customers of a set of stores when rivals own what they own plus ``rival_entries``.
        A customer shared with rivals is worth ``prize_contested_worth`` of one we serve alone
        (rivals who price for rating pull the zone's price down), and one in a zone where we hold
        every store ``secure_zone_worth`` (nobody can ever come in)."""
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
            if others:
                weight = self.cfg.prize_contested_worth
            elif ours >= len(zone.store_ids):
                weight = self.cfg.secure_zone_worth
            else:
                weight = 1.0
            total += zone.population * ours / (ours + others) * weight
        return total

    def _adds(self, obs: Observation, store_id: int, entries: set[int]) -> float:
        """Customers our portfolio gains by owning ``store_id``, against a rival owning it if rivals
        were expected to buy it (covers a second store in a zone we are in, and keeping a rival out)."""
        mine = set(obs.my_store_ids)
        return self._portfolio(obs, mine | {store_id}, entries - {store_id}) - self._portfolio(obs, mine, entries)
