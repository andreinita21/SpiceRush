"""Held-out opponents: eight strategies written after the main strategy was frozen.

They are used once, to check whether the main strategy only does well against the opponents it was
developed against (``bidders``, ``traders``, ``strategists``). They were designed from the game
rules alone, as eight different teams might have done it:

* :class:`KellyBidder` sizes every bid by expected log-growth of its bankroll over a prior of game
  lengths and an empirical curve of what winning has cost so far;
* :class:`MinimaxRegret` takes the decision whose worst case hurts least: the bid halfway between
  the visible price and its value, the price that is least wrong over a box of demand parameters;
* :class:`PidController` runs two control loops: bids paced by how far it is behind its plan for
  acquiring stores, and a PID loop that steers the price so that stock cover stays on target;
* :class:`BanditPricer` treats prices as arms of a bandit and learns by Thompson sampling from the
  profit and the rating change each price actually produced;
* :class:`ZoneDiversifier` values a store by the customers it adds to what it already owns, spreads
  over zones and over suppliers and never bets everything on one of either;
* :class:`SupplyLadder` secures cheap supply first: a premium for queue priority at the cheap
  suppliers, contracts of staggered length, and a price that sells exactly what is contracted to
  arrive;
* :class:`TitForTat` never starts a price war and never loses one quietly: it reads what its zone
  rivals charge from its own rating changes, answers an undercut with a deeper one and then
  offers peace by climbing back;
* :class:`ScoreboardGambler` reads the standings: in the auction to see what rivals can still pay,
  afterwards to take more risk when it is behind and less when it is ahead.

Like every opponent they see nothing but an :class:`~spicebot.core.model.Observation`; what they keep
between calls is their own memory of earlier observations and decisions. Every threshold is a ratio
applied to what the observation shows (cash, supplier prices, populations, auction settings). The
only absolute numbers are beliefs about what cannot be observed when it is needed: the game length
assumed during the auction (:attr:`Operator.assumed_ticks`, :attr:`KellyBidder.length_prior`) and
the server's contract budgets per team.

The timeline all of them rely on (docs/GAME_RULES.md, sections 5 and 6). A decision taken after
tick ``t`` sets the price customers see on tick ``t + 1``; contracts ACTIVE now deliver on ``t + 1``
before the customers arrive; a contract signed now activates on ``t + 1`` if its supplier has room
and delivers from ``t + 2`` to ``t + duration``.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass

from spicebot.api.contract import MAX_OFFERED_PRICE, MAX_RETAIL_PRICE
from spicebot.core.model import (
    Action,
    CancelContract,
    Observation,
    RoundInfo,
    SetPrice,
    SubmitContract,
    SupplierInfo,
    ZoneInfo,
)
from spicebot.rules.formulas import jround
from spicebot.sim.opponents.base import BaseOpponent

#: Per-team contract budgets of the server (docs/GAME_RULES.md, section 6). The API does not
#: publish them and they do not depend on the map.
LIVE_CONTRACT_LIMIT = 256
TOTAL_CONTRACT_LIMIT = 5_000


@dataclass(slots=True)
class Shop:
    """One of our stores as a pricing and supply decision sees it."""

    id: int
    stock: int
    capacity: int
    #: Price in force (``None`` = never priced).
    price: int | None
    rating: float
    #: Demand pool per served zone for the next tick, corrected by what our shelves have shown.
    pools: list[int]
    #: What a delivered unit costs on our live contracts (or would cost on a fresh one).
    cost: float
    #: Reservation price we work with (the announced one unless our sales contradicted it).
    reserve: float
    #: Stock when customers arrive next tick.
    shelf: int
    #: Units per tick still arriving two ticks from now: what a new order has to top up.
    pipeline: int
    #: Our share of the customers in the zones we serve (1.0 = no rival store there).
    share: float


@dataclass(frozen=True, slots=True)
class Outcome:
    """What one of our stores did on the tick that has just run."""

    tick: int
    price: int
    #: Stock that was on the shelf when customers arrived.
    shelf: int
    sold: int
    #: Units the demand model expected customers to want at that price.
    expected: int
    #: Sum of the demand pools the forecast was made with.
    pool: int
    #: Rating before and after the tick.
    rating_before: float
    rating_after: float
    #: What a unit cost us then.
    cost: float

    @property
    def ran_out(self) -> bool:
        return self.sold >= self.shelf


class Operator(BaseOpponent):
    """The trade every held-out opponent has learned: bookkeeping, not strategy.

    Auction. It knows what it holds and what it has promised elsewhere (rounds it leads in a
    parallel batch), how many customers a store can expect once the auction is over, what a
    customer earns per tick, and when it is in danger of ending with no store at all. With several
    rounds open at once it works out an offer for each and acts on the best one only, because a
    team gets one attempt per cooldown. What to offer is the subclass's business (:meth:`bid_for`).

    Playing. Every tick it compares the sales of each store with its forecast and corrects the
    forecast, gives up contracts that are stuck in a supplier's queue, keeps an empty shelf closed
    and a short one priced so that nobody leaves empty-handed, cancels supply that cannot fit, and
    buys the missing supply where there is room, within its cash and its contract budgets. The
    price it aims for, how much it wants delivered, for how long and from whom are the subclass's
    business (:meth:`aim_price`, :meth:`supply_target`, :meth:`contract_length`, :meth:`ladder`).
    """

    #: Game length assumed while neither the length nor the contract limit is known (the auction
    #: usually runs before either can be learned).
    assumed_ticks = 200
    #: Contract length assumed for costing while the limit is unknown.
    assumed_duration = 5
    #: Working capital kept out of the auction: ticks of supply for every store held or bid for.
    reserve_ticks = 3.0
    #: ... but never more than this share of the cash at hand.
    reserve_cap = 0.3
    #: Share of the spendable cash that one store may take.
    store_share = 0.5
    #: With no store and the stores running out, that share rises towards this one.
    squeezed_share = 0.95
    #: A store with this multiple of the average store's customers is offered the whole budget.
    full_quality = 1.5
    #: Share of what a store should earn, beyond the store that could still be had for nothing,
    #: that is paid for it at most.
    value_share = 0.55
    #: Where no store can earn anything (a game too short for a single delivery), a store is
    #: still needed to be classified: at most this share of the cash is offered for one.
    token_share = 0.05
    #: A must-win bid is at least this multiple of the dearest recent closing price, and tops the
    #: bid to beat by this share of it. Without a store, the last rounds of an auction (this
    #: many) are always must-win.
    rescue_markup = 1.3
    rescue_step = 0.1
    last_rounds = 2
    #: Closing prices that count as recent.
    recent_rounds = 6
    #: Stock kept on the shelf after a tick's sales, in ticks of demand, as far as the shelf has
    #: room for it beside one delivery and this share of a delivery as headroom.
    buffer_ticks = 0.75
    shelf_headroom = 0.25
    #: Stock above the buffer replaces deliveries, worked off over this many ticks.
    runoff_ticks = 2
    #: Supply gaps below this share of the target are left alone (no tiny contracts).
    reorder_tolerance = 0.06
    #: Deliveries above the target by more than this share, with a full tick of sales unsold,
    #: are a glut and are cancelled. A contract whose deliveries merely overflow the shelf is
    #: cancelled when the share of them that would be lost is at least this multiple of the
    #: cancellation penalty (below that, wasting is cheaper than cancelling).
    glut_slack = 0.25
    waste_factor = 1.25
    #: Ticks a contract may wait in a supplier's queue before it is given up.
    queue_patience = 1
    #: Ticks a supplier is avoided (taken last) after one of our contracts had to wait there.
    crowd_memory = 4
    #: Share of the cash one decision may commit to new contracts.
    cash_share = 0.9
    #: Shortest contract signed when cash is short (a length of 2 pays double per unit).
    min_duration = 3
    #: Past a game length that was only a lower bound, commitments grow again by one tick for
    #: every this many ticks the game has outlived the bound.
    overtime_ticks = 4
    #: No part of an order is placed that is smaller than this share of it.
    min_chunk_share = 0.125
    #: At most this multiple of our share of the market is taken from one supplier while the
    #: others can cover the rest (``None`` = no restraint).
    fair_factor: float | None = 1.5
    #: Offered on top of the list price, as a share of it, at suppliers where we had to queue.
    queue_premium = 0.05
    #: How far the price may go below the one-tick profit price to win rating, as a share of the
    #: margin at that price, and how strongly the remaining game pulls it there (0 = never).
    max_discount = 0.4
    rating_drive = 1.0
    #: An empty shelf is priced at this multiple of the announced reservation price.
    closed_factor = 2.0
    #: A contract counts as supply while it still delivers this many ticks from now (2 = until
    #: the last moment a replacement can take over without a gap).
    lookahead = 2
    #: Bounds of the correction of the demand model by observed sales, the least correction after
    #: a shelf was emptied by more than forecast, and the units of difference that are rounding.
    scale_range = 5.0
    sellout_boost = 1.1
    rounding_slack = 2

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._pick_key: object = None
        self._pick: tuple[float, int, int] | None = None
        self._customers_of: object = None  # the store table the cached estimates were made from
        self._customers_key: object = None
        self._customers_memo: dict[int, float] = {}
        self._queued_since: dict[int, int] = {}
        self._crowded: dict[int, int] = {}
        self._priced_blind: set[int] = set()
        self._memo: dict[int, Outcome] = {}
        self._signed = 0
        #: Units a shelf really sells over units the announced model says.
        self.demand_scale = 1.0
        #: A price at which nothing sold although the model said it would (``None`` = never seen).
        self.reserve_seen: float | None = None
        #: Outcome of the tick that has just run, per store.
        self.outcomes: dict[int, Outcome] = {}

    # ------------------------------------------------------------------ what the game is worth

    def game_length(self, obs: Observation) -> float:
        """Best knowledge of the number of ticks: announced, inferred from the contract limit, or assumed."""
        if obs.playing_ticks is not None:
            return float(obs.playing_ticks)
        fraction = obs.params.max_contract_duration_fraction
        if obs.max_contract_duration is not None and fraction > 0:
            return obs.max_contract_duration / fraction
        return float(self.assumed_ticks)

    def ticks_left(self, obs: Observation) -> float:
        """Ticks still to be played after this one, as far as it can be known."""
        return max(0.0, self.game_length(obs) - obs.tick)

    @staticmethod
    def longest_contract(obs: Observation, ticks: float) -> int:
        """Contract limit of a game of ``ticks`` ticks (the observed limit when there is one)."""
        if obs.max_contract_duration is not None:
            return obs.max_contract_duration
        fraction = obs.params.max_contract_duration_fraction
        return max(1, min(int(ticks), math.floor(ticks * fraction + 1e-9)))

    def delivered_cost(self, obs: Observation, ticks: float) -> float:
        """Cost of a delivered unit from the cheapest supplier in a game of ``ticks`` ticks: a
        contract of D ticks is paid D times and delivers D - 1 times."""
        longest = self.longest_contract(obs, ticks)
        if longest < 2 or not obs.suppliers:
            return math.inf
        return self.cheapest_price(obs) * longest / (longest - 1)

    def customer_margin(self, obs: Observation, ticks: float) -> float:
        """Profit one customer brings per tick at the one-tick profit price.

        A customer buys ``d * (1 - p / R)`` units at price ``p``; with unit cost ``c`` the best
        price is ``(R + c) / 2`` and the profit there ``d * (R - c)^2 / 4R``."""
        cost, reserve = self.delivered_cost(obs, ticks), self.reservation(obs)
        if reserve <= 0 or cost >= reserve:
            return 0.0
        return obs.params.demand_per_customer * (reserve - cost) ** 2 / (4.0 * reserve)

    def store_worth(self, obs: Observation, customers: float, ticks: float | None = None) -> float:
        """Profit over the game of a store with ``customers`` customers (the first tick of a game
        never sells: nothing can be delivered before the second)."""
        length = self.game_length(obs) if ticks is None else ticks
        return customers * self.customer_margin(obs, length) * max(0.0, length - obs.tick - 1.0)

    # ------------------------------------------------------------------ who will share a zone

    @staticmethod
    def open_slots(obs: Observation) -> int:
        """Stores all teams together may still take."""
        return BaseOpponent.rival_open_slots(obs) + BaseOpponent.slots_left(obs)

    @staticmethod
    def unsold(obs: Observation) -> list[int]:
        """Stores that have no owner and whose round has not closed (open rounds included)."""
        return [s.id for s in obs.stores.values() if s.owner is None and s.id not in obs.auctioned_store_ids]

    def owner_odds(self, obs: Observation) -> float:
        """Chance that a store still to be sold finds an owner: open slots over stores left."""
        return min(1.0, self.open_slots(obs) / max(1, len(self.unsold(obs))))

    @staticmethod
    def zones_per_store(obs: Observation) -> float:
        """Average number of zones a store serves, from the stores whose zones are known."""
        known = [len(s.zone_ids) for s in obs.stores.values() if s.zone_ids]
        return sum(known) / len(known) if known else 1.0

    def zone_rivals(self, obs: Observation, zone: ZoneInfo, store_id: int | None, odds: float) -> float:
        """Stores other than ``store_id`` expected to have an owner in ``zone`` after the auction.

        Owned stores count fully, stores still to be sold with ``odds``. Where the map shows no
        geometry the stores of a zone are learned one round at a time: the ones not seen yet are
        an average zone's part of all the stores whose zones are still unknown."""
        rivals = 0.0
        for other_id in zone.store_ids:
            other = obs.stores.get(other_id)
            if other is None or other_id == store_id:
                continue
            if other.owner is not None:
                rivals += 1.0
            elif other_id not in obs.auctioned_store_ids:
                rivals += odds
        if not zone.complete:
            hidden = sum(1 for s in obs.stores.values() if s.zone_ids is None and s.id != store_id)
            rivals += odds * hidden * self.zones_per_store(obs) / max(1, len(obs.zones))
        return rivals

    def average_customers(self, obs: Observation) -> float:
        """Customers of an average owned store: the population over the stores that find an owner."""
        cap = obs.auction.max_stores_per_team if obs.auction is not None else 1
        ownable = max(1, min(len(obs.stores), max(1, obs.team_count) * cap))
        return sum(z.population for z in obs.zones.values()) / ownable

    def round_zones(self, obs: Observation, rnd: RoundInfo) -> list[ZoneInfo]:
        """Zones served by the store on offer (from the round, else from the map)."""
        by_name = {z.name: z for z in obs.zones.values()}
        zones = [by_name[name] for name in rnd.zone_names if name in by_name]
        if not zones and rnd.store_id is not None:
            store = obs.stores.get(rnd.store_id)
            if store is not None and store.zone_ids:
                zones = [obs.zones[z] for z in store.zone_ids if z in obs.zones]
        return zones

    def customers_of(self, obs: Observation, zones: Sequence[ZoneInfo], store_id: int | None) -> float:
        """Customers a store serving ``zones`` can expect once the auction is over (an average
        store's customers when nothing is known about where it stands)."""
        if not zones:
            return self.average_customers(obs)
        odds = self.owner_odds(obs)
        return sum(z.population / (1.0 + self.zone_rivals(obs, z, store_id, odds)) for z in zones)

    def round_customers(self, obs: Observation, rnd: RoundInfo) -> float:
        return self.customers_of(obs, self.round_zones(obs, rnd), rnd.store_id)

    def quality(self, obs: Observation, rnd: RoundInfo) -> float:
        """Expected customers of the store on offer relative to an average owned store."""
        average = self.average_customers(obs)
        return self.round_customers(obs, rnd) / average if average > 0 else 1.0

    def customers_to_come(self, obs: Observation) -> list[float]:
        """Expected customers of every store not yet offered, best first (worked out once per
        state of the auction)."""
        open_ids = {r.store_id for r in obs.open_rounds}
        key = (obs.rounds_closed, frozenset(open_ids), obs.team_count)
        if self._customers_of is not obs.stores or key != self._customers_key:
            self._customers_of = obs.stores
            memo: dict[int, float] = {}
            for store_id in self.unsold(obs):
                if store_id in open_ids:
                    continue
                store = obs.stores[store_id]
                zones = [obs.zones[z] for z in store.zone_ids or () if z in obs.zones]
                memo[store_id] = self.customers_of(obs, zones, store_id)
            self._customers_key, self._customers_memo = key, memo
        return sorted(self._customers_memo.values(), reverse=True)

    def fallback_customers(self, obs: Observation, held: int) -> float:
        """Customers of the store this team can still count on getting for next to nothing if it
        lets the present one go.

        Stores are offered once. With ``s`` slots still open among all teams, the ``s``-th best
        store to come is the last one that finds a buyer, and it goes cheaply. When fewer stores
        are to come than there are slots, there is no such store: zero."""
        rules = obs.auction
        if rules is None:
            return 0.0
        need = max(1, rules.max_stores_per_team - held)
        later = self.customers_to_come(obs)
        rank = self.rival_open_slots(obs) + need
        return later[rank - 1] if 0 < rank <= len(later) else 0.0

    # ------------------------------------------------------------------ cash and danger

    def working_capital(self, obs: Observation, stores: int) -> int:
        """Cash to keep for supply: a few ticks of an average store's purchases per store."""
        k = obs.params.demand_elasticity_k
        buying = (k - 1.0) / (2.0 * k) if k > 1 else 0.0
        units = self.average_customers(obs) * obs.params.demand_per_customer * buying
        return math.ceil(self.reserve_ticks * units * self.cheapest_price(obs) * stores)

    def spendable(self, obs: Observation, held: int, cash: int) -> int:
        """Cash a bid may use: what is free, less the working capital of the stores we would then
        hold (never more than a share of the cash: where supply is dear, an under-stocked store
        still beats no store)."""
        reserve = min(self.working_capital(obs, held + 1), math.floor(self.reserve_cap * cash))
        return max(0, cash - reserve)

    def squeeze(self, obs: Observation) -> float:
        """How close this team is to ending the auction with no store (0 = no danger, towards 1 as
        the stores left become few for the slots still open). A team without a store ranks below
        every team that has one, whatever its cash."""
        if obs.auction is None or obs.my_store_ids:
            return 0.0  # only a store that is owned counts: a round that is merely led can still be lost
        left = len(self.unsold(obs))
        wanted = self.rival_open_slots(obs) + 1
        return 0.0 if left >= wanted else 1.0 - left / wanted

    def last_chance(self, obs: Observation) -> bool:
        """True when a team without a store can no longer count on a later one: fewer stores are
        left than there are teams without a store, or the auction is in its last rounds."""
        if obs.my_store_ids:
            return False
        owners = {s.owner for s in obs.stores.values() if s.owner is not None}
        storeless = obs.team_count - len(owners)
        to_come = self.rounds_to_come(obs)
        return to_come < storeless or to_come <= self.last_rounds

    def budget_for(self, obs: Observation, held: int, cash: int, share: float | None = None) -> int:
        """Most this team puts into one store now: ``share`` of its spendable cash (default
        :attr:`store_share`), rising towards :attr:`squeezed_share` with the danger of ending
        with no store."""
        base = self.store_share if share is None else share
        squeeze = self.squeeze(obs)
        lifted = base + max(0.0, self.squeezed_share - base) * squeeze
        return math.floor(self.spendable(obs, held, cash) * lifted)

    def limit(
        self,
        obs: Observation,
        rnd: RoundInfo,
        held: int,
        cash: int,
        *,
        customers: float | None = None,
        share: float | None = None,
    ) -> float:
        """Most the store on offer is worth paying for, by the two measures every opponent here
        shares; how to bid below that limit is each strategy's own business.

        *Cash*: the budget for one store, in proportion to the store's quality (all of it from
        :attr:`full_quality` up). *Value*: a share of what the store should earn beyond the store
        that could still be had for nothing later, so a store no better than that one is worth
        nothing. The danger of ending with no store lifts both measures towards everything that
        can be spared."""
        expected = self.round_customers(obs, rnd) if customers is None else customers
        average = self.average_customers(obs)
        quality = expected / average if average > 0 else 1.0
        squeeze = self.squeeze(obs)
        budget = self.budget_for(obs, held, cash, share)
        edge = max(0.0, expected - self.fallback_customers(obs, held))
        worth = self.value_share * self.store_worth(obs, edge)
        worth += squeeze * max(0.0, budget - worth)
        fit = min(1.0, quality / self.full_quality)
        fit += squeeze * (1.0 - fit)  # with no store in sight, any store will do
        return min(budget * fit, worth)

    def recent_price(self, obs: Observation) -> int:
        """Dearest of the latest closing prices: the evidence of what winning costs right now."""
        return max(obs.closing_bids[-self.recent_rounds :], default=0)

    def rescue_bid(self, obs: Observation, rnd: RoundInfo, held: int, cash: int) -> int | None:
        """A bid to win when this may be the last chance of a store: above what the latest rounds
        closed at and above the bid to beat, with all the cash that can be spared."""
        rules = obs.auction
        if rules is None or not self.last_chance(obs):
            return None
        ceiling = max(self.spendable(obs, held, cash), math.floor(self.squeezed_share * cash))
        step = max(1, math.ceil(self.rescue_step * rnd.high_bid))
        wanted = max(
            rules.min_bid, rnd.high_bid + step, math.ceil(self.rescue_markup * self.recent_price(obs))
        )
        return min(ceiling, wanted)

    # ------------------------------------------------------------------ the auction protocol

    def stance(self, obs: Observation, rnd: RoundInfo) -> tuple[int, int] | None:
        """``(stores held, free cash)`` for a bid on ``rnd``, or ``None`` if no bid is possible.

        Rounds this team leads elsewhere count as stores it is about to own and their high bids
        as cash already spent: in a parallel batch the server reserves neither."""
        rules = obs.auction
        if rules is None or rnd.leader == obs.me:
            return None
        leading = [r for r in obs.open_rounds if r.leader == obs.me and r.round_id != rnd.round_id]
        held = len(obs.my_store_ids) + len(leading)
        if held >= rules.max_stores_per_team:
            return None
        return held, max(0, obs.balance - sum(r.high_bid for r in leading))

    def bid_for(self, obs: Observation, rnd: RoundInfo, *, final: bool, held: int, cash: int) -> float | None:
        """Amount this strategy would offer for ``rnd`` right now (``None`` = stay out)."""
        return None

    def offer(self, obs: Observation, rnd: RoundInfo, final: bool) -> int | None:
        """:meth:`bid_for`, made legal: within the free cash and above the bid to beat."""
        stance = self.stance(obs, rnd)
        if stance is None:
            return None
        held, cash = stance
        amount = self.bid_for(obs, rnd, final=final, held=held, cash=cash)
        if amount is None or amount != amount:
            amount = 0.0
        if final and not obs.my_store_ids and self.store_worth(obs, self.average_customers(obs)) <= 0:
            # Nothing can be earned in this game, but a team without a store ranks below all
            # others: top the bid to beat by one credit, as long as that stays a token amount.
            token = max(obs.auction.min_bid, rnd.high_bid + 1) if obs.auction is not None else 0
            if token <= self.token_share * cash:
                amount = max(amount, token)
        return self.legal_bid(obs, rnd, min(amount, cash)) if amount > 0 else None

    def appeal(self, obs: Observation, rnd: RoundInfo, amount: int) -> float:
        """How much an offer of ``amount`` for ``rnd`` is worth having: what the store should earn
        beyond the offer. Used to choose among rounds that are open at the same time."""
        return self.store_worth(obs, self.round_customers(obs, rnd)) - amount

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        """The offer for ``rnd``; with several rounds open at once, only for the round this team
        has chosen to act on (the most appealing offer, or a random one when it is in danger of
        ending with no store)."""
        if obs.auction is None:
            return None
        rounds = obs.open_rounds
        if len(rounds) < 2 or all(r.round_id != rnd.round_id for r in rounds):
            return self.offer(obs, rnd, final)
        # Several rounds at once: one attempt per cooldown, so act on the best offer only.
        key = (
            obs.rounds_closed,
            final,
            obs.balance,
            tuple((r.round_id, r.high_bid, r.leader) for r in rounds),
        )
        if key != self._pick_key:
            offers: list[tuple[float, int, int]] = []
            for candidate in rounds:
                amount = self.offer(obs, candidate, final)
                if amount is not None:
                    offers.append((self.appeal(obs, candidate, amount), candidate.round_id, amount))
            best = max(offers, default=None)
            if len(offers) > 1 and (self.squeeze(obs) > 0 or self.last_chance(obs)):
                # In danger of ending with nothing, any store will do, and the best one is where
                # everybody else bids: take one of the offers at random.
                best = self.rng.choice(sorted(offers, key=lambda o: o[1]))
            self._pick_key, self._pick = key, best
        pick = self._pick
        return pick[2] if pick is not None and pick[1] == rnd.round_id else None

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        """Shelves stay empty until the second tick: every store won is closed at once."""
        return self.close_all(obs)

    def close_all(self, obs: Observation) -> list[Action]:
        closed = self.closed_price(obs)
        out: list[Action] = []
        for store_id in obs.my_store_ids:
            own = obs.own.get(store_id)
            if own is None:
                if store_id not in self._priced_blind:
                    self._priced_blind.add(store_id)
                    out.append(SetPrice(store_id, closed))
            elif own.price != closed:
                out.append(SetPrice(store_id, closed))
        return out

    def closed_price(self, obs: Observation) -> int:
        """A price nobody pays, for an empty shelf. It is taken from the announced parameters and
        well above them, so that a wrong announcement cannot open an empty shelf."""
        return self.closed(obs, self.closed_factor)

    # ------------------------------------------------------------------ learning from the last tick

    def reserve_price(self, obs: Observation) -> float:
        """Reservation price to work with: the announced one, unless a shelf has shown that
        nobody pays that much."""
        believed = self.reservation(obs)
        return believed if self.reserve_seen is None else min(believed, self.reserve_seen)

    def digest(self, obs: Observation) -> None:
        """Compare the tick just played with the forecast recorded for it (:attr:`outcomes`), and
        correct the demand model where the shelf disagrees with it.

        With the announced parameters right, sales equal the forecast and nothing changes. A shelf
        with stock left shows demand exactly: the model is scaled to match. A shelf emptied by more
        than was expected shows only that demand is larger: the scale goes up by at least a tenth.
        A stocked shelf that sold nothing at a price that should have sold means nobody pays that
        price: it becomes the reservation price. Only one number is learned per kind of evidence;
        the shape of the demand curve is taken as announced."""
        self.outcomes = {}
        exact: list[float] = []
        beyond = 0.0
        for store_id, memo in self._memo.items():
            own, store = obs.own.get(store_id), obs.stores.get(store_id)
            if own is None or store is None or memo.tick != obs.tick:
                continue
            sold = memo.shelf - own.stock
            if sold < 0:
                continue  # more on the shelf than accounted for: the picture was wrong, learn nothing
            self.outcomes[store_id] = Outcome(
                memo.tick,
                memo.price,
                memo.shelf,
                sold,
                memo.expected,
                memo.pool,
                memo.rating_before,
                store.rating,
                memo.cost,
            )
            if memo.shelf <= 0 or memo.expected <= 0:
                continue
            slack = self.rounding_slack
            if sold == 0:
                if memo.expected > slack:
                    self.reserve_seen = min(float(memo.price), self.reserve_seen or math.inf)
            elif sold < memo.shelf:
                if abs(sold - memo.expected) > slack:
                    exact.append(sold / memo.expected)
            elif sold > memo.expected + slack:
                beyond = max(beyond, sold / memo.expected, self.sellout_boost)
        self._memo = {}
        factor = 1.0
        if exact:
            factor = math.exp(sum(math.log(r) for r in exact) / len(exact))
        elif beyond:
            factor = beyond
        self.demand_scale = min(self.scale_range, max(1.0 / self.scale_range, self.demand_scale * factor))

    def remember(self, obs: Observation, shop: Shop, price: int) -> None:
        """Record what the model expects of ``shop`` on the next tick at ``price``."""
        self._memo[shop.id] = Outcome(
            obs.tick + 1,
            price,
            shop.shelf,
            0,
            self.demand(shop, price),
            sum(shop.pools),
            shop.rating,
            shop.rating,
            shop.cost,
        )

    # ------------------------------------------------------------------ one store

    @staticmethod
    def shelf_next(obs: Observation, store_id: int, gone: set[int]) -> int:
        """Stock when customers arrive next tick, without the contracts in ``gone``."""
        own = obs.own.get(store_id)
        if own is None:
            return 0
        arriving = sum(
            c.qty
            for c in obs.contracts
            if c.store_id == store_id and c.active and c.id not in gone and c.end_tick >= obs.tick + 1
        )
        return min(own.capacity, own.stock + arriving)

    def entry_price(self, obs: Observation) -> float:
        """List price a fresh order would pay."""
        return float(self.cheapest_price(obs))

    def paid_per_unit(self, obs: Observation, store_id: int, gone: set[int]) -> float:
        """What a delivered unit costs on this store's live contracts, each spread over its own
        D - 1 deliveries; without contracts, what a fresh order of the longest length would cost."""
        live = self.contracts_for(obs, store_id, gone)
        delivered = sum(c.qty * max(1, c.duration - 1) for c in live)
        if delivered:
            return sum(c.price * c.qty * c.duration for c in live) / delivered
        length = self.legal_duration(obs) or obs.max_contract_duration or self.assumed_duration
        return self.entry_price(obs) * length / max(1, length - 1)

    @staticmethod
    def zone_share(obs: Observation, store_id: int) -> float:
        """This store's share of the customers of the zones it shares with stores of other teams
        (1.0 when it shares none), from the public ratings."""
        store = obs.stores.get(store_id)
        if store is None or not store.zone_ids:
            return 1.0
        mine = total = 0.0
        for zone_id in store.zone_ids:
            zone = obs.zones.get(zone_id)
            if zone is None:
                continue
            ratings = 0.0
            contested = False
            for other_id in zone.store_ids:
                other = obs.stores.get(other_id)
                if other is None or other.owner is None:
                    continue
                ratings += other.rating
                contested = contested or other.owner != obs.me
            if contested and ratings > 0:
                total += zone.population
                mine += zone.population * store.rating / ratings
        return mine / total if total > 0 else 1.0

    def shop(self, obs: Observation, store_id: int, gone: set[int]) -> Shop | None:
        """The store as this decision sees it, or ``None`` when its demand cannot be sized."""
        own, store = obs.own.get(store_id), obs.stores.get(store_id)
        raw = self.pools(obs, store_id)
        if own is None or store is None or not raw:
            return None
        return Shop(
            id=store_id,
            stock=own.stock,
            capacity=own.capacity,
            price=own.price,
            rating=store.rating,
            pools=[jround(pool * self.demand_scale) for pool in raw],
            cost=self.paid_per_unit(obs, store_id, gone),
            reserve=self.reserve_price(obs),
            shelf=self.shelf_next(obs, store_id, gone),
            pipeline=self.pipeline(obs, store_id, self.lookahead, gone),
            share=self.zone_share(obs, store_id),
        )

    @staticmethod
    def demand(shop: Shop, price: float) -> int:
        """Units customers want from ``shop`` next tick at ``price``."""
        fraction = max(0.0, 1.0 - price / shop.reserve) if shop.reserve > 0 else 1.0
        return sum(min(jround(pool * fraction), pool) for pool in shop.pools)

    def clearing_price(self, shop: Shop, units: int, floor: float) -> int:
        """Lowest price from ``floor`` up at which customers want no more than ``units``."""
        low = self.clamp_price(floor)
        if self.demand(shop, low) <= units:
            return low
        high = max(
            low + 1, min(MAX_RETAIL_PRICE, math.ceil(shop.reserve))
        )  # nobody buys at the reservation price
        while high - low > 1:
            middle = (low + high) // 2
            if self.demand(shop, middle) <= units:
                high = middle
            else:
                low = middle
        return high

    def myopic_price(self, shop: Shop, cost: float | None = None) -> int | None:
        """One-tick profit price of the linear demand curve, ``(R + c) / 2``, kept between the
        cost of a unit and the dearest price that still sells. ``None`` without a demand curve."""
        unit = shop.cost if cost is None else cost
        if shop.reserve <= 1:
            return None
        top = max(1, math.ceil(shop.reserve) - 1)
        return self.clamp_price(min(top, max(math.ceil(unit), round((shop.reserve + unit) / 2.0))))

    def rating_discount(
        self, obs: Observation, shop: Shop, horizon: float, drive: float | None = None
    ) -> float:
        """Share of the one-tick margin worth giving up to win rating over ``horizon`` ticks.

        Selling ``x`` below the zone's going price moves the rating by about
        ``scale * (1 - share) * x / price`` a tick, and a rating point brings ``(1 - share) / rating``
        more customers for the rest of the game; giving up ``x`` of a margin ``h`` costs ``(x / h)^2``
        of a tick's profit. The two balance at ``x / h = scale * (1 - share)^2 * horizon * h /
        (price * rating)``. Nothing is given up by a store that has no rival or is at the top rating."""
        strength = self.rating_drive if drive is None else drive
        params = obs.params
        best = self.myopic_price(shop)
        half = (shop.reserve - shop.cost) / 2.0
        if best is None or half <= 0 or strength <= 0 or shop.share >= 1.0:
            return 0.0
        if shop.rating >= params.max_rating - 1e-9:
            return 0.0
        pull = (
            params.rating_delta_scale
            * (1.0 - shop.share) ** 2
            * horizon
            * half
            / (best * max(1e-9, shop.rating))
        )
        return min(self.max_discount, max(0.0, strength * pull))

    def long_run_price(
        self, obs: Observation, shop: Shop, horizon: float, drive: float | None = None
    ) -> int | None:
        """The one-tick profit price, lowered by :meth:`rating_discount` (never to or below cost)."""
        best = self.myopic_price(shop)
        if best is None:
            return None
        half = (shop.reserve - shop.cost) / 2.0
        price = round(best - self.rating_discount(obs, shop, horizon, drive) * max(0.0, half))
        return self.clamp_price(min(best, max(math.ceil(shop.cost) + 1, price)))

    # ------------------------------------------------------------------ the decisions left to subclasses

    def before_plan(self, obs: Observation) -> None:
        """Called once per tick after :meth:`digest`, before any store is planned."""

    def aim_price(self, obs: Observation, shop: Shop) -> int | None:
        """Price to aim for (the price in force is never below the clearing price of the shelf)."""
        return self.long_run_price(obs, shop, self.ticks_left(obs))

    def supply_target(self, obs: Observation, shop: Shop, aim: int) -> int:
        """Units per tick wanted on the shelf from the tick after next."""
        return min(shop.capacity, self.demand(shop, aim))

    def buffer_units(self, shop: Shop, want: int) -> int:
        """Stock to keep after a tick's sales: cover for a delivery that starts late."""
        room = shop.capacity - math.ceil((1.0 + self.shelf_headroom) * want)
        return max(0, min(math.ceil(self.buffer_ticks * want), room))

    def price_in_force(self, obs: Observation, shop: Shop, aim: int | None) -> int:
        """Closed while the shelf is empty; otherwise ``aim``, raised to the price at which the
        shelf serves everybody who comes."""
        if shop.shelf <= 0 or aim is None:
            return self.closed_price(obs)
        return self.clearing_price(shop, shop.shelf, aim)

    def horizon_cap(self, obs: Observation) -> int | None:
        """Longest contract worth signing now, or ``None`` when nothing ordered could arrive.

        A game whose length was announced is never outrun. When the length is only a lower bound
        commitments stay inside it; past it they start at the shortest sensible length and grow
        again with every tick the game outlives the bound (the bound was evidently too low)."""
        longest = self.legal_duration(obs)
        if longest is None:
            return None
        if obs.playing_ticks is not None and not obs.playing_ticks_exact:
            to_end = obs.playing_ticks + 1 - obs.tick
            short = min(self.min_duration, longest)
            if to_end < short:
                to_end = short + max(0, obs.tick - obs.playing_ticks) // self.overtime_ticks
            longest = min(longest, to_end)
        return longest

    def contract_length(self, obs: Observation, shop: Shop, qty: int, budget: int, price: int) -> int | None:
        """Length of the contracts for ``qty`` units a tick at ``price``: the longest sensible one
        that ``budget`` pays for, but not below :attr:`min_duration` (the quantity is cut then)."""
        longest = self.horizon_cap(obs)
        if longest is None:
            return None
        affordable = budget // max(1, qty * price)
        return max(min(self.min_duration, longest), min(longest, affordable))

    def ladder(self, obs: Observation, shop: Shop) -> list[SupplierInfo]:
        """Suppliers in the order they are asked: cheapest first, those where one of our contracts
        recently had to wait last."""
        return sorted(self.by_price(obs), key=lambda s: self.crowded(obs, s.id))

    def crowded(self, obs: Observation, supplier_id: int) -> bool:
        return obs.tick - self._crowded.get(supplier_id, -self.crowd_memory - 1) <= self.crowd_memory

    def extra_for(self, obs: Observation, supplier: SupplierInfo) -> int:
        """Credits offered above the list price (queue priority) at ``supplier``."""
        if self.queue_premium <= 0 or not self.crowded(obs, supplier.id):
            return 0
        return min(MAX_OFFERED_PRICE - supplier.price, max(1, round(self.queue_premium * supplier.price)))

    # ------------------------------------------------------------------ one tick

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        self.digest(obs)
        self.before_plan(obs)
        cancels, gone = self.review_queue(obs)
        prices: list[Action] = []
        wants: list[tuple[Shop, int, int]] = []
        closed = self.closed_price(obs)
        for store_id in obs.my_store_ids:
            own = obs.own.get(store_id)
            if own is None:
                if store_id not in self._priced_blind:
                    self._priced_blind.add(store_id)
                    prices.append(SetPrice(store_id, closed))
                continue
            shop = self.shop(obs, store_id, gone)
            if shop is None:
                # Demand cannot be sized (zones unknown): never leave an empty shelf priced to sell.
                if self.shelf_next(obs, store_id, gone) <= 0:
                    prices.extend(self.set_price(obs, store_id, closed))
                elif own.price is None or own.price >= closed:
                    cost = self.paid_per_unit(obs, store_id, gone)
                    prices.extend(self.set_price(obs, store_id, (self.reserve_price(obs) + cost) / 2.0))
                continue
            aim = self.aim_price(obs, shop)
            want = 0 if aim is None else max(0, self.supply_target(obs, shop, aim))
            cancels.extend(self.trim(obs, shop, want, gone))
            price = self.price_in_force(obs, shop, aim)
            prices.extend(self.set_price(obs, store_id, price))
            self.remember(obs, shop, price)
            carry = shop.shelf - min(shop.shelf, self.demand(shop, price))
            short, refill = self.shortfall(obs, shop, want, carry)
            if short > 0 or refill > 0:
                wants.append((shop, short, refill))
        orders = self.buy(obs, wants, gone)
        return [*cancels, *prices, *orders]

    def review_queue(self, obs: Observation) -> tuple[list[Action], set[int]]:
        """Give up contracts that have waited in a supplier's queue for too long or are about to
        expire there worthless, and remember where our contracts had to wait."""
        cancels: list[Action] = list(self.stale_queued(obs, self.queue_patience, self._queued_since))
        for c in obs.contracts:
            if not c.active:
                self._crowded[c.supplier_id] = obs.tick
        return cancels, {c.contract_id for c in cancels if isinstance(c, CancelContract)}

    def trim(self, obs: Observation, shop: Shop, want: int, gone: set[int]) -> list[Action]:
        """Cancel supply that cannot be used: deliveries that would not fit on the shelf, and
        deliveries clearly above ``want`` while a whole tick of sales sits unsold. The smallest
        commitments go first and deliveries never fall below what can be shelved and sold."""
        live = [c for c in self.contracts_for(obs, shop.id, gone) if c.end_tick >= obs.tick + 2]
        flow = sum(c.qty for c in live)
        carry = max(0, shop.shelf - want)
        useful = min(want, max(0, shop.capacity - carry))
        out: list[Action] = []
        lost_share = self.waste_factor * obs.params.contract_cancel_penalty_percent / 100.0
        for c in sorted(live, key=lambda c: (c.active, c.qty, c.id)):
            spill = carry + flow - shop.capacity
            glut = carry >= want and flow > want * (1.0 + self.glut_slack)
            if spill <= 0 and not glut:
                break
            if flow - c.qty < useful or (not glut and spill < lost_share * c.qty):
                continue  # still needed, or too little of what it delivers would be lost
            out.append(CancelContract(c.id))
            gone.add(c.id)
            flow -= c.qty
        if out:
            shop.shelf = self.shelf_next(obs, shop.id, gone)
            shop.pipeline = self.pipeline(obs, shop.id, self.lookahead, gone)
        return out

    def shortfall(self, obs: Observation, shop: Shop, want: int, carry: int) -> tuple[int, int]:
        """``(units per tick to add for as long as possible, units per tick to add briefly)``.

        The first makes deliveries two ticks from now match ``want`` (``carry`` is the stock
        expected after next tick's sales; what lies above the buffer replaces deliveries). The
        second refills the buffer with a short contract, so that the refill does not go on for
        the whole life of a long one. Gaps too small to matter are left alone."""
        if want <= 0:
            return 0, 0
        buffer = self.buffer_units(shop, want)
        least = max(1, math.ceil(self.reorder_tolerance * want))
        room = shop.capacity - carry - shop.pipeline
        need = want - max(0, carry - buffer) // self.runoff_ticks
        short = min(need - shop.pipeline, room)
        short = short if short >= least else 0
        refill = 0
        if carry < buffer:
            refill = min(math.ceil((buffer - carry) / max(1, self.min_duration - 1)), room - short)
            refill = refill if refill >= least else 0
        return short, refill

    def market_share(self, obs: Observation) -> float:
        """Our share of all customers on the map (ratings and owners are public). Taking that
        share of a supplier leaves every rival room for its own."""
        mine = total = 0.0
        for zone in obs.zones.values():
            ours = whole = 0.0
            for store_id in zone.store_ids:
                store = obs.stores.get(store_id)
                if store is None or store.owner is None:
                    continue
                whole += store.rating
                if store.owner == obs.me:
                    ours += store.rating
            if whole > 0:
                total += zone.population
                mine += zone.population * ours / whole
        return mine / total if total > 0 else 1.0

    def buy(self, obs: Observation, wants: Sequence[tuple[Shop, int, int]], gone: set[int]) -> list[Action]:
        """Contracts for ``wants`` (store, units per tick for long, units per tick briefly),
        within the cash at hand and the team's contract budgets."""
        slots = min(LIVE_CONTRACT_LIMIT - len(obs.contracts) + len(gone), TOTAL_CONTRACT_LIMIT - self._signed)
        if not wants or not obs.suppliers or slots <= 0:
            return []
        budget = math.floor(obs.balance * self.cash_share)
        claimed: dict[int, int] = {}
        held: dict[int, int] = {}
        for c in obs.contracts:
            if c.id in gone:
                continue
            held[c.supplier_id] = held.get(c.supplier_id, 0) + c.qty
            if not c.active:
                claimed[c.supplier_id] = claimed.get(c.supplier_id, 0) + c.qty
        share = self.market_share(obs)
        orders: list[SubmitContract] = []
        for index, (shop, short, refill) in enumerate(wants):
            part = budget // (len(wants) - index)
            new = self.place(obs, shop, short, part, claimed, held, share, None) if short > 0 else []
            spent = sum(o.cost for o in new)
            if refill > 0:
                brief = self.place(obs, shop, refill, part - spent, claimed, held, share, self.min_duration)
                spent += sum(o.cost for o in brief)
                new = [*new, *brief]
            budget -= spent
            orders.extend(new)
        kept = orders[:slots]
        self._signed += len(kept)
        return list(kept)

    def place(
        self,
        obs: Observation,
        shop: Shop,
        qty: int,
        budget: int,
        claimed: dict[int, int],
        held: dict[int, int],
        share: float,
        length: int | None,
    ) -> list[SubmitContract]:
        """Legal contracts for ``qty`` units a tick for ``shop``: where there is room, cheapest
        first, at first no more than a fair part of any supplier. ``length`` fixes the contract
        length (capped by what is legal); by default :meth:`contract_length` decides."""
        ladder = self.ladder(obs, shop)
        if qty <= 0 or budget <= 0 or not ladder:
            return []
        top = self.horizon_cap(obs)
        if top is None:
            return []
        first = ladder[0]
        if length is None:
            chosen = self.contract_length(obs, shop, qty, budget, first.price + self.extra_for(obs, first))
        else:
            chosen = max(2, min(length, top))
        if chosen is None or chosen < 2:
            return []
        duration = min(chosen, top)
        out: list[SubmitContract] = []
        left = qty
        for fair in (True, False) if self.fair_factor is not None else (False,):
            for supplier in ladder:
                if left < 1 or budget <= 0:
                    break
                room = supplier.free - claimed.get(supplier.id, 0)
                if fair and self.fair_factor is not None:
                    part = math.floor(supplier.capacity * share * self.fair_factor)
                    room = min(room, part - held.get(supplier.id, 0))
                if room <= 0:
                    continue
                new = self.order(
                    obs,
                    shop.id,
                    left,
                    duration=duration,
                    budget=budget,
                    extra=self.extra_for(obs, supplier),
                    suppliers=[supplier],
                    claimed={supplier.id: supplier.free - room},
                    min_chunk=max(1, math.floor(self.min_chunk_share * qty)),
                )
                for o in new:
                    claimed[supplier.id] = claimed.get(supplier.id, 0) + o.qty
                    held[supplier.id] = held.get(supplier.id, 0) + o.qty
                    left -= o.qty
                    budget -= o.cost
                out.extend(new)
        return out


# --------------------------------------------------------------------------- 1. Kelly bidder


class KellyBidder(Operator):
    """Sizes every bid like a bet: by the expected logarithm of its bankroll.

    Auction, at the final call only. Three ingredients.
    *What the store pays*: its expected customers beyond those of the store it could still get
    for nothing later, times the profit per customer and tick, over every game length it holds
    possible (while the length is unknown, a prior of lengths with equal weights; the cost of a
    unit depends on the length too, through the contract limit).
    *What winning costs*: the latest closing prices per expected customer, scaled to this store,
    are its sample of the best rival bid; the share of them an amount beats is its chance to win
    (before any round has closed: a flat guess up to a share of its cash).
    *The stake*: the amount that maximises chance x expected log-growth of the bankroll. Log-growth
    punishes the short games in which the store would not pay for itself, so it never stakes more
    than leaves that expectation positive, however good the store looks on average.

    Playing. A plain, careful operation: the long-run price, supply equal to the demand at it,
    and never more than a fixed part of its cash in one decision's contracts."""

    name = "kelly_bidder"
    description = "Stakes on a store what maximises win chance x expected log-growth over a prior of game lengths; reads the going rate per customer from closed rounds."

    #: Game lengths held possible while nothing is known, equally likely: from a trial too short
    #: for a single delivery to a long final round, in factors of two.
    length_prior = (12, 25, 50, 100, 200, 400, 800)
    #: Closed rounds whose price per customer is the evidence of what rivals bid now.
    win_window = 8
    #: Before any round has closed, rivals are guessed to bid up to this share of its own budget.
    blind_top = 0.55
    #: Weight of that guess against the observed prices (in observations).
    prior_weight = 1.0
    #: Amounts tried between the bid to beat and the budget, besides the observed prices.
    grid = 10
    #: Share of the spendable cash it may stake on one store at all.
    store_share = 0.9
    cash_share = 0.7
    buffer_ticks = 0.5
    rating_drive = 0.8

    def scenarios(self, obs: Observation) -> list[tuple[float, float]]:
        """``(game length, weight)`` pairs it reckons with."""
        if obs.playing_ticks is not None or obs.max_contract_duration is not None:
            return [(self.game_length(obs), 1.0)]
        weight = 1.0 / len(self.length_prior)
        return [(float(ticks), weight) for ticks in self.length_prior]

    def rival_samples(self, obs: Observation, customers: float) -> list[float]:
        """What the latest rounds closed at, per expected customer, scaled to ``customers``."""
        samples: list[float] = []
        for store_id, price in list(obs.closing_prices.items())[-self.win_window :]:
            store = obs.stores.get(store_id)
            if store is None:
                continue
            zones = [obs.zones[z] for z in store.zone_ids or () if z in obs.zones]
            size = self.customers_of(obs, zones, store_id)
            samples.append(price * customers / size if size > 0 else float(price))
        return samples

    def win_chance(self, amount: float, samples: Sequence[float], guess_top: float) -> float:
        """Share of the evidence that ``amount`` beats, with the flat guess counted as
        :attr:`prior_weight` observations."""
        guess = min(1.0, amount / guess_top) if guess_top > 0 else 1.0
        beaten = sum(1 for s in samples if amount > s)
        return (beaten + self.prior_weight * guess) / (len(samples) + self.prior_weight)

    def growth(self, amount: float, cash: float, worths: Sequence[tuple[float, float, float]]) -> float:
        """Expected log-growth of the bankroll from buying at ``amount``: per scenario the cash
        plus what the stores earn, against the same without this purchase."""
        total = 0.0
        for weight, with_store, without in worths:
            after = cash - amount + with_store
            if after <= 0:
                return -math.inf
            total += weight * math.log(after / max(1.0, cash + without))
        return total

    def bid_for(self, obs: Observation, rnd: RoundInfo, *, final: bool, held: int, cash: int) -> float | None:
        rules = obs.auction
        if not final or rules is None:
            return None
        customers = self.round_customers(obs, rnd)
        spare = self.fallback_customers(obs, held)
        mine = sum(self.customers_of(obs, self.store_zones(obs, sid), sid) for sid in obs.my_store_ids)
        worths = []
        for ticks, weight in self.scenarios(obs):
            earned = self.store_worth(obs, mine, ticks)
            worths.append(
                (
                    weight,
                    earned + self.store_worth(obs, customers, ticks),
                    earned + self.store_worth(obs, spare, ticks),
                )
            )
        budget = self.budget_for(obs, held, cash)
        floor = max(rules.min_bid, rnd.high_bid + 1)
        samples = self.rival_samples(obs, customers)
        guess_top = self.blind_top * max(1, budget)
        tried = {float(floor), *(math.floor(s) + 1.0 for s in samples)}
        tried.update(floor + (budget - floor) * step / self.grid for step in range(1, self.grid + 1))
        best_amount, best_gain = None, 0.0
        for amount in sorted(tried):
            if not floor <= amount <= budget:
                continue
            gain = self.win_chance(amount, samples, guess_top) * self.growth(amount, cash, worths)
            if gain > best_gain + 1e-12:
                best_amount, best_gain = amount, gain
        rescue = self.rescue_bid(obs, rnd, held, cash)
        if rescue is not None:
            best_amount = max(best_amount or 0.0, rescue)
        return best_amount

    def store_zones(self, obs: Observation, store_id: int) -> list[ZoneInfo]:
        store = obs.stores.get(store_id)
        return [obs.zones[z] for z in (store.zone_ids or ()) if z in obs.zones] if store is not None else []


# --------------------------------------------------------------------------- 2. minimax regret


class MinimaxRegret(Operator):
    """Takes the decision whose worst case hurts least, and narrows the worst case with evidence.

    Auction. If it offers ``b`` and the best rival offer turns out just below, it has overpaid by
    up to ``b`` less the visible price; if the rival offer was just above, it has lost a store
    worth ``v`` for want of ``v - b``. The two regrets are equal halfway between the visible price
    and ``v``, and that is its bid: stated as soon as a round opens with nobody in it, and once
    more at the final call if somebody went higher in between. ``v`` is what the store should earn
    beyond the store it could still get for nothing, and never more than the cash it can spare.
    When it holds nothing and stores run short, losing means more than ``v - b`` (a team without a
    store is not classified), and the bid moves from the midpoint towards ``v`` itself.

    Playing. It does not trust the announced demand parameters and does not bet on an estimate
    either. It keeps every reservation price within :attr:`doubt` of the announced one that its
    own sales have not ruled out (each with the demand per customer that fits those sales), and
    charges the price whose profit is least far from the best under any of them. Supply is sized
    between the smallest and the largest demand those hypotheses give, nearer the largest the more
    a missing unit costs compared with one too many."""

    name = "minimax_regret"
    description = "Bids halfway between the visible price and its value; prices and stocks to minimise the worst-case regret over the demand parameters its sales have not ruled out."

    #: How far the hidden demand parameters may be from the announced ones (relative, either way).
    doubt = 0.45
    #: Spacing of the reservation-price hypotheses, relative to the announced price.
    grid_step = 0.05
    #: Relative disagreement between the scales fitted to different observations that a
    #: hypothesis survives (rounding of sales is the only noise there is).
    fit_tolerance = 0.05
    #: Distinct prices remembered as evidence.
    memory = 6
    #: A stocked shelf that sold nothing rules out reservation prices more than this share above
    #: its price (a few units of demand round to none).
    dead_slack = 0.02
    #: The demand per customer may leave the box of :attr:`doubt` by this share before a
    #: hypothesis is dropped (the grid of reservation prices is coarse).
    scale_slack = 0.1
    #: Its value of a store is capped by cash for every store of average quality or better.
    full_quality = 1.0
    value_share = 0.6
    store_share = 0.9
    buffer_ticks = 0.75
    rating_drive = 0.6

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._raw: dict[int, int] = {}  # store -> demand pool (announced parameters) the forecast was for
        self._exact: list[tuple[int, float]] = []  # (price, share of the pool sold) with stock left over
        self._least: list[tuple[int, float]] = []  # the same from emptied shelves: demand was at least this
        self._dead: float | None = None  # lowest price at which a stocked shelf sold nothing
        #: Hypotheses still standing: (reservation price / announced one, demand per customer / announced one).
        self.alive: list[tuple[float, float]] = []

    # ------------------------------------------------------------------ auction

    def bid_for(self, obs: Observation, rnd: RoundInfo, *, final: bool, held: int, cash: int) -> float | None:
        rules = obs.auction
        if rules is None or (not final and (rnd.high_bid > 0 or self.squeeze(obs) > 0)):
            # Somebody is in already: the next statement is the last one. And in danger of ending
            # with nothing it shows no hand early: a visible bid can be topped, not raised.
            return None
        rescue = self.rescue_bid(obs, rnd, held, cash) if final else None
        value = self.limit(obs, rnd, held, cash)
        # Losing a store costs what it would have earned; losing the last store within reach costs
        # the classification. The nearer that danger, the nearer the bid moves from the midpoint
        # to the value itself.
        share = (1.0 + self.squeeze(obs)) / 2.0
        amount = math.ceil(rnd.high_bid + share * (value - rnd.high_bid)) if value > rnd.high_bid else 0
        if rescue is not None:
            amount = max(amount, rescue)
        return amount if amount >= rules.min_bid else None

    # ------------------------------------------------------------------ what the sales have not ruled out

    def remember(self, obs: Observation, shop: Shop, price: int) -> None:
        super().remember(obs, shop, price)
        self._raw[shop.id] = sum(self.pools(obs, shop.id) or ())

    def before_plan(self, obs: Observation) -> None:
        for store_id, outcome in self.outcomes.items():
            raw = self._raw.get(store_id, 0)
            if raw <= 0 or outcome.shelf <= 0:
                continue
            sold = outcome.sold / raw
            if outcome.sold == 0:
                if outcome.expected > self.rounding_slack:
                    self._dead = min(float(outcome.price), self._dead or math.inf)
            elif outcome.ran_out:
                self._least = [(p, f) for p, f in self._least if p != outcome.price][-self.memory + 1 :]
                self._least.append((outcome.price, sold))
            else:
                self._exact = [(p, f) for p, f in self._exact if p != outcome.price][-self.memory + 1 :]
                self._exact.append((outcome.price, sold))
        self.alive = self.surviving(self.reservation(obs))
        if not self.alive and self._exact:
            # Nothing fits everything seen (the market moved under us): trust the latest evidence only.
            self._exact, self._least = self._exact[-1:], []
            self.alive = self.surviving(self.reservation(obs))
        if not self.alive:
            top = self.reserve_price(obs) / max(1e-9, self.reservation(obs))
            self.alive = [(min(1.0, top), self.demand_scale)]

    def surviving(self, announced: float) -> list[tuple[float, float]]:
        """Hypotheses ``(reservation multiple, demand scale)`` consistent with every observation."""
        if announced <= 0:
            return []
        out: list[tuple[float, float]] = []
        low, high = 1.0 - self.doubt, 1.0 + self.doubt
        steps = round((high - low) / self.grid_step)
        for index in range(steps + 1):
            multiple = low + index * self.grid_step
            reserve = multiple * announced
            if self._dead is not None and reserve > self._dead * (1.0 + self.dead_slack):
                continue  # nobody paid that price, so nobody pays more
            scales: list[float] = []
            impossible = False
            for price, sold in self._exact:
                open_share = 1.0 - price / reserve
                if open_share <= 0:
                    impossible = True  # it sold at a price this hypothesis calls prohibitive
                    break
                scales.append(sold / open_share)
            if impossible:
                continue
            scale = sum(scales) / len(scales) if scales else 1.0
            if not low * (1.0 - self.scale_slack) <= scale <= high * (1.0 + self.scale_slack):
                continue
            if any(abs(s - scale) > self.fit_tolerance * scale for s in scales):
                continue
            if scales and any(
                scale * (1.0 - p / reserve) < f * (1.0 - self.fit_tolerance) for p, f in self._least
            ):
                continue  # an emptied shelf sold more than this hypothesis allows
            out.append((multiple, scale))
        return out

    # ------------------------------------------------------------------ price and supply

    def robust_price(self, obs: Observation, shop: Shop) -> int | None:
        """Price that minimises the largest regret over the surviving hypotheses, where regret is
        the profit per unit of pool lost against the best price under that hypothesis."""
        announced = self.reservation(obs)
        if announced <= 0 or not self.alive:
            return self.myopic_price(shop)
        cost = shop.cost
        cases = []
        for multiple, scale in self.alive:
            reserve = multiple * announced
            best = scale * (reserve - cost) ** 2 / (4.0 * reserve) if reserve > cost else 0.0
            cases.append((reserve, scale, best))

        def regret(price: int) -> float:
            worst = 0.0
            for reserve, scale, best in cases:
                profit = scale * (1.0 - price / reserve) * (price - cost) if price < reserve else 0.0
                worst = max(worst, best - profit)
            return worst

        floor = max(1, math.ceil(cost))
        low = max(floor, math.floor((min(c[0] for c in cases) + cost) / 2.0))
        high = max(low, math.ceil((max(c[0] for c in cases) + cost) / 2.0))
        while high - low > 2:  # the largest regret has a single valley between the two extremes
            left, right = low + (high - low) // 3, high - (high - low) // 3
            if regret(left) <= regret(right):
                high = right
            else:
                low = left
        return self.clamp_price(min(range(low, high + 1), key=lambda p: (regret(p), p)))

    def aim_price(self, obs: Observation, shop: Shop) -> int | None:
        best = self.robust_price(obs, shop)
        if best is None:
            return None
        half = max(0.0, (best - shop.cost))  # the margin given up is measured from the robust price
        cut = self.rating_discount(obs, shop, self.ticks_left(obs)) * half
        return self.clamp_price(min(best, max(math.ceil(shop.cost) + 1, round(best - cut))))

    def supply_target(self, obs: Observation, shop: Shop, aim: int) -> int:
        """Between the smallest and the largest demand the hypotheses give at ``aim``: a missing
        unit loses its margin, one too many loses what cancelling its contract costs."""
        announced = self.reservation(obs)
        raw = sum(self.pools(obs, shop.id) or ())
        if announced <= 0 or raw <= 0 or not self.alive:
            return super().supply_target(obs, shop, aim)
        wants = [raw * scale * max(0.0, 1.0 - aim / (multiple * announced)) for multiple, scale in self.alive]
        short_cost = max(0.0, aim - shop.cost)
        over_cost = shop.cost * obs.params.contract_cancel_penalty_percent / 100.0
        lean = short_cost / (short_cost + over_cost) if short_cost + over_cost > 0 else 0.5
        return min(shop.capacity, math.ceil(min(wants) + lean * (max(wants) - min(wants))))


# --------------------------------------------------------------------------- 3. PID controller


class PidController(Operator):
    """Two feedback loops and no forecast it would not correct.

    Auction, at the final call only. It has a plan: hold every store it may take by
    :attr:`fill_by` of the auction (sooner where stores are short for the slots). Its bid is the
    going price (the mean of the latest closing prices, scaled to the store's quality) times a
    pace that grows with the stores it is behind that plan (proportional term) and with the rounds
    it has been behind (integral term). On plan or ahead of it, the pace drops below one and it
    only picks up what goes cheaply.

    Playing. Supply is a steady flow sized for the price the demand model suggests. The price is
    then the output of a PID loop on *stock cover*, the ticks of sales left on the shelf after a
    tick: more cover than the target lowers the price, less raises it (on a shelf too small for
    the target beside a delivery, the target is what fits). If the loop settles away
    from the model's price, demand is not what the model says, and an outer loop moves the flow
    in that direction. A shelf that would still run short is priced up to its clearing price, as
    with every opponent here."""

    name = "pid_controller"
    description = "Bids paced by a PI loop on its plan for acquiring stores; prices by a PID loop that holds stock cover on target, with supply as a steady flow."

    #: Share of the auction by which it plans to hold all the stores it may take.
    fill_by = 0.5
    #: Bid pace: log-gain per store behind plan, and per store-round of accumulated lag.
    pace_gain = 1.0
    pace_reset = 0.08
    #: Bounds of the pace.
    pace_range = (0.25, 4.0)
    #: Before any round has closed, the going price is taken to be this share of its budget.
    opening_share = 0.35
    store_share = 0.5
    #: Stock cover the price loop holds, in ticks of sales.
    cover_target = 1.0
    #: PID gains: relative price change per tick of cover error, per accumulated tick, per tick of change.
    kp = 0.10
    ki = 0.004
    kd = 0.05
    #: The loop may move the price this far from the model's price, either way.
    price_band = 0.3
    #: Largest accumulated error the integral term of the price loop keeps (anti-windup), in
    #: ticks of cover.
    windup = 6.0
    #: Bounds of the accumulated lag behind the plan, in store-rounds: being ahead of the plan is
    #: forgotten sooner than being behind it, or an early purchase would stall the next one.
    lag_bounds = (-6.0, 24.0)
    #: Outer loop: relative change of the flow per tick for a price held 100% above the model's,
    #: once the price is further from the model's than the dead band.
    flow_gain = 0.05
    flow_dead_band = 0.08
    flow_range = (0.6, 1.8)
    #: Weight of the latest tick in the running mean of sales.
    smoothing = 0.4
    rating_drive = 0.8

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._lag = 0.0  # integral of the stores behind plan, in store-rounds
        self._lag_round = -1
        self._loops: dict[int, list[float]] = {}  # store -> [integral, previous error, flow trim, mean sales]
        self._factor: dict[int, float] = {}

    # ------------------------------------------------------------------ auction

    def lag(self, obs: Observation, held: int) -> float:
        """Stores it should hold by now according to its plan, less the stores it holds."""
        rules = obs.auction
        if rules is None:
            return 0.0
        cap = rules.max_stores_per_team
        total = max(1, len(obs.stores))
        per_slot = min(1.0, total / max(1, obs.team_count * cap))
        progress = (obs.rounds_closed + 1) / total
        return cap * min(1.0, progress / max(1e-9, self.fill_by * per_slot)) - held

    def pace(self, obs: Observation, held: int) -> float:
        error = self.lag(obs, held)
        if obs.rounds_closed != self._lag_round:
            rounds = 1 if self._lag_round < 0 else max(1, obs.rounds_closed - self._lag_round)
            low, high = self.lag_bounds
            self._lag = min(high, max(low, self._lag + error * rounds))
            self._lag_round = obs.rounds_closed
        low, high = self.pace_range
        return min(high, max(low, math.exp(self.pace_gain * error + self.pace_reset * self._lag)))

    def bid_for(self, obs: Observation, rnd: RoundInfo, *, final: bool, held: int, cash: int) -> float | None:
        rules = obs.auction
        if not final or rules is None:
            return None
        budget = self.budget_for(obs, held, cash)
        paid = [b for b in obs.closing_bids[-self.recent_rounds :] if b > 0]
        going = sum(paid) / len(paid) if paid else self.opening_share * budget
        paced = self.pace(obs, held) * going * self.quality(obs, rnd)
        amount = min(self.limit(obs, rnd, held, cash), paced)
        rescue = self.rescue_bid(obs, rnd, held, cash)
        if rescue is not None:
            amount = max(amount, rescue)
        return amount if amount >= rules.min_bid else None

    # ------------------------------------------------------------------ the loops

    def aim_price(self, obs: Observation, shop: Shop) -> int | None:
        base = self.long_run_price(obs, shop, self.ticks_left(obs))
        if base is None:
            return None
        loop = self._loops.setdefault(shop.id, [0.0, 0.0, 1.0, 0.0])
        outcome = self.outcomes.get(shop.id)
        factor = self._factor.get(shop.id, 1.0)
        if outcome is not None and outcome.shelf > 0:
            loop[3] = outcome.sold if loop[3] <= 0 else loop[3] + self.smoothing * (outcome.sold - loop[3])
            if loop[3] > 0:
                # The target is what the shelf has room for beside one delivery, if that is less.
                room = shop.capacity / loop[3] - (1.0 + self.shelf_headroom)
                error = shop.stock / loop[3] - max(0.0, min(self.cover_target, room))
                loop[0] = min(self.windup, max(-self.windup, loop[0] + error))
                signal = self.kp * error + self.ki * loop[0] + self.kd * (error - loop[1])
                loop[1] = error
                factor = min(1.0 + self.price_band, max(1.0 - self.price_band, 1.0 - signal))
                if abs(factor - 1.0) > self.flow_dead_band:
                    low, high = self.flow_range
                    loop[2] = min(high, max(low, loop[2] * (1.0 + self.flow_gain * (factor - 1.0))))
        self._factor[shop.id] = factor
        return self.clamp_price(max(math.ceil(shop.cost) + 1, round(base * factor)))

    def supply_target(self, obs: Observation, shop: Shop, aim: int) -> int:
        """A steady flow: the model's demand at the model's price, trimmed by the outer loop."""
        base = self.long_run_price(obs, shop, self.ticks_left(obs)) or aim
        trim = self._loops.get(shop.id, [0.0, 0.0, 1.0, 0.0])[2]
        return min(shop.capacity, math.ceil(trim * self.demand(shop, base)))

    def shortfall(self, obs: Observation, shop: Shop, want: int, carry: int) -> tuple[int, int]:
        """Only the flow is topped up; the stock on the shelf is the price loop's business."""
        if want <= 0:
            return 0, 0
        # Stock beyond twice the cover the price loop aims for is more than it can sell off: it
        # replaces deliveries.
        spare = max(0, carry - math.ceil(2.0 * self.cover_target * want))
        short = min(want - spare // self.runoff_ticks - shop.pipeline, shop.capacity - carry - shop.pipeline)
        return (short, 0) if short >= max(1, math.ceil(self.reorder_tolerance * want)) else (0, 0)


# --------------------------------------------------------------------------- 4. bandit pricer


class BanditPricer(Operator):
    """Learns its prices by trying them: a Gaussian Thompson-sampling bandit per store.

    Playing. The arms are multiples of the one-tick profit price the announced model gives
    (:attr:`arms`). Every tick it draws one plausible reward per arm from its belief and plays the
    arm with the best draw. The reward of a tick is what the price really produced: profit per
    unit of demand pool, plus the rating it won or lost, valued by the customers a rating point
    brings over the rest of the game. The model only supplies the starting belief, so a model
    that is wrong is unlearned within a few ticks, and where selling cheaper buys rating the
    bandit finds that out without being told. Beliefs fade, so it keeps up when rivals move.
    Supply follows the arm it currently believes best, not the arm it happens to try.

    Auction, at the final call only, and with no finesse: for every store it offers its limit, the
    budget in proportion to the store's quality, capped by a share of what the store should earn
    beyond the one it could still get for nothing."""

    name = "bandit_pricer"
    description = "Thompson-sampling bandit over a grid of price levels, rewarded by realised profit and rating change; offers its plain limit at the final call."

    #: Price levels tried, as multiples of the announced model's one-tick profit price.
    arms = (0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.35, 1.5)
    #: Standard deviation of the starting belief about an arm's reward (1 = the model's best profit).
    prior_spread = 0.2
    #: Standard deviation it ascribes to one observed reward.
    noise = 0.12
    #: Share of the weight of old observations kept from one tick to the next.
    memory = 0.98
    #: Share of the customers a rating point brings over the rest of the game that it counts as reward.
    rating_weight = 0.5
    store_share = 0.7
    buffer_ticks = 1.0

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._belief: dict[int, tuple[list[float], list[float]]] = {}  # store -> (means, precisions)
        self._anchor: dict[int, tuple[float, float, float]] = {}  # store -> (reference price, norm, share)
        #: Arm played for each store on the coming tick.
        self.played: dict[int, int] = {}

    # ------------------------------------------------------------------ auction

    def bid_for(self, obs: Observation, rnd: RoundInfo, *, final: bool, held: int, cash: int) -> float | None:
        rules = obs.auction
        if not final or rules is None:
            return None
        amount = self.limit(obs, rnd, held, cash)
        rescue = self.rescue_bid(obs, rnd, held, cash)
        if rescue is not None:
            amount = max(amount, rescue)
        return amount if amount >= rules.min_bid else None

    # ------------------------------------------------------------------ the bandit

    def reference(self, obs: Observation, shop: Shop) -> tuple[float, float]:
        """``(one-tick profit price, profit per unit of pool at it)`` under the announced model."""
        reserve = self.reservation(obs)
        price = (reserve + shop.cost) / 2.0
        return price, max(1e-9, (reserve - shop.cost) ** 2 / (4.0 * reserve)) if reserve > shop.cost else 1e-9

    def belief(self, obs: Observation, shop: Shop) -> tuple[list[float], list[float]]:
        """Means and precisions of the arms; the starting means are the model's own forecast."""
        if shop.id not in self._belief:
            reserve = self.reservation(obs)
            price, norm = self.reference(obs, shop)
            means = [
                max(0.0, 1.0 - m * price / reserve) * (m * price - shop.cost) / norm if reserve > 0 else 0.0
                for m in self.arms
            ]
            self._belief[shop.id] = (means, [1.0 / self.prior_spread**2] * len(self.arms))
        return self._belief[shop.id]

    def before_plan(self, obs: Observation) -> None:
        """Credit last tick's reward to the arm whose price was really in force."""
        for store_id, outcome in self.outcomes.items():
            anchor, belief = self._anchor.get(store_id), self._belief.get(store_id)
            if anchor is None or belief is None or outcome.shelf <= 0 or outcome.pool <= 0:
                continue
            price, norm, share = anchor
            means, weights = belief
            floor = 1.0 / self.prior_spread**2
            for index in range(len(weights)):  # old evidence fades towards the starting uncertainty
                weights[index] = max(floor, weights[index] * self.memory)
            if outcome.ran_out and outcome.sold < outcome.expected:
                continue  # the shelf, not the price, decided what was sold
            arm = min(range(len(self.arms)), key=lambda i: abs(self.arms[i] * price - outcome.price))
            pool = outcome.pool / self.demand_scale if self.demand_scale > 0 else outcome.pool
            reward = outcome.sold * (outcome.price - outcome.cost) / (pool * norm)
            gained = outcome.rating_after - outcome.rating_before
            horizon = self.rating_weight * self.ticks_left(obs)
            reward += gained * (1.0 - share) / max(1e-9, outcome.rating_before) * horizon
            seen = 1.0 / self.noise**2
            means[arm] = (means[arm] * weights[arm] + reward * seen) / (weights[arm] + seen)
            weights[arm] += seen

    def live_arms(self, obs: Observation, shop: Shop) -> list[int]:
        """Arms priced below the reservation price it works with. A shelf that sold nothing has
        shown that nobody pays more, so dearer arms are neither tried nor stocked for (which would
        mean no stock at all, and nothing to learn from). Never empty: the cheapest arm at least."""
        price, _ = self.reference(obs, shop)
        live = [index for index, arm in enumerate(self.arms) if arm * price < shop.reserve]
        return live or [0]

    def favourite(self, obs: Observation, shop: Shop) -> int:
        """Live arm with the best believed reward."""
        means, _ = self.belief(obs, shop)
        return max(self.live_arms(obs, shop), key=lambda i: means[i])

    def aim_price(self, obs: Observation, shop: Shop) -> int | None:
        if self.reservation(obs) <= 1:
            return None
        means, weights = self.belief(obs, shop)
        price, norm = self.reference(obs, shop)
        draws = [
            self.rng.gauss(mean, 1.0 / math.sqrt(weight)) for mean, weight in zip(means, weights, strict=True)
        ]
        arm = max(self.live_arms(obs, shop), key=lambda i: draws[i])
        self.played[shop.id] = arm
        self._anchor[shop.id] = (price, norm, shop.share)
        return self.clamp_price(max(math.ceil(shop.cost) + 1, round(self.arms[arm] * price)))

    def supply_target(self, obs: Observation, shop: Shop, aim: int) -> int:
        price, _ = self.reference(obs, shop)
        steady = max(math.ceil(shop.cost) + 1, round(self.arms[self.favourite(obs, shop)] * price))
        return min(shop.capacity, self.demand(shop, steady))


# --------------------------------------------------------------------------- 5. zone diversifier


class ZoneDiversifier(Operator):
    """Never puts two eggs in one basket: not two stores in one zone, not all supply at one supplier.

    Auction, at the final call only. A store is worth the customers it *adds* to what the team
    already holds. A second store in a zone it is already in mostly takes customers from its own
    first store, so it counts only the gain; a store in a zone it is not in, and above all a store
    that serves two zones, counts in full. It offers its budget in proportion to that gain (all of
    it for a store that adds as much as :attr:`full_quality` average stores), but never more than a
    share of what the gain should earn over what it could still get for nothing later. The budget
    is split evenly over the stores it may still take.

    Playing. Each order is split over the cheapest suppliers that have room, at most
    :attr:`supplier_part` of it from one, so that a supplier that fills up or a queue that does
    not move never empties a shelf. It keeps a full tick of stock in reserve and prices for the
    long run."""

    name = "zone_diversifier"
    description = "Values a store by the customers it adds to its portfolio (no second store in a zone, two-zone stores first) and splits every order over several suppliers."

    #: A store adding this many average stores' customers gets the whole budget.
    full_quality = 1.6
    #: Share of what the added customers should earn that it pays at most.
    value_share = 0.5
    #: Largest part of one order placed with a single supplier while others have room.
    supplier_part = 0.6
    buffer_ticks = 1.0
    queue_patience = 0
    rating_drive = 1.0

    def own_stores_in(self, obs: Observation, zone: ZoneInfo, store_id: int | None) -> int:
        """Stores of this team in ``zone``: owned, or led in a round that is still open."""
        leading = {r.store_id for r in obs.open_rounds if r.leader == obs.me}
        return sum(
            1
            for sid in zone.store_ids
            if sid != store_id and sid in obs.stores and (obs.stores[sid].owner == obs.me or sid in leading)
        )

    def added_customers(self, obs: Observation, rnd: RoundInfo) -> float:
        """Customers the store on offer adds to the team's total once the auction is over."""
        zones = self.round_zones(obs, rnd)
        if not zones:
            return self.average_customers(obs)
        odds = self.owner_odds(obs)
        total = 0.0
        for zone in zones:
            ours = self.own_stores_in(obs, zone, rnd.store_id)
            led = sum(
                1
                for r in obs.open_rounds
                if r.leader == obs.me and r.store_id in zone.store_ids and r.store_id != rnd.store_id
            )
            # zone_rivals counts every owned store but the one on offer, ours included; stores we
            # only lead are still unsold there and count with the odds.
            others = max(0.0, self.zone_rivals(obs, zone, rnd.store_id, odds) - (ours - led) - led * odds)
            with_it = zone.population * (ours + 1) / (ours + 1 + others)
            without = zone.population * ours / (ours + others) if ours else 0.0
            total += with_it - without
        return total

    def bid_for(self, obs: Observation, rnd: RoundInfo, *, final: bool, held: int, cash: int) -> float | None:
        rules = obs.auction
        if not final or rules is None:
            return None
        slots = max(1, rules.max_stores_per_team - held)
        amount = self.limit(obs, rnd, held, cash, customers=self.added_customers(obs, rnd), share=1.0 / slots)
        rescue = self.rescue_bid(obs, rnd, held, cash)
        if rescue is not None:
            amount = max(amount, rescue)
        return amount if amount >= rules.min_bid else None

    def appeal(self, obs: Observation, rnd: RoundInfo, amount: int) -> float:
        return self.store_worth(obs, self.added_customers(obs, rnd)) - amount

    def place(
        self,
        obs: Observation,
        shop: Shop,
        qty: int,
        budget: int,
        claimed: dict[int, int],
        held: dict[int, int],
        share: float,
        length: int | None,
    ) -> list[SubmitContract]:
        """The order in two parts for two suppliers; what the second cannot take goes back to the first."""
        first = math.ceil(self.supplier_part * qty)
        out = super().place(obs, shop, first, budget, claimed, held, share, length)
        used = {o.supplier_id for o in out}
        rest = qty - sum(o.qty for o in out)
        spent = sum(o.cost for o in out)
        if rest <= 0 or budget - spent <= 0:
            return out
        others = [s for s in self.ladder(obs, shop) if s.id not in used]
        blocked = dict(claimed)
        for supplier_id in used:  # keep the second part away from the suppliers of the first
            blocked[supplier_id] = obs.suppliers[supplier_id].capacity
        if others:
            second = super().place(obs, shop, rest, budget - spent, blocked, held, share, length)
            for o in second:
                claimed[o.supplier_id] = claimed.get(o.supplier_id, 0) + o.qty
            out.extend(second)
            rest -= sum(o.qty for o in second)
            spent += sum(o.cost for o in second)
        if rest >= max(1, math.floor(self.min_chunk_share * qty)) and budget - spent > 0:
            out.extend(super().place(obs, shop, rest, budget - spent, claimed, held, share, length))
        return out


# --------------------------------------------------------------------------- 6. supply ladder


class SupplyLadder(Operator):
    """Supply first, price second: what is guaranteed to arrive is what gets sold.

    Playing. It wants the cheap suppliers for as long as possible and never wants to stand in
    their queue with an empty shelf. So (1) it offers a small premium at every supplier priced
    within :attr:`cheap_band` of the cheapest, which puts its requests ahead of all list-price
    ones; (2) a large order is cut into :attr:`rungs` contracts of graded length, so that from
    then on only a part of its supply comes up for renewal at a time; (3) a request that has to
    wait gets a second tick before it is moved, because with the premium it is first in line when
    room opens, and a full tick of stock covers the gap; (4) it contracts somewhat more than the
    demand at its long-run price, and then sets the price at which customers take what is
    contracted to arrive (stock beyond its reserve is sold off the same way).

    Auction. It likes to know early what it owns: it opens every round that nobody has entered
    with a firm bid, :attr:`opening` of its limit, and offers the whole limit at the final call if
    somebody went higher. The limit is its budget in proportion to the store's quality, capped by
    a share of what the store should earn beyond the one it could still get for nothing. Only
    where stores are short for the teams does it wait for the final call like everybody else: a
    bid on show can be topped but not raised."""

    name = "supply_ladder"
    description = "Locks the cheap suppliers with a premium and a ladder of staggered contracts, then prices to sell exactly what is contracted to arrive; opens rounds with a firm bid."

    #: Contracts of graded length a large order is cut into (each of at least :attr:`min_rung` units).
    rungs = 3
    min_rung = 2
    #: Stock beyond the reserve is put up for sale over this many ticks.
    selloff_ticks = 3
    #: An order is "large" when it exceeds this multiple of the supply that stays in place.
    split_above = 1.5
    #: Premium over the list price, as a share of it, at the cheap suppliers.
    premium = 0.04
    #: Suppliers within this share of the cheapest list price are the cheap ones.
    cheap_band = 0.08
    #: Supply contracted, as a multiple of the demand at the long-run price.
    hold_factor = 1.12
    #: Lowest price, as a multiple of unit cost.
    floor_margin = 0.12
    queue_patience = 2
    #: Auction: opening bid as a share of the limit.
    opening = 0.7
    store_share = 0.6
    #: It keeps the cash that long contracts for every store need from the first tick on: this
    #: many ticks of supply, up to half of what it has.
    reserve_ticks = 10.0
    reserve_cap = 0.5
    buffer_ticks = 1.0

    def is_cheap(self, obs: Observation, supplier: SupplierInfo) -> bool:
        return supplier.price <= self.cheapest_price(obs) * (1.0 + self.cheap_band)

    def extra_for(self, obs: Observation, supplier: SupplierInfo) -> int:
        if not (self.is_cheap(obs, supplier) or self.crowded(obs, supplier.id)):
            return 0
        return min(MAX_OFFERED_PRICE - supplier.price, max(1, round(self.premium * supplier.price)))

    def entry_price(self, obs: Observation) -> float:
        cheapest = self.cheapest_price(obs)
        return float(cheapest + max(1, round(self.premium * cheapest))) if cheapest > 0 else 0.0

    def bid_for(self, obs: Observation, rnd: RoundInfo, *, final: bool, held: int, cash: int) -> float | None:
        rules = obs.auction
        if rules is None or (not final and (rnd.high_bid > 0 or self.squeeze(obs) > 0)):
            return None  # where stores are short it keeps its hand hidden until the final call
        rescue = self.rescue_bid(obs, rnd, held, cash) if final else None
        limit = self.limit(obs, rnd, held, cash)
        amount = limit if final else self.opening * limit
        if rescue is not None:
            amount = max(amount, rescue)
        return amount if amount >= rules.min_bid else None

    def aim_price(self, obs: Observation, shop: Shop) -> int | None:
        best = self.long_run_price(obs, shop, self.ticks_left(obs))
        if best is None:
            return None
        floor = math.ceil(shop.cost * (1.0 + self.floor_margin))
        want = self.supply_target(obs, shop, best)
        arriving = min(want, max(shop.pipeline, self.arriving_next(obs, shop.id)))
        spare = max(0, shop.stock - self.buffer_units(shop, want))  # stock beyond the reserve is for sale too
        units = arriving + spare // self.selloff_ticks
        if units <= 0:
            return best
        return min(best, max(floor, self.clearing_price(shop, units, floor)))

    def supply_target(self, obs: Observation, shop: Shop, aim: int) -> int:
        best = self.long_run_price(obs, shop, self.ticks_left(obs)) or aim
        return min(shop.capacity, math.ceil(self.hold_factor * self.demand(shop, best)))

    def place(
        self,
        obs: Observation,
        shop: Shop,
        qty: int,
        budget: int,
        claimed: dict[int, int],
        held: dict[int, int],
        share: float,
        length: int | None,
    ) -> list[SubmitContract]:
        """A large order becomes a ladder: equal parts with lengths of 1/1, 2/3, 1/3 ... of the
        longest affordable one (never below the shortest sensible length)."""
        ladder = self.ladder(obs, shop)
        top = self.horizon_cap(obs)
        large = qty > self.split_above * shop.pipeline and qty >= self.min_rung * self.rungs
        if length is not None or not large or not ladder or top is None:
            return super().place(obs, shop, qty, budget, claimed, held, share, length)
        offer = ladder[0].price + self.extra_for(obs, ladder[0])
        full = self.contract_length(obs, shop, qty, budget, offer)
        if full is None:
            return []
        out: list[SubmitContract] = []
        part = qty // self.rungs
        spent = 0
        for rung in range(self.rungs):
            units = qty - part * (self.rungs - 1) if rung == 0 else part
            ticks = max(min(self.min_duration, top), round(full * (self.rungs - rung) / self.rungs))
            new = super().place(obs, shop, units, budget - spent, claimed, held, share, ticks)
            spent += sum(o.cost for o in new)
            out.extend(new)
        return out


# --------------------------------------------------------------------------- 7. tit for tat


@dataclass(slots=True)
class _Feud:
    """Where a store stands with the other sellers of its zones."""

    #: Latest reading of what they charge (``None`` = never read).
    rivals: float | None = None
    #: Tick until which the store is at war (it is calm when that tick has passed).
    war_until: int = -1
    #: Price it holds while at war or climbing back (``None`` = its own price).
    level: float | None = None
    #: Wars so far: each new one lasts longer.
    strikes: int = 0


class TitForTat(Operator):
    """Never the first to cut a price, never slow to answer a cut.

    Playing. Left alone, it charges the one-tick profit price and spends nothing on rating. But it
    watches the other sellers of its zones: its own rating moves by a fulfilment term it can
    compute and a price term that depends on the zone's sales-weighted average price, so each
    tick's rating change tells it what they charged. If they went below its price by more than
    :attr:`tolerance`, it goes one step below *them* on the next tick, stays there for
    :attr:`war_ticks` (longer for every repeat, and again lower if they follow it down), and never
    below a floor over its cost. When the war has run its time it climbs back a step a tick, which
    is its offer of peace; a seller that undercuts the climb starts the next, longer war.

    Auction, at the final call only, in the same spirit: it pays what others have been paying.
    Its offer is the median of the latest closing prices, scaled to the quality of the store, plus
    a small step; while it holds nothing and stores run short, the dearest of them instead."""

    name = "tit_for_tat"
    description = "Charges the one-tick profit price until zone rivals undercut it (read from its own rating changes), then goes just below them for a while and climbs back; bids the going rate."

    #: A rival price below ours by more than this share is an attack.
    tolerance = 0.03
    #: How far below the rivals' price it answers.
    undercut = 0.03
    #: Ticks a war lasts after the latest attack, times the number of wars so far (up to :attr:`grudge`).
    war_ticks = 6
    grudge = 4
    #: Share of its own price it climbs per tick when a war is over.
    truce_step = 0.03
    #: Lowest price, as a multiple of unit cost.
    floor_margin = 0.1
    #: A rating change that would put the zone average above our price by this share of the
    #: average or more is no reading (the rules cap what a price can do to a rating).
    gap_limit = 0.9
    #: Our weight in the zone average is taken to lie within these bounds.
    weight_bounds = (0.05, 0.95)
    #: Auction: step over the going rate, and the going rate before any round has closed (share of budget).
    raise_share = 0.08
    opening_share = 0.45
    store_share = 0.6
    rating_drive = 0.0
    buffer_ticks = 0.75

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        #: State of the feud per store.
        self.feuds: dict[int, _Feud] = {}

    def bid_for(self, obs: Observation, rnd: RoundInfo, *, final: bool, held: int, cash: int) -> float | None:
        rules = obs.auction
        if not final or rules is None:
            return None
        rescue = self.rescue_bid(obs, rnd, held, cash)
        paid = sorted(b for b in obs.closing_bids[-self.recent_rounds :] if b > 0)
        if not paid:
            going = self.opening_share * self.budget_for(obs, held, cash)
        elif self.squeeze(obs) > 0:
            going = float(paid[-1])
        else:
            going = float(paid[len(paid) // 2])
        matched = going * self.quality(obs, rnd) * (1.0 + self.raise_share)
        amount = min(self.limit(obs, rnd, held, cash), matched)
        if rescue is not None:
            amount = max(amount, rescue)
        return amount if amount >= rules.min_bid else None

    def contested_weight(self, obs: Observation, shop: Shop) -> float:
        """Share of the store's demand that comes from zones it shares with another owned store."""
        store = obs.stores.get(shop.id)
        if store is None or not store.zone_ids or len(store.zone_ids) != len(shop.pools):
            return 0.0
        shared = 0
        for zone_id, pool in zip(sorted(store.zone_ids), shop.pools, strict=True):
            zone = obs.zones.get(zone_id)
            others = [
                obs.stores[i] for i in (zone.store_ids if zone else ()) if i != shop.id and i in obs.stores
            ]
            if any(o.owner is not None for o in others):
                shared += pool
        total = sum(shop.pools)
        return shared / total if total > 0 else 0.0

    def read_rivals(self, obs: Observation, shop: Shop, outcome: Outcome) -> float | None:
        """What the other sellers of the store's zones charged on the tick just played, from the
        part of its rating change that fulfilment does not explain. ``None`` when the rating
        carries no reading (nothing sold, rating at a bound, no shared zone)."""
        params = obs.params
        weight = self.contested_weight(obs, shop)
        scale = params.rating_delta_scale
        if outcome.sold <= 0 or weight <= 0 or scale <= 0:
            return None
        if not params.min_rating + 1e-9 < outcome.rating_after < params.max_rating - 1e-9:
            return None
        served = 1.0 if not outcome.ran_out else min(1.0, outcome.sold / max(1, outcome.expected))
        target = params.fulfillment_target
        fulfilment = (served - target) * (
            params.fulfillment_reward_scale if served >= target else params.stockout_penalty_scale
        )
        gap = (outcome.rating_after - outcome.rating_before - fulfilment) / (scale * weight)
        if abs(gap) < 1e-6:
            return float(outcome.price)  # nobody sold at another price
        if gap >= self.gap_limit:
            return None
        average = outcome.price / (1.0 - gap)
        # The average includes our own sales; the others' part of it weighs as their customers do.
        ours = min(self.weight_bounds[1], max(self.weight_bounds[0], shop.share))
        return max(1.0, average + (average - outcome.price) * ours / (1.0 - ours))

    def aim_price(self, obs: Observation, shop: Shop) -> int | None:
        nice = self.long_run_price(obs, shop, self.ticks_left(obs))
        if nice is None:
            return None
        floor = min(nice, math.ceil(shop.cost * (1.0 + self.floor_margin)))
        feud = self.feuds.setdefault(shop.id, _Feud())
        outcome = self.outcomes.get(shop.id)
        reading = self.read_rivals(obs, shop, outcome) if outcome is not None else None
        if reading is not None and outcome is not None:
            feud.rivals = reading
            if reading < outcome.price * (1.0 - self.tolerance):
                if feud.war_until < obs.tick:
                    feud.strikes += 1  # an attack in peace time: a new war
                feud.war_until = obs.tick + self.war_ticks * min(self.grudge, feud.strikes)
                feud.level = max(float(floor), reading * (1.0 - self.undercut))
        if feud.level is None:
            return nice
        if feud.war_until < obs.tick:
            feud.level += max(1.0, self.truce_step * nice)  # the war is over: climb back
            if feud.level >= nice:
                feud.level = None
                return nice
        return self.clamp_price(min(nice, max(floor, round(feud.level))))


# --------------------------------------------------------------------------- 8. scoreboard gambler


class ScoreboardGambler(Operator):
    """Plays the standings, not just the game.

    Auction, at the final call only. The standings show every team's cash, and the map shows who
    still has room for a store, so it knows the purse of every rival that can still bid. After
    each round it notes what share of his purse the winner paid. Its offer is the richest
    remaining rival purse times the largest such share seen lately, scaled to the quality of the
    store, plus a step: enough to beat rivals that behave as the recent winners did, and next to
    nothing once the rivals left are broke or full. It never offers more than its limit (cash and
    value, as for every opponent here) or more than one credit above what the richest rival could
    pay at all.

    Playing. Its rank decides how much risk it takes. Behind, it has nothing to protect: it gives
    up more margin for rating, signs the longest contracts and keeps little stock and little cash
    idle. In front, it protects the lead: prices near the one-tick profit price, shorter contracts,
    a thicker buffer and cash in hand. The rank is smoothed, so one tick's reshuffle changes nothing."""

    name = "scoreboard_gambler"
    description = "Sizes bids from the cash rivals with open slots still hold and the share of it recent winners paid; takes more risk the further behind it is in the standings."

    #: Winners' payments (as a share of their cash) that count as recent.
    purse_window = 5
    #: Step over the predicted best rival bid, as a share of it.
    step = 0.08
    #: Before any round has closed, rivals are taken to stake this share of their cash.
    opening_share = 0.45
    store_share = 0.8
    #: Weight of the latest standings in the smoothed rank.
    smoothing = 0.2
    #: Rating drive when leading and when last (in between by rank).
    drive_range = (0.3, 1.6)
    #: Share of the longest sensible contract it signs when leading (the longest when last).
    safe_length = 0.5
    #: Stock buffer in ticks of demand when leading and when last.
    buffer_range = (1.25, 0.5)
    #: Share of cash one decision may commit when leading and when last.
    cash_range = (0.6, 0.95)

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._purses: dict[str, int] = {}
        self._seen_closed = 0
        self._paid_shares: list[float] = []
        #: Smoothed share of the other teams that are ahead of us (0 = leading, 1 = last).
        self.behind = 0.5

    # ------------------------------------------------------------------ auction

    def note_winners(self, obs: Observation) -> None:
        """Record what share of his cash each new winner paid, then photograph all purses."""
        if obs.rounds_closed != self._seen_closed:
            for store_id, price in list(obs.closing_prices.items())[self._seen_closed :]:
                store = obs.stores.get(store_id)
                purse = self._purses.get(store.owner) if store is not None and store.owner else None
                if purse and price > 0 and store is not None and store.owner != obs.me:
                    self._paid_shares.append(min(1.0, price / purse))
            del self._paid_shares[: -self.purse_window]
            self._seen_closed = obs.rounds_closed
        self._purses = {s.team: s.balance for s in obs.standings}

    def richest_rival(self, obs: Observation) -> int:
        """Cash of the richest other team that may still take a store."""
        rules = obs.auction
        if rules is None:
            return 0
        owned: dict[str, int] = {}
        for store in obs.stores.values():
            if store.owner is not None:
                owned[store.owner] = owned.get(store.owner, 0) + 1
        purses = [
            s.balance
            for s in obs.standings
            if s.team != obs.me and owned.get(s.team, 0) < rules.max_stores_per_team
        ]
        return max(purses, default=0)

    def bid_for(self, obs: Observation, rnd: RoundInfo, *, final: bool, held: int, cash: int) -> float | None:
        rules = obs.auction
        if rules is None:
            return None
        self.note_winners(obs)
        if not final:
            return None
        rescue = self.rescue_bid(obs, rnd, held, cash)
        limit = self.limit(obs, rnd, held, cash)
        richest = self.richest_rival(obs) if obs.standings else rules.starting_balance
        staked = max(self._paid_shares) if self._paid_shares else self.opening_share
        predicted = richest * staked * self.quality(obs, rnd)
        amount = min(limit, predicted * (1.0 + self.step) + 1.0, richest + 1.0)
        if rnd.high_bid + 1 <= min(limit, richest + 1.0):
            amount = max(amount, rnd.high_bid + 1.0)  # somebody showed more than expected: one credit above
        if rescue is not None:
            amount = max(amount, rescue)
        return amount if amount >= rules.min_bid else None

    # ------------------------------------------------------------------ risk by rank

    def before_plan(self, obs: Observation) -> None:
        mine = next((s.score for s in obs.standings if s.team == obs.me), None)
        others = [s.score for s in obs.standings if s.team != obs.me]
        if mine is None or not others:
            return
        ahead = sum(1 for score in others if score > mine) / len(others)
        self.behind += self.smoothing * (ahead - self.behind)

    def between(self, bounds: tuple[float, float]) -> float:
        """Value between ``bounds`` (when leading, when last) for the present rank."""
        return bounds[0] + (bounds[1] - bounds[0]) * min(1.0, max(0.0, self.behind))

    def aim_price(self, obs: Observation, shop: Shop) -> int | None:
        return self.long_run_price(obs, shop, self.ticks_left(obs), self.between(self.drive_range))

    def buffer_units(self, shop: Shop, want: int) -> int:
        room = shop.capacity - math.ceil((1.0 + self.shelf_headroom) * want)
        return max(0, min(math.ceil(self.between(self.buffer_range) * want), room))

    def contract_length(self, obs: Observation, shop: Shop, qty: int, budget: int, price: int) -> int | None:
        longest = self.horizon_cap(obs)
        if longest is None:
            return None
        wanted = round(longest * self.between((self.safe_length, 1.0)))
        affordable = budget // max(1, qty * price)
        short = min(self.min_duration, longest)
        return max(short, min(longest, wanted, affordable))

    def buy(self, obs: Observation, wants: Sequence[tuple[Shop, int, int]], gone: set[int]) -> list[Action]:
        self.cash_share = self.between(self.cash_range)
        return super().buy(obs, wants, gone)


OPPONENTS: tuple[type[BaseOpponent], ...] = (
    KellyBidder,
    MinimaxRegret,
    PidController,
    BanditPricer,
    ZoneDiversifier,
    SupplyLadder,
    TitForTat,
    ScoreboardGambler,
)
