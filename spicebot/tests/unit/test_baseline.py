"""Behaviour of the baseline strategy on crafted situations, plus legality on random ones."""

from __future__ import annotations

import dataclasses
import math
import random

from hypothesis import given, settings
from hypothesis import strategies as st

from conftest import make_settings
from spicebot.api.contract import PHASE_AUCTION
from spicebot.core.model import AuctionRules, CancelContract, Observation, RoundInfo, SetPrice, SubmitContract
from spicebot.rules.engine import Store, Supplier, World, Zone
from spicebot.rules.formulas import GameParams, reservation_price
from spicebot.sim.adapter import apply, observe
from spicebot.strategy.baseline import BaselineAgent, BaselineConfig
from spicebot.strategy.forecast import best_price, closed_price, total_willing, zone_pools

P = GameParams(1.5, 3.0, 0.8, 0.02, 0.05, 0.05, 3.0, 0.5, 5.0, 20, 0.1)
RULES = AuctionRules(100_000, 10, 250, 500, 2, 1, 1_000_000)
CFG = BaselineConfig.from_strategy(make_settings(profile="simulation").strategy)


def world(
    ticks: int = 60, balance: int = 100_000, owners: tuple[str | None, ...] = ("A", "B", None, "A")
) -> World:
    return World(
        P,
        playing_ticks=ticks,
        zones=[Zone(1, "North", 400, (1, 2)), Zone(2, "South", 300, (2, 3)), Zone(3, "East", 200, (4,))],
        stores=[
            Store(i + 1, f"S{i + 1}", cap, owner, P.initial_rating)
            for i, (cap, owner) in enumerate(zip((300, 350, 250, 200), owners, strict=True))
        ],
        suppliers=[Supplier(1, "cheap", 18, 150), Supplier(2, "mid", 20, 400), Supplier(3, "dear", 24, 900)],
        balances={"A": balance, "B": balance, "C": balance},
    )


def agent() -> BaselineAgent:
    return BaselineAgent(CFG)


def split(actions: object) -> tuple[list[CancelContract], list[SetPrice], list[SubmitContract]]:
    acts = list(actions)  # type: ignore[call-overload]
    return (
        [a for a in acts if isinstance(a, CancelContract)],
        [a for a in acts if isinstance(a, SetPrice)],
        [a for a in acts if isinstance(a, SubmitContract)],
    )


# ---------------------------------------------------------------- forecasting helpers


def test_forecast_matches_the_engine_exactly() -> None:
    w = world()
    w.submit_contract("A", 3, 1, 200, 24, 6)
    w.set_price("A", 1, 1_000_000)
    w.set_price("B", 2, 1_000_000)
    w.step()
    obs = observe(w, "A", auction=RULES)
    pools = zone_pools(obs, 1)
    w.set_price("A", 1, 40)
    report = w.step()
    assert pools == report.stores[1].pools
    assert total_willing(pools, 40, P, w.wholesale_mean) == report.stores[1].willing == report.stores[1].sold


def test_best_price_is_the_clearing_price_when_stock_is_short() -> None:
    pools = [300]
    free = best_price(pools, stock=None, unit_cost=20.0, params=P, wholesale_mean=20.0, max_price=1_000_000)
    assert free is not None and free[0] == 40  # (60 + 20) / 2 for linear demand with reservation 60
    short = best_price(pools, stock=50, unit_cost=20.0, params=P, wholesale_mean=20.0, max_price=1_000_000)
    assert short is not None and short[1] == 50 and short[0] > free[0]
    assert total_willing(pools, short[0], P, 20.0) <= 50 < total_willing(pools, short[0] - 2, P, 20.0)
    assert (
        best_price(pools, stock=None, unit_cost=70.0, params=P, wholesale_mean=20.0, max_price=1_000_000)
        is None
    )


@given(
    st.lists(st.integers(1, 4_000), min_size=1, max_size=3),
    st.one_of(st.none(), st.integers(1, 9_000)),
    st.floats(4.0, 600.0),
    st.floats(0.2, 1.6),
    st.floats(1.3, 4.5),
)
@settings(max_examples=300, deadline=None)
def test_windowed_search_finds_the_same_price_as_trying_every_price(
    pools: list[int], stock: int | None, mean: float, cost_ratio: float, k: float
) -> None:
    """Where goods are dear the price range is wide and only a window is searched: the answer
    must not change."""
    from spicebot.strategy import forecast

    params = dataclasses.replace(P, demand_elasticity_k=k)
    args = {"stock": stock, "unit_cost": mean * cost_ratio, "params": params, "wholesale_mean": mean}
    quick = best_price(pools, max_price=1_000_000, **args)  # type: ignore[arg-type]
    top = max(1, math.ceil(reservation_price(k, mean)))
    low = max(1, math.ceil(mean * cost_ratio))
    every = forecast._best_in(pools, range(low, top + 1), stock, mean * cost_ratio, params, mean)
    assert quick == every


def test_closed_price_kills_demand() -> None:
    price = closed_price(P, 20.0, CFG.closed_price_factor, 1_000_000)
    assert (
        price > reservation_price(P.demand_elasticity_k, 20.0)
        and total_willing([500, 500], price, P, 20.0) == 0
    )
    assert closed_price(P, 0.0, CFG.closed_price_factor, 1_000_000) == 1_000_000  # unknown reservation price
    assert (
        closed_price(P, 400_000.0, CFG.closed_price_factor, 1_000_000) == 1_000_000
    )  # capped by the API maximum


# ---------------------------------------------------------------- playing


def test_during_auction_owned_stores_get_a_closed_price_once() -> None:
    w = world()
    obs = observe(w, "A", auction=RULES, phase=PHASE_AUCTION)
    _, prices, orders = split(agent().actions(obs))
    assert {p.store_id for p in prices} == {1, 4} and not orders
    assert all(total_willing([1000], p.price, P, w.wholesale_mean) == 0 for p in prices)
    for p in prices:
        w.set_price("A", p.store_id, p.price)
    assert list(agent().actions(observe(w, "A", auction=RULES, phase=PHASE_AUCTION))) == []


def test_tick_zero_orders_cover_expected_sales_and_shelves_stay_closed() -> None:
    w = world()
    a = agent()
    obs = observe(w, "A", auction=RULES)
    cancels, prices, orders = split(a.actions(obs))
    assert not cancels and {p.store_id for p in prices} == {1, 4}
    for sid in (1, 4):
        pools = zone_pools(obs, sid)
        demand = best_price(
            pools,
            stock=None,
            unit_cost=a._unit_cost(obs, []),
            params=P,
            wholesale_mean=w.wholesale_mean,
            max_price=10**6,
        )[1]
        ordered = sum(o.qty for o in orders if o.store_id == sid)
        assert demand <= ordered <= demand * (1 + CFG.supply_margin) + 1
    assert all(o.duration == w.max_duration for o in orders)
    assert sum(o.cost for o in orders) <= obs.balance * CFG.max_cash_share
    for o in orders:
        listed = w.suppliers[o.supplier_id].price
        assert listed <= o.price <= listed + CFG.queue_premium
    assert apply(w, "A", [*prices, *orders]) == []


def test_never_asks_more_than_a_fair_share_of_a_supplier() -> None:
    w = world()
    a = agent()
    obs = observe(w, "A", auction=RULES)
    _, _, orders = split(a.actions(obs))
    market = a._market_demand(obs)
    ours = sum(o.qty for o in orders)
    for sup in w.suppliers.values():
        asked = sum(o.qty for o in orders if o.supplier_id == sup.id)
        assert asked <= sup.capacity * min(1.0, ours / market) * CFG.fair_share_factor + 1


def run_ticks(w: World, agents: dict[str, BaselineAgent], n: int) -> int:
    rejected = 0
    for _ in range(n):
        if w.finished:
            break
        for team, ag in agents.items():
            rejected += len(apply(w, team, ag.actions(observe(w, team, auction=RULES))))
        w.step()
    return rejected


def test_after_first_delivery_price_opens_and_sales_start() -> None:
    w = world()
    a = agent()
    assert run_ticks(w, {"A": a}, 1) == 0
    assert (
        w.revenue["A"] == 0 and w.stores[1].rating == P.initial_rating
    )  # tick 1: closed, so no stock-out penalty
    apply(w, "A", a.actions(observe(w, "A", auction=RULES)))
    report = w.step()  # tick 2: first delivery is on the shelf before shopping
    assert report.stores[1].delivered > 0 and report.stores[1].sold > 0
    assert report.stores[1].sold >= 0.8 * report.stores[1].willing
    assert w.stores[1].price is not None and w.stores[1].price < reservation_price(
        P.demand_elasticity_k, w.wholesale_mean
    )
    assert w.revenue["A"] > 0


def test_stuck_queue_is_cancelled_before_it_expires_worthless() -> None:
    w = world()
    w.submit_contract("B", 1, 2, 150, 30, 6)  # rival takes the whole cheap supplier at a high offer
    w.step()
    stuck = w.submit_contract("A", 1, 1, 100, 18, 6)
    a = agent()
    cancelled_at = None
    for _ in range(5):
        cancels, *_ = split(acts := list(a.actions(observe(w, "A", auction=RULES))))
        if any(k.contract_id == stuck.id for k in cancels):
            cancelled_at = w.tick
        apply(w, "A", acts)
        w.step()
    assert cancelled_at is not None and cancelled_at < stuck.end_tick - 1
    assert stuck.status == "CANCELLED"


def test_excess_supply_is_trimmed_but_never_below_demand() -> None:
    w = world(owners=("A", None, None, None))
    for qty in (60, 70, 250):
        w.submit_contract("A", 3, 1, qty, 24, 6)
    w.set_price("A", 1, 40)
    w.step()
    w.step()
    a = agent()
    obs = observe(w, "A", auction=RULES)
    cancels, _, orders = split(a.actions(obs))
    assert cancels and not orders
    kept = sum(c.qty for c in obs.contracts if c.id not in {k.contract_id for k in cancels})
    demand = best_price(
        zone_pools(obs, 1),
        stock=None,
        unit_cost=a._unit_cost(obs, obs.contracts),
        params=P,
        wholesale_mean=w.wholesale_mean,
        max_price=10**6,
    )[1]
    assert kept >= demand * (1 - CFG.reorder_tolerance)


def test_exact_game_length_stops_orders_that_cannot_arrive() -> None:
    w = world(ticks=40)  # duration limit 4
    a = agent()
    run_ticks(w, {"A": a}, 38)
    assert (
        a._duration(observe(w, "A", auction=RULES)) == 3
    )  # tick 38: end one tick after the game (40 + 1 - 38)
    w.step()  # tick 39: an order placed now would first deliver at tick 41
    obs = observe(w, "A", auction=RULES)
    assert a._duration(obs) is None
    _, _, orders = split(a.actions(obs))
    assert not orders


def test_games_too_short_for_any_delivery_produce_no_orders() -> None:
    w = world(ticks=10)  # duration limit 1: a contract can never deliver (it expires in the queue)
    a = agent()
    assert w.max_duration == 1
    assert run_ticks(w, {"A": a}, 10) == 0
    assert not w.contracts and w.balance["A"] == 100_000


def test_inferred_game_length_keeps_supplying_with_short_commitments() -> None:
    w = world(ticks=49)  # duration limit 4 -> the agent only knows "at least 40 ticks"
    a = agent()
    run_ticks(w, {"A": a}, 41)
    obs = observe(w, "A", auction=RULES, reveal_game_length=False)
    assert obs.playing_ticks == 40 and not obs.playing_ticks_exact
    assert a._duration(obs) == CFG.min_duration  # past the lower bound: keep going, commit little


def test_unknown_membership_closes_empty_shelves_and_orders_nothing() -> None:
    w = world()
    obs = observe(w, "A", auction=RULES)
    blind = dataclasses.replace(
        obs, stores={k: dataclasses.replace(v, zone_ids=None) for k, v in obs.stores.items()}
    )
    cancels, prices, orders = split(agent().actions(blind))
    assert not orders and not cancels and {p.store_id for p in prices} == {1, 4}


# ---------------------------------------------------------------- auction


def auction_obs(
    w: World,
    team: str = "C",
    *,
    closed: int = 0,
    auctioned: tuple[int, ...] = (),
    closing_bids: tuple[int, ...] = (),
) -> Observation:
    return observe(
        w,
        team,
        auction=RULES,
        phase=PHASE_AUCTION,
        rounds_closed=closed,
        auctioned_store_ids=auctioned,
        closing_bids=closing_bids,
    )


def rnd(w: World, store_id: int, high: int = 0, leader: str | None = None) -> RoundInfo:
    zones = tuple(z.name for z in w.zones if store_id in z.store_ids)
    return RoundInfo(
        77,
        w.stores[store_id].name,
        store_id,
        w.stores[store_id].capacity,
        zones,
        high,
        leader,
        1_800_000_000_000,
    )


def test_auction_never_bids_early_or_against_itself_or_at_cap() -> None:
    w = world(owners=(None, None, None, None))
    a = agent()
    obs = auction_obs(w)
    assert a.auction_bid(obs, rnd(w, 1), final=False) is None
    assert a.auction_bid(obs, rnd(w, 1, 500, "C"), final=True) is None
    full = world(owners=("C", "C", None, None))
    assert a.auction_bid(auction_obs(full), rnd(full, 3), final=True) is None
    assert a.auction_bid(dataclasses.replace(obs, auction=None), rnd(w, 1), final=True) is None


def test_auction_final_bid_tops_the_high_bid_within_its_limit() -> None:
    w = world(owners=(None, None, None, None))
    a = agent()
    obs = auction_obs(w)
    amount = a.auction_bid(obs, rnd(w, 2, 1000), final=True)
    assert amount is not None and 1000 < amount <= obs.balance * CFG.share_first
    assert a.auction_bid(obs, rnd(w, 2, 99_000), final=True) is None  # beyond what it is willing to pay


def test_last_chance_bid_follows_the_competition_seen_not_the_budget() -> None:
    w = world(owners=("A", "B", "B", None))
    a = agent()
    last = rnd(w, 4, 0)
    quiet = auction_obs(w, closed=3, auctioned=(1, 2, 3), closing_bids=(0, 5, 3))
    cheap = a.auction_bid(quiet, last, final=True)
    assert cheap is not None and cheap < 0.05 * quiet.balance  # nobody is paying much: neither do we

    heated = auction_obs(w, closed=3, auctioned=(1, 2, 3), closing_bids=(21_000, 30_000, 26_000))
    strong = a.auction_bid(heated, last, final=True)
    assert strong is not None and strong >= CFG.urgent_markup * 30_000  # outbid what winners have been paying
    assert strong <= heated.balance

    outbid = a.auction_bid(heated, rnd(w, 4, 60_000, "A"), final=True)
    assert outbid is not None and outbid > 60_000  # the ceiling is all spendable cash when a DNQ is at stake

    relaxed = auction_obs(world(owners=(None, None, None, None)), closing_bids=(21_000, 30_000, 26_000))
    assert (
        a.auction_bid(relaxed, rnd(w, 4, 60_000, "A"), final=True) is None
    )  # not urgent: 60k is beyond the normal limit


def test_auction_skips_poor_stores_while_better_ones_remain() -> None:
    # Store 4 serves a small zone alone; stores 1-3 serve much larger zones.
    w = World(
        P,
        playing_ticks=60,
        zones=[Zone(1, "Big", 2000, (1, 2, 3)), Zone(2, "Tiny", 60, (4, 5))],
        stores=[Store(i, f"S{i}", 300, None, 3.0) for i in range(1, 6)],
        suppliers=[Supplier(1, "s", 20, 5000)],
        balances={"A": 100_000, "C": 100_000},
    )
    a = agent()
    obs = auction_obs(w)
    assert a.auction_bid(obs, rnd(w, 4), final=True) is None
    assert a.auction_bid(obs, rnd(w, 1), final=True) is not None


# ---------------------------------------------------------------- whole-game sanity


def test_mirror_game_is_legal_profitable_and_wasteless() -> None:
    w = world(ticks=80, owners=("A", "B", "C", "A"))
    agents = {t: agent() for t in ("A", "B", "C")}
    assert run_ticks(w, agents, 80) == 0 and w.finished
    for team in agents:
        assert w.score(team) > 100_000, team


@given(st.integers(0, 10_000), st.integers(8, 70), st.integers(2_000, 200_000))
@settings(max_examples=25, deadline=None)
def test_baseline_only_takes_legal_affordable_actions_on_random_maps(
    seed: int, ticks: int, balance: int
) -> None:
    rng = random.Random(seed)
    n_zones, n_stores = rng.randint(1, 4), rng.randint(2, 8)
    teams = [f"T{i}" for i in range(rng.randint(1, 4))]
    stores = [
        Store(i + 1, f"S{i + 1}", rng.randint(20, 500), rng.choice([*teams, None]), 3.0)
        for i in range(n_stores)
    ]
    zones = [
        Zone(
            z + 1,
            f"Z{z + 1}",
            rng.randint(10, 900),
            tuple(sorted(rng.sample(range(1, n_stores + 1), rng.randint(1, n_stores)))),
        )
        for z in range(n_zones)
    ]
    suppliers = [
        Supplier(i + 1, f"U{i + 1}", rng.randint(5, 60), rng.randint(5, 800))
        for i in range(rng.randint(1, 5))
    ]
    w = World(
        P,
        playing_ticks=ticks,
        zones=zones,
        stores=stores,
        suppliers=suppliers,
        balances=dict.fromkeys(teams, balance),
    )
    agents = {t: agent() for t in teams}
    while not w.finished:
        for team, ag in agents.items():
            obs = observe(w, team, auction=RULES, reveal_game_length=bool(seed % 2))
            actions = list(ag.actions(obs))
            assert sum(a.cost for a in actions if isinstance(a, SubmitContract)) <= obs.balance
            assert apply(w, team, actions) == []
        w.step()
