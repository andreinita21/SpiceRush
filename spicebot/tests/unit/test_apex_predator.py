"""`apex_predator` (src/spicebot/strategy/apex_predator.py): `enhanced_v3` with four modules of its
own (src/spicebot/strategy/apex/), each behaviour behind a switch of `[strategy.apex_predator]`.

The tests of each module are in ``test_apex_<module>.py``; here is what holds for the whole: how it
is built, that nothing in it has a default in code, that a module replaces a method of the
strategies below only on purpose, and that with every switch off it is `enhanced_v3`, decision for
decision.
"""

from __future__ import annotations

import dataclasses
import tomllib
from pathlib import Path
from typing import Any

from arena.fastsim import expand_roster, play_one

from conftest import make_settings
from spicebot.strategy.apex.auction import AuctionMixin
from spicebot.strategy.apex.parallel import ParallelMixin
from spicebot.strategy.apex.pricing import PricingMixin
from spicebot.strategy.apex.supply import SupplyMixin
from spicebot.strategy.apex_predator import ApexPredatorAgent, ApexPredatorConfig
from spicebot.strategy.enhanced_v3 import EnhancedV3Agent, EnhancedV3Config
from spicebot.strategy.registry import STRATEGIES, make_agent_from

STRATEGY = make_settings(profile="simulation").strategy
DEFAULTS = Path(__file__).resolve().parents[2] / "config" / "defaults.toml"
PREFIXES = ("supply_", "pricing_", "auction_", "parallel_")
MODULES = (AuctionMixin, ParallelMixin, PricingMixin, SupplyMixin)

#: Methods of the strategies below that a module replaces on purpose (it handles its case and hands
#: everything else to ``super()``). A method that is not listed and has the name of one below
#: changes what their code calls without anybody having decided it (5 December: a helper named
#: ``_chances`` made every bid for a first store at risk raise).
MEANT: dict[type, set[str]] = {
    AuctionMixin: {"__init__", "auction_bid", "_choose_bid", "_single_bid"},
    ParallelMixin: {"__init__", "_choose_bid"},  # its own state, and the bid while several rounds are open
    PricingMixin: {"__init__", "actions", "_learn_rival_prices", "_best_for_rating"},
    SupplyMixin: {"__init__", "actions", "_order", "_retiring", "_retire", "_pipeline", "_duration"},
}


def own_keys() -> dict[str, Any]:
    return tomllib.loads(DEFAULTS.read_text(encoding="utf-8"))["strategy"]["apex_predator"]


def switched_off() -> dict[str, Any]:
    """Every on/off switch of the modules, off."""
    return {key: False for key, value in own_keys().items() if isinstance(value, bool)}


def test_it_is_built_by_name_on_top_of_enhanced_v3() -> None:
    assert "apex_predator" in STRATEGIES
    agent = make_agent_from({**STRATEGY, "name": "apex_predator"})
    assert isinstance(agent, ApexPredatorAgent) and isinstance(agent, EnhancedV3Agent)
    assert agent.name == "apex_predator"
    assert [k.__name__ for k in type(agent).__mro__[:6]] == [
        "ApexPredatorAgent", "AuctionMixin", "ParallelMixin", "PricingMixin", "SupplyMixin", "EnhancedV3Agent"]
    # It reads everything enhanced_v3 reads, with the same values, unless a key of its own says otherwise.
    v3 = dataclasses.asdict(EnhancedV3Config.from_strategy(STRATEGY))
    mine = dataclasses.asdict(agent.cfg)
    overridden = set(own_keys()) & set(v3)
    assert {k: v for k, v in mine.items() if k in v3 and k not in overridden} == {
        k: v for k, v in v3.items() if k not in overridden}


def test_every_key_of_its_own_belongs_to_a_module_and_none_has_a_default_in_code() -> None:
    v3_fields = {f.name for f in dataclasses.fields(EnhancedV3Config)}
    own_fields = [f for f in dataclasses.fields(ApexPredatorConfig) if f.name not in v3_fields]
    for f in own_fields:
        assert f.name.startswith(PREFIXES), f"{f.name}: a key of apex_predator starts with one of {PREFIXES}"
        assert f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING, (
            f"{f.name} carries a default in code")
    declared = {k for k in own_keys() if k not in v3_fields}
    assert declared == {f.name for f in own_fields}, "config/defaults.toml and ApexPredatorConfig list the same keys"


def test_a_module_replaces_a_method_of_the_strategies_below_only_on_purpose() -> None:
    below = {name for klass in EnhancedV3Agent.__mro__ for name in vars(klass)}
    for module in MODULES:
        own = {name for name, value in vars(module).items()
               if callable(value) or isinstance(value, (staticmethod, classmethod, property))}
        assert own & below <= MEANT[module], (module.__name__, sorted((own & below) - MEANT[module]))
    # Two modules never define the same name: the class order would silently pick one.
    seen: dict[str, str] = {}
    for module in MODULES:
        for name, value in vars(module).items():
            if name.startswith("__") or not (callable(value) or isinstance(value, (staticmethod, classmethod, property))):
                continue
            if name in below:
                continue  # a cooperative override, checked above
            assert name not in seen, f"{name} is defined by {seen[name]} and {module.__name__}"
            seen[name] = module.__name__


def _play(spec: dict[str, Any], auction: str, seed: str) -> list[tuple[Any, ...]]:
    roster = [{"kind": "spicebot", "label": "Focus"},
              *[{"kind": "opponent", "name": n, "label": n}
                for n in ("kelly_bidder", "shark", "price_warrior", "supply_baron", "claude_plan", "monopolist")]]
    seats = expand_roster(roster)
    for seat in seats:
        if seat["entry"] == "Focus":
            seat["spec"] = spec
    rec = play_one({"index": 0, "series": 0, "seed": seed, "map_seed": seed, "seats": seats,
                    "params": {"map": "generated", "playingTicks": 60, "auctionStrategy": auction,
                               "auctionRoundDurationSeconds": 2, "announceLength": False}})
    assert rec["error"] is None, rec["error"]
    return [(r["team"], r["rank"], r["score"], r["stores"], r["paid"], r["sold"], r["rejected"], r["errors"])
            for r in rec["rows"]]


def test_with_every_switch_off_it_plays_exactly_like_enhanced_v3() -> None:
    off = {"kind": "spicebot", "strategy": "apex_predator", "set": switched_off()}
    v3 = {"kind": "spicebot", "strategy": "enhanced_v3"}
    for auction in ("SEQUENTIAL", "ZONE_PARALLEL"):
        for seed in ("apex-identity-1", "apex-identity-2"):
            assert _play(off, auction, seed) == _play(v3, auction, seed), (auction, seed)


def test_it_plays_whole_games_without_an_error_or_a_rejected_action() -> None:
    spec = {"kind": "spicebot", "strategy": "apex_predator"}
    for auction in ("SEQUENTIAL", "ZONE_PARALLEL"):
        rows = _play(spec, auction, "apex-clean")
        me = next(r for r in rows if r[0] == "Focus")
        assert me[3] >= 1, "it owns a store"
        assert me[6] == 0 and me[7] == 0, f"rejected actions {me[6]}, errors {me[7]}"


def test_a_spec_can_keep_only_some_modules() -> None:
    from arena.core import strategy_table

    only_supply = strategy_table({"kind": "spicebot", "strategy": "apex_predator", "modules": ["supply"]}, STRATEGY)
    section = only_supply["apex_predator"]
    for key, value in own_keys().items():
        if isinstance(value, bool) and not key.startswith("supply_"):
            assert section[key] is False, key
        elif key.startswith("supply_"):
            assert section[key] == value, key
    none = strategy_table({"kind": "spicebot", "strategy": "apex_predator", "modules": []}, STRATEGY)["apex_predator"]
    assert {k: v for k, v in none.items() if k in switched_off()} == switched_off()
    later = strategy_table({"kind": "spicebot", "strategy": "apex_predator", "modules": [],
                            "set": {"pricing_plan": True}}, STRATEGY)["apex_predator"]
    assert later["pricing_plan"] is True, '"set" is applied after "modules"'
