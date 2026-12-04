"""The game's arithmetic as pure functions, ported line by line from the server.

Every function names the server code it mirrors (paths relative to
``game-server/src/main/java/com/hackathon/retail/``). The port was checked against the real
server in experiment E2: identical ratings, stock, balances, revenue and scores over a scripted
40-tick game. ``tests/unit/test_rules_golden.py`` replays that server trace on every test run.

Nothing here knows about a particular map or game: every number is an argument.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from spicebot.api.contract import MAX_PLAYING_TICKS

#: Contract timing, from the rules of the game (docs/GAME_RULES.md, section 6; checked on the
#: server in experiment E2). A contract signed during tick T with duration D activates at T + 1 and
#: delivers at T + 2 ... T + D: the first delivery comes two ticks after signing, there are at most
#: D - 1 of them, and so the shortest contract that delivers anything lasts two ticks.
FIRST_DELIVERY_AFTER_TICKS = 2
SHORTEST_DELIVERING_DURATION = 2

#: Half of the search window of :func:`playing_ticks_range`, in "steps": one step of the duration
#: limit covers about 1 / fraction game lengths. The inverse is found by trying the forward formula
#: on every length within a few steps of the arithmetic guess, so its rounding cannot hide a match.
_INVERSE_MIN_STEP = 4
_INVERSE_STEP_PAD = 2
_INVERSE_STEPS = 2


def jround(x: float) -> int:
    """Java ``Math.round(double)``: nearest integer, ties toward positive infinity.

    Python's built-in ``round`` uses banker's rounding and would differ on .5 cases.
    """
    f = math.floor(x)
    return int(f) + 1 if (x - f) >= 0.5 else int(f)


@dataclass(frozen=True, slots=True)
class GameParams:
    """Rule parameters that are configurable per game (GameInitRequest / GameProperties)."""

    demand_per_customer: float
    demand_elasticity_k: float
    fulfillment_target: float
    fulfillment_reward_scale: float
    stockout_penalty_scale: float
    rating_delta_scale: float
    initial_rating: float
    min_rating: float
    max_rating: float
    contract_cancel_penalty_percent: int
    max_contract_duration_fraction: float


# --------------------------------------------------------------------------- demand


def customers_for(population: int, rating: float, total_rating: float, owned_stores: int) -> int:
    """Customers a store attracts from one zone (SimulationEngine.simulateShopping).

    ``total_rating`` and ``owned_stores`` cover the zone's stores that have an owner; unowned
    stores get no customers.
    """
    if total_rating > 0:
        return jround(population * rating / total_rating)
    return population // owned_stores if owned_stores else 0


def demand_pool(customers: int, demand_per_customer: float) -> int:
    """Maximum units those customers would buy at price zero."""
    return jround(customers * demand_per_customer)


def reservation_price(elasticity_k: float, wholesale_mean: float) -> float:
    """Price at which nobody buys: ``k`` times the mean listed supplier price of the product."""
    return elasticity_k * wholesale_mean


def demand_fraction(price: int, elasticity_k: float, wholesale_mean: float) -> float:
    """Share of the pool willing to buy at ``price``. An unset price counts as 0 (everyone buys)."""
    if wholesale_mean <= 0 or elasticity_k <= 0:
        return 1.0
    return max(0.0, 1.0 - price / (elasticity_k * wholesale_mean))


def willing_demand(pool: int, price: int, elasticity_k: float, wholesale_mean: float) -> int:
    return jround(pool * demand_fraction(price, elasticity_k, wholesale_mean))


def allocate_stock(stock: int, demand: Sequence[int]) -> list[int]:
    """Split one shelf across zones in proportion to demand (SimulationEngine.allocateStock).

    Whole units; leftovers go to the largest remainders, ties to the earlier (lower zone id) entry.
    """
    allocated = [0] * len(demand)
    total = sum(demand)
    if total == 0 or stock == 0:
        return allocated
    available = min(stock, total)
    leftover = available
    remainders = []
    for i, d in enumerate(demand):
        numerator = available * d
        allocated[i] = numerator // total
        leftover -= allocated[i]
        remainders.append(numerator % total)
    order = sorted(range(len(demand)), key=lambda i: (-remainders[i], i))
    for i in range(leftover):
        allocated[order[i]] += 1
    return allocated


# --------------------------------------------------------------------------- ratings


def fulfillment_delta(demanded: int, sold: int, p: GameParams) -> float:
    """Rating change from how much of the willing demand was served (computeFulfillmentDelta)."""
    if demanded <= 0:
        return 0.0
    fulfilled = sold / demanded
    if fulfilled >= p.fulfillment_target:
        return (fulfilled - p.fulfillment_target) * p.fulfillment_reward_scale
    return -(p.fulfillment_target - fulfilled) * p.stockout_penalty_scale


def clamp_rating(rating: float, p: GameParams) -> float:
    return min(p.max_rating, max(p.min_rating, rating))


# --------------------------------------------------------------------------- contracts


def max_contract_duration(playing_ticks: int, fraction: float) -> int:
    """Longest allowed ``durationTicks`` (ContractService.submitContract)."""
    return max(1, min(playing_ticks, math.floor(playing_ticks * fraction)))


def playing_ticks_range(
    duration_limit: int, fraction: float, *, max_ticks: int = MAX_PLAYING_TICKS
) -> tuple[int, int]:
    """Game lengths consistent with an observed duration limit (inverse of the formula above).

    Returns an inclusive ``(low, high)``. With the default fraction of 0.1 a limit of 4 means
    40..49 ticks. The inverse is computed by searching the forward formula, so it shares the
    server's floating-point behaviour. ``max_ticks`` is the server's validation bound for
    ``playingTicks`` (GameInitRequest).
    """
    guess = round(duration_limit / fraction)
    span = _INVERSE_STEPS * max(_INVERSE_MIN_STEP, math.ceil(1 / fraction) + _INVERSE_STEP_PAD)
    matches = [
        t
        for t in range(max(1, guess - span), min(max_ticks, guess + span) + 1)
        if max_contract_duration(t, fraction) == duration_limit
    ]
    if not matches:  # unreachable for valid inputs; fall back to the analytic estimate
        return max(1, guess), max(1, guess)
    return matches[0], matches[-1]


def contract_refund(
    *,
    offered_price: int,
    quantity_per_tick: int,
    duration_ticks: int,
    start_tick: int | None,
    end_tick: int,
    current_tick: int,
    penalty_percent: int,
) -> int:
    """Cash returned by cancelling now; also the contract's value in the score
    (ContractRefundCalculator.calculate).

    The refund clock starts at activation (``start_tick``), while deliveries stop at ``end_tick``,
    which was fixed when the contract was signed.
    """
    if start_tick is None and current_tick >= end_tick:
        return 0
    cost_per_tick = offered_price * quantity_per_tick
    original = cost_per_tick * duration_ticks
    remaining_ticks = duration_ticks
    if start_tick is not None:
        remaining_ticks = max(0, duration_ticks - (current_tick - start_tick))
    remaining_cost = cost_per_tick * remaining_ticks
    penalty = (remaining_cost // 100) * penalty_percent + (remaining_cost % 100) * penalty_percent // 100
    return max(0, min(original, remaining_cost - penalty))


def deliveries_left(*, start_tick: int | None, end_tick: int, current_tick: int) -> int:
    """Deliveries an ACTIVE contract will still make after ``current_tick`` if the game goes on.

    An active contract delivers on every tick from ``start_tick + 1`` to ``end_tick`` inclusive.
    A queued contract activated on the next tick would first deliver two ticks from now.
    """
    if start_tick is None:
        return max(0, end_tick - (current_tick + 1))
    return max(0, end_tick - max(current_tick, start_tick))
