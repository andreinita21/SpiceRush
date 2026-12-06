"""``opus-beta``: the belief it keeps about rivals' bidding and prices, and the replies it derives.

Legality in whole games is covered for every Opus bot by ``test_opponents_opus.py``."""

from __future__ import annotations

import math
import random

import pytest
from test_opponents_opus import Shopkeeper, auction_obs, duo, open_world, run

from sim_harness import DEFAULT_RULES, round_for
from spicebot.core.model import SubmitContract
from spicebot.sim.adapter import observe
from spicebot.sim.opponents.opus.beta import (
    RESPONSES,
    TYPES,
    Beliefs,
    OpusBeta,
    RivalBid,
    _Note,
    _PriceTrack,
    type_likelihoods,
    urgency_of,
)
from spicebot.sim.opponents.opus.kit import zone_rows


def beta() -> OpusBeta:
    return OpusBeta(random.Random(0))


def mean_share(b: Beliefs, team: str) -> float:
    return sum(w * t.share for w, t in b.posterior(team))


def test_rounds_move_each_rivals_belief_its_own_way() -> None:
    b = Beliefs()
    prior = mean_share(b, "big")
    for _ in range(4):  # "big" pays 80% of its cash, "meek" keeps losing with the cash to win
        b.add("big", type_likelihoods("won", 100_000, 2, 1.0, 80_000, 0, 0.35))
        b.add("meek", type_likelihoods("lost", 100_000, 2, 1.0, 20_000, 0, 0.35))
        b.refresh(0.85, 4)
    assert mean_share(b, "big") > prior > mean_share(b, "meek")
    # a rival never seen gets the population's belief, which the evidence has moved off the base
    assert sum(w for w, _ in b.posterior("stranger")) == pytest.approx(1.0)
    assert mean_share(b, "stranger") != pytest.approx(prior)


def test_a_rival_seen_leading_is_believed_willing_to_pay_at_least_that() -> None:
    lead = type_likelihoods("lost", 100_000, 2, 1.0, 60_000, 40_000, 0.35)
    plain = type_likelihoods("lost", 100_000, 2, 1.0, 60_000, 0, 0.35)
    timid = min(range(len(TYPES)), key=lambda i: (TYPES[i].share, -TYPES[i].join))
    assert lead[timid] < 1e-3 < plain[timid]  # a timid type cannot have led at 40% of its cash


def test_a_rivals_bid_distribution_is_proper_and_urgency_makes_it_bid() -> None:
    post = [(0.5, TYPES[0]), (0.5, TYPES[-1])]
    m = RivalBid(post, 50_000, 2, 1.0)
    values = [m.cdf(y, 0.35) for y in (1, 1_000, 10_000, 30_000, 50_000)]
    assert values == sorted(values)
    assert m.cdf(50_001, 0.35) == 1.0 and m.cdf(50_001, 0.35, urgency=0.7) == 1.0
    assert m.cdf(1, 0.35, urgency=0.8) < m.cdf(1, 0.35)  # pressed rivals bid on more stores
    assert urgency_of(100, 10, 3.0) == 0.0 and urgency_of(0, 10, 3.0) == 1.0
    assert 0.0 < urgency_of(15, 10, 3.0) < 1.0 and urgency_of(5, 0, 3.0) == 0.0


def test_the_slot_forecast_fills_rivals_up_and_never_sells_more_than_their_slots() -> None:
    world = open_world(seed=5, teams=5)
    obs = auction_obs(world, "T0")
    bot = beta()
    rivals = [(f"T{i}", 2, 100_000) for i in range(1, 5)]
    shares, bought = bot._slot_forecast(obs, rivals, 30)
    assert shares[0] == 1.0 and shares == sorted(shares, reverse=True)
    assert 0 < bought <= 8 + 1e-9


def test_a_store_nobody_else_can_buy_is_bid_for_at_the_minimum() -> None:
    world = open_world(seed=6, teams=4)
    ids = sorted(world.stores)
    for i, team in enumerate(("T1", "T1", "T2", "T2", "T3", "T3")):
        world.stores[ids[i]].owner = team
    rnd = round_for(world, ids[-1])
    closed = [(sid, 1_000 if i < 6 else 0) for i, sid in enumerate(ids[:-1])]
    obs = auction_obs(world, "T0", closed=closed, open_rounds=(rnd,))
    assert beta().auction_bid(obs, rnd, final=True) == obs.auction.min_bid


def test_without_a_store_at_the_end_it_bids_hard_and_bids_only_at_the_final_call() -> None:
    world = open_world(seed=7, teams=4)
    ids = sorted(world.stores)
    for team, sid in zip(("T1", "T2", "T3"), ids, strict=False):
        world.stores[sid].owner = team
    last = ids[-1]
    closed = [(sid, 5_000 if world.stores[sid].owner else 0) for sid in ids[:-1]]
    rnd = round_for(world, last)
    obs = auction_obs(world, "T0", closed=closed, open_rounds=(rnd,))
    bot = beta()
    assert bot.auction_bid(obs, rnd, final=False) is None
    amount = bot.auction_bid(obs, rnd, final=True)
    assert amount is not None and amount >= 0.2 * obs.balance  # last chance: no store means no rank


def test_it_reads_a_fixed_rival_price_off_the_public_ratings() -> None:
    world = duo(ticks=80)
    bot = beta()
    rivals = {"B": Shopkeeper(40), "C": Shopkeeper(52)}
    run(world, {"A": bot, **rivals}, 60)
    north, south = bot._tracks[2], bot._tracks[4]
    assert north.mean == pytest.approx(40, abs=3.5)
    assert south.mean == pytest.approx(52, abs=3.5)
    assert north.var < (0.05 * 66) ** 2
    # a rival that keeps a price well off the zone average is not mistaken for a follower
    hold = RESPONSES.index("hold")
    assert max(range(len(RESPONSES)), key=lambda h: south.weights()[h]) == hold


def test_cutting_pays_only_where_the_rival_does_not_follow() -> None:
    world = duo(ticks=200)
    obs = observe(world, "A", auction=DEFAULT_RULES)
    rows = zone_rows(obs, 1)
    assert rows is not None
    prices = {}
    for name, weights in (("hold", [1.0, 0.0, 0.0]), ("undercut", [0.0, 0.0, 1.0])):
        bot = beta()
        bot._tracks[2] = _PriceTrack(44.0, 1.0, loglik=[math.log(max(w, 1e-9)) for w in weights])
        prices[name] = bot._price(obs, 1, rows, 400, 21.0, 180.0)[1]
    assert prices["hold"] <= prices["undercut"]


def test_orders_go_where_there_is_room_so_no_shelf_waits_in_a_queue() -> None:
    world = duo(ticks=200)
    cheap = world.suppliers[1]
    cheap.used = cheap.capacity  # the cheapest supplier is full
    obs = observe(world, "A", auction=DEFAULT_RULES)
    orders = [a for a in beta().actions(obs) if isinstance(a, SubmitContract)]
    assert orders
    assert all(o.supplier_id != 1 for o in orders)
    claimed: dict[int, int] = {}
    for o in orders:
        claimed[o.supplier_id] = claimed.get(o.supplier_id, 0) + o.qty
    assert all(q <= world.suppliers[s].capacity - world.suppliers[s].used for s, q in claimed.items())
    assert sum(o.cost for o in orders) <= obs.balance


def test_the_market_level_learns_when_the_top_bid_runs_below_the_individual_beliefs() -> None:
    bot = beta()
    rivals = {f"T{i}": (100_000, 2) for i in range(1, 12)}
    for _ in range(8):  # every round sells for 4% of a rival's cash
        bot._calibrate(_Note(1.0, rivals, 0.0), 4_000, "T1", "T0")
    shift, _ = bot._calibration
    assert shift < 0.0
    hot = beta()
    for _ in range(8):  # every round sells for 95% of a rival's cash
        hot._calibrate(_Note(1.0, rivals, 0.0), 95_000, "T1", "T0")
    assert hot._calibration[0] > shift
