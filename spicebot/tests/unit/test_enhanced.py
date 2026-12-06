"""SpiceBot enhanced (src/spicebot/strategy/enhanced.py): configuration, the prize auction, secure
zones and the tie-break. The shop is the adaptive strategy's and is covered by test_adaptive.py."""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from conftest import make_settings
from sim_harness import DEFAULT_RULES, auction_observation, random_world, round_for
from spicebot.config import ConfigError
from spicebot.strategy.adaptive import AdaptiveAgent, AdaptiveConfig
from spicebot.strategy.enhanced import EnhancedAgent, EnhancedConfig
from spicebot.strategy.fallback import FallbackAgent
from spicebot.strategy.registry import make_agent, make_agent_from

STRATEGY = make_settings(profile="simulation").strategy
OFF = {"prize_auction": False, "secure_zone_worth": 1.0, "tie_spread": 0}


def enhanced(**changes: Any) -> EnhancedAgent:
    table = {**STRATEGY, "enhanced": {**STRATEGY["enhanced"], **changes}}
    return EnhancedAgent(EnhancedConfig.from_strategy(table))


def adaptive() -> AdaptiveAgent:
    return AdaptiveAgent(AdaptiveConfig.from_strategy(STRATEGY))


# ---------------------------------------------------------------------- configuration


def test_enhanced_table_is_laid_over_the_adaptive_and_baseline_tables() -> None:
    agent = enhanced()
    assert agent.name == "enhanced"
    assert agent.cfg.share_first == STRATEGY["adaptive"]["share_first"]  # inherited from adaptive
    assert agent.cfg.reserve_ticks == STRATEGY["baseline"]["reserve_ticks"]  # inherited from baseline
    assert enhanced(share_first=0.5).cfg.share_first == 0.5  # a key repeated in [strategy.enhanced] wins
    assert agent.cfg.prize_auction is STRATEGY["enhanced"]["prize_auction"]


def test_enhanced_parameters_have_no_default_in_code_and_unknown_keys_fail() -> None:
    with_default = [f.name for f in dataclasses.fields(EnhancedConfig) if f.default is not dataclasses.MISSING]
    assert not with_default
    with pytest.raises(ConfigError):
        enhanced(prize_auctoin=True)
    with pytest.raises(ConfigError):
        enhanced(prize_split_high=1.5)


def test_the_shipped_strategy_is_4_44_comeback_and_the_others_are_chosen_by_name() -> None:
    # 4:44_comeback (first named enhanced_v4) on branch openai-arena since 6 December 2026
    # (docs/EXPERIMENTS.md, E47); before that enhanced_v3 (E41), enhanced_v2 (E39), and until
    # then "adaptive".
    assert STRATEGY["name"] == "4:44_comeback"
    assert type(make_agent_from(STRATEGY)).__name__ == "EnhancedV4Agent"
    assert type(make_agent_from({**STRATEGY, "name": "enhanced_v4"})).__name__ == "EnhancedV4Agent"
    assert type(make_agent_from({**STRATEGY, "name": "enhanced_v3"})).__name__ == "EnhancedV3Agent"
    assert type(make_agent_from({**STRATEGY, "name": "enhanced_v2"})).__name__ == "EnhancedV2Agent"
    assert type(make_agent_from({**STRATEGY, "name": "adaptive"})) is AdaptiveAgent
    assert type(make_agent_from({**STRATEGY, "name": "enhanced"})) is EnhancedAgent
    live = make_agent(make_settings({"strategy": {"name": "enhanced"}}, profile="simulation"))
    assert isinstance(live, FallbackAgent) and live.name == "enhanced"


# ---------------------------------------------------------------------- auction


def _auction_cases() -> list[tuple[Any, Any]]:
    cases = []
    for seed in range(12):
        w = random_world(seed, teams=5, owned=False)
        for sid in sorted(w.stores)[:4]:
            obs = auction_observation(w, "T0", rules=DEFAULT_RULES)
            cases.append((obs, round_for(w, sid, high_bid=1_000 * (seed % 4), leader="T1" if seed % 3 else None)))
    return cases


def test_with_its_additions_off_it_bids_exactly_like_the_adaptive_strategy() -> None:
    for obs, rnd in _auction_cases():
        for final in (False, True):
            assert enhanced(**OFF).auction_bid(obs, rnd, final=final) == adaptive().auction_bid(obs, rnd, final=final)


def test_prize_bids_only_at_the_final_call_and_within_what_it_may_bid() -> None:
    seen = 0
    for obs, rnd in _auction_cases():
        agent = enhanced(tie_spread=0)
        assert agent._choose_bid(obs, rnd, final=False) is None or len(obs.open_rounds) > 1 or not obs.my_store_ids
        bid = agent.auction_bid(obs, rnd, final=True)
        if bid is None:
            continue
        seen += 1
        assert DEFAULT_RULES.min_bid <= bid <= min(obs.balance, DEFAULT_RULES.max_bid)
        assert bid > rnd.high_bid
    assert seen > 0


def test_for_the_best_store_on_the_map_it_offers_more_than_the_adaptive_strategy() -> None:
    higher = lower = 0
    for seed in range(20):
        w = random_world(seed, teams=5, owned=False, ticks=600)
        # One store of ours already, so the first-store protection does not decide.
        mine = min(w.stores)
        w.stores[mine].owner = "T0"
        obs = auction_observation(w, "T0", rules=DEFAULT_RULES, rounds_closed=1, auctioned=(mine,))
        agent = enhanced(tie_spread=0)
        entries = agent._entries(obs)
        best = max((sid for sid in agent._unsold(obs)), key=lambda sid: agent._adds(obs, sid, entries))
        rnd = round_for(w, best, high_bid=2_000, leader="T1")
        ours, theirs = agent.auction_bid(obs, rnd, final=True), adaptive().auction_bid(obs, rnd, final=True)
        higher += (ours or 0) > (theirs or 0)
        lower += (ours or 0) < (theirs or 0)
    assert higher > lower


def test_a_zone_held_entirely_is_worth_more_with_secure_zones_on() -> None:
    w = random_world(3, teams=4, owned=False)
    zone = max(w.zones, key=lambda z: len(z.store_ids))
    assert len(zone.store_ids) >= 2
    first, last = zone.store_ids[0], zone.store_ids[-1]
    for sid in zone.store_ids[:-1]:
        w.stores[sid].owner = "T0"
    obs = auction_observation(w, "T0", rules=DEFAULT_RULES, auctioned=tuple(zone.store_ids[:-1]))
    plain, secure = enhanced(secure_zone_worth=1.0), enhanced(secure_zone_worth=1.3)
    mine = set(obs.my_store_ids) | {last}
    assert first in mine
    assert secure._portfolio(obs, mine, set()) > plain._portfolio(obs, mine, set())


def test_the_tie_break_adds_a_few_credits_fixed_by_the_team_name() -> None:
    w = random_world(1, teams=5, owned=False)
    a = auction_observation(w, "T0", rules=DEFAULT_RULES)
    b = auction_observation(w, "T3", rules=DEFAULT_RULES)
    agent_a, agent_b = enhanced(tie_spread=97), enhanced(tie_spread=97)
    extra_a = agent_a._tie_break(a, 10_000) - 10_000  # type: ignore[operator]
    extra_b = agent_b._tie_break(b, 10_000) - 10_000  # type: ignore[operator]
    assert 1 <= extra_a <= 97 and 1 <= extra_b <= 97
    assert agent_a._tie_break(a, 20_000) == 20_000 + extra_a  # the same offset every time
    assert agent_a._tie_break(a, a.balance) == a.balance  # never above what we have
    assert enhanced(tie_spread=0)._tie_break(a, 10_000) == 10_000


# ---------------------------------------------------------------------- arena


def test_an_arena_spicebot_entry_can_play_the_enhanced_strategy() -> None:
    import random

    from arena.core import build_agent, catalog

    strategy = dict(STRATEGY)
    agent = build_agent({"kind": "spicebot", "strategy": "enhanced", "set": {"tie_spread": 5}}, strategy, random.Random(0))
    assert isinstance(agent, EnhancedAgent) and agent.cfg.tie_spread == 5
    assert type(build_agent({"kind": "spicebot"}, strategy, random.Random(0))) is AdaptiveAgent
    with pytest.raises(ValueError):
        build_agent({"kind": "spicebot", "strategy": "nope"}, strategy, random.Random(0))
    # Live matches (arena/live_runner.py) wrap every bot except the baseline in a baseline fallback,
    # so opponents and the baseline entry must build there too, not only SpiceBot entries.
    for spec in ({"kind": "opponent", "name": "shark"}, {"kind": "spicebot", "strategy": "enhanced"},
                 {"kind": "spicebot", "strategy": "enhanced_v2"}):
        assert isinstance(build_agent(spec, strategy, random.Random(0), live=True), FallbackAgent)
    assert type(build_agent({"kind": "baseline"}, strategy, random.Random(0), live=True)).__name__ == "BaselineAgent"
    keys = {s["key"] for s in catalog()["enhanced_switches"]}
    assert {"prize_auction", "secure_zone_worth", "share_first", "roll_contracts"} <= keys
    v2 = {s["key"] for s in catalog()["enhanced_v2_switches"]}
    assert {"parallel_bar", "split_high", "share_first", "roll_contracts"} <= v2
    assert type(build_agent({"kind": "spicebot", "strategy": "enhanced_v2"}, strategy, random.Random(0))).__name__ == "EnhancedV2Agent"
