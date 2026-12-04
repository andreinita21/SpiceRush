"""The PLAYING-phase world model: the server's tick, contracts and scoring, in process.

Ported from ``SimulationEngine``, ``ContractService``, ``PricingService`` and ``ScoringService``
and validated against the real server (experiment E2, replayed by ``test_rules_golden``). It is
used by the simulator and, read-only, by the bot's forecasts.

Scope: one product per map, which is what the game defines (README "one product with uniform
quality"). The server code is structurally multi-product; if a map ever lists several products
this model must not be trusted and callers are expected to detect that during discovery.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from spicebot.rules.formulas import (
    GameParams,
    allocate_stock,
    clamp_rating,
    contract_refund,
    customers_for,
    demand_fraction,
    demand_pool,
    fulfillment_delta,
    jround,
    max_contract_duration,
)

QUEUED, ACTIVE, EXPIRED, CANCELLED = "QUEUED", "ACTIVE", "EXPIRED", "CANCELLED"


class RuleViolation(Exception):
    """An action the server would reject. ``code`` mirrors the server's code where it has one."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


@dataclass(slots=True)
class Store:
    id: int
    name: str
    capacity: int
    owner: str | None = None
    rating: float = 0.0
    #: ``None`` = never priced: the server then sells at 0.
    price: int | None = None
    #: ``None`` = no inventory row yet (nothing was ever delivered), so nothing can be sold.
    stock: int | None = None


@dataclass(slots=True)
class Zone:
    id: int
    name: str
    population: int
    #: In the order the server iterates them (insertion order of the zone's store list).
    store_ids: tuple[int, ...]


@dataclass(slots=True)
class Supplier:
    id: int
    name: str
    price: int
    capacity: int
    used: int = 0

    @property
    def free(self) -> int:
        return self.capacity - self.used


@dataclass(slots=True)
class Contract:
    id: int
    team: str
    supplier_id: int
    store_id: int
    qty: int
    price: int
    duration: int
    submitted_tick: int
    end_tick: int
    start_tick: int | None = None
    status: str = QUEUED

    @property
    def live(self) -> bool:
        return self.status in (QUEUED, ACTIVE)

    @property
    def cost_per_tick(self) -> int:
        return self.price * self.qty


@dataclass(slots=True)
class StoreTick:
    """What happened to one owned store during a tick."""

    customers: list[int] = field(default_factory=list)  # per served zone, ordered by zone id
    pools: list[int] = field(default_factory=list)
    willing: int = 0
    sold: int = 0
    revenue: int = 0
    delivered: int = 0
    wasted: int = 0  # contracted units that did not fit on the shelf
    fulfillment_delta: float = 0.0
    price_delta: float = 0.0


@dataclass(slots=True)
class TickReport:
    tick: int
    stores: dict[int, StoreTick]
    activated: list[int]
    expired: list[int]
    finished: bool


@dataclass(frozen=True, slots=True)
class Limits:
    """Per-team contract budgets (application.yml ``security.max-*-contracts-per-team``)."""

    max_live_contracts: int
    max_total_contracts: int


class World:
    def __init__(
        self,
        params: GameParams,
        *,
        playing_ticks: int,
        zones: Iterable[Zone],
        stores: Iterable[Store],
        suppliers: Iterable[Supplier],
        balances: Mapping[str, int],
        limits: Limits | None = None,
    ) -> None:
        self.params = params
        self.playing_ticks = playing_ticks
        self.zones = sorted(zones, key=lambda z: z.id)
        self.stores = {s.id: s for s in stores}
        self.suppliers = {s.id: s for s in suppliers}
        self.balance = dict(balances)
        self.revenue = dict.fromkeys(balances, 0)
        self.limits = limits
        self.contracts: dict[int, Contract] = {}
        self.tick = 0
        self.finished = False
        self._next_contract_id = 1
        self._contracts_by_team: dict[str, int] = {}

    # ------------------------------------------------------------------ derived values

    @property
    def wholesale_mean(self) -> float:
        prices = [s.price for s in self.suppliers.values()]
        return sum(prices) / len(prices) if prices else 0.0

    @property
    def cheapest_supplier_price(self) -> int:
        return min((s.price for s in self.suppliers.values()), default=0)

    @property
    def max_duration(self) -> int:
        return max_contract_duration(self.playing_ticks, self.params.max_contract_duration_fraction)

    def stores_of(self, team: str) -> list[Store]:
        return [s for s in self.stores.values() if s.owner == team]

    def live_contracts(self, team: str | None = None) -> list[Contract]:
        return [c for c in self.contracts.values() if c.live and (team is None or c.team == team)]

    def refund_value(self, c: Contract) -> int:
        return contract_refund(
            offered_price=c.price,
            quantity_per_tick=c.qty,
            duration_ticks=c.duration,
            start_tick=c.start_tick,
            end_tick=c.end_tick,
            current_tick=self.tick,
            penalty_percent=self.params.contract_cancel_penalty_percent,
        )

    def score(self, team: str) -> int:
        """Net worth (ScoringService.computeScoreBreakdown)."""
        inventory = sum((s.stock or 0) for s in self.stores.values() if s.owner == team)
        contracts = sum(self.refund_value(c) for c in self.contracts.values() if c.team == team and c.live)
        return self.balance[team] + inventory * self.cheapest_supplier_price + contracts

    # ------------------------------------------------------------------ player actions

    def set_price(self, team: str, store_id: int, price: int) -> None:
        """PricingService.setPrice. Allowed whenever the game is not finished."""
        if self.finished:
            raise RuleViolation("WRONG_PHASE", "prices can only change during AUCTION or PLAYING")
        store = self.stores.get(store_id)
        if store is None:
            raise RuleViolation("OUTSIDE_GAME_MAP", "store is outside the selected game map")
        if store.owner != team:
            raise RuleViolation("NOT_OWNER", f"team does not own store {store_id}")
        if isinstance(price, bool) or not isinstance(price, int) or price < 1:
            raise RuleViolation("INVALID", "price must be an integer of at least 1")
        store.price = price

    def submit_contract(
        self, team: str, supplier_id: int, store_id: int, qty: int, price: int, duration: int
    ) -> Contract:
        """ContractService.submitContract, with its checks in the server's order."""
        if self.finished:
            raise RuleViolation("WRONG_PHASE", "supplier contracts are only available during PLAYING")
        supplier = self.suppliers.get(supplier_id)
        store = self.stores.get(store_id)
        if supplier is None or store is None:
            raise RuleViolation("OUTSIDE_GAME_MAP", "supplier or store is outside the selected game map")
        if store.owner != team:
            raise RuleViolation("NOT_OWNER", f"team does not own store {store_id}")
        if any(isinstance(v, bool) or not isinstance(v, int) for v in (qty, price, duration)):
            raise RuleViolation("INVALID", "price, quantity and duration must be integers")
        if price <= 0 or qty <= 0 or duration <= 0:
            raise RuleViolation("INVALID", "price, quantity and duration must be positive")
        if price < supplier.price:
            raise RuleViolation(
                "INVALID", f"offeredPrice must be at least the supplier's listed price of {supplier.price}"
            )
        if qty > supplier.capacity:
            raise RuleViolation(
                "INVALID", f"quantity per tick must not exceed supplier capacity of {supplier.capacity}"
            )
        if duration > self.max_duration:
            raise RuleViolation(
                "INVALID", f"contract duration must not exceed the limit of {self.max_duration} ticks"
            )
        if self.limits is not None:
            if self._contracts_by_team.get(team, 0) >= self.limits.max_total_contracts:
                raise RuleViolation("CONTRACT_LIMIT", "the team contract budget is exhausted")
            if len(self.live_contracts(team)) >= self.limits.max_live_contracts:
                raise RuleViolation("CONTRACT_LIMIT", "the team contract budget is exhausted")
        cost = price * qty * duration
        if self.balance[team] < cost:
            raise RuleViolation("INVALID", f"insufficient balance: need {cost}")
        self.balance[team] -= cost
        contract = Contract(
            id=self._next_contract_id,
            team=team,
            supplier_id=supplier_id,
            store_id=store_id,
            qty=qty,
            price=price,
            duration=duration,
            submitted_tick=self.tick,
            end_tick=self.tick + duration,
        )
        self._next_contract_id += 1
        self._contracts_by_team[team] = self._contracts_by_team.get(team, 0) + 1
        self.contracts[contract.id] = contract
        return contract

    def cancel_contract(self, team: str, contract_id: int) -> int:
        """ContractService.cancelContract. Returns the refund credited."""
        if self.finished:
            raise RuleViolation("WRONG_PHASE", "supplier contracts are only available during PLAYING")
        contract = self.contracts.get(contract_id)
        if contract is None:
            raise RuleViolation("INVALID", f"contract not found: {contract_id}")
        if contract.team != team:
            raise RuleViolation("INVALID", "contract does not belong to this team")
        if not contract.live:
            raise RuleViolation("CONFLICT", f"contract already {contract.status}")
        refund = self.refund_value(contract)
        contract.status = CANCELLED
        self.balance[team] += refund
        if contract.start_tick is not None:
            self.suppliers[contract.supplier_id].used -= contract.qty
        return refund

    # ------------------------------------------------------------------ the tick

    def step(self) -> TickReport:
        """Advance one tick in the server's order: deliver, queue, expire, shop, rate, finish."""
        if self.finished:
            raise RuleViolation("WRONG_PHASE", "the game is finished")
        p = self.params
        self.tick += 1
        tick = self.tick
        report: dict[int, StoreTick] = {}
        ordered = sorted(self.contracts.values(), key=lambda c: c.id)
        active = [c for c in ordered if c.status == ACTIVE]

        # 2. Deliveries from contracts that were ACTIVE when the tick began, capped by shelf space.
        for c in active:
            store = self.stores[c.store_id]
            entry = report.setdefault(store.id, StoreTick())
            available = store.capacity - (store.stock or 0)
            delivered = min(c.qty, available)
            if delivered > 0:
                store.stock = (store.stock or 0) + delivered
                entry.delivered += delivered
            entry.wasted += c.qty - max(0, delivered)

        # 3. Supplier queues: expire overdue requests, then activate by offered price (stable: id breaks ties).
        expired: list[int] = []
        activated: list[int] = []
        queued = [c for c in ordered if c.status == QUEUED]
        for c in queued:
            if tick >= c.end_tick:
                c.status = EXPIRED
                expired.append(c.id)
        by_supplier: dict[int, list[Contract]] = {}
        for c in queued:
            if c.status == QUEUED:
                by_supplier.setdefault(c.supplier_id, []).append(c)
        for supplier_id, waiting in by_supplier.items():
            supplier = self.suppliers[supplier_id]
            for c in sorted(waiting, key=lambda c: -c.price):
                if supplier.free >= c.qty:
                    c.status, c.start_tick = ACTIVE, tick
                    supplier.used += c.qty
                    activated.append(c.id)

        # 4. Expire contracts that were active at tick start; their capacity frees only now.
        for c in active:
            if tick >= c.end_tick and c.status == ACTIVE:
                c.status = EXPIRED
                self.suppliers[c.supplier_id].used -= c.qty
                expired.append(c.id)

        # 5. Shopping.
        wholesale = self.wholesale_mean
        demand_by_store: dict[int, list[tuple[int, int, int]]] = {}  # store -> [(zone id, customers, pool)]
        for z in self.zones:
            owned = [self.stores[i] for i in z.store_ids if self.stores[i].owner is not None]
            if not owned:
                continue
            total_rating = sum(s.rating for s in owned)
            for s in owned:
                customers = customers_for(z.population, s.rating, total_rating, len(owned))
                demand_by_store.setdefault(s.id, []).append(
                    (z.id, customers, demand_pool(customers, p.demand_per_customer))
                )

        sales: list[tuple[int, int, int, int]] = []  # (zone id, store id, units, unit price), server order
        book: dict[int, tuple[int, int]] = {}
        for store_id, rows in demand_by_store.items():
            store = self.stores[store_id]
            rows.sort(key=lambda r: r[0])
            entry = report.setdefault(store_id, StoreTick())
            entry.customers = [r[1] for r in rows]
            entry.pools = [r[2] for r in rows]
            price = store.price or 0
            fraction = demand_fraction(price, p.demand_elasticity_k, wholesale)
            demand = [min(jround(pool * fraction), pool) for pool in entry.pools]
            sold = 0
            if store.stock is not None:
                for (zone_id, _, _), take in zip(rows, allocate_stock(store.stock, demand), strict=True):
                    if take:
                        sales.append((zone_id, store_id, take, price))
                        sold += take
                store.stock -= sold
            revenue = price * sold
            if revenue > 0:
                assert store.owner is not None
                self.balance[store.owner] += revenue
                self.revenue[store.owner] += revenue
            entry.willing, entry.sold, entry.revenue = sum(demand), sold, revenue
            book[store_id] = (entry.willing, sold)

        # 6. Ratings: fulfilment plus price relative to the sales-weighted zone average.
        price_delta: dict[int, float] = {}
        by_zone: dict[int, list[tuple[int, int, int, int]]] = {}
        for sale in sales:
            by_zone.setdefault(sale[0], []).append(sale)
        for zone_sales in by_zone.values():
            if len({s[1] for s in zone_sales}) < 2:
                continue  # no competing sale in this zone: no price signal
            units = sum(s[2] for s in zone_sales)
            average = sum(float(s[3]) * s[2] for s in zone_sales) / units
            if average == 0:
                continue
            for _, store_id, qty, unit_price in zone_sales:
                weight = qty / book[store_id][1]
                price_delta[store_id] = (
                    price_delta.get(store_id, 0.0)
                    + weight * ((average - unit_price) / average) * p.rating_delta_scale
                )
        for store_id, (demanded, sold) in book.items():
            store = self.stores[store_id]
            entry = report[store_id]
            entry.fulfillment_delta = fulfillment_delta(demanded, sold, p)
            entry.price_delta = price_delta.get(store_id, 0.0)
            store.rating = clamp_rating(store.rating + entry.fulfillment_delta + entry.price_delta, p)

        # 7. Finish after the configured number of ticks.
        if tick >= self.playing_ticks:
            self.finished = True
        return TickReport(tick, report, activated, expired, self.finished)
