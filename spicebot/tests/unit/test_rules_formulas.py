from __future__ import annotations

import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from spicebot.rules.engine import ACTIVE, QUEUED, Limits, RuleViolation, Store, Supplier, World, Zone
from spicebot.rules.formulas import (
    GameParams,
    allocate_stock,
    contract_refund,
    customers_for,
    deliveries_left,
    demand_pool,
    jround,
    max_contract_duration,
    playing_ticks_range,
    willing_demand,
)

P = GameParams(1.5, 3.0, 0.8, 0.02, 0.05, 0.05, 3.0, 0.5, 5.0, 20, 0.1)


def test_jround_matches_java_math_round() -> None:
    assert [jround(x) for x in (0.5, 1.5, 2.5, -0.5, -1.5, 2.4999, 0.49999999999999994, 1e9 + 0.5)] == [
        1,
        2,
        3,
        0,
        -1,
        2,
        0,
        1_000_000_001,
    ]


def test_manual_worked_example() -> None:
    """Game Manual, 'How Ratings Work': 200 customers, two stores rated 3.0, wholesale mean 20."""
    assert customers_for(200, 3.0, 6.0, 2) == 100 and demand_pool(100, 1.5) == 150
    assert willing_demand(150, 20, 3.0, 20.0) == 100 and willing_demand(150, 40, 3.0, 20.0) == 50
    assert willing_demand(150, 60, 3.0, 20.0) == 0 and willing_demand(150, 0, 3.0, 20.0) == 150


def test_manual_allocation_example() -> None:
    assert allocate_stock(7, [40, 60]) == [3, 4]  # shares 2.8 and 4.2
    assert allocate_stock(30, [20, 40]) == [10, 20]  # slide 29
    assert allocate_stock(1, [5, 5]) == [1, 0]  # tie goes to the lower zone id


@given(st.integers(0, 5000), st.lists(st.integers(0, 2000), min_size=1, max_size=6))
def test_allocation_invariants(stock: int, demand: list[int]) -> None:
    out = allocate_stock(stock, demand)
    assert sum(out) == min(stock, sum(demand))
    assert all(0 <= a <= d for a, d in zip(out, demand, strict=True))
    total = sum(demand)
    if total:
        exact = [min(stock, total) * d / total for d in demand]
        assert all(abs(a - e) < 1 for a, e in zip(out, exact, strict=True))  # never off by a whole unit


@given(
    st.integers(1, 100_000),
    st.integers(1, 1000),
    st.integers(1, 500),
    st.integers(0, 600),
    st.integers(0, 600),
    st.integers(0, 100),
)
def test_refund_is_bounded_and_never_grows_with_time(
    price: int, qty: int, dur: int, wait: int, elapsed: int, pen: int
) -> None:
    start = 10 + wait
    kw = {
        "offered_price": price,
        "quantity_per_tick": qty,
        "duration_ticks": dur,
        "end_tick": 10 + dur,
        "penalty_percent": pen,
    }
    paid = price * qty * dur
    now = contract_refund(start_tick=start, current_tick=start + elapsed, **kw)
    later = contract_refund(start_tick=start, current_tick=start + elapsed + 1, **kw)
    assert 0 <= later <= now <= paid
    if pen == 0 and elapsed == 0:
        assert now == paid
    if elapsed >= dur:
        assert now == 0


def test_refund_examples_from_the_manual_and_slides() -> None:
    base = {
        "offered_price": 50,
        "quantity_per_tick": 10,
        "duration_ticks": 5,
        "end_tick": 15,
        "penalty_percent": 20,
    }
    assert contract_refund(start_tick=11, current_tick=13, **base) == 1200  # manual: cancelled after tick 13
    assert contract_refund(start_tick=None, current_tick=14, **base) == 2000  # queued: 80% of everything
    assert contract_refund(start_tick=None, current_tick=15, **base) == 0  # queued at endTick: nothing
    slide = {
        "offered_price": 10,
        "quantity_per_tick": 10,
        "duration_ticks": 10,
        "end_tick": 10,
        "penalty_percent": 20,
    }
    assert contract_refund(start_tick=1, current_tick=6, **slide) == 400  # slide 30


@given(st.integers(1, 100_000), st.sampled_from([0.05, 0.1, 0.2, 0.25, 0.5, 1.0]))
def test_duration_limit_inverse_contains_the_truth(ticks: int, fraction: float) -> None:
    limit = max_contract_duration(ticks, fraction)
    low, high = playing_ticks_range(limit, fraction)
    assert low <= ticks <= high
    assert max_contract_duration(low, fraction) == limit == max_contract_duration(high, fraction)
    assert limit == max(1, min(ticks, math.floor(ticks * fraction)))


def test_deliveries_left() -> None:
    # signed at tick 10 for 5 ticks (end 15), active from 11: delivers on 12..15
    assert [deliveries_left(start_tick=11, end_tick=15, current_tick=t) for t in (11, 12, 14, 15, 16)] == [
        4,
        3,
        1,
        0,
        0,
    ]
    assert deliveries_left(start_tick=None, end_tick=15, current_tick=10) == 4  # would activate at 11
    assert deliveries_left(start_tick=None, end_tick=15, current_tick=14) == 0  # too late to deliver


# ---------------------------------------------------------------- engine rules and invariants


def tiny_world(balance: int = 10_000, ticks: int = 30, limits: Limits | None = None) -> World:
    return World(
        P,
        playing_ticks=ticks,
        zones=[Zone(1, "Z1", 300, (1, 2)), Zone(2, "Z2", 200, (2, 3))],
        stores=[Store(1, "A1", 300, "A", 3.0), Store(2, "B1", 250, "B", 3.0), Store(3, "N", 200, None, 3.0)],
        suppliers=[Supplier(1, "cheap", 10, 100), Supplier(2, "dear", 14, 900)],
        balances={"A": balance, "B": balance},
        limits=limits,
    )


@pytest.mark.parametrize(
    ("args", "match"),
    [
        (("A", 1, 2, 10, 10, 3), "does not own"),
        (("A", 9, 1, 10, 10, 3), "OUTSIDE_GAME_MAP"),
        (("A", 1, 1, 10, 9, 3), "listed price of 10"),
        (("A", 1, 1, 101, 10, 3), "supplier capacity of 100"),
        (("A", 1, 1, 10, 10, 4), "limit of 3 ticks"),
        (("A", 1, 1, 0, 10, 3), "must be positive"),
        (("A", 1, 1, 10.0, 10, 3), "must be integers"),
        (("A", 2, 1, 900, 14, 3), "insufficient balance"),
    ],
)
def test_contract_rejections_mirror_the_server(args: tuple, match: str) -> None:
    w = tiny_world()
    with pytest.raises(RuleViolation, match=match):
        w.submit_contract(*args)
    assert w.balance["A"] == 10_000 and not w.contracts  # nothing charged, nothing created


def test_contract_budgets() -> None:
    w = tiny_world(limits=Limits(max_live_contracts=2, max_total_contracts=3))
    first = w.submit_contract("A", 2, 1, 1, 14, 2)
    w.submit_contract("A", 2, 1, 1, 14, 2)
    with pytest.raises(RuleViolation, match="CONTRACT_LIMIT"):
        w.submit_contract("A", 2, 1, 1, 14, 2)
    w.cancel_contract("A", first.id)
    w.submit_contract("A", 2, 1, 1, 14, 2)
    w.cancel_contract("A", 2)
    with pytest.raises(RuleViolation, match="CONTRACT_LIMIT"):  # total budget counts cancelled ones too
        w.submit_contract("A", 2, 1, 1, 14, 2)


def test_contract_timeline_and_queue_priority() -> None:
    w = tiny_world(balance=100_000)
    low = w.submit_contract("A", 1, 1, 60, 10, 3)  # id 1, list price
    high = w.submit_contract("B", 1, 2, 60, 11, 3)  # id 2, pays more: goes first
    small = w.submit_contract("A", 1, 1, 40, 10, 3)  # id 3, fits in what is left
    w.set_price("A", 1, 1_000_000)
    w.set_price("B", 2, 1_000_000)
    w.step()
    assert (high.status, small.status, low.status) == (ACTIVE, ACTIVE, QUEUED) and w.suppliers[1].used == 100
    assert w.stores[1].stock is None  # activation tick delivers nothing
    w.step()
    assert w.stores[2].stock == 60 and w.stores[1].stock == 40
    r3 = w.step()  # end tick: last delivery, then expiry; the queued one dies unrefunded
    assert w.stores[2].stock == 120 and set(r3.expired) == {1, 2, 3} and w.suppliers[1].used == 0
    assert w.balance["A"] == 100_000 - 60 * 10 * 3 - 40 * 10 * 3
    with pytest.raises(RuleViolation, match="already EXPIRED"):
        w.cancel_contract("A", low.id)


def test_cancel_rules() -> None:
    w = tiny_world()
    c = w.submit_contract("A", 1, 1, 10, 10, 3)
    with pytest.raises(RuleViolation, match="does not belong"):
        w.cancel_contract("B", c.id)
    with pytest.raises(RuleViolation, match="not found"):
        w.cancel_contract("A", 99)
    assert w.cancel_contract("A", c.id) == 240 and w.balance["A"] == 10_000 - 300 + 240


def test_unowned_stores_get_no_customers_and_unpriced_stock_is_given_away() -> None:
    w = tiny_world()
    w.submit_contract("B", 2, 2, 100, 14, 3)
    w.set_price("A", 1, 1_000_000)
    w.step()
    r = w.step()
    # Zone 2: store 2 is the only owned store (store 3 has no owner), so it gets all 200 people.
    # Zone 1: after its tick-1 stock-out store 2 is rated 2.96 against 3.0 -> round(300 * 2.96 / 5.96) = 149.
    assert r.stores[2].customers == [149, 200] and r.stores[2].sold == 100 and r.stores[2].revenue == 0
    assert w.revenue["B"] == 0 and 3 not in r.stores


def test_finished_world_rejects_everything() -> None:
    w = tiny_world(ticks=1)
    assert w.step().finished
    for call in (
        lambda: w.step(),
        lambda: w.set_price("A", 1, 5),
        lambda: w.submit_contract("A", 1, 1, 1, 10, 1),
    ):
        with pytest.raises(RuleViolation, match="WRONG_PHASE"):
            call()


@given(
    st.lists(
        st.tuples(
            st.integers(0, 3),
            st.integers(1, 2),
            st.integers(1, 120),
            st.integers(0, 6),
            st.integers(1, 3),
            st.integers(1, 70),
        ),
        max_size=40,
    )
)
def test_money_and_capacity_invariants(script: list[tuple[int, int, int, int, int, int]]) -> None:
    """Whatever players do: balances stay non-negative, shelves and suppliers never overflow,
    and cash only changes through contract payments, refunds and sales revenue."""
    w = tiny_world(balance=50_000, ticks=25)
    paid = {"A": 0, "B": 0}
    refunded = {"A": 0, "B": 0}
    for kind, sup, qty, extra, dur, price in script:
        team, store = ("A", 1) if kind % 2 == 0 else ("B", 2)
        try:
            if kind < 2:
                c = w.submit_contract(team, sup, store, qty, w.suppliers[sup].price + extra, dur)
                paid[team] += c.price * c.qty * c.duration
            else:
                live = w.live_contracts(team)
                if live:
                    refunded[team] += w.cancel_contract(team, live[0].id)
            w.set_price(team, store, price)
        except RuleViolation:
            pass
        if not w.finished:
            w.step()
        for t in ("A", "B"):
            assert w.balance[t] >= 0
            assert w.balance[t] == 50_000 - paid[t] + refunded[t] + w.revenue[t]
            assert w.score(t) >= w.balance[t]
        assert all(0 <= s.used <= s.capacity for s in w.suppliers.values())
        assert all((s.stock or 0) <= s.capacity and (s.stock or 0) >= 0 for s in w.stores.values())
        assert all(P.min_rating <= s.rating <= P.max_rating for s in w.stores.values())
        assert (
            sum(c.qty for c in w.contracts.values() if c.status == ACTIVE and c.supplier_id == 1)
            == w.suppliers[1].used
        )
