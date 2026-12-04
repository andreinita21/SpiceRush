"""The "bidders" group of simulated opponents: legality in whole games, auction rules, and the
one behaviour that sets each of them apart."""

from __future__ import annotations

import dataclasses
import inspect
import itertools
import math
import random
import time
from collections.abc import Mapping, Sequence

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from conftest import fixture_json, make_settings
from sim_harness import (
    DEFAULT_PARAMS,
    DEFAULT_RULES,
    PlayResult,
    auction_observation,
    play,
    random_world,
    round_for,
)
from spicebot.api.contract import PHASE_AUCTION
from spicebot.core.model import (
    Action,
    Agent,
    AuctionRules,
    CancelContract,
    Observation,
    RoundInfo,
    SetPrice,
    SubmitContract,
)
from spicebot.rules.engine import Limits, Store, Supplier, World, Zone
from spicebot.rules.formulas import reservation_price
from spicebot.sim.adapter import apply, observe
from spicebot.sim.opponents import bidders
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.sim.opponents.bidders import (
    OPPONENTS,
    EarlyDominator,
    IncrementalBidder,
    JumpBidder,
    LatePatient,
    Opportunist,
    ReferenceFixed,
    ReferenceNaive,
)
from spicebot.strategy.baseline import BaselineAgent, BaselineConfig
from spicebot.strategy.forecast import best_price, total_willing, zone_pools

CFG = BaselineConfig.from_strategy(make_settings(profile="simulation").strategy)
START = DEFAULT_RULES.starting_balance
#: (seed, teams, ticks) of the random worlds every opponent plays whole games on.
WORLDS = [(11, 4, 40), (12, 5, 60), (13, 6, 80)]
#: Opponents that must never send anything the server refuses.
LEGAL = [cls for cls in OPPONENTS if cls is not ReferenceNaive]
#: Opponents that size supply from demand and should turn free stores into profit.
TRADERS = [JumpBidder, IncrementalBidder, EarlyDominator, LatePatient, Opportunist]


def make(cls: type[BaseOpponent], seed: int = 0, **options: object) -> BaseOpponent:
    return cls(random.Random(seed), **options)


def split(actions: Sequence[Action]) -> tuple[list[CancelContract], list[SetPrice], list[SubmitContract]]:
    return (
        [a for a in actions if isinstance(a, CancelContract)],
        [a for a in actions if isinstance(a, SetPrice)],
        [a for a in actions if isinstance(a, SubmitContract)],
    )


def town(
    *,
    ticks: int = 60,
    balance: int = START,
    owners: Mapping[int, str] | None = None,
    teams: Sequence[str] = ("A", "B", "C"),
) -> World:
    """A small hand-made map: nine stores in three zones, and the supplier with the lowest id is
    not the cheapest one."""
    owners = owners or {}
    capacities = (300, 350, 250, 200, 220, 240, 260, 280, 320)
    return World(
        DEFAULT_PARAMS,
        playing_ticks=ticks,
        zones=[
            Zone(1, "North", 400, (1, 2, 3)),
            Zone(2, "South", 300, (3, 4, 5, 6)),
            Zone(3, "East", 200, (7, 8, 9)),
        ],
        stores=[
            Store(i + 1, f"S{i + 1}", cap, owners.get(i + 1), DEFAULT_PARAMS.initial_rating)
            for i, cap in enumerate(capacities)
        ],
        suppliers=[Supplier(1, "dear", 24, 900), Supplier(2, "cheap", 18, 400), Supplier(3, "mid", 20, 600)],
        balances=dict.fromkeys(teams, balance),
    )


def bidding(
    world: World,
    team: str,
    store_id: int,
    *,
    high: int = 0,
    leader: str | None = None,
    closed: int = 0,
    closing: Sequence[int] = (),
    rules: AuctionRules = DEFAULT_RULES,
    round_id: int | None = None,
) -> tuple[Observation, RoundInfo]:
    """What ``team`` sees while ``store_id`` is on offer after ``closed`` rounds have closed."""
    rnd = round_for(
        world, store_id, high_bid=high, leader=leader, round_id=closed + 1 if round_id is None else round_id
    )
    done = tuple(sid for sid in sorted(world.stores) if sid != store_id)[:closed]
    obs = auction_observation(
        world,
        team,
        rules=rules,
        rounds_closed=closed,
        auctioned=done,
        closing_bids=tuple(closing),
        open_rounds=(rnd,),
    )
    return obs, rnd


def spendable(obs: Observation, stores: int, reserve_ticks: float) -> int:
    """Cash left after ``reserve_ticks`` of an average store's purchases are set aside per store."""
    assert obs.auction is not None
    ownable = min(len(obs.stores), obs.team_count * obs.auction.max_stores_per_team)
    population = sum(z.population for z in obs.zones.values())
    k = obs.params.demand_elasticity_k
    units = population / ownable * obs.params.demand_per_customer * (k - 1) / (2 * k)
    return obs.balance - math.ceil(reserve_ticks * units * obs.wholesale_mean * stores)


# ---------------------------------------------------------------- the group as a whole


def test_the_group_is_seven_distinct_opponents_with_the_agreed_names() -> None:
    assert isinstance(OPPONENTS, tuple) and len(set(OPPONENTS)) == 7
    assert [cls.name for cls in OPPONENTS] == [
        "reference_naive",
        "reference_fixed",
        "jump_bidder",
        "incremental_bidder",
        "early_dominator",
        "late_patient",
        "opportunist",
    ]
    for cls in OPPONENTS:
        assert issubclass(cls, BaseOpponent)
        assert cls.description and "\n" not in cls.description
        positional = [
            p
            for p in list(inspect.signature(cls.__init__).parameters.values())[1:]
            if p.kind is not inspect.Parameter.KEYWORD_ONLY
        ]
        assert [p.name for p in positional] == ["rng"], "everything after rng is a keyword option"
        assert all(
            p.default is not inspect.Parameter.empty
            for p in inspect.signature(cls.__init__).parameters.values()
            if p.kind is inspect.Parameter.KEYWORD_ONLY
        )


# ---------------------------------------------------------------- whole games


def play_field(
    cls: type[BaseOpponent], seed: int, teams: int, ticks: int, *, mixed: bool, reveal: bool = True
) -> tuple[World, dict[str, Agent], PlayResult]:
    world = random_world(seed, teams=teams, ticks=ticks)
    agents: dict[str, Agent] = {}
    for i, team in enumerate(world.balance):
        agents[team] = BaselineAgent(CFG) if mixed and i % 2 else make(cls, seed * 100 + i)
    result = play(world, agents, seed=seed, reveal_game_length=reveal)
    assert world.finished
    return world, agents, result


@pytest.mark.parametrize("mixed", [False, True], ids=["mirror", "with-baseline"])
@pytest.mark.parametrize(("seed", "teams", "ticks"), WORLDS)
@pytest.mark.parametrize("cls", LEGAL, ids=lambda c: c.name)
def test_whole_games_contain_only_legal_affordable_actions(
    cls: type[BaseOpponent], seed: int, teams: int, ticks: int, mixed: bool
) -> None:
    world, agents, result = play_field(cls, seed, teams, ticks, mixed=mixed)
    assert result.rejected_total == 0, result.rejected
    assert result.overspend == []
    for team, agent in agents.items():
        if isinstance(agent, cls):
            assert world.revenue[team] > 0, f"{team} never sold anything"


@pytest.mark.parametrize("cls", LEGAL, ids=lambda c: c.name)
def test_games_of_unannounced_length_stay_legal(cls: type[BaseOpponent]) -> None:
    for mixed in (False, True):
        _, _, result = play_field(cls, 21, 5, 53, mixed=mixed, reveal=False)
        assert result.rejected_total == 0 and result.overspend == []


@pytest.mark.parametrize(("seed", "teams", "ticks"), WORLDS)
@pytest.mark.parametrize("cls", TRADERS, ids=lambda c: c.name)
def test_demand_driven_opponents_turn_free_stores_into_profit(
    cls: type[BaseOpponent], seed: int, teams: int, ticks: int
) -> None:
    _, _, result = play_field(cls, seed, teams, ticks, mixed=False)
    assert all(score > START for score in result.scores.values()), result.scores
    assert result.wasted <= 0.02 * result.sold


@given(st.integers(0, 10_000), st.integers(8, 70), st.sampled_from((0, 50, 2_000, 30_000, 200_000)))
@settings(max_examples=40, deadline=None)
def test_only_legal_affordable_actions_on_odd_random_maps(seed: int, ticks: int, balance: int) -> None:
    # Maps unlike the organizers': one to four zones over arbitrary stores, stores nobody owns,
    # suppliers from tiny to huge and from 1 credit to 400, games too short for any delivery, teams
    # that start with nothing, and the server's contract budget switched on.
    rng = random.Random(seed)
    n_stores = rng.randint(2, 8)
    teams = [f"T{i}" for i in range(rng.randint(1, 4))]
    world = World(
        DEFAULT_PARAMS,
        playing_ticks=ticks,
        zones=[
            Zone(
                z + 1,
                f"Z{z + 1}",
                rng.randint(10, 900),
                tuple(sorted(rng.sample(range(1, n_stores + 1), rng.randint(1, n_stores)))),
            )
            for z in range(rng.randint(1, 4))
        ],
        stores=[
            Store(i + 1, f"S{i + 1}", rng.randint(20, 500), rng.choice([*teams, None]), 3.0)
            for i in range(n_stores)
        ],
        suppliers=[
            Supplier(i + 1, f"U{i + 1}", rng.randint(1, 400), rng.randint(5, 800))
            for i in range(rng.randint(1, 5))
        ],
        balances=dict.fromkeys(teams, balance),
        limits=Limits(256, 5_000),
    )
    agents = {team: make(rng.choice(LEGAL), seed + i) for i, team in enumerate(teams)}
    while not world.finished:
        for team, agent in agents.items():
            obs = observe(world, team, auction=DEFAULT_RULES, reveal_game_length=bool(seed % 2))
            actions = list(agent.actions(obs))
            assert sum(a.cost for a in actions if isinstance(a, SubmitContract)) <= obs.balance
            assert apply(world, team, actions) == [], (agent.name, world.tick)
        world.step()


@pytest.mark.parametrize("cls", OPPONENTS, ids=lambda c: c.name)
def test_same_seed_same_game(cls: type[BaseOpponent]) -> None:
    first = play_field(cls, 12, 5, 40, mixed=True)[2].scores
    second = play_field(cls, 12, 5, 40, mixed=True)[2].scores
    assert first == second


@pytest.mark.parametrize("cls", OPPONENTS, ids=lambda c: c.name)
def test_decisions_are_fast(cls: type[BaseOpponent]) -> None:
    world = random_world(5, teams=6, ticks=30)
    agents = {team: make(cls, i) for i, team in enumerate(world.balance)}
    spent, calls = 0.0, 0
    while not world.finished:
        for team, agent in agents.items():
            obs = observe(world, team, auction=DEFAULT_RULES)
            started = time.perf_counter()
            actions = agent.actions(obs)
            spent += time.perf_counter() - started
            calls += 1
            apply(world, team, actions)
        world.step()
    # Typically around 0.1 ms; the bound is loose so that a busy machine does not fail the test.
    assert spent / calls < 0.005


# ---------------------------------------------------------------- missing information


def blind(obs: Observation) -> Observation:
    """The same observation with every store's zone membership unknown."""
    return dataclasses.replace(
        obs, stores={k: dataclasses.replace(v, zone_ids=None) for k, v in obs.stores.items()}
    )


@pytest.mark.parametrize("cls", OPPONENTS, ids=lambda c: c.name)
def test_missing_information_never_raises_and_never_produces_illegal_actions(cls: type[BaseOpponent]) -> None:
    def variants(obs: Observation) -> list[Observation]:
        some_store = min(obs.own)
        return [
            obs,
            dataclasses.replace(obs, auction=None),
            dataclasses.replace(obs, max_contract_duration=None),
            dataclasses.replace(obs, playing_ticks=None, playing_ticks_exact=False),
            dataclasses.replace(obs, own={k: v for k, v in obs.own.items() if k != some_store}),
            blind(obs),
            dataclasses.replace(obs, suppliers={}),
        ]

    for index in range(7):
        world = random_world(31, teams=4, ticks=40)
        agent = make(cls, 1)
        while not world.finished:
            obs = variants(observe(world, "T0", auction=DEFAULT_RULES))[index]
            actions = list(agent.actions(obs))
            refused = apply(world, "T0", actions)
            if cls is not ReferenceNaive:
                assert refused == [], (index, world.tick, refused)
            world.step()
    # Nothing is owned, and nothing is known about the auction: still no exception, and no bid.
    empty = random_world(31, teams=4, ticks=40, owned=False)
    obs, rnd = bidding(empty, "T0", 1)
    agent = make(cls, 1)
    assert list(agent.actions(obs)) == []
    assert agent.auction_bid(dataclasses.replace(obs, auction=None), rnd, final=False) is None
    assert agent.auction_bid(dataclasses.replace(obs, auction=None), rnd, final=True) is None
    nameless = dataclasses.replace(rnd, zone_names=(), store_id=None)
    for final in (False, True):
        amount = agent.auction_bid(blind(obs), nameless, final=final)
        assert amount is None or 0 < amount <= obs.balance


@pytest.mark.parametrize("cls", TRADERS, ids=lambda c: c.name)
def test_unknown_zones_mean_closed_shelves_and_no_orders(cls: type[BaseOpponent]) -> None:
    world = town(owners={1: "A", 7: "A"})
    obs = blind(observe(world, "A", auction=DEFAULT_RULES))
    cancels, prices, orders = split(list(make(cls).actions(obs)))
    assert not orders and not cancels
    assert {p.store_id for p in prices} == {1, 7}
    assert all(p.price > reservation_price(3.0, world.wholesale_mean) for p in prices)


# ---------------------------------------------------------------- auction rules, every opponent


@pytest.mark.parametrize("cls", OPPONENTS, ids=lambda c: c.name)
def test_no_bid_when_leading_at_the_cap_or_without_auction_settings(cls: type[BaseOpponent]) -> None:
    for final in (False, True):
        for closed in (0, 4, 8):
            world = town()
            obs, rnd = bidding(world, "A", 9, high=500, leader="A", closed=closed)
            assert make(cls).auction_bid(obs, rnd, final=final) is None, "it already leads"

            full = town(owners={1: "A", 2: "A"})
            obs, rnd = bidding(full, "A", 9, closed=closed)
            assert make(cls).auction_bid(obs, rnd, final=final) is None, "it holds the cap"

            obs, rnd = bidding(world, "A", 9, closed=closed)
            assert make(cls).auction_bid(dataclasses.replace(obs, auction=None), rnd, final=final) is None


@pytest.mark.parametrize("cls", OPPONENTS, ids=lambda c: c.name)
def test_every_bid_tops_the_high_bid_and_is_affordable(cls: type[BaseOpponent]) -> None:
    rng = random.Random(7)
    seen = 0
    for case in range(400):
        balance = rng.choice((1, 40, 3_000, 55_000, START))
        owners = {2: "A"} if rng.random() < 0.3 else {}
        if rng.random() < 0.5:
            owners[5] = "B"
        world = town(balance=balance, owners=owners, ticks=rng.choice((20, 60, 300)))
        high = rng.choice((0, 0, 1, 7, 450, 2_999, 20_000, 54_999, 99_999, 100_000, 250_000))
        closed = rng.randrange(0, 8)
        rules = dataclasses.replace(
            DEFAULT_RULES, min_bid=rng.choice((1, 1, 50)), max_bid=rng.choice((10**6, 60_000))
        )
        obs, rnd = bidding(
            world,
            "A",
            9,
            high=high,
            leader="B" if high else None,
            closed=closed,
            closing=[rng.choice((0, 5, 900, 30_000)) for _ in range(closed)],
            rules=rules,
        )
        agent = (
            make(cls, case, knows_balance=rng.random() < 0.5) if cls is ReferenceNaive else make(cls, case)
        )
        for final in (False, False, True):
            amount = agent.auction_bid(obs, rnd, final=final)
            if amount is None:
                continue
            seen += 1
            assert isinstance(amount, int) and not isinstance(amount, bool)
            assert high < amount <= balance
            assert rules.min_bid <= amount <= rules.max_bid
    assert seen > 20, "the cases are meant to make every opponent bid many times"


# ---------------------------------------------------------------- a small auction, start to finish


def run_auction(
    world: World,
    agents: Mapping[str, Agent],
    *,
    rules: AuctionRules = DEFAULT_RULES,
    seed: int = 0,
    ask_while_cooling: bool = False,
) -> list[tuple[int, str | None, int]]:
    """A sequential first-price auction over ``world``'s stores, with the calling convention of the
    simulator: one call when a round opens, one whenever the published state differs from what the
    team was last shown, and a final call whose bids nobody sees before the close. A team whose bid
    cooldown is running is not asked (or, with ``ask_while_cooling``, is asked and then ignored, as
    a real server would answer 429). Returns ``(store, winner, price)`` per round."""
    rng = random.Random(seed)
    order = list(world.stores)
    rng.shuffle(order)
    slices = max(2, round(rules.round_duration_s * 1000 / rules.poll_interval_ms))
    cooldown = max(1, math.ceil(rules.bid_cooldown_ms / rules.poll_interval_ms))
    ready = dict.fromkeys(agents, 0)
    closing: list[int] = []
    rounds: list[tuple[int, str | None, int]] = []
    clock = 0
    for n, store_id in enumerate(order):
        high, leader = 0, None
        shown: dict[str, tuple[int, str | None]] = {}
        for s in range(slices):
            final = s == slices - 1
            rnd = round_for(world, store_id, high_bid=high, leader=leader, round_id=n + 1)
            attempts: list[tuple[str, int]] = []
            teams = list(agents)
            rng.shuffle(teams)
            for team in teams:
                cooling = ready[team] > clock + s
                if cooling and not ask_while_cooling:
                    continue
                if not (final or s == 0 or shown.get(team) != (high, leader)):
                    continue
                shown[team] = (high, leader)
                obs = auction_observation(
                    world,
                    team,
                    rules=rules,
                    rounds_closed=n,
                    auctioned=tuple(order[:n]),
                    closing_bids=tuple(closing),
                    open_rounds=(rnd,),
                )
                amount = agents[team].auction_bid(obs, rnd, final=final)
                if amount is None or cooling:
                    continue
                assert isinstance(amount, int) and rnd.high_bid < amount <= world.balance[team], (
                    team,
                    amount,
                )
                attempts.append((team, amount))
            for team, amount in attempts:  # same slice: processed in arrival order against the true state
                ready[team] = clock + s + cooldown
                owned = sum(1 for store in world.stores.values() if store.owner == team)
                if amount > high and team != leader and owned < rules.max_stores_per_team:
                    high, leader = amount, team
        clock += slices
        closing.append(high)
        rounds.append((store_id, leader, high))
        if leader is not None:
            world.stores[store_id].owner = leader
            world.balance[leader] -= high
        for team, agent in agents.items():
            obs = auction_observation(
                world,
                team,
                rules=rules,
                rounds_closed=n + 1,
                auctioned=tuple(order[: n + 1]),
                closing_bids=tuple(closing),
            )
            actions = list(agent.actions(obs))
            assert all(isinstance(a, SetPrice) for a in actions), "only prices may change during an auction"
            assert apply(world, team, actions) == []
    return rounds


def full_field(seed: int) -> dict[str, Agent]:
    agents: dict[str, Agent] = {f"T{i}": make(cls, seed * 10 + i) for i, cls in enumerate(OPPONENTS)}
    agents[f"T{len(OPPONENTS)}"] = BaselineAgent(CFG)
    return agents


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_auction_and_game_with_the_whole_group_and_the_baseline(seed: int) -> None:
    agents = full_field(seed)
    world = random_world(seed, teams=len(agents), ticks=60, owned=False)
    rounds = run_auction(world, agents, seed=seed)
    owned = {team: [sid for sid, winner, _ in rounds if winner == team] for team in agents}
    kind = {team: getattr(agent, "name", "") for team, agent in agents.items()}
    by_kind = {kind[team]: stores for team, stores in owned.items()}

    assert all(len(stores) <= DEFAULT_RULES.max_stores_per_team for stores in owned.values())
    assert all(balance >= 0 for balance in world.balance.values())
    assert sum(START - world.balance[t] for t in agents) == sum(
        price for _, winner, price in rounds if winner
    )
    # With more stores than every team can hold, none of the careful bidders is left without one.
    for cls in LEGAL:
        assert by_kind[cls.name], (cls.name, by_kind)

    result = play(world, agents, seed=seed)
    for team, refused in result.rejected.items():
        assert kind[team] == "reference_naive" or refused == [], (kind[team], refused[:3])
    assert result.overspend == []


@pytest.mark.parametrize("seed", [5, 6])
@pytest.mark.parametrize("cls", LEGAL, ids=lambda c: c.name)
def test_copies_of_one_opponent_all_fill_their_hands_when_stores_are_plentiful(
    cls: type[BaseOpponent], seed: int
) -> None:
    world = random_world(seed, teams=6, ticks=50, owned=False)
    assert len(world.stores) > 6 * DEFAULT_RULES.max_stores_per_team
    agents = {team: make(cls, seed * 10 + i) for i, team in enumerate(world.balance)}
    rounds = run_auction(world, agents, seed=seed)
    for team in agents:
        assert len(world.stores_of(team)) == DEFAULT_RULES.max_stores_per_team, (team, rounds)
        assert world.balance[team] > 0
    result = play(world, agents, seed=seed)
    assert result.rejected_total == 0 and result.overspend == []


@pytest.mark.parametrize("ask_while_cooling", [False, True])
@pytest.mark.parametrize("seed", [4, 5, 6])
def test_reference_bots_share_the_stores_at_one_credit_each(seed: int, ask_while_cooling: bool) -> None:
    # Experiment E4 on the organizers' server: four unmodified reference bots, each won exactly one
    # store for 1 credit. The cooldown is what stops them from outbidding one another.
    world = random_world(seed, teams=4, ticks=50, owned=False)
    agents = {team: make(ReferenceNaive, i) for i, team in enumerate(world.balance)}
    rounds = run_auction(world, agents, seed=seed, ask_while_cooling=ask_while_cooling)
    assert sorted((winner, price) for _, winner, price in rounds if winner) == [
        (t, 1) for t in sorted(agents)
    ]
    result = play(world, agents, seed=seed)
    assert result.scores == dict.fromkeys(agents, START - 1), "nothing but the one credit is ever spent"


def test_reference_bots_in_the_project_simulator_reproduce_experiment_e4() -> None:
    auction = pytest.importorskip("spicebot.sim.auction")
    for seed in range(3):
        world = random_world(seed, teams=4, ticks=50, owned=False)
        agents = {team: make(ReferenceNaive, i) for i, team in enumerate(world.balance)}
        result = auction.run_auction(world, agents, DEFAULT_RULES, random.Random(seed))
        assert sorted((r.winner, r.price) for r in result.rounds if r.winner) == [
            (t, 1) for t in sorted(agents)
        ]


def test_the_whole_group_in_the_project_simulator_bids_only_what_the_rules_allow() -> None:
    auction = pytest.importorskip("spicebot.sim.auction")
    for strategy in (auction.SEQUENTIAL, auction.ZONE_PARALLEL):
        for seed in range(3):
            agents = full_field(seed)
            world = random_world(seed, teams=len(agents), ticks=60, owned=False)
            result = auction.run_auction(world, agents, DEFAULT_RULES, random.Random(seed), strategy=strategy)
            assert sum(result.agent_errors.values()) == 0
            assert all(balance >= 0 for balance in world.balance.values())
            assert all(len(world.stores_of(t)) <= DEFAULT_RULES.max_stores_per_team for t in agents)
            assert play(world, agents, seed=seed).overspend == []


# ---------------------------------------------------------------- 1. reference_naive


def test_naive_bids_one_credit_without_knowing_its_balance_and_thirty_percent_with_it() -> None:
    obs, rnd = bidding(town(), "A", 9)
    assert make(ReferenceNaive).auction_bid(obs, rnd, final=False) == 1
    assert make(ReferenceNaive, knows_balance=True).auction_bid(obs, rnd, final=False) == 30_000
    assert (
        make(ReferenceNaive, knows_balance=True, bid_multiplier=0.5).auction_bid(obs, rnd, final=False)
        == 50_000
    )

    # Whatever the price has reached, it offers one credit more: it has no idea what a store is worth.
    obs, rnd = bidding(town(), "A", 9, high=61_234, leader="B")
    assert make(ReferenceNaive).auction_bid(obs, rnd, final=False) == 61_235
    assert make(ReferenceNaive, knows_balance=True).auction_bid(obs, rnd, final=False) == 61_235
    # A bid it cannot pay for would be refused by the server: nothing happens.
    obs, rnd = bidding(town(balance=500), "A", 9, high=500, leader="B")
    assert make(ReferenceNaive).auction_bid(obs, rnd, final=False) is None


def test_naive_never_bids_again_once_a_bid_of_its_own_has_led() -> None:
    world = town()
    agent = make(ReferenceNaive)
    obs, rnd = bidding(world, "A", 9)
    assert agent.auction_bid(obs, rnd, final=False) == 1
    obs, rnd = bidding(world, "A", 9, high=1, leader="A")
    assert agent.auction_bid(obs, rnd, final=False) is None  # it sees itself leading
    obs, rnd = bidding(world, "A", 9, high=700, leader="B")
    assert agent.auction_bid(obs, rnd, final=False) is None  # outbid: it still never comes back
    for closed in range(1, 8):
        obs, rnd = bidding(world, "A", 8, closed=closed)
        assert agent.auction_bid(obs, rnd, final=False) is None, "not in any later round either"
        assert agent.auction_bid(obs, rnd, final=True) is None

    # Owning a store has the same effect, however it came to own it.
    owner = make(ReferenceNaive)
    obs, rnd = bidding(town(owners={1: "A"}), "A", 9)
    assert owner.auction_bid(obs, rnd, final=False) is None


def test_naive_loses_its_reaction_to_the_event_that_follows_its_own_attempt() -> None:
    world = town()
    agent = make(ReferenceNaive)
    obs, rnd = bidding(world, "A", 9)
    assert agent.auction_bid(obs, rnd, final=False) == 1
    # Somebody else's bid landed first. The real bot answers at once, inside its own bid cooldown,
    # gets a 429 and does not repeat it.
    obs, rnd = bidding(world, "A", 9, high=1, leader="B")
    assert agent.auction_bid(obs, rnd, final=False) is None
    assert agent.auction_bid(obs, rnd, final=True) is None, "the deadline is not an event for it"
    # The next change of the round is a new event, and the cooldown is over: it tries again.
    obs, rnd = bidding(world, "A", 9, high=40, leader="C")
    assert agent.auction_bid(obs, rnd, final=False) == 41
    # A new round is answered at once.
    other = make(ReferenceNaive)
    obs, rnd = bidding(world, "A", 9)
    assert other.auction_bid(obs, rnd, final=False) == 1
    obs, rnd = bidding(world, "A", 8, closed=1)
    assert other.auction_bid(obs, rnd, final=False) == 1

    # Where the cooldown is no longer than a poll interval nothing shields its rivals from it.
    quick = dataclasses.replace(DEFAULT_RULES, bid_cooldown_ms=DEFAULT_RULES.poll_interval_ms)
    agent = make(ReferenceNaive)
    obs, rnd = bidding(world, "A", 9, rules=quick)
    assert agent.auction_bid(obs, rnd, final=False) == 1
    obs, rnd = bidding(world, "A", 9, high=1, leader="B", rules=quick)
    assert agent.auction_bid(obs, rnd, final=False) == 2


def test_naive_can_be_told_to_react_to_the_final_call() -> None:
    obs, rnd = bidding(town(), "A", 9, high=5, leader="B")
    assert make(ReferenceNaive).auction_bid(obs, rnd, final=True) is None
    assert make(ReferenceNaive, acts_on_final_call=True).auction_bid(obs, rnd, final=True) == 6


def test_naive_never_prices_during_the_auction() -> None:
    world = town(owners={3: "A"})
    obs = auction_observation(world, "A", rounds_closed=4, auctioned=(1, 2, 3, 4))
    assert obs.phase == PHASE_AUCTION and list(make(ReferenceNaive).actions(obs)) == []


def lone_naive_world(ticks: int) -> World:
    """One store owned by team A, alone in a large zone, with the organizers' own suppliers."""
    suppliers = [
        Supplier(s["id"], s["name"], s["pricePerUnit"], s["capacityPerTick"])
        for s in fixture_json("suppliers.json")
    ]
    assert suppliers[0].id == 1 and suppliers[0].price == 23 and min(s.price for s in suppliers) == 18
    return World(
        DEFAULT_PARAMS,
        playing_ticks=ticks,
        zones=[Zone(1, "Oasis", 400, (1, 2))],
        stores=[Store(1, "Kept", 350, "A", 3.0), Store(2, "Unsold", 350, None, 3.0)],
        suppliers=suppliers,
        balances={"A": START, "B": START},
    )


def test_naive_with_a_legal_contract_length_replays_the_real_bots_ledger() -> None:
    # A reference bot started with --contract-dur 5 in a 50-tick game on the organizers' server
    # (experiment E8) signed 14 contracts of 10 x 23 x 5 in pairs on ticks 2-3, 9-10, ..., priced
    # its store at 27 on tick 4 and took 14,850 for 550 units: of the 560 delivered, the first ten
    # were sold before the price was set, for nothing.
    world = lone_naive_world(50)
    prices: list[tuple[int, int | None]] = []
    result = play(
        world,
        {"A": make(ReferenceNaive, contract_duration=5)},
        on_tick=lambda w: prices.append((w.tick, w.stores[1].price)),
    )
    contracts = sorted(world.contracts.values(), key=lambda c: c.id)
    assert result.rejected_total == 0
    assert [c.submitted_tick for c in contracts] == [2, 3, 9, 10, 16, 17, 23, 24, 30, 31, 37, 38, 44, 45]
    assert {(c.supplier_id, c.qty, c.price, c.duration) for c in contracts} == {(1, 10, 23, 5)}
    assert [tick for tick, price in prices if price is None] == [1, 2, 3, 4]
    assert {price for tick, price in prices if tick >= 5} == {27}
    assert world.revenue["A"] == 550 * 27 == 14_850
    assert world.balance["A"] == START - 14 * 1_150 + 14_850
    assert world.stores[2].price is None and world.stores[2].stock is None


def test_naive_with_a_fresh_view_holds_one_contract_at_a_time() -> None:
    world = lone_naive_world(50)
    live: list[int] = []
    play(
        world,
        {"A": make(ReferenceNaive, contract_duration=5, stale_view=False)},
        on_tick=lambda w: live.append(len(w.live_contracts("A"))),
    )
    assert [c.submitted_tick for c in world.contracts.values()] == list(range(0, 50, 5))
    assert max(live) == 1
    assert world.revenue["A"] == 400 * 27, "priced before the first delivery: nothing is given away"


def test_naive_default_contract_length_is_refused_where_the_limit_is_lower() -> None:
    for seed, teams, ticks in WORLDS:
        world, agents, result = play_field(ReferenceNaive, seed, teams, ticks, mixed=False)
        assert world.max_duration < 20
        assert result.overspend == []
        for team in agents:
            refused = result.rejected[team]
            assert len(refused) == ticks - 2, "one doomed request per tick, from the second tick on"
            for action, violation in refused:
                assert isinstance(action, SubmitContract) and action.duration == 20 and action.qty == 10
                assert action.supplier_id == min(world.suppliers)
                assert f"limit of {world.max_duration} ticks" in violation.message
            assert world.revenue[team] == 0 and result.scores[team] == START
            assert all(store.price is None for store in world.stores_of(team)), "no contract, no price"


@pytest.mark.parametrize(("seed", "teams", "ticks"), WORLDS)
def test_naive_next_to_the_baseline_is_the_only_one_refused(seed: int, teams: int, ticks: int) -> None:
    world, agents, result = play_field(ReferenceNaive, seed, teams, ticks, mixed=True)
    assert result.overspend == []
    for team, agent in agents.items():
        refused = result.rejected[team]
        if isinstance(agent, BaselineAgent):
            assert refused == [] and world.revenue[team] > 0
            continue
        assert len(refused) == ticks - 2
        assert all(isinstance(a, SubmitContract) and a.duration == 20 for a, _ in refused)
        assert world.revenue[team] == 0 and result.scores[team] == START
        # Unpriced and empty for the whole game: all of its customers go unserved, tick after tick.
        assert all(s.rating < DEFAULT_PARAMS.initial_rating - 1.0 for s in world.stores_of(team))


def test_naive_trades_when_the_limit_allows_its_contract_length() -> None:
    world = random_world(14, teams=4, ticks=200)
    assert world.max_duration == 20
    first, last = min(world.suppliers), max(world.suppliers)
    # The harness lists suppliers by price; make the one with the lowest id the dearest instead.
    world.suppliers[first].price, world.suppliers[last].price = (
        world.suppliers[last].price,
        world.suppliers[first].price,
    )
    assert world.suppliers[first].price == max(s.price for s in world.suppliers.values())
    agents = {team: make(ReferenceNaive, i) for i, team in enumerate(world.balance)}
    supplied = {team: min(s.id for s in world.stores_of(team)) for team in agents}
    result = play(world, agents, seed=14)
    assert result.rejected_total == 0 and result.overspend == []
    for team in agents:
        assert world.revenue[team] > 0
        mine = [c for c in world.contracts.values() if c.team == team]
        assert {(c.supplier_id, c.store_id, c.qty, c.duration) for c in mine} == {
            (first, supplied[team], 10, 20)
        }
        assert all(c.price == world.suppliers[first].price for c in mine)
        priced = [s for s in world.stores_of(team) if s.price is not None]
        assert [s.id for s in priced] == [supplied[team]], "only the supplied store ever gets a price"
        assert priced[0].price == int(world.suppliers[first].price * 1.2)


# ---------------------------------------------------------------- 2. reference_fixed


def test_fixed_opens_with_thirty_percent_of_its_balance_until_it_holds_the_cap() -> None:
    world = town()
    agent = make(ReferenceFixed)
    obs, rnd = bidding(world, "A", 9)
    assert agent.auction_bid(obs, rnd, final=False) == 30_000
    world.stores[9].owner = "A"
    world.balance["A"] -= 30_000
    obs, rnd = bidding(world, "A", 8, closed=1)
    assert agent.auction_bid(obs, rnd, final=False) == 21_000, "thirty percent of what it has left"
    world.stores[8].owner = "A"
    obs, rnd = bidding(world, "A", 7, closed=2)
    assert agent.auction_bid(obs, rnd, final=False) is None


def test_fixed_raises_by_one_credit_only_below_its_limit_and_ignores_the_deadline() -> None:
    world = town()
    agent = make(ReferenceFixed)
    obs, rnd = bidding(world, "A", 9, high=45_000, leader="B")
    assert agent.auction_bid(obs, rnd, final=False) is None, "thirty percent does not beat the high bid"

    agent = make(ReferenceFixed)
    obs, rnd = bidding(world, "A", 9)
    assert agent.auction_bid(obs, rnd, final=False) == 30_000
    # Its opening bid did not land and somebody leads for less: it raises by one credit.
    obs, rnd = bidding(world, "A", 9, high=12_000, leader="B")
    assert agent.auction_bid(obs, rnd, final=False) == 12_001
    assert agent.auction_bid(obs, rnd, final=True) is None
    obs, rnd = bidding(world, "A", 9, high=29_999, leader="B")
    assert agent.auction_bid(obs, rnd, final=False) == 30_000
    obs, rnd = bidding(world, "A", 9, high=30_000, leader="B")
    assert agent.auction_bid(obs, rnd, final=False) is None, "one more credit would pass its limit"


def test_fixed_prices_a_store_once_as_soon_as_it_owns_it() -> None:
    world = town(owners={3: "A"})
    agent = make(ReferenceFixed)
    obs = auction_observation(world, "A", rounds_closed=3, auctioned=(1, 2, 3))
    assert list(agent.actions(obs)) == [SetPrice(3, int(18 * 1.2))]
    apply(world, "A", agent.actions(obs))
    world.stores[7].owner = "A"
    obs = auction_observation(world, "A", rounds_closed=7, auctioned=(1, 2, 3, 4, 5, 6, 7))
    assert list(agent.actions(obs)) == [SetPrice(7, 21)]

    seen: set[tuple[int, int | None]] = set()
    world = town(owners={3: "A", 7: "A", 1: "B", 4: "B"})
    play(
        world,
        {"A": make(ReferenceFixed), "B": BaselineAgent(CFG)},
        on_tick=lambda w: seen.update((s.id, s.price) for s in w.stores_of("A")),
    )
    assert seen == {(3, 21), (7, 21)}, "set before the first tick and never touched again"


def test_fixed_orders_a_quarter_shelf_per_tick_at_full_length_and_renews_in_time() -> None:
    world = town(owners={1: "A", 7: "A"})
    agent = make(ReferenceFixed)
    _, _, orders = split(list(agent.actions(observe(world, "A", auction=DEFAULT_RULES))))
    assert sorted((o.store_id, o.qty) for o in orders) == [(1, 75), (7, 65)]
    assert {(o.supplier_id, o.price, o.duration) for o in orders} == {(2, 18, world.max_duration)}

    submitted: dict[int, list[int]] = {1: [], 7: []}
    world = town(owners={1: "A", 7: "A"})
    world.suppliers[2].capacity = 5_000  # room for everything: renewal timing is all that is tested
    result = play(world, {"A": make(ReferenceFixed)})
    for c in world.contracts.values():
        submitted[c.store_id].append(c.submitted_tick)
    limit = world.max_duration
    for ticks in submitted.values():
        assert ticks[:4] == [0, limit - 1, 2 * (limit - 1), 3 * (limit - 1)]
    assert result.rejected_total == 0 and result.wasted == 0


def test_fixed_withdraws_a_queued_contract_and_pauses_on_a_full_shelf() -> None:
    world = town(owners={1: "A", 7: "A", 2: "B"})
    world.submit_contract("B", 2, 2, 400, 30, 6)  # a rival fills the cheap supplier at a premium
    agent = make(ReferenceFixed)
    stuck = set()
    for _ in range(4):
        acts = list(agent.actions(observe(world, "A", auction=DEFAULT_RULES)))
        stuck |= {a.contract_id for a in acts if isinstance(a, CancelContract)}
        assert apply(world, "A", acts) == []
        world.step()
    assert stuck and all(world.contracts[cid].status == "CANCELLED" for cid in stuck)

    world = town(owners={1: "A"})
    world.stores[1].stock = 200  # two thirds of a shelf of 300
    _, _, orders = split(list(make(ReferenceFixed).actions(observe(world, "A", auction=DEFAULT_RULES))))
    assert orders == []


# ---------------------------------------------------------------- 3. jump_bidder


def test_jump_bids_a_large_share_of_spendable_cash_the_moment_a_round_opens() -> None:
    offers = set()
    for seed in range(40):
        obs, rnd = bidding(town(), "A", 9)
        amount = make(JumpBidder, seed).auction_bid(obs, rnd, final=False)
        cash = spendable(obs, 1, 4.0)
        assert amount is not None and 0.4 * cash - 1 <= amount <= 0.6 * cash
        offers.add(amount)
    assert len(offers) > 30, "the share is drawn at random"
    assert max(offers) - min(offers) > 0.1 * START
    obs, rnd = bidding(town(), "A", 9)
    assert make(JumpBidder, 3).auction_bid(obs, rnd, final=False) == make(JumpBidder, 3).auction_bid(
        obs, rnd, final=False
    )


def test_jump_never_bids_at_the_last_moment_and_never_chases() -> None:
    world = town()
    agent = make(JumpBidder, 5)
    obs, rnd = bidding(world, "A", 9)
    assert agent.auction_bid(obs, rnd, final=True) is None
    offer = agent.auction_bid(obs, rnd, final=False)
    assert offer is not None
    # The offer did not reach the book (somebody leads for less): the very same offer once more.
    obs, rnd = bidding(world, "A", 9, high=offer - 10_000, leader="B")
    assert agent.auction_bid(obs, rnd, final=False) == offer
    # Outbid: it lets the store go, now and at the deadline.
    obs, rnd = bidding(world, "A", 9, high=offer + 1, leader="B")
    assert agent.auction_bid(obs, rnd, final=False) is None
    assert agent.auction_bid(obs, rnd, final=True) is None
    obs, rnd = bidding(world, "A", 9, high=offer, leader="B")
    assert agent.auction_bid(obs, rnd, final=False) is None, "beaten to the very same amount"


def test_jump_goes_for_every_store_it_sees_and_keeps_working_capital() -> None:
    world = town()
    agent = make(JumpBidder, 9)
    paid = 0
    for n, store_id in enumerate((9, 8, 7)):
        obs, rnd = bidding(world, "A", store_id, closed=n)
        amount = agent.auction_bid(obs, rnd, final=False)
        if n == 2:
            assert amount is None, "it holds the cap"
            break
        assert amount is not None
        world.stores[store_id].owner = "A"
        world.balance["A"] -= amount
        paid += amount
    assert 0.5 * START < paid < 0.85 * START
    set_aside = obs.balance - spendable(obs, 2, 4.0)
    assert world.balance["A"] >= set_aside > 0, "a few ticks of supply for both stores are still there"


def test_jump_overfills_at_a_premium_and_closes_empty_shelves() -> None:
    world = town(owners={1: "A", 7: "A"})
    agent = make(JumpBidder)
    obs = observe(world, "A", auction=DEFAULT_RULES)
    cancels, prices, orders = split(list(agent.actions(obs)))
    assert not cancels and {p.store_id for p in prices} == {1, 7}
    assert all(total_willing([10_000], p.price, obs.params, obs.wholesale_mean) == 0 for p in prices)
    sells = {}
    for store_id in (1, 7):
        cost = 18 * world.max_duration / (world.max_duration - 1)
        plan = best_price(
            zone_pools(obs, store_id),
            stock=None,
            unit_cost=cost,
            params=obs.params,
            wholesale_mean=obs.wholesale_mean,
            max_price=10**6,
        )
        assert plan is not None
        sells[store_id] = plan[1]
    ordered = {sid: sum(o.qty for o in orders if o.store_id == sid) for sid in (1, 7)}
    assert ordered[7] == math.ceil(1.3 * sells[7]), "thirty percent more than one tick sells"
    # Store 1 sells two thirds of its shelf every tick: the surplus is cut to what still fits on
    # the shelf after every delivery of the contract.
    assert sells[1] < ordered[1] < 1.3 * sells[1]
    assert sells[1] + (ordered[1] - sells[1]) * (world.max_duration - 1) <= world.stores[1].capacity
    listed = {s.id: s.price for s in world.suppliers.values()}
    assert all(o.price == listed[o.supplier_id] + 2 for o in orders)
    assert apply(world, "A", [*prices, *orders]) == []

    world.step()
    world.step()  # first delivery
    obs = observe(world, "A", auction=DEFAULT_RULES)
    _, prices, _ = split(list(agent.actions(obs)))
    for p in prices:
        assert p.price < reservation_price(3.0, world.wholesale_mean), "stock on the shelf: open for business"


# ---------------------------------------------------------------- 4. incremental_bidder


def test_incremental_valuation_is_customers_times_profit_per_customer_times_game_length() -> None:
    # Store 9 serves East (200 people) with two more stores still to be auctioned. Four rival slots
    # for eight stores still to come: each of the two finds an owner with probability one half.
    for ticks in (10, 30):
        world = town(ticks=ticks)
        obs, rnd = bidding(world, "A", 9)
        customers = 200 / (1 + 2 * 0.5)
        reserve, cost = 3.0 * world.wholesale_mean, world.wholesale_mean
        per_customer = 1.5 * (reserve - cost) ** 2 / (4 * reserve)
        assert make(IncrementalBidder).valuation(obs, rnd) == pytest.approx(customers * per_customer * ticks)
    # In a long game a store is worth more than it would ever put into one: the cash share caps it.
    obs, rnd = bidding(town(ticks=300), "A", 9)
    assert make(IncrementalBidder).valuation(obs, rnd) == pytest.approx(0.45 * START)
    # Without a known game length it assumes a modest one.
    obs, rnd = bidding(town(ticks=10), "A", 9)
    unknown = dataclasses.replace(obs, playing_ticks=None)
    assert make(IncrementalBidder).valuation(unknown, rnd) == pytest.approx(
        4 * make(IncrementalBidder).valuation(obs, rnd)
    )


def test_incremental_raises_by_its_increment_and_stops_at_its_valuation() -> None:
    world = town(ticks=30)
    agent = make(IncrementalBidder)
    obs, rnd = bidding(world, "A", 9)
    value = agent.valuation(obs, rnd)
    step = math.floor(0.05 * value)
    assert 1_000 < value < 0.45 * START
    assert agent.auction_bid(obs, rnd, final=False) == step, "it opens with one increment, never a jump"
    for final in (False, True):
        for high in (1, step, 5 * step, 12 * step + 7):
            obs, rnd = bidding(world, "A", 9, high=high, leader="B")
            assert agent.auction_bid(obs, rnd, final=final) == high + step
    # The last raise is cut to the valuation; beyond it there is none.
    obs, rnd = bidding(world, "A", 9, high=math.floor(value) - 3, leader="B")
    assert agent.auction_bid(obs, rnd, final=False) == math.floor(value)
    for high in (math.floor(value), math.floor(value) + 1, 2 * math.floor(value)):
        obs, rnd = bidding(world, "A", 9, high=high, leader="B")
        assert agent.auction_bid(obs, rnd, final=False) is None
        assert agent.auction_bid(obs, rnd, final=True) is None


def test_two_incremental_bidders_drive_the_price_up_to_the_lower_valuation() -> None:
    world = town(ticks=30, balance=START)
    world.balance["B"] = 20_000  # B can put far less into a store than A
    agents = {"A": make(IncrementalBidder, 1), "B": make(IncrementalBidder, 2)}
    obs, rnd = bidding(world, "B", 9)
    limit_b = agents["B"].valuation(obs, rnd)
    obs, rnd = bidding(world, "A", 9)
    limit_a = agents["A"].valuation(obs, rnd)
    assert limit_b == pytest.approx(0.45 * 20_000) and limit_a > limit_b
    high, leader = 0, None
    for _ in range(100):
        moved = False
        for team in ("A", "B"):
            obs, rnd = bidding(world, team, 9, high=high, leader=leader)
            amount = agents[team].auction_bid(obs, rnd, final=False)
            if amount is not None:
                assert amount > high
                high, leader, moved = amount, team, True
        if not moved:
            break
    assert leader == "A"
    assert limit_b <= high <= limit_b + 0.05 * limit_a + 1, "one increment above where B gave up"


def test_incremental_supply_matches_demand_at_the_one_tick_profit_price() -> None:
    world = town(owners={1: "A", 7: "A"})
    agent = make(IncrementalBidder)
    obs = observe(world, "A", auction=DEFAULT_RULES)
    _, prices, orders = split(list(agent.actions(obs)))
    cost = 18 * world.max_duration / (world.max_duration - 1)
    for store_id in (1, 7):
        plan = best_price(
            zone_pools(obs, store_id),
            stock=None,
            unit_cost=cost,
            params=obs.params,
            wholesale_mean=obs.wholesale_mean,
            max_price=10**6,
        )
        assert plan is not None
        assert sum(o.qty for o in orders if o.store_id == store_id) == plan[1]
    listed = {s.id: s.price for s in world.suppliers.values()}
    assert all(o.price == listed[o.supplier_id] and o.duration == world.max_duration for o in orders)
    apply(world, "A", [*prices, *orders])
    world.step()
    apply(world, "A", agent.actions(observe(world, "A", auction=DEFAULT_RULES)))
    report = world.step()  # tick 2: the first delivery is priced to sell at the best one-tick price
    for store_id in (1, 7):
        sold = report.stores[store_id]
        assert sold.sold == sold.willing > 0
        assert (
            world.stores[store_id].price
            == best_price(
                sold.pools,
                stock=None,
                unit_cost=_paid(world, "A", store_id),
                params=DEFAULT_PARAMS,
                wholesale_mean=world.wholesale_mean,
                max_price=10**6,
            )[0]
        )


def _paid(world: World, team: str, store_id: int) -> float:
    """Price per delivered unit on the team's live contracts for a store (D ticks paid, D - 1 delivered)."""
    live = [c for c in world.live_contracts(team) if c.store_id == store_id]
    return sum(c.price * c.qty * c.duration for c in live) / sum(c.qty * (c.duration - 1) for c in live)


# ---------------------------------------------------------------- 5. early_dominator


def test_early_willingness_falls_as_the_auction_goes_on() -> None:
    agent = make(EarlyDominator)
    shares = [agent.willingness(p / 20) for p in range(21)]
    assert shares[0] == shares[6] == 0.7, "up to 70% in the first third of the rounds"
    assert all(a >= b for a, b in itertools.pairwise(shares))
    assert shares[7] <= 0.3 and shares[20] == pytest.approx(0.08), "much less afterwards"


def test_early_shows_its_whole_willingness_at_round_open_in_the_first_third() -> None:
    world = town(ticks=300)
    agent = make(EarlyDominator)
    for closed in (0, 1, 2):  # of nine stores
        obs, rnd = bidding(world, "A", 9, closed=closed)
        amount = agent.auction_bid(obs, rnd, final=False)
        assert amount == math.floor(0.7 * spendable(obs, 1, 8.0))
        assert amount > 0.5 * START
    # Not leading and still below its amount (the bid did not land): the same amount again.
    obs, rnd = bidding(world, "A", 9, high=20_000, leader="B")
    assert agent.auction_bid(obs, rnd, final=False) == math.floor(0.7 * spendable(obs, 1, 8.0))
    obs, rnd = bidding(world, "A", 9, high=90_000, leader="B")
    assert agent.auction_bid(obs, rnd, final=False) is None


def test_early_bids_little_and_only_at_the_final_call_later_on() -> None:
    world = town(ticks=300)
    agent = make(EarlyDominator)
    last = None
    for closed in (3, 5, 7):
        obs, rnd = bidding(world, "A", 9, closed=closed)
        assert agent.auction_bid(obs, rnd, final=False) is None
        amount = agent.auction_bid(obs, rnd, final=True)
        # Without a store it offers all of its (much smaller) willingness.
        assert amount == math.floor(agent.willingness(closed / 9) * spendable(obs, 1, 8.0))
        assert amount < 0.3 * START and (last is None or amount < last)
        last = amount
    # With a store in hand it only tops the high bid.
    world = town(ticks=300, owners={1: "A"})
    obs, rnd = bidding(world, "A", 9, closed=5, high=400, leader="B")
    amount = agent.auction_bid(obs, rnd, final=True)
    limit = agent.willingness(5 / 9) * spendable(obs, 2, 8.0)
    assert amount == 400 + round(0.03 * limit) and amount < 0.1 * limit + 400


def test_early_never_offers_more_than_the_store_should_earn() -> None:
    # A ten-tick game: the store on offer cannot earn back most of anybody's cash.
    obs, rnd = bidding(town(ticks=10), "A", 9)
    value = make(IncrementalBidder, budget_share=1.0).valuation(obs, rnd)
    assert value < 0.2 * START
    assert make(EarlyDominator).auction_bid(obs, rnd, final=False) == math.floor(value)


def test_early_front_loads_full_length_contracts_for_its_opening_price() -> None:
    world = town(owners={1: "A", 7: "A"}, ticks=80)
    agent = make(EarlyDominator)
    obs = observe(world, "A", auction=DEFAULT_RULES)
    _, prices, orders = split(list(agent.actions(obs)))
    assert {o.duration for o in orders} == {world.max_duration}
    cost = 18 * world.max_duration / (world.max_duration - 1)
    entry = math.ceil(cost * 1.05)
    ordered = {sid: sum(o.qty for o in orders if o.store_id == sid) for sid in (1, 7)}
    pools = zone_pools(obs, 7)
    at_best = best_price(
        pools,
        stock=None,
        unit_cost=cost,
        params=obs.params,
        wholesale_mean=obs.wholesale_mean,
        max_price=10**6,
    )
    assert at_best is not None
    # Sized for the price it will ask halfway through the contract, a few credits above the opening.
    assert total_willing(pools, entry + 4, obs.params, obs.wholesale_mean) <= ordered[7]
    assert ordered[7] <= total_willing(pools, entry, obs.params, obs.wholesale_mean)
    assert ordered[7] > 1.5 * at_best[1], "far more than the one-tick optimum would sell"
    assert ordered[1] == world.stores[1].capacity, "never more per tick than the shelf holds"
    assert apply(world, "A", [*prices, *orders]) == []


def test_early_price_climbs_from_cost_to_the_one_tick_optimum_by_mid_game() -> None:
    world = town(owners={7: "A"}, ticks=80)
    world.suppliers[2].capacity = 5_000
    asked: list[tuple[int, int]] = []
    result = play(
        world,
        {"A": make(EarlyDominator)},
        on_tick=lambda w: asked.append((w.tick, w.stores[7].price or 0)),
    )
    assert result.rejected_total == 0
    reserve = reservation_price(3.0, world.wholesale_mean)
    open_ticks = [(tick, price) for tick, price in asked if price < reserve]
    assert open_ticks[0][0] == 2, "closed while the shelf is empty, open with the first delivery"
    cost = 18 * world.max_duration / (world.max_duration - 1)
    assert open_ticks[0][1] <= math.ceil(cost * 1.05) + 2, "the opening price is close to unit cost"
    ramp = [price for tick, price in open_ticks if tick <= 40]
    assert all(a <= b for a, b in itertools.pairwise(ramp)), "it only goes up until mid-game"
    plateau = {price for tick, price in open_ticks if 42 <= tick <= 75}
    assert max(plateau) - min(plateau) <= 2 and min(plateau) > ramp[0] + 10
    assert ramp[len(ramp) // 2] == pytest.approx((ramp[0] + min(plateau)) / 2, abs=3), "a straight line"


# ---------------------------------------------------------------- 6. late_patient


def test_late_stays_out_while_plenty_of_stores_remain() -> None:
    world = town()  # nine stores, two rivals with two slots each: stores will be left over
    agent = make(LatePatient)
    for closed in (0, 1, 2):
        for high, leader in ((0, None), (300, "B")):
            obs, rnd = bidding(world, "A", 9, closed=closed, high=high, leader=leader)
            assert agent.waiting(obs, rnd)
            assert agent.auction_bid(obs, rnd, final=False) is None
            assert agent.auction_bid(obs, rnd, final=True) is None


def test_late_starts_at_the_final_call_once_leftovers_are_no_longer_certain() -> None:
    # Three rounds closed without a winner: six stores to come (five after this one) for the four
    # rival slots plus its own two.
    world = town()
    agent = make(LatePatient)
    obs, rnd = bidding(world, "A", 9, closed=3, high=300, leader="B")
    assert not agent.waiting(obs, rnd)
    assert agent.auction_bid(obs, rnd, final=False) is None, "never before the final call"
    limit = 0.3 * spendable(obs, 1, 4.0)
    assert agent.auction_bid(obs, rnd, final=True) == 300 + round(0.03 * limit)
    # Up to a moderate limit and not beyond.
    obs, rnd = bidding(world, "A", 9, closed=3, high=math.floor(limit) - 5, leader="B")
    assert agent.auction_bid(obs, rnd, final=True) == math.floor(limit)
    obs, rnd = bidding(world, "A", 9, closed=3, high=math.floor(limit), leader="B")
    assert agent.auction_bid(obs, rnd, final=True) is None


def test_late_bids_in_the_last_quarter_even_if_rivals_are_full() -> None:
    # No rival can take another store, and it holds one itself.
    world = town(owners={1: "B", 2: "B", 3: "C", 4: "C", 5: "A"})
    agent = make(LatePatient)
    obs, rnd = bidding(world, "A", 9, closed=5)
    assert agent.waiting(obs, rnd), "four stores for nobody but itself: no hurry"
    assert agent.auction_bid(obs, rnd, final=True) is None
    obs, rnd = bidding(world, "A", 9, closed=7)
    assert not agent.waiting(obs, rnd), "the last quarter of the auction"
    amount = agent.auction_bid(obs, rnd, final=True)
    assert amount == round(0.03 * 0.2 * spendable(obs, 2, 4.0)), "nobody else bids: a small step is enough"
    assert amount < 0.01 * START


def test_late_tries_hard_when_it_could_end_with_no_store() -> None:
    world = town(owners={1: "B", 3: "C"})
    agent = make(LatePatient)
    # Second to last round, no store yet, recent rounds closed around 40,000.
    obs, rnd = bidding(
        world, "A", 9, closed=7, closing=(5, 30, 0, 22_000, 35_000, 40_000, 38_000), high=1_000, leader="B"
    )
    assert agent.auction_bid(obs, rnd, final=False) is None
    amount = agent.auction_bid(obs, rnd, final=True)
    assert amount == math.ceil(1.3 * 40_000), "above what winners have been paying lately"
    # Recent rounds went for nothing: its whole (moderate) limit, not a small step.
    obs, rnd = bidding(world, "A", 9, closed=7, closing=(60_000, 0, 0, 0, 0, 0, 0), high=1_000, leader="B")
    assert agent.auction_bid(obs, rnd, final=True) == math.floor(0.3 * spendable(obs, 1, 4.0))
    # Never more than nearly all of its cash.
    obs, rnd = bidding(
        world, "A", 9, closed=7, closing=(0, 0, 0, 0, 0, 95_000, 99_000), high=1_000, leader="B"
    )
    assert agent.auction_bid(obs, rnd, final=True) == math.floor(0.9 * START)
    # More teams without a store than rounds to come: it does not wait for the last rounds.
    crowd = town(teams=tuple("ABCDEFGHIJKL"))
    obs, rnd = bidding(crowd, "A", 9, closed=0)
    assert not agent.waiting(obs, rnd)
    assert agent.auction_bid(obs, rnd, final=True) == math.floor(0.3 * spendable(obs, 1, 4.0))


def test_late_signs_short_contracts_for_part_of_its_demand_at_a_higher_price() -> None:
    world = town(owners={1: "A", 7: "A"}, ticks=80)
    agent = make(LatePatient)
    obs = observe(world, "A", auction=DEFAULT_RULES)
    _, _, orders = split(list(agent.actions(obs)))
    assert world.max_duration == 8 and {o.duration for o in orders} == {3}
    demand = {}
    for store_id in (1, 7):
        plan = best_price(
            zone_pools(obs, store_id),
            stock=None,
            unit_cost=18 * 3 / 2,
            params=obs.params,
            wholesale_mean=obs.wholesale_mean,
            max_price=10**6,
        )
        assert plan is not None
        demand[store_id] = plan
        assert sum(o.qty for o in orders if o.store_id == store_id) == math.ceil(0.7 * plan[1])
    apply(world, "A", orders)
    world.step()
    apply(world, "A", agent.actions(observe(world, "A", auction=DEFAULT_RULES)))
    report = world.step()
    for store_id in (1, 7):
        price = world.stores[store_id].price
        assert price is not None and price > demand[store_id][0] + 1, "above the one-tick profit price"
        assert price < reservation_price(3.0, world.wholesale_mean)
        assert 0 < report.stores[store_id].sold == report.stores[store_id].willing

    long_game = town(owners={1: "A"}, ticks=600, balance=10 * START)
    _, _, orders = split(list(make(LatePatient).actions(observe(long_game, "A", auction=DEFAULT_RULES))))
    assert long_game.max_duration == 60 and {o.duration for o in orders} == {20}, "short next to the limit"


# ---------------------------------------------------------------- 7. opportunist


def test_opportunist_bids_only_at_the_final_call_one_credit_over_a_cheap_high_bid() -> None:
    world = town(ticks=300)
    agent = make(Opportunist)
    obs, rnd = bidding(world, "A", 9)
    assert agent.auction_bid(obs, rnd, final=False) is None
    assert agent.auction_bid(obs, rnd, final=True) == 1
    # Cheap is a tenth of what the store is worth to it, and that is never more than 45% of its cash.
    cheap = 0.1 * (0.45 * START)
    for high in (1, 250, math.ceil(cheap) - 1):
        obs, rnd = bidding(world, "A", 9, high=high, leader="B")
        assert agent.auction_bid(obs, rnd, final=False) is None
        assert agent.auction_bid(obs, rnd, final=True) == high + 1
    for high in (math.ceil(cheap), 10_000, 60_000):
        obs, rnd = bidding(world, "A", 9, high=high, leader="B")
        assert agent.auction_bid(obs, rnd, final=True) is None, "not a bargain"
    # In a short game the same store is worth little, and so is a tenth of it.
    obs, rnd = bidding(town(ticks=10), "A", 9, high=1_400, leader="B")
    assert make(IncrementalBidder).valuation(obs, rnd) < 14_000
    assert agent.auction_bid(obs, rnd, final=True) is None


def test_opportunist_takes_one_of_the_last_stores_if_it_has_none() -> None:
    world = town(owners={1: "B", 3: "C"}, ticks=300)
    agent = make(Opportunist)
    closing = (0, 9_000, 14_000, 0, 12_000, 20_000, 16_000)
    obs, rnd = bidding(world, "A", 9, closed=5, closing=closing[:5], high=15_000, leader="B")
    assert agent.auction_bid(obs, rnd, final=True) is None, "three more rounds to come: it can still wait"
    obs, rnd = bidding(world, "A", 9, closed=7, closing=closing, high=15_000, leader="B")
    assert agent.auction_bid(obs, rnd, final=False) is None
    assert agent.auction_bid(obs, rnd, final=True) == math.ceil(1.5 * 20_000)
    # With a store in hand the last rounds are no different from the others.
    world = town(owners={1: "B", 3: "C", 2: "A"}, ticks=300)
    obs, rnd = bidding(world, "A", 9, closed=7, closing=closing, high=15_000, leader="B")
    assert agent.auction_bid(obs, rnd, final=True) is None


def test_opportunist_lets_the_opening_rush_pass_then_buys_only_free_room_at_list_price() -> None:
    world = town(owners={1: "A", 7: "A", 2: "B", 4: "C"})
    agent = make(Opportunist)
    _, prices, orders = split(list(agent.actions(observe(world, "A", auction=DEFAULT_RULES))))
    assert orders == [] and {p.store_id for p in prices} == {1, 7}
    world.submit_contract("B", 2, 2, 400, 18, 6)  # the cheap supplier is taken whole in the rush
    world.submit_contract("C", 3, 4, 300, 20, 6)
    apply(world, "A", prices)
    world.step()
    obs = observe(world, "A", auction=DEFAULT_RULES)
    free = {s.id: s.free for s in obs.suppliers.values()}
    assert free == {1: 900, 2: 0, 3: 300}
    _, _, orders = split(list(agent.actions(obs)))
    assert orders, "room is free at two suppliers"
    listed = {s.id: s.price for s in world.suppliers.values()}
    for supplier_id in free:
        asked = sum(o.qty for o in orders if o.supplier_id == supplier_id)
        assert asked <= free[supplier_id] // 3, "one slice per team of what is free, never the full room"
    assert all(o.price == listed[o.supplier_id] for o in orders), "never a premium"
    assert apply(world, "A", orders) == []
    world.step()
    assert all(c.status == "ACTIVE" for c in world.live_contracts("A")), "nothing of its own waits in a queue"


@pytest.mark.parametrize(("seed", "teams", "ticks"), WORLDS)
def test_opportunist_never_cancels_never_queues_and_clears_its_shelves(
    seed: int, teams: int, ticks: int
) -> None:
    world = random_world(seed, teams=teams, ticks=ticks)
    agents: dict[str, Agent] = {
        team: make(Opportunist, i) if i % 2 == 0 else BaselineAgent(CFG)
        for i, team in enumerate(world.balance)
    }
    mine = [team for team, agent in agents.items() if isinstance(agent, Opportunist)]
    leftovers: list[int] = []

    def on_tick(w: World) -> None:
        if w.tick > 3:  # by then every shelf has been supplied
            leftovers.extend(store.stock or 0 for team in mine for store in w.stores_of(team))

    result = play(world, agents, seed=seed, on_tick=on_tick)
    assert result.rejected_total == 0
    for team in mine:
        own = [c for c in world.contracts.values() if c.team == team]
        assert own and all(c.status != "CANCELLED" for c in own)
        assert all(c.start_tick is not None for c in own), "every contract found room"
        assert all(c.submitted_tick >= 1 for c in own), "nothing is ordered into the opening rush"
        assert all(c.price == world.suppliers[c.supplier_id].price for c in own)
    # What reaches the shelf is sold on the same tick, give or take the rounding of one price step.
    assert sum(leftovers) / len(leftovers) < 3


def test_opportunist_prices_whatever_stock_it_has_to_clear() -> None:
    world = town(owners={1: "A", 2: "B"})
    agent = make(Opportunist)
    for stock in (5, 40, 120, 290):
        world.stores[1].stock = stock
        obs = observe(world, "A", auction=DEFAULT_RULES)
        _, prices, _ = split(list(agent.actions(obs)))
        (price,) = [p.price for p in prices if p.store_id == 1]
        pools = zone_pools(obs, 1)
        assert total_willing(pools, price, obs.params, obs.wholesale_mean) <= stock
        if price > 18:
            assert total_willing(pools, price - 1, obs.params, obs.wholesale_mean) > stock
        apply(world, "A", prices)
    # More stock than the zone would take even at cost: it stops at the price leftovers are booked at.
    assert price == 18


# ---------------------------------------------------------------- module internals worth pinning


def test_expected_customers_count_stores_still_to_be_auctioned_as_possible_rivals() -> None:
    world = town()
    obs, rnd = bidding(world, "A", 3)  # serves North (400) and South (300)
    # Four rival slots, eight stores to come: every unsold neighbour counts as half a rival.
    assert bidders._customers(obs, rnd) == pytest.approx(400 / (1 + 2 * 0.5) + 300 / (1 + 3 * 0.5))
    world = town(owners={1: "B", 4: "C"})
    obs, rnd = bidding(world, "A", 3, closed=6)  # stores 1, 2, 4, 5, 6, 7 are done; 8 and 9 to come
    assert bidders._customers(obs, rnd) == pytest.approx(400 / 2 + 300 / 2), "unsold stores take no customers"
    nameless = dataclasses.replace(rnd, zone_names=())
    assert bidders._customers(obs, nameless) == pytest.approx(900 / 9), "unknown zones: an average store"
