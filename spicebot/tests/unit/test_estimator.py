"""The demand estimator recovers the hidden demand parameters from exact simulated sales."""

from __future__ import annotations

import random

import pytest

from spicebot.rules.formulas import demand_fraction, demand_pool, jround
from spicebot.strategy.estimator import DemandEstimator

MEAN = 22.0  # mean supplier price; the reservation price is k times this


def sales(customers: int, price: int, per_customer: float, k: float) -> int:
    """Exactly what the server would sell to a store with unlimited stock."""
    pool = demand_pool(customers, per_customer)
    return min(pool, jround(pool * demand_fraction(price, k, MEAN)))


def fresh(min_spread: float = 2.0) -> DemandEstimator:
    return DemandEstimator(
        prior_per_customer=1.5, prior_reservation=3.0 * MEAN, min_spread=min_spread, max_points=800
    )


def test_without_observations_it_returns_the_beliefs() -> None:
    est = fresh()
    assert est.estimate() == (1.5, 66.0) and not est.identified and est.observations == 0


@pytest.mark.parametrize(
    ("per_customer", "k"), [(1.5, 3.0), (0.9, 1.84), (2.1, 4.2), (1.14, 2.2), (2.5, 2.0), (0.6, 3.6)]
)
def test_two_prices_are_enough_to_recover_both_hidden_parameters(per_customer: float, k: float) -> None:
    est = fresh()
    for customers, price in ((310, 30), (265, 38)):
        est.observe(price, customers, sales(customers, price, per_customer, k), sold_out=False)
    a, r = est.estimate()
    assert est.identified
    assert a == pytest.approx(per_customer, rel=0.06) and r == pytest.approx(k * MEAN, rel=0.06)


def test_many_noisy_observations_converge() -> None:
    rng = random.Random(4)
    est = fresh()
    for _ in range(60):
        customers, price = rng.randint(80, 500), rng.randint(27, 36)
        est.observe(price, customers, sales(customers, price, 1.31, 2.4), sold_out=False)
    a, r = est.estimate()
    assert a == pytest.approx(1.31, rel=0.02) and r == pytest.approx(2.4 * MEAN, rel=0.02)


def test_one_price_level_rescales_the_level_and_keeps_the_believed_reservation_price() -> None:
    est = fresh()
    est.observe(40, 300, sales(300, 40, 0.75, 3.0), sold_out=False)  # half the believed appetite
    a, r = est.estimate()
    assert not est.identified and r == 66.0 and a == pytest.approx(0.75, rel=0.03)
    est.observe(41, 300, sales(300, 41, 0.75, 3.0), sold_out=False)
    assert not est.identified, "a one-credit difference does not measure a slope"


def test_a_shelf_that_sells_nothing_caps_the_reservation_price() -> None:
    est = fresh()
    est.observe(44, 300, 0, sold_out=False)  # true reservation price is 40.5: nobody buys at 44
    a, r = est.estimate()
    assert r == 44 and a == 1.5
    est.observe(36, 300, sales(300, 36, 1.5, 1.84), sold_out=False)
    a, r = est.estimate()
    assert 36 < r <= 44, "sales at 36 and none at 44 bracket the reservation price"
    est.observe(31, 280, sales(280, 31, 1.5, 1.84), sold_out=False)
    a, r = est.estimate()
    assert est.identified and r == pytest.approx(1.84 * MEAN, rel=0.06) and a == pytest.approx(1.5, rel=0.08)


def test_sales_above_the_believed_reservation_price_raise_it() -> None:
    est = fresh()
    est.observe(70, 300, sales(300, 70, 1.5, 4.2), sold_out=False)
    _, r = est.estimate()
    assert r > 70


def test_an_empty_shelf_is_only_a_lower_bound() -> None:
    est = fresh()
    est.observe(44, 300, 0, sold_out=True)  # nothing to sell: says nothing about demand
    assert est.observations == 0
    est.observe(44, 300, 60, sold_out=True)  # sold out below what we expected anyway: nothing new
    assert est.estimate() == (1.5, 66.0) and not est.identified
    # Sold out far above the expected sales: demand is higher than believed, the estimate must move.
    est.observe(44, 300, 240, sold_out=True)
    a, r = est.estimate()
    assert r == 66.0 and a == pytest.approx(240 / 300 / (1 - 44 / 66), rel=0.01)


def test_sold_out_observations_never_count_as_a_measured_slope() -> None:
    est = fresh()
    for price in (30, 40, 50):
        est.observe(price, 300, 200, sold_out=True)
    assert not est.identified, "lower bounds at different prices do not measure a slope"
    a, _ = est.estimate()
    assert a >= 200 / 300 / (1 - 50 / 66) * 0.6


def test_a_measurement_does_not_get_lost_when_later_sales_cluster_at_one_price() -> None:
    est = fresh()
    est.observe(30, 300, sales(300, 30, 1.2, 2.5), sold_out=False)
    est.observe(38, 300, sales(300, 38, 1.2, 2.5), sold_out=False)
    assert est.identified
    for _ in range(200):
        est.observe(34, 300, sales(300, 34, 1.2, 2.5), sold_out=False)
    a, r = est.estimate()
    assert est.identified and a == pytest.approx(1.2, rel=0.05) and r == pytest.approx(2.5 * MEAN, rel=0.05)


def test_old_sold_out_bounds_stop_mattering_once_exact_sales_explain_them() -> None:
    est = fresh()
    est.observe(40, 300, 100, sold_out=True)  # at least 0.33 per customer at 40
    for customers, price in ((300, 50), (280, 58), (310, 54)):
        est.observe(price, customers, sales(customers, price, 2.2, 4.0), sold_out=False)
    a, r = est.estimate()
    assert a == pytest.approx(2.2, rel=0.06) and r == pytest.approx(4.0 * MEAN, rel=0.06)


def test_degenerate_inputs_are_ignored() -> None:
    est = fresh()
    est.observe(40, 0, 10, sold_out=False)
    est.observe(0, 100, 10, sold_out=False)
    assert est.observations == 0
