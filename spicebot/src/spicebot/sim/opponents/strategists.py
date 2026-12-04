"""Simulated opponents, group "strategists": the model-based and adversarial end of the field.

Seven strategies that differ in kind, not in tuning:

* :class:`BayesianEstimator` learns demand per customer and the reservation price from its own
  sales instead of trusting the announced parameters;
* :class:`LookaheadOptimizer` searches prices with an exact forward model of its sales and rating
  over a short horizon and squeezes the cost of supply;
* :class:`MonteCarloPlanner` samples (price, order) plans and scores them under random scenarios
  for what rivals charge;
* :class:`ZoneAverageFollower` reads the zone's average selling price out of its own rating and
  shadows it;
* :class:`MarketController` concentrates on zones it can dominate and hoards cheap supply;
* :class:`Contrarian` goes where the crowd is not: unbid stores, idle suppliers, the opposite side
  of the price trend;
* :class:`LeaderHunter` punishes last-moment bidders in the auction and whoever leads the
  standings afterwards.

Everything an opponent knows comes from the :class:`~spicebot.core.model.Observation` and from its
own memory of earlier observations and decisions. All arithmetic goes through
:mod:`spicebot.rules.formulas`; every threshold is a ratio applied to what the observation shows
(cash, supplier prices, reservation price, populations, shelf sizes), never a number that fits one
particular map.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from spicebot.core.model import (
    Action,
    CancelContract,
    Observation,
    RoundInfo,
    SetPrice,
    SubmitContract,
    SupplierInfo,
)
from spicebot.rules.formulas import (
    GameParams,
    allocate_stock,
    contract_refund,
    customers_for,
    demand_pool,
    fulfillment_delta,
    jround,
)
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.strategy.forecast import total_willing

#: One served zone as a store sees it: (population, summed rating of the other owned stores,
#: number of other owned stores).
ZoneRow = tuple[int, float, int]

#: Rating differences below this are floating-point noise, not a price signal.
_SIGNAL_EPS = 1e-9


# --------------------------------------------------------------------------- shared arithmetic


def zone_rows(obs: Observation, store_id: int) -> list[ZoneRow] | None:
    """The zones a store serves, ordered by zone id, or ``None`` if its membership is unknown."""
    store = obs.stores.get(store_id)
    if store is None or store.zone_ids is None:
        return None
    rows: list[ZoneRow] = []
    for zone_id in sorted(store.zone_ids):
        zone = obs.zones.get(zone_id)
        if zone is None:
            return None
        rating_sum, count = 0.0, 0
        for other_id in zone.store_ids:
            other = obs.stores.get(other_id)
            if other_id != store_id and other is not None and other.owner is not None:
                rating_sum += other.rating
                count += 1
        rows.append((zone.population, rating_sum, count))
    return rows


def customers_by_zone(rows: Sequence[ZoneRow], rating: float) -> list[int]:
    """Customers the store attracts from each of its zones at ``rating`` (exact server formula)."""
    return [customers_for(pop, rating, rating + rivals, count + 1) for pop, rivals, count in rows]


def rivals_price_from_average(
    average: float, price: int, sold: int, rival_pool: float, reserve: float
) -> float:
    """Average price of the *other* sellers, given the zone average that includes our own sales.

    The zone average is ``(price * sold + P * U) / (sold + U)``. The rivals' units ``U`` are not
    visible, but their customers are (ratings are public), so ``U = rival_pool * (1 - P / reserve)``
    when their shelves hold enough. That leaves one quadratic in ``P``; the root below the
    reservation price is the answer. Falls back to ``average`` when the equation has no such root.
    """
    if rival_pool <= 0 or reserve <= 0 or sold <= 0:
        return average
    shift = (price - average) * sold * reserve / rival_pool
    disc = (reserve - average) ** 2 + 4.0 * shift
    if disc < 0:
        return average
    root = ((average + reserve) - math.sqrt(disc)) / 2.0
    return root if 0 < root < reserve else average


def project(
    zones: Sequence[ZoneRow],
    rating: float,
    price: int,
    shelf: int,
    capacity: int,
    inflow: Sequence[int] | None,
    horizon: int,
    params: GameParams,
    reserve: float,
    rival_price: float | None,
) -> tuple[int, float, int, int]:
    """Play one store forward ``horizon`` ticks at a fixed ``price`` with the server's formulas.

    ``shelf`` is the stock when customers arrive on the first tick. ``inflow[i]`` is delivered
    before tick ``i + 2`` (units beyond ``capacity`` are lost); with ``inflow=None`` supply is
    assumed to follow demand, so every later tick starts with a full shelf. A tick that starts
    with an empty shelf is skipped: the store would be closed, with no sale and no penalty.

    The rating moves by the fulfilment term and by the price term against the zone average that
    results from our own sales at ``price`` and the rivals' sales at ``rival_price`` (their units
    follow from the customers we do not attract). Rivals' ratings and price are held fixed.
    Returns ``(units sold, final rating, final stock, units wasted)``.
    """
    per_customer = params.demand_per_customer
    fraction = max(0.0, 1.0 - price / reserve) if reserve > 0 else 1.0
    rival_fraction = 0.0
    if rival_price is not None and reserve > 0:
        rival_fraction = max(0.0, 1.0 - rival_price / reserve)
    target = params.fulfillment_target
    reward, penalty = params.fulfillment_reward_scale, params.stockout_penalty_scale
    scale = params.rating_delta_scale
    low, high = params.min_rating, params.max_rating
    stock, sold_total, wasted = shelf, 0, 0
    for tick in range(horizon):
        if tick > 0:
            if inflow is None:
                stock = capacity
            else:
                stock += inflow[tick - 1] if tick - 1 < len(inflow) else 0
                if stock > capacity:
                    wasted += stock - capacity
                    stock = capacity
        if stock <= 0:
            continue
        customers: list[int] = []
        demand: list[int] = []
        total = 0
        for pop, rivals, count in zones:
            whole = rating + rivals
            came = jround(pop * rating / whole) if whole > 0 else pop // (count + 1)
            pool = jround(came * per_customer)
            want = min(jround(pool * fraction), pool)
            customers.append(came)
            demand.append(want)
            total += want
        if total <= 0:
            continue
        sold = min(total, stock)
        served = sold / total
        delta = (served - target) * (reward if served >= target else penalty)
        if rival_fraction > 0.0 and scale > 0.0 and rival_price is not None:
            split = demand if sold == total else allocate_stock(stock, demand)
            for (pop, _, count), came, take in zip(zones, customers, split, strict=True):
                if count == 0 or take <= 0:
                    continue
                rival_units = (pop - came) * per_customer * rival_fraction
                if rival_units <= 0:
                    continue
                average = (price * take + rival_price * rival_units) / (take + rival_units)
                if average > 0:
                    delta += take / sold * scale * (average - price) / average
        rating = min(high, max(low, rating + delta))
        stock -= sold
        sold_total += sold
    return sold_total, rating, stock, wasted


# --------------------------------------------------------------------------- shared bookkeeping


@dataclass(slots=True)
class _Memo:
    """How a store was set up for the tick that follows a decision."""

    tick: int
    price: int
    shelf: int
    rating: float
    zones: list[ZoneRow] | None


@dataclass(frozen=True, slots=True)
class Outcome:
    """What one of our stores did on the tick that has just run, as far as we can tell."""

    tick: int
    price: int
    #: Stock that was on the shelf when customers arrived.
    shelf: int
    sold: int
    #: Customers attracted, summed over the store's zones (public data only).
    customers: int
    #: Number of zones served.
    zones: int
    #: Willing demand under ``obs.params``; ``None`` if the zones were unknown.
    willing: int | None
    #: The shelf was emptied, so ``sold`` is only a lower bound of the demand.
    ran_out: bool
    #: Rating change not explained by fulfilment; ``None`` if it could not be measured.
    price_term: float | None
    #: Sales-weighted average price in the store's zones (our own sales included), inferred from
    #: ``price_term``; ``None`` when there was no price signal on this tick.
    zone_average: float | None
    #: The same average with our own sales taken out again.
    rival_price: float | None


@dataclass(slots=True)
class StoreView:
    """One of our stores, with everything a pricing and supply decision needs."""

    id: int
    stock: int
    capacity: int
    price: int | None
    rating: float
    zones: list[ZoneRow]
    #: Demand pool per zone for the next tick.
    pools: list[int]
    #: Cost of a delivered unit on our live contracts (or at the cheapest supplier).
    cost: float
    #: Stock when customers arrive next tick.
    shelf: int
    #: Units per tick still arriving two ticks from now (what a new order has to top up).
    pipeline: int
    #: Live contracts of this store.
    contracts: int
    #: No other owned store in any of its zones.
    alone: bool


@dataclass(slots=True)
class Book:
    """The supplier side of one decision."""

    #: Our contracts this decision cancels.
    gone: set[int]
    #: Supplier -> capacity our queued contracts and this decision's orders are waiting for.
    claimed: dict[int, int]
    #: Supplier -> units per tick we hold there (live contracts plus this decision's orders).
    held: dict[int, int]
    #: Our share of all customers on the map, from public ratings.
    share: float


class _Strategist(BaseOpponent):
    """What the opponents of this module have in common; the decisions themselves are left to the
    subclasses (:meth:`plan` and :meth:`auction_bid`).

    * Memory of the last tick: how each store was set up, what it then sold, and how much of its
      rating change is a price signal. From that signal comes the sales-weighted average price of
      the store's zones, and the average price of the other sellers there.
    * Shelf keeping: an empty shelf is closed, a short one priced so that nobody leaves
      empty-handed, a small stock buffer covers a delivery that fails to start, and supply that
      would not fit is cancelled.
    * Buying: within the cash at hand, where there is room, without crowding a supplier, and for a
      little more wherever a race for capacity has been lost.
    * Two reflexes against announced rule parameters that turn out wrong (:meth:`relearn`).
    * Auction arithmetic: what a store earns, what it is worth compared with waiting for a later
      one, and how much cash may go on it.
    """

    #: Ticks a contract may wait in a supplier queue before it is cancelled. We only order where
    #: there is room, so a queued order has lost a race and the supplier is now full: waiting
    #: costs deliveries that are already paid for.
    queue_patience = 0
    #: Share of cash that one call's new contracts may commit.
    cash_share = 0.85
    #: Stock kept on the shelf beyond one tick's sales, in ticks of demand: cover for a delivery
    #: that fails to start.
    buffer_ticks = 1.0
    #: Extra supply, as a share of demand, ordered while the shelf is below that buffer.
    supply_margin = 0.1
    #: Shelf space left free beside the buffer and one tick's delivery, as a share of demand, so
    #: that a small dip in sales does not spill a delivery.
    headroom = 0.25
    #: Take no more than this multiple of our customer share of any supplier while the others
    #: cover the order (``None`` = no restraint). If everybody did the same, nobody would queue.
    fair_factor: float | None = 1.0
    #: Each race lost at a supplier raises our offer there by this share of its listed price, up
    #: to ``outbid_cap``; beyond that the supplier is left alone for ``crowd_memory`` ticks (or
    #: one contract length, if shorter). Without a lost race for that long, the offer comes down.
    outbid_step = 0.15
    outbid_cap = 0.45
    crowd_memory = 10
    #: Shortfalls below this share of demand are left to the buffer rather than ordered; the
    #: share grows in proportion once a store has more than ``contracts_at_ease`` live contracts.
    min_order_share = 0.05
    contracts_at_ease = 4
    #: No new orders while this many contracts are live (servers cap contracts per team).
    max_live_contracts = 200
    #: Shortest contract signed when money is tight (a length of 2 pays double per unit).
    min_duration = 3
    #: Cancel a contract when the share of its deliveries that would not fit on the shelf is at
    #: least this multiple of the cancellation penalty (below that, wasting is cheaper).
    waste_factor = 1.25
    #: Selling ticks without any price signal after which a zone average is forgotten.
    forget_after = 3
    #: Inferred averages kept per store.
    history_length = 8
    #: An empty shelf is priced at this multiple of the highest reservation price worked with.
    closed_factor = 2.0
    #: How fast forecasts follow sales that disagree with them (exponent per tick), and how far
    #: demand per customer may move from the announced value (as a factor either way).
    calibration_gain = 0.5
    scale_range = 5.0
    sellout_boost = 1.25
    #: Price ranges (cost to reservation price) longer than this are not scanned price by price
    #: for the one-tick profit price, but searched within ``scan_reach`` (a share of the
    #: reservation price) of the analytic optimum.
    scan_limit = 250
    scan_reach = 0.02
    #: Auction: ticks of supply for an average store kept back as working capital.
    reserve_ticks = 4.0
    #: Auction: at most this share of the balance is kept back as working capital.
    reserve_share = 0.5
    #: Auction: share of spendable cash one store may take (more only when we risk ending with none).
    store_cash_share = 0.55
    #: Auction: with no store and at most this many rounds to come, bid to win: this multiple
    #: of the highest price any round has closed at.
    rescue_rounds = 2
    rescue_markup = 1.6
    #: Auction: game length assumed while neither the length nor the contract limit is known.
    assumed_ticks = 150
    #: Auction: contract length assumed while the limit is unknown.
    assumed_duration = 5

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._memo: dict[int, _Memo] = {}
        self._queued_seen: dict[int, int] = {}
        self._quiet: dict[int, int] = {}
        self._priced_blind: set[int] = set()
        self._values_of: object = None  # the store table the cached values were worked out from
        self._values_key: object = None
        self._values: list[float] = []
        self._closed_floor = 0
        #: Demand per customer as our sales show it, relative to the announced value.
        self.demand_scale = 1.0
        #: Reservation price our sales have forced on us (``None`` = the announced one).
        self.reserve_seen: float | None = None
        #: Supplier -> last tick on which one of our orders was seen waiting in its queue.
        self.crowded: dict[int, int] = {}
        #: Supplier -> credits above the listed price we now offer there, after losing races.
        self.outbid: dict[int, int] = {}
        self._outbid_seen: set[int] = set()
        #: Outcome of the tick that has just run, per store.
        self.outcomes: dict[int, Outcome] = {}
        #: Latest inferred zone average per store (our own sales included).
        self.zone_average: dict[int, float] = {}
        #: Latest inferred average price of the other sellers in a store's zones.
        self.rival_price: dict[int, float] = {}
        #: Recent values of :attr:`rival_price`, oldest first.
        self.rival_history: dict[int, list[float]] = {}

    # ------------------------------------------------------------------ the Agent protocol

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        """Shelves stay empty until the second tick: every store we win is closed at once."""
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

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        # Judge the last tick by the parameters the last decision was made with, learn from it,
        # then decide with what has been learned.
        self._digest(self.corrected(obs))
        self.relearn()
        seen = self.corrected(obs)
        actions = self._unique(self.plan(seen))
        self._remember(seen, actions)
        return actions

    def plan(self, obs: Observation) -> list[Action]:
        """Cancellations, prices and orders for the next tick. Subclasses decide. ``obs`` carries
        the demand parameters as corrected by :meth:`corrected`."""
        raise NotImplementedError

    def corrected(self, obs: Observation) -> Observation:
        """The observation with the announced demand parameters adjusted by what our own sales
        have shown (see :meth:`relearn`). Unchanged as long as sales match the forecast."""
        if self.demand_scale == 1.0 and self.reserve_seen is None:
            return obs
        params = obs.params
        k = params.demand_elasticity_k
        if self.reserve_seen is not None and obs.wholesale_mean > 0:
            k = self.reserve_seen / obs.wholesale_mean
        return replace(
            obs,
            params=replace(
                params,
                demand_per_customer=params.demand_per_customer * self.demand_scale,
                demand_elasticity_k=k,
            ),
        )

    def relearn(self) -> None:
        """Two reflexes against rule parameters that do not describe the game.

        They do not estimate the demand curve (that is :class:`BayesianEstimator`'s business);
        they keep a store that trusts wrong parameters from sitting on a dead shelf or running
        dry every tick. A shelf that sells nothing at a price that should sell means nobody pays
        that price: it becomes the reservation price we work with. Sales persistently above or
        below the forecast rescale demand per customer. With correct parameters sales equal the
        forecast exactly and nothing here ever changes."""
        exact: list[float] = []
        beyond = 0.0
        for outcome in self.outcomes.values():
            if outcome.willing is None or outcome.shelf <= 0 or outcome.customers <= 0:
                continue
            if outcome.sold <= 0:
                if outcome.willing > 0:
                    self.reserve_seen = float(outcome.price)
            elif outcome.willing <= 0:
                # Sales at a price we thought nobody would pay.
                self.reserve_seen = outcome.price * (1.0 + self.calibration_gain)
            elif outcome.ran_out:
                # A sold-out shelf only says "at least this much": if that already beats the
                # forecast, the truth is probably well beyond it.
                if outcome.sold > outcome.willing + outcome.zones:
                    beyond = max(beyond, outcome.sold / outcome.willing * self.sellout_boost)
            elif abs(outcome.sold - outcome.willing) > outcome.zones:  # more than rounding
                exact.append(outcome.sold / outcome.willing)
        # One correction per tick, however many stores report: demand per customer is one number.
        ratio = 1.0
        if exact:
            ratio = math.exp(sum(math.log(r) for r in exact) / len(exact)) ** self.calibration_gain
        ratio = max(ratio, beyond) if beyond else ratio
        self.demand_scale = min(self.scale_range, max(1.0 / self.scale_range, self.demand_scale * ratio))

    def closed_price(self, obs: Observation) -> int:
        """A price for an empty shelf: above the reservation price under the announced parameters
        and under every correction of them we have worked with, so that a wrong estimate cannot
        open an empty shelf."""
        self._closed_floor = max(self._closed_floor, self.closed(obs, self.closed_factor))
        return self._closed_floor

    # ------------------------------------------------------------------ learning from the last tick

    def _remember(self, obs: Observation, actions: Sequence[Action]) -> None:
        gone = {a.contract_id for a in actions if isinstance(a, CancelContract)}
        priced = {a.store_id: a.price for a in actions if isinstance(a, SetPrice)}
        self._memo = {}
        for store_id in obs.my_store_ids:
            own, store = obs.own.get(store_id), obs.stores.get(store_id)
            if own is None or store is None:
                continue
            price = priced.get(store_id, own.price)
            self._memo[store_id] = _Memo(
                obs.tick,
                price or 0,
                self.shelf_next(obs, store_id, gone),
                store.rating,
                zone_rows(obs, store_id),
            )

    def _digest(self, obs: Observation) -> None:
        """Turn the previous decision and the new observation into :attr:`outcomes`."""
        self.outcomes = {}
        params, wholesale = obs.params, obs.wholesale_mean
        reserve = self.reservation(obs)
        for store_id, memo in self._memo.items():
            own, store = obs.own.get(store_id), obs.stores.get(store_id)
            if own is None or store is None or store.owner != obs.me or memo.tick != obs.tick - 1:
                continue
            sold = memo.shelf - own.stock
            if sold < 0:
                continue  # more on the shelf than we accounted for: our picture was wrong, learn nothing
            customers, willing, price_term, average, rivals = 0, None, None, None, None
            if memo.zones:
                came = customers_by_zone(memo.zones, memo.rating)
                customers = sum(came)
                pools = [demand_pool(c, params.demand_per_customer) for c in came]
                willing = total_willing(pools, memo.price, params, wholesale)
                inside = params.min_rating + _SIGNAL_EPS < store.rating < params.max_rating - _SIGNAL_EPS
                if inside and sold <= willing:
                    price_term = store.rating - memo.rating - fulfillment_delta(willing, sold, params)
                scale = params.rating_delta_scale
                if price_term is not None and sold > 0 and memo.price > 0 and scale > 0:
                    ratio = price_term / scale
                    reading = memo.price / (1.0 - ratio) if ratio < 1.0 - _SIGNAL_EPS else math.inf
                    # Nobody sells at or above the reservation price: a reading up there means the
                    # rule parameters we were told do not describe this game.
                    if abs(price_term) > _SIGNAL_EPS and 0.0 < reading < reserve:
                        average = reading
                        rival_pool = sum(
                            demand_pool(max(0, pop - c), params.demand_per_customer)
                            for (pop, _, count), c in zip(memo.zones, came, strict=True)
                            if count > 0
                        )
                        rivals = rivals_price_from_average(average, memo.price, sold, rival_pool, reserve)
            self.outcomes[store_id] = Outcome(
                tick=obs.tick,
                price=memo.price,
                shelf=memo.shelf,
                sold=sold,
                customers=customers,
                zones=len(memo.zones or ()),
                willing=willing,
                ran_out=sold >= memo.shelf,
                price_term=price_term,
                zone_average=average,
                rival_price=rivals,
            )
            if average is not None and rivals is not None:
                self.zone_average[store_id] = average
                self.rival_price[store_id] = rivals
                history = self.rival_history.setdefault(store_id, [])
                history.append(rivals)
                del history[: -self.history_length]
                self._quiet[store_id] = 0
            elif sold > 0:
                # We sold and nothing moved: nobody else sold there (or at exactly our price).
                self._quiet[store_id] = self._quiet.get(store_id, 0) + 1
                if self._quiet[store_id] >= self.forget_after:
                    self.zone_average.pop(store_id, None)
                    self.rival_price.pop(store_id, None)
                    self.rival_history.pop(store_id, None)

    # ------------------------------------------------------------------ stores and shelves

    @staticmethod
    def _unique(actions: Sequence[Action]) -> list[Action]:
        """Drop repeated cancellations (the server refuses the second one)."""
        seen: set[int] = set()
        out: list[Action] = []
        for action in actions:
            if isinstance(action, CancelContract):
                if action.contract_id in seen:
                    continue
                seen.add(action.contract_id)
            out.append(action)
        return out

    @staticmethod
    def shelf_next(obs: Observation, store_id: int, gone: set[int] | frozenset[int] = frozenset()) -> int:
        """Stock when customers arrive next tick, leaving out the contracts in ``gone``."""
        own = obs.own.get(store_id)
        if own is None:
            return 0
        arriving = sum(
            c.qty
            for c in obs.contracts
            if c.store_id == store_id and c.active and c.id not in gone and c.end_tick >= obs.tick + 1
        )
        return min(own.capacity, own.stock + arriving)

    def market_share(self, obs: Observation) -> float:
        """Our share of all customers on the map (ratings and owners are public). Taking that
        share of every supplier leaves each rival room for its own."""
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

    def housekeeping(self, obs: Observation) -> tuple[list[Action], Book]:
        """Cancel contracts stuck in a queue and open the books for this decision."""
        cancels: list[Action] = list(self.stale_queued(obs, self.queue_patience, self._queued_seen))
        book = Book({c.contract_id for c in cancels if isinstance(c, CancelContract)}, {}, {}, 1.0)
        live = {c.id for c in obs.contracts}
        self._outbid_seen &= live
        for c in obs.contracts:
            if not c.active and c.id not in self._outbid_seen:
                # We only order where there is room, so this order lost a race: somebody offered
                # more, or the same a moment earlier. Next time we offer a step more there.
                self._outbid_seen.add(c.id)
                self.crowded[c.supplier_id] = obs.tick
                sup = obs.suppliers.get(c.supplier_id)
                listed = sup.price if sup is not None else c.price
                step = max(1, round(self.outbid_step * listed))
                self.outbid[c.supplier_id] = max(self.outbid.get(c.supplier_id, 0), c.price - listed) + step
            if c.id in book.gone:
                continue
            book.held[c.supplier_id] = book.held.get(c.supplier_id, 0) + c.qty
            if not c.active:
                book.claimed[c.supplier_id] = book.claimed.get(c.supplier_id, 0) + c.qty
        book.share = self.market_share(obs)
        return cancels, book

    def views(self, obs: Observation, gone: set[int], prices: list[Action]) -> list[StoreView]:
        """The stores we can plan for. Stores we cannot see properly are closed via ``prices``."""
        closed = self.closed_price(obs)
        per_customer = obs.params.demand_per_customer
        out: list[StoreView] = []
        for store_id in obs.my_store_ids:
            own, store = obs.own.get(store_id), obs.stores[store_id]
            if own is None:
                if store_id not in self._priced_blind:
                    self._priced_blind.add(store_id)
                    prices.append(SetPrice(store_id, closed))
                continue
            zones = zone_rows(obs, store_id)
            if not zones:
                # Membership unknown: demand cannot be sized. Never leave an empty shelf priced to sell.
                if own.price is None or (own.stock <= 0 and own.price != closed):
                    prices.append(SetPrice(store_id, closed))
                continue
            pools = [demand_pool(c, per_customer) for c in customers_by_zone(zones, store.rating)]
            out.append(
                StoreView(
                    id=store_id,
                    stock=own.stock,
                    capacity=own.capacity,
                    price=own.price,
                    rating=store.rating,
                    zones=zones,
                    pools=pools,
                    cost=self.unit_cost(obs, store_id),
                    shelf=self.shelf_next(obs, store_id, gone),
                    pipeline=self.pipeline(obs, store_id, 2, gone),
                    contracts=len(self.contracts_for(obs, store_id, gone)),
                    alone=all(count == 0 for _, _, count in zones),
                )
            )
        return out

    def profit_price(
        self, obs: Observation, store_id: int, unit_cost: float, stock: int | None = None
    ) -> int | None:
        """One-tick profit price (``stock`` limits the units).

        The shared helper tries every price between cost and the reservation price. On maps where
        that is a long way, the search is confined to the neighbourhood of the analytic optimum
        ``(R + c) / 2``, or of the clearing price of ``stock`` if that is higher."""
        reserve = self.reservation(obs)
        if reserve - unit_cost <= self.scan_limit:
            return super().profit_price(obs, store_id, unit_cost, stock)
        pools = self.pools(obs, store_id)
        if not pools:
            return None
        params, wholesale = obs.params, obs.wholesale_mean
        low, top = max(1, math.ceil(unit_cost)), math.ceil(reserve)
        centre = round((reserve + unit_cost) / 2.0)
        if stock is not None and total_willing(pools, centre, params, wholesale) > stock:
            under, centre = centre, top + 1  # demand fits at ``centre``, not at ``under``
            while centre - under > 1:
                mid = (under + centre) // 2
                if total_willing(pools, mid, params, wholesale) <= stock:
                    centre = mid
                else:
                    under = mid
        reach = max(3, round(self.scan_reach * reserve))
        best_price, best = None, 0.0
        for price in range(max(low, centre - reach), min(top, centre + reach) + 1):
            units = total_willing(pools, price, params, wholesale)
            if stock is not None:
                units = min(units, stock)
            profit = units * (price - unit_cost)
            if units > 0 and (best_price is None or profit > best + 1e-9):
                best_price, best = price, profit
        return best_price

    @staticmethod
    def demand_at(obs: Observation, view: StoreView, price: int) -> int:
        """Units customers want at ``price`` next tick, never more than the shelf can hold."""
        return min(view.capacity, total_willing(view.pools, price, obs.params, obs.wholesale_mean))

    def clearing_price(self, obs: Observation, view: StoreView, floor: int, units: int | None = None) -> int:
        """Lowest price not below ``floor`` at which willing demand fits in ``units`` (default: the
        shelf), so that no customer leaves empty-handed."""
        limit = view.shelf if units is None else units
        params, wholesale = obs.params, obs.wholesale_mean
        floor = max(1, floor)
        if total_willing(view.pools, floor, params, wholesale) <= limit:
            return floor
        low, high = floor, max(floor + 1, math.ceil(self.reservation(obs)) + 1)
        while high - low > 1:
            mid = (low + high) // 2
            if total_willing(view.pools, mid, params, wholesale) <= limit:
                high = mid
            else:
                low = mid
        return high

    def quote(self, obs: Observation, view: StoreView, wanted: int | None) -> tuple[int, int]:
        """``(price to put in force, units it should sell next tick)``: ``wanted`` raised to the
        clearing price of the shelf; an empty shelf or no workable price closes the store."""
        if view.shelf <= 0 or wanted is None:
            return self.closed_price(obs), 0
        price = self.clearing_price(obs, view, self.clamp_price(wanted))
        return price, min(view.shelf, total_willing(view.pools, price, obs.params, obs.wholesale_mean))

    def settle(
        self,
        obs: Observation,
        view: StoreView,
        wanted: int | None,
        demand: int,
        gone: set[int],
        prices: list[Action],
    ) -> tuple[list[Action], int]:
        """Price the shelf and cancel supply that cannot fit; ``demand`` is what should sell per
        tick from the tick after next. Cancelling may take away a delivery the price counted on,
        so the price is quoted again for the shelf that is left. Returns the cancellations and
        the stock expected after next tick's sales."""
        price, selling = self.quote(obs, view, wanted)
        cancels = self.trim_overflow(obs, view, view.shelf - selling, demand, gone)
        if cancels:
            view.shelf = self.shelf_next(obs, view.id, gone)
            price, selling = self.quote(obs, view, wanted)
        prices.extend(self.set_price(obs, view.id, price))
        return cancels, view.shelf - selling

    def trim_overflow(
        self, obs: Observation, view: StoreView, leftover: int, demand: int, gone: set[int]
    ) -> list[Action]:
        """Cancel the smallest commitments whose deliveries would mostly not fit on the shelf.

        Next tick: a contract making its last delivery is cancelled when most of that delivery
        would be lost (the refund is then a pure gain). After that: ``leftover`` is the stock
        expected after next tick's sales and ``demand`` what sells per tick; supply is cancelled
        only when deliveries both exceed that demand and no longer fit beside the leftover, so
        that the loss would repeat every tick."""
        out: list[Action] = []
        waste_share = max(0.05, self.waste_factor * obs.params.contract_cancel_penalty_percent / 100.0)
        live = self.contracts_for(obs, view.id, gone)
        arriving = [c for c in live if c.active and c.end_tick >= obs.tick + 1]
        spill = view.stock + sum(c.qty for c in arriving) - view.capacity
        for c in sorted(arriving, key=lambda c: (c.qty, c.id)):
            if spill <= 0:
                break
            if c.end_tick != obs.tick + 1 or spill < waste_share * c.qty:
                continue
            out.append(CancelContract(c.id))
            gone.add(c.id)
            spill -= c.qty
        lost = min(leftover + view.pipeline - view.capacity, view.pipeline - demand)
        for c in sorted(live, key=lambda c: (c.active, c.qty, c.id)):
            if lost <= 0:
                break
            if c.id in gone or c.end_tick < obs.tick + 2 or lost < waste_share * c.qty:
                continue
            out.append(CancelContract(c.id))
            gone.add(c.id)
            lost -= c.qty
            view.pipeline -= c.qty
        return out

    def follow(
        self, obs: Observation, target: Callable[[Observation, StoreView], int | None]
    ) -> tuple[list[Action], list[Action], list[tuple[int, int]], Book]:
        """One tick for strategies that only differ in the price they aim at.

        Every store is aimed at ``target(obs, view)``; the price put in force is never below the
        clearing price of the shelf, supply that cannot fit is cancelled and new supply is sized
        to the demand at the target price. Returns ``(cancellations, price changes, units per
        tick wanted per store, the books)``; placing the orders is left to the caller, which
        chooses the suppliers."""
        cancels, book = self.housekeeping(obs)
        prices: list[Action] = []
        wants: list[tuple[int, int]] = []
        for view in self.views(obs, book.gone, prices):
            aim = target(obs, view)
            demand = 0 if aim is None else self.demand_at(obs, view, aim)
            dropped, leftover = self.settle(obs, view, aim, demand, book.gone, prices)
            cancels.extend(dropped)
            wants.append((view.id, self.top_up(view, demand, leftover)))
        return cancels, prices, wants, book

    # ------------------------------------------------------------------ supply

    @staticmethod
    def ticks_ahead(obs: Observation) -> int | None:
        """Ticks still to be played, if the game length is known for certain."""
        return obs.ticks_left if obs.playing_ticks_exact else None

    def supply_duration(self, obs: Observation) -> int | None:
        """Longest sensible contract now, or ``None`` when nothing ordered could still arrive."""
        duration = self.legal_duration(obs)
        if duration is None:
            return None
        if obs.playing_ticks is not None and not obs.playing_ticks_exact:
            # The length is only a lower bound: keep supplying, with short commitments near it.
            to_end = obs.playing_ticks + 1 - obs.tick
            duration = min(duration, max(min(self.min_duration, duration), to_end))
        return duration

    def buffer_units(self, view: StoreView, demand: int) -> int:
        """Stock to keep on the shelf after a tick's sales: :attr:`buffer_ticks` of demand, or what
        fits beside one tick's delivery with some headroom."""
        room = view.capacity - math.ceil((1.0 + self.headroom) * demand)
        return max(0, min(math.ceil(self.buffer_ticks * demand), room))

    def entry_price(self, obs: Observation) -> float:
        """What a unit costs per paid tick at the supplier a fresh order would go to."""
        return float(self.cheapest_price(obs))

    def unit_cost(self, obs: Observation, store_id: int) -> float:
        """Average price paid on this store's live contracts (before any contract: the price a
        fresh order would pay), spread over the ticks that actually deliver."""
        contracts = self.contracts_for(obs, store_id)
        qty = sum(c.qty for c in contracts)
        base = sum(c.price * c.qty for c in contracts) / qty if qty else self.entry_price(obs)
        duration = obs.max_contract_duration or 2
        return base * duration / max(1, duration - 1)

    def top_up(self, view: StoreView, demand: int, leftover: int, pipeline: int | None = None) -> int:
        """Units per tick to add to ``pipeline`` (default: the store's) so that deliveries match
        ``demand``.

        ``leftover`` is the stock expected after next tick's sales. Up to the buffer it is left
        alone (and a little extra is ordered while it is below the buffer); beyond the buffer it
        replaces deliveries. Shortfalls too small to matter are left to the buffer."""
        if demand <= 0:
            return 0
        buffer = self.buffer_units(view, demand)
        extra = 0
        if leftover < buffer:
            extra = min(math.ceil(self.supply_margin * demand), buffer - leftover)
        short = demand + extra - max(0, leftover - buffer) - (view.pipeline if pipeline is None else pipeline)
        # Every top-up is one more contract that lives for its whole term: the more a store
        # already has, the larger a shortfall must be to justify another.
        crowding = max(1.0, view.contracts / self.contracts_at_ease)
        return short if short >= max(1, math.ceil(self.min_order_share * crowding * demand)) else 0

    def buy(
        self,
        obs: Observation,
        store_id: int,
        qty: int,
        budget: int,
        book: Book,
        *,
        extra: int = 0,
        extra_at: frozenset[int] | None = None,
        greedy_at: frozenset[int] = frozenset(),
        suppliers: Sequence[SupplierInfo] | None = None,
    ) -> list[SubmitContract]:
        """Contracts for ``qty`` units per tick within ``budget``, as long as the money allows.

        Contracts are prepaid in full, so the longest length may be beyond our means; the length is
        then cut (not below :attr:`min_duration`) before the quantity is. Suppliers are taken in
        the given order (cheapest first by default), except that those where one of our orders
        recently had to queue go last. With a :attr:`fair_factor` we first take at most that
        multiple of our share of each supplier and go beyond it only if that does not cover the
        quantity; suppliers in ``greedy_at`` are exempt from that restraint. ``extra`` is offered
        above the listed price, at the suppliers in ``extra_at`` only if that is given."""
        duration = self.supply_duration(obs)
        ladder = list(suppliers) if suppliers is not None else self.by_price(obs)
        if duration is None or qty <= 0 or budget <= 0 or not ladder:
            return []
        memory = min(obs.max_contract_duration or self.assumed_duration, self.crowd_memory)
        premium: dict[int, int] = {}
        usable: list[SupplierInfo] = []
        recent: dict[int, bool] = {}
        for sup in ladder:
            usual = extra if extra_at is None or sup.id in extra_at else 0
            limit = max(usual, math.floor(self.outbid_cap * sup.price))
            lately = obs.tick - self.crowded.get(sup.id, -memory - 1) <= memory
            learned = self.outbid.get(sup.id, 0)
            if learned > limit:
                if lately:
                    continue  # winning there costs more than it is worth: leave it for a while
                learned = limit  # the crowd may have moved on: one more try at our limit
            elif learned and not lately:
                # No race lost there for a while: come down a step and see whether that still wins.
                learned = max(0, learned - max(1, round(self.outbid_step * sup.price)))
            if learned != self.outbid.get(sup.id, 0):
                self.outbid[sup.id] = learned
                self.crowded[sup.id] = obs.tick
                lately = True
            premium[sup.id] = max(usual, learned)
            recent[sup.id] = lately
            usable.append(sup)
        ladder = usable
        if not ladder:
            return []
        ladder.sort(key=lambda s: recent[s.id])
        per_tick = qty * (ladder[0].price + max(0, premium[ladder[0].id]))
        if per_tick > 0 and per_tick * duration > budget:
            duration = max(min(self.min_duration, duration), min(duration, budget // per_tick))
        out: list[SubmitContract] = []
        for fair_pass in (True, False) if self.fair_factor is not None else (False,):
            for sup in ladder:
                if qty <= 0 or budget <= 0:
                    break
                room = sup.free - book.claimed.get(sup.id, 0)
                if fair_pass and self.fair_factor is not None and sup.id not in greedy_at:
                    fair = math.floor(sup.capacity * book.share * self.fair_factor)
                    room = min(room, fair - book.held.get(sup.id, 0))
                # ``order`` reads the room as free capacity minus what is already claimed.
                new = self.order(
                    obs,
                    store_id,
                    qty,
                    duration=duration,
                    budget=budget,
                    extra=premium[sup.id],
                    suppliers=[sup],
                    claimed={sup.id: sup.free - max(0, room)},
                )
                for o in new:
                    book.claimed[sup.id] = book.claimed.get(sup.id, 0) + o.qty
                    book.held[sup.id] = book.held.get(sup.id, 0) + o.qty
                    qty -= o.qty
                    budget -= o.cost
                out.extend(new)
        return out

    def restock(
        self,
        obs: Observation,
        wants: Sequence[tuple[int, int]],
        book: Book,
        *,
        extra: int = 0,
        extra_at: frozenset[int] | None = None,
        greedy_at: frozenset[int] = frozenset(),
        suppliers: Sequence[SupplierInfo] | None = None,
    ) -> list[Action]:
        """Orders for ``wants`` (store id, units per tick), sharing the cash between the stores."""
        out: list[Action] = []
        if len(obs.contracts) >= self.max_live_contracts:
            return out
        budget = math.floor(obs.balance * self.cash_share)
        needy = [(store_id, qty) for store_id, qty in wants if qty > 0]
        for index, (store_id, qty) in enumerate(needy):
            share = budget // (len(needy) - index)
            new = self.buy(
                obs,
                store_id,
                qty,
                share,
                book,
                extra=extra,
                extra_at=extra_at,
                greedy_at=greedy_at,
                suppliers=suppliers,
            )
            budget -= sum(o.cost for o in new)
            out.extend(new)
        return out

    # ------------------------------------------------------------------ auction arithmetic

    def entry_cost(self, obs: Observation) -> float:
        """Cost of a delivered unit at the cheapest supplier (a contract of D ticks delivers D - 1)."""
        duration = obs.max_contract_duration or self.assumed_duration
        if duration < 2 or not obs.suppliers:
            return math.inf
        return self.cheapest_price(obs) * duration / (duration - 1)

    def selling_ticks(self, obs: Observation) -> int:
        """Ticks on which a store bought now can sell (the first tick always has an empty shelf)."""
        if obs.playing_ticks is not None:
            return max(0, obs.playing_ticks - obs.tick - 1)
        fraction = obs.params.max_contract_duration_fraction
        if obs.max_contract_duration is not None and fraction > 0:
            return max(0, round(obs.max_contract_duration / fraction) - 1)
        return self.assumed_ticks

    def fill_probability(self, obs: Observation) -> float:
        """Chance that a store still to be auctioned finds an owner among our rivals."""
        unsold = sum(
            1 for s in obs.stores.values() if s.owner is None and s.id not in obs.auctioned_store_ids
        )
        return min(1.0, self.rival_open_slots(obs) / max(1, unsold - 1))

    def round_zones(self, obs: Observation, rnd: RoundInfo) -> list[int]:
        """Ids of the zones served by the store on offer (from the round, else from the map)."""
        by_name = {z.name: z.id for z in obs.zones.values()}
        ids = [by_name[name] for name in rnd.zone_names if name in by_name]
        if not ids and rnd.store_id is not None:
            store = obs.stores.get(rnd.store_id)
            if store is not None and store.zone_ids:
                ids = [z for z in store.zone_ids if z in obs.zones]
        return ids

    def expected_share(self, obs: Observation, zone_ids: Sequence[int], store_id: int | None) -> float:
        """Customers a store serving ``zone_ids`` can expect once the auction is over: each zone's
        population over the stores expected to have an owner there (stores still to be offered
        count with the chance that they find one)."""
        if not zone_ids:
            # Nothing known about where it stands: an average share of the whole map.
            slots = obs.team_count * obs.auction.max_stores_per_team if obs.auction else len(obs.stores)
            ownable = max(1, min(len(obs.stores), slots))
            return sum(z.population for z in obs.zones.values()) / ownable
        fill = self.fill_probability(obs)
        total = 0.0
        for zone_id in zone_ids:
            zone = obs.zones[zone_id]
            rivals = 0.0
            for other_id in zone.store_ids:
                other = obs.stores.get(other_id)
                if other_id == store_id or other is None:
                    continue
                if other.owner is not None:
                    rivals += 1.0
                elif other_id not in obs.auctioned_store_ids:
                    rivals += fill
            total += zone.population / (1.0 + rivals)
        return total

    def auction_customers(self, obs: Observation, rnd: RoundInfo) -> float:
        """Customers the store on offer can expect once the auction is over."""
        return self.expected_share(obs, self.round_zones(obs, rnd), rnd.store_id)

    def value_of(self, obs: Observation, customers: float, capacity: int | None) -> float:
        """Profit over the game of a store with ``customers`` customers at one-tick profit prices.

        With linear demand and unit cost ``c`` the best price is ``(R + c) / 2`` and sells the share
        ``(R - c) / 2R`` of the pool; a shelf too small for that sells out at its clearing price."""
        reserve, per_customer = self.reservation(obs), obs.params.demand_per_customer
        cost = self.entry_cost(obs)
        if reserve <= cost or per_customer <= 0 or customers <= 0:
            return 0.0
        units = customers * per_customer * (reserve - cost) / (2.0 * reserve)
        price = (reserve + cost) / 2.0
        if capacity is not None and units > capacity:
            units = float(capacity)
            price = reserve * (1.0 - units / (customers * per_customer))
        return max(0.0, units * (price - cost) * self.selling_ticks(obs))

    def store_value(self, obs: Observation, rnd: RoundInfo) -> float:
        """Profit the store on offer should earn over the game."""
        capacity = rnd.capacity
        if capacity is None and rnd.store_id is not None and rnd.store_id in obs.stores:
            capacity = obs.stores[rnd.store_id].capacity
        return self.value_of(obs, self.auction_customers(obs, rnd), capacity)

    def values_to_come(self, obs: Observation) -> list[float]:
        """Values of the stores not yet offered, best first, as far as they can be judged now.
        Worked out once per state of the auction (the same public picture, the same rounds)."""
        open_ids = {r.store_id for r in obs.open_rounds}
        key = (
            obs.rounds_closed,
            frozenset(open_ids),
            obs.params,
            obs.playing_ticks,
            obs.max_contract_duration,
        )
        if self._values_of is not obs.stores or self._values_key != key:
            self._values_of = obs.stores
            values = []
            for store in obs.stores.values():
                if store.owner is not None or store.id in obs.auctioned_store_ids or store.id in open_ids:
                    continue
                zone_ids = [z for z in store.zone_ids or () if z in obs.zones]
                values.append(
                    self.value_of(obs, self.expected_share(obs, zone_ids, store.id), store.capacity)
                )
            values.sort(reverse=True)
            self._values_key, self._values = key, values
        return self._values

    def worth_now(self, obs: Observation, rnd: RoundInfo) -> float:
        """What winning this round is worth compared with waiting for a later one.

        Stores are offered once each. If we pass, the stores still to come go to the open slots
        that remain, ours included, best stores first: with ``s`` such slots the ``s``-th best
        store to come is the last one that finds a buyer, and it sells for next to nothing. A
        slot filled now cannot take one of those, so the store on offer is worth what it earns
        beyond that marginal store. Zero or less means: leave it and wait. When there are not
        enough stores to come for the open slots, there is no such alternative and the store is
        worth all it earns."""
        value = self.store_value(obs, rnd)
        need = self.slots_left(obs)
        if need <= 0:
            return value
        later = self.values_to_come(obs)
        rank = max(1, self.rival_open_slots(obs) + need - 1)
        return value - later[rank - 1] if rank <= len(later) else value

    def squeeze(self, obs: Observation, rnd: RoundInfo) -> float:
        """How close we are to ending the auction with no store at all (0 = no danger, towards 1
        as the stores left become few for the slots still open). A team without a store ranks
        below every team that has one, whatever its cash."""
        if obs.auction is None or self.owned(obs) > 0:
            return 0.0
        obtainable = self.rounds_to_come(obs) + max(1, len(obs.open_rounds))
        wanted = self.rival_open_slots(obs) + 1
        return 0.0 if obtainable >= wanted else 1.0 - obtainable / wanted

    def working_capital(self, obs: Observation, stores: int) -> int:
        """Cash to keep after the auction: a few ticks of prepaid supply for ``stores`` stores."""
        if not obs.stores or not obs.suppliers:
            return 0
        slots = obs.team_count * obs.auction.max_stores_per_team if obs.auction else len(obs.stores)
        ownable = max(1, min(len(obs.stores), slots))
        k = obs.params.demand_elasticity_k
        share = max(0.0, (k - 1.0) / (2.0 * k)) if k > 0 else 0.0
        population = sum(z.population for z in obs.zones.values())
        units = population / ownable * obs.params.demand_per_customer * share
        return math.ceil(self.reserve_ticks * units * self.cheapest_price(obs) * stores)

    def spendable(self, obs: Observation, rnd: RoundInfo) -> int:
        """Cash a bid on ``rnd`` may use: not what our leading bids elsewhere would take, and not
        the working capital of the stores we would then own."""
        committed = sum(
            r.high_bid for r in obs.open_rounds if r.leader == obs.me and r.round_id != rnd.round_id
        )
        # Where supply is dear, a few ticks of it can exceed all our cash: a store that starts
        # under-stocked still beats no store, so the reserve never takes more than a share of it.
        reserve = min(
            self.working_capital(obs, self.owned(obs) + 1), math.floor(self.reserve_share * obs.balance)
        )
        return max(0, obs.balance - committed - reserve)

    def ceiling(self, obs: Observation, rnd: RoundInfo, worth: float, share: float | None = None) -> int:
        """Most we pay for the store on offer: ``worth``, capped by a share of the cash we can
        spare (:attr:`store_cash_share` unless given; the game may be far shorter than we
        assume). The danger of ending with no store lifts both towards everything we can spare."""
        cash = self.spendable(obs, rnd)
        share = self.store_cash_share if share is None else share
        squeeze = self.squeeze(obs, rnd)
        budget = math.floor(cash * (share + (1.0 - share) * squeeze))
        worth += squeeze * max(0.0, budget - worth)
        return max(0, min(math.floor(worth), budget))

    def rescue_bid(self, obs: Observation, rnd: RoundInfo) -> int | None:
        """A bid to win when the auction is about to end and we own nothing.

        The amount follows what winning has cost so far in this auction (and the bid to beat), not
        our budget; half of the cash stays untouched so that the store can still be stocked."""
        if obs.auction is None or self.owned(obs) > 0 or self.rounds_to_come(obs) > self.rescue_rounds:
            return None
        step = max(1, rnd.high_bid // 10)
        seen = max(obs.closing_bids, default=0)
        amount = max(obs.auction.min_bid, rnd.high_bid + step, math.ceil(self.rescue_markup * seen))
        return min(amount, max(self.spendable(obs, rnd), obs.balance // 2))


# --------------------------------------------------------------------------- 1. Bayesian estimator


class BayesianEstimator(_Strategist):
    """Keeps its own belief about the demand curve and updates it from what it sells.

    Sales follow ``customers * d * (1 - price / R)`` up to rounding, which is linear in
    ``(d, d / R)``. The belief is a Gaussian over those two numbers, updated by Bayesian linear
    regression in its recursive (Kalman) form; customers come from public ratings, so the announced
    demand parameters are only the prior mean.

    Ticks on which the shelf did not run out show the demand itself and enter the regression.
    The others are only bounds: a shelf emptied by more sales than expected ("demand was at least
    this") and a tick without a single sale at a price that should have sold ("no demand here").
    When a bound contradicts the belief, the estimate moves just far enough to agree with it and
    no certainty is claimed. Both estimates stay within a fixed factor of the announced values.

    While the belief is uncertain the shelf buffer is built faster (a shelf that does not run out
    shows the true demand), prices are varied a little so that the two parameters can be told
    apart, and a shelf that keeps selling out exactly as predicted is probed with a higher price.
    """

    name = "bayesian_estimator"
    description = "Learns demand per customer and the reservation price from its own sales and prices by expected profit under that belief"

    #: Prior standard deviation of both parameters, relative to their starting values.
    prior_spread = 0.4
    #: Variance of one zone's sales around the linear model (two rounding steps).
    zone_noise = 0.25
    #: The estimates stay within these factors of the announced values, whatever the data say.
    demand_range = 5.0
    reserve_range = 4.0
    #: Deliberate price variation while the belief is uncertain, relative to the price.
    explore_step = 0.05
    #: Distinct observations remembered, so that repeats are not counted twice.
    memory = 256
    #: Prices around the point estimate's optimum that are compared by expected profit (relative).
    search_reach = 0.06
    #: While the shelf is below its buffer, extra supply is ordered at this multiple of the
    #: relative uncertainty of demand (at least the usual margin, at most ``safety_max``).
    safety_factor = 2.0
    safety_max = 0.25
    #: Relative uncertainty of demand below which the belief counts as settled.
    settled = 0.02
    #: Ticks in a row a shelf may sell out as predicted before the price is raised to probe.
    probe_after = 2
    closed_factor = 4.0
    #: Auction: share of the estimated store value it will pay at most.
    value_share = 0.6
    store_cash_share = 0.5
    #: Auction: what winning costs = this quantile of the winning bids so far, times the markup.
    win_quantile = 0.75
    win_markup = 1.1
    #: Auction: share of its ceiling bid before any round has closed.
    blind_share = 0.5

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._mean: list[float] | None = None  # [d, d / R]
        self._cov = [0.0, 0.0, 0.0]  # upper triangle of the 2x2 covariance
        self._box = (0.0, math.inf, 0.0, math.inf)  # bounds of demand per customer and reservation price
        self._sold_out: dict[int, int] = {}  # store -> ticks in a row its shelf was emptied
        self._seen: set[tuple[int, int, int]] = set()  # (store, customers, price) already absorbed
        #: Distinct exact (uncensored) sales observations absorbed so far.
        self.samples = 0

    # ------------------------------------------------------------------ the belief

    def _start_belief(self, obs: Observation) -> None:
        if self._mean is not None or obs.wholesale_mean <= 0:
            return
        per_customer = obs.params.demand_per_customer if obs.params.demand_per_customer > 0 else 1.0
        reserve = self.reservation(obs)
        if reserve <= 0:
            reserve = 3.0 * obs.wholesale_mean
        slope = per_customer / reserve
        self._mean = [per_customer, slope]
        self._cov = [(self.prior_spread * per_customer) ** 2, 0.0, (self.prior_spread * slope) ** 2]
        self._box = (
            per_customer / self.demand_range,
            per_customer * self.demand_range,
            reserve / self.reserve_range,
            reserve * self.reserve_range,
        )

    def _point(self) -> tuple[float, float]:
        """Point estimate ``(demand per customer, reservation price)``."""
        assert self._mean is not None
        return self._mean[0], self._mean[0] / self._mean[1]

    def _set_point(self, per_customer: float, reserve: float) -> None:
        """Move the estimate, keeping it inside the plausible range."""
        low_d, high_d, low_r, high_r = self._box
        per_customer = min(high_d, max(low_d, per_customer))
        self._mean = [per_customer, per_customer / min(high_r, max(low_r, reserve))]

    @property
    def demand_estimate(self) -> float | None:
        return None if self._mean is None else self._point()[0]

    @property
    def reservation_estimate(self) -> float | None:
        return None if self._mean is None else self._point()[1]

    def believed(self, obs: Observation) -> Observation:
        """The observation with the announced demand parameters replaced by our own estimate."""
        self._start_belief(obs)
        if self._mean is None:
            return obs
        per_customer, reserve = self._point()
        params = replace(
            obs.params, demand_per_customer=per_customer, demand_elasticity_k=reserve / obs.wholesale_mean
        )
        return replace(obs, params=params)

    def _absorb(self, customers: int, price: int, sold: int, zones: int, *, exact: bool) -> None:
        """Take in one tick of sales under the model ``sold = customers * (d - (d / R) * price)``.

        An exact observation is one step of recursive least squares. A bound is not evidence of
        where demand is, only of where it is not: the estimate is moved to the nearest point (in
        the metric of its own uncertainty) that agrees with the bound, and the uncertainty is
        left as it was, so later exact observations are not outweighed by it."""
        assert self._mean is not None
        x1, x2 = float(customers), -float(customers) * price
        c11, c12, c22 = self._cov
        g1, g2 = c11 * x1 + c12 * x2, c12 * x1 + c22 * x2
        spread = x1 * g1 + x2 * g2
        if exact:
            spread += self.zone_noise * max(1, zones)
        if spread <= 0:
            return
        error = sold - (x1 * self._mean[0] + x2 * self._mean[1])
        k1, k2 = g1 / spread, g2 / spread
        a, b = self._mean[0] + k1 * error, self._mean[1] + k2 * error
        if exact:
            c11, c12, c22 = max(1e-18, c11 - k1 * g1), c12 - k1 * g2, max(1e-24, c22 - k2 * g2)
            bound = math.sqrt(c11 * c22)
            self._cov = [c11, max(-bound, min(bound, c12)), c22]
        self._set_point(a, a / b if b > 0 else math.inf)

    def _learn(self) -> None:
        if self._mean is None:
            return
        for store_id, outcome in self.outcomes.items():
            emptied = outcome.ran_out and outcome.sold > 0
            self._sold_out[store_id] = self._sold_out.get(store_id, 0) + 1 if emptied else 0
            if outcome.customers <= 0 or outcome.shelf <= 0:
                continue
            expected = outcome.customers * (self._mean[0] - self._mean[1] * outcome.price)
            if outcome.sold <= 0:
                # Nobody bought: demand at this price is zero or less. News only if we expected sales.
                if expected > 0:
                    self._absorb(outcome.customers, outcome.price, 0, outcome.zones, exact=False)
            elif outcome.ran_out:
                # The shelf was emptied: demand was at least what we sold. News only if that is
                # more than we expected.
                if outcome.sold > expected:
                    self._absorb(outcome.customers, outcome.price, outcome.sold, outcome.zones, exact=False)
            else:
                # The same customers at the same price sell the same units, rounding included: a
                # repeat is not a second piece of evidence.
                key = (store_id, outcome.customers, outcome.price)
                if key in self._seen:
                    continue
                if len(self._seen) >= self.memory:
                    self._seen.clear()
                self._seen.add(key)
                self._absorb(outcome.customers, outcome.price, outcome.sold, outcome.zones, exact=True)
                self.samples += 1

    def _sigma_points(self) -> list[tuple[float, float, float]]:
        """The belief as five weighted points ``(demand per customer, reservation price, weight)``."""
        assert self._mean is not None
        a, b = self._mean
        c11, c12, c22 = self._cov
        l11 = math.sqrt(max(0.0, c11))
        l21 = c12 / l11 if l11 > 0 else 0.0
        l22 = math.sqrt(max(0.0, c22 - l21 * l21))
        reach = math.sqrt(3.0)
        raw = [
            (a, b, 1.0 / 3.0),
            (a + reach * l11, b + reach * l21, 1.0 / 6.0),
            (a - reach * l11, b - reach * l21, 1.0 / 6.0),
            (a, b + reach * l22, 1.0 / 6.0),
            (a, b - reach * l22, 1.0 / 6.0),
        ]
        floor_a, floor_b = max(1e-6, 0.05 * a), max(1e-9, 0.05 * b)
        return [(max(floor_a, x), max(floor_a, x) / max(floor_b, y), w) for x, y, w in raw]

    def uncertainty(self) -> float:
        """Standard deviation of the demand-per-customer estimate, relative to the estimate."""
        if self._mean is None:
            return self.prior_spread
        return math.sqrt(max(0.0, self._cov[0])) / max(1e-6, self._mean[0])

    # ------------------------------------------------------------------ pricing and supply

    def _expected_profit_price(self, obs: Observation, view: StoreView, shelf: int) -> int | None:
        """Price with the highest expected one-tick profit under the belief, for ``shelf`` units.
        ``obs`` carries the point estimate; the spread of the belief comes from its sigma points."""
        anchor = self.profit_price(obs, view.id, view.cost, stock=shelf)
        if anchor is None:
            return None
        points = self._sigma_points()
        customers = customers_by_zone(view.zones, view.rating)
        reach = max(2, round(self.search_reach * anchor))
        low = max(1, math.ceil(view.cost), anchor - reach)
        best_price, best_gain = anchor, -math.inf
        for price in sorted({anchor, *range(low, anchor + reach + 1, max(1, reach // 4))}):
            units = 0.0
            for per_customer, reserve, weight in points:
                fraction = max(0.0, 1.0 - price / reserve)
                want = 0
                for came in customers:
                    pool = jround(came * per_customer)
                    want += min(jround(pool * fraction), pool)
                units += weight * min(want, shelf)
            gain = units * (price - view.cost)
            if gain > best_gain + 1e-9:
                best_price, best_gain = price, gain
        return best_price

    def corrected(self, obs: Observation) -> Observation:
        return self.believed(obs)

    def relearn(self) -> None:
        self._learn()

    def plan(self, obs: Observation) -> list[Action]:
        # ``obs`` already carries our own estimate of the demand parameters.
        doubt = self.uncertainty()
        # The less we know, the faster the shelf buffer is built.
        self.supply_margin = max(type(self).supply_margin, min(self.safety_max, self.safety_factor * doubt))
        cancels, book = self.housekeeping(obs)
        prices: list[Action] = []
        wants: list[tuple[int, int]] = []
        ceiling = self.closed_price(obs) - 1
        for index, view in enumerate(self.views(obs, book.gone, prices)):
            target = self._expected_profit_price(obs, view, view.capacity)
            wanted = self._expected_profit_price(obs, view, view.shelf) if view.shelf > 0 else None
            if wanted is not None:
                step = max(1, round(self.explore_step * wanted))
                if doubt > self.settled:
                    # Two different prices are needed to tell demand per customer from the
                    # reservation price: alternate around the best price, in opposite directions
                    # in our stores.
                    up = (obs.tick + index) % 2 == 0
                    wanted = wanted + step if up else max(1, math.ceil(view.cost), wanted - step)
                streak = self._sold_out.get(view.id, 0)
                if doubt > self.settled and streak >= self.probe_after:
                    # Selling out exactly as predicted teaches nothing, and demand may be far
                    # larger than believed: raise the price until some stock is left over.
                    wanted += step * (streak - self.probe_after + 1)
                wanted = min(wanted, ceiling)
            demand = 0 if target is None else self.demand_at(obs, view, target)
            dropped, leftover = self.settle(obs, view, wanted, demand, book.gone, prices)
            cancels.extend(dropped)
            wants.append((view.id, self.top_up(view, demand, leftover)))
        return [*cancels, *prices, *self.restock(obs, wants, book)]

    # ------------------------------------------------------------------ auction

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if obs.auction is None or not final:
            return None
        top = self.ceiling(obs, rnd, self.value_share * self.worth_now(self.corrected(obs), rnd))
        paid = sorted(b for b in obs.closing_bids if b > 0)
        if paid:
            typical = paid[min(len(paid) - 1, math.floor(self.win_quantile * len(paid)))]
            amount = min(top, math.ceil(self.win_markup * typical) + 1)
        else:
            amount = math.floor(self.blind_share * top)
        if amount <= rnd.high_bid:
            # Somebody already stands above our estimate of the going rate: top it if still worth it.
            amount = min(top, rnd.high_bid + max(1, rnd.high_bid // 20))
        rescue = self.rescue_bid(obs, rnd)
        if rescue is not None:
            amount = max(amount, rescue)
        return self.legal_bid(obs, rnd, amount)


# --------------------------------------------------------------------------- 2. lookahead optimiser


class LookaheadOptimizer(_Strategist):
    """Optimises price over a short horizon with the exact rules and minimises the cost of supply.

    Price: every candidate is played forward a few ticks with :func:`project` (sales, fulfilment
    term, price term against the zone average inferred from past rating changes, customers that
    follow from the new rating) and the one with the highest total profit wins.

    Supply: cheapest suppliers that have room, longest contract, and the last delivery of every
    contract is sold back. One tick before a contract ends, cancelling refunds two ticks' worth
    less the penalty while only one delivery is given up, so a replacement is signed one tick
    early and the old contract is cancelled as soon as the replacement is delivering.
    """

    name = "lookahead_optimizer"
    description = "Exact forward model over a few ticks picks the price; supply cost is minimised, including selling back each contract's last delivery"

    #: Ticks played forward for every candidate price.
    horizon = 5
    #: Search window around the one-tick profit price, as shares of the reservation price.
    reach_down = 0.2
    reach_up = 0.05
    #: Candidate prices in the coarse pass over the window.
    coarse_points = 6
    #: The price in force is kept unless another one earns this much more over the horizon.
    switch_margin = 0.003
    #: Auction: share of the estimated store value it bids.
    value_share = 0.5

    def _sell_back_pays(self, obs: Observation) -> bool:
        """Is two ticks' refund worth more than one delivery bought anew at full length?"""
        duration = obs.max_contract_duration or 2
        keep = 1.0 - obs.params.contract_cancel_penalty_percent / 100.0
        return duration >= 3 and keep > duration / (2.0 * (duration - 1))

    def unit_cost(self, obs: Observation, store_id: int) -> float:
        """Cost of a delivered unit when the last delivery of each contract is sold back:
        ``D - 2 * (1 - penalty)`` ticks are paid for ``D - 2`` deliveries."""
        plain = super().unit_cost(obs, store_id)
        if not self._sell_back_pays(obs):
            return plain
        duration = obs.max_contract_duration or 2
        keep = 1.0 - obs.params.contract_cancel_penalty_percent / 100.0
        return plain * ((duration - 2.0 * keep) / (duration - 2.0)) / (duration / (duration - 1.0))

    def _search(self, obs: Observation, view: StoreView, shelf: int, horizon: int) -> int | None:
        """Price with the highest profit over ``horizon`` ticks when ``shelf`` units open the first.

        Rounding makes that profit jagged, so near-equal prices would alternate from tick to tick
        and supply would chase them; the price in force stays unless it is clearly beaten."""
        anchor = self.profit_price(obs, view.id, view.cost, stock=shelf)
        if anchor is None:
            return None
        reserve = self.reservation(obs)
        low = max(1, math.ceil(view.cost), anchor - max(2, round(self.reach_down * reserve)))
        high = max(low, min(math.ceil(reserve) - 1, anchor + max(1, round(self.reach_up * reserve))))
        rival = self.rival_price.get(view.id)

        def profit(price: int) -> float:
            sold, _, _, _ = project(
                view.zones,
                view.rating,
                price,
                shelf,
                view.capacity,
                None,
                horizon,
                obs.params,
                reserve,
                rival,
            )
            return sold * (price - view.cost)

        best_price, best = anchor, profit(anchor)
        step = max(1, (high - low) // self.coarse_points)
        for price in range(low, high + 1, step):
            gain = profit(price)
            if gain > best + 1e-9:
                best_price, best = price, gain
        while step > 1:  # narrow down around the best price found so far
            step = (step + 1) // 2
            for price in (best_price - step, best_price + step):
                if low <= price <= high:
                    gain = profit(price)
                    if gain > best + 1e-9:
                        best_price, best = price, gain
        current = view.price
        if current is None or current == best_price or not low <= current <= high:
            return best_price
        return current if profit(current) >= best - self.switch_margin * abs(best) else best_price

    def _sell_back(
        self, obs: Observation, view: StoreView, price: int, needed: int, gone: set[int]
    ) -> list[Action]:
        """Cancel contracts about to make their last delivery when the refund beats what that
        delivery is worth to us: the selling price for units without which ``needed`` could not
        be sold, their cost for units that refill the buffer, nothing for units that do not fit."""
        out: list[Action] = []
        if not self._sell_back_pays(obs):
            return out
        penalty = obs.params.contract_cancel_penalty_percent
        arriving = [c for c in self.contracts_for(obs, view.id, gone) if c.active and c.end_tick > obs.tick]
        on_shelf = view.stock + sum(c.qty for c in arriving)
        full = min(view.capacity, needed + self.buffer_units(view, needed))
        for c in sorted(arriving, key=lambda c: (-c.qty, c.id)):
            if c.end_tick != obs.tick + 1:
                continue
            without = on_shelf - c.qty
            for_sales = min(c.qty, max(0, needed - without))
            for_buffer = min(c.qty - for_sales, max(0, full - max(without, needed)))
            refund = contract_refund(
                offered_price=c.price,
                quantity_per_tick=c.qty,
                duration_ticks=c.duration,
                start_tick=c.start_tick,
                end_tick=c.end_tick,
                current_tick=obs.tick,
                penalty_percent=penalty,
            )
            if refund > for_sales * price + for_buffer * view.cost:
                out.append(CancelContract(c.id))
                gone.add(c.id)
                on_shelf = without
        if out:
            view.shelf = self.shelf_next(obs, view.id, gone)
        return out

    def plan(self, obs: Observation) -> list[Action]:
        cancels, book = self.housekeeping(obs)
        prices: list[Action] = []
        wants: list[tuple[int, int]] = []
        left = self.ticks_ahead(obs)
        horizon = self.horizon if left is None else max(1, min(self.horizon, left))
        sell_back = self._sell_back_pays(obs)
        for view in self.views(obs, book.gone, prices):
            target = self._search(obs, view, view.capacity, horizon)
            wanted = self._search(obs, view, view.shelf, horizon) if view.shelf > 0 else None
            if wanted is not None:
                needed = min(view.shelf, total_willing(view.pools, wanted, obs.params, obs.wholesale_mean))
                cancels.extend(self._sell_back(obs, view, wanted, needed, book.gone))
            demand = 0 if target is None else self.demand_at(obs, view, target)
            dropped, leftover = self.settle(obs, view, wanted, demand, book.gone, prices)
            cancels.extend(dropped)
            # Contracts that will be sold back on the next call must already be replaced by then.
            fading = 0
            if sell_back:
                fading = sum(
                    c.qty
                    for c in self.contracts_for(obs, view.id, book.gone)
                    if c.active and c.end_tick == obs.tick + 2
                )
            wants.append((view.id, self.top_up(view, demand, leftover, view.pipeline - fading)))
        return [*cancels, *prices, *self.restock(obs, wants, book)]

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if obs.auction is None or not final:
            return None
        amount = self.ceiling(obs, rnd, self.value_share * self.worth_now(obs, rnd))
        rescue = self.rescue_bid(obs, rnd)
        if rescue is not None:
            amount = max(amount, rescue)
        return self.legal_bid(obs, rnd, amount)


# --------------------------------------------------------------------------- 3. Monte Carlo planner


class MonteCarloPlanner(_Strategist):
    """Chooses price and order together by simulation.

    For every store it draws a handful of (price, units per tick to order) plans around the
    one-tick profit price and the matching order, plays each a few ticks ahead with
    :func:`project` (shelf, deliveries, waste, rating) under several scenarios for the rivals'
    average price, drawn around the value inferred from its own rating changes, and keeps the plan
    with the best mean outcome. The same scenarios score every plan, so plans are compared on
    equal terms.
    """

    name = "monte_carlo_planner"
    description = "Samples (price, order) plans per store and keeps the one with the best mean simulated outcome over random scenarios of the rivals' price"

    #: Plans compared per store and tick (the heuristic plan is always one of them).
    plans = 24
    #: Scenarios for the rivals' average price (drawn in antithetic pairs).
    scenarios = 4
    #: Ticks every plan is played forward.
    horizon = 4
    #: Spread of the sampled prices, as a share of the reservation price.
    price_spread = 0.07
    #: Sampled orders range over these multiples of the demand-matching order.
    order_low = 0.6
    order_high = 1.5
    #: Least spread of the rivals' price across scenarios, relative to the inferred value.
    rival_spread = 0.06
    #: Ticks beyond the horizon over which a rating change is credited.
    rating_ticks = 10
    #: Charge per unit of stock left at the end of the horizon, as a share of its cost.
    holding_cost = 0.02
    #: Auction: share of the estimated store value it will pay at most.
    value_share = 0.6
    store_cash_share = 0.5
    #: Auction: scenarios of the rivals' best bid, and their log-spread around past winning bids.
    bid_scenarios = 8
    bid_spread = 0.3
    #: Auction: before any round has closed, rivals are guessed in this range of our ceiling.
    blind_low = 0.05
    blind_high = 0.4

    def _rival_scenarios(self, view: StoreView) -> list[float | None]:
        base = self.rival_price.get(view.id)
        if base is None:
            return [None]  # no price signal so far: nobody to compare with
        spread = self.rival_spread * base
        history = self.rival_history.get(view.id, [])
        if len(history) >= 3:
            mean = sum(history) / len(history)
            spread = max(spread, math.sqrt(sum((x - mean) ** 2 for x in history) / (len(history) - 1)))
        out: list[float | None] = []
        for _ in range(max(1, self.scenarios // 2)):
            shock = self.rng.gauss(0.0, spread)
            out.extend((max(1.0, base + shock), max(1.0, base - shock)))
        return out

    def _rating_value(self, obs: Observation, view: StoreView, price: int, horizon: int) -> float:
        """Credits one rating point is worth after the horizon: the customers it brings, at the
        margin of ``price``, over a limited number of further ticks."""
        left = self.ticks_ahead(obs)
        ticks = self.rating_ticks if left is None else max(0, min(self.rating_ticks, left - horizon))
        reserve = self.reservation(obs)
        if ticks <= 0 or reserve <= 0:
            return 0.0
        gained = sum(
            pop * rivals / (view.rating + rivals) ** 2 for pop, rivals, count in view.zones if count > 0
        )
        per_customer = obs.params.demand_per_customer * max(0.0, 1.0 - price / reserve) * (price - view.cost)
        return gained * per_customer * ticks

    def choose(self, obs: Observation, view: StoreView, gone: set[int]) -> tuple[int | None, int]:
        """The best sampled plan: ``(price to aim for, units per tick to order now)``."""
        opening = view.shelf if view.shelf > 0 else view.capacity
        anchor = self.profit_price(obs, view.id, view.cost, stock=opening)
        if anchor is None:
            return None, 0
        reserve = self.reservation(obs)
        left = self.ticks_ahead(obs)
        horizon = self.horizon if left is None else max(1, min(self.horizon, left))
        arriving = [self.pipeline(obs, view.id, ahead, gone) for ahead in range(2, horizon + 1)]
        can_order = self.supply_duration(obs) is not None

        def matching(price: int) -> int:
            if not can_order:
                return 0
            want = self.demand_at(obs, view, price)
            return max(0, self.top_up(view, want, max(0, view.shelf - want)))

        low = max(1, math.ceil(view.cost))
        high = max(low, math.ceil(reserve) - 1)
        spread = self.price_spread * reserve
        candidates = {(anchor, matching(anchor))}
        for _ in range(self.plans - 1):
            price = min(high, max(low, anchor + round(self.rng.gauss(0.0, spread))))
            qty = round(matching(price) * self.rng.uniform(self.order_low, self.order_high))
            candidates.add((price, qty))
        rivals = self._rival_scenarios(view)
        rating_value = self._rating_value(obs, view, anchor, horizon)
        holding = self.holding_cost * view.cost
        best: tuple[float, int, int] | None = None
        for price, qty in sorted(candidates):
            inflow = [units + qty for units in arriving]
            total = 0.0
            for rival in rivals:
                sold, rating, stock, wasted = project(
                    view.zones,
                    view.rating,
                    price,
                    view.shelf,
                    view.capacity,
                    inflow,
                    horizon,
                    obs.params,
                    reserve,
                    rival,
                )
                total += sold * (price - view.cost) - wasted * view.cost - holding * stock
                total += rating_value * (rating - view.rating)
            mean = total / len(rivals)
            if best is None or mean > best[0] + 1e-9:
                best = (mean, price, qty)
        assert best is not None
        return best[1], best[2]

    def plan(self, obs: Observation) -> list[Action]:
        cancels, book = self.housekeeping(obs)
        prices: list[Action] = []
        wants: list[tuple[int, int]] = []
        for view in self.views(obs, book.gone, prices):
            price, qty = self.choose(obs, view, book.gone)
            demand = 0 if price is None else self.demand_at(obs, view, price)
            dropped, _ = self.settle(obs, view, price, demand, book.gone, prices)
            cancels.extend(dropped)
            wants.append((view.id, qty))
        return [*cancels, *prices, *self.restock(obs, wants, book)]

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if obs.auction is None or not final:
            return None
        value = self.worth_now(obs, rnd)
        top = self.ceiling(obs, rnd, self.value_share * value)
        paid = [b for b in obs.closing_bids if b > 0]
        rivals: list[float] = []
        for _ in range(self.bid_scenarios):
            if paid:
                guess = self.rng.choice(paid) * math.exp(self.rng.gauss(0.0, self.bid_spread))
            else:
                guess = top * self.rng.uniform(self.blind_low, self.blind_high)
            rivals.append(max(float(rnd.high_bid), guess))
        # Candidate bids sit just above each simulated rival; keep the one with the best mean gain.
        amount, best_gain = 0, 0.0
        for rival in rivals:
            bid = math.floor(rival) + 1
            if bid > top:
                continue
            gain = sum(1 for other in rivals if bid > other) / len(rivals) * (value - bid)
            if gain > best_gain:
                amount, best_gain = bid, gain
        rescue = self.rescue_bid(obs, rnd)
        if rescue is not None:
            amount = max(amount, rescue)
        return self.legal_bid(obs, rnd, amount)


# --------------------------------------------------------------------------- 4. zone-average follower


class ZoneAverageFollower(_Strategist):
    """Shadows the going price of its zones.

    A store's rating moves by a fulfilment term it can compute and a price term that depends on
    the zone's sales-weighted average price. Subtracting the first from the observed change gives
    the second, and with it the average (see :meth:`_Strategist._digest`). The follower prices a
    fixed percentage below that average, never under cost plus a small margin; a store alone in
    its zones, or one that has no reading yet, uses the one-tick profit price.
    """

    name = "zone_average_follower"
    description = "Infers each zone's average selling price from its own rating changes and prices a fixed percentage below it"

    #: How far below the inferred zone average it prices.
    undercut = 0.04
    #: Lowest price, as a multiple of unit cost.
    cost_floor = 1.05
    #: Auction: share of the estimated store value it bids (a moderate bidder).
    value_share = 0.35
    store_cash_share = 0.4

    def target_price(self, obs: Observation, view: StoreView) -> int | None:
        base = self.profit_price(obs, view.id, view.cost)
        average = self.zone_average.get(view.id)
        if base is None or view.alone or average is None:
            return base
        # Above the one-tick profit price a higher price loses both profit and rating, so the
        # average is followed downwards only (which also keeps a wrong reading from running away).
        floor = math.ceil(view.cost * self.cost_floor)
        return max(min(base, floor), min(base, round(average * (1.0 - self.undercut))))

    def plan(self, obs: Observation) -> list[Action]:
        cancels, prices, wants, book = self.follow(obs, self.target_price)
        return [*cancels, *prices, *self.restock(obs, wants, book)]

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if obs.auction is None or not final:
            return None
        amount = self.ceiling(obs, rnd, self.value_share * self.worth_now(obs, rnd))
        rescue = self.rescue_bid(obs, rnd)
        if rescue is not None:
            amount = max(amount, rescue)
        return self.legal_bid(obs, rnd, amount)


# --------------------------------------------------------------------------- 5. market controller


class MarketController(_Strategist):
    """Goes for control: of zones in the auction, of cheap supply afterwards.

    Auction: a store that shares a zone with one it already owns is worth clearly more to it
    (two stores take a larger share of the zone and leave less room for a rival), and zones with
    fewer stores than usual are preferred.

    Playing: it contracts the cheapest suppliers for the longest term at a premium that puts it
    ahead of every list-price request, and holds more of their capacity than a one-tick profit
    maximiser needs, as much as its shelves take without waste. The extra volume is sold, at a
    price lowered until demand absorbs it; rivals are left with the dearer suppliers. Supply is
    cancelled only when it would not fit on the shelf.
    """

    name = "market_controller"
    description = "Pays up for stores that let it dominate a zone and hoards the cheapest suppliers' capacity at a premium, selling the extra volume"

    #: It takes more than its share of the cheap suppliers before it looks at the dearer ones.
    fair_factor = 1.5
    #: Deliveries held, as a multiple of the demand at the one-tick profit price.
    hold_factor = 1.25
    #: Credits offered above the listed price.
    premium = 3
    #: Lowest price, as a multiple of unit cost.
    cost_floor = 1.1
    #: Auction: share of the estimated store value it bids for an ordinary store.
    value_share = 0.45
    store_cash_share = 0.5
    #: Auction: multiplier for a store that shares a zone with one it owns.
    synergy = 1.6
    #: Auction: bounds of the preference for zones with fewer stores than the map's average.
    crowd_low = 0.7
    crowd_high = 1.5

    def entry_price(self, obs: Observation) -> float:
        return float(self.cheapest_price(obs) + self.premium)

    def zone_preference(self, obs: Observation, rnd: RoundInfo) -> float:
        """Above 1 for zones with fewer stores than the map's average, below 1 for crowded ones."""
        zone_ids = self.round_zones(obs, rnd)
        if not zone_ids:
            return 1.0
        typical = sum(len(z.store_ids) for z in obs.zones.values()) / len(obs.zones)
        here = sum(len(obs.zones[z].store_ids) for z in zone_ids) / len(zone_ids)
        if typical <= 0 or here <= 0:
            return 1.0
        return max(self.crowd_low, min(self.crowd_high, typical / here))

    def shares_zone(self, obs: Observation, rnd: RoundInfo) -> bool:
        """Does the store on offer serve a zone in which we already own a store?"""
        mine = set(obs.my_store_ids) - {rnd.store_id}
        return any(mine.intersection(obs.zones[z].store_ids) for z in self.round_zones(obs, rnd))

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if obs.auction is None or not final:
            return None
        worth = self.value_share * self.worth_now(obs, rnd) * self.zone_preference(obs, rnd)
        if self.shares_zone(obs, rnd):
            # The store that completes a zone is worth clearly more, and all spare cash may go on it.
            amount = self.ceiling(obs, rnd, worth * self.synergy, share=1.0)
        else:
            amount = self.ceiling(obs, rnd, worth)
        rescue = self.rescue_bid(obs, rnd)
        if rescue is not None:
            amount = max(amount, rescue)
        return self.legal_bid(obs, rnd, amount)

    def plan(self, obs: Observation) -> list[Action]:
        cancels, book = self.housekeeping(obs)
        prices: list[Action] = []
        wants: list[tuple[int, int]] = []
        for view in self.views(obs, book.gone, prices):
            best = self.profit_price(obs, view.id, view.cost)
            if best is None:
                cancels.extend(self.settle(obs, view, None, 0, book.gone, prices)[0])
                continue
            hold = min(view.capacity, math.ceil(self.hold_factor * self.demand_at(obs, view, best)))
            # Sell what is held: the price at which demand takes the whole delivery.
            floor = math.ceil(view.cost * self.cost_floor)
            volume_price = min(max(best, floor), self.clearing_price(obs, view, floor, units=hold))
            dropped, leftover = self.settle(obs, view, volume_price, hold, book.gone, prices)
            cancels.extend(dropped)
            wants.append((view.id, self.top_up(view, hold, leftover)))
        return [*cancels, *prices, *self.restock(obs, wants, book, extra=self.premium)]


# --------------------------------------------------------------------------- 6. contrarian


class Contrarian(_Strategist):
    """Does the opposite of the crowd.

    Auction: bids only on stores nobody has bid on, and joins a contested round only when it
    would otherwise end with no store. Supply: the supplier with the most idle capacity, not the
    cheapest, so it never queues behind the rush. Price: against the trend of what the other
    sellers in its zones charge (inferred from its own rating changes): while they cut prices it
    keeps a high-margin niche, while they raise prices it undercuts them.
    """

    name = "contrarian"
    description = "Bids only on stores nobody else wants, buys from the supplier with the most idle capacity and prices against the trend of the zone average"

    #: The idlest supplier needs no restraint.
    fair_factor = None
    #: Relative change of the rivals' average price that counts as a trend.
    trend_band = 0.02
    #: Falling prices: stay this far above the one-tick profit price.
    niche_markup = 0.06
    #: Rising prices: this far below the rivals' average.
    undercut = 0.07
    #: Lowest price, as a multiple of unit cost.
    cost_floor = 1.05
    #: Auction: share of the estimated store value it bids on an unwanted store.
    value_share = 0.3
    store_cash_share = 0.35
    #: Auction: danger of ending with no store (see ``squeeze``) from which contested rounds are joined.
    join_squeeze = 0.5

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        #: Current stance per store: -1 niche (prices were falling), +1 undercut (rising), 0 neutral.
        self.stance: dict[int, int] = {}

    @staticmethod
    def idle_first(obs: Observation) -> list[SupplierInfo]:
        """Suppliers by free capacity, most first (cheaper first among equals)."""
        return sorted(obs.suppliers.values(), key=lambda s: (-s.free, s.price, s.id))

    def entry_price(self, obs: Observation) -> float:
        ladder = self.idle_first(obs)
        return float(ladder[0].price) if ladder else 0.0

    def trend(self, store_id: int) -> int:
        """Direction of the rivals' average price: -1 falling, +1 rising, 0 flat or unknown.

        The last two readings are compared with the three before them, so that a single step of
        one rival back and forth is not taken for a trend."""
        history = self.rival_history.get(store_id, [])
        if len(history) < 4:
            return 0
        earlier = history[-5:-2]
        before = sum(earlier) / len(earlier)
        change = (sum(history[-2:]) / 2.0 - before) / before if before > 0 else 0.0
        return 1 if change > self.trend_band else -1 if change < -self.trend_band else 0

    def target_price(self, obs: Observation, view: StoreView) -> int | None:
        base = self.profit_price(obs, view.id, view.cost)
        rivals = self.rival_price.get(view.id)
        if base is None or view.alone or rivals is None:
            self.stance.pop(view.id, None)
            return base
        fresh = view.id in self.outcomes and self.outcomes[view.id].rival_price is not None
        direction = self.trend(view.id) if fresh else 0
        if direction != 0:
            self.stance[view.id] = direction
        stance = self.stance.get(view.id, 0)
        floor = math.ceil(view.cost * self.cost_floor)
        top = max(floor, math.ceil(self.reservation(obs)) - 1)
        if stance < 0:  # the crowd is cutting prices: do not follow it down
            return min(top, max(floor, round(base * (1.0 + self.niche_markup))))
        if stance > 0:  # the crowd is raising prices: undercut it
            return min(base, max(floor, round(rivals * (1.0 - self.undercut))))
        return base

    def plan(self, obs: Observation) -> list[Action]:
        cancels, prices, wants, book = self.follow(obs, self.target_price)
        return [*cancels, *prices, *self.restock(obs, wants, book, suppliers=self.idle_first(obs))]

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if obs.auction is None or not final:
            return None
        amount = 0
        if rnd.high_bid == 0:
            amount = self.ceiling(obs, rnd, self.value_share * self.worth_now(obs, rnd))
        elif self.squeeze(obs, rnd) >= self.join_squeeze:
            amount = self.ceiling(obs, rnd, self.worth_now(obs, rnd))  # no bargain hunting any more
        rescue = self.rescue_bid(obs, rnd)
        if rescue is not None:
            amount = max(amount, rescue)
        return self.legal_bid(obs, rnd, amount)


# --------------------------------------------------------------------------- 7. leader hunter


class LeaderHunter(_Strategist):
    """A counter-strategy against last-moment bidders and against whoever is winning.

    Auction: it bids as soon as a round opens, high enough that a bidder who waits for the last
    moment to add a small step has to pay a substantial price, and raises when outbid until its
    limit. Playing: it looks up the leader of the standings (itself excluded), finds its own stores
    that share a zone with a store of that team and sells there at a small margin over cost, which
    drags the zone average down and the leader's rating with it; elsewhere it uses the one-tick
    profit price. At the cheapest supplier it offers a premium for queue priority.
    """

    name = "leader_hunter"
    description = "Bids early so that snipers pay, then undercuts the standings leader wherever their stores share a zone"

    #: Margin over unit cost in zones shared with the leader.
    undercut_margin = 0.12
    #: Credits offered above the listed price at the cheapest supplier.
    premium = 2
    #: Where it pays for priority it takes what it needs, not a fair share.
    greedy_cheapest = True
    #: A new leader replaces the hunted team only when ahead of it by this share of its score.
    retarget_margin = 0.01
    #: Auction: share of the estimated store value it will pay at most.
    value_share = 0.55
    store_cash_share = 0.6
    #: Auction: opening bid as a share of its limit.
    opening_share = 0.6
    #: Auction: raise over the bid to beat, as a share of its limit.
    raise_share = 0.08

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        #: The team currently hunted.
        self.target: str | None = None

    def entry_price(self, obs: Observation) -> float:
        return float(self.cheapest_price(obs) + self.premium)

    def leader(self, obs: Observation) -> str | None:
        """The team to hunt: the best-placed other team, once somebody is actually ahead.

        Supply follows the price, so a target that changed with every swing of the standings
        would leave shelves over- and under-stocked in turn: the hunted team is kept until
        another one is clearly ahead of it."""
        others = [s for s in obs.standings if s.team != obs.me]
        if not others:
            self.target = None
            return None
        best = max(others, key=lambda s: s.score)
        hunted = next((s for s in others if s.team == self.target), None)
        if hunted is not None and best.score <= hunted.score * (1.0 + self.retarget_margin):
            return hunted.team
        if len(others) > 1 and all(s.score == best.score for s in others):
            self.target = None  # nobody leads yet
        else:
            self.target = best.team
        return self.target

    @staticmethod
    def meets(obs: Observation, store_id: int, team: str) -> bool:
        """Does ``store_id`` serve a zone in which ``team`` owns a store?"""
        store = obs.stores.get(store_id)
        for zone_id in (store.zone_ids or ()) if store is not None else ():
            zone = obs.zones.get(zone_id)
            if zone is None:
                continue
            for other_id in zone.store_ids:
                other = obs.stores.get(other_id)
                if other is not None and other_id != store_id and other.owner == team:
                    return True
        return False

    def plan(self, obs: Observation) -> list[Action]:
        leader = self.leader(obs)

        def target(obs: Observation, view: StoreView) -> int | None:
            base = self.profit_price(obs, view.id, view.cost)
            if base is None or leader is None or not self.meets(obs, view.id, leader):
                return base
            return min(base, max(1, math.ceil(view.cost * (1.0 + self.undercut_margin))))

        cancels, prices, wants, book = self.follow(obs, target)
        low = self.cheapest_price(obs)
        cheapest = frozenset(s.id for s in obs.suppliers.values() if s.price == low)
        greedy = cheapest if self.greedy_cheapest else frozenset()
        orders = self.restock(obs, wants, book, extra=self.premium, extra_at=cheapest, greedy_at=greedy)
        return [*cancels, *prices, *orders]

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if obs.auction is None or rnd.leader == obs.me:
            return None
        top = self.ceiling(obs, rnd, self.value_share * self.worth_now(obs, rnd))
        rescue = self.rescue_bid(obs, rnd)
        if rescue is not None:
            top = max(top, rescue)
        opening = math.ceil(self.opening_share * top)
        if rnd.high_bid < opening:
            amount = opening
        else:  # outbid above the opening: raise by a step, as long as the limit allows
            amount = min(top, rnd.high_bid + max(1, math.ceil(self.raise_share * top)))
        return self.legal_bid(obs, rnd, amount)


OPPONENTS: tuple[type[BaseOpponent], ...] = (
    BayesianEstimator,
    LookaheadOptimizer,
    MonteCarloPlanner,
    ZoneAverageFollower,
    MarketController,
    Contrarian,
    LeaderHunter,
)
