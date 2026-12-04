"""Opponents told apart by how they bid.

Two of them are the organizers' reference bot: once as shipped, defects included, and once as a
team typically leaves it after repairing what is obviously broken. The other five are auction
temperaments (jump, incremental, early, late, bargain hunting). Each of them also supplies and
prices in a way of its own, so a field built from them differs in kind and not only in numbers.

Like every opponent they see nothing but an :class:`~spicebot.core.model.Observation`. What they
keep between calls is what a real client would keep: which rounds they have acted on, which stores
they have priced, when a contract was first seen waiting in a supplier's queue.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence

from spicebot.api.contract import MAX_RETAIL_PRICE
from spicebot.core.model import (
    Action,
    AuctionRules,
    ContractInfo,
    Observation,
    OwnStore,
    RoundInfo,
    SetPrice,
    SubmitContract,
)
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.strategy.forecast import total_willing

#: How many of the latest closing prices count as evidence of what winning costs right now.
_RECENT_ROUNDS = 5
#: Shortest contract worth cutting down to when cash is short: of three paid ticks two deliver.
_SHORTEST = 3

# --------------------------------------------------------------------------- auction arithmetic


def _position(obs: Observation, rnd: RoundInfo) -> tuple[AuctionRules, int, int] | None:
    """``(rules, stores held, free cash)`` for a bid on ``rnd``, or ``None`` if no further store fits.

    Rounds this team leads elsewhere count as stores it is about to own, and their high bids as cash
    already spent: in a parallel batch the server reserves neither, so the bidder has to."""
    rules = obs.auction
    if rules is None:
        return None
    leading = [r for r in obs.open_rounds if r.leader == obs.me and r.round_id != rnd.round_id]
    held = len(obs.my_store_ids) + len(leading)
    if held >= rules.max_stores_per_team:
        return None
    return rules, held, max(0, obs.balance - sum(r.high_bid for r in leading))


def _working_capital(obs: Observation, stores: int, ticks: float) -> int:
    """Cash to keep back for supply: ``ticks`` of an average store's purchases, for ``stores`` stores.

    An average store has the map's population spread over the stores that can find an owner and
    sells at the one-tick best price, where (k - 1) / 2k of the demand pool buys."""
    rules = obs.auction
    if rules is None or not obs.stores:
        return 0
    ownable = min(len(obs.stores), max(1, obs.team_count) * rules.max_stores_per_team)
    population = sum(z.population for z in obs.zones.values())
    k = obs.params.demand_elasticity_k
    buying = (k - 1.0) / (2.0 * k) if k > 1 else 0.0
    units = population / max(1, ownable) * obs.params.demand_per_customer * buying
    return math.ceil(ticks * units * obs.wholesale_mean * stores)


def _profit_per_customer(obs: Observation) -> float:
    """Profit one customer brings per tick at the one-tick best price when a unit costs the mean
    supplier price ``c``.

    A customer buys ``d * (1 - p / R)`` units at price ``p`` (``R`` is the reservation price), so
    the best price is ``(R + c) / 2`` and the profit there ``d * (R - c)^2 / 4R``."""
    cost, reserve = obs.wholesale_mean, BaseOpponent.reservation(obs)
    if cost <= 0 or reserve <= cost:
        return 0.0
    return obs.params.demand_per_customer * (reserve - cost) ** 2 / (4.0 * reserve)


def _customers(obs: Observation, rnd: RoundInfo) -> float:
    """Customers the store on offer can expect once the auction is over.

    ``BaseOpponent.expected_customers`` splits a zone among the stores owned right now, so early in
    an auction every store looks like a monopoly. Here a store still to be auctioned also counts as
    a rival, weighted by the chance that it finds an owner at all (the rivals' open slots over the
    stores still to come). With unknown zones: an average store's share of the population."""
    by_name = {z.name: z for z in obs.zones.values()}
    to_come = max(1, len(obs.stores) - len(obs.auctioned_store_ids) - 1)
    fill = min(1.0, BaseOpponent.rival_open_slots(obs) / to_come)
    total = 0.0
    for name in rnd.zone_names:
        zone = by_name.get(name)
        if zone is None:
            continue
        rivals = 0.0
        for sid in zone.store_ids:
            other = obs.stores.get(sid)
            if sid == rnd.store_id or other is None:
                continue
            if other.owner is not None:
                rivals += 1.0
            elif sid not in obs.auctioned_store_ids:
                rivals += fill
        total += zone.population / (1.0 + rivals)
    if total > 0:
        return total
    return sum(z.population for z in obs.zones.values()) / max(1, len(obs.stores))


def _store_value(obs: Observation, rnd: RoundInfo, assumed_ticks: int) -> float:
    """Profit the store on offer should earn over the game; ``assumed_ticks`` stands in for the
    game length while that is unknown."""
    ticks = obs.playing_ticks if obs.playing_ticks is not None else assumed_ticks
    return _customers(obs, rnd) * _profit_per_customer(obs) * max(0, ticks)


def _running_out(obs: Observation, last_rounds: int) -> bool:
    """True when a team without a store can no longer count on getting one later: only a few rounds
    are still to come, or fewer than there are teams still without a store."""
    to_come = BaseOpponent.rounds_to_come(obs)
    owners = {s.owner for s in obs.stores.values() if s.owner is not None}
    return to_come < last_rounds or to_come < obs.team_count - len(owners)


def _last_chance_bid(
    obs: Observation, rnd: RoundInfo, rules: AuctionRules, ceiling: float, markup: float
) -> float:
    """Offer for a store that must not be missed: above what the latest rounds closed at, which is
    the evidence of what rivals pay in the final moments, and never above ``ceiling``."""
    paid = max(obs.closing_bids[-_RECENT_ROUNDS:], default=0)
    return min(ceiling, max(rules.min_bid, rnd.high_bid + 1, math.ceil(markup * paid)))


# --------------------------------------------------------------------------- shelf arithmetic


def _shops(obs: Observation) -> list[tuple[int, OwnStore]]:
    """Own stores the observation has shelf data for (a store just won may not have any yet)."""
    return [(sid, obs.own[sid]) for sid in obs.my_store_ids if sid in obs.own]


def _closed_shop(bot: BaseOpponent, obs: Observation) -> list[SetPrice]:
    """A price nobody pays for every store won so far, so that no shelf opens the game empty and
    priced to sell (nothing can be delivered before the second tick)."""
    closed = bot.closed(obs)
    return [action for sid, _ in _shops(obs) for action in bot.set_price(obs, sid, closed)]


def _blind_price(obs: Observation, unit_cost: float) -> int:
    """Price for stock whose demand cannot be sized: halfway between cost and the reservation price,
    which is the one-tick optimum of a linear demand curve whatever the number of customers."""
    reserve = BaseOpponent.reservation(obs)
    if reserve <= 0:
        return BaseOpponent.closed(obs)
    return BaseOpponent.clamp_price((reserve + unit_cost) / 2.0)


def _shelf_price(
    bot: BaseOpponent, obs: Observation, store_id: int, stock: int, unit_cost: float, best: int | None
) -> int:
    """One-tick profit price for the stock that will be on the shelf; a closed shop if there is none.

    ``best`` is that price without a stock limit (``None`` if demand cannot be sized). With enough
    on the shelf for all it sells the limit does not bind, and the search need not be repeated."""
    if stock <= 0:
        return bot.closed(obs)
    if best is None:
        return _blind_price(obs, unit_cost)
    if stock >= bot.willing(obs, store_id, best):
        return best
    price = bot.profit_price(obs, store_id, unit_cost, stock)
    return price if price is not None else best


def _clearing_price(obs: Observation, pools: Sequence[int], stock: int, floor: int) -> int:
    """Lowest price from ``floor`` up at which customers want no more than ``stock`` units."""
    reserve = BaseOpponent.reservation(obs)
    if reserve <= 0:
        return floor  # no demand curve to work with
    low, high = floor, max(floor, math.ceil(reserve))  # at the reservation price nobody buys
    while low < high:
        middle = (low + high) // 2
        if total_willing(pools, middle, obs.params, obs.wholesale_mean) <= stock:
            high = middle
        else:
            low = middle + 1
    return low


def _waiting_room(obs: Observation, skip: set[int]) -> dict[int, int]:
    """Supplier capacity this team's own queued contracts will take when they activate."""
    room: dict[int, int] = {}
    for c in obs.contracts:
        if not c.active and c.id not in skip:
            room[c.supplier_id] = room.get(c.supplier_id, 0) + c.qty
    return room


def _fair_claims(obs: Observation, appetite: float, skip: set[int]) -> dict[int, int]:
    """What ``BaseOpponent.order`` should treat as taken at each supplier, so that this team never
    holds more than its share of that supplier's capacity.

    The share is the team's part of all owned stores, times ``appetite``. Everybody wants the
    cheapest supplier, and a request for more than one's part of it mostly buys a place in the
    queue; a modest slice fits into room that large requests cannot use. Own contracts that are
    still waiting count toward the share and toward the room."""
    owned = sum(1 for s in obs.stores.values() if s.owner is not None)
    share = min(1.0, appetite * len(obs.my_store_ids) / max(1, owned))
    held: dict[int, int] = {}
    waiting = _waiting_room(obs, skip)
    for c in obs.contracts:
        if c.id not in skip:
            held[c.supplier_id] = held.get(c.supplier_id, 0) + c.qty
    claims: dict[int, int] = {}
    for s in obs.suppliers.values():
        allowed = math.floor(s.capacity * share) - held.get(s.id, 0)
        claims[s.id] = s.free - max(0, min(s.free - waiting.get(s.id, 0), allowed))
    return claims


def _contract_length(bot: BaseOpponent, obs: Observation, wanted: int | None = None) -> int | None:
    """Contract length to sign now: ``wanted`` ticks, or the longest the server allows.

    ``BaseOpponent.legal_duration`` stops at the end of a game whose length was announced. When the
    length is only a lower bound, commitments are kept inside it and stay short once it has passed,
    because whatever is still running when the game ends is paid back with a penalty."""
    length = bot.legal_duration(obs, wanted)
    if length is not None and obs.playing_ticks is not None and not obs.playing_ticks_exact:
        length = min(length, max(_SHORTEST, obs.playing_ticks + 1 - obs.tick))
    return length


def _buy(
    bot: BaseOpponent,
    obs: Observation,
    store_id: int,
    qty: int,
    *,
    least: int,
    duration: int,
    budget: int,
    claimed: dict[int, int],
    extra: int = 0,
) -> list[SubmitContract]:
    """Contracts for ``qty`` units per tick within ``budget``, from the cheapest suppliers with room.

    Nothing is ordered for a gap below ``least`` units (small gaps come and go with the ratings),
    and slivers of an order are not placed: a team may sign only so many contracts in a game.
    Contracts are prepaid in full, so when the money does not reach for ``duration`` ticks the length
    is cut before the quantity: a shelf supplied in full for a few ticks earns the next contract."""
    ladder = bot.by_price(obs)
    if qty < max(1, least) or budget <= 0 or not ladder:
        return []
    per_tick = qty * (ladder[0].price + max(0, extra))
    if per_tick * duration > budget:
        duration = max(min(_SHORTEST, duration), min(duration, budget // max(1, per_tick)))
    return bot.order(
        obs,
        store_id,
        qty,
        duration=duration,
        budget=budget,
        extra=extra,
        claimed=claimed,
        min_chunk=max(1, qty // 10),
    )


def _paid_per_unit(obs: Observation, store_id: int, duration: int | None) -> float:
    """What a delivered unit costs on this store's live contracts, each spread over its own D - 1
    deliveries (``BaseOpponent.unit_cost`` assumes every contract runs for the maximum length).
    Without contracts: the cheapest list price at the length about to be ordered."""
    live = BaseOpponent.contracts_for(obs, store_id)
    delivered = sum(c.qty * max(1, c.duration - 1) for c in live)
    if delivered:
        return sum(c.price * c.qty * c.duration for c in live) / delivered
    length = duration or obs.max_contract_duration or 2
    return BaseOpponent.cheapest_price(obs) * length / max(1, length - 1)


# --------------------------------------------------------------------------- 1. the reference bot


class ReferenceNaive(BaseOpponent):
    """The organizers' Go reference bot (``playbot``), ported with its defects.

    Auction. It bids a fraction of its balance, or one more than the high bid when that fraction
    does not beat it. The real bot reads its balance once, in the lobby, where it is still 0, so
    out of the box it bids 1 on a fresh round and ``high + 1`` otherwise, whatever the price has
    reached (``knows_balance=True`` is a bot that learned its balance, for instance by connecting
    after the auction began). After one accepted bid it never bids again, even when outbid: its
    count of pending wins is never reset. A refused attempt leaves no trace: the next event it can
    answer gets a fresh bid.

    It acts on auction events and nothing else, and it never repeats a reaction. Two consequences.
    The simulator's final call is not an event, and on the real server its answer to a last-moment
    change arrives after the deadline, so by default it stays silent there (``acts_on_final_call``).
    And the event that follows its own attempt reaches it while its bid cooldown is still running
    (wherever the cooldown is longer than a poll interval): the server refuses that reaction, so
    the port lets its next call for every round open at the time pass without a bid. This is why
    several reference bots share the stores at one credit each instead of outbidding one another
    (experiment E4). An observation cannot show a bid that was accepted and outbid before the next
    publication; the real bot would stop after it, the port bids again.

    Playing. It supplies only its first store, with one fixed-size contract at list price from the
    supplier with the lowest id, cheapest or not, for a fixed length that is never checked against
    the server's limit: where the limit is lower every request is refused and the bot never trades.
    It prices a store once, at a fixed markup on that supplier's price, and only after it has seen
    a live contract for it; it never prices during the auction.

    Timing. The real bot decides when a ``tick`` event arrives, before that tick's ``market`` and
    ``contracts`` events have been applied, and the server shows a new contract only with the next
    tick. So its view of its own stores and contracts is one tick old (``stale_view``): it does
    nothing before the second tick, orders a second contract on the tick after each order, and sets
    its price a tick late, which gives the first delivery away at price 0. The reference bots of
    experiment E8 (organizers' server, 50 ticks, contracts of 5 ticks) did exactly this, and the
    port reproduces their ledger to the credit: 14 contracts in pairs, a price from the fourth tick
    on, 550 of 560 delivered units paid for. ``stale_view=False`` gives the bot as its source reads:
    one contract at a time, priced before the first delivery.
    """

    name = "reference_naive"
    description = "Organizers' reference bot as shipped: one bid of high + 1, 10 units a tick for one store, defects kept."

    def __init__(
        self,
        rng: random.Random,
        *,
        knows_balance: bool = False,
        bid_multiplier: float = 0.3,
        price_margin: float = 1.2,
        contract_qty: int = 10,
        contract_duration: int = 20,
        stale_view: bool = True,
        acts_on_final_call: bool = False,
    ) -> None:
        super().__init__(rng)
        self.knows_balance = knows_balance
        self.bid_multiplier = bid_multiplier
        self.price_margin = price_margin
        self.contract_qty = contract_qty
        self.contract_duration = contract_duration
        self.stale_view = stale_view
        self.acts_on_final_call = acts_on_final_call
        self._bid_accepted = False
        self._deaf: set[int] = set()  # rounds whose next event falls inside its bid cooldown
        self._priced: set[int] = set()
        self._viewed_tick = -1
        self._latest: tuple[tuple[int, ...], tuple[ContractInfo, ...]] | None = None
        self._previous: tuple[tuple[int, ...], tuple[ContractInfo, ...]] | None = None

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        rules = obs.auction
        leads = rnd.leader == obs.me or any(r.leader == obs.me for r in obs.open_rounds)
        if leads or obs.my_store_ids:
            self._bid_accepted = True  # the only ways an observation can show that a bid went through
        if rules is None or self._bid_accepted or (final and not self.acts_on_final_call):
            return None
        if rnd.round_id in self._deaf:
            self._deaf.discard(rnd.round_id)
            return None  # answered inside its cooldown: refused by the server and never repeated
        balance = obs.balance if self.knows_balance else 0
        amount = int(balance * self.bid_multiplier)
        if amount <= rnd.high_bid:
            amount = rnd.high_bid + 1
        amount = max(1, amount)
        # It checks nothing itself. A bid the server would refuse changes nothing, so it is not sent.
        if self.legal_bid(obs, rnd, amount) != amount:
            return None
        if rules.bid_cooldown_ms > rules.poll_interval_ms:
            self._deaf = {rnd.round_id, *(r.round_id for r in obs.open_rounds)}
        return amount

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        view = self._view(obs)
        if view is None:
            return []
        stores, contracts = view
        if not stores:
            return []
        actions: list[Action] = []
        for sid in stores:
            if sid in self._priced:
                continue
            for c in contracts:
                supplier = obs.suppliers.get(c.supplier_id)
                if c.store_id != sid or supplier is None:
                    continue
                price = int(supplier.price * self.price_margin)
                if not 0 < price <= MAX_RETAIL_PRICE:
                    continue  # refused by the server: the store stays unpriced
                actions.append(SetPrice(sid, price))
                self._priced.add(sid)
                break
        if not contracts:  # one product on the map, so one live contract "covers" everything it sells
            actions.extend(self._contract(obs, stores[0]))
        return actions

    def _view(self, obs: Observation) -> tuple[tuple[int, ...], tuple[ContractInfo, ...]] | None:
        """Own stores and live contracts as the bot knows them when it decides."""
        fresh = (tuple(sorted(obs.own)), obs.contracts)
        if not self.stale_view:
            return fresh
        if obs.tick != self._viewed_tick:
            self._previous = self._latest
            # Before the first tick there has been no market event at all: the real bot does not
            # know yet that it owns a store.
            self._latest = fresh if obs.tick >= 1 else None
            self._viewed_tick = obs.tick
        return self._previous

    def _contract(self, obs: Observation, store_id: int) -> list[SubmitContract]:
        by_id = sorted(obs.suppliers.values(), key=lambda s: s.id)
        qty, length = self.contract_qty, self.contract_duration
        limit = obs.max_contract_duration
        if limit is not None and length > limit:
            # Every supplier refuses it for its length alone; one request stands for the round of them.
            chosen = by_id[:1]
        else:
            # After a refusal the real bot tries the next supplier, so the contract lands at the
            # first one that is neither too small for it nor too dear for its cash.
            chosen = [s for s in by_id if s.capacity >= qty and s.price * qty * length <= obs.balance][:1]
        return [SubmitContract(s.id, store_id, qty, s.price, length) for s in chosen]


# --------------------------------------------------------------------------- 2. the usual repair


class ReferenceFixed(BaseOpponent):
    """The reference bot after the repairs most teams make first.

    It knows its balance, keeps bidding until it holds the cap, signs contracts the server accepts
    for every store it owns, buys from the cheapest supplier that has room and prices a store as
    soon as it owns it. It also has the two repairs that a first test game against its own copies
    forces. It withdraws a contract that sits in a supplier's queue: the copies all rush the same
    supplier, and what does not fit expires with the money gone. And it does not renew while the
    shelf is still more than half full: a fixed quantity overflows a shelf that sells slowly.

    Everything else is still the reference bot: an event-driven auction with a fixed share of its
    balance and ``high + 1`` raises, a fixed quantity that ignores demand, and a fixed markup on
    the cheapest list price that ignores the demand curve, the supplier it really buys from and the
    tick every contract pays for without a delivery. It trades at a thin margin or at a loss.
    """

    name = "reference_fixed"
    description = "Reference bot after the obvious repairs: 30% opening bids up to the cap, quarter-shelf supply, fixed 1.2x price."

    def __init__(
        self,
        rng: random.Random,
        *,
        bid_share: float = 0.3,
        price_margin: float = 1.2,
        shelf_share: float = 0.25,
        full_shelf: float = 0.5,
        queue_patience: int = 2,
    ) -> None:
        super().__init__(rng)
        self.bid_share = bid_share
        self.price_margin = price_margin
        self.shelf_share = shelf_share
        self.full_shelf = full_shelf
        self.queue_patience = queue_patience
        self._opened: set[int] = set()
        self._priced: set[int] = set()
        self._queued_since: dict[int, int] = {}

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        rules = obs.auction
        if rules is None or final:
            return None  # event-driven like its parent: the deadline means nothing to it
        limit = int(obs.balance * self.bid_share)
        if rnd.round_id not in self._opened:
            self._opened.add(rnd.round_id)
            return self.legal_bid(obs, rnd, limit)
        again = max(rules.min_bid, rnd.high_bid + 1)
        return self.legal_bid(obs, rnd, again) if again <= limit else None

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        return self._price_new_stores(obs)

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        cancels = self.stale_queued(obs, self.queue_patience, self._queued_since)
        gone = {c.contract_id for c in cancels}
        actions: list[Action] = [*cancels, *self._price_new_stores(obs)]
        duration = self.legal_duration(obs)
        if duration is None:
            return actions
        budget = self.spare_cash(obs)
        claimed = _waiting_room(obs, gone)
        for sid, own in _shops(obs):
            # Two ticks ahead is where an order placed now starts to deliver, so this renews a
            # contract just in time for its successor to take over.
            target = max(1, int(own.capacity * self.shelf_share))
            short = target - self.pipeline(obs, sid, exclude=gone)
            if short < max(1, target // 10) or own.stock > self.full_shelf * own.capacity:
                continue
            new = self.order(
                obs,
                sid,
                short,
                duration=duration,
                budget=budget,
                claimed=claimed,
                min_chunk=max(1, short // 10),
            )
            budget -= sum(o.cost for o in new)
            actions.extend(new)
        return actions

    def _price_new_stores(self, obs: Observation) -> list[SetPrice]:
        """A fixed markup on the cheapest supplier's price, set once per store and never revisited."""
        base = self.cheapest_price(obs)
        prices: list[SetPrice] = []
        if base <= 0:
            return prices
        for sid, _ in _shops(obs):
            if sid not in self._priced:
                self._priced.add(sid)
                prices += self.set_price(obs, sid, max(1, int(base * self.price_margin)))
        return prices


# --------------------------------------------------------------------------- 3. jump bids


class JumpBidder(BaseOpponent):
    """Shows its whole hand the moment a round opens.

    Auction. On the first sight of a round it offers a large, randomly drawn share of its spendable
    cash (what is left after a few ticks of supply are set aside) and that is all it ever does for
    that round: outbid, it lets the store go; at the last moment it never bids. It does not judge
    the store either. The first stores to come up are the ones it goes for, until it holds the cap.

    Playing. Shelves are for filling: it keeps more arriving than it sells for as long as the
    surplus still fits on the shelf, and pays a small premium over list price so that its requests
    are served before everybody else's when a supplier fills up. That lets it ask the cheapest
    supplier for everything it wants. It sells at the one-tick profit price and closes an empty
    shelf.
    """

    name = "jump_bidder"
    description = "Opens each round with 40-60% of its spendable cash and never chases; overfills shelves at list price + 2."

    def __init__(
        self,
        rng: random.Random,
        *,
        low_share: float = 0.4,
        high_share: float = 0.6,
        reserve_ticks: float = 4.0,
        fill: float = 1.3,
        premium: int = 2,
        tolerance: float = 0.1,
        queue_patience: int = 1,
    ) -> None:
        super().__init__(rng)
        self.low_share = low_share
        self.high_share = high_share
        self.reserve_ticks = reserve_ticks
        self.fill = fill
        self.premium = premium
        self.tolerance = tolerance
        self.queue_patience = queue_patience
        self._offers: dict[int, int] = {}
        self._queued_since: dict[int, int] = {}

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        position = None if final else _position(obs, rnd)
        if position is None:
            return None
        _, held, cash = position
        spendable = max(0, cash - _working_capital(obs, held + 1, self.reserve_ticks))
        offer = self._offers.get(rnd.round_id)
        if offer is None:
            offer = math.floor(spendable * self.rng.uniform(self.low_share, self.high_share))
            self._offers[rnd.round_id] = offer
        elif rnd.high_bid >= offer:
            return None  # outbid, or beaten to it: it does not chase
        # Called again with the high bid still below its offer: the offer never reached the book.
        return self.legal_bid(obs, rnd, min(offer, spendable))

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        return _closed_shop(self, obs)

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        cancels = self.stale_queued(obs, self.queue_patience, self._queued_since)
        gone = {c.contract_id for c in cancels}
        claimed = _waiting_room(obs, gone)
        budget = self.spare_cash(obs)
        duration = _contract_length(self, obs)
        shops = _shops(obs)
        prices: list[SetPrice] = []
        orders: list[SubmitContract] = []
        for n, (sid, own) in enumerate(shops):
            cost = _paid_per_unit(obs, sid, duration)
            stock = self.stock_next(obs, sid)
            best = self.profit_price(obs, sid, cost)
            prices += self.set_price(obs, sid, _shelf_price(self, obs, sid, stock, cost, best))
            if best is None or duration is None:
                continue
            demand = self.willing(obs, sid, best)
            # The surplus piles up delivery after delivery, so it is sized to fit the shelf space
            # that one tick's sales do not need, over the whole life of the contract. And never
            # more than the shelf has room for right now: unsold stock outweighs any forecast.
            spare = max(0, own.capacity - max(0, stock - demand) - demand)
            extra = min(math.ceil((self.fill - 1.0) * demand), spare // max(1, duration - 1))
            wanted = min(own.capacity - own.stock, demand + extra)
            new = _buy(
                self,
                obs,
                sid,
                wanted - self.pipeline(obs, sid, exclude=gone),
                least=math.ceil(self.tolerance * demand),
                duration=duration,
                budget=budget // (len(shops) - n),
                claimed=claimed,
                extra=self.premium,
            )
            budget -= sum(o.cost for o in new)
            orders += new
        return [*cancels, *prices, *orders]


# --------------------------------------------------------------------------- 4. English auction


class IncrementalBidder(BaseOpponent):
    """Bids the way people do in an open ascending auction.

    Auction. It has a private valuation for every store: the customers the store can expect, times
    the profit a customer brings per tick at the one-tick best price, times the length of the game,
    and never more than a share of its cash. Whenever it is called and somebody else leads below
    that valuation, it raises by one increment. It never jumps and never goes above its valuation.

    Playing. It keeps incoming supply equal to what it sells at the one-tick profit price, and
    charges that price. It buys at list price, never more than its share of any one supplier.
    """

    name = "incremental_bidder"
    description = "English-auction bidder: raises by 5% of its valuation until the price reaches it; supply matches demand."

    def __init__(
        self,
        rng: random.Random,
        *,
        increment: float = 0.05,
        budget_share: float = 0.45,
        assumed_ticks: int = 40,
        appetite: float = 1.5,
        tolerance: float = 0.08,
        queue_patience: int = 1,
    ) -> None:
        super().__init__(rng)
        self.increment = increment
        self.budget_share = budget_share
        self.assumed_ticks = assumed_ticks
        self.appetite = appetite
        self.tolerance = tolerance
        self.queue_patience = queue_patience
        self._queued_since: dict[int, int] = {}

    def valuation(self, obs: Observation, rnd: RoundInfo) -> float:
        """The most this store is worth to it right now (0 when it cannot take another store)."""
        position = _position(obs, rnd)
        if position is None:
            return 0.0
        return min(_store_value(obs, rnd, self.assumed_ticks), self.budget_share * position[2])

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        rules = obs.auction
        value = self.valuation(obs, rnd)
        if rules is None or rnd.high_bid >= value:
            return None
        step = max(1, math.floor(self.increment * value))
        return self.legal_bid(obs, rnd, min(value, max(rules.min_bid, rnd.high_bid + step)))

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        return _closed_shop(self, obs)

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        cancels = self.stale_queued(obs, self.queue_patience, self._queued_since)
        gone = {c.contract_id for c in cancels}
        claimed = _fair_claims(obs, self.appetite, gone)
        budget = self.spare_cash(obs)
        duration = _contract_length(self, obs)
        shops = _shops(obs)
        prices: list[SetPrice] = []
        orders: list[SubmitContract] = []
        for n, (sid, own) in enumerate(shops):
            cost = _paid_per_unit(obs, sid, duration)
            stock = self.stock_next(obs, sid)
            best = self.profit_price(obs, sid, cost)
            prices += self.set_price(obs, sid, _shelf_price(self, obs, sid, stock, cost, best))
            if best is None or duration is None:
                continue
            demand = self.willing(obs, sid, best)
            # What stays on the shelf after the next tick's sales serves the tick after it, and
            # nothing is ordered that the shelf has no room for right now.
            wanted = min(own.capacity - own.stock, demand)
            new = _buy(
                self,
                obs,
                sid,
                wanted - self.pipeline(obs, sid, exclude=gone) - max(0, stock - demand),
                least=math.ceil(self.tolerance * demand),
                duration=duration,
                budget=budget // (len(shops) - n),
                claimed=claimed,
            )
            budget -= sum(o.cost for o in new)
            orders += new
        return [*cancels, *prices, *orders]


# --------------------------------------------------------------------------- 5. early and loud


class EarlyDominator(BaseOpponent):
    """Wants its stores first and its customers early.

    Auction. Its willingness to pay falls as the auction goes on. For a store in the first third of
    the rounds it will pay most of its spendable cash and says so at once: it bids that amount as
    soon as the round opens, and again whenever it is called while somebody else leads below it.
    After that it bids only at the final call and for much less; with a store already in hand it
    just tops the high bid, without one it offers all of that smaller amount. It never offers more
    than it expects the store to earn over the game.

    Playing. It front-loads. Before the first tick it signs contracts for all it expects to sell at
    its opening price, which is barely above what a unit costs it, and for as long as the server
    allows (shorter only if its cash does not reach: the quantity comes first). From there the
    price climbs in a straight line to the one-tick profit price, reached by the middle of the
    game, and supply follows the price it will be asking. With stock short it charges what clears
    the shelf, so the cheap opening never turns into unserved demand.
    """

    name = "early_dominator"
    description = "Pays up to 70% of spendable cash for a store in the first third of rounds; front-loads supply, ramps price up from cost."

    def __init__(
        self,
        rng: random.Random,
        *,
        early_phase: float = 1.0 / 3.0,
        early_share: float = 0.7,
        late_share: float = 0.3,
        late_floor: float = 0.08,
        step: float = 0.03,
        reserve_ticks: float = 8.0,
        assumed_ticks: int = 40,
        entry_margin: float = 0.05,
        ramp_ticks: int = 25,
        appetite: float = 2.5,
        tolerance: float = 0.08,
        queue_patience: int = 1,
    ) -> None:
        super().__init__(rng)
        self.early_phase = early_phase
        self.early_share = early_share
        self.late_share = late_share
        self.late_floor = late_floor
        self.step = step
        #: Twice what others keep: its opening price sells about twice the one-tick optimum.
        self.reserve_ticks = reserve_ticks
        self.assumed_ticks = assumed_ticks
        self.entry_margin = entry_margin
        self.ramp_ticks = ramp_ticks
        #: Its part of a supplier is larger than a store count suggests: the opening price sells more.
        self.appetite = appetite
        self.tolerance = tolerance
        self.queue_patience = queue_patience
        self._queued_since: dict[int, int] = {}

    def willingness(self, progress: float) -> float:
        """Share of its spendable cash it would pay for a store when ``progress`` of the rounds have closed."""
        if progress < self.early_phase:
            return self.early_share
        left = (1.0 - progress) / max(1e-9, 1.0 - self.early_phase)
        return self.late_floor + (self.late_share - self.late_floor) * max(0.0, min(1.0, left))

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        position = _position(obs, rnd)
        if position is None:
            return None
        rules, held, cash = position
        progress = obs.rounds_closed / max(1, len(obs.stores))
        early = progress < self.early_phase
        if not early and not final:
            return None
        spendable = max(0, cash - _working_capital(obs, held + 1, self.reserve_ticks))
        limit = min(self.willingness(progress) * spendable, _store_value(obs, rnd, self.assumed_ticks))
        if early or held == 0:
            return self.legal_bid(obs, rnd, limit)
        raised = max(rules.min_bid, rnd.high_bid + max(1, round(self.step * limit)))
        return self.legal_bid(obs, rnd, min(limit, raised))

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        return _closed_shop(self, obs)

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        cancels = self.stale_queued(obs, self.queue_patience, self._queued_since)
        gone = {c.contract_id for c in cancels}
        claimed = _fair_claims(obs, self.appetite, gone)
        budget = self.spare_cash(obs)
        duration = _contract_length(self, obs)  # the longest allowed; cut only where cash runs short
        shops = _shops(obs)
        prices: list[SetPrice] = []
        orders: list[SubmitContract] = []
        for n, (sid, own) in enumerate(shops):
            cost = _paid_per_unit(obs, sid, duration)
            stock = self.stock_next(obs, sid)
            pools = self.pools(obs, sid)
            best = self.profit_price(obs, sid, cost)
            if not pools or best is None:
                prices += self.set_price(obs, sid, _shelf_price(self, obs, sid, stock, cost, None))
                continue
            entry = min(best, math.ceil(cost * (1.0 + self.entry_margin)))
            asked = self._planned_price(obs, entry, best, obs.tick + 1)
            price = max(asked, _clearing_price(obs, pools, stock, entry)) if stock > 0 else self.closed(obs)
            prices += self.set_price(obs, sid, price)
            if duration is None:
                continue
            # A contract signed now delivers from two ticks ahead; size it for the price that will
            # be asked halfway through its deliveries.
            later = self._planned_price(obs, entry, best, obs.tick + 2 + (duration - 1) // 2)
            demand = total_willing(pools, later, obs.params, obs.wholesale_mean)
            unsold = max(0, stock - total_willing(pools, price, obs.params, obs.wholesale_mean))
            wanted = min(own.capacity - own.stock, demand)
            new = _buy(
                self,
                obs,
                sid,
                wanted - self.pipeline(obs, sid, exclude=gone) - unsold,
                least=math.ceil(self.tolerance * demand),
                duration=duration,
                budget=budget // (len(shops) - n),
                claimed=claimed,
            )
            budget -= sum(o.cost for o in new)
            orders += new
        return [*cancels, *prices, *orders]

    def _planned_price(self, obs: Observation, entry: int, best: int, tick: int) -> int:
        """Price asked at ``tick``: from ``entry`` in a straight line to ``best`` at mid-game."""
        span = obs.playing_ticks / 2.0 if obs.playing_ticks else float(self.ramp_ticks)
        return round(entry + (best - entry) * min(1.0, tick / max(1.0, span)))


# --------------------------------------------------------------------------- 6. late and quiet


class LatePatient(BaseOpponent):
    """Lets the others fight first.

    Auction. While more stores are still to come than its rivals could take even if every one of
    them filled up, it does not bid at all: stores will be left over and will go for next to
    nothing. It starts when that is no longer certain, or in the last quarter of the auction, and
    then only at the final call, topping the high bid by a small step up to a moderate limit.
    Storeless when stores are about to run out (a few rounds left, or fewer rounds than teams
    still without a store), it stops being careful: it offers its whole limit, more if recent
    rounds closed higher, up to nearly all of its cash.

    Playing. Small commitments: short contracts, for about 70% of what it could sell, at a price a
    little above the one-tick profit price for the stock it has.
    """

    name = "late_patient"
    description = "Stays out while stores are plentiful, then tops the high bid by small steps at the final call; short contracts, 70% supply."

    def __init__(
        self,
        rng: random.Random,
        *,
        late_phase: float = 0.75,
        first_share: float = 0.3,
        next_share: float = 0.2,
        step: float = 0.03,
        reserve_ticks: float = 4.0,
        last_chances: int = 3,
        last_chance_share: float = 0.9,
        last_chance_markup: float = 1.3,
        cover: float = 0.7,
        markup: float = 0.05,
        short_ticks: int = 3,
        cash_share: float = 0.5,
        appetite: float = 1.0,
        tolerance: float = 0.08,
        queue_patience: int = 1,
    ) -> None:
        super().__init__(rng)
        self.late_phase = late_phase
        self.first_share = first_share
        self.next_share = next_share
        self.step = step
        self.reserve_ticks = reserve_ticks
        self.last_chances = last_chances
        self.last_chance_share = last_chance_share
        self.last_chance_markup = last_chance_markup
        self.cover = cover
        self.markup = markup
        self.short_ticks = short_ticks
        self.cash_share = cash_share
        self.appetite = appetite
        self.tolerance = tolerance
        self.queue_patience = queue_patience
        self._queued_since: dict[int, int] = {}

    def waiting(self, obs: Observation, rnd: RoundInfo) -> bool:
        """True while it can afford to sit this round out."""
        position = _position(obs, rnd)
        if position is None:
            return True
        rules, held, _ = position
        if held == 0 and _running_out(obs, self.last_chances):
            return False
        if obs.rounds_closed / max(1, len(obs.stores)) >= self.late_phase:
            return False
        return self.rounds_to_come(obs) >= self.rival_open_slots(obs) + rules.max_stores_per_team - held

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        position = _position(obs, rnd) if final else None
        if position is None or self.waiting(obs, rnd):
            return None
        rules, held, cash = position
        spendable = max(0, cash - _working_capital(obs, held + 1, self.reserve_ticks))
        limit = (self.first_share if held == 0 else self.next_share) * spendable
        if held == 0 and _running_out(obs, self.last_chances):
            ceiling = self.last_chance_share * cash
            needed = _last_chance_bid(obs, rnd, rules, ceiling, self.last_chance_markup)
            return self.legal_bid(obs, rnd, min(ceiling, max(limit, needed)))
        raised = max(rules.min_bid, rnd.high_bid + max(1, round(self.step * limit)))
        return self.legal_bid(obs, rnd, min(limit, raised))

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        return _closed_shop(self, obs)

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        cancels = self.stale_queued(obs, self.queue_patience, self._queued_since)
        gone = {c.contract_id for c in cancels}
        claimed = _fair_claims(obs, self.appetite, gone)
        budget = math.floor(obs.balance * self.cash_share)
        # Short next to what the server allows, and never so short that most of the price is wasted.
        duration = _contract_length(self, obs, max(self.short_ticks, (obs.max_contract_duration or 0) // 3))
        reserve = self.reservation(obs)
        shops = _shops(obs)
        prices: list[SetPrice] = []
        orders: list[SubmitContract] = []
        for n, (sid, own) in enumerate(shops):
            cost = _paid_per_unit(obs, sid, duration)
            stock = self.stock_next(obs, sid)
            best = self.profit_price(obs, sid, cost)
            price = _shelf_price(self, obs, sid, stock, cost, best)
            dearer = price + max(1, round(self.markup * price))
            if stock > 0 and dearer < reserve:
                price = dearer
            prices += self.set_price(obs, sid, price)
            if best is None or duration is None:
                continue
            demand = self.willing(obs, sid, best)
            unsold = max(0, stock - self.willing(obs, sid, price))
            wanted = min(own.capacity - own.stock, math.ceil(self.cover * demand))
            new = _buy(
                self,
                obs,
                sid,
                wanted - self.pipeline(obs, sid, exclude=gone) - unsold,
                least=math.ceil(self.tolerance * demand),
                duration=duration,
                budget=budget // (len(shops) - n),
                claimed=claimed,
            )
            budget -= sum(o.cost for o in new)
            orders += new
        return [*cancels, *prices, *orders]


# --------------------------------------------------------------------------- 7. bargains only


class Opportunist(BaseOpponent):
    """Takes what nobody else wanted, in the auction and at the suppliers.

    Auction. It bids only at the final call and only on a store whose high bid is still a small
    fraction of what the store is worth to it, with one credit more. Worth to it is what the store
    should earn over the game, but never more than the share of its cash it would put into one
    store, so in a long game it does not mistake every store for a bargain. If it still owns nothing
    when stores are about to run out, it takes one at just above what recent rounds closed at.

    Playing. It buys only where a supplier has room right now, at list price, and only a slice of
    that room (one share per team in the game), so its requests activate instead of waiting. It lets
    the opening rush pass before its first order, because until then "free" capacity says nothing.
    It never pays a premium and never cancels; a contract that ends up queued anyway is not counted
    on. Whatever reaches the shelf is sold at the price that clears it, but not below the price
    leftover stock is booked at.
    """

    name = "opportunist"
    description = "Final-call bargain hunter (high bid + 1 on cheap stores); buys only spare supplier room, sells at the clearing price."

    def __init__(
        self,
        rng: random.Random,
        *,
        cheap: float = 0.1,
        budget_share: float = 0.45,
        assumed_ticks: int = 40,
        reserve_ticks: float = 4.0,
        last_chances: int = 3,
        last_chance_share: float = 0.8,
        last_chance_markup: float = 1.5,
        tolerance: float = 0.08,
    ) -> None:
        super().__init__(rng)
        self.cheap = cheap
        self.budget_share = budget_share
        self.assumed_ticks = assumed_ticks
        self.reserve_ticks = reserve_ticks
        self.last_chances = last_chances
        self.last_chance_share = last_chance_share
        self.last_chance_markup = last_chance_markup
        self.tolerance = tolerance

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        position = _position(obs, rnd) if final else None
        if position is None:
            return None
        rules, held, cash = position
        # Worth to it: what the store should earn, but never more than it would put into one store.
        value = min(_store_value(obs, rnd, self.assumed_ticks), self.budget_share * cash)
        if rnd.high_bid < self.cheap * value:
            spendable = cash - _working_capital(obs, held + 1, self.reserve_ticks)
            return self.legal_bid(obs, rnd, min(spendable, max(rules.min_bid, rnd.high_bid + 1)))
        if held == 0 and _running_out(obs, self.last_chances):
            ceiling = self.last_chance_share * cash
            return self.legal_bid(
                obs, rnd, _last_chance_bid(obs, rnd, rules, ceiling, self.last_chance_markup)
            )
        return None

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        return _closed_shop(self, obs)

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        waiting = {c.id for c in obs.contracts if not c.active}
        duration = _contract_length(self, obs) if obs.tick >= 1 else None
        budget = self.spare_cash(obs)
        # Room it leaves alone: all but its slice of what is free, plus what its own queued
        # contracts would take if they activated after all.
        slices = max(2, obs.team_count)
        claimed = {s.id: s.free - s.free // slices for s in obs.suppliers.values()}
        for supplier_id, qty in _waiting_room(obs, set()).items():
            claimed[supplier_id] = claimed.get(supplier_id, 0) + qty
        booked = max(1, self.cheapest_price(obs))  # what a leftover unit counts for in the score
        shops = _shops(obs)
        prices: list[SetPrice] = []
        orders: list[SubmitContract] = []
        for n, (sid, own) in enumerate(shops):
            cost = _paid_per_unit(obs, sid, duration)
            stock = self.stock_next(obs, sid)
            pools = self.pools(obs, sid)
            if stock > 0 and pools:
                price = _clearing_price(obs, pools, stock, booked)
            else:
                price = _shelf_price(self, obs, sid, stock, cost, None)
            prices += self.set_price(obs, sid, price)
            best = self.profit_price(obs, sid, cost)
            if best is None or duration is None:
                continue
            demand = self.willing(obs, sid, best)
            unsold = max(0, stock - self.willing(obs, sid, price))
            wanted = min(own.capacity - own.stock, demand)
            new = _buy(
                self,
                obs,
                sid,
                wanted - self.pipeline(obs, sid, exclude=waiting) - unsold,
                least=math.ceil(self.tolerance * demand),
                duration=duration,
                budget=budget // (len(shops) - n),
                claimed=claimed,
            )
            budget -= sum(o.cost for o in new)
            orders += new
        return [*prices, *orders]


OPPONENTS: tuple[type[BaseOpponent], ...] = (
    ReferenceNaive,
    ReferenceFixed,
    JumpBidder,
    IncrementalBidder,
    EarlyDominator,
    LatePatient,
    Opportunist,
)
