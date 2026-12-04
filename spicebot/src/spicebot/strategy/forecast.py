"""Demand forecasting from public data, using the validated formulas.

Sales on the next tick are fully determined by ratings that are already published, plus our own
price and stock: rivals' prices only move *future* ratings. So these are exact computations,
not statistical forecasts, as long as the rule parameters are right.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from spicebot.core.model import Observation
from spicebot.rules.formulas import (
    GameParams,
    customers_for,
    demand_fraction,
    demand_pool,
    jround,
    reservation_price,
)


def zone_pools(obs: Observation, store_id: int, *, assume_owned: bool = False) -> list[int] | None:
    """Demand pool per served zone (ordered by zone id) for the next tick.

    Returns ``None`` when the store's zone membership is unknown. With ``assume_owned`` the store
    is counted among the owned stores even if nobody owns it yet (used to value a store at auction).
    """
    store = obs.stores.get(store_id)
    if store is None or store.zone_ids is None:
        return None
    pools: list[int] = []
    for zone_id in sorted(store.zone_ids):
        zone = obs.zones.get(zone_id)
        if zone is None:
            return None
        rivals = [
            obs.stores[i]
            for i in zone.store_ids
            if i != store_id and i in obs.stores and obs.stores[i].owner is not None
        ]
        if store.owner is None and not assume_owned:
            pools.append(0)
            continue
        total = store.rating + sum(r.rating for r in rivals)
        customers = customers_for(zone.population, store.rating, total, len(rivals) + 1)
        pools.append(demand_pool(customers, obs.params.demand_per_customer))
    return pools


def total_willing(pools: Sequence[int], price: int, params: GameParams, wholesale_mean: float) -> int:
    """Units customers are willing to buy across all served zones at ``price``."""
    fraction = demand_fraction(price, params.demand_elasticity_k, wholesale_mean)
    return sum(min(jround(pool * fraction), pool) for pool in pools)


def peak_profit_per_customer(params: GameParams, wholesale_mean: float, unit_cost: float) -> float:
    """Profit per customer and tick at the best price of the linear demand curve, shelf never empty.

    A customer buys ``d * (1 - p / r)`` units at price ``p`` (``d`` units at price zero, nothing at
    the reservation price ``r``); with unit cost ``c`` the profit ``d * (1 - p / r) * (p - c)`` peaks
    at ``p = (r + c) / 2``, where it is ``d * (r - c)^2 / (4 r)``."""
    reservation = reservation_price(params.demand_elasticity_k, wholesale_mean)
    if reservation <= 0 or unit_cost >= reservation:
        return 0.0
    return params.demand_per_customer * (reservation - unit_cost) ** 2 / (4.0 * reservation)


#: Up to this many candidate prices every one is tried; beyond it only a window around the
#: analytic optimum, which is where the best price must lie (see :func:`best_price`).
_EXHAUSTIVE_PRICES = 300
#: Half-width of that window: _WINDOW_REACH times the distance over which the profit parabola
#: loses one unit of demand, plus a price per zone and _WINDOW_PAD more for rounding. Checked
#: against the exhaustive search on random cases (tests/unit/test_baseline.py).
_WINDOW_REACH = 2.0
_WINDOW_PAD = 4
#: A candidate replaces the best so far only if it is better by more than floating-point noise,
#: so equal profits keep the lower price.
_TIE = 1e-9


def best_price(
    pools: Sequence[int],
    *,
    stock: int | None,
    unit_cost: float,
    params: GameParams,
    wholesale_mean: float,
    max_price: int,
) -> tuple[int, int, float] | None:
    """Price that maximises one tick's profit ``units * (price - unit_cost)``.

    ``stock`` caps the units (``None`` = unlimited). With limited stock the best price is the one
    at which willing demand just matches the shelf: more revenue per unit and no unserved demand.
    Returns ``(price, units, profit)`` or ``None`` if no price yields a sale. Ties go to the lower
    price, which is kinder to the rating.

    Where goods are dear the range of prices is wide (thousands of credits). Demand is linear up
    to rounding, so profit is a parabola with a ripple of at most one unit's margin: the best
    whole price lies within a bounded distance of the parabola's peak (or of the price at which
    demand falls to the stock, if that is higher), and only that window is searched.
    """
    reserve = reservation_price(params.demand_elasticity_k, wholesale_mean)
    if reserve <= 0 or not pools:
        return None
    top = min(max_price, max(1, math.ceil(reserve)))
    low = max(1, math.ceil(unit_cost))
    if top - low <= _EXHAUSTIVE_PRICES:
        return _best_in(pools, range(low, top + 1), stock, unit_cost, params, wholesale_mean)

    total_pool = sum(pools)
    peak = (reserve + unit_cost) / 2.0
    if stock is not None and 0 < stock < total_pool:
        # Below this price demand exceeds the shelf, and profit only rises with the price.
        peak = max(peak, reserve * (1.0 - stock / total_pool))
    # One unit of demand is lost every reserve / pool credits and is worth at most the margin at
    # the peak; the parabola loses that much within sqrt(margin * reserve / pool) credits.
    margin = max(1.0, reserve - unit_cost)
    reach = math.sqrt(margin * reserve / max(1, total_pool))
    half = math.ceil(
        _WINDOW_REACH * reach + _WINDOW_REACH * reserve / max(1, total_pool) + len(pools) + _WINDOW_PAD
    )
    window = range(max(low, math.floor(peak) - half), min(top, math.ceil(peak) + half) + 1)
    return _best_in(pools, window, stock, unit_cost, params, wholesale_mean)


def _best_in(
    pools: Sequence[int],
    prices: range,
    stock: int | None,
    unit_cost: float,
    params: GameParams,
    wholesale_mean: float,
) -> tuple[int, int, float] | None:
    best: tuple[int, int, float] | None = None
    for price in prices:
        units = total_willing(pools, price, params, wholesale_mean)
        if stock is not None:
            units = min(units, stock)
        if units <= 0:
            continue
        profit = units * (price - unit_cost)
        if best is None or profit > best[2] + _TIE:
            best = (price, units, profit)
    return best


def closed_price(params: GameParams, wholesale_mean: float, factor: float, max_price: int) -> int:
    """A price at which nobody is willing to buy, so an empty shelf causes no stock-out penalty."""
    reserve = reservation_price(params.demand_elasticity_k, wholesale_mean)
    if reserve <= 0:
        return max_price  # no reservation price known: the API maximum is the only safe choice
    return min(max_price, max(math.floor(reserve) + 1, math.ceil(reserve * factor)))
