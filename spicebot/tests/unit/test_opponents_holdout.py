"""Opponents of the "holdout" group: legality in whole games (auction and play, both auction modes,
hidden zone membership, short and long games, few and many teams), determinism, robustness to
missing information, and the behaviour that sets each strategy apart."""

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
    Observation,
    RoundInfo,
    SetPrice,
    Standing,
    SubmitContract,
)
from spicebot.rules.engine import Limits, Store, Supplier, TickReport, World, Zone
from spicebot.rules.formulas import GameParams, reservation_price
from spicebot.sim.adapter import apply, observe
from spicebot.sim.auction import SEQUENTIAL, ZONE_PARALLEL
from spicebot.sim.game import GameConfig, GameResult, run_game
from spicebot.sim.mapgen import MapSpec, generate_map
from spicebot.sim.opponents import GROUPS, all_opponents
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.sim.opponents.holdout import (
    OPPONENTS,
    BanditPricer,
    KellyBidder,
    MinimaxRegret,
    Operator,
    Outcome,
    PidController,
    ScoreboardGambler,
    Shop,
    SupplyLadder,
    TitForTat,
    ZoneDiversifier,
)
from spicebot.strategy.forecast import total_willing, zone_pools

P = DEFAULT_PARAMS
RULES = DEFAULT_RULES
#: Auction settings for whole games: short rounds keep the suite fast, the rest are the defaults.
FAST_RULES = AuctionRules(100_000, 2, 250, 500, 2, 1, 1_000_000)
SEEDS = (11, 12, 13)
NAMES = (
    "kelly_bidder",
    "minimax_regret",
    "pid_controller",
    "bandit_pricer",
    "zone_diversifier",
    "supply_ladder",
    "tit_for_tat",
    "scoreboard_gambler",
)
each_class = pytest.mark.parametrize("cls", OPPONENTS, ids=lambda c: c.name)


def make(cls: type[BaseOpponent], seed: int = 0) -> Operator:
    agent = cls(random.Random(seed))
    assert isinstance(agent, Operator)
    return agent


class Shopkeeper:
    """A scripted rival for the behaviour tests: one price (which a test may change), shelves kept
    stocked from the dearest supplier, so that it never competes for the cheap ones."""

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
    reveal: bool = True,
    watch: Callable[[str, Observation, list[Action]], None] | None = None,
) -> list[TickReport]:
    """Play ``ticks`` ticks, checking every decision for legality on the way."""
    reports = []
    for _ in range(ticks):
        if world.finished:
            break
        for team, agent in agents.items():
            obs = observe(
                world, team, auction=RULES, beliefs=(beliefs or {}).get(team), reveal_game_length=reveal
            )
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
    reveal: bool = True,
) -> Observation:
    """What ``team`` sees in mid-auction after the rounds ``closed`` (store id, closing price)."""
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


def shop_of(agent: Operator, obs: Observation, store_id: int) -> Shop:
    shop = agent.shop(obs, store_id, set())
    assert shop is not None
    return shop


# ---------------------------------------------------------------- the group as a whole


def test_group_lists_the_eight_strategies_under_their_names() -> None:
    assert tuple(cls.name for cls in OPPONENTS) == NAMES
    assert tuple(all_opponents(("holdout",))) == NAMES
    assert not set(NAMES) & set(all_opponents(GROUPS))  # none of them is a development opponent
    for cls in OPPONENTS:
        assert issubclass(cls, BaseOpponent)
        assert cls.description and "\n" not in cls.description
        assert cls.name == cls.name.lower() and " " not in cls.name
        assert make(cls).name == cls.name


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
    assert sum(result.scores.values()) / teams > 100_000  # the strategy trades at a profit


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
    assert world.finished
    mine = [team for team, agent in agents.items() if isinstance(agent, cls)]
    assert all(not result.rejected[team] for team in mine)
    assert not [entry for entry in result.overspend if entry.split("@")[0] in mine]
    assert result.sold > 0


@each_class
def test_games_of_unannounced_length_are_legal(cls: type[BaseOpponent]) -> None:
    world = random_world(21, teams=4, ticks=47)  # contract limit 4: bots only learn "at least 40 ticks"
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


def field(teams: int, seed: int, first: Sequence[type[BaseOpponent]] = OPPONENTS) -> dict[str, Agent]:
    """``teams`` agents: the classes of ``first``, then development opponents in a seeded order."""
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


def held_out_rows(result: GameResult) -> list:
    rows = [row for row in result.teams.values() if row.agent in NAMES]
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
    for row in held_out_rows(result):
        assert row.rejected_actions == 0, (row.agent, row.rejected_actions)
        assert row.agent_errors == 0, row.agent
        if per_player is None:
            assert row.stores >= 1, row.agent  # stores for everybody: nobody may end without one
        assert row.score > 0
    if per_player is None and ticks >= 40:
        # With stores for everybody and time to trade, the eight make money on average.
        scores = [row.score for row in held_out_rows(result)]
        assert sum(scores) / len(scores) > FAST_RULES.starting_balance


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
    for row in held_out_rows(result):
        assert (row.rejected_actions, row.agent_errors) == (0, 0), row.agent


def test_a_complete_game_is_reproducible_and_decisions_are_fast() -> None:
    def once() -> GameResult:
        return complete_game(7, field(12, 7), ticks=60, strategy=ZONE_PARALLEL, known=False)

    first, second = once(), once()
    assert {t: r.score for t, r in first.teams.items()} == {t: r.score for t, r in second.teams.items()}
    for row in held_out_rows(first):
        assert row.decisions == 60
        # A typical decision takes well under a millisecond (the slowest one is left out: it may
        # have been interrupted by the machine).
        typical = (row.decision_ms_total - row.decision_ms_max) / (row.decisions - 1)
        assert typical < 1.0, row.agent


@pytest.mark.parametrize("block", range(8))
def test_only_legal_affordable_actions_on_odd_little_maps(block: int) -> None:
    """Tiny shelves and suppliers, stores in several zones or shared by nobody, cash from next to
    nothing to plenty, dear goods, wrong beliefs, announced and unannounced lengths."""
    for seed in range(block * 12, block * 12 + 12):
        rng = random.Random(seed)
        cls = OPPONENTS[seed % len(OPPONENTS)]
        n_zones, n_stores = rng.randint(1, 4), rng.randint(2, 8)
        teams = [f"T{i}" for i in range(rng.randint(1, 4))]
        stores = [
            Store(i + 1, f"S{i + 1}", rng.randint(5, 500), rng.choice([*teams, None]), 3.0)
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
        dear = rng.choice((1, 1, 1, 30))
        suppliers = [
            Supplier(i + 1, f"U{i + 1}", rng.randint(1, 60) * dear, rng.randint(1, 800))
            for i in range(rng.randint(1, 5))
        ]
        beliefs = None
        if seed % 4 == 0:
            beliefs = dataclasses.replace(
                P,
                demand_per_customer=P.demand_per_customer * rng.uniform(0.5, 2.0),
                demand_elasticity_k=P.demand_elasticity_k * rng.uniform(0.5, 2.0),
                max_contract_duration_fraction=rng.choice((0.05, 0.1, 0.3)),
            )
        world = World(
            P,
            playing_ticks=rng.randint(8, 90),
            zones=zones,
            stores=stores,
            suppliers=suppliers,
            balances=dict.fromkeys(teams, rng.choice((300, 2_000, 20_000, 200_000))),
        )
        agents = {team: make(cls, seed + i) for i, team in enumerate(teams)}
        while not world.finished:
            for team, agent in agents.items():
                obs = observe(world, team, auction=RULES, reveal_game_length=bool(seed % 2), beliefs=beliefs)
                actions = list(agent.actions(obs))
                assert sum(a.cost for a in actions if isinstance(a, SubmitContract)) <= obs.balance
                assert apply(world, team, actions) == [], (cls.name, seed)
            world.step()


# ---------------------------------------------------------------- auction sanity


@each_class
def test_no_bid_when_leading_at_the_cap_or_without_auction_settings(cls: type[BaseOpponent]) -> None:
    world = open_world()
    obs = auction_obs(world, "T0")
    store_id = next(iter(world.stores))
    for final in (False, True):
        agent = make(cls)
        leading = round_for(world, store_id, high_bid=500, leader="T0")
        assert agent.auction_bid(obs, leading, final=final) is None
        blind = dataclasses.replace(obs, auction=None)
        assert agent.auction_bid(blind, round_for(world, store_id), final=final) is None

    full = random_world(5, teams=4, ticks=60)  # every team already holds two stores, the cap
    free = next(s.id for s in full.stores.values() if s.owner is None)
    for final in (False, True):
        for high in (0, 700):
            rnd = round_for(full, free, high_bid=high, leader="T1" if high else None)
            assert make(cls).auction_bid(auction_obs(full, "T0"), rnd, final=final) is None


@each_class
def test_any_bid_beats_the_high_bid_and_is_affordable(cls: type[BaseOpponent]) -> None:
    placed = 0
    for seed in (5, 6, 7):
        world = open_world(seed)
        ids = sorted(world.stores)
        for balance in (100_000, 900):
            world.balance["T0"] = balance
            for closed in (
                (),
                tuple(zip(ids[:3], (0, 400, 9_000), strict=True)),
                tuple((store_id, 20_000) for store_id in ids[:-1]),
            ):
                for reveal in (True, False):
                    obs = auction_obs(world, "T0", closed=closed, reveal=reveal)
                    for high, leader in ((0, None), (1, "T1"), (850, "T2"), (5_000, "T1"), (99_999, "T3")):
                        for final in (False, True):
                            rnd = round_for(world, ids[len(closed)], high_bid=high, leader=leader)
                            amount = make(cls, seed).auction_bid(obs, rnd, final=final)
                            if amount is None:
                                continue
                            placed += 1
                            assert isinstance(amount, int) and not isinstance(amount, bool)
                            assert high < amount <= balance
                            assert RULES.min_bid <= amount <= RULES.max_bid
    assert placed > 0


@each_class
def test_with_several_rounds_open_it_acts_on_one_and_reserves_what_it_leads(cls: type[BaseOpponent]) -> None:
    world = open_world(6)
    ids = sorted(world.stores)[:4]
    agent = make(cls)
    batch = tuple(round_for(world, sid, round_id=n + 1) for n, sid in enumerate(ids))
    obs = auction_obs(world, "T0", open_rounds=batch)
    bids = {r.round_id: agent.auction_bid(obs, r, final=True) for r in batch}
    assert sum(1 for amount in bids.values() if amount is not None) == 1  # one attempt per cooldown
    assert bids == {r.round_id: agent.auction_bid(obs, r, final=True) for r in batch}  # and it sticks to it

    # Leading one round with most of its cash and holding a store: the cap is reached, and so is the purse.
    world.stores[ids[3]].owner = "T0"
    led = (round_for(world, ids[0], high_bid=95_000, leader="T0", round_id=1), *batch[1:3])
    obs = auction_obs(world, "T0", closed=((ids[3], 10),), open_rounds=led)
    assert all(make(cls).auction_bid(obs, r, final=True) is None for r in led)
    world.stores[ids[3]].owner = None
    obs = auction_obs(world, "T0", open_rounds=led)
    for r in led[1:]:
        amount = make(cls).auction_bid(obs, r, final=True)
        assert amount is None or amount <= 5_000  # what the lead leaves of the purse


@pytest.mark.parametrize("strategy", [SEQUENTIAL, ZONE_PARALLEL])
def test_an_auction_among_the_eight_leaves_nobody_empty_handed_and_every_store_closed(strategy: str) -> None:
    from spicebot.sim.auction import run_auction

    for seed in SEEDS:
        game_map = generate_map(MapSpec.from_organizers(8), random.Random(seed))
        zones, stores, suppliers = game_map.fresh(P.initial_rating)
        world = World(
            P,
            playing_ticks=60,
            zones=zones,
            stores=stores,
            suppliers=suppliers,
            balances=dict.fromkeys((f"T{i}" for i in range(8)), 100_000),
        )
        agents = {
            team: make(cls, seed + i)
            for i, (team, cls) in enumerate(zip(world.balance, OPPONENTS, strict=True))
        }
        result = run_auction(
            world, agents, FAST_RULES, random.Random(seed), strategy=strategy, reveal_game_length=False
        )
        assert sum(result.agent_errors.values()) == 0
        reserve = reservation_price(P.demand_elasticity_k, world.wholesale_mean)
        for team, agent in agents.items():
            mine = world.stores_of(team)
            assert 1 <= len(mine) <= FAST_RULES.max_stores_per_team, agent.name
            assert world.balance[team] >= 0
            assert all(s.price is not None and s.price > reserve for s in mine), (
                agent.name
            )  # no sale on tick 1


@each_class
def test_a_scarce_auction_among_copies_is_fought_within_the_rules(cls: type[BaseOpponent]) -> None:
    from spicebot.sim.auction import run_auction

    game_map = generate_map(
        dataclasses.replace(MapSpec.from_organizers(6), stores_per_player=1.0), random.Random(9)
    )
    zones, stores, suppliers = game_map.fresh(P.initial_rating)
    world = World(
        P,
        playing_ticks=60,
        zones=zones,
        stores=stores,
        suppliers=suppliers,
        balances=dict.fromkeys((f"T{i}" for i in range(6)), 100_000),
    )
    agents = {team: make(cls, i) for i, team in enumerate(world.balance)}
    result = run_auction(world, agents, FAST_RULES, random.Random(9), reveal_game_length=False)
    assert sum(result.agent_errors.values()) == 0
    assert all(s.owner is not None for s in world.stores.values())  # nothing is left on the table
    assert min(world.balance.values()) >= 0


@each_class
def test_in_a_game_too_short_to_trade_it_still_takes_a_store_for_a_token(cls: type[BaseOpponent]) -> None:
    """Ten announced ticks allow no delivery: a store earns nothing, but a team without one is not
    classified. Every strategy takes one for next to nothing and keeps its cash."""
    world = open_world(5, ticks=10)
    ids = sorted(world.stores)
    agent = make(cls)
    obs = auction_obs(world, "T0")
    assert obs.playing_ticks == 10 and agent.store_worth(obs, 500.0) == 0.0
    assert agent.auction_bid(obs, round_for(world, ids[0]), final=False) is None
    assert agent.auction_bid(obs, round_for(world, ids[0]), final=True) == RULES.min_bid
    topped = agent.auction_bid(obs, round_for(world, ids[0], high_bid=40, leader="T1"), final=True)
    assert topped == 41
    assert agent.auction_bid(obs, round_for(world, ids[0], high_bid=30_000, leader="T1"), final=True) is None
    world.stores[ids[1]].owner = "T0"  # with a store in hand it wants no second one
    owning = auction_obs(world, "T0", closed=((ids[1], 1),))
    assert agent.auction_bid(owning, round_for(world, ids[0]), final=True) is None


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
    agents: dict[str, Agent] = {"A": make(cls), **rivals(world, "B", "C")}
    late: list[SubmitContract] = []

    def watch(team: str, obs: Observation, actions: list[Action]) -> None:
        if team != "A":
            return
        if obs.tick >= 39:
            late.extend(a for a in actions if isinstance(a, SubmitContract))
        for a in actions:
            if isinstance(a, SubmitContract):
                assert 2 <= a.duration <= world.max_duration
                assert obs.tick + a.duration <= 41  # at most one tick beyond the end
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
def test_every_customer_is_served_and_nothing_is_wasted_under_the_announced_rules(
    cls: type[BaseOpponent],
) -> None:
    """Every strategy keeps its stores fully served: a short shelf is priced up, an empty one closed."""
    world = duo()
    agent = make(cls)
    agents: dict[str, Agent] = {"A": agent, **rivals(world, "B", "C")}
    reports = run(world, agents, 45)
    unserved = [
        (r.tick, sid) for r in reports for sid in (1, 3) if r.stores[sid].sold < r.stores[sid].willing
    ]
    assert unserved == []
    assert sum(r.stores[sid].sold for r in reports for sid in (1, 3)) > 0
    assert sum(r.stores[sid].wasted for r in reports for sid in (1, 3)) == 0
    assert world.score("A") > 100_000
    assert (
        agent.demand_scale == 1.0 and agent.reserve_seen is None
    )  # forecasts were exact: nothing to correct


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


@each_class
def test_demand_far_above_the_announced_one_is_followed_by_supply(cls: type[BaseOpponent]) -> None:
    """Told a demand per customer far below the true one, shelves sell out; supply has to grow
    until customers are served again."""
    world = duo(ticks=80)
    wrong = dataclasses.replace(P, demand_per_customer=0.6 * P.demand_per_customer)
    agent = make(cls)
    reports = run(world, {"A": agent, **rivals(world, "B", "C")}, 40, beliefs={"A": wrong})
    assert agent.demand_scale > 1.3
    late = reports[-10:]
    served = sum(r.stores[sid].sold for r in late for sid in (1, 3))
    wanted = sum(r.stores[sid].willing for r in late for sid in (1, 3))
    assert served >= 0.9 * wanted > 0


# ---------------------------------------------------------------- shared arithmetic


def paired_zones(owners: Mapping[int, str], ticks: int = 60) -> World:
    """Three equal zones of two stores each; ``owners`` says who already holds what."""
    return World(
        P,
        playing_ticks=ticks,
        zones=[Zone(1, "One", 400, (1, 2)), Zone(2, "Two", 400, (3, 4)), Zone(3, "Three", 400, (5, 6))],
        stores=[Store(i, f"S{i}", 400, owners.get(i), 3.0) for i in range(1, 7)],
        suppliers=[Supplier(1, "s", 20, 5000)],
        balances=dict.fromkeys(("A", "B", "C"), 100_000),
    )


def test_expected_customers_count_owned_rivals_fully_and_unsold_ones_by_their_odds() -> None:
    world = paired_zones({3: "B"})
    agent = make(ZoneDiversifier)
    obs = auction_obs(world, "A", closed=((3, 5_000),))
    # Five stores left for the five slots still open: each of them will find an owner.
    assert agent.owner_odds(obs) == 1.0
    assert agent.round_customers(obs, round_for(world, 4)) == 200.0  # shares zone Two with B
    assert agent.round_customers(obs, round_for(world, 1)) == 200.0  # its neighbour is sure to be sold
    assert agent.average_customers(obs) == 200.0
    crowded = paired_zones({3: "B", 4: "B", 5: "C", 6: "C"})
    late = auction_obs(crowded, "A", closed=((3, 1), (4, 1), (5, 1), (6, 1)))
    assert agent.owner_odds(late) == 1.0  # two stores left, two slots (ours)
    world.balance.pop("C")
    thin = auction_obs(world, "A", closed=((3, 5_000),))  # five stores for three open slots
    assert thin.team_count == 2 and agent.owner_odds(thin) == pytest.approx(3 / 5)
    assert agent.round_customers(thin, round_for(world, 1)) == pytest.approx(400 / 1.6)
    # A store whose zones are unknown counts as an average one.
    nameless = RoundInfo(9, "?", None, None, (), 0, None, 0)
    assert agent.round_customers(obs, nameless) == agent.average_customers(obs)


def test_hidden_membership_counts_the_stores_not_seen_yet_as_an_average_zones_share() -> None:
    world = paired_zones({})
    full = auction_obs(world, "A")
    seen = {1}
    stores = {
        k: v if k in seen else dataclasses.replace(v, zone_ids=None, capacity=None)
        for k, v in full.stores.items()
    }
    zones = {
        k: dataclasses.replace(z, store_ids=tuple(i for i in z.store_ids if i in seen), complete=False)
        for k, z in full.zones.items()
    }
    blind = dataclasses.replace(full, stores=stores, zones=zones)
    agent = make(KellyBidder)
    # Five stores unseen, one zone per store, three zones: 5/3 rivals expected beside store 1.
    assert agent.zones_per_store(blind) == 1.0
    assert agent.round_customers(blind, round_for(world, 1)) == pytest.approx(400 / (1 + 5 / 3))
    assert agent.round_customers(full, round_for(world, 1)) == pytest.approx(400 / 2)


def test_the_store_that_can_still_be_had_for_nothing_sets_what_a_store_is_worth_paying_for() -> None:
    world = World(
        P,
        playing_ticks=60,
        zones=[Zone(1, "Big", 900, (1, 2)), Zone(2, "Small", 150, (3, 4)), Zone(3, "Mid", 400, (5, 6))],
        stores=[Store(i, f"S{i}", 400, None, 3.0) for i in range(1, 7)],
        suppliers=[Supplier(1, "s", 20, 5000)],
        balances=dict.fromkeys(("A", "B", "C"), 100_000),
    )
    agent = make(ZoneDiversifier)
    obs = auction_obs(world, "A")
    # Six stores for six slots: all will be owned, and the worst of them is what is left for the last slot.
    assert agent.customers_to_come(obs) == [450.0, 450.0, 200.0, 200.0, 75.0, 75.0]
    assert agent.fallback_customers(obs, 0) == 75.0
    big, small = (agent.limit(obs, round_for(world, sid), 0, 100_000) for sid in (1, 3))
    assert small == 0.0 and big > 10_000  # the small-zone store is not worth a bid while others remain
    short = dataclasses.replace(obs, team_count=7)  # seven teams: stores are short now
    assert agent.fallback_customers(short, 0) == 0.0 and agent.squeeze(short) > 0.5
    assert agent.limit(short, round_for(world, 3), 0, 100_000) > 30_000  # any store will do


def test_the_long_run_price_gives_up_margin_only_where_and_while_it_buys_customers() -> None:
    world = duo(ticks=300)
    agent = make(ZoneDiversifier)
    obs = observe(world, "A", auction=RULES)
    shop = shop_of(agent, obs, 1)
    best = agent.myopic_price(shop)
    assert best == round((shop.reserve + shop.cost) / 2)
    assert 0.0 < shop.share < 1.0
    assert agent.long_run_price(obs, shop, 0.0) == best  # nothing left to win: the one-tick price
    assert agent.long_run_price(obs, shop, 20.0) < best
    floor = best - agent.max_discount * (shop.reserve - shop.cost) / 2
    assert agent.long_run_price(obs, shop, 5_000.0) == round(floor) > shop.cost  # bounded
    alone = dataclasses.replace(shop, share=1.0)
    top = dataclasses.replace(shop, rating=P.max_rating)
    assert agent.long_run_price(obs, alone, 300.0) == agent.long_run_price(obs, top, 300.0) == best


def test_contract_lengths_respect_an_announced_end_and_grow_again_past_a_mere_lower_bound() -> None:
    world = duo(ticks=47)  # contract limit 4; an unannounced length reads as "at least 40"
    agent = make(ZoneDiversifier)
    exact = observe(world, "A", auction=RULES)
    assert agent.horizon_cap(exact) == 4
    world.tick = 45
    assert agent.horizon_cap(observe(world, "A", auction=RULES)) == 3  # ends one tick after the game
    world.tick = 46
    assert agent.horizon_cap(observe(world, "A", auction=RULES)) is None
    bound = observe(world, "A", auction=RULES, reveal_game_length=False)
    assert bound.playing_ticks == 40 and not bound.playing_ticks_exact
    assert agent.horizon_cap(bound) == 4  # six ticks past the bound: the shortest length plus one
    world.tick = 39
    assert agent.horizon_cap(observe(world, "A", auction=RULES, reveal_game_length=False)) == 3


# ---------------------------------------------------------------- 1. Kelly bidder


def kelly_setting(ticks: int, paid: int) -> tuple[KellyBidder, Observation, RoundInfo]:
    world = open_world(5, ticks=ticks)
    ids = sorted(world.stores)
    closed = tuple((store_id, paid) for store_id in ids[:5])
    agent = make(KellyBidder)
    assert isinstance(agent, KellyBidder)
    return agent, auction_obs(world, "T0", closed=closed), round_for(world, ids[5])


def test_kelly_bids_only_at_the_final_call_and_follows_the_going_rate_per_customer() -> None:
    bids = {}
    for paid in (300, 3_000, 30_000):
        agent, obs, rnd = kelly_setting(300, paid)
        assert agent.auction_bid(obs, rnd, final=False) is None
        bids[paid] = agent.auction_bid(obs, rnd, final=True)
        samples = agent.rival_samples(obs, agent.round_customers(obs, rnd))
        assert len(samples) == 5 and min(samples) > 0
        assert bids[paid] is not None and bids[paid] > max(samples)  # it means to beat what rivals paid
    assert bids[300] < bids[3_000] < bids[30_000] <= 100_000  # type: ignore[operator]
    # Scaled to the store: the same prices paid for stores with twice the customers are half the rate.
    agent, obs, rnd = kelly_setting(300, 3_000)
    assert agent.rival_samples(obs, 100.0) == pytest.approx([s / 2 for s in agent.rival_samples(obs, 200.0)])


def test_kelly_never_stakes_what_leaves_its_expected_log_growth_negative() -> None:
    # Announced: 25 ticks. Contracts of two ticks deliver once, at double cost: a store earns little.
    agent, obs, rnd = kelly_setting(25, 30_000)
    customers = agent.round_customers(obs, rnd)
    worth = agent.store_worth(obs, customers)
    assert 0 < worth < 30_000
    bid = agent.auction_bid(obs, rnd, final=True)
    assert bid is None or bid < worth  # the going rate is more than the store can earn: not at that price
    # With the length unknown it reckons with every length of its prior, short ones included.
    world = open_world(5, ticks=300)
    hidden = auction_obs(world, "T0", reveal=False)
    assert hidden.playing_ticks is None
    assert [ticks for ticks, _ in agent.scenarios(hidden)] == [float(t) for t in agent.length_prior]
    assert sum(weight for _, weight in agent.scenarios(hidden)) == pytest.approx(1.0)
    stake = agent.auction_bid(hidden, round_for(world, 1), final=True)
    assert stake is not None
    worths = [
        (weight, agent.store_worth(hidden, agent.round_customers(hidden, round_for(world, 1)), ticks), 0.0)
        for ticks, weight in agent.scenarios(hidden)
    ]
    assert worths[0][1] == 0.0 and worths[-1][1] > 1_000_000  # worthless if short, a fortune if long
    assert agent.growth(stake, 100_000, worths) > 0.0
    assert agent.growth(100_000, 100_000, worths) == -math.inf  # all in loses everything in a short game


def test_kelly_win_chance_counts_the_prices_beaten_and_a_flat_guess() -> None:
    agent = make(KellyBidder)
    assert isinstance(agent, KellyBidder)
    assert agent.win_chance(50.0, [], 100.0) == pytest.approx(0.5)
    assert agent.win_chance(500.0, [], 100.0) == 1.0
    samples = [100.0, 200.0, 300.0]
    low, mid, high = (agent.win_chance(x, samples, 1_000.0) for x in (50.0, 250.0, 1_000.0))
    assert low == pytest.approx(0.05 / 4) and mid == pytest.approx(2.25 / 4) and high == 1.0


# ---------------------------------------------------------------- 2. minimax regret


def test_minimax_bids_halfway_between_the_visible_price_and_its_value() -> None:
    world = open_world()
    store_id = max(world.stores, key=lambda sid: sum(z.population for z in world.zones if sid in z.store_ids))
    agent = make(MinimaxRegret)
    obs = auction_obs(world, "T0")
    value = agent.limit(obs, round_for(world, store_id), 0, 100_000)
    assert value > 1_000
    opening = agent.auction_bid(obs, round_for(world, store_id), final=False)
    assert opening == math.ceil(value / 2)  # stated as soon as the round opens with nobody in it
    assert agent.auction_bid(obs, round_for(world, store_id), final=True) == opening
    seen = opening + 1_000
    assert agent.auction_bid(obs, round_for(world, store_id, high_bid=seen, leader="T1"), final=False) is None
    again = agent.auction_bid(obs, round_for(world, store_id, high_bid=seen, leader="T1"), final=True)
    assert again == math.ceil((value + seen) / 2) > seen
    beyond = round_for(world, store_id, high_bid=math.ceil(value), leader="T1")
    assert agent.auction_bid(obs, beyond, final=True) is None  # the price has reached its value


def test_minimax_keeps_only_the_hypotheses_its_sales_have_not_ruled_out() -> None:
    agent = make(MinimaxRegret)
    assert isinstance(agent, MinimaxRegret)
    announced = 60.0
    everything = agent.surviving(announced)
    assert everything[0][0] == pytest.approx(1 - agent.doubt)
    assert everything[-1][0] == pytest.approx(1 + agent.doubt)
    assert all(scale == 1.0 for _, scale in everything)

    def sold_share(price: int, multiple: float = 0.8, scale: float = 1.3) -> float:
        return scale * (1.0 - price / (multiple * announced))

    agent._exact = [(30, sold_share(30))]  # one price cannot tell a low ceiling from few customers
    one = agent.surviving(announced)
    assert len(one) > 3 and min(m for m, _ in one) < 0.8 < max(m for m, _ in one)
    agent._exact.append((36, sold_share(36)))  # a second price can
    two = agent.surviving(announced)
    assert two and all(abs(m - 0.8) <= 0.051 for m, _ in two)
    assert all(scale == pytest.approx(1.3, rel=0.15) for _, scale in two)
    assert (0.8, pytest.approx(1.3)) in [(round(m, 2), scale) for m, scale in two]
    agent._exact, agent._dead = [], 40.0  # a stocked shelf that sold nothing at 40
    assert max(m for m, _ in agent.surviving(announced)) <= 40.0 * (1 + agent.dead_slack) / announced
    agent._exact, agent._dead = [(30, sold_share(30)), (36, 0.0001)], None  # nothing fits
    assert agent.surviving(announced) == []


def test_minimax_price_is_least_wrong_over_the_hypotheses_and_exact_with_one() -> None:
    world = duo()
    agent = make(MinimaxRegret)
    assert isinstance(agent, MinimaxRegret)
    obs = observe(world, "A", auction=RULES)
    shop = shop_of(agent, obs, 1)
    announced = reservation_price(P.demand_elasticity_k, world.wholesale_mean)
    agent.alive = [(1.0, 1.0)]
    assert agent.robust_price(obs, shop) == pytest.approx((announced + shop.cost) / 2, abs=1)
    agent.alive = agent.surviving(announced)

    def worst(price: int) -> float:
        out = 0.0
        for multiple, scale in agent.alive:
            reserve = multiple * announced
            best = scale * (reserve - shop.cost) ** 2 / (4 * reserve)
            out = max(out, best - scale * max(0.0, 1 - price / reserve) * (price - shop.cost))
        return out

    chosen = agent.robust_price(obs, shop)
    assert chosen is not None
    assert worst(chosen) == min(worst(p) for p in range(math.ceil(shop.cost), math.ceil(1.5 * announced)))
    low = (min(m for m, _ in agent.alive) * announced + shop.cost) / 2
    high = (max(m for m, _ in agent.alive) * announced + shop.cost) / 2
    assert low < chosen < high  # between the best prices of its two extreme hypotheses
    # And it stocks nearer the largest demand its hypotheses give than the smallest.
    raw = sum(zone_pools(obs, 1) or [])
    wants = [raw * s * max(0.0, 1 - chosen / (m * announced)) for m, s in agent.alive]
    target = agent.supply_target(obs, shop, chosen)
    assert (min(wants) + max(wants)) / 2 < target <= min(shop.capacity, math.ceil(max(wants)))


@pytest.mark.parametrize("factor", [0.65, 1.35])
def test_minimax_finds_the_true_reservation_price_from_its_own_sales(factor: float) -> None:
    truth = dataclasses.replace(P, demand_elasticity_k=factor * P.demand_elasticity_k)
    world = duo(params=truth)
    agent = make(MinimaxRegret)
    assert isinstance(agent, MinimaxRegret)
    reports = run(world, {"A": agent, **rivals(world, "B", "C", share=0.7 * factor)}, 30, beliefs={"A": P})
    multiples = [multiple for multiple, _ in agent.alive]
    assert min(multiples) <= factor + 1e-9 <= max(multiples) + 0.051  # the truth has survived ...
    assert all(abs(multiple - factor) <= 0.2 for multiple in multiples)  # ... and what is far from it has not
    assert sum(r.stores[1].sold for r in reports[-8:]) > 0
    true_best = (factor * 3 * world.wholesale_mean + 18 * 6 / 5) / 2
    assert world.stores[1].price == pytest.approx(true_best, rel=0.25)


# ---------------------------------------------------------------- 3. PID controller


def test_pid_bid_pace_rises_while_it_is_behind_its_plan_and_falls_once_it_holds_a_store() -> None:
    world = open_world(5, teams=6)
    ids = sorted(world.stores)
    agent = make(PidController)
    assert isinstance(agent, PidController)
    paces, bids = [], []
    for done in range(0, 6):
        closed = tuple((store_id, 20_000) for store_id in ids[:done])
        obs = auction_obs(world, "T0", closed=closed)
        rnd = round_for(world, ids[done], round_id=done + 1)
        assert agent.auction_bid(obs, rnd, final=False) is None
        paces.append(agent.pace(obs, 0))
        bids.append(agent.auction_bid(obs, rnd, final=True))
    assert paces == sorted(paces) and paces[-1] > 1.5 * paces[0] > 0  # every lost round raises it
    assert agent.lag(auction_obs(world, "T0"), 0) > 0  # at the first round it is already a little behind
    world.stores[ids[0]].owner = "T0"
    closed = tuple((store_id, 20_000) for store_id in ids[:6])
    holding = auction_obs(world, "T0", closed=closed)
    assert agent.lag(holding, 1) < agent.lag(holding, 0)
    assert agent.pace(holding, 1) < paces[-1]


def test_pid_price_falls_with_too_much_stock_cover_and_rises_with_too_little() -> None:
    import copy

    world = duo()
    agent = make(PidController)
    assert isinstance(agent, PidController)
    run(world, {"A": agent, **rivals(world, "B", "C")}, 12)
    obs = observe(world, "A", auction=RULES)
    agent.digest(obs)
    shop = shop_of(agent, obs, 1)
    sales = agent.outcomes[1].sold
    assert sales > 0
    prices = {}
    for label, stock in (("empty", 0), ("on target", round(agent.cover_target * sales)), ("full", 4 * sales)):
        twin = copy.deepcopy(agent)
        twin._loops[1][0] = twin._loops[1][1] = 0.0  # no history: the proportional term alone
        prices[label] = twin.aim_price(obs, dataclasses.replace(shop, stock=stock))
    assert prices["empty"] > prices["on target"] > prices["full"]
    base = agent.long_run_price(obs, shop, agent.ticks_left(obs))
    assert base is not None
    assert prices["on target"] == pytest.approx(base, abs=2)
    assert prices["full"] >= math.floor(base * (1 - agent.price_band)) and prices["full"] > shop.cost
    assert prices["empty"] <= math.ceil(base * (1 + agent.price_band))


def test_pid_holds_stock_cover_near_its_target_with_a_steady_flow() -> None:
    world = duo(ticks=120)
    agent = make(PidController)
    orders: list[int] = []

    def watch(team: str, obs: Observation, actions: list[Action]) -> None:
        if team == "A" and obs.tick >= 30:
            orders.append(sum(1 for a in actions if isinstance(a, SubmitContract)))

    reports = run(world, {"A": agent, **rivals(world, "B", "C")}, 100, watch=watch)
    covers = []
    for sid in (1, 3):
        stock = 0
        for report in reports:
            tick = report.stores[sid]
            stock += tick.delivered - tick.sold
            if report.tick > 30 and tick.sold > 0:
                covers.append(stock / tick.sold)
    mean = sum(covers) / len(covers)
    assert 0.5 * agent.cover_target <= mean <= 2.0 * agent.cover_target
    assert max(covers) < 5.0
    assert sum(orders) < len(orders)  # the flow is steady: on most ticks nothing is ordered


# ---------------------------------------------------------------- 4. bandit pricer


def test_bandit_starts_from_the_models_forecast_and_tries_several_prices() -> None:
    world = duo()
    agent = make(BanditPricer, 3)
    assert isinstance(agent, BanditPricer)
    obs = observe(world, "A", auction=RULES)
    shop = shop_of(agent, obs, 1)
    means, weights = agent.belief(obs, shop)
    assert agent.arms[agent.favourite(obs, shop)] == 1.0  # the model's own best price
    assert means[agent.arms.index(1.0)] == pytest.approx(1.0) and max(means) <= 1.0 + 1e-9
    assert len(set(weights)) == 1
    played: list[int] = []

    def watch(team: str, o: Observation, actions: list[Action]) -> None:
        if team == "A" and 1 in agent.played:
            played.append(agent.played[1])

    reports = run(world, {"A": agent, **rivals(world, "B", "C")}, 40, watch=watch)
    assert len(set(played)) >= 3  # it explores ...
    near = [index for index in played if 0.8 <= agent.arms[index] <= 1.2]
    assert len(near) > 0.8 * len(played)  # ... where the model says the profit is
    assert all(r.stores[1].sold == r.stores[1].willing for r in reports)
    _, after = agent.belief(obs, shop)
    assert max(after) > weights[0]  # played arms are known better than before


def test_bandit_is_reproducible_from_its_generator() -> None:
    def decisions(seed: int) -> list[list[Action]]:
        world = duo()
        out: list[list[Action]] = []
        run(
            world,
            {"A": make(BanditPricer, seed), **rivals(world, "B", "C")},
            15,
            watch=lambda t, o, a: out.append(a) if t == "A" else None,
        )
        return out

    assert decisions(1) == decisions(1)
    assert decisions(1) != decisions(2)


def test_bandit_unlearns_a_wrong_model_from_the_rewards_it_collects() -> None:
    # Customers pay only two thirds of what the announced model says: the best price is far lower.
    truth = dataclasses.replace(P, demand_elasticity_k=P.demand_elasticity_k * 2 / 3)
    world = duo(ticks=120, params=truth)
    agent = make(BanditPricer, 1)
    assert isinstance(agent, BanditPricer)
    reports = run(world, {"A": agent, **rivals(world, "B", "C", share=0.45)}, 100, beliefs={"A": P})
    obs = observe(world, "A", auction=RULES, beliefs=P)
    for sid in (1, 3):
        favourite = agent.arms[agent.favourite(obs, shop_of(agent, obs, sid))]
        assert favourite < 1.0  # no longer the model's price
        price, _ = agent.reference(obs, shop_of(agent, obs, sid))
        assert favourite * price < truth.demand_elasticity_k * world.wholesale_mean  # a price people pay
    assert sum(r.stores[1].sold for r in reports[-20:]) > 0
    assert world.score("A") > 100_000


# ---------------------------------------------------------------- 5. zone diversifier


def test_diversifier_counts_only_the_customers_a_store_adds_to_what_it_holds() -> None:
    world = paired_zones({1: "A", 3: "B"})
    world.zones[1].population = 600  # zone Two is the big one
    agent = make(ZoneDiversifier)
    assert isinstance(agent, ZoneDiversifier)
    obs = auction_obs(world, "A", closed=((1, 5_000), (3, 5_000)))
    added = {sid: agent.added_customers(obs, round_for(world, sid)) for sid in (2, 4, 5)}
    # Store 2 stands in the zone it already has to itself: every customer there is its own already.
    assert added == {2: 0.0, 4: 300.0, 5: 200.0}
    assert agent.round_customers(obs, round_for(world, 2)) == 200.0  # what a team that is not there counts
    assert agent.auction_bid(obs, round_for(world, 2), final=True) is None
    assert agent.auction_bid(obs, round_for(world, 4), final=False) is None  # only at the final call
    fresh = agent.auction_bid(obs, round_for(world, 4), final=True)
    assert fresh is not None and fresh > 1_000
    # For B it is the other way round: store 4 would only split its own zone.
    theirs = auction_obs(world, "B", closed=((1, 5_000), (3, 5_000)))
    rival = make(ZoneDiversifier)
    assert isinstance(rival, ZoneDiversifier)
    assert rival.added_customers(theirs, round_for(world, 4)) == 0.0
    assert rival.added_customers(theirs, round_for(world, 2)) == 200.0


def test_diversifier_counts_both_zones_of_a_store_and_a_round_it_leads_as_its_own() -> None:
    world = World(
        P,
        playing_ticks=60,
        zones=[Zone(1, "One", 400, (1, 2)), Zone(2, "Two", 300, (2, 3)), Zone(3, "Three", 500, (4, 5))],
        stores=[Store(i, f"S{i}", 400, None, 3.0) for i in range(1, 6)],
        suppliers=[Supplier(1, "s", 20, 5000)],
        balances=dict.fromkeys(("A", "B", "C"), 100_000),
    )
    agent = make(ZoneDiversifier)
    assert isinstance(agent, ZoneDiversifier)
    obs = auction_obs(world, "A")
    assert agent.owner_odds(obs) == 1.0
    assert agent.added_customers(obs, round_for(world, 2)) == 400 / 2 + 300 / 2  # both of its zones count
    # In a parallel batch it leads the round of store 1: store 2 then adds only its second zone.
    batch = (round_for(world, 1, high_bid=900, leader="A", round_id=1), round_for(world, 2, round_id=2))
    leading = auction_obs(world, "A", open_rounds=batch)
    assert agent.added_customers(leading, batch[1]) == pytest.approx(300 / 2)


def test_diversifier_splits_every_order_over_several_suppliers() -> None:
    world = duo()
    agent = make(ZoneDiversifier)
    assert isinstance(agent, ZoneDiversifier)
    orders: list[SubmitContract] = []
    run(
        world,
        {"A": agent, **rivals(world, "B", "C")},
        1,
        watch=lambda t, o, a: orders.extend(x for x in a if t == "A" and isinstance(x, SubmitContract)),
    )
    assert orders
    for store_id in (1, 3):
        long = [o for o in orders if o.store_id == store_id and o.duration == max(x.duration for x in orders)]
        total = sum(o.qty for o in long)
        assert len({o.supplier_id for o in long}) >= 2
        assert max(o.qty for o in long) <= math.ceil(agent.supplier_part * total)
    # With a single supplier on the map everything goes there: a full shelf beats a principle.
    lone = duo()
    for supplier_id in (2, 3):
        del lone.suppliers[supplier_id]
    lone.suppliers[1].capacity = 5_000
    single = make(ZoneDiversifier)
    obs = observe(lone, "A", auction=RULES)
    shop = shop_of(single, obs, 1)
    aim = single.aim_price(obs, shop)
    assert aim is not None
    placed = [a for a in single.actions(obs) if isinstance(a, SubmitContract)]
    assert placed and {o.supplier_id for o in placed} == {1}
    lasting = sum(o.qty for o in placed if o.store_id == 1 and o.duration > single.min_duration)
    assert lasting == single.supply_target(obs, shop, aim) > 0


# ---------------------------------------------------------------- 6. supply ladder


def test_ladder_opens_a_round_with_a_firm_bid_and_offers_its_limit_at_the_final_call() -> None:
    world = open_world()
    store_id = max(world.stores, key=lambda sid: sum(z.population for z in world.zones if sid in z.store_ids))
    agent = make(SupplyLadder)
    assert isinstance(agent, SupplyLadder)
    obs = auction_obs(world, "T0")
    limit = agent.limit(obs, round_for(world, store_id), 0, 100_000)
    assert limit > 1_000
    opening = agent.auction_bid(obs, round_for(world, store_id), final=False)
    assert opening == int(agent.opening * limit)  # it does not wait for the last moment
    entered = round_for(world, store_id, high_bid=opening + 1, leader="T1")
    assert agent.auction_bid(obs, entered, final=False) is None  # somebody is in: it keeps quiet ...
    assert agent.auction_bid(obs, entered, final=True) == int(limit)  # ... until the final call
    assert (
        agent.auction_bid(obs, round_for(world, store_id, high_bid=int(limit), leader="T1"), final=True)
        is None
    )


def test_ladder_pays_a_premium_at_the_cheap_suppliers_and_staggers_a_large_order() -> None:
    world = duo(ticks=200, balance=400_000)  # contracts of up to 20 ticks, and the cash for them
    agent = make(SupplyLadder)
    assert isinstance(agent, SupplyLadder)
    orders = [a for a in agent.actions(observe(world, "A", auction=RULES)) if isinstance(a, SubmitContract)]
    rungs = sorted(
        (o for o in orders if o.store_id == 1 and o.duration > agent.min_duration), key=lambda o: -o.duration
    )
    assert [o.duration for o in rungs] == [20, 13, 7]  # the whole length, two thirds, one third
    assert max(o.qty for o in rungs) - min(o.qty for o in rungs) <= 1
    for order in orders:
        listed = world.suppliers[order.supplier_id].price
        cheap = listed <= 18 * (1 + agent.cheap_band)
        assert order.price == listed + (max(1, round(agent.premium * listed)) if cheap else 0)
    assert any(o.supplier_id == 1 for o in orders)
    assert agent.entry_price(observe(world, "A", auction=RULES)) == 19.0  # and it reckons with what it pays
    # A top-up of a store that is already supplied is one contract, not another ladder.
    assert apply(world, "A", orders) == []
    world.step()
    obs = observe(world, "A", auction=RULES)
    shop = shop_of(agent, obs, 1)
    one = agent.place(obs, shop, 12, 50_000, {}, {}, 0.5, None)
    assert len(one) == 1 and one[0].qty == 12 and one[0].duration == 20


def test_ladder_prices_to_sell_what_is_contracted_to_arrive() -> None:
    world = duo(ticks=200)
    agent = make(SupplyLadder)
    assert isinstance(agent, SupplyLadder)
    reports = run(world, {"A": agent, **rivals(world, "B", "C")}, 40)
    obs = observe(world, "A", auction=RULES)
    for sid in (1, 3):
        shop = shop_of(agent, obs, sid)
        best = agent.long_run_price(obs, shop, agent.ticks_left(obs))
        assert best is not None
        plain = agent.demand(shop, best)
        # It holds more supply than the demand at its long-run price ...
        assert agent.supply_target(obs, shop, best) == math.ceil(agent.hold_factor * plain)
        assert shop.pipeline > plain
        # ... and charges less than that price, so that customers take all of it.
        assert math.ceil(shop.cost * (1 + agent.floor_margin)) <= world.stores[sid].price < best  # type: ignore[operator]
        sold = [r.stores[sid].sold for r in reports[-5:]]
        assert min(sold) > plain
        assert all(r.stores[sid].sold == r.stores[sid].willing for r in reports)
    assert sum(r.stores[sid].wasted for r in reports for sid in (1, 3)) == 0
    ends = {c.end_tick for c in obs.contracts if c.store_id == 1}
    assert len(ends) >= 3  # its supply comes up for renewal a part at a time


# ---------------------------------------------------------------- 7. tit for tat


def test_tit_for_tat_reads_what_its_rivals_charge_and_leaves_dearer_rivals_in_peace() -> None:
    world = duo(ticks=200)
    agent = make(TitForTat)
    assert isinstance(agent, TitForTat)
    keepers = rivals(world, "B", "C", share=0.75)
    asked = next(iter(keepers.values())).price  # type: ignore[attr-defined]
    reports = run(world, {"A": agent, **keepers}, 20)
    obs = observe(world, "A", auction=RULES)
    for sid in (1, 3):
        feud = agent.feuds[sid]
        assert feud.rivals == pytest.approx(asked, rel=0.05)  # read from its own rating, nothing else
        assert feud.strikes == 0 and feud.level is None and feud.war_until < 0
        shop = shop_of(agent, obs, sid)
        best = agent.myopic_price(shop)
        assert best is not None and best < asked
        assert world.stores[sid].price == pytest.approx(best, abs=1)  # the one-tick profit price
    assert all(r.stores[sid].sold == r.stores[sid].willing for r in reports for sid in (1, 3))


def test_tit_for_tat_answers_an_undercut_with_a_deeper_one_then_climbs_back() -> None:
    world = duo(ticks=200)
    agent = make(TitForTat)
    assert isinstance(agent, TitForTat)
    keepers = rivals(world, "B", "C", share=0.55)
    cheap = next(iter(keepers.values())).price  # type: ignore[attr-defined]
    prices: list[int] = []

    def watch(team: str, obs: Observation, actions: list[Action]) -> None:
        if team == "A" and obs.tick >= 2:
            prices.append(world.stores[1].price or 0)

    run(world, {"A": agent, **keepers}, 9, watch=watch)
    obs = observe(world, "A", auction=RULES)
    shop = shop_of(agent, obs, 1)
    nice = agent.myopic_price(shop)
    assert nice is not None and cheap < nice * (1 - agent.tolerance)  # they sell well below its price
    feud = agent.feuds[1]
    assert feud.strikes == 1 and feud.rivals == pytest.approx(cheap, rel=0.05)
    floor = math.ceil(shop.cost * (1 + agent.floor_margin))
    assert floor <= world.stores[1].price < cheap  # type: ignore[operator]
    assert world.stores[1].price >= math.floor(cheap * (1 - agent.undercut) ** 2)  # one step below, no more
    # The war runs its time, then it climbs; the rivals have not moved, so the climb is undercut:
    # the second war lasts twice as long.
    first_war = feud.war_until
    run(world, {"A": agent, **keepers}, 6, watch=watch)
    assert feud.strikes == 2 and feud.war_until - 12 >= first_war
    assert max(prices) < nice and min(prices[1:]) >= floor
    # Now the rivals give in. Once the war has run out it is back at its own price, and stays there.
    for keeper in keepers.values():
        keeper.price = round(1.4 * cheap)  # type: ignore[attr-defined]
    run(world, {"A": agent, **keepers}, 30)
    final = shop_of(agent, observe(world, "A", auction=RULES), 1)
    assert feud.level is None and feud.strikes == 2
    assert world.stores[1].price == agent.myopic_price(final)


def test_tit_for_tat_never_cuts_first_and_never_goes_below_its_floor() -> None:
    world = duo(ticks=600)
    agent = make(TitForTat)
    assert isinstance(agent, TitForTat)
    obs = observe(world, "A", auction=RULES)
    shop = shop_of(agent, obs, 1)
    assert agent.rating_discount(obs, shop, 600.0) == 0.0  # however long the game: no price cut of its own
    assert agent.aim_price(obs, shop) == agent.myopic_price(shop)
    dumping = Outcome(1, 40, 100, 80, 80, 300, 3.0, 2.99, shop.cost)  # sold out of nothing, rating fell
    reading = agent.read_rivals(obs, shop, dumping)
    assert reading is not None and reading < 40
    agent.outcomes = {1: dataclasses.replace(dumping, rating_after=2.5)}  # an absurd reading: far below cost
    war = agent.aim_price(obs, shop)
    assert war == math.ceil(shop.cost * (1 + agent.floor_margin))
    assert agent.feuds[1].strikes == 1
    silent = dataclasses.replace(dumping, sold=0)
    assert agent.read_rivals(obs, shop, silent) is None  # nothing sold: the rating says nothing
    capped = dataclasses.replace(dumping, rating_after=P.max_rating)
    assert agent.read_rivals(obs, shop, capped) is None  # a rating at its bound hides the price term


# ---------------------------------------------------------------- 8. scoreboard gambler


def test_gambler_sizes_its_bid_from_the_purses_of_the_rivals_that_can_still_bid() -> None:
    world = open_world(5, teams=5)
    ids = sorted(world.stores)
    store_id = max(ids[4:], key=lambda sid: sum(z.population for z in world.zones if sid in z.store_ids))
    rnd = round_for(world, store_id)
    agent = make(ScoreboardGambler)
    assert isinstance(agent, ScoreboardGambler)
    start = auction_obs(world, "T0")
    assert agent.auction_bid(start, rnd, final=False) is None  # it watches, and bids at the final call
    assert agent.richest_rival(start) == 100_000
    limit = agent.limit(start, rnd, 0, 100_000)
    first = agent.auction_bid(start, rnd, final=True)
    guess = 100_000 * agent.opening_share * agent.quality(start, rnd) * (1 + agent.step) + 1
    assert first == int(min(limit, guess))

    # Two rounds close: the winners paid a tenth and a twentieth of their cash.
    for winner, sold, price in (("T1", ids[0], 10_000), ("T2", ids[1], 5_000)):
        world.stores[sold].owner = winner
        world.balance[winner] -= price
    after = auction_obs(world, "T0", closed=((ids[0], 10_000), (ids[1], 5_000)))
    bid = agent.auction_bid(after, rnd, final=True)
    assert agent._paid_shares == [0.1, 0.05]
    expected = 100_000 * 0.1 * agent.quality(after, rnd) * (1 + agent.step) + 1
    assert bid == int(min(agent.limit(after, rnd, 0, 100_000), expected)) < first  # type: ignore[operator]
    shown = agent.auction_bid(after, round_for(world, store_id, high_bid=bid + 500, leader="T3"), final=True)  # type: ignore[operator]
    assert shown == bid + 501  # somebody showed more than it expected: one credit above, within its limit

    # Rivals that are full or broke cannot outbid it: one credit more than the richest can pay is enough.
    world.stores[ids[2]].owner = world.stores[ids[3]].owner = "T3"  # T3 holds the cap
    world.balance.update({"T1": 700, "T2": 300, "T3": 90_000, "T4": 450})
    late = auction_obs(world, "T0", closed=tuple((sid, 1_000) for sid in ids[:4]))
    assert agent.richest_rival(late) == 700
    cheap = agent.auction_bid(late, rnd, final=True)
    assert cheap is not None and 0 < cheap < 701  # what such rivals stake, not what the store is worth
    assert agent.auction_bid(late, round_for(world, store_id, high_bid=650, leader="T1"), final=True) == 651
    assert agent.auction_bid(late, round_for(world, store_id, high_bid=700, leader="T1"), final=True) == 701


def test_gambler_takes_more_risk_the_further_behind_it_is() -> None:
    world = duo(ticks=300)
    obs = observe(world, "A", auction=RULES)

    def placed(scores: Mapping[str, int]) -> ScoreboardGambler:
        agent = make(ScoreboardGambler)
        assert isinstance(agent, ScoreboardGambler)
        rows = tuple(sorted((Standing(t, s, s, 0, None) for t, s in scores.items()), key=lambda r: -r.score))
        for _ in range(40):
            agent.before_plan(dataclasses.replace(obs, standings=rows))
        return agent

    leader = placed({"A": 300_000, "B": 120_000, "C": 110_000})
    middle = placed({"A": 115_000, "B": 120_000, "C": 110_000})
    last = placed({"A": 100_000, "B": 120_000, "C": 110_000})
    assert leader.behind < 0.01 and middle.behind == pytest.approx(0.5, abs=0.01) and last.behind > 0.99
    assert make(ScoreboardGambler).behind == 0.5  # no standings yet: neither bold nor careful
    shop = shop_of(leader, obs, 1)
    prices = [agent.aim_price(obs, shop) for agent in (leader, middle, last)]
    assert prices[0] > prices[1] >= prices[2]  # type: ignore[operator]  # behind: margin for rating
    assert prices[0] <= leader.myopic_price(shop)  # type: ignore[operator]
    lengths = [agent.contract_length(obs, shop, 10, 10**9, 20) for agent in (leader, middle, last)]
    assert lengths == [15, 22, 30]  # ahead: half the longest contract; last: the longest
    buffers = [agent.buffer_units(shop, 100) for agent in (leader, middle, last)]
    assert buffers == sorted(buffers, reverse=True) and buffers[0] > buffers[2]
    for agent in (leader, last):
        agent.buy(obs, [], set())
    assert leader.cash_share == pytest.approx(leader.cash_range[0], abs=0.01)
    assert last.cash_share == pytest.approx(last.cash_range[1], abs=0.01)


def test_gambler_rank_is_smoothed_so_that_one_reshuffle_changes_little() -> None:
    world = duo()
    obs = observe(world, "A", auction=RULES)
    agent = make(ScoreboardGambler)
    assert isinstance(agent, ScoreboardGambler)
    rows = (
        Standing("B", 200_000, 0, 0, None),
        Standing("C", 150_000, 0, 0, None),
        Standing("A", 90_000, 0, 0, None),
    )
    agent.before_plan(dataclasses.replace(obs, standings=rows))
    assert agent.behind == pytest.approx(0.5 + agent.smoothing * 0.5)
    agent.before_plan(dataclasses.replace(obs, standings=()))  # no standings: nothing changes
    assert agent.behind == pytest.approx(0.5 + agent.smoothing * 0.5)
