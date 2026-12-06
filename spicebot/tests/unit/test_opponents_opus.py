"""Opponents of the "opus" group: legality in whole games (auction and play, both auction modes,
hidden zone membership, short and long games, few and many teams, rules far from the defaults),
determinism, robustness to missing information, the measurement kit they share, and the behaviour
that sets each of them apart."""

from __future__ import annotations

import dataclasses
import math
import random
from collections.abc import Callable, Mapping, Sequence

import pytest

from sim_harness import DEFAULT_PARAMS, DEFAULT_RULES, play, random_world, round_for
from spicebot.api.contract import PHASE_AUCTION, PHASE_PLAYING
from spicebot.core.model import (
    Action,
    Agent,
    AuctionRules,
    CancelContract,
    ContractInfo,
    Observation,
    RoundInfo,
    SetPrice,
    SubmitContract,
)
from spicebot.rules.engine import Limits, Store, Supplier, TickReport, World, Zone
from spicebot.rules.formulas import GameParams, reservation_price
from spicebot.sim.adapter import apply, observe
from spicebot.sim.auction import SEQUENTIAL, ZONE_PARALLEL
from spicebot.sim.game import GameConfig, GameResult, run_game
from spicebot.sim.mapgen import MapSpec, generate_map
from spicebot.sim.opponents import ARENA_GROUPS, GROUPS, HELD_OUT_GROUPS, all_opponents
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.sim.opponents.opus import OPPONENTS
from spicebot.sim.opponents.opus.apex import OpusApex
from spicebot.sim.opponents.opus.kit import (
    Horizon,
    SalesWatch,
    arriving,
    cost_per_delivery,
    rival_cash_ceiling,
    sell_out_price,
    willing_units,
    zone_rows,
)
from spicebot.strategy.forecast import total_willing

P = DEFAULT_PARAMS
RULES = DEFAULT_RULES
FAST_RULES = AuctionRules(100_000, 2, 250, 500, 2, 1, 1_000_000)
SEEDS = (11, 12, 13)
WRITTEN = [c for c in OPPONENTS if not getattr(c, "placeholder", False)]
each_class = pytest.mark.parametrize("cls", WRITTEN, ids=lambda c: c.name)


def make(cls: type[BaseOpponent], seed: int = 0) -> BaseOpponent:
    return cls(random.Random(seed))


class Shopkeeper:
    """A scripted rival: one price, shelves kept stocked from the dearest supplier."""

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
            coming = sum(c.qty for c in live if c.active and c.end_tick >= obs.tick + 1)
            price = self.price if own.stock + coming > 0 else 1_000_000
            if own.price != price:
                out.append(SetPrice(store_id, price))
            demand = total_willing(
                [r.pool for r in zone_rows(obs, store_id) or []], self.price, obs.params, obs.wholesale_mean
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
    reveal: bool = True,
    watch: Callable[[str, Observation, list[Action]], None] | None = None,
) -> list[TickReport]:
    """Play ``ticks`` ticks, checking every decision for legality on the way."""
    reports = []
    for _ in range(ticks):
        if world.finished:
            break
        for team, agent in agents.items():
            obs = observe(world, team, auction=RULES, reveal_game_length=reveal)
            actions = list(agent.actions(obs))
            assert sum(a.cost for a in actions if isinstance(a, SubmitContract)) <= obs.balance
            assert apply(world, team, actions) == []
            if watch is not None:
                watch(team, obs, actions)
        reports.append(world.step())
    return reports


def auction_obs(
    world: World,
    team: str,
    *,
    rules: AuctionRules = RULES,
    closed: Sequence[tuple[int, int]] = (),
    open_rounds: tuple[RoundInfo, ...] = (),
    reveal: bool = False,
) -> Observation:
    return observe(
        world,
        team,
        auction=rules,
        phase=PHASE_AUCTION,
        rounds_closed=len(closed),
        auctioned_store_ids=[store_id for store_id, _ in closed],
        closing_bids=[price for _, price in closed],
        closing_prices=dict(closed),
        open_rounds=open_rounds,
        reveal_game_length=reveal,
    )


def open_world(seed: int = 5, teams: int = 4, ticks: int = 60) -> World:
    return random_world(seed, teams=teams, ticks=ticks, owned=False)


# ---------------------------------------------------------------- the group as a whole


def test_group_is_an_arena_group_apart_from_the_development_and_held_out_sets() -> None:
    names = tuple(cls.name for cls in OPPONENTS)
    assert names[0] == "opus-apex"
    assert all(name.startswith("opus-") for name in names)
    assert "opus" in ARENA_GROUPS
    assert tuple(all_opponents(("opus",))) == names
    assert not set(names) & (set(all_opponents(GROUPS)) | set(all_opponents(HELD_OUT_GROUPS)))
    for cls in OPPONENTS:
        assert issubclass(cls, BaseOpponent)
        assert cls.description and "\n" not in cls.description
        assert make(cls).name == cls.name


def test_no_opus_module_reaches_into_spicebots_strategies() -> None:
    """Independence: the Opus bots may use the rules and the shared demand forecast, nothing else
    of ``spicebot.strategy`` (adaptive, enhanced, enhanced_v2, baseline, estimator)."""
    import ast
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[2] / "src" / "spicebot" / "sim" / "opponents" / "opus"
    modules = sorted(root.glob("*.py"))
    assert modules
    for path in modules:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = (
                [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else []
            )
            for name in names:
                if name.startswith("spicebot.strategy"):
                    assert name == "spicebot.strategy.forecast", (path.name, name)


@each_class
@pytest.mark.parametrize("seed", SEEDS)
def test_whole_games_among_copies_are_legal_and_profitable(cls: type[BaseOpponent], seed: int) -> None:
    rng = random.Random(seed)
    teams, ticks = rng.randint(4, 6), rng.randint(40, 80)
    world = random_world(seed, teams=teams, ticks=ticks)
    agents = {team: make(cls, seed * 100 + i) for i, team in enumerate(world.balance)}
    result = play(world, agents, seed=seed)
    assert world.finished
    assert result.rejected_total == 0
    assert result.overspend == []
    assert sum(result.scores.values()) / teams > 100_000


@each_class
@pytest.mark.parametrize("seed", SEEDS)
def test_whole_games_mixed_with_development_opponents_are_legal(cls: type[BaseOpponent], seed: int) -> None:
    world = random_world(seed, teams=6, ticks=50 + 10 * (seed % 3))
    others = list(all_opponents(GROUPS).values())
    agents: dict[str, Agent] = {}
    for i, team in enumerate(world.balance):
        kind = cls if i % 2 == 0 else others[(seed + 5 * i) % len(others)]
        agents[team] = kind(random.Random(seed * 100 + i))
    result = play(world, agents, seed=seed)
    mine = [team for team, agent in agents.items() if isinstance(agent, cls)]
    assert all(not result.rejected[team] for team in mine)
    assert not [entry for entry in result.overspend if entry.split("@")[0] in mine]
    assert result.sold > 0


@each_class
def test_games_of_unannounced_length_are_legal(cls: type[BaseOpponent]) -> None:
    world = random_world(21, teams=4, ticks=47)  # contract limit 4: bots only learn "40 to 49 ticks"
    agents = {team: make(cls, i) for i, team in enumerate(world.balance)}
    result = play(world, agents, seed=21, reveal_game_length=False)
    assert result.rejected_total == 0
    assert result.overspend == []
    assert sum(result.scores.values()) / 4 > 100_000


@each_class
def test_same_seed_same_game(cls: type[BaseOpponent]) -> None:
    def scores() -> dict[str, int]:
        world = random_world(31, teams=4, ticks=40)
        return play(world, {team: make(cls, i) for i, team in enumerate(world.balance)}, seed=31).scores

    assert scores() == scores()


# ---------------------------------------------------------------- complete games: auction, then play


def field(teams: int, seed: int, first: Sequence[type[BaseOpponent]] = WRITTEN) -> dict[str, Agent]:
    kinds: list[type[BaseOpponent]] = list(first)[:teams]
    others = list(all_opponents(GROUPS).values())
    random.Random(seed).shuffle(others)
    while len(kinds) < teams:
        kinds.append(others[(len(kinds) - len(first)) % len(others)])
    return {f"T{i + 1:02d}": kind(random.Random(f"{seed}/{i}")) for i, kind in enumerate(kinds)}


def complete_game(
    seed: int,
    agents: Mapping[str, Agent],
    *,
    ticks: int,
    strategy: str = SEQUENTIAL,
    known: bool = True,
    reveal: bool = False,
    stores_per_player: float | None = None,
    randomized: bool = False,
    params: GameParams = P,
    rules: AuctionRules = FAST_RULES,
) -> GameResult:
    spec = MapSpec.from_organizers(len(agents))
    if randomized:
        spec = spec.randomized(random.Random(f"{seed}/spec"))
    if stores_per_player is not None:
        spec = dataclasses.replace(spec, stores_per_player=stores_per_player)
    game_map = generate_map(spec, random.Random(f"{seed}/map"))
    config = GameConfig(
        params,
        ticks,
        rules,
        auction_strategy=strategy,
        reveal_game_length=reveal,
        limits=Limits(256, 5000),
        beliefs=P,
        membership_known=known,
    )
    return run_game(game_map, agents, config, random.Random(f"{seed}/game"))


def opus_rows(result: GameResult) -> list:
    names = {cls.name for cls in OPPONENTS}
    rows = [row for row in result.teams.values() if row.agent in names]
    assert rows
    return rows


#: (teams, ticks, auction, membership known, length announced, stores per player)
CONDITIONS = {
    "sequential": (10, 60, SEQUENTIAL, True, False, None),
    "parallel": (10, 60, ZONE_PARALLEL, True, False, None),
    "blind": (10, 60, SEQUENTIAL, False, False, None),
    "blind-parallel": (10, 45, ZONE_PARALLEL, False, True, None),
    "announced": (9, 80, SEQUENTIAL, True, True, None),
    "no-delivery": (8, 12, SEQUENTIAL, True, True, None),  # contract limit 1: nothing can be delivered
    "two-tick-contracts": (8, 25, ZONE_PARALLEL, True, False, None),
    "long": (8, 420, SEQUENTIAL, True, False, None),
    "scarce": (10, 50, SEQUENTIAL, True, False, 1.0),
    "scarce-parallel": (10, 50, ZONE_PARALLEL, False, False, 1.0),
    "all-thirty": (30, 30, SEQUENTIAL, True, False, None),
}


@pytest.mark.parametrize("condition", CONDITIONS)
@pytest.mark.parametrize("seed", SEEDS[:2])
def test_complete_games_without_a_rejected_action_or_an_exception(condition: str, seed: int) -> None:
    teams, ticks, strategy, known, reveal, per_player = CONDITIONS[condition]
    agents = field(teams, seed)
    result = complete_game(
        seed, agents, ticks=ticks, strategy=strategy, known=known, reveal=reveal, stores_per_player=per_player
    )
    assert result.ticks == ticks
    for row in opus_rows(result):
        assert row.rejected_actions == 0, (row.agent, row.rejected_actions)
        assert row.agent_errors == 0, row.agent
        if per_player is None:
            assert row.stores >= 1, row.agent  # stores for everybody: nobody may end without one
        assert row.score > 0


@each_class
@pytest.mark.parametrize("seed", SEEDS[:2])
def test_complete_games_among_three_teams(cls: type[BaseOpponent], seed: int) -> None:
    agents = field(3, seed, first=(cls,))
    result = complete_game(seed, agents, ticks=40)
    row = result.teams["T01"]
    assert row.agent == cls.name
    assert (row.rejected_actions, row.agent_errors) == (0, 0)
    assert row.stores >= 1 and row.units_sold > 0


@pytest.mark.parametrize("seed", SEEDS)
def test_complete_games_on_maps_and_rules_far_from_the_defaults(seed: int) -> None:
    rng = random.Random(seed)
    wrong = dataclasses.replace(
        P,
        demand_per_customer=P.demand_per_customer * rng.uniform(0.6, 1.4),
        demand_elasticity_k=P.demand_elasticity_k * rng.uniform(0.6, 1.4),
        rating_delta_scale=P.rating_delta_scale * rng.uniform(0.6, 1.4),
        contract_cancel_penalty_percent=rng.choice((8, 20, 28)),
        max_contract_duration_fraction=P.max_contract_duration_fraction * rng.uniform(0.6, 1.4),
    )
    rules = dataclasses.replace(
        FAST_RULES,
        starting_balance=rng.choice((40_000, 150_000)),
        max_stores_per_team=rng.choice((1, 3)),
        bid_cooldown_ms=rng.choice((250, 1000)),
    )
    agents = field(rng.choice((5, 12)), seed)
    result = complete_game(
        seed,
        agents,
        ticks=rng.choice((35, 90)),
        strategy=rng.choice((SEQUENTIAL, ZONE_PARALLEL)),
        known=bool(seed % 2),
        randomized=True,
        params=wrong,  # the bots are told the defaults: the true rules differ by up to 40%
        rules=rules,
    )
    for row in opus_rows(result):
        assert (row.rejected_actions, row.agent_errors) == (0, 0), row.agent


def test_a_complete_game_is_reproducible_and_decisions_are_quick() -> None:
    def once() -> GameResult:
        return complete_game(7, field(12, 7), ticks=60, strategy=ZONE_PARALLEL, known=False)

    first, second = once(), once()
    assert {t: r.score for t, r in first.teams.items()} == {t: r.score for t, r in second.teams.items()}
    for row in opus_rows(first):
        assert row.decisions == 60
        typical = (row.decision_ms_total - row.decision_ms_max) / (row.decisions - 1)
        assert typical < 10.0, row.agent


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
    unsold = open_world()
    blind = dataclasses.replace(
        auction_obs(unsold, "T0"), max_contract_duration=None, playing_ticks=None, playing_ticks_exact=False
    )
    for final in (False, True):
        amount = make(cls).auction_bid(blind, round_for(unsold, 1), final=final)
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
    again = list(agent.actions(dataclasses.replace(partial, tick=partial.tick + 1)))
    assert not [a for a in again if isinstance(a, SetPrice) and a.store_id == 1]


@each_class
def test_unknown_zone_membership_closes_shelves_and_orders_nothing(cls: type[BaseOpponent]) -> None:
    world = duo()
    obs = observe(world, "A", auction=RULES)
    blind = dataclasses.replace(
        obs, stores={k: dataclasses.replace(v, zone_ids=None) for k, v in obs.stores.items()}
    )
    actions = list(make(cls).actions(blind))
    assert not [a for a in actions if isinstance(a, SubmitContract | CancelContract)]
    assert {a.store_id for a in actions if isinstance(a, SetPrice)} == {1, 3}
    nameless = RoundInfo(7, "?", None, None, (), 0, None, 1_800_000_000_000)
    unsold = open_world()
    hidden = auction_obs(unsold, "T0")
    hidden = dataclasses.replace(
        hidden,
        stores={k: dataclasses.replace(v, zone_ids=None, capacity=None) for k, v in hidden.stores.items()},
        zones={k: dataclasses.replace(v, store_ids=(), complete=False) for k, v in hidden.zones.items()},
        standings=(),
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
    finished = dataclasses.replace(observe(world, "A", auction=RULES), phase="FINISHED")
    assert list(agent.actions(finished)) == []


@each_class
def test_too_short_a_game_for_any_delivery_produces_no_orders(cls: type[BaseOpponent]) -> None:
    world = duo(ticks=10)  # contract limit 1: nothing could ever be delivered
    assert world.max_duration == 1
    run(world, {"A": make(cls)}, 10)
    assert not world.contracts and world.balance["A"] == 100_000


@each_class
def test_no_order_is_placed_that_could_not_arrive_before_the_end(cls: type[BaseOpponent]) -> None:
    world = duo(ticks=40)
    agents: dict[str, Agent] = {"A": make(cls), "B": Shopkeeper(40), "C": Shopkeeper(40)}
    late: list[SubmitContract] = []

    def watch(team: str, obs: Observation, actions: list[Action]) -> None:
        if team != "A":
            return
        if obs.tick >= 39:
            late.extend(a for a in actions if isinstance(a, SubmitContract))
        for a in actions:
            if isinstance(a, SubmitContract):
                assert 2 <= a.duration <= world.max_duration
                assert obs.tick + a.duration <= 40  # never paid for ticks after the end
                assert a.price >= world.suppliers[a.supplier_id].price
                assert a.qty <= world.suppliers[a.supplier_id].capacity

    run(world, agents, 40, watch=watch)
    assert world.finished and not late


@each_class
def test_no_store_and_no_suppliers_are_handled_quietly(cls: type[BaseOpponent]) -> None:
    world = duo()
    for store in world.stores.values():
        if store.owner == "A":
            store.owner = None
    assert list(make(cls).actions(observe(world, "A", auction=RULES))) == []
    bare = duo()
    obs = dataclasses.replace(observe(bare, "A", auction=RULES), suppliers={})
    actions = list(make(cls).actions(obs))
    assert all(isinstance(a, SetPrice) and a.price >= 1 for a in actions)
    unsold = dataclasses.replace(auction_obs(open_world(), "T0"), suppliers={})
    for final in (False, True):
        amount = make(cls).auction_bid(unsold, round_for(open_world(), 1), final=final)
        assert amount is None or 0 < amount <= unsold.balance


@each_class
def test_bids_are_legal_and_never_above_what_the_richest_rival_could_pay(cls: type[BaseOpponent]) -> None:
    world = open_world(seed=9, teams=5)
    for team in world.balance:
        if team != "T0":
            world.balance[team] = 30_000
    obs = auction_obs(world, "T0", open_rounds=(round_for(world, 1, high_bid=500, leader="T1"),))
    for final in (False, True):
        amount = make(cls).auction_bid(obs, obs.open_rounds[0], final=final)
        if amount is not None:
            assert 500 < amount <= min(obs.balance, 30_001)
    leading = auction_obs(world, "T0", open_rounds=(round_for(world, 1, high_bid=500, leader="T0"),))
    assert make(cls).auction_bid(leading, leading.open_rounds[0], final=True) is None
    no_rules = dataclasses.replace(obs, auction=None)
    assert make(cls).auction_bid(no_rules, obs.open_rounds[0], final=True) is None


@each_class
def test_customers_are_served_and_little_is_wasted_against_steady_rivals(cls: type[BaseOpponent]) -> None:
    world = duo(ticks=80)
    agents: dict[str, Agent] = {"A": make(cls), "B": Shopkeeper(42), "C": Shopkeeper(42)}
    reports = run(world, agents, 80)
    sold = sum(r.stores[s].sold for r in reports for s in (1, 3) if s in r.stores)
    willing = sum(r.stores[s].willing for r in reports for s in (1, 3) if s in r.stores)
    wasted = sum(r.stores[s].wasted for r in reports for s in (1, 3) if s in r.stores)
    assert willing > 0 and sold >= 0.9 * willing
    assert wasted <= 0.02 * sold
    assert world.score("A") > 100_000


# ---------------------------------------------------------------- the shared kit


def test_horizon_from_announcement_limit_or_prior() -> None:
    world = duo(ticks=300)
    exact = observe(world, "A", auction=RULES, reveal_game_length=True)
    h = Horizon.of(exact, 500)
    assert (h.low, h.high, h.known) == (300, 300, True) and h.remaining(0) == 300
    bound = observe(world, "A", auction=RULES, reveal_game_length=False)
    h = Horizon.of(bound, 500)
    assert h.known and h.low == 300 and h.high == 309 and h.remaining(100) == pytest.approx(204.5)
    nothing = auction_obs(open_world(), "T0")
    h = Horizon.of(nothing, 500)
    assert not h.known and h.remaining(0) == 500


def test_cost_per_delivery_rewards_long_contracts_and_the_early_cancel() -> None:
    assert cost_per_delivery(2, 20, cancel_early=True) == 2.0  # too short to cancel early
    assert cost_per_delivery(30, 20, cancel_early=False) == pytest.approx(30 / 29)
    assert cost_per_delivery(30, 20, cancel_early=True) == pytest.approx(28.4 / 28)
    assert cost_per_delivery(30, 20, cancel_early=True) < cost_per_delivery(30, 20, cancel_early=False)
    assert cost_per_delivery(5, 20, cancel_early=True) > cost_per_delivery(30, 20, cancel_early=True)


def test_arrivals_follow_the_delivery_window_of_active_contracts() -> None:
    world = duo()
    obs = observe(world, "A", auction=RULES)
    contracts = (
        ContractInfo(1, 1, 1, 10, 18, 5, 3, 7, "ACTIVE"),  # delivers on ticks 4..7
        ContractInfo(2, 1, 1, 4, 18, 5, None, 9, "QUEUED"),  # not active: counted nowhere
    )
    obs = dataclasses.replace(obs, tick=5, contracts=contracts)
    assert [arriving(obs, 1, k) for k in (1, 2, 3)] == [10, 10, 0]
    assert arriving(obs, 1, 1, skip={1}) == 0


def test_sell_out_price_is_the_lowest_price_that_the_shelf_can_serve() -> None:
    obs = observe(duo(), "A", auction=RULES)
    rows = zone_rows(obs, 1)
    assert rows is not None
    price = sell_out_price(rows, 100, obs)
    assert willing_units(rows, price, obs) <= 100 < willing_units(rows, price - 1, obs)


def test_rival_cash_ceiling_counts_only_rivals_with_a_free_slot() -> None:
    world = open_world(teams=4)
    world.balance.update({"T1": 70_000, "T2": 50_000, "T3": 20_000})
    world.stores[1].owner, world.stores[2].owner = "T1", "T1"  # T1 is full
    assert rival_cash_ceiling(auction_obs(world, "T0")) == 50_000


def test_sales_watch_reconstructs_sales_and_the_zone_average_exactly() -> None:
    """Our store 1 shares North with B (price 44); store 3 shares South with C (price 38). From our
    own books and the public ratings alone, every tick's sales, willing demand, rating change from
    price and the zone's sales-weighted average price are recovered as the server computed them."""
    world = duo(ticks=60)  # contract limit 6
    watcher = SalesWatch()
    prices = {1: 40, 3: 46}
    checked = 0

    class Probe:
        name = "probe"

        def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
            return None

        def actions(self, obs: Observation) -> Sequence[Action]:
            nonlocal checked
            readings = watcher.read(obs)
            if reports:
                report = reports[-1]
                for sid, reading in readings.items():
                    truth = report.stores[sid]
                    assert (reading.sold, reading.willing) == (truth.sold, truth.willing)
                    assert reading.fulfillment_delta == pytest.approx(truth.fulfillment_delta)
                    assert reading.price_delta == pytest.approx(truth.price_delta, abs=1e-9)
                    zone = 1 if sid == 1 else 2
                    if truth.sold and zone in reading.zone_average:
                        rival = 2 if sid == 1 else 4
                        other = report.stores[rival]
                        units = truth.sold + other.sold
                        avg = (prices[sid] * truth.sold + world.stores[rival].price * other.sold) / units
                        assert reading.zone_average[zone] == pytest.approx(avg, rel=1e-9)
                        checked += 1
            out: list[Action] = []
            for sid in (1, 3):
                if obs.own[sid].price != prices[sid]:
                    out.append(SetPrice(sid, prices[sid]))
            if obs.tick % 5 == 0:
                for sid in (1, 3):
                    out.append(SubmitContract(2, sid, 60, 20, 6))
            coming = {sid: arriving(obs, sid, 1) for sid in (1, 3)}
            watcher.remember(obs, prices, coming)
            return out

    reports: list[TickReport] = []
    agents: dict[str, Agent] = {"A": Probe(), "B": Shopkeeper(44), "C": Shopkeeper(38)}
    for _ in range(40):
        for team, agent in agents.items():
            obs = observe(world, team, auction=RULES)
            assert apply(world, team, list(agent.actions(obs))) == []
        reports.append(world.step())
    assert checked >= 40


# ---------------------------------------------------------------- opus-apex


def test_apex_bids_only_at_the_final_call_in_a_sequential_auction() -> None:
    world = open_world(seed=3, teams=5)
    rnd = round_for(world, 2)
    obs = auction_obs(world, "T0", open_rounds=(rnd,))
    apex = OpusApex(random.Random(0))
    assert apex.auction_bid(obs, rnd, final=False) is None
    amount = apex.auction_bid(obs, rnd, final=True)
    assert amount is not None and 0 < amount <= obs.balance


def test_apex_learns_what_stores_sell_for_per_customer_and_bids_near_it() -> None:
    world = open_world(seed=3, teams=6)
    apex = OpusApex(random.Random(0))
    ids = sorted(world.stores)
    closed: list[tuple[int, int]] = []
    for sid in ids[:5]:  # these rounds ran: apex saw each store, then its closing price
        obs = auction_obs(world, "T0", closed=closed, open_rounds=(round_for(world, sid),))
        apex.auction_bid(obs, obs.open_rounds[0], final=False)
        closed.append((sid, 2_000))
    target = ids[6]
    obs = auction_obs(world, "T0", closed=closed, open_rounds=(round_for(world, target),))
    assert apex.auction_bid(obs, obs.open_rounds[0], final=False) is None  # learns the closed rounds
    predicted = apex._predicted_price(apex._customers(obs, target, ()))
    assert predicted is not None
    amount = apex.auction_bid(obs, obs.open_rounds[0], final=True)
    if amount is not None:  # it may also find the store not worth it
        assert amount == pytest.approx(predicted, abs=2)


def test_apex_places_a_backup_bid_where_the_leader_cannot_take_every_round_it_leads() -> None:
    world = open_world(seed=4, teams=5)
    ids = sorted(world.stores)
    world.stores[ids[-1]].owner = "T1"  # T1 holds one store: one slot left, yet it leads two rounds
    a = round_for(world, ids[0], high_bid=3_000, leader="T1", round_id=1)
    b = round_for(world, ids[1], high_bid=2_500, leader="T1", round_id=2)
    obs = auction_obs(world, "T0", closed=((ids[-1], 1_000),), open_rounds=(a, b))
    apex = OpusApex(random.Random(0))
    bids = {r.round_id: apex.auction_bid(obs, r, final=False) for r in (a, b)}
    placed = [rid for rid, amount in bids.items() if amount is not None]
    assert len(placed) == 1  # the other round is the one it snipes at the final call
    rid = placed[0]
    high = (a if rid == 1 else b).high_bid
    assert high < bids[rid] <= high * 1.05 + 1
    # Nobody leads more rounds than it can take: no backup bid anywhere.
    calm = auction_obs(
        world, "T0", closed=((ids[-1], 1_000),), open_rounds=(a, dataclasses.replace(b, leader="T2"))
    )
    quiet = OpusApex(random.Random(0))
    assert [quiet.auction_bid(calm, r, final=False) for r in calm.open_rounds] == [None, None]


def test_apex_prices_under_the_zone_average_while_climbing_and_near_it_at_the_top() -> None:
    world = duo(ticks=200)
    apex = OpusApex(random.Random(0))
    seen: dict[int, list[int]] = {1: [], 3: []}

    def watch(team: str, obs: Observation, actions: list[Action]) -> None:
        if team == "A":
            for a in actions:
                if isinstance(a, SetPrice) and a.price < 100:
                    seen[a.store_id].append(a.price)

    run(world, {"A": apex, "B": Shopkeeper(44), "C": Shopkeeper(44)}, 120, watch=watch)
    assert 44 in apex._zone_avg.values() or any(abs(v - 44) < 6 for v in apex._zone_avg.values())
    assert seen[1] and min(seen[1]) < 44  # it undercut the rival to climb
    assert world.stores[1].rating > world.stores[2].rating


# ---------------------------------------------------------------- opus-panther

from spicebot.sim.opponents.opus.panther import OpusPanther, _Curve  # noqa: E402


def panther() -> OpusPanther:
    return OpusPanther(random.Random(0))


def test_panther_slot_value_matches_the_random_order_formulas() -> None:
    bot = panther()
    bot.future_haircut = 1.0
    # One store: worth its chance times its surplus; ending empty-handed costs the penalty.
    assert bot._slot_value([(0.5, 1000.0)], 1, 0.0) == pytest.approx(500.0)
    assert bot._slot_value([(0.5, 1000.0)], 1, 200.0) == pytest.approx(500.0 - 100.0)
    # Two stores, one slot: each is reached free with the chance the other (if earlier) was lost.
    c1, s1, c2, s2 = 0.6, 1000.0, 0.5, 800.0
    one = c1 * s1 * (1 - c2 / 2) + c2 * s2 * (1 - c1 / 2)
    assert bot._slot_value([(c1, s1), (c2, s2)], 1, 0.0) == pytest.approx(one, rel=1e-6)
    # Two slots: both are always reachable.
    assert bot._slot_value([(c1, s1), (c2, s2)], 2, 0.0) == pytest.approx(c1 * s1 + c2 * s2, rel=1e-6)
    # Trying a poor store is optional: it never lowers the value.
    assert bot._slot_value([(c1, s1), (0.9, 1.0)], 1, 0.0) >= bot._slot_value([(c1, s1)], 1, 0.0) - 1e-9
    assert bot._slot_value([], 1, 300.0) == pytest.approx(-300.0)


def test_panther_price_curve_and_win_chance() -> None:
    curve = _Curve([(0.1, 1.0), (0.2, 1.0), (0.4, 2.0)])
    assert curve.below(0.1) == 0.0 and curve.below(0.15) == pytest.approx(0.25)
    assert curve.below(1.0) == pytest.approx(1.0)
    win = OpusPanther._win_chance
    assert win(curve, 50_000, 100_000, 0.0, 30_000) == 1.0  # above what any rival could pay
    assert win(curve, 10_000, 100_000, 12_000.0, 0) == 0.0  # not above the visible bid
    assert win(curve, 30_000, 100_000, 0.0, 0) == pytest.approx(0.5)
    # A rival already at 15,000 rules out the cheaper outcomes.
    assert win(curve, 30_000, 100_000, 15_000.0, 0) == pytest.approx((0.5 - 0.25) / 0.75)


def test_panther_odds_share_the_open_slots_and_never_exceed_certainty() -> None:
    world = open_world(seed=6, teams=5)
    obs = auction_obs(world, "T0")
    odds = panther()._odds(obs)
    slots = 5 * RULES.max_stores_per_team
    assert all(0.0 <= p <= 1.0 for p in odds.values())
    assert sum(odds.values()) == pytest.approx(min(slots, len(odds)))


def test_panther_bids_only_at_the_final_call_alone_and_respects_the_rules() -> None:
    world = open_world(seed=3, teams=5)
    rnd = round_for(world, 2)
    obs = auction_obs(world, "T0", open_rounds=(rnd,))
    bot = panther()
    assert bot.auction_bid(obs, rnd, final=False) is None
    amount = bot.auction_bid(obs, rnd, final=True)
    assert amount is None or 0 < amount <= obs.balance


def test_panther_keeps_a_thin_shelf_shut_rather_than_sell_it_dear_against_its_rating() -> None:
    """A handful of units sold far above the zone's price would cost more rating than they earn:
    the shelf stays shut (nobody willing to buy) until there is enough to sell properly."""
    world = duo(ticks=400)
    obs = observe(world, "A", auction=RULES)
    bot = panther()
    rows = zone_rows(obs, 1)
    assert rows is not None
    price = bot._choose_price(obs, 1, rows, 5, 19.0, 380.0)
    assert willing_units(rows, price, obs) == 0
    stocked = bot._choose_price(obs, 1, rows, 400, 19.0, 380.0)
    assert 0 < willing_units(rows, stocked, obs) <= 400


def test_panther_sells_units_that_would_overflow_the_shelf_cheaper() -> None:
    world = duo(ticks=400)
    obs = observe(world, "A", auction=RULES)
    bot = panther()
    rows = zone_rows(obs, 1)
    assert rows is not None
    normal = bot._choose_price(obs, 1, rows, 400, 19.0, 380.0)
    flooding = bot._choose_price(obs, 1, rows, 400, 19.0, 380.0, free_units=150)
    assert flooding <= normal


def test_panther_raises_its_offer_where_its_orders_had_to_queue() -> None:
    world = duo()
    obs = observe(world, "A", auction=RULES)
    bot = panther()
    waited = ContractInfo(9, 1, 1, 50, 18, 6, None, obs.tick + 4, "QUEUED")  # signed two ticks ago
    later = dataclasses.replace(obs, tick=obs.tick + 2, contracts=(waited,))
    bot._learn_queues(later)
    assert bot._offer(later.suppliers[1]) == later.suppliers[1].price + 1
    for i in range(3 * bot.calm_runs):  # orders served at once bring it back down
        quick = ContractInfo(100 + i, 1, 1, 5, 19, 6, later.tick + 1, later.tick + 6, "ACTIVE")
        bot._learn_queues(dataclasses.replace(later, contracts=(quick,)))
    assert bot._offer(later.suppliers[1]) == later.suppliers[1].price


# ---------------------------------------------------------------- opus-geno

from spicebot.sim.opponents.opus.geno import OpusGeno, _PriceLine  # noqa: E402


def geno() -> OpusGeno:
    return OpusGeno(random.Random(0))


def test_geno_counts_rival_owners_exactly() -> None:
    dist = OpusGeno._rival_count([0.5, 0.5], sure=1)
    assert dist == pytest.approx([0.0, 0.25, 0.5, 0.25])
    assert sum(OpusGeno._rival_count([0.3, 0.9, 0.1], sure=2)) == pytest.approx(1.0)


def test_geno_price_line_recovers_a_noiseless_relation() -> None:
    line = _PriceLine()
    for c, q in ((50, 0.2), (120, 0.6), (200, 0.4), (80, 0.9), (150, 0.1)):
        line.points.append((c, q, 1_000 + 150 * c + 20_000 * q))
    (a, b, c), spread = line.fit([], decay=1.0)
    assert (a, b, c) == pytest.approx((1_000, 150, 20_000), rel=1e-6)
    assert spread == pytest.approx(0.0, abs=1e-6)


def test_geno_values_a_zone_held_alone_above_a_shared_one() -> None:
    world = open_world(seed=8, teams=4)
    obs = auction_obs(world, "T0")
    bot = geno()
    zone = max(obs.zones.values(), key=lambda z: len(z.store_ids))
    first, *others = zone.store_ids
    world.stores[first].owner = "T0"
    # Every other store of the zone was auctioned and left unsold.
    alone = auction_obs(world, "T0", closed=[(sid, 0) for sid in others])
    mean, var = bot._zone_outlook(alone, zone.id, frozenset({first}), bot._odds(alone))
    assert mean == pytest.approx(zone.population) and var == pytest.approx(0.0)
    world.stores[others[0]].owner = "T1"
    shared = auction_obs(world, "T0", closed=[(sid, 0) for sid in others])
    mean2, _ = bot._zone_outlook(shared, zone.id, frozenset({first}), bot._odds(shared))
    assert mean2 < mean


def test_geno_bids_only_at_the_final_call_unless_pushing_and_respects_the_rules() -> None:
    world = open_world(seed=3, teams=5)
    rnd = round_for(world, 2)
    obs = auction_obs(world, "T0", open_rounds=(rnd,))
    bot = geno()
    plans = bot._evaluate(obs)
    early = bot.auction_bid(obs, rnd, final=False)
    if early is not None:  # a push: only on a store outside the plan, never above the fair-deal price
        assert not plans[rnd.round_id][2] and early <= plans[rnd.round_id][3]
    amount = geno().auction_bid(obs, rnd, final=True)
    assert amount is None or 0 < amount <= obs.balance


def test_geno_secures_a_first_store_while_a_few_stores_per_storeless_team_remain() -> None:
    world = open_world(seed=4, teams=4)
    ids = sorted(world.stores)
    for team, sid in zip(("T1", "T2", "T3"), ids, strict=False):  # every rival already holds a store
        world.stores[sid].owner = team
    bot = geno()
    held = [(sid, 1_000) for sid in ids[:3]]
    left = len(ids) - 3
    threshold = bot.danger_ratio * (0 + 1)  # nobody but us is without a store
    assert left > threshold
    assert not bot._danger(auction_obs(world, "T0", closed=held))
    late = held + [(sid, 0) for sid in ids[3 : 3 + left - int(threshold)]]
    assert bot._danger(auction_obs(world, "T0", closed=late))


def test_geno_invests_more_in_zones_shared_with_a_leader_ahead_of_it() -> None:
    world = duo(ticks=400)
    bot = geno()
    obs = observe(world, "A", auction=RULES)
    books = {1: (zone_rows(obs, 1), 400, 19.0, 0)}
    calm = bot._prices(obs, books, 380.0)[1]
    leading = dataclasses.replace(
        obs,
        standings=tuple(
            dataclasses.replace(s, score=10_000_000 if s.team == "B" else s.score) for s in obs.standings
        ),
    )
    robbed = geno()._prices(leading, books, 380.0)[1]
    assert robbed <= calm
