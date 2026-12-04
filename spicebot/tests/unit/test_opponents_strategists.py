"""Opponents of the "strategists" group: legality in whole games, auction sanity, robustness to
missing information, and the behaviour that sets each strategy apart."""

from __future__ import annotations

import dataclasses
import math
import random
import time
from collections.abc import Callable, Mapping, Sequence

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from conftest import make_settings
from sim_harness import DEFAULT_PARAMS, DEFAULT_RULES, auction_observation, play, random_world, round_for
from spicebot.api.contract import PHASE_AUCTION, PHASE_PLAYING
from spicebot.core.model import (
    Action,
    Agent,
    CancelContract,
    Observation,
    RoundInfo,
    SetPrice,
    Standing,
    SubmitContract,
)
from spicebot.rules.engine import ACTIVE, Store, Supplier, TickReport, World, Zone
from spicebot.rules.formulas import GameParams, reservation_price
from spicebot.sim.adapter import apply, observe
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.sim.opponents.strategists import (
    OPPONENTS,
    BayesianEstimator,
    Contrarian,
    LeaderHunter,
    LookaheadOptimizer,
    MarketController,
    MonteCarloPlanner,
    StoreView,
    ZoneAverageFollower,
    customers_by_zone,
    project,
    rivals_price_from_average,
    zone_rows,
)
from spicebot.strategy.baseline import BaselineAgent, BaselineConfig
from spicebot.strategy.forecast import best_price, total_willing, zone_pools

P = DEFAULT_PARAMS
RULES = DEFAULT_RULES
CFG = BaselineConfig.from_strategy(make_settings(profile="simulation").strategy)
SEEDS = (11, 12, 13)
NAMES = (
    "bayesian_estimator",
    "lookahead_optimizer",
    "monte_carlo_planner",
    "zone_average_follower",
    "market_controller",
    "contrarian",
    "leader_hunter",
)
each_class = pytest.mark.parametrize("cls", OPPONENTS, ids=lambda c: c.name)


def make(cls: type[BaseOpponent], seed: int = 0) -> BaseOpponent:
    return cls(random.Random(seed))


def baseline() -> BaselineAgent:
    return BaselineAgent(CFG)


class Shopkeeper:
    """A scripted rival for the behaviour tests: one fixed price, shelves kept stocked from the
    dearest supplier (so it never competes for the cheap ones). Unlike the baseline it does not
    change when somebody tunes a strategy."""

    name = "shopkeeper"

    def __init__(self, price: int) -> None:
        self.price = price

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        return None

    def actions(self, obs: Observation) -> Sequence[Action]:
        if obs.phase != PHASE_PLAYING or not obs.suppliers:
            return []
        out: list[Action] = []
        dear = max(obs.suppliers.values(), key=lambda s: (s.price, s.id))
        duration = obs.max_contract_duration or 0
        if obs.playing_ticks is not None:
            duration = min(duration, obs.playing_ticks + 1 - obs.tick)
        cash, room = obs.balance, dear.free
        for store_id, own in obs.own.items():
            live = [c for c in obs.contracts if c.store_id == store_id]
            arriving = sum(c.qty for c in live if c.active and c.end_tick >= obs.tick + 1)
            price = self.price if own.stock + arriving > 0 else 1_000_000
            if own.price != price:
                out.append(SetPrice(store_id, price))
            demand = total_willing(
                zone_pools(obs, store_id) or [], self.price, obs.params, obs.wholesale_mean
            )
            short = min(own.capacity // 2, math.ceil(1.2 * demand)) - sum(
                c.qty for c in live if c.end_tick >= obs.tick + 2
            )
            short = min(short, room)
            cost = short * dear.price * duration
            if duration >= 2 and short > 0 and own.stock < own.capacity // 2 and cost <= cash:
                out.append(SubmitContract(dear.id, store_id, short, dear.price, duration))
                cash, room = cash - cost, room - short
        return out


def rivals(world: World, *teams: str, share: float = 0.7) -> dict[str, Agent]:
    """Shopkeepers for ``teams``, all selling at ``share`` of the reservation price."""
    price = round(share * reservation_price(P.demand_elasticity_k, world.wholesale_mean))
    return {team: Shopkeeper(price) for team in teams}


def shape(seed: int) -> tuple[int, int]:
    """Team count (4..6) and game length (40..80 ticks) of the random world for ``seed``."""
    rng = random.Random(seed)
    return rng.randint(4, 6), rng.randint(40, 80)


def duo(ticks: int = 60, balance: int = 100_000, params: GameParams = P) -> World:
    """Team A shares zone North with B and zone South with C; B also has East to itself."""
    owners = {1: "A", 2: "B", 3: "A", 4: "C", 5: "B"}
    return World(
        params,
        playing_ticks=ticks,
        zones=[Zone(1, "North", 400, (1, 2)), Zone(2, "South", 300, (3, 4)), Zone(3, "East", 250, (5,))],
        stores=[Store(i, f"S{i}", 400, owner, params.initial_rating) for i, owner in owners.items()],
        suppliers=[Supplier(1, "cheap", 18, 300), Supplier(2, "mid", 20, 500), Supplier(3, "dear", 24, 900)],
        balances={"A": balance, "B": balance, "C": balance},
    )


def run(
    world: World,
    agents: Mapping[str, Agent],
    ticks: int,
    *,
    beliefs: Mapping[str, GameParams] | None = None,
    watch: Callable[[str, Observation, list[Action]], None] | None = None,
) -> list[TickReport]:
    """Play ``ticks`` ticks, checking every decision for legality on the way."""
    reports = []
    for _ in range(ticks):
        if world.finished:
            break
        for team, agent in agents.items():
            obs = observe(world, team, auction=RULES, beliefs=(beliefs or {}).get(team))
            actions = list(agent.actions(obs))
            assert sum(a.cost for a in actions if isinstance(a, SubmitContract)) <= obs.balance
            assert apply(world, team, actions) == []
            if watch is not None:
                watch(team, obs, actions)
        reports.append(world.step())
    return reports


def view_of(agent: BaseOpponent, obs: Observation, store_id: int) -> StoreView:
    (view,) = [v for v in agent.views(obs, set(), []) if v.id == store_id]  # type: ignore[attr-defined]
    return view


# ---------------------------------------------------------------- the group as a whole


def test_group_lists_the_seven_strategies_under_their_names() -> None:
    assert tuple(cls.name for cls in OPPONENTS) == NAMES
    assert len({cls.name for cls in OPPONENTS}) == len(OPPONENTS)
    for cls in OPPONENTS:
        assert issubclass(cls, BaseOpponent)
        assert cls.description and "\n" not in cls.description
        assert make(cls).name == cls.name


@each_class
@pytest.mark.parametrize("seed", SEEDS)
def test_whole_games_among_copies_are_legal(cls: type[BaseOpponent], seed: int) -> None:
    teams, ticks = shape(seed)
    world = random_world(seed, teams=teams, ticks=ticks)
    agents = {team: make(cls, seed * 100 + i) for i, team in enumerate(world.balance)}
    result = play(world, agents, seed=seed)
    assert world.finished
    assert result.rejected_total == 0
    assert result.overspend == []
    assert sum(result.scores.values()) / teams > 100_000  # the strategy trades at a profit


@each_class
@pytest.mark.parametrize("seed", SEEDS)
def test_whole_games_mixed_with_the_baseline_are_legal(cls: type[BaseOpponent], seed: int) -> None:
    teams, ticks = shape(seed)
    world = random_world(seed, teams=teams, ticks=ticks)
    agents: dict[str, Agent] = {
        team: baseline() if i % 2 else make(cls, seed * 100 + i) for i, team in enumerate(world.balance)
    }
    result = play(world, agents, seed=seed)
    assert world.finished
    assert result.rejected_total == 0
    assert result.overspend == []
    assert result.sold > 0


@each_class
def test_games_of_unannounced_length_are_legal(cls: type[BaseOpponent]) -> None:
    world = random_world(21, teams=4, ticks=47)  # contract limit 4: bots only learn "at least 40 ticks"
    agents: dict[str, Agent] = {
        team: baseline() if i == 3 else make(cls, i) for i, team in enumerate(world.balance)
    }
    result = play(world, agents, seed=21, reveal_game_length=False)
    assert result.rejected_total == 0
    assert result.overspend == []


@each_class
def test_same_seed_same_game(cls: type[BaseOpponent]) -> None:
    def scores() -> dict[str, int]:
        world = random_world(31, teams=4, ticks=40)
        return play(world, {team: make(cls, i) for i, team in enumerate(world.balance)}, seed=31).scores

    assert scores() == scores()


@given(st.integers(0, 10_000), st.integers(8, 70), st.integers(2_000, 200_000))
@settings(max_examples=25, deadline=None)
def test_only_legal_affordable_actions_on_random_small_maps(seed: int, ticks: int, balance: int) -> None:
    rng = random.Random(seed)
    cls = OPPONENTS[seed % len(OPPONENTS)]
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
    world = World(
        P,
        playing_ticks=ticks,
        zones=zones,
        stores=stores,
        suppliers=suppliers,
        balances=dict.fromkeys(teams, balance),
    )
    agents: dict[str, Agent] = {
        team: baseline() if seed % 3 == 0 and i == 0 else make(cls, seed + i) for i, team in enumerate(teams)
    }
    while not world.finished:
        for team, agent in agents.items():
            obs = observe(world, team, auction=RULES, reveal_game_length=bool(seed % 2))
            actions = list(agent.actions(obs))
            assert sum(a.cost for a in actions if isinstance(a, SubmitContract)) <= obs.balance
            assert apply(world, team, actions) == []
        world.step()


def test_with_the_announced_rules_nothing_is_corrected() -> None:
    """Forecasts are exact when the parameters are right, so the reflexes against wrong parameters
    must never fire, and the Bayesian estimate must stay where it started."""
    world = random_world(41, teams=5, ticks=50)
    reflex = [cls for cls in OPPONENTS if cls is not BayesianEstimator]
    agents = {team: make([*reflex, BayesianEstimator][i % 5], i) for i, team in enumerate(world.balance)}
    result = play(world, agents, seed=41)
    assert result.rejected_total == 0
    for agent in agents.values():
        if isinstance(agent, BayesianEstimator):
            assert agent.demand_estimate == pytest.approx(P.demand_per_customer, rel=0.05)
        else:
            assert agent.demand_scale == 1.0 and agent.reserve_seen is None  # type: ignore[attr-defined]


# ---------------------------------------------------------------- auction sanity


def open_world(seed: int = 5, teams: int = 4) -> World:
    return random_world(seed, teams=teams, ticks=60, owned=False)


@each_class
def test_no_bid_when_leading_at_the_cap_or_without_auction_settings(cls: type[BaseOpponent]) -> None:
    world = open_world()
    obs = auction_observation(world, "T0")
    store_id = next(iter(world.stores))
    for final in (False, True):
        agent = make(cls)
        assert (
            agent.auction_bid(obs, round_for(world, store_id, high_bid=500, leader="T0"), final=final) is None
        )
        blind = dataclasses.replace(obs, auction=None)
        assert agent.auction_bid(blind, round_for(world, store_id), final=final) is None

    full = random_world(5, teams=4, ticks=60)  # every team already holds two stores, the cap
    free = next(s.id for s in full.stores.values() if s.owner is None)
    for final in (False, True):
        for high in (0, 700):
            rnd = round_for(full, free, high_bid=high, leader="T1" if high else None)
            assert make(cls).auction_bid(auction_observation(full, "T0"), rnd, final=final) is None


@each_class
def test_any_bid_beats_the_high_bid_and_is_affordable(cls: type[BaseOpponent]) -> None:
    placed = 0
    for seed in (5, 6, 7):
        world = open_world(seed)
        ids = sorted(world.stores)
        for balance in (100_000, 900):
            world.balance["T0"] = balance
            for closed, closing in (
                (0, ()),
                (3, (0, 400, 9_000)),
                (len(ids) - 1, (20_000,) * (len(ids) - 1)),
            ):
                obs = auction_observation(
                    world, "T0", rounds_closed=closed, auctioned=tuple(ids[:closed]), closing_bids=closing
                )
                for high, leader in ((0, None), (1, "T1"), (850, "T2"), (5_000, "T1"), (99_999, "T3")):
                    for final in (False, True):
                        rnd = round_for(world, ids[closed], high_bid=high, leader=leader)
                        amount = make(cls, seed).auction_bid(obs, rnd, final=final)
                        if amount is None:
                            continue
                        placed += 1
                        assert isinstance(amount, int) and not isinstance(amount, bool)
                        assert high < amount <= balance
                        assert RULES.min_bid <= amount <= RULES.max_bid
    assert placed > 0


def sequential_auction(world: World, agents: Mapping[str, BaseOpponent], seed: int) -> list[tuple[int, int]]:
    """A plain sequential auction: an opening call, calls on every change, one final call.
    Returns ``(store id, price)`` per round. Checks every bid against the true state."""
    rng = random.Random(seed)
    order = sorted(world.stores)
    rng.shuffle(order)
    closing: list[int] = []
    done: list[int] = []
    sold: list[tuple[int, int]] = []
    for number, store_id in enumerate(order):
        high, leader = 0, None
        for step in range(6):
            final = step == 5
            visible = (high, leader)
            bids = []
            for team, agent in agents.items():
                rnd = round_for(world, store_id, high_bid=visible[0], leader=visible[1], round_id=number + 1)
                obs = auction_observation(
                    world,
                    team,
                    rounds_closed=len(done),
                    auctioned=tuple(done),
                    closing_bids=tuple(closing),
                    open_rounds=(rnd,),
                )
                amount = agent.auction_bid(obs, rnd, final=final)
                if amount is None:
                    continue
                owned = sum(1 for s in world.stores.values() if s.owner == team)
                assert owned < RULES.max_stores_per_team and visible[1] != team
                assert visible[0] < amount <= world.balance[team]
                bids.append((amount, team))
            rng.shuffle(bids)
            for amount, team in bids:
                if amount > high and team != leader:
                    high, leader = amount, team
        if leader is not None:
            world.stores[store_id].owner = leader
            world.balance[leader] -= high
        closing.append(high)
        done.append(store_id)
        sold.append((store_id, high))
        for team, agent in agents.items():
            obs = auction_observation(
                world, team, rounds_closed=len(done), auctioned=tuple(done), closing_bids=tuple(closing)
            )
            actions = list(agent.actions(obs))
            assert all(isinstance(a, SetPrice) for a in actions)
            assert apply(world, team, actions) == []
    return sold


def test_an_auction_among_the_seven_leaves_nobody_empty_handed_and_every_store_closed() -> None:
    world = random_world(8, teams=7, ticks=60, owned=False)
    agents = {team: make(cls, i) for i, (team, cls) in enumerate(zip(world.balance, OPPONENTS, strict=True))}
    sequential_auction(world, agents, seed=8)
    reserve = reservation_price(P.demand_elasticity_k, world.wholesale_mean)
    for team in agents:
        mine = world.stores_of(team)
        assert 1 <= len(mine) <= RULES.max_stores_per_team, team
        assert world.balance[team] >= 0
        assert all(s.price is not None and s.price > reserve for s in mine)  # no stock-out penalty on tick 1
    result = play(world, agents, seed=8)  # and the game that follows is legal too
    assert result.rejected_total == 0 and result.overspend == []


@each_class
def test_a_scarce_auction_among_copies_is_fought_within_the_rules(cls: type[BaseOpponent]) -> None:
    world = random_world(9, teams=5, ticks=60, owned=False)
    for store_id in sorted(world.stores)[5:]:  # five stores for five teams that may hold two each
        del world.stores[store_id]
    world.zones = [
        dataclasses.replace(z, store_ids=tuple(s for s in z.store_ids if s in world.stores))
        for z in world.zones
    ]
    agents = {team: make(cls, i) for i, team in enumerate(world.balance)}
    sold = sequential_auction(world, agents, seed=9)
    assert sum(1 for _, price in sold if price > 0) == len(world.stores)  # nothing is left on the table


# ---------------------------------------------------------------- robustness to missing knowledge


@each_class
def test_unknown_contract_limit_and_game_length_mean_no_orders_and_no_crash(cls: type[BaseOpponent]) -> None:
    world = duo()
    obs = dataclasses.replace(
        observe(world, "A", auction=RULES),
        max_contract_duration=None,
        playing_ticks=None,
        playing_ticks_exact=False,
    )
    actions = list(make(cls).actions(obs))
    assert not [a for a in actions if isinstance(a, SubmitContract)]
    assert {a.store_id for a in actions if isinstance(a, SetPrice)} == {1, 3}  # empty shelves are closed
    assert apply(world, "A", actions) == []
    unsold = random_world(5, teams=4, ticks=60, owned=False)
    rnd = round_for(unsold, 1)
    blind = dataclasses.replace(
        auction_observation(unsold, "T0"), max_contract_duration=None, playing_ticks=None
    )
    for final in (False, True):
        amount = make(cls).auction_bid(blind, rnd, final=final)
        assert amount is None or 0 < amount <= blind.balance


@each_class
def test_a_store_missing_from_own_data_is_closed_once_and_otherwise_left_alone(
    cls: type[BaseOpponent],
) -> None:
    world = duo()
    agent = make(cls)
    obs = observe(world, "A", auction=RULES)
    partial = dataclasses.replace(obs, own={3: obs.own[3]})
    actions = list(agent.actions(partial))
    closed = reservation_price(P.demand_elasticity_k, world.wholesale_mean)
    assert [a.price > closed for a in actions if isinstance(a, SetPrice) and a.store_id == 1] == [True]
    assert all(a.store_id == 3 for a in actions if isinstance(a, SubmitContract))
    assert apply(world, "A", actions) == []
    again = list(agent.actions(partial))
    assert not [a for a in again if isinstance(a, SetPrice) and a.store_id == 1]
    in_auction = dataclasses.replace(partial, phase=PHASE_AUCTION)
    assert all(isinstance(a, SetPrice) for a in make(cls).actions(in_auction))


@each_class
def test_unknown_zone_membership_closes_shelves_and_orders_nothing(cls: type[BaseOpponent]) -> None:
    world = duo()
    obs = observe(world, "A", auction=RULES)
    blind = dataclasses.replace(
        obs, stores={k: dataclasses.replace(v, zone_ids=None) for k, v in obs.stores.items()}
    )
    agent = make(cls)
    assert agent.pools(blind, 1) is None
    actions = list(agent.actions(blind))
    assert not [a for a in actions if isinstance(a, SubmitContract | CancelContract)]
    assert {a.store_id for a in actions if isinstance(a, SetPrice)} == {1, 3}
    nameless = RoundInfo(7, "?", None, None, (), 0, None, 1_800_000_000_000)
    unsold = random_world(5, teams=4, ticks=60, owned=False)
    hidden = auction_observation(unsold, "T0")
    hidden = dataclasses.replace(
        hidden,
        stores={k: dataclasses.replace(v, zone_ids=None, capacity=None) for k, v in hidden.stores.items()},
    )
    for final in (False, True):
        amount = make(cls).auction_bid(hidden, nameless, final=final)
        assert amount is None or 0 < amount <= hidden.balance


@each_class
def test_owned_stores_get_a_closed_price_during_the_auction(cls: type[BaseOpponent]) -> None:
    world = duo()
    agent = make(cls)
    obs = observe(world, "A", auction=RULES, phase=PHASE_AUCTION)
    actions = list(agent.actions(obs))
    assert {a.store_id for a in actions} == {1, 3} and all(isinstance(a, SetPrice) for a in actions)
    assert all(total_willing([10_000], a.price, P, world.wholesale_mean) == 0 for a in actions)  # type: ignore[union-attr]
    assert apply(world, "A", actions) == []
    assert list(agent.actions(observe(world, "A", auction=RULES, phase=PHASE_AUCTION))) == []


@each_class
def test_too_short_a_game_for_any_delivery_produces_no_orders(cls: type[BaseOpponent]) -> None:
    world = duo(ticks=10)  # contract limit 1: nothing could ever be delivered
    assert world.max_duration == 1
    run(world, {"A": make(cls)}, 10)
    assert not world.contracts and world.balance["A"] == 100_000


@each_class
def test_no_order_is_placed_that_could_not_arrive_before_the_end(cls: type[BaseOpponent]) -> None:
    world = duo(ticks=40)
    agents: dict[str, Agent] = {"A": make(cls), **rivals(world, "B", "C")}
    late: list[SubmitContract] = []

    def watch(team: str, obs: Observation, actions: list[Action]) -> None:
        if team == "A" and obs.tick >= 39:
            late.extend(a for a in actions if isinstance(a, SubmitContract))
        if team == "A":
            for a in actions:
                if isinstance(a, SubmitContract):
                    assert 2 <= a.duration <= world.max_duration
                    assert a.price >= world.suppliers[a.supplier_id].price

    run(world, agents, 40, watch=watch)
    assert world.finished and not late


# ---------------------------------------------------------------- shared arithmetic


def test_zone_rows_give_the_same_pools_as_the_forecast_helper() -> None:
    world = random_world(3, teams=5, ticks=60)
    for store in world.stores.values():
        if store.owner is None:
            continue
        obs = observe(world, store.owner, auction=RULES)
        rows = zone_rows(obs, store.id)
        assert rows is not None
        pools = [round(c * P.demand_per_customer + 1e-9) for c in customers_by_zone(rows, store.rating)]
        assert view_of(make(ZoneAverageFollower), obs, store.id).pools == zone_pools(obs, store.id) == pools


def test_projection_of_a_lone_store_matches_the_engine_tick_for_tick() -> None:
    def lone() -> World:
        world = World(
            P,
            playing_ticks=60,
            zones=[Zone(1, "Only", 400, (1,))],
            stores=[Store(1, "S1", 300, "A", 3.0)],
            suppliers=[Supplier(1, "s", 20, 900)],
            balances={"A": 100_000},
        )
        world.submit_contract("A", 1, 1, 120, 20, 6)
        world.set_price("A", 1, 1_000_000)
        world.step()  # the contract activates; deliveries of 120 a tick follow
        world.stores[1].stock = 90
        world.set_price("A", 1, 30)  # 325 units wanted a tick against 210, then 120: the rating must fall
        return world

    obs = observe(lone(), "A", auction=RULES)
    rows = zone_rows(obs, 1)
    assert rows is not None
    reserve = reservation_price(P.demand_elasticity_k, obs.wholesale_mean)
    for horizon in (1, 2, 4):
        sold, rating, stock, wasted = project(rows, 3.0, 30, 210, 300, [120] * 4, horizon, P, reserve, None)
        twin = lone()
        reports = [twin.step() for _ in range(horizon)]
        assert sold == sum(r.stores[1].sold for r in reports)
        assert stock == twin.stores[1].stock and wasted == sum(r.stores[1].wasted for r in reports)
        assert rating == pytest.approx(twin.stores[1].rating, abs=1e-12)
        assert rating < 3.0
    # Deliveries beyond the shelf are lost, exactly as on the server.
    sold, _, stock, wasted = project(rows, 3.0, 60, 210, 300, [120] * 3, 3, P, reserve, None)
    twin = lone()
    twin.set_price("A", 1, 60)
    reports = [twin.step() for _ in range(3)]
    assert wasted == sum(r.stores[1].wasted for r in reports) > 0
    assert (sold, stock) == (sum(r.stores[1].sold for r in reports), twin.stores[1].stock)


def test_rivals_price_is_recovered_from_the_zone_average() -> None:
    reserve, pool = 60.0, 300.0
    for mine, sold, rivals in ((45, 80, 38.0), (30, 150, 44.0), (40, 100, 40.0)):
        units = pool * (1.0 - rivals / reserve)
        average = (mine * sold + rivals * units) / (sold + units)
        assert rivals_price_from_average(average, mine, sold, pool, reserve) == pytest.approx(
            rivals, rel=1e-9
        )
    assert rivals_price_from_average(41.0, 45, 80, 0.0, reserve) == 41.0  # nobody else there: no correction


@each_class
def test_the_price_in_force_never_asks_more_units_than_the_shelf_holds(cls: type[BaseOpponent]) -> None:
    """Every strategy keeps its stores fully served: a short shelf is priced up, an empty one closed."""
    world = duo()
    agents: dict[str, Agent] = {"A": make(cls), **rivals(world, "B", "C")}
    reports = run(world, agents, 45)
    served = [(r.tick, sid) for r in reports for sid in (1, 3) if r.stores[sid].sold < r.stores[sid].willing]
    assert served == []
    assert sum(r.stores[sid].sold for r in reports for sid in (1, 3)) > 0
    assert sum(r.stores[sid].wasted for r in reports for sid in (1, 3)) == 0
    assert world.score("A") > 100_000


@each_class
def test_wrong_announced_demand_does_not_leave_a_dead_shelf(cls: type[BaseOpponent]) -> None:
    """Told a reservation price twice the true one, a store first prices itself out of the market.
    It must notice that nothing sells and come back to prices people pay."""
    world = duo()
    wrong = dataclasses.replace(P, demand_elasticity_k=2.0 * P.demand_elasticity_k)
    agents: dict[str, Agent] = {"A": make(cls), **rivals(world, "B", "C")}
    reports = run(world, agents, 30, beliefs={"A": wrong})
    reserve = reservation_price(P.demand_elasticity_k, world.wholesale_mean)
    late = reports[12:]
    assert all(sum(r.stores[sid].sold for r in late) > 0 for sid in (1, 3))
    assert all(world.stores[sid].price < reserve for sid in (1, 3))  # type: ignore[operator]
    assert world.revenue["A"] > 0


# ---------------------------------------------------------------- 1. Bayesian estimator


@pytest.mark.parametrize(("d0", "k0"), [(1.0, 3.0), (2.2, 3.0), (1.5, 4.5), (1.5, 2.2), (0.9, 4.2)])
def test_bayesian_estimate_converges_to_the_true_demand_from_wrong_beliefs(d0: float, k0: float) -> None:
    world = random_world(1, teams=4, ticks=40)
    wrong = dataclasses.replace(P, demand_per_customer=d0, demand_elasticity_k=k0)
    bot = BayesianEstimator(random.Random(1))
    agents: dict[str, Agent] = rivals(world, *world.balance)
    agents["T0"] = bot
    run(world, agents, 30, beliefs={"T0": wrong})
    true_reserve = reservation_price(P.demand_elasticity_k, world.wholesale_mean)
    assert bot.demand_estimate is not None and bot.reservation_estimate is not None
    assert abs(bot.demand_estimate - P.demand_per_customer) < 0.12
    assert abs(bot.demand_estimate - P.demand_per_customer) < 0.4 * max(0.3, abs(d0 - P.demand_per_customer))
    assert bot.reservation_estimate == pytest.approx(true_reserve, rel=0.05)
    assert bot.samples >= 4 and bot.uncertainty() < 0.05
    # It plans with its own estimate, not with what it keeps being told.
    seen = bot.corrected(observe(world, "T0", auction=RULES, beliefs=wrong))
    assert seen.params.demand_per_customer == bot.demand_estimate
    assert world.score("T0") > 100_000


def test_bayesian_regression_recovers_both_parameters_from_exact_sales_at_two_prices() -> None:
    world = duo()
    bot = BayesianEstimator(random.Random(0))
    told = dataclasses.replace(P, demand_per_customer=0.7, demand_elasticity_k=5.0)
    bot.believed(observe(world, "A", auction=RULES, beliefs=told))  # prior: both numbers far off
    reserve = 62.0
    for customers, price in ((200, 44), (150, 38), (200, 40), (180, 47)):
        sold = round(round(customers * 1.5) * (1.0 - price / reserve))
        bot._absorb(customers, price, sold, 1, exact=True)
    assert bot.demand_estimate == pytest.approx(1.5, rel=0.03)
    assert bot.reservation_estimate == pytest.approx(reserve, rel=0.02)
    assert bot.uncertainty() < 0.05


def test_bayesian_treats_a_sold_out_shelf_as_a_bound_not_as_a_measurement() -> None:
    world = duo()
    bot = BayesianEstimator(random.Random(0))
    bot.believed(observe(world, "A", auction=RULES))
    before, doubt = bot.demand_estimate, bot.uncertainty()
    assert before is not None
    expected = 200 * 1.5 * (1.0 - 40 / reservation_price(P.demand_elasticity_k, world.wholesale_mean))
    bot._absorb(200, 40, round(expected * 1.3), 1, exact=False)  # emptied by 30% more than expected
    after = bot.demand_estimate
    assert after is not None and after > before
    # No certainty is claimed from "at least this much": the spread of the estimate is untouched.
    assert bot.uncertainty() * after == pytest.approx(doubt * before)
    assert bot.samples == 0


def selling_prices(reports: Sequence[TickReport], store_id: int) -> list[int]:
    """Prices at which the store sold on the given ticks (revenue / units)."""
    return [r.stores[store_id].revenue // r.stores[store_id].sold for r in reports if r.stores[store_id].sold]


def test_bayesian_varies_its_price_while_it_is_uncertain_and_settles_afterwards() -> None:
    world = duo()
    wrong = dataclasses.replace(P, demand_per_customer=1.1, demand_elasticity_k=3.6)
    bot = BayesianEstimator(random.Random(2))
    agents: dict[str, Agent] = {"A": bot, **rivals(world, "B", "C")}
    reports = run(world, agents, 36, beliefs={"A": wrong})
    assert bot.uncertainty() < bot.settled
    # Two prices are needed to tell demand per customer from the reservation price.
    assert len(set(selling_prices(reports[:8], 1))) >= 2
    assert len(set(selling_prices(reports[-6:], 1))) <= 2


def test_bayesian_bid_follows_what_winning_has_cost_so_far() -> None:
    world = open_world()
    store_id = sorted(world.stores)[3]
    bot = BayesianEstimator(random.Random(0))
    cheap = auction_observation(world, "T0", rounds_closed=3, auctioned=(1, 2, 3), closing_bids=(40, 55, 60))
    dear = auction_observation(
        world, "T0", rounds_closed=3, auctioned=(1, 2, 3), closing_bids=(9_000, 12_000, 11_000)
    )
    rnd = round_for(world, store_id)
    assert bot.auction_bid(cheap, rnd, final=False) is None  # only at the final call
    low, high = bot.auction_bid(cheap, rnd, final=True), bot.auction_bid(dear, rnd, final=True)
    assert low is not None and high is not None
    assert 60 < low <= 1.1 * 60 + 2  # just above the going rate, nowhere near its valuation
    assert high > 10 * low and high <= dear.balance


# ---------------------------------------------------------------- 2. lookahead optimiser


def horizon_profit(bot: LookaheadOptimizer, view: StoreView, shelf: int, price: int, reserve: float) -> float:
    """Profit of holding ``price`` for the optimiser's horizon, by the exact forward model."""
    sold, _, _, _ = project(
        view.zones,
        view.rating,
        price,
        shelf,
        view.capacity,
        None,
        bot.horizon,
        P,
        reserve,
        bot.rival_price.get(view.id),
    )
    return sold * (price - view.cost)


def test_lookahead_price_is_the_best_of_its_window_by_exact_projection() -> None:
    for seed in (2, 3, 4):
        world = random_world(seed, teams=4, ticks=60)
        agents: dict[str, Agent] = rivals(world, *world.balance)
        bot = LookaheadOptimizer(random.Random(seed))
        agents["T0"] = bot
        run(world, agents, 6)
        obs = observe(world, "T0", auction=RULES)
        reserve = reservation_price(P.demand_elasticity_k, world.wholesale_mean)
        for view in bot.views(obs, set(), []):
            for shelf in (view.capacity, max(1, view.shelf // 2)):
                chosen = bot._search(obs, view, shelf, bot.horizon)
                assert chosen is not None
                best = max(
                    horizon_profit(bot, view, shelf, price, reserve)
                    for price in range(math.ceil(view.cost), math.ceil(reserve))
                )
                assert horizon_profit(bot, view, shelf, chosen, reserve) >= 0.99 * best


def test_lookahead_sells_back_the_last_delivery_of_its_contracts_without_starving_the_shelf() -> None:
    world = duo()
    bot = LookaheadOptimizer(random.Random(0))
    agents: dict[str, Agent] = {"A": bot, **rivals(world, "B", "C")}
    sold_back: list[int] = []

    def watch(team: str, obs: Observation, actions: list[Action]) -> None:
        if team != "A":
            return
        for action in actions:
            if isinstance(action, CancelContract):
                contract = world.contracts[action.contract_id]
                # Cancelled while delivering, one tick before its end: two ticks are refunded
                # (less the penalty) for the one delivery given up.
                assert contract.start_tick is not None and contract.end_tick == obs.tick + 1
                sold_back.append(contract.id)

    reports = run(world, agents, 40, watch=watch)
    assert len(sold_back) >= 6
    assert all(r.stores[sid].sold == r.stores[sid].willing for r in reports for sid in (1, 3))
    assert sum(r.stores[sid].wasted for r in reports for sid in (1, 3)) == 0
    # What a delivered unit costs is reckoned accordingly: D - 1.6 ticks paid for D - 2 deliveries.
    obs = observe(world, "A", auction=RULES)
    plain = BaseOpponent.unit_cost(bot, obs, 1)
    limit = world.max_duration
    assert bot.unit_cost(obs, 1) == pytest.approx(
        plain * ((limit - 1.6) / (limit - 2)) / (limit / (limit - 1))
    )
    assert bot.unit_cost(obs, 1) < plain


def test_lookahead_keeps_the_last_delivery_when_the_refund_is_not_worth_it() -> None:
    harsh = dataclasses.replace(P, contract_cancel_penalty_percent=60)
    world = duo(params=harsh)
    bot = LookaheadOptimizer(random.Random(0))
    cancels: list[Action] = []

    def watch(team: str, obs: Observation, actions: list[Action]) -> None:
        cancels.extend(a for a in actions if team == "A" and isinstance(a, CancelContract))

    reports = run(world, {"A": bot, **rivals(world, "B", "C")}, 30, watch=watch)
    assert cancels == []
    assert all(r.stores[sid].sold == r.stores[sid].willing for r in reports[2:] for sid in (1, 3))


def test_lookahead_bids_only_at_the_final_call_and_in_proportion_to_value() -> None:
    world = World(
        P,
        playing_ticks=60,
        zones=[Zone(1, "Big", 900, (1, 2)), Zone(2, "Small", 150, (3, 4)), Zone(3, "Mid", 400, (5, 6))],
        stores=[Store(i, f"S{i}", 400, None, 3.0) for i in range(1, 7)],
        suppliers=[Supplier(1, "s", 20, 5000)],
        balances=dict.fromkeys(("A", "B", "C"), 100_000),
    )
    bot = LookaheadOptimizer(random.Random(0))
    obs = auction_observation(world, "A")
    assert bot.auction_bid(obs, round_for(world, 1), final=False) is None
    big, small = (bot.auction_bid(obs, round_for(world, sid), final=True) for sid in (1, 3))
    assert big is not None and big > 0
    # Six stores for six slots: a store in the small zone is the one everybody can still get later.
    assert small is None or small < big / 3


# ---------------------------------------------------------------- 3. Monte Carlo planner


def test_monte_carlo_decisions_average_well_under_five_milliseconds() -> None:
    world = random_world(4, teams=5, ticks=60)
    agents = {team: make(MonteCarloPlanner, i) for i, team in enumerate(world.balance)}
    spent: list[float] = []
    while not world.finished:
        for team, agent in agents.items():
            obs = observe(world, team, auction=RULES)
            started = time.perf_counter()
            actions = list(agent.actions(obs))
            spent.append(time.perf_counter() - started)
            assert apply(world, team, actions) == []
        world.step()
    assert len(spent) == 5 * 60
    assert sum(spent) / len(spent) < 0.005


def test_monte_carlo_compares_a_bounded_number_of_plans_and_always_the_heuristic_one() -> None:
    world = duo()
    bot = MonteCarloPlanner(random.Random(3))
    agents: dict[str, Agent] = {"A": bot, **rivals(world, "B", "C", share=0.6)}
    run(world, agents, 8)
    obs = observe(world, "A", auction=RULES)
    view = view_of(bot, obs, 1)
    assert bot.rival_price.get(1) is not None  # it has read the rivals' price from its rating
    scenarios = bot._rival_scenarios(view)
    assert len(scenarios) == bot.scenarios
    assert sum(s for s in scenarios if s is not None) / len(scenarios) == pytest.approx(bot.rival_price[1])
    assert all(s is not None and abs(s / bot.rival_price[1] - 1.0) < 0.5 for s in scenarios)

    # With a single plan the planner is the heuristic: one-tick profit price, demand-matching order.
    single = type("Single", (MonteCarloPlanner,), {"plans": 1})(random.Random(3))
    single.rival_price, single.rival_history = dict(bot.rival_price), dict(bot.rival_history)
    price, qty = single.choose(obs, view, set())
    assert price == single.profit_price(obs, 1, view.cost, stock=view.shelf)
    demand = single.demand_at(obs, view, price)
    assert qty == max(0, single.top_up(view, demand, max(0, view.shelf - demand)))

    # With all its plans, what it picks scores at least as well in its own simulation.
    def outcome(price: int, qty: int) -> float:
        reserve = reservation_price(P.demand_elasticity_k, world.wholesale_mean)
        horizon = bot.horizon
        inflow = [bot.pipeline(obs, 1, ahead, set()) + qty for ahead in range(2, horizon + 1)]
        total = 0.0
        for rival in scenarios:
            sold, _, _, wasted = project(
                view.zones, view.rating, price, view.shelf, view.capacity, inflow, horizon, P, reserve, rival
            )
            total += sold * (price - view.cost) - wasted * view.cost
        return total / len(scenarios)

    chosen = type("Fixed", (MonteCarloPlanner,), {"_rival_scenarios": lambda self, view: scenarios})(
        random.Random(5)
    )
    chosen.rival_price, chosen.rival_history = dict(bot.rival_price), dict(bot.rival_history)
    best_price, best_qty = chosen.choose(obs, view, set())
    assert best_price is not None
    assert outcome(best_price, best_qty) >= 0.97 * outcome(price, qty)


def test_monte_carlo_plans_are_reproducible_from_the_generator() -> None:
    def decisions(seed: int) -> list[list[Action]]:
        world = duo()
        bot = MonteCarloPlanner(random.Random(seed))
        out: list[list[Action]] = []
        run(
            world,
            {"A": bot, **rivals(world, "B", "C")},
            12,
            watch=lambda t, o, a: out.append(a) if t == "A" else None,
        )
        return out

    assert decisions(1) == decisions(1)
    assert decisions(1) != decisions(2)


def test_monte_carlo_bid_is_drawn_from_scenarios_of_what_rivals_pay() -> None:
    world = open_world()
    store_id = sorted(world.stores)[3]
    rnd = round_for(world, store_id)
    seen = auction_observation(
        world, "T0", rounds_closed=3, auctioned=(1, 2, 3), closing_bids=(4_000, 5_000, 6_000)
    )
    blind = auction_observation(world, "T0")
    assert make(MonteCarloPlanner).auction_bid(seen, rnd, final=False) is None
    bids = [make(MonteCarloPlanner, seed).auction_bid(seen, rnd, final=True) for seed in range(30)]
    assert all(b is not None for b in bids)
    amounts = [b for b in bids if b is not None]
    assert len(set(amounts)) > 10  # drawn, not computed
    # Around what winning has cost so far, not around its own valuation of the store.
    assert 4_000 * math.exp(-1.2) < min(amounts) and max(amounts) < 6_000 * math.exp(1.2) + 2
    opening = [
        make(MonteCarloPlanner, seed).auction_bid(blind, round_for(world, 1), final=True)
        for seed in range(30)
    ]
    assert len({b for b in opening if b is not None}) > 10
    assert all(b is None or 0 < b <= blind.balance for b in opening)


# ---------------------------------------------------------------- 4. zone-average follower


def test_follower_reads_the_zone_average_from_its_rating_and_prices_just_below_it() -> None:
    world = duo()
    bot = ZoneAverageFollower(random.Random(0))
    agents: dict[str, Agent] = {"A": bot, **rivals(world, "B", "C")}
    readings: dict[int, float | None] = {}

    def watch(team: str, obs: Observation, actions: list[Action]) -> None:
        if team == "A":
            readings[obs.tick] = bot.zone_average.get(1)

    reports = run(world, agents, 30, watch=watch)
    compared = 0
    for report in reports[:-1]:
        mine, rival = report.stores[1], report.stores[2]
        if not (mine.sold and rival.sold):
            continue
        # Stores 1 and 2 are the only sellers of zone North: revenue / units is each one's price.
        if mine.revenue * rival.sold == rival.revenue * mine.sold:
            continue  # same price on both sides: the rating carries no price signal on such a tick
        truth = (mine.revenue + rival.revenue) / (mine.sold + rival.sold)
        assert readings[report.tick] == pytest.approx(truth, rel=1e-9)
        compared += 1
    assert compared >= 15

    obs = observe(world, "A", auction=RULES)
    view = view_of(bot, obs, 1)
    average = bot.zone_average[1]
    target = bot.target_price(obs, view)
    assert target is not None
    assert target == round(average * (1.0 - bot.undercut)) or target == math.ceil(view.cost * bot.cost_floor)
    assert math.ceil(view.cost * bot.cost_floor) <= target < average
    assert world.stores[1].price == target  # the shelf is stocked, so that is the price in force


def test_follower_never_goes_below_cost_plus_five_percent() -> None:
    world = duo()
    bot = ZoneAverageFollower(random.Random(0))
    obs = observe(world, "A", auction=RULES)
    view = view_of(bot, obs, 1)
    bot.zone_average[1] = view.cost * 0.6  # a zone that sells below our cost
    assert bot.target_price(obs, view) == math.ceil(view.cost * 1.05)
    bot.zone_average[1] = 10_000.0  # a nonsense reading must not carry the price away either
    assert bot.target_price(obs, view) == bot.profit_price(obs, 1, view.cost)


def test_follower_alone_in_its_zones_uses_the_one_tick_profit_price() -> None:
    world = World(
        P,
        playing_ticks=60,
        zones=[Zone(1, "Mine", 400, (1,)), Zone(2, "Theirs", 300, (2, 3))],
        stores=[Store(1, "S1", 400, "A", 3.0), Store(2, "S2", 400, "B", 3.0), Store(3, "S3", 400, "C", 3.0)],
        suppliers=[Supplier(1, "cheap", 18, 600), Supplier(2, "dear", 24, 900)],
        balances={"A": 100_000, "B": 100_000, "C": 100_000},
    )
    bot = ZoneAverageFollower(random.Random(0))
    run(world, {"A": bot, **rivals(world, "B", "C")}, 10)
    obs = observe(world, "A", auction=RULES)
    view = view_of(bot, obs, 1)
    assert view.alone and bot.zone_average.get(1) is None  # nobody to compare prices with
    plan = best_price(
        view.pools,
        stock=None,
        unit_cost=view.cost,
        params=P,
        wholesale_mean=world.wholesale_mean,
        max_price=10**6,
    )
    assert plan is not None and bot.target_price(obs, view) == plan[0] == world.stores[1].price


def test_followers_undercut_each_other_and_the_rest_of_the_zone_but_not_below_their_floor() -> None:
    world = World(
        P,
        playing_ticks=60,
        zones=[Zone(1, "Shared", 900, (1, 2, 3))],
        stores=[Store(1, "S1", 500, "A", 3.0), Store(2, "S2", 500, "B", 3.0), Store(3, "S3", 500, "C", 3.0)],
        suppliers=[Supplier(1, "cheap", 18, 300), Supplier(2, "dear", 24, 900)],
        balances={"A": 100_000, "B": 100_000, "C": 100_000},
    )
    bots = {"A": ZoneAverageFollower(random.Random(0)), "B": ZoneAverageFollower(random.Random(1))}
    reports = run(world, {**bots, **rivals(world, "C")}, 40)

    def prices(store_id: int) -> list[int]:
        return [
            r.stores[store_id].revenue // r.stores[store_id].sold for r in reports if r.stores[store_id].sold
        ]

    anchor = prices(3)
    for team, store_id in (("A", 1), ("B", 2)):
        series = prices(store_id)
        assert series[-1] < series[0] and series[-1] < anchor[-1]
        cost = bots[team].unit_cost(observe(world, team, auction=RULES), store_id)
        assert min(series) >= math.floor(cost * 1.05)
    # Cheaper than the zone average, their ratings pull ahead of the store that does not follow.
    assert min(world.stores[1].rating, world.stores[2].rating) > world.stores[3].rating


# ---------------------------------------------------------------- 5. market controller


THREE_SLOTS = dataclasses.replace(RULES, max_stores_per_team=3)


def paired_zones(owners: Mapping[int, str]) -> World:
    """Three equal zones of two stores each; ``owners`` says who already holds what."""
    return World(
        P,
        playing_ticks=60,
        zones=[Zone(1, "One", 400, (1, 2)), Zone(2, "Two", 400, (3, 4)), Zone(3, "Three", 400, (5, 6))],
        stores=[Store(i, f"S{i}", 400, owners.get(i), 3.0) for i in range(1, 7)],
        suppliers=[Supplier(1, "s", 20, 5000)],
        balances=dict.fromkeys(("A", "B", "C"), 100_000),
    )


def test_controller_pays_clearly_more_for_the_store_that_completes_a_zone() -> None:
    # Store 2 is on offer and store 1, its only neighbour, has an owner: us in one world, a rival
    # in the other. Everything else about the two situations is the same.
    ours = paired_zones({1: "A", 5: "A", 3: "B"})
    theirs = paired_zones({1: "B", 5: "A", 3: "A"})
    bids = []
    for world in (ours, theirs):
        obs = auction_observation(world, "A", rules=THREE_SLOTS, rounds_closed=3, auctioned=(1, 3, 5))
        bot = MarketController(random.Random(0))
        rnd = round_for(world, 2)
        assert bot.auction_bid(obs, rnd, final=False) is None
        assert bot.shares_zone(obs, rnd) is (world is ours)
        bids.append(bot.auction_bid(obs, rnd, final=True))
    with_synergy, without = bids
    assert with_synergy is not None and without is not None
    assert with_synergy >= 1.5 * without > 0
    assert with_synergy <= ours.balance["A"]


def test_controller_prefers_zones_with_few_stores() -> None:
    world = World(
        P,
        playing_ticks=60,
        zones=[
            Zone(1, "Quiet", 400, (1, 2)),
            Zone(2, "Crowded", 400, (3, 4, 5, 6, 7, 8)),
            Zone(3, "Usual", 400, (9, 10, 11, 12)),
        ],
        stores=[Store(i, f"S{i}", 400, None, 3.0) for i in range(1, 13)],
        suppliers=[Supplier(1, "s", 20, 5000)],
        balances=dict.fromkeys(("A", "B", "C"), 100_000),
    )
    bot = MarketController(random.Random(0))
    obs = auction_observation(world, "A")
    quiet, crowded, usual = (bot.zone_preference(obs, round_for(world, sid)) for sid in (1, 3, 9))
    assert quiet > usual == 1.0 > crowded
    assert bot.zone_preference(obs, RoundInfo(1, "?", None, None, (), 0, None, 0)) == 1.0


def test_controller_hoards_the_cheapest_supply_at_a_premium_and_sells_the_extra_volume() -> None:
    world = duo()
    bot = MarketController(random.Random(0))
    agents: dict[str, Agent] = {"A": bot, **rivals(world, "B", "C")}
    orders: list[tuple[int, SubmitContract]] = []
    cancels: list[CancelContract] = []

    def watch(team: str, obs: Observation, actions: list[Action]) -> None:
        if team == "A":
            orders.extend((obs.tick, a) for a in actions if isinstance(a, SubmitContract))
            cancels.extend(a for a in actions if isinstance(a, CancelContract))

    obs0 = observe(world, "A", auction=RULES)
    needs = {}
    for sid in (1, 3):
        view = view_of(bot, obs0, sid)
        plan = best_price(
            view.pools,
            stock=None,
            unit_cost=view.cost,
            params=P,
            wholesale_mean=world.wholesale_mean,
            max_price=10**6,
        )
        assert plan is not None
        needs[sid] = plan[1]  # what a one-tick profit maximiser would sell
    reports = run(world, agents, 30, watch=watch)

    first = [o for tick, o in orders if tick == 0]
    cheapest = min(s.price for s in world.suppliers.values())
    assert first and all(o.price == world.suppliers[o.supplier_id].price + 3 for _, o in orders)
    assert all(o.duration == world.max_duration for o in first)  # the longest term
    assert {
        o.supplier_id for o in first if world.suppliers[o.supplier_id].price == cheapest
    }  # cheapest first
    for sid in (1, 3):
        held = sum(o.qty for o in first if o.store_id == sid)
        assert held >= 1.25 * needs[sid]  # more than it needs ...
        assert held <= world.stores[sid].capacity  # ... but no more than the shelf takes
    # The extra volume is sold: lower price than the one-tick optimum, more units, nothing wasted.
    obs = observe(world, "A", auction=RULES)
    for sid in (1, 3):
        view = view_of(bot, obs, sid)
        assert world.stores[sid].price < bot.profit_price(obs, sid, view.cost)  # type: ignore[operator]
        assert sum(r.stores[sid].sold for r in reports[-5:]) / 5 > needs[sid]
    assert sum(r.stores[sid].wasted for r in reports for sid in (1, 3)) == 0
    assert cancels == []  # nothing overflowed, so nothing was cancelled


def test_controller_cancels_supply_only_when_it_would_overflow_the_shelf() -> None:
    world = duo()
    bot = MarketController(random.Random(0))
    agents: dict[str, Agent] = {"A": bot, **rivals(world, "B", "C")}
    run(world, agents, 6)
    extra = world.submit_contract("A", 3, 1, 380, 24, 6)  # far more than store 1 can ever shelve
    world.step()
    assert extra.status == ACTIVE
    obs = observe(world, "A", auction=RULES)
    cancelled = {a.contract_id for a in bot.actions(obs) if isinstance(a, CancelContract)}
    assert cancelled
    kept = sum(c.qty for c in obs.contracts if c.store_id == 1 and c.id not in cancelled)
    assert kept <= world.stores[1].capacity
    assert all(world.contracts[cid].store_id == 1 for cid in cancelled)  # store 3 is left in peace


# ---------------------------------------------------------------- 6. contrarian


def test_contrarian_buys_from_the_supplier_with_the_most_free_capacity() -> None:
    world = duo()
    bot = Contrarian(random.Random(0))
    agents: dict[str, Agent] = {"A": bot, **rivals(world, "B", "C")}
    first_orders: list[tuple[SubmitContract, Observation]] = []

    def watch(team: str, obs: Observation, actions: list[Action]) -> None:
        placed = [a for a in actions if team == "A" and isinstance(a, SubmitContract)]
        if placed:
            first_orders.append((placed[0], obs))

    run(world, agents, 30, watch=watch)
    assert len(first_orders) >= 5
    cheapest = min(s.price for s in world.suppliers.values())
    for order, obs in first_orders:
        idlest = max(s.free for s in obs.suppliers.values())
        assert obs.suppliers[order.supplier_id].free == idlest
    assert all(world.suppliers[order.supplier_id].price > cheapest for order, _ in first_orders)
    # And it reckons with what that supply costs, not with the cheapest list price.
    obs0 = observe(duo(), "A", auction=RULES)
    assert Contrarian(random.Random(0)).unit_cost(obs0, 1) == pytest.approx(24 * 6 / 5)


def test_contrarian_bids_only_on_stores_nobody_wants_unless_it_would_end_with_nothing() -> None:
    world = open_world()
    ids = sorted(world.stores)
    bot = Contrarian(random.Random(0))
    early = auction_observation(world, "T0")
    assert bot.auction_bid(early, round_for(world, ids[0]), final=False) is None
    untouched = bot.auction_bid(early, round_for(world, ids[0]), final=True)
    assert untouched is not None and untouched > 0
    assert bot.auction_bid(early, round_for(world, ids[0], high_bid=1, leader="T1"), final=True) is None
    assert bot.auction_bid(early, round_for(world, ids[0], high_bid=5_000, leader="T1"), final=True) is None

    # Last round, no store yet, somebody already bidding: now it fights.
    last = auction_observation(
        world,
        "T0",
        rounds_closed=len(ids) - 1,
        auctioned=tuple(ids[:-1]),
        closing_bids=(3_000,) * (len(ids) - 1),
    )
    fight = bot.auction_bid(last, round_for(world, ids[-1], high_bid=5_000, leader="T1"), final=True)
    assert fight is not None and fight > 5_000
    # With a store in hand it stays out of the same contested round.
    world.stores[ids[0]].owner = "T0"
    calm = auction_observation(
        world,
        "T0",
        rounds_closed=len(ids) - 1,
        auctioned=tuple(ids[:-1]),
        closing_bids=(3_000,) * (len(ids) - 1),
    )
    assert bot.auction_bid(calm, round_for(world, ids[-1], high_bid=5_000, leader="T1"), final=True) is None


def test_contrarian_prices_against_the_trend_of_what_the_others_charge() -> None:
    world = duo()
    bot = Contrarian(random.Random(0))
    agents: dict[str, Agent] = {"A": bot, **rivals(world, "B", "C", share=0.6)}  # cheaper than us: a signal
    run(world, agents, 8)
    obs = observe(world, "A", auction=RULES)
    view = view_of(bot, obs, 1)
    base = bot.profit_price(obs, 1, view.cost)
    assert base is not None and 1 in bot.outcomes and bot.outcomes[1].rival_price is not None

    def stance(history: list[float]) -> int | None:
        bot.rival_history[1], bot.rival_price[1] = list(history), history[-1]
        return bot.target_price(obs, view)

    bot.stance.clear()
    assert bot.trend(1) == 0 and stance([42.0, 42.0, 42.0, 42.0, 42.0]) == base  # no trend: no stance
    falling = stance([44.0, 44.0, 44.0, 40.0, 40.0])
    assert bot.trend(1) == -1 and falling is not None and falling > base  # they cut: keep the margin
    assert stance([40.0, 40.0, 40.0, 40.0, 40.0]) == falling  # the niche is kept until the tide turns
    rising = stance([40.0, 40.0, 40.0, 44.0, 44.0])
    assert bot.trend(1) == 1 and rising is not None and rising < min(base, 44.0)  # they raise: undercut
    assert rising >= math.ceil(view.cost * bot.cost_floor)
    # One step back and forth is no trend: the stance stays, and the price stays under theirs.
    wobble = stance([42.0, 43.0, 42.0, 43.0, 42.0])
    assert bot.trend(1) == 0 and wobble == round(42.0 * (1.0 - bot.undercut)) < base


# ---------------------------------------------------------------- 7. leader hunter


def test_hunter_opens_high_enough_to_make_a_sniper_pay_and_raises_until_its_limit() -> None:
    world = open_world()
    store_id = sorted(world.stores)[0]
    bot = LeaderHunter(random.Random(0))
    obs = auction_observation(world, "T0")
    opening = bot.auction_bid(obs, round_for(world, store_id), final=False)
    assert opening is not None  # it does not wait for the last moment
    assert (
        bot.auction_bid(obs, round_for(world, store_id, high_bid=opening, leader="T0"), final=False) is None
    )
    assert bot.auction_bid(obs, round_for(world, store_id, high_bid=opening, leader="T0"), final=True) is None

    high, raises = opening, 0
    while True:  # a rival tops every bid by one credit
        high += 1
        answer = bot.auction_bid(obs, round_for(world, store_id, high_bid=high, leader="T1"), final=False)
        if answer is None:
            break
        assert answer > high
        high, raises = answer, raises + 1
    limit = high - 1
    assert raises >= 2 and limit <= obs.balance
    assert opening >= 0.5 * limit  # a "high bid + 1" sniper pays most of what the hunter would
    late = bot.auction_bid(obs, round_for(world, store_id, high_bid=opening + 1, leader="T1"), final=True)
    assert late is not None and late > opening + 1


def test_hunter_undercuts_where_it_meets_the_leader_and_nowhere_else() -> None:
    world = duo()
    world.balance.update({"A": 100_000, "B": 150_000, "C": 90_000})  # B leads the standings
    bot = LeaderHunter(random.Random(0))
    agents: dict[str, Agent] = {"A": bot, **rivals(world, "B", "C")}
    orders: list[tuple[SubmitContract, int]] = []  # with what it had learned to add at that supplier

    def watch(team: str, obs: Observation, actions: list[Action]) -> None:
        if team == "A":
            orders.extend(
                (a, bot.outbid.get(a.supplier_id, 0)) for a in actions if isinstance(a, SubmitContract)
            )

    reports = run(world, agents, 12, watch=watch)
    obs = observe(world, "A", auction=RULES)
    assert bot.leader(obs) == "B"
    assert bot.meets(obs, 1, "B") and not bot.meets(obs, 3, "B")
    shared, other = view_of(bot, obs, 1), view_of(bot, obs, 3)
    # Store 1 shares zone North with the leader: a small margin over cost. Store 3 does not.
    assert world.stores[1].price == math.ceil(shared.cost * (1.0 + bot.undercut_margin))
    assert world.stores[3].price == bot.profit_price(obs, 3, other.cost)
    assert world.stores[1].price < 0.8 * world.stores[3].price  # type: ignore[operator]
    assert world.stores[1].price < bot.profit_price(obs, 1, shared.cost)  # type: ignore[operator]
    # The leader's store in that zone is being priced out: its rating falls behind ours.
    assert world.stores[2].rating < world.stores[1].rating
    assert all(r.stores[sid].sold == r.stores[sid].willing for r in reports for sid in (1, 3))

    cheapest = min(s.price for s in world.suppliers.values())
    assert orders[0][0].supplier_id == 1  # the cheapest supplier comes first
    for order, learned in orders:
        listed = world.suppliers[order.supplier_id].price
        # Two credits over the list price at the cheapest supplier, for queue priority; elsewhere
        # the list price (plus whatever a lost race has taught it to add).
        assert order.price == listed + max(2 if listed == cheapest else 0, learned)
    assert any(order.price == cheapest + 2 for order, _ in orders)


def test_hunter_picks_the_best_placed_other_team_and_does_not_chase_every_swing() -> None:
    world = duo()
    bot = LeaderHunter(random.Random(0))
    obs = observe(world, "A", auction=RULES)
    assert bot.leader(obs) is None  # nobody is ahead yet: nothing to hunt

    def standings(**scores: int) -> Observation:
        rows = tuple(sorted((Standing(t, s, s, 0, None) for t, s in scores.items()), key=lambda r: -r.score))
        return dataclasses.replace(obs, standings=rows)

    assert bot.leader(standings(A=300_000, B=120_000, C=110_000)) == "B"  # itself excluded
    assert bot.leader(standings(A=100_000, B=120_000, C=120_500)) == "B"  # C is not clearly ahead
    assert bot.leader(standings(A=100_000, B=120_000, C=125_000)) == "C"
    assert bot.leader(dataclasses.replace(obs, standings=(Standing("A", 5, 5, 0, None),))) is None
