"""The "traders" group of simulated opponents: legality in whole games, the auction policy they
share, and for each of them the behaviour that sets it apart."""

from __future__ import annotations

import dataclasses
import math
import random
import statistics
import time
from collections.abc import Callable, Mapping, Sequence

import pytest

from conftest import make_settings
from sim_harness import DEFAULT_PARAMS, DEFAULT_RULES, auction_observation, play, random_world, round_for
from spicebot.core.model import (
    Action,
    Agent,
    CancelContract,
    ContractInfo,
    Observation,
    SetPrice,
    SubmitContract,
)
from spicebot.rules.engine import ACTIVE, CANCELLED, EXPIRED, QUEUED, Store, Supplier, TickReport, World, Zone
from spicebot.rules.formulas import GameParams, reservation_price
from spicebot.sim.adapter import apply, observe
from spicebot.sim.opponents import traders
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.sim.opponents.traders import (
    BUILD,
    HARVEST,
    OPPONENTS,
    PROFIT,
    Conservative,
    EfficiencyMaximizer,
    MarginMaximizer,
    PhaseSwitcher,
    RatingBuilder,
    RiskManager,
    SellThroughGreedy,
    Stochastic,
    Trader,
)
from spicebot.strategy.baseline import BaselineAgent, BaselineConfig
from spicebot.strategy.forecast import best_price, zone_pools

P = DEFAULT_PARAMS
RULES = DEFAULT_RULES
START = RULES.starting_balance
CFG = BaselineConfig.from_strategy(make_settings(profile="simulation").strategy)
#: (seed, teams, ticks) of the random worlds every opponent plays whole games on.
WORLDS = [(31, 4, 40), (32, 5, 60), (33, 6, 80)]
#: The share of spendable cash each opponent bids with (the stochastic one draws its own per round).
SHARES = {
    Conservative: 0.10,
    MarginMaximizer: 0.30,
    RatingBuilder: 0.40,
    SellThroughGreedy: 0.20,
    RiskManager: 0.15,
    EfficiencyMaximizer: 0.25,
    PhaseSwitcher: 0.30,
}


def by_name(cls: type[BaseOpponent]) -> str:
    return cls.name


def make(cls: type[Trader], seed: object = 0) -> Trader:
    return cls(random.Random(str(seed)))


def split(actions: Sequence[Action]) -> tuple[list[CancelContract], list[SetPrice], list[SubmitContract]]:
    return (
        [a for a in actions if isinstance(a, CancelContract)],
        [a for a in actions if isinstance(a, SetPrice)],
        [a for a in actions if isinstance(a, SubmitContract)],
    )


def town(
    *,
    ticks: int = 60,
    owners: tuple[str | None, str | None] = ("A", "B"),
    population: int = 400,
    balance: int = START,
    shelves: tuple[int, int] = (400, 400),
    params: GameParams = P,
) -> World:
    """One zone, two stores, three suppliers with room to spare (reservation price 62)."""
    return World(
        params,
        playing_ticks=ticks,
        zones=[Zone(1, "Town", population, (1, 2))],
        stores=[Store(i + 1, f"S{i + 1}", shelves[i], owners[i], params.initial_rating) for i in range(2)],
        suppliers=[Supplier(1, "cheap", 18, 400), Supplier(2, "mid", 20, 600), Supplier(3, "dear", 24, 900)],
        balances={"A": balance, "B": balance},
    )


def reserve(world: World) -> float:
    return reservation_price(world.params.demand_elasticity_k, world.wholesale_mean)


@dataclasses.dataclass(slots=True)
class Step:
    """One tick of a game played by hand: what each team saw and did, and what the tick brought."""

    tick: int
    seen: dict[str, Observation]
    done: dict[str, list[Action]]
    report: TickReport


def run(
    world: World,
    agents: Mapping[str, Agent],
    *,
    ticks: int | None = None,
    reveal: bool = True,
    beliefs: GameParams | None = None,
    after_actions: Callable[[World, str], None] | None = None,
) -> list[Step]:
    """Play ``ticks`` ticks (default: to the end), refusing any action the rules reject."""
    log: list[Step] = []
    while not world.finished and (ticks is None or len(log) < ticks):
        seen: dict[str, Observation] = {}
        done: dict[str, list[Action]] = {}
        for team, agent in agents.items():
            obs = observe(world, team, auction=RULES, reveal_game_length=reveal, beliefs=beliefs)
            actions = list(agent.actions(obs))
            assert sum(a.cost for a in actions if isinstance(a, SubmitContract)) <= obs.balance
            assert apply(world, team, actions) == [], (team, world.tick)
            seen[team], done[team] = obs, actions
            if after_actions is not None:
                after_actions(world, team)
        log.append(Step(world.tick + 1, seen, done, world.step()))
    return log


def shelf_after(obs: Observation, actions: Sequence[Action], store_id: int) -> int:
    """Stock the store will have when customers arrive next tick, given this decision's cancellations."""
    gone = {a.contract_id for a in actions if isinstance(a, CancelContract)}
    arriving = sum(c.qty for c in obs.contracts if c.store_id == store_id and c.active and c.id not in gone)
    own = obs.own[store_id]
    return min(own.capacity, own.stock + arriving)


def price_after(obs: Observation, actions: Sequence[Action], store_id: int) -> int | None:
    """The store's price in force after this decision."""
    for action in actions:
        if isinstance(action, SetPrice) and action.store_id == store_id:
            return action.price
    return obs.own[store_id].price


# ---------------------------------------------------------------- the group


def test_the_group_is_eight_opponents_with_distinct_names() -> None:
    assert [cls.name for cls in OPPONENTS] == [
        "conservative",
        "margin_maximizer",
        "rating_builder",
        "sell_through_greedy",
        "risk_manager",
        "efficiency_maximizer",
        "stochastic",
        "phase_switcher",
    ]
    for cls in OPPONENTS:
        assert issubclass(cls, BaseOpponent)
        assert cls.description and "\n" not in cls.description and len(cls.description) < 110
        assert make(cls).name == cls.name
    assert all(cls.bid_share == share for cls, share in SHARES.items())


# ---------------------------------------------------------------- whole games


@pytest.mark.parametrize("cls", OPPONENTS, ids=by_name)
@pytest.mark.parametrize(("seed", "teams", "ticks"), WORLDS)
def test_whole_games_among_its_own_kind_are_legal_and_profitable(
    cls: type[Trader], seed: int, teams: int, ticks: int
) -> None:
    world = random_world(seed, teams=teams, ticks=ticks)
    agents = {team: make(cls, f"{seed}/{team}") for team in world.balance}
    result = play(world, agents, seed=seed, reveal_game_length=bool(seed % 2))
    assert world.finished
    assert result.rejected_total == 0, result.rejected
    assert result.overspend == []
    # Every team was handed two stores for free: even the clumsiest of them must end above its cash.
    assert statistics.mean(result.scores.values()) > START


@pytest.mark.parametrize("cls", OPPONENTS, ids=by_name)
@pytest.mark.parametrize(("seed", "teams", "ticks"), WORLDS)
def test_whole_games_mixed_with_the_baseline_are_legal(
    cls: type[Trader], seed: int, teams: int, ticks: int
) -> None:
    world = random_world(seed, teams=teams, ticks=ticks)
    agents: dict[str, Agent] = {
        team: make(cls, f"{seed}/{team}") if i % 2 else BaselineAgent(CFG)
        for i, team in enumerate(world.balance)
    }
    result = play(world, agents, seed=seed, reveal_game_length=not seed % 2)
    assert world.finished
    assert result.rejected_total == 0, result.rejected
    assert result.overspend == []
    ours = [result.scores[team] for i, team in enumerate(world.balance) if i % 2]
    assert statistics.mean(ours) > START


# ---------------------------------------------------------------- auction: rules every opponent keeps


@pytest.mark.parametrize("cls", OPPONENTS, ids=by_name)
def test_auction_stays_out_when_leading_at_the_cap_or_without_rules(cls: type[Trader]) -> None:
    world = random_world(41, teams=4, owned=False)
    first, second, third = sorted(world.stores)[:3]
    full = random_world(41, teams=4, owned=False)
    full.stores[first].owner = full.stores[second].owner = "T0"  # the cap is two stores per team
    for seed in range(6):
        for final in (False, True):
            bot = make(cls, seed)
            obs = auction_observation(world, "T0")
            assert (
                bot.auction_bid(obs, round_for(world, first, high_bid=500, leader="T0"), final=final) is None
            )
            blind = dataclasses.replace(obs, auction=None)
            assert bot.auction_bid(blind, round_for(world, first), final=final) is None
            capped = auction_observation(full, "T0", rounds_closed=2, auctioned=(first, second))
            assert bot.auction_bid(capped, round_for(full, third), final=final) is None


@pytest.mark.parametrize("cls", OPPONENTS, ids=by_name)
def test_auction_bids_top_the_high_bid_and_fit_the_balance(cls: type[Trader]) -> None:
    world = random_world(42, teams=5, owned=False)
    store_ids = sorted(world.stores)
    bids = 0
    for seed in range(40):
        rng = random.Random(seed)
        bot = make(cls, seed)
        for position, store_id in enumerate(store_ids):
            high = rng.choice([0, 0, 1, 40, 900, 12_000, 45_000, 99_999, START, 250_000])
            rnd = round_for(
                world, store_id, high_bid=high, leader="T1" if high else None, round_id=position + 1
            )
            obs = auction_observation(
                world, "T0", rounds_closed=position, auctioned=tuple(store_ids[:position])
            )
            for final in (False, True):
                amount = bot.auction_bid(obs, rnd, final=final)
                if amount is not None:
                    assert isinstance(amount, int) and not isinstance(amount, bool)
                    assert high < amount <= obs.balance
                    assert RULES.min_bid <= amount <= RULES.max_bid
                    bids += 1
    assert bids > 0


@pytest.mark.parametrize("cls", OPPONENTS, ids=by_name)
def test_stores_won_stay_closed_during_the_auction(cls: type[Trader]) -> None:
    world = random_world(44, teams=4)  # every team already owns two stores
    obs = auction_observation(world, "T0")
    actions = list(make(cls).actions(obs))
    if cls is SellThroughGreedy:  # it has no demand model, hence no notion of a price nobody pays
        assert actions == []
        return
    assert all(isinstance(a, SetPrice) for a in actions)
    assert {a.store_id for a in actions if isinstance(a, SetPrice)} == set(obs.my_store_ids)
    assert all(a.price > reserve(world) for a in actions if isinstance(a, SetPrice))
    assert apply(world, "T0", actions) == []
    assert list(make(cls).actions(auction_observation(world, "T0"))) == []  # priced once, then left alone


# ---------------------------------------------------------------- auction: the policy seven of them share


@pytest.mark.parametrize("cls", SHARES, ids=by_name)
def test_shared_policy_waits_for_the_final_call_and_tops_the_high_bid_by_a_small_step(
    cls: type[Trader],
) -> None:
    world = random_world(43, teams=4, owned=False)
    store_id = min(world.stores)
    bot = make(cls)
    obs = auction_observation(world, "T0")
    kept_back = bot.working_capital(obs)
    assert 0 < kept_back <= obs.balance / 2
    limit = SHARES[cls] * (obs.balance - kept_back)
    step = max(1, round(0.02 * limit))
    assert bot.auction_bid(obs, round_for(world, store_id), final=False) is None
    assert bot.auction_bid(obs, round_for(world, store_id, high_bid=700, leader="T1"), final=False) is None
    assert bot.auction_bid(obs, round_for(world, store_id), final=True) == step
    assert (
        bot.auction_bid(obs, round_for(world, store_id, high_bid=700, leader="T1"), final=True) == 700 + step
    )
    # Close to its limit it bids the limit itself; at the limit it gives up.
    near = math.floor(limit) - 1
    assert (
        bot.auction_bid(obs, round_for(world, store_id, high_bid=near, leader="T1"), final=True) == near + 1
    )
    at_limit = round_for(world, store_id, high_bid=math.floor(limit), leader="T1")
    assert bot.auction_bid(obs, at_limit, final=True) is None


@pytest.mark.parametrize("cls", [*SHARES, Stochastic], ids=by_name)
def test_empty_handed_near_the_end_it_bids_up_to_all_its_spendable_cash(cls: type[Trader]) -> None:
    world = random_world(43, teams=4, owned=False)
    store_ids = sorted(world.stores)
    last = store_ids[-1]
    bot = make(cls)
    late = auction_observation(world, "T0", rounds_closed=len(store_ids) - 3, auctioned=tuple(store_ids[:-3]))
    assert bot.rounds_to_come(late) == 3
    assert bot.auction_bid(late, round_for(world, last, high_bid=60_000, leader="T1"), final=True) is None
    urgent = auction_observation(
        world, "T0", rounds_closed=len(store_ids) - 2, auctioned=tuple(store_ids[:-2])
    )
    spendable = urgent.balance - bot.working_capital(urgent)
    amount = make(cls).auction_bid(urgent, round_for(world, last, high_bid=60_000, leader="T1"), final=True)
    assert amount == 60_000 + max(1, round(0.02 * spendable))
    way_up = round_for(world, last, high_bid=spendable, leader="T1")
    assert make(cls).auction_bid(urgent, way_up, final=True) is None  # the reserve is not for bidding
    # With one store in hand there is no emergency: the ordinary limit applies again.
    world.stores[store_ids[0]].owner = "T0"
    calm = auction_observation(world, "T0", rounds_closed=len(store_ids) - 2, auctioned=tuple(store_ids[:-2]))
    assert (
        make(cls).auction_bid(calm, round_for(world, last, high_bid=60_000, leader="T1"), final=True) is None
    )


# ---------------------------------------------------------------- 1. conservative


def profit_plan(world: World, obs: Observation, store_id: int, unit_cost: float, stock: int | None = None):
    """(price, units, profit) of the one-tick profit price, straight from the forecast module."""
    plan = best_price(
        zone_pools(obs, store_id),
        stock=stock,
        unit_cost=unit_cost,
        params=world.params,
        wholesale_mean=world.wholesale_mean,
        max_price=1_000_000,
    )
    assert plan is not None
    return plan


@pytest.mark.parametrize(
    ("seed", "teams", "ticks", "balance"), [(51, 4, 40, 4_000), (52, 5, 60, 20_000), (53, 6, 50, START)]
)
def test_conservative_cash_never_falls_below_half_of_what_it_started_playing_with(
    seed: int, teams: int, ticks: int, balance: int
) -> None:
    world = random_world(seed, teams=teams, ticks=ticks, balance=balance)
    agents: dict[str, Agent] = {
        team: BaselineAgent(CFG) if i % 3 == 2 else make(Conservative, team)
        for i, team in enumerate(world.balance)
    }
    lowest = dict.fromkeys(agents, balance)

    def watch(w: World, team: str) -> None:  # right after its orders is when a team's cash is lowest
        lowest[team] = min(lowest[team], w.balance[team])

    run(world, agents, reveal=bool(seed % 2), after_actions=watch)
    for team, agent in agents.items():
        if isinstance(agent, Conservative):
            assert lowest[team] >= balance / 2, team
            assert lowest[team] < balance  # it did buy supply
            assert world.revenue[team] > 0


def test_conservative_stocks_half_of_expected_demand_on_short_contracts_and_sells_it_dear() -> None:
    world = town(owners=("A", None))
    bot = make(Conservative)
    first = observe(world, "A", auction=RULES)
    ordinary = 18 * world.max_duration / (world.max_duration - 1)  # longest contract, cheapest supplier
    expected = profit_plan(world, first, 1, ordinary)[1]
    log = run(world, {"A": bot}, ticks=9)
    _, prices, orders = split(log[0].done["A"])
    assert [p.price for p in prices] == [bot.closed(first)] and prices[0].price > reserve(world)
    assert sum(o.qty for o in orders) == math.ceil(expected / 2)
    assert {o.duration for step in log for o in split(step.done["A"])[2]} == {3}
    for step in log[1:]:
        day = step.report.stores[1]
        assert price_after(step.seen["A"], step.done["A"], 1) >= 0.75 * reserve(world)
        assert day.sold == day.willing == math.ceil(expected / 2)  # low volume, and nobody turned away
    assert log[0].report.stores[1].willing == 0  # closed on the first tick: no stock-out, no penalty
    assert world.stores[1].rating > P.initial_rating


def test_conservative_asks_three_quarters_of_the_reservation_price_when_the_shelf_is_full() -> None:
    world = town(owners=("A", None))
    world.stores[1].stock = 350  # far more than the demand at any price it would ask
    _, prices, _ = split(make(Conservative).actions(observe(world, "A", auction=RULES)))
    assert len(prices) == 1 and abs(prices[0].price - 0.75 * reserve(world)) <= 1


def test_conservative_takes_the_duration_limit_when_it_is_below_three_ticks() -> None:
    world = town(ticks=25, owners=("A", None))  # contracts of at most 2 ticks
    assert world.max_duration == 2
    log = run(world, {"A": make(Conservative)}, ticks=6)
    assert {o.duration for step in log for o in split(step.done["A"])[2]} == {2}
    assert log[-1].report.stores[1].sold > 0


# ---------------------------------------------------------------- 2. margin maximizer


def test_margin_maximizer_buys_exactly_the_demand_at_the_profit_price_on_the_longest_contracts() -> None:
    world = town(owners=("A", None))
    bot = make(MarginMaximizer)
    obs = observe(world, "A", auction=RULES)
    price, demand, _ = profit_plan(world, obs, 1, bot.unit_cost(obs, 1))
    cancels, prices, orders = split(bot.actions(obs))
    assert not cancels
    assert sum(o.qty for o in orders) == demand
    assert {o.duration for o in orders} == {world.max_duration}
    assert {o.price for o in orders} == {18}  # the cheapest supplier has room for all of it
    # No closed shop for it: an unpriced store gets the profit price even though its shelf is empty.
    assert len(prices) == 1 and abs(prices[0].price - price) <= 1 and prices[0].price < reserve(world)


@pytest.mark.parametrize(("seed", "teams", "ticks"), WORLDS[:2])
def test_margin_maximizer_asks_the_one_tick_profit_price_for_its_shelf_every_tick(
    seed: int, teams: int, ticks: int
) -> None:
    world = random_world(seed, teams=teams, ticks=ticks)
    agents = {team: make(MarginMaximizer, team) for team in world.balance}
    checked = 0
    for step in run(world, agents):
        for team, obs in step.seen.items():
            for store_id in obs.my_store_ids:
                asked = price_after(obs, step.done[team], store_id)
                assert asked is not None and asked < reserve(world)  # rating never makes it close a shop
                shelf = shelf_after(obs, step.done[team], store_id)
                if shelf > 0:
                    plan = profit_plan(world, obs, store_id, agents[team].unit_cost(obs, store_id), shelf)
                    assert asked == plan[0], (team, store_id, step.tick)
                    checked += 1
    assert checked > 200


# ---------------------------------------------------------------- 3. rating builder


def test_rating_builder_undercuts_the_profit_price_and_ends_with_the_better_rating() -> None:
    world = town()
    builder, rival = make(RatingBuilder), make(MarginMaximizer)
    log = run(world, {"A": builder, "B": rival})
    asked = [price_after(step.seen["A"], step.done["A"], 1) for step in log]
    early = log[5].seen["A"]
    cost = builder.unit_cost(early, 1)
    profit_price = profit_plan(world, early, 1, cost)[0]
    assert cost < asked[5] < 0.8 * profit_price  # a thin margin, far below the one-tick profit price
    assert world.stores[1].rating > world.stores[2].rating + 0.5
    assert log[-1].report.stores[1].customers[0] > 1.2 * log[-1].report.stores[2].customers[0]
    for step in log[1:]:  # the buffer keeps fulfilment at 100% from the first delivery on
        day = step.report.stores[1]
        assert day.sold == day.willing > 0, step.tick
    # The length was announced (60 ticks): the price holds until tick 48 and then climbs to the profit price.
    assert max(asked[1:47]) <= asked[5] + 1
    assert asked[47:] == sorted(asked[47:]) and asked[-1] > asked[47]
    last = log[-1].seen["A"]
    assert abs(asked[-1] - profit_plan(world, last, 1, builder.unit_cost(last, 1))[0]) <= 1


def test_rating_builder_with_unknown_length_cashes_in_only_while_clearly_ahead() -> None:
    world = town(ticks=45)  # the bots learn "at least 40 ticks", never the exact length
    builder = make(RatingBuilder)
    agents: dict[str, Agent] = {"A": builder, "B": make(MarginMaximizer)}

    def asked(steps: list[Step]) -> list[int | None]:
        return [price_after(step.seen["A"], step.done["A"], 1) for step in steps]

    low = asked(run(world, agents, ticks=8, reveal=False))[-1]
    world.stores[1].rating, world.stores[2].rating = 3.3, 3.0  # ahead, but not clearly (0.45 is clear)
    assert asked(run(world, agents, ticks=3, reveal=False)) == [low] * 3
    world.stores[1].rating, world.stores[2].rating = 4.2, 3.0
    climb = asked(run(world, agents, ticks=10, reveal=False))
    assert climb == sorted(climb) and climb[0] > low and len(set(climb)) >= 5  # step by step
    obs = observe(world, "A", auction=RULES, reveal_game_length=False)
    assert abs(climb[-1] - profit_plan(world, obs, 1, builder.unit_cost(obs, 1))[0]) <= 1
    world.stores[1].rating, world.stores[2].rating = 3.0, 4.2  # the lead is gone: back to building
    fall = asked(run(world, agents, ticks=6, reveal=False))
    assert fall == sorted(fall, reverse=True) and fall[-1] < climb[-1]


def test_rating_builder_without_rivals_sells_at_the_profit_price_from_the_start() -> None:
    world = town(owners=("A", None))
    builder = make(RatingBuilder)
    log = run(world, {"A": builder}, ticks=4)
    obs = log[2].seen["A"]
    assert price_after(obs, log[2].done["A"], 1) == profit_plan(world, obs, 1, builder.unit_cost(obs, 1))[0]


# ---------------------------------------------------------------- 4. sell-through greedy


def test_sell_through_greedy_never_consults_the_demand_model(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("the greedy opponent must not use a demand model")

    monkeypatch.setattr(traders, "total_willing", forbidden)
    for owner, names in (
        (BaseOpponent, ("pools", "willing", "profit_price", "reservation", "closed")),
        (Trader, ("demand", "sales", "market_demand", "blind_price", "clearing_price")),
    ):
        for name in names:
            monkeypatch.setattr(owner, name, forbidden)
    world = random_world(61, teams=4, ticks=40)
    result = play(world, {team: make(SellThroughGreedy, team) for team in world.balance}, seed=61)
    assert result.rejected_total == 0 and result.overspend == [] and result.sold > 0
    fresh = random_world(61, teams=4, owned=False)
    bid = make(SellThroughGreedy).auction_bid(
        auction_observation(fresh, "T0"), round_for(fresh, min(fresh.stores), high_bid=10), final=True
    )
    assert bid is not None and bid > 10


def test_sell_through_greedy_raises_its_price_5_percent_after_a_sell_out_and_orders_up_to_its_sales() -> None:
    world = town(owners=("A", None), population=2000, shelves=(200, 200))  # far more buyers than stock
    log = run(world, {"A": make(SellThroughGreedy)}, ticks=9)
    _, prices, orders = split(log[0].done["A"])
    cost = 18 * 3 / 2  # its contracts run 3 ticks here and deliver twice
    assert len(prices) == 1 and abs(prices[0].price - 1.5 * cost) <= 0.5
    assert [(o.qty, o.duration, o.supplier_id) for o in orders] == [(50, 3, 1)]  # a quarter of the shelf
    asked = [price_after(step.seen["A"], step.done["A"], 1) for step in log]
    assert asked[1] == asked[0]  # nothing was on the shelf on the first tick: no sell-out, no signal
    for k in range(1, len(log) - 1):
        day = log[k].report.stores[1]
        assert day.sold == day.delivered > 0 and world.stores[1].stock == 0  # sold out every tick
        assert asked[k + 1] == max(asked[k] + 1, round(asked[k] * 1.05)), k
    # After selling 50 it wants 55 on the shelf, from a single supplier.
    _, _, reorder = split(log[2].done["A"])
    assert [o.qty for o in reorder] == [55]
    assert all(len({o.supplier_id for o in split(step.done["A"])[2]}) <= 1 for step in log)
    assert world.stores[1].rating < P.initial_rating - 0.03  # it never closed its empty shop on tick 1


def test_sell_through_greedy_cuts_its_price_5_percent_on_a_glut_but_never_below_cost_plus_one() -> None:
    world = town(owners=("A", None), population=30)  # a quarter of the shelf is far more than sells
    log = run(world, {"A": make(SellThroughGreedy)}, ticks=16)
    floor = math.ceil(18 * 3 / 2 + 1)
    asked = [price_after(step.seen["A"], step.done["A"], 1) for step in log]
    cuts = 0
    for k in range(1, len(log) - 1):
        stock, sold = log[k + 1].seen["A"].own[1].stock, log[k].report.stores[1].sold
        if stock > 1.5 * sold:
            assert asked[k + 1] == max(floor, min(asked[k] - 1, round(asked[k] * 0.95))), k
            cuts += asked[k + 1] < asked[k]
        else:
            assert asked[k + 1] == asked[k], k
    assert cuts >= 5 and min(asked) == floor
    # While the glut lasted it bought nothing more; the stock was sold down instead of piling up.
    assert sum(o.qty for step in log[1:8] for o in split(step.done["A"])[2]) == 0
    assert log[-1].seen["A"].own[1].stock < 20
    assert all(step.report.stores[1].wasted == 0 for step in log)


# ---------------------------------------------------------------- 5. risk manager


def locked_value(world: World, team: str) -> int:
    return sum(world.refund_value(c) for c in world.live_contracts(team))


@pytest.mark.parametrize(
    ("seed", "teams", "ticks", "balance"), [(71, 4, 40, 5_000), (72, 5, 60, 30_000), (73, 6, 80, START)]
)
def test_risk_manager_never_locks_more_than_a_fifth_of_its_cash_in_contracts(
    seed: int, teams: int, ticks: int, balance: int
) -> None:
    world = random_world(seed, teams=teams, ticks=ticks, balance=balance)
    agents: dict[str, Agent] = {
        team: BaselineAgent(CFG) if i % 3 == 2 else make(RiskManager, team)
        for i, team in enumerate(world.balance)
    }
    managers = [team for team, agent in agents.items() if isinstance(agent, RiskManager)]
    peak = 0.0

    def watch(w: World, team: str) -> None:  # exposure is highest right after a team's new orders
        nonlocal peak
        for manager in managers:
            assert locked_value(w, manager) <= 0.2 * w.balance[manager], (manager, w.tick)
            peak = max(peak, locked_value(w, manager) / w.balance[manager])

    log = run(world, agents, reveal=bool(seed % 2), after_actions=watch)
    assert peak > (0.15 if balance < 10_000 else 0.02)  # with little cash the limit really binds
    durations = {o.duration for step in log for m in managers for o in split(step.done[m])[2]}
    assert durations and max(durations) <= 4
    assert all(world.revenue[m] > 0 for m in managers)


def test_risk_manager_spreads_an_order_over_suppliers_and_closes_an_empty_shop() -> None:
    world = town(owners=("A", None))
    bot = make(RiskManager)
    obs = observe(world, "A", auction=RULES)
    _, prices, orders = split(bot.actions(obs))
    assert [p.price for p in prices] == [bot.closed(obs)]
    total = sum(o.qty for o in orders)
    assert total > 0 and {o.duration for o in orders} == {4}
    by_supplier: dict[int, int] = {}
    for order in orders:
        by_supplier[order.supplier_id] = by_supplier.get(order.supplier_id, 0) + order.qty
    assert len(by_supplier) >= 2 and max(by_supplier.values()) <= math.ceil(total / 2)


def test_risk_manager_cancels_supply_when_the_shelf_holds_more_than_two_ticks_of_demand() -> None:
    world = town(owners=("A", None), population=200)
    world.set_price("A", 1, 1_000_000)
    oversized = world.submit_contract("A", 3, 1, 150, 24, 6)  # far more than this store sells
    for _ in range(3):
        world.step()
    bot = make(RiskManager)
    obs = observe(world, "A", auction=RULES)
    demand = profit_plan(world, obs, 1, bot.delivered_cost(obs, 1, 4))[1]
    assert obs.own[1].stock == 300 > 2 * demand
    cancels, prices, orders = split(bot.actions(obs))
    assert [c.contract_id for c in cancels] == [oversized.id] and not orders
    assert len(prices) == 1 and prices[0].price < reserve(world)  # the stock is put on sale
    # Once the shelf has been sold down it buys again, and supply never runs dry in between.
    log = run(world, {"A": bot}, ticks=8)
    assert oversized.status == CANCELLED
    assert sum(o.qty for step in log for o in split(step.done["A"])[2]) > 0
    assert all(step.report.stores[1].sold == step.report.stores[1].willing > 0 for step in log)


def test_risk_manager_stops_buying_in_a_drawdown_and_resumes_once_it_has_recovered() -> None:
    world = town(owners=("A", None))
    bot = make(RiskManager)
    obs = observe(world, "A", auction=RULES)

    def scored(score: float) -> Observation:
        table = tuple(dataclasses.replace(s, score=int(score)) if s.team == "A" else s for s in obs.standings)
        return dataclasses.replace(obs, standings=table)

    assert split(bot.actions(obs))[2]  # the first decision fixes the score it started PLAYING with
    cancels, prices, orders = split(bot.actions(scored(START * 0.94)))
    assert not orders and not cancels
    assert [p.price for p in prices] == [bot.closed(obs)]  # it still looks after its prices
    assert split(bot.actions(scored(START * 0.96)))[2]  # within 5%: business as usual
    assert not split(bot.actions(scored(START * 0.90)))[2]
    assert split(bot.actions(scored(START * 1.20)))[2]
    # Without its line in the standings it works the score out from its own books.
    assert bot.my_score(dataclasses.replace(obs, standings=())) == START


# ---------------------------------------------------------------- 6. efficiency maximizer


def supply_cost_per_unit(world: World, log: Sequence[Step], team: str, start: int = START) -> float:
    """Net cash paid to suppliers (refunds and the value of contracts still running taken off)
    per unit that reached a shelf."""
    paid = start + world.revenue[team] - world.balance[team] - locked_value(world, team)
    delivered = sum(
        day.delivered
        for step in log
        for sid, day in step.report.stores.items()
        if world.stores[sid].owner == team
    )
    return paid / delivered


def test_efficiency_maximizer_leaves_each_contract_at_end_tick_minus_one_without_a_gap_in_supply() -> None:
    world = town(owners=("A", None))
    log = run(world, {"A": make(EfficiencyMaximizer)})
    left_early = [
        (step.seen["A"].tick, world.contracts[c.contract_id])
        for step in log
        for c in split(step.done["A"])[0]
    ]
    assert len(left_early) >= 10
    for tick, contract in left_early:
        assert contract.start_tick is not None and contract.status == CANCELLED
        assert tick == contract.end_tick - 1
    # The replacement was signed two ticks before the old contract's last delivery, not one.
    signed = sorted(c.submitted_tick for c in world.contracts.values())
    assert signed[1] == signed[0] + world.max_duration - 2
    assert not [c for c in world.contracts.values() if c.status == EXPIRED]  # none ever ran out
    days = [step.report.stores[1] for step in log]
    assert days[0].delivered == 0 and all(day.delivered > 0 for day in days[1:])
    assert all(day.sold == day.willing == day.delivered for day in days[1:])  # the price clears the shelf
    assert all(day.wasted == 0 for day in days)


def test_efficiency_maximizer_pays_less_per_delivered_unit_than_a_plain_renewal() -> None:
    lean, plain = town(owners=("A", None)), town(owners=("A", None))
    lean_cost = supply_cost_per_unit(lean, run(lean, {"A": make(EfficiencyMaximizer)}), "A")
    plain_cost = supply_cost_per_unit(plain, run(plain, {"A": make(MarginMaximizer)}), "A")
    duration = lean.max_duration  # 6 ticks: 18 x 6/5 for a contract that runs out, 18 x 4.4/4 when left early
    assert plain_cost == pytest.approx(18 * duration / (duration - 1), rel=0.02)
    assert lean_cost == pytest.approx(18 * (duration - 1.6) / (duration - 2), rel=0.02)
    assert lean.score("A") > plain.score("A")


def test_efficiency_maximizer_keeps_the_old_contract_while_its_replacement_is_still_queued() -> None:
    world = town(owners=("A", "B"))
    bot = make(EfficiencyMaximizer)
    run(world, {"A": bot}, ticks=4)  # tick 4: time to order the replacement of the contract ending at 6
    old = next(c for c in world.live_contracts("A"))
    # A rival grabs every free unit of every supplier at a better price, so the replacement must wait.
    world.balance["B"] = 10_000_000
    for supplier in world.suppliers.values():
        world.submit_contract("B", supplier.id, 2, supplier.free, supplier.price + 5, 6)
    step = run(world, {"A": bot}, ticks=1)[0]
    assert split(step.done["A"])[2] and old.end_tick == step.seen["A"].tick + 2
    replacement = [c for c in world.live_contracts("A") if c.id != old.id]
    assert replacement and all(c.status == QUEUED for c in replacement)
    after = run(world, {"A": bot}, ticks=1)[0]  # end_tick - 1, but nothing else delivers yet
    assert old.id not in {c.contract_id for c in split(after.done["A"])[0]}
    assert old.status in (ACTIVE, EXPIRED) and after.report.stores[1].delivered == old.qty


def test_efficiency_maximizer_never_orders_more_than_the_shelf_can_take() -> None:
    world = town(owners=("A", None), population=3000, shelves=(120, 120))  # demand far beyond the shelf
    log = run(world, {"A": make(EfficiencyMaximizer)}, ticks=20)
    for step in log:
        obs = step.seen["A"]
        cancelled = {c.contract_id for c in split(step.done["A"])[0]}
        running = sum(c.qty for c in obs.contracts if c.id not in cancelled and c.end_tick >= obs.tick + 3)
        assert running + sum(o.qty for o in split(step.done["A"])[2]) <= 120
        assert step.report.stores[1].wasted == 0
    assert all(step.report.stores[1].sold == 120 for step in log[1:])  # a full shelf, sold out every tick
    assert all(step.report.stores[1].sold >= 0.8 * step.report.stores[1].willing for step in log[1:])


# ---------------------------------------------------------------- 7. stochastic


def actions_of(cls: type[Trader], seed: object, world_seed: int = 81) -> list[list[Action]]:
    world = random_world(world_seed, teams=4, ticks=40)
    agents = {team: make(cls, f"{seed}/{team}") for team in world.balance}
    return [step.done["T0"] for step in run(world, agents)]


def test_stochastic_is_reproducible_from_its_generator_and_different_with_another() -> None:
    assert actions_of(Stochastic, 1) == actions_of(Stochastic, 1)
    assert actions_of(Stochastic, 1) != actions_of(Stochastic, 2)
    for cls in OPPONENTS:  # every opponent is a pure function of what it observes and its generator
        assert actions_of(cls, 5, 82) == actions_of(cls, 5, 82), cls.name


def test_stochastic_draws_prices_quantities_and_durations_at_random_within_its_limits() -> None:
    world = random_world(83, teams=4, ticks=70)  # contracts of up to 7 ticks
    agents = {team: make(Stochastic, team) for team in world.balance}
    ceiling = math.floor(0.9 * reserve(world))
    asked: list[int] = []
    durations: list[int] = []
    for step in run(world, agents):
        for team, obs in step.seen.items():
            cancels, prices, orders = split(step.done[team])
            gone = {c.contract_id for c in cancels}
            for price in prices:
                floor = math.ceil(agents[team].unit_cost(obs, price.store_id))
                assert floor <= price.price <= max(floor, ceiling)
                asked.append(price.price)
            for store_id in {o.store_id for o in orders}:
                expected = profit_plan(world, obs, store_id, agents[team].unit_cost(obs, store_id))[1]
                running = sum(
                    c.qty
                    for c in obs.contracts
                    if c.store_id == store_id and c.id not in gone and c.end_tick >= obs.tick + 2
                )
                topped_up = running + sum(o.qty for o in orders if o.store_id == store_id)
                assert topped_up <= 1.3 * expected + 1  # a random 0.3 to 1.3 times expected demand
            for order in orders:
                assert 2 <= order.duration <= world.max_duration
                durations.append(order.duration)
    assert len(set(asked)) > 15 and statistics.pstdev(asked) > 5
    assert set(durations) == set(range(2, world.max_duration + 1))


def test_stochastic_bids_a_random_share_of_its_cash_at_the_open_or_at_the_final_call() -> None:
    world = random_world(84, teams=4, owned=False)
    store_ids = sorted(world.stores)
    obs = auction_observation(world, "T0")
    early = late = 0
    shares: list[float] = []
    for seed in range(300):
        bot = make(Stochastic, seed)
        rnd = round_for(world, store_ids[seed % 3], round_id=seed + 1)
        opening = bot.auction_bid(obs, rnd, final=False)
        closing = bot.auction_bid(obs, rnd, final=True)
        assert (opening is None) != (closing is None) or (
            opening is None and closing is None
        )  # one bid a round
        assert (
            bot.auction_bid(obs, rnd, final=False) is None and bot.auction_bid(obs, rnd, final=True) is None
        )
        early += opening is not None
        late += closing is not None
        shares.extend(amount / obs.balance for amount in (opening, closing) if amount is not None)
    assert 110 < early < 190 and 110 < late < 190  # a fair coin decides when
    assert 0 < min(shares) < 0.05 and 0.35 < max(shares) <= 0.4
    assert 0.17 < statistics.mean(shares) < 0.23
    # A bid already above its draw is simply not answered.
    assert (
        make(Stochastic, 7).auction_bid(
            obs, round_for(world, store_ids[0], high_bid=41_000, leader="T1"), final=True
        )
        is None
    )


# ---------------------------------------------------------------- 8. phase switcher


def test_phase_switcher_builds_then_takes_profits_then_harvests_by_thirds_of_the_game() -> None:
    world = town()
    switcher = make(PhaseSwitcher)
    log = run(world, {"A": switcher, "B": make(MarginMaximizer)})
    asked = [
        price_after(step.seen["A"], step.done["A"], 1) for step in log
    ]  # asked[k] is the price of tick k + 1
    sold = [step.report.stores[1].sold for step in log]

    def profit_price(k: int, *, for_shelf: bool = False) -> int:
        obs = log[k].seen["A"]
        shelf = shelf_after(obs, log[k].done["A"], 1) if for_shelf else None
        return profit_plan(world, obs, 1, switcher.unit_cost(obs, 1), shelf)[0]

    for k in range(1, 20):  # ticks 2..20: a thin margin, like the rating builder
        assert switcher.unit_cost(log[k].seen["A"], 1) < asked[k] < 0.8 * profit_price(k), k
    for k in range(20, 40):  # ticks 21..40: the one-tick profit price for the shelf
        assert asked[k] == profit_price(k, for_shelf=True), k
    for k in range(40, 60):  # ticks 41..60: about 10% dearer
        assert round(1.1 * profit_price(k)) <= asked[k] <= round(1.1 * profit_price(k)) + 2, k
    assert (
        statistics.mean(sold[2:20]) > 1.3 * statistics.mean(sold[21:40]) > 1.3 * statistics.mean(sold[41:60])
    )
    # Harvest: nothing is ordered that could not be sold, and the shelf is empty when the game ends.
    assert not split(log[59].done["A"])[2]
    assert world.stores[1].stock <= 3
    assert all(step.report.stores[1].wasted == 0 for step in log)
    assert world.stores[1].rating > world.stores[2].rating


def test_phase_switcher_in_harvest_cancels_contracts_whose_refund_beats_their_remaining_sales() -> None:
    world = town(ticks=30, owners=("A", None))
    bot = make(PhaseSwitcher)
    log = run(world, {"A": bot}, ticks=27)
    assert not [c for step in log[20:] for c in split(step.done["A"])[0]]  # selling well: it keeps its supply
    running = world.live_contracts("A")
    assert running and all(c.status == ACTIVE for c in running)
    world.stores[1].stock = 400  # a shelf that cannot be sold in the three ticks left
    cancels, _, orders = split(bot.actions(observe(world, "A", auction=RULES)))
    assert {c.contract_id for c in cancels} == {c.id for c in running} and not orders


def test_phase_switcher_finds_its_thirds_from_the_lower_bound_when_the_length_is_not_announced() -> None:
    world = town(ticks=49)  # contracts of up to 4 ticks tell the bots: at least 40 ticks
    obs = observe(world, "A", auction=RULES, reveal_game_length=False)
    assert obs.playing_ticks == 40 and not obs.playing_ticks_exact
    stages = [PhaseSwitcher.stage(obs, tick)[0] for tick in (1, 13, 14, 26, 27, 40, 48)]
    assert stages == [BUILD, BUILD, PROFIT, PROFIT, HARVEST, HARVEST, HARVEST]
    assert PhaseSwitcher.stage(dataclasses.replace(obs, playing_ticks=None), 5) == (PROFIT, None)
    # Past the lower bound it goes on trading, on the shortest contracts worth signing.
    log = run(world, {"A": make(PhaseSwitcher), "B": make(MarginMaximizer)}, reveal=False)
    late = [o for step in log if step.seen["A"].tick >= 40 for o in split(step.done["A"])[2]]
    assert late and {o.duration for o in late} == {3}
    assert all(step.report.stores[1].sold > 0 for step in log[1:])


# ---------------------------------------------------------------- shared supply mechanics

#: Customers buy 40% less (or more) than the bots believe: demand_per_customer 0.9 (2.1) against 1.5.
FEWER = dataclasses.replace(P, demand_per_customer=0.9)
MORE = dataclasses.replace(P, demand_per_customer=2.1)


@pytest.mark.parametrize("cls", [MarginMaximizer, RatingBuilder, PhaseSwitcher], ids=by_name)
def test_learners_size_their_supply_by_what_the_shelf_sells_when_beliefs_are_wrong(cls: type[Trader]) -> None:
    assert cls.learns_from_shelf
    world = town(owners=("A", None), params=FEWER)
    bot = make(cls)
    log = run(world, {"A": bot}, ticks=40, beliefs=P)
    assert bot._scale[1] == pytest.approx(0.9 / 1.5, abs=0.01)  # learned from the stock left unsold
    late = [step.report.stores[1] for step in log[20:]]
    assert sum(day.delivered for day in late) <= 1.02 * sum(day.sold for day in late)  # nothing piles up
    assert all(day.sold == day.willing > 0 for day in late)
    assert sum(step.report.stores[1].wasted for step in log) <= 0.01 * sum(
        step.report.stores[1].delivered for step in log
    )
    assert world.stores[1].stock <= max(day.willing for day in late)
    # Prices still come from the believed model: a correction measured at one price is not trusted at another.
    obs = observe(world, "A", auction=RULES, beliefs=P)
    believed = best_price(
        zone_pools(obs, 1),
        stock=None,
        unit_cost=bot.unit_cost(obs, 1),
        params=P,
        wholesale_mean=world.wholesale_mean,
        max_price=1_000_000,
    )
    assert believed is not None and bot.profit_price(obs, 1, bot.unit_cost(obs, 1)) == believed[0]


@pytest.mark.parametrize("cls", [RatingBuilder, PhaseSwitcher], ids=by_name)
def test_a_buffer_that_sells_out_reveals_demand_above_the_model(cls: type[Trader]) -> None:
    world = town(owners=("A", None), params=MORE)
    bot = make(cls)
    log = run(world, {"A": bot}, ticks=40, beliefs=P)
    assert bot._scale[1] == pytest.approx(2.1 / 1.5, abs=0.02)
    late = [step.report.stores[1] for step in log[25:]]
    assert all(day.sold == day.willing > 0 for day in late)
    assert sum(step.report.stores[1].wasted for step in log) == 0


@pytest.mark.parametrize("cls", [Conservative, RiskManager, EfficiencyMaximizer], ids=by_name)
def test_bots_that_price_to_the_shelf_keep_their_model_and_let_the_shelf_correct_them(
    cls: type[Trader],
) -> None:
    assert not cls.learns_from_shelf
    world = town(owners=("A", None), params=FEWER)
    bot = make(cls)
    log = run(world, {"A": bot}, ticks=40, beliefs=P)
    assert not bot._scale
    late = [step.report.stores[1] for step in log[20:]]
    assert all(day.sold == day.willing > 0 for day in late)
    assert sum(day.delivered for day in late) <= 1.02 * sum(
        day.sold for day in late
    )  # unsold stock slowed it
    assert sum(step.report.stores[1].wasted for step in log) <= 0.01 * sum(
        step.report.stores[1].delivered for step in log
    )
    assert world.stores[1].stock <= 2 * max(day.willing for day in late)


@pytest.mark.parametrize("cls", [c for c in OPPONENTS if c is not Stochastic], ids=by_name)
def test_a_short_contract_left_waiting_at_a_full_supplier_is_moved_at_once(cls: type[Trader]) -> None:
    world = town(owners=("A", "B"))
    world.balance["B"] = 10_000_000
    world.submit_contract("B", 1, 2, 400, 30, 6)  # a rival's better offer will fill the cheap supplier
    bot = make(cls)
    first, second, third = run(world, {"A": bot}, ticks=3)
    stuck = [c for c in world.contracts.values() if c.team == "A" and c.supplier_id == 1]
    assert stuck and {o.supplier_id for o in split(first.done["A"])[2]} >= {1}  # it had asked the cheapest
    cancels, _, orders = split(second.done["A"])
    assert {c.contract_id for c in cancels} == {c.id for c in stuck}
    assert orders and 1 not in {o.supplier_id for o in orders}  # replaced where there is room
    assert all(c.status == CANCELLED for c in stuck)
    assert third.report.stores[1].delivered > 0  # on the shelf one tick later than planned


@pytest.mark.parametrize(
    "cls", [MarginMaximizer, RatingBuilder, EfficiencyMaximizer, PhaseSwitcher], ids=by_name
)
def test_a_long_contract_waits_a_while_in_the_queue_before_it_is_moved(cls: type[Trader]) -> None:
    world = town(
        ticks=140, owners=("A", "B")
    )  # contracts of 14 ticks: cancelling one costs 2.8 ticks of supply
    world.balance["B"] = 10_000_000
    world.submit_contract("B", 1, 2, 400, 30, 14)
    log = run(world, {"A": make(cls)}, ticks=5)
    moved = [step.seen["A"].tick for step in log if split(step.done["A"])[0]]
    assert moved == [3]  # seen waiting at ticks 1 and 2, moved at tick 3 (14 // 7 = 2 ticks of patience)
    assert log[4].report.stores[1].delivered > 0


@pytest.mark.parametrize("cls", OPPONENTS, ids=by_name)
def test_no_contract_is_signed_beyond_the_teams_contract_budgets(cls: type[Trader]) -> None:
    world = town(owners=("A", "B"))
    obs = observe(world, "A", auction=RULES)
    assert split(make(cls).actions(obs))[2]  # it does want supply
    elsewhere = tuple(
        ContractInfo(1_000 + i, 3, 2, 1, 24, 6, 0, 6, ACTIVE) for i in range(traders.LIVE_CONTRACT_LIMIT)
    )
    assert not split(make(cls).actions(dataclasses.replace(obs, contracts=elsewhere)))[2]
    spent = make(cls)
    spent._signed = traders.TOTAL_CONTRACT_LIMIT
    assert not split(spent.actions(obs))[2]
    # Short contracts are stretched just enough for the lifetime budget to last a very long game.
    assert make(cls).thrifty(obs, 3) == 3
    assert make(cls).thrifty(dataclasses.replace(obs, playing_ticks=6_000), 3) > 3


# ---------------------------------------------------------------- robustness


def handicapped(obs: Observation, handicap: str, tick: int) -> Observation:
    if handicap == "no auction rules":
        return dataclasses.replace(obs, auction=None)
    if handicap == "unknown zones":
        stores = {sid: dataclasses.replace(s, zone_ids=None) for sid, s in obs.stores.items()}
        return dataclasses.replace(obs, stores=stores)
    if handicap == "unknown duration limit":
        return dataclasses.replace(
            obs, max_contract_duration=None, playing_ticks=None, playing_ticks_exact=False
        )
    if handicap == "duration limit comes and goes" and tick % 3:
        return dataclasses.replace(
            obs, max_contract_duration=None, playing_ticks=None, playing_ticks_exact=False
        )
    if handicap == "store missing from own" and tick % 2 and obs.own:
        return dataclasses.replace(obs, own={sid: s for sid, s in obs.own.items() if sid != min(obs.own)})
    return obs


@pytest.mark.parametrize("cls", OPPONENTS, ids=by_name)
@pytest.mark.parametrize(
    "handicap",
    [
        "no auction rules",
        "unknown zones",
        "unknown duration limit",
        "duration limit comes and goes",
        "store missing from own",
    ],
)
def test_incomplete_observations_never_raise_and_never_lead_to_an_illegal_action(
    cls: type[Trader], handicap: str
) -> None:
    world = random_world(91, teams=4, ticks=40)
    agents = {team: make(cls, team) for team in world.balance}
    signed = 0
    while not world.finished:
        for team, agent in agents.items():
            obs = handicapped(observe(world, team, auction=RULES), handicap, world.tick)
            actions = list(agent.actions(obs))
            _, prices, orders = split(actions)
            assert all(1 <= p.price <= 1_000_000 for p in prices)
            assert sum(o.cost for o in orders) <= obs.balance
            if obs.max_contract_duration is None:
                assert not orders  # no legal contract length is known
            if handicap == "unknown zones" and cls is not SellThroughGreedy:
                assert not orders  # demand cannot be sized without knowing the store's zones
            assert apply(world, team, actions) == [], (team, world.tick)
            signed += len(orders)
        world.step()
    if handicap in ("no auction rules", "duration limit comes and goes", "store missing from own"):
        assert signed > 0


def test_games_too_short_for_any_delivery_cost_nothing() -> None:
    for cls in OPPONENTS:
        world = random_world(92, teams=4, ticks=12)  # contracts of 1 tick only: they could never deliver
        assert world.max_duration == 1
        result = play(world, {team: make(cls, team) for team in world.balance}, seed=92)
        assert result.rejected_total == 0 and not world.contracts
        assert all(score == START for score in result.scores.values()), cls.name


def test_a_decision_takes_well_under_a_millisecond() -> None:
    for cls in OPPONENTS:
        world = random_world(95, teams=5, ticks=60)
        agents = {team: make(cls, team) for team in world.balance}
        samples: list[float] = []
        while not world.finished:
            for team, agent in agents.items():
                obs = observe(world, team, auction=RULES)
                started = time.perf_counter()
                actions = list(agent.actions(obs))
                samples.append(time.perf_counter() - started)
                apply(world, team, actions)
            world.step()
        assert statistics.median(samples) < 0.001, cls.name
