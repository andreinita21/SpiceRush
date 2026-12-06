"""`enhanced_v3` (src/spicebot/strategy/enhanced_v3.py): `enhanced_v2` whose supplier premium rises
to ``evidence_premium`` at a supplier where one of our contracts lost the queue (E41)."""

from __future__ import annotations

import dataclasses

from conftest import make_settings
from sim_harness import random_world
from spicebot.api.contract import PHASE_PLAYING
from spicebot.core.model import AuctionRules, ContractInfo, Observation, SubmitContract
from spicebot.sim.adapter import observe
from spicebot.strategy.adaptive import AdaptiveConfig
from spicebot.strategy.baseline import BaselineAgent, BaselineConfig
from spicebot.strategy.enhanced_v2 import EnhancedV2Agent, EnhancedV2Config
from spicebot.strategy.enhanced_v3 import EnhancedV3Agent
from spicebot.strategy.registry import make_agent_from

STRATEGY = make_settings(profile="simulation").strategy
RULES = AuctionRules(100_000, 10, 250, 500, 2, 1, 1_000_000)


def v3() -> EnhancedV3Agent:
    agent = make_agent_from({**STRATEGY, "name": "enhanced_v3"})
    assert isinstance(agent, EnhancedV3Agent)
    return agent


def playing_obs(seed: int = 3) -> Observation:
    world = random_world(seed, teams=3, ticks=300)
    me = next(t for t in world.balance if any(s.owner == t for s in world.stores.values()))
    return observe(world, me, auction=RULES, phase=PHASE_PLAYING)


def queued(obs: Observation, supplier_id: int, signed: int) -> ContractInfo:
    store_id = obs.my_store_ids[0]
    return ContractInfo(9_001, supplier_id, store_id, 5, 20, 10, None, signed + 10, "QUEUED")


def test_only_enhanced_v3_turns_the_evidence_on_and_it_is_the_strategy_in_use() -> None:
    assert STRATEGY["name"] == "enhanced_v3"
    assert v3().cfg.evidence_premium == 5 and v3().cfg.evidence_memory == 50
    assert EnhancedV2Config.from_strategy(STRATEGY).evidence_premium == 0
    assert AdaptiveConfig.from_strategy(STRATEGY).evidence_premium == 0
    assert BaselineConfig.from_strategy(STRATEGY).evidence_premium == 0


def test_enhanced_v3_replaces_no_method_of_enhanced_v2() -> None:
    inherited = {name for klass in EnhancedV2Agent.__mro__ for name in vars(klass)}
    own = {name for name, value in vars(EnhancedV3Agent).items() if callable(value)}
    assert own & inherited <= {"__init__"}


def test_a_lost_queue_raises_the_premium_at_that_supplier_only_and_for_a_while() -> None:
    agent = v3()
    obs = playing_obs()
    sup_a, sup_b = sorted(obs.suppliers)[:2]
    base = agent.cfg.queue_premium
    assert agent._premium(obs, sup_a) == base
    # Signed at tick T, still queued at T + 1: not yet evidence (it could activate this tick).
    agent.actions(dataclasses.replace(obs, tick=11, contracts=(queued(obs, sup_a, signed=10),)))
    assert agent._premium(dataclasses.replace(obs, tick=11), sup_a) == base
    # Still queued at T + 2: the queue was lost.
    agent.actions(dataclasses.replace(obs, tick=12, contracts=(queued(obs, sup_a, signed=10),)))
    assert agent._premium(dataclasses.replace(obs, tick=12), sup_a) == 5
    assert agent._premium(dataclasses.replace(obs, tick=12), sup_b) == base
    assert agent._premium(dataclasses.replace(obs, tick=12 + 50), sup_a) == 5
    assert agent._premium(dataclasses.replace(obs, tick=12 + 51), sup_a) == base


def test_the_evidence_of_one_game_does_not_reach_the_next() -> None:
    """The live bot plays every round of the competition with the same strategy object. Until
    6 December 2026 a queue lost at tick 480 of one game kept the premium raised from the first tick
    of the next (``tick - lost`` was negative, so "within the memory"), at every such supplier."""
    agent = v3()
    obs = playing_obs()
    sup = sorted(obs.suppliers)[0]
    base = agent.cfg.queue_premium
    for tick in (480, 481, 482):
        agent.actions(dataclasses.replace(obs, tick=tick, contracts=(queued(obs, sup, signed=480),)))
    assert agent._premium(dataclasses.replace(obs, tick=482), sup) == 5
    # The next game: the tick counter starts again.
    agent.actions(dataclasses.replace(obs, tick=1))
    assert agent._queue_lost == {} and agent._queued_since == {}
    assert agent._premium(dataclasses.replace(obs, tick=1), sup) == base
    # Evidence dated after the present tick is never "fresh", whatever put it there.
    agent._queue_lost[sup] = 300
    assert agent._premium(dataclasses.replace(obs, tick=2), sup) == base


def test_the_raised_offer_is_still_capped_at_the_next_dearer_list_price() -> None:
    agent = v3()
    obs = playing_obs()
    ladder = sorted(obs.suppliers.values(), key=lambda s: (s.price, s.id))
    cheap = ladder[0]
    dearer = min(s.price for s in ladder if s.price > cheap.price)
    agent._queue_lost[cheap.id] = obs.tick
    orders, _ = agent._order(obs, obs.my_store_ids[0], 10, 10, 10**9, {}, {}, 1.0, 10**9)
    offers = {o.supplier_id: o.price for o in orders if isinstance(o, SubmitContract)}
    if cheap.id in offers:
        assert offers[cheap.id] == min(cheap.price + 5, dearer)


def test_without_evidence_enhanced_v3_plays_exactly_like_enhanced_v2() -> None:
    """Same world, same seats: while no queue is lost the two strategies take the same actions."""
    obs = playing_obs(7)
    two = make_agent_from({**STRATEGY, "name": "enhanced_v2"})
    three = v3()
    assert list(two.actions(obs)) == list(three.actions(obs))


def test_the_baseline_fallback_keeps_list_plus_one() -> None:
    agent = BaselineAgent(BaselineConfig.from_strategy(STRATEGY))
    obs = playing_obs()
    sup = sorted(obs.suppliers)[0]
    agent._queue_lost[sup] = obs.tick
    assert agent._premium(obs, sup) == agent.cfg.queue_premium
