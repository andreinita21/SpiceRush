"""Scenario families: how the conditions of each simulated game are drawn.

Families are data (``config/scenarios.toml``). A family never fixes a game; it describes a
distribution, and :func:`draw_scenario` turns it into one concrete game using only the random
generator it is given. Same generator state, same game.
"""

from __future__ import annotations

import random
import tomllib
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Any

from spicebot.config import ConfigError, SimulationSettings
from spicebot.core.model import AuctionRules
from spicebot.rules.engine import Limits
from spicebot.rules.formulas import GameParams
from spicebot.sim.auction import SEQUENTIAL, ZONE_PARALLEL
from spicebot.sim.game import GameConfig
from spicebot.sim.mapgen import MapSpec

SCENARIO_FILE = "scenarios.toml"
MAP_ORGANIZERS = "organizers"
MAP_RANDOMIZED = "randomized"
_MAPS = (MAP_ORGANIZERS, MAP_RANDOMIZED)


@dataclass(frozen=True, slots=True)
class Family:
    name: str
    description: str
    map: str
    playing_ticks: tuple[int, ...]
    #: Inclusive range of team counts; ``None`` = the configured default.
    teams: tuple[int, int] | None = None
    zone_parallel_share: float = 0.0
    reveal_share: float = 0.0
    param_jitter: float = 0.0
    rules_jitter: float = 0.0
    clones: int = 0
    #: Probability that the map carries no geometry (zone membership hidden during the auction).
    hidden_membership_share: float = 0.0
    #: Map settings forced to a value whatever the map kind, e.g. ``{"stores_per_player": 1.0}``.
    map_spec: dict[str, float] = field(default_factory=dict)
    #: Auction settings forced to a value, e.g. ``{"max_stores_per_team": 3}``.
    rules: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Scenario:
    family: str
    teams: int
    map_spec: MapSpec
    config: GameConfig


def _share(name: str, key: str, value: Any, *, upper: float = 1.0) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not 0 <= value <= upper:
        raise ConfigError(
            f"scenarios [{name}] {key}: expected a number between 0 and {upper:g}, got {value!r}"
        )
    return float(value)


def parse_family(name: str, raw: dict[str, Any]) -> Family:
    known = {f for f in Family.__dataclass_fields__ if f != "name"}
    unknown = sorted(set(raw) - known)
    if unknown:
        raise ConfigError(f"scenarios [{name}] unknown key(s): {', '.join(unknown)}")
    if raw.get("map") not in _MAPS:
        raise ConfigError(
            f"scenarios [{name}] map: must be one of {', '.join(_MAPS)}; got {raw.get('map')!r}"
        )
    ticks = raw.get("playing_ticks")
    if (
        not isinstance(ticks, list)
        or not ticks
        or any(isinstance(t, bool) or not isinstance(t, int) or t < 1 for t in ticks)
    ):
        raise ConfigError(f"scenarios [{name}] playing_ticks: expected a non-empty list of positive integers")
    teams = raw.get("teams")
    if teams is not None and (
        not isinstance(teams, list)
        or len(teams) != 2
        or any(isinstance(t, bool) or not isinstance(t, int) for t in teams)
        or not 2 <= teams[0] <= teams[1]
    ):
        raise ConfigError(f"scenarios [{name}] teams: expected [low, high] with 2 <= low <= high")
    clones = raw.get("clones", 0)
    if isinstance(clones, bool) or not isinstance(clones, int) or clones < 0:
        raise ConfigError(f"scenarios [{name}] clones: expected a non-negative integer")
    forced_map = _forced(name, "map_spec", raw.get("map_spec", {}), MapSpec, skip=("players",))
    forced_rules = _forced(name, "rules", raw.get("rules", {}), AuctionRules, integers=True)
    return Family(
        name=name,
        description=str(raw.get("description", "")),
        map=raw["map"],
        playing_ticks=tuple(ticks),
        teams=None if teams is None else (teams[0], teams[1]),
        zone_parallel_share=_share(name, "zone_parallel_share", raw.get("zone_parallel_share", 0.0)),
        reveal_share=_share(name, "reveal_share", raw.get("reveal_share", 0.0)),
        param_jitter=_share(name, "param_jitter", raw.get("param_jitter", 0.0), upper=0.9),
        rules_jitter=_share(name, "rules_jitter", raw.get("rules_jitter", 0.0), upper=0.9),
        clones=clones,
        hidden_membership_share=_share(
            name, "hidden_membership_share", raw.get("hidden_membership_share", 0.0)
        ),
        map_spec=forced_map,
        rules=forced_rules,
    )


def _forced(
    name: str, key: str, raw: Any, cls: type, *, skip: tuple[str, ...] = (), integers: bool = False
) -> dict[str, Any]:
    """A table of settings to force, checked against the fields of ``cls``."""
    if not isinstance(raw, dict):
        raise ConfigError(f"scenarios [{name}] {key}: expected a table")
    allowed = {f.name for f in fields(cls)} - set(skip)
    unknown = sorted(set(raw) - allowed)
    if unknown:
        raise ConfigError(f"scenarios [{name}] {key}: unknown key(s) {', '.join(unknown)}")
    for k, v in raw.items():
        ok = isinstance(v, int) if integers else isinstance(v, int | float)
        if isinstance(v, bool) or not ok or v <= 0:
            raise ConfigError(f"scenarios [{name}] {key}.{k}: expected a positive number, got {v!r}")
    return dict(raw)


def load_families(config_dir: Path, file: str | Path = SCENARIO_FILE) -> dict[str, Family]:
    """The families of one scenario file: ``file`` is a name inside ``config_dir`` or a path."""
    path = Path(file)
    if not path.is_absolute() and not path.exists():
        path = config_dir / path
    try:
        with path.open("rb") as fh:
            raw = tomllib.load(fh)
    except FileNotFoundError as e:
        raise ConfigError(f"scenario file not found: {path}") from e
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: invalid TOML: {e}") from e
    families: dict[str, Family] = {}
    for name, table in raw.items():
        if not isinstance(table, dict):
            raise ConfigError(f"{path}: top-level key {name!r} must be a table")
        families[name] = parse_family(name, table)
    if not families:
        raise ConfigError(f"{path}: no scenario family defined")
    return families


def default_rules(sim: SimulationSettings) -> AuctionRules:
    return AuctionRules(
        sim.starting_balance,
        sim.round_duration_s,
        sim.poll_interval_ms,
        sim.bid_cooldown_ms,
        sim.max_stores_per_team,
        sim.min_bid,
        sim.max_bid,
    )


def jitter_params(believed: GameParams, amount: float, rng: random.Random) -> GameParams:
    """Rule parameters that differ from ``believed`` by up to ``amount`` (a fraction), within the
    ranges the server accepts. Ratings bounds are left alone: ratings are published every tick."""
    if amount <= 0:
        return believed

    def factor() -> float:
        return rng.uniform(1.0 - amount, 1.0 + amount)

    return replace(
        believed,
        demand_per_customer=believed.demand_per_customer * factor(),
        demand_elasticity_k=believed.demand_elasticity_k * factor(),
        fulfillment_target=min(1.0, believed.fulfillment_target * factor()),
        fulfillment_reward_scale=believed.fulfillment_reward_scale * factor(),
        stockout_penalty_scale=believed.stockout_penalty_scale * factor(),
        rating_delta_scale=believed.rating_delta_scale * factor(),
        contract_cancel_penalty_percent=max(
            0, min(100, round(believed.contract_cancel_penalty_percent * factor()))
        ),
        max_contract_duration_fraction=min(1.0, believed.max_contract_duration_fraction * factor()),
    )


def jitter_rules(rules: AuctionRules, amount: float, rng: random.Random) -> AuctionRules:
    """Auction settings away from the defaults. Bots read these from the API, so this tests
    adaptation to announced settings, not robustness to wrong beliefs."""
    if amount <= 0:
        return rules
    return replace(
        rules,
        starting_balance=max(
            rules.min_bid, round(rules.starting_balance * rng.uniform(1.0 - amount, 1.0 + amount))
        ),
        max_stores_per_team=max(1, rules.max_stores_per_team + rng.choice((-1, 0, 0, 1))),
        round_duration_s=max(1, round(rules.round_duration_s * rng.choice((0.5, 1.0, 2.0)))),
        bid_cooldown_ms=max(1, round(rules.bid_cooldown_ms * rng.choice((0.5, 1.0, 2.0)))),
    )


def draw_teams(family: Family, sim: SimulationSettings, rng: random.Random) -> int:
    if family.teams is None:
        return sim.teams
    return rng.randint(family.teams[0], family.teams[1])


def draw_scenario(
    family: Family,
    *,
    teams: int,
    sim: SimulationSettings,
    beliefs: GameParams,
    rng: random.Random,
) -> Scenario:
    """One concrete game of ``family`` for ``teams`` teams. ``beliefs`` are the rule parameters the
    bots are told; the true ones equal them unless the family asks for ``param_jitter``."""
    spec = MapSpec.from_organizers(teams)
    if family.map == MAP_RANDOMIZED:
        spec = spec.randomized(rng)
    spec = replace(spec, **family.map_spec)
    config = GameConfig(
        params=jitter_params(beliefs, family.param_jitter, rng),
        playing_ticks=rng.choice(family.playing_ticks),
        rules=replace(jitter_rules(default_rules(sim), family.rules_jitter, rng), **family.rules),
        auction_strategy=ZONE_PARALLEL if rng.random() < family.zone_parallel_share else SEQUENTIAL,
        reveal_game_length=rng.random() < family.reveal_share,
        limits=Limits(sim.max_live_contracts, sim.max_total_contracts),
        beliefs=beliefs,
        membership_known=rng.random() >= family.hidden_membership_share,
    )
    return Scenario(family.name, teams, spec, config)
