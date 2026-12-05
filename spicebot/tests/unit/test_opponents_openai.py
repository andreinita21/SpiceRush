"""Opponents of the "openai_plans" group: legality in whole games (auction and play, both auction
modes, short and long games), determinism, and the behaviour that sets each plan apart."""

from __future__ import annotations

import random

import pytest

from sim_harness import DEFAULT_PARAMS as P
from sim_harness import play, random_world
from spicebot.core.model import AuctionRules, RoundInfo
from spicebot.rules.engine import Limits
from spicebot.sim.auction import SEQUENTIAL, ZONE_PARALLEL
from spicebot.sim.game import GameConfig, run_game
from spicebot.sim.mapgen import MapSpec, generate_map
from spicebot.sim.opponents import ARENA_GROUPS, GROUPS, all_opponents
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.sim.opponents.openai_plans import (
    OPPONENTS,
    AstraCapBreaker,
    AstraMerchant,
    Gpt62Blackout,
    _OpenAIPlan,
)

FAST_RULES = AuctionRules(100_000, 2, 250, 500, 2, 1, 1_000_000)
each_class = pytest.mark.parametrize("cls", OPPONENTS, ids=lambda c: c.name)


def test_group_is_an_arena_group_with_unique_names() -> None:
    assert "openai_plans" in ARENA_GROUPS
    names = [cls.name for cls in OPPONENTS]
    assert tuple(all_opponents(("openai_plans",))) == tuple(names)
    assert not set(names) & set(all_opponents(GROUPS))
    for cls in OPPONENTS:
        assert cls.description and "\n" not in cls.description
        assert cls.name == cls.name.lower() and " " not in cls.name


@each_class
@pytest.mark.parametrize("seed", (11, 12))
def test_whole_games_among_copies_are_legal(cls: type[BaseOpponent], seed: int) -> None:
    rng = random.Random(seed)
    teams, ticks = rng.randint(4, 6), rng.randint(40, 80)
    world = random_world(seed, teams=teams, ticks=ticks)
    agents = {team: cls(random.Random(seed * 100 + i)) for i, team in enumerate(world.balance)}
    result = play(world, agents, seed=seed)
    assert world.finished
    assert result.rejected_total == 0
    assert result.overspend == []


@each_class
def test_same_seed_same_game(cls: type[BaseOpponent]) -> None:
    def scores() -> dict[str, int]:
        world = random_world(31, teams=4, ticks=40)
        return play(world, {t: cls(random.Random(i)) for i, t in enumerate(world.balance)}, seed=31).scores

    assert scores() == scores()


@pytest.mark.parametrize("strategy", (SEQUENTIAL, ZONE_PARALLEL))
@pytest.mark.parametrize("seed", (3, 4))
def test_complete_games_with_auction_leave_nobody_storeless_by_mistake(strategy: str, seed: int) -> None:
    """The nine plans against each other and development opponents, auction included."""
    others = list(all_opponents(GROUPS).values())
    random.Random(seed).shuffle(others)
    kinds = list(OPPONENTS) + others[:5]
    agents = {f"T{i + 1:02d}": k(random.Random(f"{seed}/{i}")) for i, k in enumerate(kinds)}
    game_map = generate_map(MapSpec.from_organizers(len(agents)), random.Random(f"{seed}/map"))
    config = GameConfig(P, 120, FAST_RULES, auction_strategy=strategy, reveal_game_length=True,
                        limits=Limits(256, 5000), beliefs=P, membership_known=True)
    result = run_game(game_map, agents, config, random.Random(f"{seed}/game"))
    rows = [row for row in result.teams.values() if row.agent in {c.name for c in OPPONENTS}]
    assert len(rows) == len(OPPONENTS)
    assert all(row.rejected_actions == 0 and row.agent_errors == 0 for row in rows)
    assert sum(1 for row in rows if row.stores > 0) >= len(OPPONENTS) - 1


def test_cap_breaker_opens_just_above_a_sixty_percent_cap() -> None:
    bot = AstraCapBreaker(random.Random(0))
    world = random_world(5, teams=4, ticks=500, owned=False)
    from spicebot.sim.adapter import observe

    me = next(iter(world.balance))
    obs = observe(world, me, auction=FAST_RULES, phase="AUCTION", reveal_game_length=True)
    richest = max(s.balance for s in obs.standings if s.team != obs.me)
    assert bot._rival_cap_breaker(obs) == int(0.6 * richest) + 1
    sid = next(iter(obs.stores))
    rnd = RoundInfo(1, obs.stores[sid].name, sid, obs.stores[sid].capacity, (), 0, None, 0)
    assert bot._early_bid(obs, rnd, 10**9) == int(0.6 * richest) + 1


def test_zone_average_is_recovered_from_the_rating_change() -> None:
    """price 44, full fulfilment, rating +0.001 -> average 44 / (1 - (0.001 - 0.004) / 0.05) = 41.5."""
    bot = AstraMerchant(random.Random(0))
    reward = (1.0 - P.fulfillment_target) * P.fulfillment_reward_scale
    x = (0.001 - reward) / P.rating_delta_scale
    assert 44 / (1 - x) == pytest.approx(41.509, abs=1e-3)
    assert bot._multiplier(None, 0, 3.0) == pytest.approx(1.08 - 20 * 0.012)  # type: ignore[arg-type]
    assert bot._multiplier(None, 0, 4.6) == pytest.approx(1.08)  # type: ignore[arg-type]


def test_blackout_attacks_below_the_average_then_harvests() -> None:
    bot = Gpt62Blackout(random.Random(0))

    class _O:
        tick = 10

    assert bot._multiplier(_O(), 0, 3.0) == 0.90  # type: ignore[arg-type]
    _O.tick = 250
    assert bot._multiplier(_O(), 0, 4.95) == 1.03  # type: ignore[arg-type]
    assert issubclass(Gpt62Blackout, _OpenAIPlan)


# ---------------------------------------------------------------- round 2 (O2)


def _auction_obs(seed: int = 5):
    from spicebot.sim.adapter import observe

    world = random_world(seed, teams=4, ticks=500, owned=False)
    me = next(iter(world.balance))
    return observe(world, me, auction=FAST_RULES, phase="AUCTION", rounds_closed=0, reveal_game_length=True)


def test_round_two_bots_are_registered_after_the_round_one_bots() -> None:
    from spicebot.sim.opponents.openai_plans import OPPONENTS_V2

    assert set(OPPONENTS_V2) <= set(OPPONENTS)
    assert len(OPPONENTS) == 25
    assert all(not cls.roll for cls in OPPONENTS_V2)  # no routine cancellation when rolling


def test_quality_filter_relaxes_as_the_auction_runs_out() -> None:
    import dataclasses

    from spicebot.sim.opponents.openai_plans import AstraMerchantV2

    bot = AstraMerchantV2(random.Random(0))
    obs = _auction_obs()
    n = len(obs.stores)
    assert bot._quality_floor(obs) == pytest.approx(0.70)
    half = dataclasses.replace(obs, rounds_closed=n // 2 + 1)
    assert bot._quality_floor(half) == pytest.approx(0.35)
    late = dataclasses.replace(obs, rounds_closed=int(0.8 * n) + 1)
    assert bot._quality_floor(late) == 0.0


def test_market_reference_uses_the_prior_until_enough_closings() -> None:
    from spicebot.sim.opponents.openai_plans import AstraPortfolioBreaker

    bot = AstraPortfolioBreaker(random.Random(0))
    obs = _auction_obs()
    sid = next(iter(obs.stores))
    rnd = RoundInfo(1, obs.stores[sid].name, sid, obs.stores[sid].capacity, (), 0, None, 0)
    assert bot._market(obs, rnd, 0.8) == pytest.approx(0.30 * FAST_RULES.starting_balance)
    bot._ratios = {i: r for i, r in enumerate([0.01, 0.02, 0.03, 0.04, 0.05])}
    value = bot._value(obs, sid, (), obs.stores[sid].capacity)
    assert bot._market(obs, rnd, 0.5) == pytest.approx(0.03 * value)


def test_parallel_exposure_counts_only_the_largest_possible_payments() -> None:
    import dataclasses

    from spicebot.sim.opponents.openai_plans import AstraMerchantV2, Gpt6AtlasV2

    obs = _auction_obs()
    sids = list(obs.stores)[:4]
    rounds = tuple(
        RoundInfo(i, obs.stores[s].name, s, obs.stores[s].capacity, (), bid, obs.me, 0)
        for i, (s, bid) in enumerate(zip(sids[:3], (30_000, 20_000, 10_000), strict=True))
    )
    target = RoundInfo(9, obs.stores[sids[3]].name, sids[3], obs.stores[sids[3]].capacity, (), 0, None, 0)
    obs = dataclasses.replace(obs, open_rounds=(*rounds, target))
    assert Gpt6AtlasV2(random.Random(0))._exposure(obs, target) == 30_000  # two slots: the largest other lead
    assert AstraMerchantV2(random.Random(0))._exposure(obs, target) == 60_000  # Astra counts every exposure
