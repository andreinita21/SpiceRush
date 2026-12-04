"""Adaptive strategy: the baseline plus measures whose effect was measured in the simulator.

Every addition has its own switch in ``[strategy.adaptive]``; with all of them off this agent
behaves exactly like the baseline, which is how each one is evaluated (docs/BENCHMARKS.md).

* **Contract rolling.** A contract is replaced two ticks before its end and cancelled one tick
  before it, once the replacement is delivering. The refund for the unused part is worth more
  than the final delivery, so each delivered unit costs less (docs/FINANCIAL_STRATEGY.md).
* **Cash-aware contract length.** When cash cannot pay the longest contract for all the units
  needed, sign shorter contracts for the full quantity instead of long ones for part of it.
* **Pricing for rating.** A lower price than the rivals in a zone raises our rating and so our
  share of that zone's customers for the rest of the game. The price is chosen to maximise this
  tick's profit plus the estimated value of the rating change. What rivals charge is not
  published; it is inferred each tick from how our own rating moved.
* **Several rounds open at once.** Only one bid fits in the last moments of a batch, so the
  decisive bid goes to the best store on offer; zone-mates that already have a bidder count as
  competitors when a store is valued.
* **Never without a store.** A team without a store is DNQ and ranks below every classified
  team in the combined standings. For a first store, what we are prepared to pay rises with the
  shortage of stores, up to everything we can spend. What we actually bid stays just above the
  visible bid until there is evidence that this is not enough: each last-moment bid that loses
  raises the next one, and when the stores left no longer cover the teams without one the bid
  is the whole amount.
* **Stores not seen yet.** Without map geometry a store's zones are revealed only when its round
  opens, so early in the auction every store looks alone in its zone. The neighbours still to
  come are estimated from the number of stores not placed yet, both when a store is valued and
  when it is compared with what may still come up.
* **Learning demand.** How much a customer buys and the price nobody pays are hidden settings.
  The documented defaults are used as a starting belief only: the first prices are cautious and
  differ between stores, and from then on the demand curve measured from our own sales replaces
  the belief (:mod:`spicebot.strategy.estimator`).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from spicebot.api.contract import MAX_RETAIL_PRICE, PHASE_PLAYING
from spicebot.config import parse_section, setting
from spicebot.core.model import CancelContract, ContractInfo, Observation, RoundInfo, SubmitContract
from spicebot.rules.formulas import (
    FIRST_DELIVERY_AFTER_TICKS,
    SHORTEST_DELIVERING_DURATION,
    allocate_stock,
    customers_for,
    demand_fraction,
    demand_pool,
    fulfillment_delta,
    jround,
    max_contract_duration,
    reservation_price,
)
from spicebot.strategy.baseline import BaselineAgent, BaselineConfig
from spicebot.strategy.estimator import DemandEstimator
from spicebot.strategy.forecast import peak_profit_per_customer, total_willing, zone_pools


@dataclass(frozen=True, slots=True)
class AdaptiveConfig(BaselineConfig):
    roll_contracts: bool = setting()
    min_roll_duration: int = setting(ge=SHORTEST_DELIVERING_DURATION)
    contract_budget: int = setting(ge=1)
    roll_budget_share: float = setting(gt=0, le=1)
    cash_aware_duration: bool = setting()
    margin_aware_duration: bool = setting()
    rating_weight: float = setting(ge=0)
    assumed_ticks: int = setting(ge=1)
    rival_price_memory: float = setting(ge=0, le=1)
    min_margin: float = setting(ge=0)
    parallel_select: bool = setting()
    quality_slack_full: float = setting(ge=1)
    quality_relax_share: float = setting(ge=0, le=1)
    quality_loss_decay: float = setting(gt=0, le=1)
    estimate_unseen_stores: bool = setting()
    unseen_store_threshold: float = setting(ge=0)
    max_reserve_share: float = setting(ge=0, le=1)
    last_resort_reserve_share: float = setting(ge=0, le=1)
    first_store_cover: float = setting(ge=1)
    first_store_protection: bool = setting()
    cap_at_rival_cash: bool = setting()
    first_store_confidence: float = setting(ge=0, le=1)
    bootstrap_reserve_share: float = setting(ge=0, le=1)
    first_store_all_in: bool = setting()
    parallel_safety_bids: bool = setting()
    loss_escalation: float = setting(ge=0, le=1)
    snipe_markup: float = setting(ge=0)
    snipe_memory: int = setting(ge=1)
    snipe_quality_band: float = setting(ge=0, le=1)
    value_bid_share: float = setting(ge=0)
    rating_within_stock: bool = setting()
    rival_reading_tolerance: float = setting(ge=0, le=1)
    rival_reading_units: float = setting(ge=0)
    learn_demand: bool = setting()
    demand_min_spread: float = setting(gt=0)
    demand_memory: int = setting(ge=2)
    initial_markup: float = setting(gt=0, le=1)
    initial_supply_share: float = setting(gt=0, le=1)
    sold_out_step: float = setting(gt=0, le=1)

    @classmethod
    def from_strategy(cls, strategy: Mapping[str, Any]) -> AdaptiveConfig:
        """``[strategy.adaptive]`` laid over ``[strategy.baseline]``: shared behaviour keeps the
        baseline's values unless the adaptive table overrides them."""
        merged = {**strategy.get("baseline", {}), **strategy.get("adaptive", {})}
        return parse_section("strategy.adaptive", cls, merged)


#: Searches over more candidates than this look at a coarse grid of about _COARSE_POINTS first,
#: then around its best. A bound on work per decision, not a property of the game.
_EXHAUSTIVE_CANDIDATES = 160
_COARSE_POINTS = 64
#: Two values this close are the same as far as floating point can tell.
_EPS = 1e-9
#: Rolling a contract (docs/FINANCIAL_STRATEGY.md, section 2). Its replacement is ordered
#: FIRST_DELIVERY_AFTER_TICKS before it ends, so the new deliveries take over without a gap, and
#: the contract itself is cancelled _ROLL_CANCEL_BEFORE_END tick before its end, which forgoes
#: that many deliveries. The refund clock starts at activation, one tick after signing, so the
#: cancellation gives back one prepaid tick more than that. These follow from the contract rules.
_ROLL_CANCEL_BEFORE_END = 1
_ROLL_REFUNDED_TICKS = _ROLL_CANCEL_BEFORE_END + 1


def _coarse_to_fine(candidates: range, key: Callable[[int], Any]) -> int:
    """``min(candidates, key=key)`` for a key that varies smoothly: all candidates when they are
    few, otherwise every n-th one and then the neighbourhood of the best of those. Prices span
    thousands of credits where goods are dear; around the default prices nothing changes."""
    if len(candidates) <= _EXHAUSTIVE_CANDIDATES:
        return min(candidates, key=key)
    step = math.ceil(len(candidates) / _COARSE_POINTS)
    coarse = min(candidates[::step], key=key)
    near = range(max(candidates.start, coarse - step), min(candidates.stop, coarse + step + 1))
    return min(near, key=key)


@dataclass(frozen=True, slots=True)
class _Rival:
    """Another store selling in one of our zones. ``price`` is known only for our own stores."""

    pool: int
    price: int | None


@dataclass(frozen=True, slots=True)
class _Memo:
    """What we set and expected for one store, kept one tick to read the rating change against."""

    tick: int
    price: int
    stock: int
    rating: float
    customers: float
    pools: tuple[int, ...]
    rivals: tuple[tuple[_Rival, ...], ...]


class AdaptiveAgent(BaselineAgent):
    name = "adaptive"

    def __init__(self, cfg: AdaptiveConfig) -> None:
        super().__init__(cfg)
        self.cfg: AdaptiveConfig = cfg
        self._rival_price: dict[int, float] = {}  # our store id -> effective price of its rivals
        self._memo: dict[int, _Memo] = {}
        self._demand: DemandEstimator | None = None
        self._sold_out_at: dict[int, int] = {}  # store id -> price at which its shelf emptied last tick
        self._contracts_signed = 0
        self._last_tick = -1
        self._awaited: set[int] = set()  # stores with a decisive bid of ours whose round is not closed yet
        self._lost_bids = 0
        self._rounds_seen = 0
        #: store id -> (highest bid visible at the final call, how good we thought the store was)
        self._visible: dict[int, tuple[int, float]] = {}
        #: (quality, closing price) of rounds a rival won above what was visible at the final call
        self._sniped: list[tuple[float, int]] = []

    # ------------------------------------------------------------------ auction

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if obs.auction is None:
            return None
        self._count_lost_bids(obs)
        if final and self.cfg.snipe_markup > 0:
            for r in (*obs.open_rounds, rnd):
                if r.store_id is not None and r.store_id not in self._visible:
                    self._visible[r.store_id] = (r.high_bid, self._quality(obs, r))
        amount = self._choose_bid(obs, rnd, final=final)
        if amount is not None and rnd.store_id is not None and (final or len(obs.open_rounds) <= 1):
            self._awaited.add(rnd.store_id)  # a decisive bid: losing it is evidence of what rivals pay
        return amount

    def _choose_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        assert obs.auction is not None
        ceiling, push = self._first_store_pressure(obs)
        if not self.cfg.parallel_select or len(obs.open_rounds) <= 1:
            amount, at_the_top = self._first_store_bid(obs, rnd, ceiling, push)
            # A bid at the top of what anyone can pay has nothing to hide, and among equal bids the
            # earliest wins: it goes out as soon as the round opens.
            return amount if final or at_the_top else None
        leading = [r for r in obs.open_rounds if r.leader == obs.me]
        at_risk = self.cfg.parallel_safety_bids and self._first_store_at_risk(obs)
        slots = obs.auction.max_stores_per_team - len(obs.my_store_ids)
        # Leading a round is not owning the store: while a DNQ is possible, further rounds stay in play.
        wanted = slots if at_risk else slots - len(leading)
        if wanted <= 0:
            return None
        offers = []
        for r in obs.open_rounds:
            amount, at_the_top = self._first_store_bid(obs, r, ceiling, push)
            if amount is not None:
                quality = self._quality(obs, r)
                # When we must win, the store most likely to be won comes first; otherwise the best.
                key = (r.high_bid, -quality) if push >= 1.0 else (-quality, r.high_bid)
                offers.append((key, r.round_id, amount, at_the_top))
        offers.sort()
        if not offers:
            return None
        if final:
            # One bid fits before the deadline: it goes to the first choice.
            return offers[0][2] if offers[0][1] == rnd.round_id else None
        if (at_risk or push >= 1.0) and not leading:
            if offers[0][3]:
                return offers[0][2] if offers[0][1] == rnd.round_id else None
            # Nothing is reserved while several rounds are open and a bid we cannot pay at closing
            # falls to the next bidder, so a bid on a second round is a free safety net: if the
            # decisive bid on the first choice is beaten, this one may still stand. It is kept
            # small: its job is to catch a store nobody else bids for, not to buy a second one dear.
            if len(offers) <= 1 or offers[-1][1] != rnd.round_id:
                return None
            small = rnd.high_bid + max(1, round(self.cfg.raise_fraction * offers[-1][2]))
            return max(obs.auction.min_bid, min(offers[-1][2], small))
        # Earlier, rivals can still answer. Use that time for a second store, keeping the
        # unanswerable last-moment bid for the best one.
        if wanted > 1 and not leading and len(offers) > 1 and offers[1][1] == rnd.round_id:
            return offers[1][2]
        return None

    def _count_lost_bids(self, obs: Observation) -> None:
        if obs.rounds_closed < self._rounds_seen:  # a new auction
            self._awaited, self._lost_bids, self._visible, self._sniped = set(), 0, {}, []
        self._rounds_seen = obs.rounds_closed
        # A round that closed above the bid visible at the final call was won in the last moments,
        # where nobody can answer: that price is what such a win costs in this auction.
        for store_id in [s for s in self._visible if s in obs.closing_prices]:
            visible, quality = self._visible.pop(store_id)
            store = obs.stores.get(store_id)
            if obs.closing_prices[store_id] > visible and (store is None or store.owner != obs.me):
                self._sniped.append((quality, obs.closing_prices[store_id]))
        for store_id in [s for s in self._awaited if s in obs.auctioned_store_ids]:
            self._awaited.discard(store_id)
            store = obs.stores.get(store_id)
            if store is None or store.owner != obs.me:
                self._lost_bids += 1

    @staticmethod
    def _storeless(obs: Observation) -> int:
        """Teams that have no store yet; we count."""
        owners = {s.owner for s in obs.stores.values() if s.owner is not None}
        return max(1, obs.team_count - len(owners))

    def _cover(self, obs: Observation) -> float:
        """Stores not awarded yet (open now or still to come) per team that has none."""
        return (len(obs.stores) - obs.rounds_closed) / self._storeless(obs)

    def _left_out(self, obs: Observation) -> int:
        """Teams certain to end without a store: those that have none, less the stores not awarded yet."""
        return max(0, self._storeless(obs) - (len(obs.stores) - obs.rounds_closed))

    def _chances(self, obs: Observation) -> int:
        """Rounds in which a decisive bid of ours can still win, counted with caution: rounds open
        together give one such bid between them, and as many rounds as there are teams certain to
        be left out will go to rivals who outbid everybody."""
        supply = len(obs.stores) - obs.rounds_closed
        return max(1, supply - max(0, len(obs.open_rounds) - 1) - self._left_out(obs))

    def _spend_limit(self, obs: Observation) -> int:
        """All we mean to spend on a first store that must be won: our cash but the last-resort
        reserve, which is what sales can grow back from (E13)."""
        reserve = self._reserve(obs, 1)
        return obs.balance - min(reserve, math.floor(self.cfg.last_resort_reserve_share * obs.balance))

    def _last_rounds(self, obs: Observation) -> bool:
        """Whether a team without a store must stop being patient.

        Always in the last few rounds of the auction. Earlier only if both hold: the rounds still
        to come beyond the teams certain to be left out are that few, and every store sold lately
        went for more than all we mean to spend. Rivals who pay more than we do take a store each
        and are gone, and if prices then fall, patience is the cheaper way to a store (E25);
        where they do not fall, waiting for the last rounds leaves too few chances."""
        if not self.cfg.first_store_protection:
            return False
        to_come = len(obs.stores) - obs.rounds_closed - len(obs.open_rounds)
        if to_come < self.cfg.safety_rounds:
            return True
        if to_come - self._left_out(obs) >= self.cfg.safety_rounds:
            return False
        recent = [b for b in obs.closing_bids[-self.cfg.snipe_memory :] if b > 0]
        return bool(recent) and min(recent) >= self._spend_limit(obs)

    def _first_store_at_risk(self, obs: Observation) -> bool:
        """We have no store and nothing guarantees that one will be left for us."""
        if obs.auction is None or obs.my_store_ids:
            return False
        to_come = len(obs.stores) - obs.rounds_closed - len(obs.open_rounds)
        scarce = to_come - self._rival_open_slots(obs) < 1
        return to_come < self.cfg.safety_rounds or scarce or self._cover(obs) < 1.0

    def _first_store_pressure(self, obs: Observation) -> tuple[float, float]:
        """(ceiling, push), both from 0 to 1, for a team that has no store yet.

        ``ceiling`` raises what we are prepared to pay from the usual share of our cash (0) to all
        of it (1). ``push`` says whether we stop bidding a small step over the visible bid (0) and
        bid what the evidence says a store costs (1).

        Losing a decisive bid is the evidence that rivals bid in the last moments too, and it
        matters only when stores are short: with plenty of rounds left it is just a lost lottery.
        When fewer stores are left than teams without one, somebody will end with none: we take
        the next store at whatever it costs, and after one lost bid we stop trying to be cheap.
        """
        if obs.my_store_ids:
            return 0.0, 0.0
        if self._last_rounds(obs):
            return 1.0, 1.0  # no time left to be cheap
        if self.cfg.first_store_cover <= 1.0:
            return 0.0, 0.0
        cover = self._cover(obs)
        if cover < 1.0:
            return 1.0, 1.0 if self._lost_bids else 0.0
        span = self.cfg.first_store_cover - 1.0
        shortage = max(0.0, min(1.0, (self.cfg.first_store_cover - cover) / span))
        evidence = shortage * min(1.0, self._lost_bids * self.cfg.loss_escalation)
        return evidence, evidence

    def _sealed_bid(self, obs: Observation, rnd: RoundInfo, ceiling: float, push: float) -> int | None:
        """The bid to place when rivals can no longer react."""
        return self._first_store_bid(obs, rnd, ceiling, push)[0]

    def _first_store_bid(
        self, obs: Observation, rnd: RoundInfo, ceiling: float, push: float
    ) -> tuple[int | None, bool]:
        """(amount, at the top): the bid for this round, and whether it is one of those that go
        beyond every reserve because rivals have been paying more than all we meant to spend."""
        if ceiling <= 0.0 and push <= 0.0:
            usual = super().auction_bid(obs, rnd, final=True)
            if usual is not None:
                usual = self._within_rival_cash(obs, usual)
            return (usual if usual is not None and usual > rnd.high_bid else None), False
        rules = obs.auction
        if rules is None or rnd.leader == obs.me:
            return None, False
        quality = self._quality(obs, rnd)
        need = max(ceiling, push)
        # Working capital matters less the closer we are to ending without a store, but a store
        # with no cash at all cannot buy its first goods: the last-resort reserve is what sales
        # can grow back from (measured in E13: without it the round ends near zero).
        reserve = self._reserve(obs, 1)
        last_resort = min(reserve, math.floor(self.cfg.last_resort_reserve_share * obs.balance))
        spendable = obs.balance - math.floor((1.0 - need) * reserve + need * last_resort)
        if spendable < rules.min_bid:
            spendable = obs.balance
        share = self.cfg.share_first + (self.cfg.must_win_share - self.cfg.share_first) * need
        share *= quality + (1.0 - quality) * need  # the shortage, not the store, sets the ceiling
        limit = min(math.floor(spendable * share), rules.max_bid, obs.balance)
        step = max(1, round(limit * self.cfg.raise_fraction))
        floor = self._sealed_target(obs, rnd, step)
        at_the_top = False
        if self._last_rounds(obs):
            # What stores have just sold for is what the next one costs: bid above that, not blindly
            # everything. At the very end prices jump as the store-less run out of chances, so there
            # the margin is larger.
            needed = self._price_to_win(obs)
            to_come = len(obs.stores) - obs.rounds_closed - len(obs.open_rounds)
            closing = to_come < self.cfg.safety_rounds
            above = math.ceil(self.cfg.urgent_markup * needed) if closing else needed + step
            amount = max(rnd.high_bid + step, above)
            # Stores sell for more than all we meant to spend. The reserves go in the very last
            # rounds: as many of them as there are teams certain to be left out, because that is
            # how many rivals may still outbid everybody.
            rounds_left = len(obs.stores) - obs.rounds_closed - max(0, len(obs.open_rounds) - 1)
            if needed >= limit and rounds_left <= max(1, self._left_out(obs)):
                limit = amount = min(self._top_bid(obs, needed), rules.max_bid)
                at_the_top = True
        else:
            amount = floor + push * max(0, limit - floor)
            if push > 0:
                seen = math.ceil(self.cfg.urgent_markup * max(obs.closing_bids, default=0))
                amount = max(amount, min(seen, limit))
        amount = self._within_rival_cash(obs, int(min(limit, max(rules.min_bid, amount))))
        if amount < rules.min_bid or amount <= rnd.high_bid:
            return None, False
        return amount, at_the_top

    def _within_rival_cash(self, obs: Observation, amount: int) -> int:
        """Never bid more than one credit above what the richest rival that may still take a store
        can pay: nobody can answer that, whatever stores sold for while rivals still had money."""
        most = self._rivals_can_pay(obs)
        if most is None or obs.auction is None:
            return amount
        return min(amount, max(most + 1, obs.auction.min_bid))

    def _rivals_can_pay(self, obs: Observation) -> int | None:
        """The most any rival with room for a store can bid: its cash, as the standings publish it.

        ``None`` (nothing is assumed) unless the standings list every team and show our own cash
        as we know it: a list that is stale, partial or without balances must not lower a bid."""
        rules = obs.auction
        if not self.cfg.cap_at_rival_cash or rules is None:
            return None
        if len(obs.standings) <= 1 or len(obs.standings) < obs.team_count:
            return None
        if not any(s.team == obs.me and s.balance == obs.balance for s in obs.standings):
            return None
        owned: dict[str, int] = {}
        for store in obs.stores.values():
            if store.owner is not None:
                owned[store.owner] = owned.get(store.owner, 0) + 1
        return max(
            (
                s.balance
                for s in obs.standings
                if s.team != obs.me and owned.get(s.team, 0) < rules.max_stores_per_team
            ),
            default=0,
        )

    def _price_to_win(self, obs: Observation) -> int:
        """The price that, judged by what the last stores sold for, leaves the chance of ending
        with no store at ``1 - first_store_confidence`` over the rounds still to come.

        With many rounds left a middling price is enough, because it only has to win once; on the
        last round it is the highest price seen. Recent prices only: they rise as stores run out."""
        recent = sorted(b for b in obs.closing_bids[-self.cfg.snipe_memory :] if b > 0)
        if not recent:
            return 0
        each = 1.0 - (1.0 - self.cfg.first_store_confidence) ** (1.0 / self._chances(obs))
        return recent[min(len(recent) - 1, max(0, math.ceil(each * len(recent)) - 1))]

    def _top_bid(self, obs: Observation, paid: int) -> int:
        """What we bid for a first store when the last ones sold for more than every reserve
        allowed us: all our cash but a seed to start trading from, and all of it when even that
        has been beaten. A store with nothing left to trade with scores next to nothing in this
        round, but a round without a store puts the team below every team that has one in all
        three rounds, whatever the scores."""
        seed = math.floor(self.cfg.bootstrap_reserve_share * obs.balance)
        if self.cfg.first_store_all_in and paid >= obs.balance - seed:
            return obs.balance
        return obs.balance - seed

    def _sealed_target(self, obs: Observation, rnd: RoundInfo, step: int) -> int:
        """A step over the visible bid is enough only if nobody else bids in the last moments.
        Where rivals have been winning stores about as good as this one that way, aim above what
        it has cost them. Good stores are fought over and ordinary ones are not, so only rounds
        for stores of similar quality count."""
        target = super()._sealed_target(obs, rnd, step)
        if self.cfg.snipe_markup <= 0 or not self._sniped:
            return target
        quality = self._quality(obs, rnd)
        similar = [
            price
            for seen_quality, price in self._sniped[-self.cfg.snipe_memory :]
            if abs(seen_quality - quality) <= self.cfg.snipe_quality_band
        ]
        if similar:
            target = max(target, math.ceil(self.cfg.snipe_markup * max(similar)))
        return target

    def _worth(self, obs: Observation, rnd: RoundInfo) -> int | None:
        """Never pay more for a store than a share of what it is expected to earn.

        Shares of our cash are the right ceiling while stores earn many times the budget, which is
        the case with the documented settings. Where goods are cheap, the market small or the game
        short, a store can earn less than the cash we hold, and bidding by cash alone pays more
        than the store brings back (docs/EXPERIMENTS.md, E22)."""
        if self.cfg.value_bid_share <= 0:
            return None
        value = self._store_value(obs, rnd)
        return None if value is None else math.floor(self.cfg.value_bid_share * value)

    def _store_value(self, obs: Observation, rnd: RoundInfo) -> float | None:
        """Operating profit the store is expected to bring over the game, from what is believed
        now: the customers it can expect, the believed demand curve, goods at the mean supplier
        price on the longest contracts, and the game length (assumed while it is not known)."""
        if obs.wholesale_mean <= 0:
            return None
        ticks = obs.playing_ticks if obs.playing_ticks is not None else self.cfg.assumed_ticks
        longest = max_contract_duration(ticks, obs.params.max_contract_duration_fraction)
        cost = obs.wholesale_mean * BaselineAgent._overhead(self, obs, longest)
        per_customer_tick = peak_profit_per_customer(obs.params, obs.wholesale_mean, cost)
        return self._appeal(obs, rnd.zone_names, rnd.store_id) * per_customer_tick * ticks

    def _min_quality(self, obs: Observation, owned: int) -> float:
        """How picky we can afford to be about a store.

        Waiting for a better store pays when stores will be left over: late in the auction rivals
        are full, prices are low and it is known which neighbours stayed unsold. It does not pay
        when the stores still to come barely cover the slots that we and the rivals still want to
        fill: then a skipped store is simply a store somebody else gets. So the threshold follows
        that ratio, and it is zero when nothing else is left to wait for.

        Two further, optional reductions: per decisive bid lost (others want what we want), and
        over the last rounds of the auction.
        """
        base = super()._min_quality(obs, owned) * self.cfg.quality_loss_decay**self._lost_bids
        if obs.auction is None:
            return base
        needed = max(1, obs.auction.max_stores_per_team - owned)
        to_come = len(obs.stores) - obs.rounds_closed - len(obs.open_rounds)
        if self.cfg.quality_slack_full > 1.0:
            slack = to_come / max(1, self._rival_open_slots(obs) + needed)
            base *= max(0.0, min(1.0, (slack - 1.0) / (self.cfg.quality_slack_full - 1.0)))
        if self.cfg.quality_relax_share > 0:
            spare = max(0, to_come - (needed - 1))  # rounds beyond the ones we need at the very least
            base *= min(1.0, spare / (self.cfg.quality_relax_share * len(obs.stores)))
        return base

    def _reserve(self, obs: Observation, stores: int) -> int:
        # Where goods are dear compared with the budget, the usual reserve would leave nothing to
        # bid with; contracts are then sized to the cash there is (see ``_duration``).
        return min(super()._reserve(obs, stores), math.floor(self.cfg.max_reserve_share * obs.balance))

    def _unseen_neighbours(self, obs: Observation) -> dict[int, float]:
        """Per zone: how many stores we have not been told about are expected to serve it.

        Without map geometry the server reveals a store's zones only when its round opens. A store
        that looks alone in its zone early in the auction usually is not: its neighbours simply
        have not come up yet. What is known is the number of stores still unplaced and how many
        zones a store serves on average so far; they are spread over the zones in proportion to
        how far each one is below the average number of stores per zone.
        """
        if not self.cfg.estimate_unseen_stores:
            return {}
        placed = [s for s in obs.stores.values() if s.zone_ids is not None]
        unplaced = len(obs.stores) - len(placed)
        zones = [z for z in obs.zones.values() if not z.complete]
        if unplaced <= 0 or not zones:
            return {}
        per_store = sum(len(s.zone_ids or ()) for s in placed) / len(placed) if placed else 1.0
        per_zone = len(obs.stores) * per_store / len(obs.zones)
        missing = {z.id: max(0.0, per_zone - len(z.store_ids)) for z in zones}
        total = sum(missing.values())
        if total <= 0:
            return {}
        return {zone_id: unplaced * per_store * gap / total for zone_id, gap in missing.items()}

    def _appeal(self, obs: Observation, zone_names: Sequence[str], store_id: int | None) -> float:
        parallel = self.cfg.parallel_select and len(obs.open_rounds) > 1
        unseen = self._unseen_neighbours(obs)
        if not parallel and not unseen:
            return super()._appeal(obs, zone_names, store_id)
        # Zone-mates on offer right now: a visible bidder means a competitor, whoever it is.
        bid_on = {r.store_id for r in obs.open_rounds if r.leader is not None} if parallel else set()
        by_name = {z.name: z for z in obs.zones.values()}
        remaining = max(1, len(obs.stores) - len(obs.auctioned_store_ids) - 1)
        fill = min(1.0, self._rival_open_slots(obs) / remaining)
        total = 0.0
        for name in zone_names:
            zone = by_name.get(name)
            if zone is None:
                continue
            rivals = fill * unseen.get(zone.id, 0.0)
            for sid in zone.store_ids:
                if sid == store_id or sid not in obs.stores:
                    continue
                if obs.stores[sid].owner is not None or sid in bid_on:
                    rivals += 1.0
                elif sid not in obs.auctioned_store_ids:
                    rivals += fill
            total += zone.population / (1.0 + rivals)
        return total

    def _quality(self, obs: Observation, rnd: RoundInfo) -> float:
        quality = super()._quality(obs, rnd)
        unseen = self._unseen_neighbours(obs)
        if not unseen:
            return quality
        # Stores nobody has seen yet can still come up. The best of them is, at most, one more
        # store in the zone where an extra store would attract the most customers.
        mine = self._appeal(obs, rnd.zone_names, rnd.store_id)
        remaining = max(1, len(obs.stores) - len(obs.auctioned_store_ids) - 1)
        fill = min(1.0, self._rival_open_slots(obs) / remaining)
        best_unseen = 0.0
        for zone in obs.zones.values():
            expected = unseen.get(zone.id, 0.0)
            if expected < self.cfg.unseen_store_threshold:
                continue
            rivals = fill * max(0.0, expected - 1.0)
            for sid in zone.store_ids:
                if sid not in obs.stores:
                    continue
                if obs.stores[sid].owner is not None:
                    rivals += 1.0
                elif sid not in obs.auctioned_store_ids:
                    rivals += fill
            best_unseen = max(best_unseen, zone.population / (1.0 + rivals))
        if best_unseen <= mine or mine <= 0:
            return quality
        return min(quality, mine / best_unseen)

    # ------------------------------------------------------------------ supply

    def _rolls(self, obs: Observation, replacement_duration: int | None) -> bool:
        """Whether ending a contract one tick early and replacing it is cheaper than letting it
        run out: the refund for two unused ticks against one more delivery from the next contract."""
        if not self.cfg.roll_contracts or replacement_duration is None:
            return False
        if self._contracts_signed >= self.cfg.roll_budget_share * self.cfg.contract_budget:
            # The server allows each team a fixed number of contracts per game. Rolling uses them
            # faster; what is left is kept for plain supply until the end.
            return False
        if replacement_duration < self.cfg.min_roll_duration:
            return False
        kept = 1.0 - obs.params.contract_cancel_penalty_percent / 100.0
        return _ROLL_REFUNDED_TICKS * kept > self._overhead(obs, replacement_duration)

    def _overhead(self, obs: Observation, duration: int) -> float:
        plain = super()._overhead(obs, duration)
        deliveries = duration - 1 - _ROLL_CANCEL_BEFORE_END  # D - 1 by the rules, less the one forgone
        if not self.cfg.roll_contracts or deliveries < 1 or duration < self.cfg.min_roll_duration:
            return plain
        kept = 1.0 - obs.params.contract_cancel_penalty_percent / 100.0
        rolled = (duration - _ROLL_REFUNDED_TICKS * kept) / deliveries  # paid D, part of it refunded
        return min(plain, rolled)

    def _unit_cost(self, obs: Observation, contracts: Sequence[ContractInfo]) -> float:
        qty = sum(c.qty for c in contracts)
        if qty <= 0 or not self.cfg.roll_contracts:
            return super()._unit_cost(obs, contracts)
        # Contracts of different lengths are held at once: each one's own overhead counts.
        return sum(c.price * c.qty * self._overhead(obs, c.duration) for c in contracts) / qty

    def _retiring(self, obs: Observation, c: ContractInfo, ticks_before_end: int) -> bool:
        if not c.active or c.end_tick - obs.tick != ticks_before_end:
            return False
        if obs.playing_ticks is not None and obs.playing_ticks_exact and c.end_tick >= obs.playing_ticks:
            return False  # its last delivery is the last of the game: nothing to replace it with
        return self._rolls(obs, BaselineAgent._duration(self, obs))

    def _pipeline(self, obs: Observation, contracts: Sequence[ContractInfo]) -> int:
        # A contract about to be retired makes room for its replacement now.
        lead = FIRST_DELIVERY_AFTER_TICKS
        return sum(
            c.qty for c in contracts if c.end_tick >= obs.tick + lead and not self._retiring(obs, c, lead)
        )

    def _retire(self, obs: Observation, already_cancelled: set[int]) -> list[int]:
        out: list[int] = []
        for store_id in obs.my_store_ids:
            own = obs.own.get(store_id)
            mine = [c for c in obs.contracts if c.store_id == store_id and c.id not in already_cancelled]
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
                # Only once the replacement is delivering: never trade a sale for a refund.
                if own.stock + arriving - c.qty >= need:
                    out.append(c.id)
                    arriving -= c.qty
        return out

    def _duration(self, obs: Observation, units_per_tick: int = 0, budget: int = 0) -> int | None:
        duration = super()._duration(obs, units_per_tick, budget)
        if duration is None or not self.cfg.cash_aware_duration or units_per_tick <= 0 or not obs.suppliers:
            return duration
        price = min(s.price for s in obs.suppliers.values()) + self.cfg.queue_premium
        if not self.cfg.margin_aware_duration or duration <= self.cfg.min_duration:
            affordable = budget // (units_per_tick * price)
            return min(duration, max(self.cfg.min_duration, affordable))
        # A shorter contract buys more units with the same cash but each unit costs more, since a
        # contract pays for one tick that delivers nothing. Take the length at which the units we
        # can afford, times what is left of the highest price customers accept after paying for
        # them, is largest. Where that price is far above cost, as with the documented settings,
        # this is the longest contract that still pays for all the units; where it is not, short
        # contracts would cost more than anybody pays (E24).
        reservation = reservation_price(obs.params.demand_elasticity_k, obs.wholesale_mean)

        def forgone(length: int) -> tuple[float, int]:
            units = min(units_per_tick, budget // (price * length))
            return -units * (reservation - price * self._overhead(obs, length)), -length

        best = _coarse_to_fine(range(self.cfg.min_duration, duration + 1), forgone)
        # Nothing looks profitable: keep learning with the cheapest goods rather than stop trading.
        return best if forgone(best)[0] < 0 else duration

    # ------------------------------------------------------------------ pricing

    def actions(self, obs: Observation) -> Sequence[Any]:
        if obs.phase != PHASE_PLAYING:
            return super().actions(obs)
        if obs.tick < self._last_tick:  # a new game with the same agent object: forget the old one
            self._rival_price, self._memo, self._demand, self._sold_out_at = {}, {}, None, {}
            self._contracts_signed = 0
        self._last_tick = obs.tick
        memos, self._memo = self._memo, {}
        self._learn_demand(obs, memos)
        obs = self._with_learned_demand(obs)
        self._learn_rival_prices(obs, memos)
        actions = super().actions(obs)
        self._settle_memos(obs, actions)
        self._contracts_signed += sum(isinstance(a, SubmitContract) for a in actions)
        return actions

    def _settle_memos(self, obs: Observation, actions: Sequence[Any]) -> None:
        """Make each memo say what will really be on the shelf: contracts cancelled in this very
        decision no longer deliver, and reading sales against the larger stock would overstate them."""
        cancelled = {a.contract_id for a in actions if isinstance(a, CancelContract)}
        if not cancelled:
            return
        for store_id, memo in list(self._memo.items()):
            own = obs.own.get(store_id)
            if own is None:
                continue
            arriving = sum(
                c.qty
                for c in obs.contracts
                if c.store_id == store_id
                and c.active
                and c.end_tick >= obs.tick + 1
                and c.id not in cancelled
            )
            stock = min(own.capacity, own.stock + arriving)
            if stock != memo.stock:
                self._memo[store_id] = replace(memo, stock=stock)

    # --- demand

    def _learn_demand(self, obs: Observation, memos: Mapping[int, _Memo]) -> None:
        if not self.cfg.learn_demand or obs.wholesale_mean <= 0:
            return
        if self._demand is None:
            self._demand = DemandEstimator(
                prior_per_customer=obs.params.demand_per_customer,
                prior_reservation=reservation_price(obs.params.demand_elasticity_k, obs.wholesale_mean),
                min_spread=self.cfg.demand_min_spread,
                max_points=self.cfg.demand_memory,
            )
        self._sold_out_at = {}
        for store_id, memo in memos.items():
            own = obs.own.get(store_id)
            if own is None or memo.tick + 1 != obs.tick or own.price != memo.price:
                continue
            sold = memo.stock - own.stock
            if 0 <= sold <= memo.stock:
                self._demand.observe(memo.price, memo.customers, sold, sold_out=own.stock <= 0)
                if own.stock <= 0 < sold:
                    self._sold_out_at[store_id] = memo.price

    def _with_learned_demand(self, obs: Observation) -> Observation:
        """The observation with the measured demand curve in place of the believed one."""
        if self._demand is None or obs.wholesale_mean <= 0:
            return obs
        per_customer, reservation = self._demand.estimate()
        params = replace(
            obs.params,
            demand_per_customer=per_customer,
            demand_elasticity_k=reservation / obs.wholesale_mean,
        )
        return replace(obs, params=params)

    def _exploring(self) -> bool:
        return self._demand is not None and not self._demand.identified

    def _customers(self, obs: Observation, store_id: int) -> float:
        store = obs.stores[store_id]
        total = 0.0
        for zone_id in store.zone_ids or ():
            zone = obs.zones[zone_id]
            open_stores = [obs.stores[i] for i in zone.store_ids if i in obs.stores and obs.stores[i].owner]
            ratings = sum(s.rating for s in open_stores)
            total += customers_for(zone.population, store.rating, ratings, len(open_stores))
        return total

    # --- rivals

    def _rivals(self, obs: Observation, store_id: int) -> tuple[tuple[_Rival, ...], ...]:
        """For each zone our store serves (ordered by zone id): the other stores selling there."""
        store = obs.stores[store_id]
        out: list[tuple[_Rival, ...]] = []
        for zone_id in sorted(store.zone_ids or ()):
            zone = obs.zones[zone_id]
            open_stores = [obs.stores[i] for i in zone.store_ids if i in obs.stores and obs.stores[i].owner]
            total = sum(s.rating for s in open_stores)
            rivals = []
            for other in open_stores:
                if other.id == store_id:
                    continue
                customers = customers_for(zone.population, other.rating, total, len(open_stores))
                pool = demand_pool(customers, obs.params.demand_per_customer)
                sibling = obs.own.get(other.id)
                rivals.append(_Rival(pool, sibling.price if sibling is not None else None))
            out.append(tuple(rivals))
        return tuple(out)

    def _price_term(
        self,
        obs: Observation,
        price: int,
        sold: int,
        demand: Sequence[int],
        rivals: Sequence[Sequence[_Rival]],
        rival_price: float,
    ) -> float:
        """Rating change from our price against the sales-weighted zone average
        (SimulationEngine: rating update), with rivals assumed to charge ``rival_price``."""
        if sold <= 0:
            return 0.0
        k, mean = obs.params.demand_elasticity_k, obs.wholesale_mean
        total = 0.0
        for ours, others in zip(allocate_stock(sold, demand), rivals, strict=True):
            if ours <= 0:
                continue
            units, value = float(ours), float(ours) * price
            competing = 0
            for rival in others:
                their_price = rival_price if rival.price is None else float(rival.price)
                their_units = min(rival.pool, jround(rival.pool * demand_fraction(their_price, k, mean)))  # type: ignore[arg-type]
                if their_units > 0:
                    competing += 1
                    units += their_units
                    value += their_units * their_price
            average = value / units
            if competing and average > 0:
                total += ours / sold * (average - price) / average * obs.params.rating_delta_scale
        return total

    def _rating_change(
        self,
        obs: Observation,
        price: int,
        stock: int | None,
        pools: Sequence[int],
        rivals: Sequence[Sequence[_Rival]],
        rival_price: float,
    ) -> float:
        fraction = demand_fraction(price, obs.params.demand_elasticity_k, obs.wholesale_mean)
        demand = [min(jround(pool * fraction), pool) for pool in pools]
        willing = sum(demand)
        sold = willing if stock is None else min(willing, stock)
        return fulfillment_delta(willing, sold, obs.params) + self._price_term(
            obs, price, sold, demand, rivals, rival_price
        )

    def _rating_value(self, obs: Observation, store_id: int, profit_per_tick: float) -> float:
        """Credits one more rating point is worth to this store until the game ends: the extra
        share of each zone's customers, at today's profit per customer."""
        store = obs.stores[store_id]
        customers = 0.0
        gain = 0.0  # customers gained per rating point
        for zone_id in store.zone_ids or ():
            zone = obs.zones[zone_id]
            others = sum(
                obs.stores[i].rating
                for i in zone.store_ids
                if i != store_id and i in obs.stores and obs.stores[i].owner is not None
            )
            total = store.rating + others
            if total <= 0:
                continue
            customers += zone.population * store.rating / total
            gain += zone.population * others / (total * total)
        if customers <= 0 or gain <= 0:
            return 0.0
        length = obs.playing_ticks if obs.playing_ticks is not None else self.cfg.assumed_ticks
        remaining = max(0, length - obs.tick - 1)
        return profit_per_tick / customers * gain * remaining

    def _price_plan(
        self, obs: Observation, store_id: int, pools: Sequence[int], stock: int | None, unit_cost: float
    ) -> tuple[int, int, float] | None:
        plan = super()._price_plan(obs, store_id, pools, stock, unit_cost)
        if plan is None or store_id not in obs.stores:
            return plan
        if stock is None and self._demand is not None and self._demand.observations == 0:
            # Nothing has been sold yet: the first supply is sized below the believed demand, so
            # that a wrong belief costs little; a shelf that sells out raises its price instead.
            share = self.cfg.initial_supply_share
            return plan[0], math.ceil(plan[1] * share), plan[2] * share
        rivals = self._rivals(obs, store_id)
        if stock is not None and self._exploring():
            plan = self._probe(obs, store_id, pools, stock, unit_cost, plan)
        elif self.cfg.rating_weight > 0 and any(rivals):
            free = plan if stock is None else super()._price_plan(obs, store_id, pools, None, unit_cost)
            value = self.cfg.rating_weight * self._rating_value(obs, store_id, free[2] if free else 0.0)
            if value > 0:
                plan = self._best_for_rating(obs, store_id, pools, stock, unit_cost, plan, rivals, value)
        if stock is not None:
            self._memo[store_id] = _Memo(
                obs.tick,
                plan[0],
                stock,
                obs.stores[store_id].rating,
                self._customers(obs, store_id),
                tuple(pools),
                rivals,
            )
        return plan

    def _probe(
        self,
        obs: Observation,
        store_id: int,
        pools: Sequence[int],
        stock: int,
        unit_cost: float,
        plan: tuple[int, int, float],
    ) -> tuple[int, int, float]:
        """Price while the demand curve is still a belief.

        Our stores alternate between a cautious price, which sells even if customers accept much
        less than believed, and the believed best price for the goods on the shelf: whichever way
        the belief is wrong, one of them still sells, and two prices with goods left over measure
        the curve. A shelf that emptied says "more demand than goods at that price", so its next
        price is higher: the next reading has to come from where goods are left.
        """
        free = super()._price_plan(obs, store_id, pools, None, unit_cost)
        if free is None:
            return plan
        cautious = max(1, math.ceil(unit_cost + self.cfg.initial_markup * (free[0] - unit_cost)))
        bold = max(free[0], plan[0])
        order = sorted(obs.my_store_ids).index(store_id) if store_id in obs.my_store_ids else 0
        price = cautious if (order + obs.tick) % 2 == 0 else bold
        emptied_at = self._sold_out_at.get(store_id)
        if emptied_at is not None:
            price = max(price, bold, emptied_at + max(1, round(self.cfg.sold_out_step * emptied_at)))
        price = min(price, MAX_RETAIL_PRICE)
        units = min(stock, total_willing(pools, price, obs.params, obs.wholesale_mean))
        return price, units, units * (price - unit_cost)

    def _best_for_rating(
        self,
        obs: Observation,
        store_id: int,
        pools: Sequence[int],
        stock: int | None,
        unit_cost: float,
        plan: tuple[int, int, float],
        rivals: Sequence[Sequence[_Rival]],
        value: float,
    ) -> tuple[int, int, float]:
        rating = obs.stores[store_id].rating
        headroom = obs.params.max_rating - rating
        rival_price = self._rival_price.get(store_id, float(plan[0]))

        def worth(price: int, profit: float) -> float:
            change = self._rating_change(obs, price, stock, pools, rivals, rival_price)
            return profit + value * min(change, headroom)

        def outcome(price: int) -> tuple[int, float]:
            units = total_willing(pools, price, obs.params, obs.wholesale_mean)
            if stock is not None:
                units = min(units, stock)
            return units, units * (price - unit_cost)

        def loss(price: int) -> tuple[float, float]:
            units, profit = outcome(price)
            if units <= 0:
                return math.inf, float(price)
            return -worth(price, profit), -float(price)  # ties go to the higher price, as before

        floor = max(1, math.ceil(unit_cost * (1.0 + self.cfg.min_margin)))
        if stock is not None and self.cfg.rating_within_stock:
            floor = max(floor, self._clearing_price(obs, pools, stock, floor, plan[0]))
        if floor >= plan[0]:
            return plan
        price = _coarse_to_fine(range(floor, plan[0]), loss)
        units, profit = outcome(price)
        if units > 0 and worth(price, profit) > worth(plan[0], plan[2]) + _EPS:
            return price, units, profit
        return plan

    @staticmethod
    def _clearing_price(obs: Observation, pools: Sequence[int], stock: int, low: int, high: int) -> int:
        """The lowest price in ``low..high`` at which customers want no more than is on the shelf.

        A price below it sells the same goods for less and leaves customers unserved, which
        lowers the rating it was meant to raise; how much depends on settings the server does
        not publish (E24: with a stricter fulfilment target than believed, a bot short of cash
        priced at cost, emptied its shelf every tick and ended the game with nothing)."""
        while low < high:
            middle = (low + high) // 2
            if total_willing(pools, middle, obs.params, obs.wholesale_mean) <= stock:
                high = middle
            else:
                low = middle + 1
        return low

    def _learn_rival_prices(self, obs: Observation, memos: Mapping[int, _Memo]) -> None:
        """Update, per store, the price its rivals seem to charge: the one that best explains how
        our rating moved on the last tick, given what we charged and sold."""
        if self.cfg.rating_weight <= 0 or self._exploring():
            return
        p = obs.params
        top = math.ceil(reservation_price(p.demand_elasticity_k, obs.wholesale_mean))
        for store_id, memo in memos.items():
            own, store = obs.own.get(store_id), obs.stores.get(store_id)
            if own is None or store is None or memo.tick + 1 != obs.tick or own.price != memo.price:
                continue
            if not any(memo.rivals) or top <= 1:
                continue
            fraction = demand_fraction(memo.price, p.demand_elasticity_k, obs.wholesale_mean)
            demand = [min(jround(pool * fraction), pool) for pool in memo.pools]
            willing = sum(demand)
            sold = memo.stock - own.stock
            allowed = max(self.cfg.rival_reading_units, self.cfg.rival_reading_tolerance * sold)
            if sold <= 0 or abs(sold - min(willing, memo.stock)) > allowed:
                continue  # sales did not go as modelled: no clean reading of the price signal
            if not p.min_rating + _EPS < store.rating < p.max_rating - _EPS:
                continue  # clamped: the change says nothing
            observed = store.rating - memo.rating - fulfillment_delta(willing, sold, p)
            previous = self._rival_price.get(store_id, float(memo.price))

            def misfit(
                candidate: int,
                memo: _Memo = memo,
                sold: int = sold,
                demand: Sequence[int] = demand,
                observed: float = observed,
                previous: float = previous,
            ) -> tuple[float, float]:
                predicted = self._price_term(obs, memo.price, sold, demand, memo.rivals, float(candidate))
                return abs(predicted - observed), abs(candidate - previous)

            fitted = _coarse_to_fine(range(1, top + 1), misfit)
            keep = self.cfg.rival_price_memory if store_id in self._rival_price else 0.0
            self._rival_price[store_id] = keep * previous + (1.0 - keep) * fitted
