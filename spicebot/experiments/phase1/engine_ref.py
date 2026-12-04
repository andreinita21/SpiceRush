"""Reference re-implementation of the Spice Rush PLAYING tick, ported line-by-line from
game-server SimulationEngine / ContractService / ContractRefundCalculator / ScoringService.

Used in Phase 1 only to check that our reading of the rules reproduces the real server's numbers.
"""
import math
from dataclasses import dataclass, field
from typing import Optional


def jround(x: float) -> int:
    """Java Math.round(double): nearest long, ties toward positive infinity."""
    f = math.floor(x)
    return int(f) + 1 if (x - f) >= 0.5 else int(f)


@dataclass
class Params:
    demand_per_customer: float = 1.5
    elasticity_k: float = 3.0
    fulfillment_target: float = 0.8
    fulfillment_reward_scale: float = 0.02
    stockout_penalty_scale: float = 0.05
    rating_delta_scale: float = 0.05
    min_rating: float = 0.5
    max_rating: float = 5.0
    initial_rating: float = 3.0
    cancel_penalty_percent: int = 20
    playing_ticks: int = 50
    max_contract_duration_fraction: float = 0.1

    def max_duration(self) -> int:
        return max(1, min(self.playing_ticks, math.floor(self.playing_ticks * self.max_contract_duration_fraction)))


@dataclass
class Store:
    id: int
    name: str
    capacity: int
    owner: Optional[str] = None
    rating: float = 3.0
    price: Optional[int] = None       # None = never set (sells at 0)
    stock: Optional[int] = None       # None = no inventory row yet (never delivered)


@dataclass
class Zone:
    id: int
    name: str
    population: int
    store_ids: list = field(default_factory=list)


@dataclass
class Supplier:
    id: int
    name: str
    price: int
    capacity: int
    used: int = 0


@dataclass
class Contract:
    id: int
    team: str
    supplier: int
    store: int
    qty: int
    price: int
    duration: int
    submitted: int
    end: int
    start: Optional[int] = None
    status: str = "QUEUED"


def refund(c: Contract, current_tick: int, penalty_percent: int) -> int:
    if c.start is None and current_tick >= c.end:
        return 0
    cost_per_tick = c.price * c.qty
    original = cost_per_tick * c.duration
    remaining_ticks = c.duration
    if c.start is not None:
        remaining_ticks = max(0, c.duration - (current_tick - c.start))
    remaining_cost = cost_per_tick * remaining_ticks
    penalty = (remaining_cost // 100) * penalty_percent + (remaining_cost % 100) * penalty_percent // 100
    return max(0, min(original, remaining_cost - penalty))


def allocate_stock(stock: int, demand: list) -> list:
    allocated = [0] * len(demand)
    total = sum(demand)
    if total == 0 or stock == 0:
        return allocated
    available = min(stock, total)
    leftover = available
    remainders = []
    for i, d in enumerate(demand):
        num = available * d
        allocated[i] = num // total
        leftover -= allocated[i]
        remainders.append(num % total)
    order = sorted(range(len(demand)), key=lambda i: (-remainders[i], i))
    for i in range(leftover):
        allocated[order[i]] += 1
    return allocated


class World:
    def __init__(self, params: Params, zones, stores, suppliers, balances):
        self.p = params
        self.zones = sorted(zones, key=lambda z: z.id)
        self.stores = {s.id: s for s in stores}
        self.suppliers = {s.id: s for s in suppliers}
        self.balance = dict(balances)
        self.revenue = {t: 0 for t in balances}
        self.contracts = []
        self.tick = 0
        self.next_contract_id = 1
        self.log = []

    # ---- player actions -------------------------------------------------
    def submit(self, team, supplier, store, qty, price, duration, contract_id=None):
        cost = price * qty * duration
        assert self.balance[team] >= cost, "insufficient balance"
        self.balance[team] -= cost
        cid = contract_id if contract_id is not None else self.next_contract_id
        self.next_contract_id = max(self.next_contract_id, cid) + 1
        c = Contract(cid, team, supplier, store, qty, price, duration, self.tick, self.tick + duration)
        self.contracts.append(c)
        return c

    def cancel(self, cid):
        c = next(x for x in self.contracts if x.id == cid)
        assert c.status in ("QUEUED", "ACTIVE")
        c.status = "CANCELLED"
        r = refund(c, self.tick, self.p.cancel_penalty_percent)
        self.balance[c.team] += r
        if c.start is not None:
            self.suppliers[c.supplier].used -= c.qty
        return r

    def set_price(self, store, price):
        self.stores[store].price = price

    # ---- scoring ----------------------------------------------------------
    def score(self, team):
        min_cost = min(s.price for s in self.suppliers.values())
        inv = sum((s.stock or 0) * min_cost for s in self.stores.values() if s.owner == team)
        ref = sum(refund(c, self.tick, self.p.cancel_penalty_percent)
                  for c in self.contracts if c.team == team and c.status in ("QUEUED", "ACTIVE"))
        return self.balance[team] + inv + ref

    # ---- one simulation tick ------------------------------------------------
    def step(self):
        p = self.p
        self.tick += 1
        tick = self.tick
        info = {"tick": tick, "delivered": {}, "sold": {}, "willing": {}, "pools": {}, "customers": {}}
        contracts = sorted(self.contracts, key=lambda c: c.id)
        active = [c for c in contracts if c.status == "ACTIVE"]
        # 2. deliveries
        for c in active:
            st = self.stores[c.store]
            avail = st.capacity - (st.stock or 0)
            d = min(c.qty, avail)
            if d <= 0:
                continue
            st.stock = (st.stock or 0) + d
            info["delivered"][c.id] = d
        # 3. queue: expire overdue, then activate by offeredPrice desc (stable => id asc on ties)
        queued = [c for c in contracts if c.status == "QUEUED"]
        for c in queued:
            if tick >= c.end:
                c.status = "EXPIRED"
        by_supplier = {}
        for c in queued:
            if tick < c.end:
                by_supplier.setdefault(c.supplier, []).append(c)
        for sid, cs in by_supplier.items():
            sup = self.suppliers[sid]
            for c in sorted(cs, key=lambda c: -c.price):
                if sup.capacity - sup.used >= c.qty and c.status == "QUEUED":
                    c.status, c.start = "ACTIVE", tick
                    sup.used += c.qty
        # 4. expire actives that were active at tick start
        for c in active:
            if tick >= c.end and c.status == "ACTIVE":
                c.status = "EXPIRED"
                self.suppliers[c.supplier].used -= c.qty
        # 5. shopping
        prices = [s.price for s in self.suppliers.values()]
        wholesale = sum(prices) / len(prices) if prices else 0.0
        k = p.elasticity_k
        demand_by_store = {}
        for z in self.zones:
            owned = [self.stores[i] for i in z.store_ids if self.stores[i].owner is not None]
            if not owned:
                continue
            total_rating = sum(s.rating for s in owned)
            for s in owned:
                customers = jround(z.population * s.rating / total_rating) if total_rating > 0 else z.population // len(owned)
                pool = jround(customers * p.demand_per_customer)
                demand_by_store.setdefault(s.id, []).append({"zone": z.id, "pool": pool, "customers": customers, "sold": 0, "willing": 0})
        sales = []      # (zone, store, qty, unit_price) in server order
        book = {}
        for sid, txs in demand_by_store.items():
            st = self.stores[sid]
            txs.sort(key=lambda t: t["zone"])
            pools = [t["pool"] for t in txs]
            item_price = st.price or 0
            fraction = 1.0 if (wholesale <= 0 or k <= 0) else max(0.0, 1.0 - item_price / (k * wholesale))
            willing = [jround(pl * fraction) for pl in pools]
            demand = [min(w, pl) for w, pl in zip(willing, pools)]
            sold_total = 0
            if st.stock is not None:
                alloc = allocate_stock(st.stock, demand)
                for i, take in enumerate(alloc):
                    if take == 0:
                        continue
                    sales.append((txs[i]["zone"], sid, take, item_price))
                    txs[i]["sold"] = take
                    sold_total += take
                if sold_total > 0:
                    st.stock -= sold_total
            rev = item_price * sold_total if item_price > 0 else 0
            if rev > 0:
                self.balance[st.owner] += rev
                self.revenue[st.owner] += rev
            demanded = sum(min(w, pl) for w, pl in zip(willing, pools))
            book[sid] = (demanded, sold_total)
            info["sold"][sid] = sold_total
            info["willing"][sid] = demanded
            info["pools"][sid] = pools
            info["customers"][sid] = [t["customers"] for t in txs]
        # 6. ratings
        price_delta = {}
        by_zone = {}
        for sale in sales:
            by_zone.setdefault(sale[0], []).append(sale)
        for zone_sales in by_zone.values():
            if len({s[1] for s in zone_sales}) < 2:
                continue
            units = sum(s[2] for s in zone_sales)
            avg = sum(float(s[3]) * s[2] for s in zone_sales) / units
            if avg == 0:
                continue
            for _, sid, qty, unit in zone_sales:
                diff = (avg - unit) / avg
                weight = qty / book[sid][1]
                price_delta[sid] = price_delta.get(sid, 0.0) + weight * diff * p.rating_delta_scale
        info["rating_delta"] = {}
        for sid, (demanded, sold) in book.items():
            if demanded <= 0:
                f_delta = 0.0
            else:
                fulfilled = sold / demanded
                f_delta = ((fulfilled - p.fulfillment_target) * p.fulfillment_reward_scale
                           if fulfilled >= p.fulfillment_target
                           else -(p.fulfillment_target - fulfilled) * p.stockout_penalty_scale)
            st = self.stores[sid]
            delta = f_delta + price_delta.get(sid, 0.0)
            info["rating_delta"][sid] = (f_delta, price_delta.get(sid, 0.0))
            st.rating = min(p.max_rating, max(p.min_rating, st.rating + delta))
        self.log.append(info)
        return info
