"""opus-gamma: the equilibrium machinery (policy class, fictitious play, the likelihood of the field's
real play, the public batch order) and the repeated-game pricing (cooperation, tit for tat,
forgiveness)."""

from __future__ import annotations

import random

import pytest

from sim_harness import DEFAULT_PARAMS, DEFAULT_RULES, random_world, round_for
from spicebot.api.contract import PHASE_AUCTION
from spicebot.core.model import Observation, RoundInfo
from spicebot.rules.engine import Store, Supplier, World, Zone
from spicebot.sim.adapter import apply, mask_membership, observe, shared_view
from spicebot.sim.auction import zone_batches
from spicebot.sim.opponents.opus.gamma import GRID, OpusGamma, _Note, policy_bid
from spicebot.sim.opponents.opus.kit import reservation, zone_rows

P = DEFAULT_PARAMS
RULES = DEFAULT_RULES


def gamma(seed: int = 0) -> OpusGamma:
    return OpusGamma(random.Random(seed))


def auction_obs(
    world: World, team: str, open_rounds: tuple[RoundInfo, ...] = (), closed: dict[int, int] | None = None
) -> Observation:
    closed = closed or {}
    return observe(
        world,
        team,
        auction=RULES,
        phase=PHASE_AUCTION,
        open_rounds=open_rounds,
        rounds_closed=len(closed),
        auctioned_store_ids=list(closed),
        closing_bids=list(closed.values()),
        closing_prices=dict(closed),
    )


def duo(ticks: int = 300) -> World:
    """A shares zone North with B and holds zone East alone."""
    owners = {1: "A", 2: "B", 3: "A"}
    return World(
        P,
        playing_ticks=ticks,
        zones=[Zone(1, "North", 400, (1, 2)), Zone(2, "East", 300, (3,))],
        stores=[Store(i, f"S{i}", 400, owner, P.initial_rating, 30, 50) for i, owner in owners.items()],
        suppliers=[Supplier(1, "cheap", 20, 800), Supplier(2, "dear", 24, 900)],
        balances={"A": 100_000, "B": 100_000},
    )


# ---------------------------------------------------------------- the policy class


def test_policy_bids_follow_quality_hold_cutoff_and_desperation() -> None:
    policy = (0.5, 0.6, 0.5, 2.0)
    assert policy_bid(policy, 100_000, 1, 1.0, 0.0) == pytest.approx(50_000)
    assert policy_bid(policy, 100_000, 2, 1.0, 0.0) == pytest.approx(30_000)  # a second slot to fill
    assert policy_bid(policy, 100_000, 1, 0.8, 0.0) == pytest.approx(50_000 * 0.64)
    assert policy_bid(policy, 100_000, 1, 0.4, 0.0) == 0.0  # under the cutoff
    assert policy_bid(policy, 100_000, 1, 0.4, 0.9) == pytest.approx(90_000)  # no store, last stores
    assert policy_bid((1.2, 1.0, 0.0, 1.0), 100_000, 1, 1.0, 0.0) == pytest.approx(100_000)  # capped
    assert len(set(GRID)) == len(GRID)


def test_fictitious_play_keeps_a_mixture_and_is_deterministic() -> None:
    world = random_world(5, teams=12, ticks=500, owned=False)
    rnd = round_for(world, 3)
    obs = auction_obs(world, "T0", (rnd,))
    a, b = gamma(1), gamma(1)
    first = a._fictitious_play(a._setup(obs, None), 6)
    assert first == b._fictitious_play(b._setup(obs, None), 6)
    assert sum(a._eq) == pytest.approx(1.0)
    assert a._fp_n == 6
    assert max(a._eq) > 1.0 / len(GRID)  # best replies have gathered weight


def test_the_likelihood_prefers_the_policy_that_predicts_the_closing_price() -> None:
    bot = gamma()
    note = _Note(1.0, 30, [("R1", 100_000.0, 2, False), ("R2", 100_000.0, 2, False)])
    near = (0.5, 1.0, 0.0, 1.0)  # bids 50 000
    far = (0.1, 1.0, 0.0, 1.0)  # bids 10 000
    assert bot._likelihood(near, note, "R1", 50_000.0, "T0") > bot._likelihood(
        far, note, "R1", 50_000.0, "T0"
    )
    # Nobody bid: policies that stay out explain it best.
    shy = (0.5, 1.0, 0.85, 1.0)
    low = _Note(0.5, 30, note.rivals)
    assert bot._likelihood(shy, low, None, 0.0, "T0") > bot._likelihood(near, low, None, 0.0, "T0")


def test_the_parallel_batch_order_is_the_servers() -> None:
    world = random_world(9, teams=8, ticks=100, owned=False)
    obs = auction_obs(world, "T0")
    ranks = gamma()._batch_ranks(obs)
    assert ranks is not None
    batches = zone_batches(world, sorted(world.stores))
    for rank, batch in enumerate(batches):
        assert {ranks[sid] for sid in batch} == {rank}


def test_bids_only_at_the_final_call_and_keeps_a_cash_floor() -> None:
    world = random_world(3, teams=10, ticks=500, owned=False)
    for seed in range(4):
        rnd = round_for(world, seed + 1)
        obs = auction_obs(world, "T0", (rnd,))
        bot = gamma(seed)
        assert bot.auction_bid(obs, rnd, final=False) is None
        amount = bot.auction_bid(obs, rnd, final=True)
        if amount is not None:
            assert 0 < amount <= obs.balance - bot.floor_share * RULES.starting_balance


def test_learning_moves_the_belief_toward_the_field() -> None:
    world = random_world(4, teams=10, ticks=500, owned=False)
    ids = sorted(world.stores)
    bot = gamma()
    before = bot._belief()
    for k, sid in enumerate(ids[:6]):
        rnd = round_for(world, sid, round_id=k + 1)
        bot._note(auction_obs(world, "T0", (rnd,), {s: 900 for s in ids[:k]}), rnd)
        world.stores[sid].owner = f"T{k + 1}"
    bot._learn(auction_obs(world, "T0", (), {s: 900 for s in ids[:6]}))
    assert bot._evidence == 6
    after = bot._belief()
    # Rivals paying under 1% of their cash: the belief now favours the timid policies.
    timid = [k for k, pol in enumerate(GRID) if pol[0] <= 0.1]
    assert sum(after[k] for k in timid) > sum(before[k] for k in timid)


# ---------------------------------------------------------------- the repeated pricing game


def playing(world: World, team: str = "A") -> Observation:
    return observe(world, team, auction=RULES)


def test_cooperates_with_a_reciprocating_rival_answers_an_undercut_then_forgives() -> None:
    world = duo()
    obs = playing(world)
    bot = gamma()
    rows = zone_rows(obs, 1)
    assert rows is not None
    cost, left = 21.0, 250.0
    # A rival that does not answer our prices: the stage game's best reply, which buys rating.
    stage = bot._price(obs, 1, rows, 300, cost, left)
    bot._reactive_until[1] = obs.tick + 50  # a reciprocating rival: cooperation can be enforced
    coop = bot._price(obs, 1, rows, 300, cost, left)
    assert stage < coop
    # A monopoly zone: the most profitable price for a full shelf, (R + c) / 2 give or take a credit.
    alone = zone_rows(obs, 3)
    assert alone is not None
    assert abs(bot._price(obs, 3, alone, 300, cost, left) - (reservation(obs) + cost) / 2.0) <= 1.0
    # The rival found far under our cooperative price: a defection, answered by the stage best reply.
    bot._rival_price[1] = coop * 0.75
    bot._judge(obs, rows, coop, coop)
    assert bot._punish_until[1] == obs.tick + bot.punish_ticks
    assert bot._price(obs, 1, rows, 300, cost, left) < coop
    # Forgiveness: once the punishment is over cooperation is offered again.
    bot._punish_until[1] = obs.tick - 1
    bot._rival_price[1] = float(coop)
    assert bot._price(obs, 1, rows, 300, cost, left) == coop


def test_a_rival_whose_price_follows_ours_counts_as_reciprocating() -> None:
    world = duo()
    obs = playing(world)
    rows = zone_rows(obs, 1)
    assert rows is not None
    ours = [44, 44, 40, 40, 44, 44, 38, 38, 44, 44, 41, 41, 44, 44]
    follower, stubborn = gamma(), gamma()
    for t, price in enumerate(ours):
        echo = ours[t - 2] if t >= 2 else 44
        follower._rival_price[1] = float(echo)
        follower._judge(obs, rows, 44, price)
        stubborn._rival_price[1] = 43.0
        stubborn._judge(obs, rows, 44, price)
    assert follower._reactive_until.get(1, -1) > obs.tick
    assert stubborn._reactive_until.get(1, -1) < obs.tick


def test_thin_shelf_is_priced_up_and_empty_one_shut() -> None:
    world = duo()
    obs = playing(world)
    bot = gamma()
    rows = zone_rows(obs, 1)
    assert rows is not None
    full = bot._price(obs, 1, rows, 400, 21.0, 250.0)
    thin = bot._price(obs, 1, rows, 5, 21.0, 250.0)
    assert thin > full
    assert bot._price(obs, 1, rows, 0, 21.0, 250.0) == bot.closed(obs)


def test_a_rival_price_is_read_back_from_our_rating_change() -> None:
    world = duo(ticks=40)
    bot = gamma()
    rival_price = 35
    world.stores[2].price, world.stores[2].stock = rival_price, 400
    for _ in range(3):
        obs = playing(world)
        acts = list(bot.actions(obs))
        assert apply(world, "A", acts) == []
        world.stores[2].stock = 400
        world.step()
    bot.actions(playing(world))
    assert bot._rival_price.get(1) == pytest.approx(rival_price, abs=3.0)


def test_hidden_zones_count_the_expected_owners_of_their_unseen_stores() -> None:
    world = random_world(6, teams=10, ticks=500, owned=False)
    rnd = round_for(world, 1)
    seen = auction_obs(world, "T0", (rnd,))
    blind = observe(
        world,
        "T0",
        auction=RULES,
        phase=PHASE_AUCTION,
        open_rounds=(rnd,),
        rounds_closed=0,
        auctioned_store_ids=[],
        closing_bids=[],
        closing_prices={},
        shared=mask_membership(shared_view(world), [1]),
    )
    bot = gamma()
    full = bot._setup(seen, rnd)
    hidden = bot._setup(blind, rnd)
    assert sum(full.base) == 0  # nothing owned yet, every store placed in its zone
    assert sum(hidden.base) > 0  # unseen stores stand in their zones as expected owners
    bot.unseen_owners = False
    assert sum(bot._setup(blind, rnd).base) == 0


def test_never_bids_over_what_the_richest_rival_could_pay() -> None:
    world = random_world(7, teams=6, ticks=500, owned=False)
    for team in world.balance:
        if team != "T0":
            world.balance[team] = 20_000
    for sid in sorted(world.stores)[:4]:
        rnd = round_for(world, sid)
        obs = auction_obs(world, "T0", (rnd,))
        amount = gamma(sid).auction_bid(obs, rnd, final=True)
        assert amount is None or amount <= 20_001
