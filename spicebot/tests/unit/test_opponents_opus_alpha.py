"""opus-alpha: the fitted model of the field, the rollouts behind its sealed bid, and the simulated
rating war behind its prices."""

from __future__ import annotations

import itertools
import math
import random

import pytest

from sim_harness import DEFAULT_PARAMS, DEFAULT_RULES, random_world, round_for
from spicebot.api.contract import PHASE_AUCTION
from spicebot.core.model import Observation, RoundInfo
from spicebot.rules.engine import Store, Supplier, World, Zone
from spicebot.sim.adapter import observe
from spicebot.sim.auction import zone_batches
from spicebot.sim.opponents.opus.alpha import GRID, OpusAlpha, _Book, _Field, _Record, _Theta
from spicebot.sim.opponents.opus.kit import zone_rows

P = DEFAULT_PARAMS
RULES = DEFAULT_RULES


def alpha(seed: int = 0) -> OpusAlpha:
    return OpusAlpha(random.Random(seed))


def auction_obs(
    world: World,
    team: str,
    *,
    closed: tuple[tuple[int, int], ...] = (),
    open_rounds: tuple[RoundInfo, ...] = (),
) -> Observation:
    return observe(
        world,
        team,
        auction=RULES,
        phase=PHASE_AUCTION,
        rounds_closed=len(closed),
        auctioned_store_ids=[sid for sid, _ in closed],
        closing_bids=[price for _, price in closed],
        closing_prices=dict(closed),
        open_rounds=open_rounds,
    )


# ---------------------------------------------------------------- the model of the field


def test_a_rival_bid_distribution_is_a_proper_censored_cdf() -> None:
    theta = _Theta(0.4, 1.0, 0.7, 0.5, 0.6, 1.0, 0.2)
    values = [theta.cdf(y, 80_000, 2, 1.2, 0.8) for y in (0, 1_000, 10_000, 30_000, 60_000, 79_999, 80_000)]
    # An ordinary rival stays out half the time; a selective one (20% of them) always looks.
    assert values[0] == pytest.approx(0.8 * 0.5)
    assert all(a <= b for a, b in itertools.pairwise(values))
    assert values[-1] == 1.0  # nobody bids above its cash
    # Two slots left: it holds back, so a given amount is more likely to beat it.
    assert theta.cdf(20_000, 80_000, 2, 1.0, 1.0) > theta.cdf(20_000, 80_000, 1, 1.0, 1.0)
    # Late in the auction the ordinary rivals bid less; the selective ones still want a good store.
    assert theta.cdf(20_000, 80_000, 1, 1.0, 0.2) > theta.cdf(20_000, 80_000, 1, 1.0, 1.0)
    assert theta.fraction(2.0, 1, 0.2, True) > theta.fraction(2.0, 1, 0.2, False)


def test_maximum_likelihood_recovers_how_the_field_bids() -> None:
    truth = _Theta(0.2, 1.0, 0.5, 0.45, 0.3, 0.0, 0.0)
    rng = random.Random(4)
    field = _Field(prior_weight=1.0)
    for _ in range(40):
        rivals = tuple((rng.uniform(40_000, 100_000), rng.choice((1, 2))) for _ in range(12))
        quality = rng.uniform(0.5, 1.8)
        bids = []
        for cash, slots in rivals:
            if rng.random() < truth.join:
                scale = cash * truth.fraction(quality, slots, 1.0)
                bids.append(min(cash, scale * math.exp(truth.noise * rng.gauss(0, 1))))
            else:
                bids.append(0.0)
        best = max(range(len(bids)), key=bids.__getitem__)
        if bids[best] <= 0:
            field.add(_Record(quality, rivals, 0.0, None, 1.0))
        else:
            field.add(_Record(quality, rivals, float(int(bids[best])), best, 1.0))
    fit = field.best()
    assert fit.share in (0.12, 0.2, 0.32)
    assert fit.noise in (0.5, 0.8)  # the narrowest spreads on the grid
    assert len(field.pits) > 30  # every price a rival paid was scored against the model first
    assert field.rounds == 40


def test_the_grid_spans_timid_to_all_in_fields() -> None:
    assert min(t.share for t in GRID) <= 0.05 and max(t.share for t in GRID) >= 1.0
    assert {t.join for t in GRID} and all(0 < t.join < 1 for t in GRID)


# ---------------------------------------------------------------- the auction


def test_the_parallel_batch_order_is_the_servers() -> None:
    world = random_world(7, teams=6, owned=False)
    obs = auction_obs(world, "T0")
    order = sorted(world.stores)
    assert alpha()._parallel_batches(obs) == zone_batches(world, order)


def test_it_bids_only_at_the_final_call_and_keeps_its_reserve() -> None:
    world = random_world(3, teams=6, owned=False)
    best = max(world.stores, key=lambda s: sum(z.population for z in world.zones if s in z.store_ids))
    rnd = round_for(world, best)
    obs = auction_obs(world, "T0", open_rounds=(rnd,))
    bot = alpha()
    assert bot.auction_bid(obs, rnd, final=False) is None
    amount = bot.auction_bid(obs, rnd, final=True)
    assert amount is not None  # the best store of the map, nothing bought yet: worth a bid
    assert 0 < amount <= obs.balance - bot.reserve_share * RULES.starting_balance


def test_a_rival_holding_the_round_is_outbid_or_left_alone() -> None:
    world = random_world(3, teams=6, owned=False)
    sid = sorted(world.stores)[0]
    rnd = round_for(world, sid, high_bid=50_000, leader="T1")
    obs = auction_obs(world, "T0", open_rounds=(rnd,))
    amount = alpha().auction_bid(obs, rnd, final=True)
    assert amount is None or 50_000 < amount <= obs.balance


def test_in_a_parallel_auction_it_bids_on_one_round_only() -> None:
    world = random_world(9, teams=5, owned=False)
    ids = sorted(world.stores)[:3]
    rounds = tuple(round_for(world, sid, round_id=i + 1) for i, sid in enumerate(ids))
    obs = auction_obs(world, "T0", open_rounds=rounds)
    bot = alpha()
    bids = [bot.auction_bid(obs, rnd, final=True) for rnd in rounds]
    assert sum(b is not None for b in bids) <= 1


def test_cash_below_what_stocks_the_shelves_costs_more_than_itself() -> None:
    world = random_world(3, teams=6, owned=False)
    rnd = round_for(world, sorted(world.stores)[0])
    obs = auction_obs(world, "T0", open_rounds=(rnd,))
    bot = alpha()
    setup = bot._setup(obs)
    rich = bot._cash_value(setup, 2 * setup.cash0)
    assert rich == 2 * setup.cash0
    low, lower = bot._cash_value(setup, setup.cash0 / 2), bot._cash_value(setup, setup.cash0 / 4)
    assert lower < low < setup.cash0 / 2  # every halving costs profit on top of the cash itself


def test_learning_from_closed_rounds_moves_the_model() -> None:
    world = random_world(5, teams=6, owned=False)
    bot = alpha()
    ids = sorted(world.stores)
    for i, sid in enumerate(ids[:6]):
        rnd = round_for(world, sid, round_id=i + 1)
        bot._note(auction_obs(world, "T0", open_rounds=(rnd,)), rnd)
        world.stores[sid].owner = f"T{1 + i % 5}"
        world.balance[f"T{1 + i % 5}"] -= 95_000 if i < 3 else 0
    closed = tuple((sid, 95_000) for sid in ids[:3])
    bot._learn(auction_obs(world, "T0", closed=closed))
    assert bot._model().rounds == 3
    assert bot._model().best().share >= 0.5  # rivals paid nearly all their cash


# ---------------------------------------------------------------- the shop


def shop_world() -> World:
    """Store 1 (ours) shares zone North with a rival store; plenty of supply."""
    return World(
        P,
        playing_ticks=300,
        zones=[Zone(1, "North", 400, (1, 2))],
        stores=[Store(1, "S1", 400, "A", 3.0), Store(2, "S2", 400, "B", 3.0)],
        suppliers=[Supplier(1, "cheap", 20, 2_000)],
        balances={"A": 200_000, "B": 200_000},
    )


def book(obs: Observation, *, stock: int, deliveries: tuple[int, ...], flow: float = 1e9) -> _Book:
    res = 3.0 * obs.wholesale_mean
    return _Book(
        stock=stock,
        deliveries=deliveries,
        capacity=400,
        cost=20.5,
        end_value=20.5,
        ticks=len(deliveries),
        tail=100.0,
        peak=P.demand_per_customer * (res - 20.5) ** 2 / (4 * res),
        res=res,
        default_rival=(res + 20.5) / 2,
        flow=flow,
    )


def test_an_empty_shelf_is_shut_and_a_thin_one_sold_dear() -> None:
    world = shop_world()
    obs = observe(world, "A", auction=RULES)
    rows = zone_rows(obs, 1)
    assert rows is not None
    bot = alpha()
    empty = bot._price(obs, 1, rows, book(obs, stock=0, deliveries=(0,) * 20))
    assert empty[0] == bot.closed(obs)
    full = bot._price(obs, 1, rows, book(obs, stock=400, deliveries=(150,) * 20))
    thin = bot._price(obs, 1, rows, book(obs, stock=5, deliveries=(5,) + (150,) * 19))
    assert thin[0] > full[0]


def test_a_cash_starved_shop_prices_higher_than_a_rich_one() -> None:
    world = shop_world()
    obs = observe(world, "A", auction=RULES)
    rows = zone_rows(obs, 1)
    assert rows is not None
    bot = alpha()
    rich = bot._price(obs, 1, rows, book(obs, stock=50, deliveries=(50,) + (0,) * 19))
    poor = bot._price(obs, 1, rows, book(obs, stock=50, deliveries=(50,) + (0,) * 19, flow=10))
    assert poor[1] >= rich[1]


def test_rivals_infer_price_from_the_zone_average() -> None:
    world = shop_world()
    bot = alpha()
    world.stores[1].price, world.stores[1].stock = 40, 400
    world.stores[2].price, world.stores[2].stock = 50, 400
    bot._watch.remember(observe(world, "A", auction=RULES), {1: 40}, {1: 0})
    world.step()
    bot._learn_prices(observe(world, "A", auction=RULES))
    assert bot._rival_price[1] == pytest.approx(50, abs=3)


def test_without_a_store_it_stops_waiting_once_few_stores_are_left() -> None:
    world = random_world(4, teams=4, owned=False)
    ids = sorted(world.stores)
    for team, sid in zip(("T1", "T2", "T3"), ids, strict=False):
        world.stores[sid].owner = team
    bot = alpha()
    held = tuple((sid, 1_000) for sid in ids[:3])
    assert not bot._danger(auction_obs(world, "T0", closed=held))
    late = held + tuple((sid, 0) for sid in ids[3:-2])  # two stores left, we are the only one without
    assert bot._danger(auction_obs(world, "T0", closed=late))
    rnd = round_for(world, ids[-2])
    obs = auction_obs(world, "T0", closed=late, open_rounds=(rnd,))
    assert bot.auction_bid(obs, rnd, final=True) is not None
