"""Opponents of the "observed" group (rivals modelled on the practice matches against other teams,
E42-E47): legality in whole games, determinism, and the price each kind charges."""

from __future__ import annotations

import random
from dataclasses import replace

import pytest

from sim_harness import play, random_world
from spicebot.api.contract import PHASE_PLAYING
from spicebot.core.model import AuctionRules
from spicebot.sim.adapter import observe
from spicebot.sim.opponents import ARENA_GROUPS, GROUPS, all_opponents
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.sim.opponents.observed import OPPONENTS, HouseLeader, HumanLeader, RatingInvestor

RULES = AuctionRules(100_000, 2, 250, 500, 2, 1, 1_000_000)
each_class = pytest.mark.parametrize("cls", OPPONENTS, ids=lambda c: c.name)


def test_group_is_an_arena_group_with_unique_names() -> None:
    assert "observed" in ARENA_GROUPS
    names = [cls.name for cls in OPPONENTS]
    assert tuple(all_opponents(("observed",))) == tuple(names)
    assert not set(names) & set(all_opponents(GROUPS))
    for cls in OPPONENTS:
        assert cls.description and "\n" not in cls.description


@each_class
@pytest.mark.parametrize("seed", (11, 12))
def test_whole_games_among_copies_are_legal(cls: type[BaseOpponent], seed: int) -> None:
    rng = random.Random(seed)
    world = random_world(seed, teams=rng.randint(4, 6), ticks=rng.randint(40, 80))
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


def shared_store(cls: type[BaseOpponent], tick: int, rating: float = 3.0) -> tuple[BaseOpponent, object, int]:
    """An agent of ``cls``, what it sees at ``tick`` of a 500-tick game, and a store of its own
    that shares a zone with a rival."""
    world = random_world(5, teams=4, ticks=500)
    agent = cls(random.Random(1))
    for team in world.balance:
        obs = observe(world, team, auction=RULES, phase=PHASE_PLAYING)
        for sid in obs.my_store_ids:
            if agent._rivals_in_zones(obs, sid):  # type: ignore[attr-defined]
                stores = {**obs.stores, sid: replace(obs.stores[sid], rating=rating)}
                return agent, replace(obs, tick=tick, stores=stores), sid
    raise AssertionError("no store shares a zone with a rival in this world")


def test_the_investor_sells_at_0_64_of_the_profit_price_until_mid_game_then_climbs_to_0_96() -> None:
    def factor(tick: int) -> float:
        agent, obs, sid = shared_store(RatingInvestor, tick)
        return agent._pricing_factor(obs, sid)  # type: ignore[attr-defined]

    assert factor(0) == factor(100) == factor(225) == 0.64
    assert 0.64 < factor(300) < factor(400) < factor(499) <= 0.96
    assert factor(300) == pytest.approx(0.64 + 0.32 * (0.6 - 0.45) / 0.55)
    assert factor(500) == pytest.approx(0.96)


def test_the_leaders_charge_what_the_exports_show() -> None:
    house, obs, sid = shared_store(HouseLeader, 50)
    assert house._pricing_factor(obs, sid) == 0.78  # type: ignore[attr-defined]
    house, obs, sid = shared_store(HouseLeader, 50, rating=5.0)
    assert house._pricing_factor(obs, sid) == 0.84  # type: ignore[attr-defined]
    human, obs, sid = shared_store(HumanLeader, 50)
    assert human._pricing_factor(obs, sid) == 0.70  # type: ignore[attr-defined]
    human, obs, sid = shared_store(HumanLeader, 150)
    assert human._pricing_factor(obs, sid) == 0.79  # type: ignore[attr-defined]
    human, obs, sid = shared_store(HumanLeader, 150, rating=5.0)
    assert human._pricing_factor(obs, sid) == 0.96  # type: ignore[attr-defined]
