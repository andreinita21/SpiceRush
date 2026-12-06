"""Shared pieces of the arena: building agents from a spec, maps, game parameters.

An *agent spec* is a small JSON object chosen in the arena page:

    {"kind": "spicebot", "label": "SpiceBot", "set": {"roll_contracts": false}}
    {"kind": "baseline", "label": "Baseline"}
    {"kind": "opponent", "name": "shark", "label": "Shark"}

``set`` changes keys of SpiceBot's ``[strategy.adaptive]`` table (or ``[strategy.baseline]`` for
the baseline), exactly as ``--set strategy.adaptive.<key>=...`` would on competition day.
"""

from __future__ import annotations

import copy
import json
import random
import re
import tomllib
from dataclasses import replace
from pathlib import Path
from typing import Any

from spicebot.config import load_settings
from spicebot.core.model import Agent
from spicebot.rules.engine import Store, Supplier, Zone
from spicebot.rules.formulas import GameParams
from spicebot.sim.mapgen import GameMap, MapSpec, generate_map
from spicebot.sim.opponents import ALL_GROUPS, ARENA_GROUPS, GROUPS, HELD_OUT_GROUPS, all_opponents
from spicebot.strategy.baseline import BaselineAgent, BaselineConfig
from spicebot.strategy.fallback import FallbackAgent
from spicebot.strategy.registry import make_agent_from

ARENA_DIR = Path(__file__).resolve().parent
PROJECT = ARENA_DIR.parent  # spicebot/
REPO = PROJECT.parent  # SpiceRush/
VAR = PROJECT / "var" / "arena"
DEFAULT_MAP_DIR = REPO / "game-server" / "src" / "main" / "resources" / "config"


def base_settings() -> Any:
    """SpiceBot's configuration as shipped (config/defaults.toml), without any server."""
    return load_settings("simulation", config_dir=PROJECT / "config", require_server=False)


# --------------------------------------------------------------------------- agents


#: Strategies a SpiceBot entry can play (``"strategy"`` in its spec); the first is the shipped one.
#: The modules of apex_predator; each owns the keys of [strategy.apex_predator] that start with its name.
APEX_MODULES = ("supply", "pricing", "auction", "parallel")
APEX_PREFIXES = tuple(f"{m}_" for m in APEX_MODULES)

SPICEBOT_STRATEGIES = (
    "adaptive",
    "enhanced",
    "enhanced_v2",
    "enhanced_v3",
    "4:44_comeback",
    "enhanced_v4",  # the first name of 4:44_comeback
    "apex_predator",
    "apex_444",  # the auction of 4:44_comeback with the shop of apex_predator
    "gemini-carbon",
    "gemini_carbon",
)


def strategy_table(spec: dict[str, Any], strategy: dict[str, Any]) -> dict[str, Any]:
    """The ``[strategy]`` table for a SpiceBot or baseline spec, with the spec's changes applied."""
    kind = spec.get("kind")
    # A SpiceBot entry plays the adaptive strategy unless it names another one, e.g.
    # {"kind": "spicebot", "strategy": "enhanced_v2"} (the strategy in use since 5 December 2026);
    # its "set" changes keys of that strategy's table. The arena's page, presets and switch editor
    # are built on this, so it does not follow strategy.name of config/defaults.toml.
    name = (spec.get("strategy") or "adaptive") if kind == "spicebot" else "baseline"
    if kind == "spicebot" and name not in SPICEBOT_STRATEGIES:
        raise ValueError(f"strategie SpiceBot necunoscută: {name!r} (sunt: {', '.join(SPICEBOT_STRATEGIES)})")
    table = copy.deepcopy(dict(strategy))
    section = dict(table.get(name, {}))
    if spec.get("modules") is not None:
        # {"strategy": "apex_predator", "modules": ["supply"]}: only the listed modules play, every
        # on/off switch of the others is off (with all of them off it is enhanced_v3). "set" comes after.
        if name != "apex_predator":
            raise ValueError(f'"modules" is for apex_predator, not {name!r}')
        unknown = set(spec["modules"]) - set(APEX_MODULES)
        if unknown:
            raise ValueError(f"unknown apex_predator modules: {sorted(unknown)} (they are: {', '.join(APEX_MODULES)})")
        keep = tuple(f"{m}_" for m in spec["modules"])
        for key, value in list(section.items()):
            if isinstance(value, bool) and key.startswith(APEX_PREFIXES) and not key.startswith(keep):
                section[key] = False
    for key, value in (spec.get("set") or {}).items():
        section[key] = value
    table["name"] = name
    table[name] = section
    return table


def build_agent(
    spec: dict[str, Any], strategy: dict[str, Any], rng: random.Random, *, live: bool = False
) -> Agent:
    """An agent for ``spec``. ``live`` wraps it so that a failure is answered by the baseline,
    as the real bot does (`spicebot run`)."""
    kind = spec.get("kind")
    if kind in ("spicebot", "baseline"):
        table = strategy_table(spec, strategy)
        agent = make_agent_from(table)
        if live and kind == "spicebot":
            return FallbackAgent(agent, BaselineAgent(BaselineConfig.from_strategy(table)))
        return agent
    if kind == "prototype":
        # A candidate change to SpiceBot (arena/prototypes.py): SpiceBot's configuration, one decision replaced.
        from arena.prototypes import build_prototype

        table = strategy_table({**spec, "kind": "spicebot"}, strategy)
        agent = build_prototype(spec, table)
        if live:
            return FallbackAgent(agent, BaselineAgent(BaselineConfig.from_strategy(table)))
        return agent
    if kind == "opponent":
        registry = all_opponents(ALL_GROUPS)
        name = spec.get("name")
        if name not in registry:
            raise ValueError(f"necunoscut: adversarul {name!r}")
        agent = registry[name](rng)
        if live:
            return FallbackAgent(
                agent,
                BaselineAgent(BaselineConfig.from_strategy(strategy_table({"kind": "baseline"}, strategy))),
            )
        return agent
    raise ValueError(f"tip de bot necunoscut: {kind!r}")


def validate_spec(spec: dict[str, Any], strategy: dict[str, Any]) -> None:
    """Raise early (before a match starts) if a spec is wrong, e.g. a misspelt switch."""
    build_agent(spec, strategy, random.Random(0))


# --------------------------------------------------------------------------- catalog


GROUP_LABELS = {
    "challengers": "Provocatori noi (arenă)",
    "opus": "Opus (Claude): adversari independenți",
    "openai_plans": "Planuri OpenAI (ChatGPT, Codex)",
    "observed": "Observați pe serverul de antrenament (E42, E43)",
    "realfield": "Teren real: clone ale echipelor de pe serverul de antrenament",
    "hostile": "Echipa roșie: adversari care joacă împotriva lui SpiceBot",
    "holdout": "Adversari de evaluare (scriși separat)",
    "strategists": "Dezvoltare: modele și adaptare",
    "traders": "Dezvoltare: preț și aprovizionare",
    "bidders": "Dezvoltare: licitație",
}


def _switch_docs(section: str) -> list[dict[str, Any]]:
    """Keys of ``[strategy.<section>]`` in config/defaults.toml with their value and comment."""
    path = PROJECT / "config" / "defaults.toml"
    text = path.read_text(encoding="utf-8")
    values = tomllib.loads(text)["strategy"][section]
    out: list[dict[str, Any]] = []
    in_section = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("["):
            in_section = stripped == f"[strategy.{section}]"
            continue
        if not in_section:
            continue
        m = re.match(r"^([a-z_]+)\s*=\s*([^#]+?)\s*(?:#\s*(.*))?$", stripped)
        if m and m.group(1) in values:
            out.append({"key": m.group(1), "value": values[m.group(1)], "doc": (m.group(3) or "").strip()})
    return out


def _spicebot_switches() -> list[dict[str, Any]]:
    """The adaptive strategy's own keys, then the baseline keys it inherits unchanged (for example
    share_first / share_next, the share of cash it will pay for a store)."""
    own = _switch_docs("adaptive")
    seen = {d["key"] for d in own}
    inherited = [{**d, "doc": f"(din baseline) {d['doc']}".strip()} for d in _switch_docs("baseline") if d["key"] not in seen]
    return own + inherited


def _enhanced_switches(section: str = "enhanced") -> list[dict[str, Any]]:
    """An enhanced strategy (``enhanced``, ``enhanced_v2``): its own keys, then everything it
    inherits from the adaptive strategy."""
    own = _switch_docs(section)
    seen = {d["key"] for d in own}
    return own + [d for d in _spicebot_switches() if d["key"] not in seen]


def _v3_switches() -> list[dict[str, Any]]:
    own = _switch_docs("enhanced_v3")
    seen = {d["key"] for d in own}
    return own + [d for d in _enhanced_switches("enhanced_v2") if d["key"] not in seen]


def catalog() -> dict[str, Any]:
    groups = []
    for group in ARENA_GROUPS + HELD_OUT_GROUPS + GROUPS:
        bots = [
            {"name": name, "description": cls.description} for name, cls in all_opponents((group,)).items()
        ]
        groups.append({"group": group, "label": GROUP_LABELS.get(group, group), "bots": bots})
    return {
        "groups": groups,
        "spicebot_switches": _spicebot_switches(),
        "enhanced_switches": _enhanced_switches(),
        "enhanced_v2_switches": _enhanced_switches("enhanced_v2"),
        "enhanced_v3_switches": _v3_switches(),
        "apex_predator_switches": _switch_docs("apex_predator") + [
            d for d in _v3_switches() if d["key"] not in {x["key"] for x in _switch_docs("apex_predator")}
        ],
        "gemini_carbon_switches": _switch_docs("gemini-carbon") + [
            d for d in _enhanced_switches("enhanced_v2") if d["key"] not in {x["key"] for x in _switch_docs("gemini-carbon")}
        ],
        "baseline_switches": _switch_docs("baseline"),
        "params": DEFAULT_PARAMS,
        "all_groups": list(ALL_GROUPS),
    }


# --------------------------------------------------------------------------- game parameters

#: Server defaults (GameProperties.java / GameInitRequest), the values of the local practice game.
DEFAULT_PARAMS: dict[str, Any] = {
    "playingTicks": 50,
    "tickIntervalMs": 500,
    "auctionRoundDurationSeconds": 2,
    "startingBalance": 100_000,
    "auctionStrategy": "SEQUENTIAL",
    "auctionMaxStoresPerTeam": 2,
    "auctionBidCooldownMs": 500,
    "auctionPollIntervalMs": 250,
    "contractCancelPenaltyPercent": 20,
    "maxContractDurationFraction": 0.1,
    "demandPerCustomer": 1.5,
    "demandElasticityK": 3.0,
    "fulfillmentTarget": 0.8,
    "fulfillmentRewardScale": 0.02,
    "stockoutPenaltyScale": 0.05,
    "ratingDeltaScale": 0.05,
    "initialRating": 3.0,
    "minRating": 0.5,
    "maxRating": 5.0,
    "announceLength": False,
    "map": "default",  # default | generated
    "storesPerPlayer": 3.0,  # generated maps only
    "populationPerPlayer": 335.0,
    "supplierCount": 7,
    "basePriceFactor": 1.0,
}


def merged_params(cfg: dict[str, Any] | None) -> dict[str, Any]:
    out = dict(DEFAULT_PARAMS)
    for key, value in (cfg or {}).items():
        if key in out and value is not None and value != "":
            out[key] = value
    return out


def game_params(p: dict[str, Any]) -> GameParams:
    return GameParams(
        demand_per_customer=float(p["demandPerCustomer"]),
        demand_elasticity_k=float(p["demandElasticityK"]),
        fulfillment_target=float(p["fulfillmentTarget"]),
        fulfillment_reward_scale=float(p["fulfillmentRewardScale"]),
        stockout_penalty_scale=float(p["stockoutPenaltyScale"]),
        rating_delta_scale=float(p["ratingDeltaScale"]),
        initial_rating=float(p["initialRating"]),
        min_rating=float(p["minRating"]),
        max_rating=float(p["maxRating"]),
        contract_cancel_penalty_percent=int(p["contractCancelPenaltyPercent"]),
        max_contract_duration_fraction=float(p["maxContractDurationFraction"]),
    )


def server_game_fields(p: dict[str, Any]) -> dict[str, Any]:
    """The optional fields of POST /admin/game/init for these parameters."""
    return {
        "auctionStrategy": p["auctionStrategy"],
        "auctionMaxStoresPerTeam": int(p["auctionMaxStoresPerTeam"]),
        "auctionBidCooldownMs": int(p["auctionBidCooldownMs"]),
        "auctionPollIntervalMs": int(p["auctionPollIntervalMs"]),
        "contractCancelPenaltyPercent": int(p["contractCancelPenaltyPercent"]),
        "maxContractDurationFraction": float(p["maxContractDurationFraction"]),
        "demandPerCustomer": float(p["demandPerCustomer"]),
        "demandElasticityK": float(p["demandElasticityK"]),
        "fulfillmentTarget": float(p["fulfillmentTarget"]),
        "fulfillmentRewardScale": float(p["fulfillmentRewardScale"]),
        "stockoutPenaltyScale": float(p["stockoutPenaltyScale"]),
        "ratingDeltaScale": float(p["ratingDeltaScale"]),
        "initialRating": float(p["initialRating"]),
        "minRating": float(p["minRating"]),
        "maxRating": float(p["maxRating"]),
    }


# --------------------------------------------------------------------------- maps


def _yaml_items(path: Path, list_key: str) -> list[dict[str, Any]]:
    """Read the organizers' simple map YAML (a list of flat records, with one nested name list)."""
    items: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    nested: str | None = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if not line.strip() or line.strip().startswith("#") or line.strip() == f"{list_key}:":
            continue
        indent = len(line) - len(line.lstrip())
        body = line.strip()
        if body.startswith("- ") and indent <= 2:
            current = {}
            items.append(current)
            nested = None
            body = body[2:]
        elif body.startswith("- ") and nested and current is not None:
            current[nested].append(body[2:].strip())
            continue
        if current is None or ":" not in body:
            continue
        key, _, value = body.partition(":")
        key, value = key.strip(), value.strip()
        if value == "":
            nested = key
            current[key] = []
        else:
            current[key] = int(value) if re.fullmatch(r"-?\d+", value) else value
    return items


def default_map() -> GameMap:
    """The organizers' Default map, exactly as the local server loads it (8 zones, 24 stores, 7 suppliers)."""
    stores_raw = _yaml_items(DEFAULT_MAP_DIR / "stores.yaml", "stores")
    zones_raw = _yaml_items(DEFAULT_MAP_DIR / "zones.yaml", "zones")
    sups_raw = _yaml_items(DEFAULT_MAP_DIR / "suppliers.yaml", "suppliers")
    store_id = {s["name"]: i + 1 for i, s in enumerate(stores_raw)}
    stores = tuple(
        Store(i + 1, s["name"], int(s["shelfCapacity"]), None, 3.0) for i, s in enumerate(stores_raw)
    )
    zones = tuple(
        Zone(i + 1, z["name"], int(z["population"]), tuple(sorted(store_id[n] for n in z.get("stores", []))))
        for i, z in enumerate(zones_raw)
    )
    suppliers = tuple(
        Supplier(i + 1, s["name"], int(s["pricePerUnit"]), int(s["capacityPerTick"]))
        for i, s in enumerate(sups_raw)
    )
    return GameMap(zones, stores, suppliers)


def saved_map(name: str) -> GameMap:
    """A map kept in arena/maps/<name>.json, e.g. ``sunday40``: the map of the teams' unofficial practice server on
    5 December 2026 (40 stores, 14 zones, 7 suppliers), taken from that match's export (E42)."""
    path = ARENA_DIR / "maps" / f"{name}.json"
    if not path.is_file():
        raise ValueError(f"hartă necunoscută: {name!r}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return GameMap(
        tuple(Zone(z["id"], z["name"], int(z["population"]), tuple(z["stores"])) for z in data["zones"]),
        tuple(Store(s["id"], s["name"], int(s["capacity"]), None, 3.0) for s in data["stores"]),
        tuple(Supplier(s["id"], s["name"], int(s["price"]), int(s["capacity"])) for s in data["suppliers"]),
    )


def make_map(p: dict[str, Any], teams: int, seed: str) -> GameMap:
    if p.get("map", "default") == "default":
        return default_map()
    if p["map"] != "generated":
        return saved_map(str(p["map"]))
    spec = MapSpec.from_organizers(teams, REPO)
    spec = replace(
        spec,
        stores_per_player=float(p["storesPerPlayer"]),
        population_per_player=float(p["populationPerPlayer"]),
        supplier_count=max(1, int(p["supplierCount"])),
        base_price=spec.base_price * float(p["basePriceFactor"]),
    )
    return generate_map(spec, random.Random(f"{seed}/map"))


def map_summary(game_map: GameMap) -> dict[str, Any]:
    return {
        "zones": len(game_map.zones),
        "stores": len(game_map.stores),
        "suppliers": len(game_map.suppliers),
        "population": game_map.population,
        "prices": sorted({s.price for s in game_map.suppliers}),
    }


def map_for_upload(game_map: GameMap) -> dict[str, Any]:
    """The arguments of Organizer.upload_map for a generated map."""
    names = {s.id: s.name.replace(" ", "") for s in game_map.stores}
    return {
        "stores": {names[s.id]: s.capacity for s in game_map.stores},
        "zones": {
            z.name.replace(" ", ""): (z.population, [names[i] for i in z.store_ids]) for z in game_map.zones
        },
        "suppliers": {s.name.replace(" ", ""): (s.price, s.capacity) for s in game_map.suppliers},
    }


def dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)
