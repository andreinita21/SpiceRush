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
    """
    reserve = reservation_price(params.demand_elasticity_k, wholesale_mean)
    if reserve <= 0 or not pools:
        return None
    top = min(max_price, max(1, math.ceil(reserve)))
    best: tuple[int, int, float] | None = None
    for price in range(max(1, math.ceil(unit_cost)), top + 1):
        units = total_willing(pools, price, params, wholesale_mean)
        if stock is not None:
            units = min(units, stock)
        if units <= 0:
            continue
        profit = units * (price - unit_cost)
        if best is None or profit > best[2] + 1e-9:
            best = (price, units, profit)
    return best


def closed_price(params: GameParams, wholesale_mean: float, factor: float, max_price: int) -> int:
    """A price at which nobody is willing to buy, so an empty shelf causes no stock-out penalty."""
    reserve = reservation_price(params.demand_elasticity_k, wholesale_mean)
    if reserve <= 0:
        return max_price  # no reservation price known: the API maximum is the only safe choice
    return min(max_price, max(math.floor(reserve) + 1, math.ceil(reserve * factor)))
