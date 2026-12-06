"""Layered, validated configuration.

Precedence (lowest to highest):
    config/defaults.toml < config/profiles/<profile>.toml < environment (.env, SPICEBOT_*) < explicit overrides

Design rules:
  * this module holds no tunable values: every default lives in ``config/defaults.toml``;
  * secrets are accepted only from the environment and never appear in ``repr`` or in logs;
  * unknown sections or keys are errors, so a typo cannot silently fall back to a default;
  * switching environment (development, simulation, demo, production) is a matter of
    selecting a profile and setting the URL and key, never of editing source code.
"""

from __future__ import annotations

import dataclasses
import os
import re
import tomllib
import typing
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType, UnionType
from typing import Any
from urllib.parse import urlsplit

ENV_PREFIX = "SPICEBOT_"
PROFILES = ("development", "simulation", "demo", "production")
#: Profiles that talk to a real server and therefore need a URL and an API key.
LIVE_PROFILES = ("development", "demo", "production")

# API contract (game-server config/InputSanitizer.java): keys are 1-64 chars of [A-Za-z0-9_-].
_API_KEY_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
_SHORTCUTS = {"URL": ("server", "base_url"), "API_KEY": ("server", "api_key")}
#: Read by the local-server tooling (tools/local_organizer.py), never by the bot. They are accepted
#: here so that a shell prepared for a local test match does not keep the bot from starting.
_TOOLING = {"TEST_URL", "TEST_ADMIN_SECRET"}
_RESERVED = {"PROFILE", "CONFIG_DIR", *_SHORTCUTS, *_TOOLING}


class ConfigError(Exception):
    """Raised when configuration is missing, malformed or inconsistent."""


def _f(
    *,
    gt: float | None = None,
    ge: float | None = None,
    le: float | None = None,
    choices: tuple[str, ...] | None = None,
    secret: bool = False,
    optional: bool = False,
    env_only: bool = False,
) -> Any:
    meta = {"gt": gt, "ge": ge, "le": le, "choices": choices, "secret": secret, "env_only": env_only}
    return field(default=None, metadata=meta) if optional else field(metadata=meta)


@dataclass(frozen=True, slots=True)
class ServerSettings:
    base_url: str = _f()
    verify_tls: bool = _f()
    api_key: str | None = _f(secret=True, optional=True, env_only=True)

    def __repr__(self) -> str:  # never leak the key through logging or tracebacks
        return f"ServerSettings(base_url={self.base_url!r}, verify_tls={self.verify_tls}, api_key=<redacted>)"


@dataclass(frozen=True, slots=True)
class HttpSettings:
    connect_timeout_s: float = _f(gt=0)
    read_timeout_s: float = _f(gt=0)
    write_timeout_s: float = _f(gt=0)
    pool_timeout_s: float = _f(gt=0)
    max_connections: int = _f(ge=1)
    max_keepalive_connections: int = _f(ge=0)
    keepalive_expiry_s: float = _f(gt=0)


@dataclass(frozen=True, slots=True)
class RetrySettings:
    read_attempts: int = _f(ge=1, le=10)
    idempotent_write_attempts: int = _f(ge=1, le=10)
    backoff_base_s: float = _f(gt=0)
    backoff_cap_s: float = _f(gt=0)
    jitter: float = _f(ge=0, le=1)


@dataclass(frozen=True, slots=True)
class RateLimitSettings:
    requests_per_s: float = _f(gt=0)
    requests_burst: float = _f(ge=1)
    mutations_per_s: float = _f(gt=0)
    mutations_burst: float = _f(ge=1)
    decrease_factor: float = _f(gt=0, le=1)
    min_rate_fraction: float = _f(gt=0, le=1)
    recovery_s: float = _f(gt=0)


@dataclass(frozen=True, slots=True)
class BreakerSettings:
    failure_threshold: int = _f(ge=1)
    open_s: float = _f(gt=0)


@dataclass(frozen=True, slots=True)
class StreamSettings:
    reconnect_base_s: float = _f(gt=0)
    reconnect_cap_s: float = _f(gt=0)
    jitter: float = _f(ge=0, le=1)
    opens_per_minute: float = _f(gt=0)
    opens_burst: float = _f(ge=1)
    limit_backoff_s: float = _f(gt=0)
    stale_after_s: float = _f(gt=0)
    recovery_s: float = _f(gt=0)
    contested_window_s: float = _f(gt=0)
    contested_closes: int = _f(ge=1)


@dataclass(frozen=True, slots=True)
class RuntimeSettings:
    log_level: str = _f(choices=("DEBUG", "INFO", "WARNING", "ERROR"))
    log_format: str = _f(choices=("json", "text"))
    var_dir: str = _f()
    journal: bool = _f()


@dataclass(frozen=True, slots=True)
class AuctionTimingSettings:
    snipe_margin_ms: float = _f(ge=0)
    assumed_rtt_ms: float = _f(gt=0)
    calibration_samples: int = _f(ge=0, le=200)
    calibration_spacing_ms: float = _f(gt=0)
    prewarm_ms: float = _f(ge=0)
    bid_connection: bool = _f()
    bid_warm_ms: float = _f(ge=0)
    latency_percentile: float = _f(gt=0, le=100)
    latency_min_samples: int = _f(ge=1)
    playing_wait_polls: float = _f(ge=0)
    playing_wait_extra_s: float = _f(ge=0)
    playing_wait_step_ms: float = _f(gt=0)


@dataclass(frozen=True, slots=True)
class PlayingTimingSettings:
    decision_fraction: float = _f(gt=0, le=1)
    assumed_tick_ms: float = _f(gt=0)
    event_grace_ms: float = _f(ge=0)
    watchdog_ticks: float = _f(gt=1)
    tick_interval_smoothing: float = _f(gt=0, le=1)
    supplier_wait_ms: float = _f(ge=0)


@dataclass(frozen=True, slots=True)
class LifecycleSettings:
    identify_interval_s: float = _f(gt=0)
    state_poll_s: float = _f(gt=0)
    housekeeping_s: float = _f(gt=0)
    forever: bool = _f()


@dataclass(frozen=True, slots=True)
class SimulationSettings:
    teams: int = _f(ge=1)
    playing_ticks: int = _f(ge=1, le=100_000)
    starting_balance: int = _f(ge=1)
    round_duration_s: int = _f(ge=1)
    poll_interval_ms: int = _f(ge=1)
    bid_cooldown_ms: int = _f(ge=1)
    max_stores_per_team: int = _f(ge=1)
    min_bid: int = _f(ge=1)
    max_bid: int = _f(ge=1)
    max_live_contracts: int = _f(ge=1)
    max_total_contracts: int = _f(ge=1)
    workers: int = _f(ge=0)
    seed: int = _f(ge=0)
    games_per_family: int = _f(ge=1)
    rounds_per_series: int = _f(ge=1)
    finalists: int = _f(ge=1)


@dataclass(frozen=True, slots=True)
class GameParamValues:
    """Game parameters the API does not expose. Every field is optional.

    Used twice: ``overrides`` (values announced by the organizers, trusted) and ``priors``
    (documented server defaults, used as starting beliefs and checked against observations).
    """

    playing_ticks: int | None = _f(ge=1, le=100_000, optional=True)
    tick_interval_ms: int | None = _f(ge=1, optional=True)
    demand_per_customer: float | None = _f(ge=0, optional=True)
    demand_elasticity_k: float | None = _f(gt=0, optional=True)
    fulfillment_target: float | None = _f(ge=0, le=1, optional=True)
    fulfillment_reward_scale: float | None = _f(ge=0, optional=True)
    stockout_penalty_scale: float | None = _f(ge=0, optional=True)
    rating_delta_scale: float | None = _f(ge=0, optional=True)
    initial_rating: float | None = _f(gt=0, optional=True)
    min_rating: float | None = _f(gt=0, optional=True)
    max_rating: float | None = _f(gt=0, optional=True)
    contract_cancel_penalty_percent: int | None = _f(ge=0, le=100, optional=True)
    max_contract_duration_fraction: float | None = _f(gt=0, le=1, optional=True)

    def known(self) -> dict[str, Any]:
        return {
            f.name: getattr(self, f.name)
            for f in dataclasses.fields(self)
            if getattr(self, f.name) is not None
        }


_SECTIONS: dict[str, type] = {
    "server": ServerSettings,
    "http": HttpSettings,
    "retry": RetrySettings,
    "rate_limit": RateLimitSettings,
    "breaker": BreakerSettings,
    "stream": StreamSettings,
    "runtime": RuntimeSettings,
    "auction": AuctionTimingSettings,
    "playing": PlayingTimingSettings,
    "lifecycle": LifecycleSettings,
    "simulation": SimulationSettings,
    "overrides": GameParamValues,
    "priors": GameParamValues,
}
#: Free-form section, validated by the strategy that consumes it.
_FREE_SECTIONS = ("strategy",)


@dataclass(frozen=True, slots=True)
class Settings:
    profile: str
    config_dir: Path
    server: ServerSettings
    http: HttpSettings
    retry: RetrySettings
    rate_limit: RateLimitSettings
    breaker: BreakerSettings
    stream: StreamSettings
    runtime: RuntimeSettings
    auction: AuctionTimingSettings
    playing: PlayingTimingSettings
    lifecycle: LifecycleSettings
    simulation: SimulationSettings
    overrides: GameParamValues
    priors: GameParamValues
    strategy: Mapping[str, Any]

    @property
    def is_live(self) -> bool:
        return self.profile in LIVE_PROFILES

    @property
    def project_dir(self) -> Path:
        return self.config_dir.parent

    @property
    def var_dir(self) -> Path:
        p = Path(self.runtime.var_dir)
        return p if p.is_absolute() else self.project_dir / p

    def secrets(self) -> tuple[str, ...]:
        """Values that must never reach a log line."""
        return tuple(s for s in (self.server.api_key,) if s)

    def describe(self) -> dict[str, Any]:
        """Effective configuration with secrets masked, safe to log."""
        out: dict[str, Any] = {"profile": self.profile, "config_dir": str(self.config_dir)}
        for name, cls in _SECTIONS.items():
            section = getattr(self, name)
            values = {}
            for f in dataclasses.fields(cls):
                v = getattr(section, f.name)
                if f.metadata.get("secret"):
                    v = "<set>" if v else "<unset>"
                if v is not None:
                    values[f.name] = v
            out[name] = values
        out["strategy"] = dict(self.strategy)
        return out


# --------------------------------------------------------------------------- loading


def default_config_dir() -> Path:
    """``<project>/config`` for the source layout ``<project>/src/spicebot/config.py``."""
    return Path(__file__).resolve().parents[2] / "config"


def read_dotenv(path: Path) -> dict[str, str]:
    """Minimal ``.env`` reader: ``KEY=VALUE`` lines, ``#`` comments, optional quotes."""
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        key, sep, value = line.partition("=")
        key = key.strip()
        if not sep or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            raise ConfigError(f"{path.name}:{lineno}: expected KEY=VALUE")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        out[key] = value
    return out


def _scalar(text: str) -> Any:
    """``true``, ``0.5``, ``12`` or ``"quoted"`` as their value; anything else as the text itself."""
    import json

    try:
        return json.loads(text)
    except ValueError:
        return text.strip()


def _read_toml(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as fh:
            return tomllib.load(fh)
    except FileNotFoundError as e:
        raise ConfigError(f"configuration file not found: {path}") from e
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: invalid TOML: {e}") from e


def _merge(base: dict[str, Any], extra: Mapping[str, Any], origin: str) -> None:
    for section, values in extra.items():
        if not isinstance(values, Mapping):
            raise ConfigError(f"{origin}: top-level key {section!r} must be a table")
        target = base.setdefault(section, {})
        if section in _FREE_SECTIONS:
            _deep_update(target, values)
        else:
            target.update(values)


def _deep_update(target: dict[str, Any], extra: Mapping[str, Any]) -> None:
    for k, v in extra.items():
        if isinstance(v, Mapping) and isinstance(target.get(k), dict):
            _deep_update(target[k], v)
        else:
            target[k] = dict(v) if isinstance(v, Mapping) else v


def _field_type(cls: type, f: dataclasses.Field) -> tuple[type, bool]:
    """Return (scalar type, is_optional) for a dataclass field."""
    hint = typing.get_type_hints(cls)[f.name]
    if isinstance(hint, UnionType) or typing.get_origin(hint) is typing.Union:
        args = [a for a in typing.get_args(hint) if a is not type(None)]
        return args[0], True
    return hint, False


def _coerce(section: str, key: str, value: Any, typ: type, *, from_env: bool) -> Any:
    where = f"{section}.{key}"
    if from_env:
        text = str(value).strip()
        if typ is bool:
            if text.lower() in ("1", "true", "yes", "on"):
                return True
            if text.lower() in ("0", "false", "no", "off"):
                return False
            raise ConfigError(f"{where}: expected a boolean, got {text!r}")
        try:
            return typ(text)
        except ValueError as e:
            raise ConfigError(f"{where}: expected {typ.__name__}, got {text!r}") from e
    if typ is float and isinstance(value, int) and not isinstance(value, bool):
        return float(value)
    if typ is int and isinstance(value, bool):
        raise ConfigError(f"{where}: expected int, got a boolean")
    if not isinstance(value, typ):
        raise ConfigError(f"{where}: expected {typ.__name__}, got {type(value).__name__}")
    return value


def _check(section: str, key: str, value: Any, meta: Mapping[str, Any]) -> None:
    where = f"{section}.{key}"
    if isinstance(value, float) and value != value:  # NaN
        raise ConfigError(f"{where}: must be a finite number")
    if meta.get("gt") is not None and not value > meta["gt"]:
        raise ConfigError(f"{where}: must be > {meta['gt']}, got {value}")
    if meta.get("ge") is not None and not value >= meta["ge"]:
        raise ConfigError(f"{where}: must be >= {meta['ge']}, got {value}")
    if meta.get("le") is not None and not value <= meta["le"]:
        raise ConfigError(f"{where}: must be <= {meta['le']}, got {value}")
    if meta.get("choices") is not None and value not in meta["choices"]:
        raise ConfigError(f"{where}: must be one of {', '.join(meta['choices'])}; got {value!r}")


def _build_section(name: str, cls: type, raw: Mapping[str, Any], env_keys: set[str]) -> Any:
    fields = {f.name: f for f in dataclasses.fields(cls)}
    unknown = sorted(set(raw) - set(fields))
    if unknown:
        raise ConfigError(f"[{name}] unknown setting(s): {', '.join(unknown)}")
    kwargs: dict[str, Any] = {}
    for key, f in fields.items():
        typ, optional = _field_type(cls, f)
        if key not in raw or raw[key] is None:
            if optional:
                kwargs[key] = None
                continue
            raise ConfigError(f"{name}.{key}: required setting is missing (add it to config/defaults.toml)")
        value = _coerce(name, key, raw[key], typ, from_env=key in env_keys)
        _check(name, key, value, f.metadata)
        kwargs[key] = value
    return cls(**kwargs)


def _validate_url(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ConfigError("server.base_url: must be an http(s) URL such as https://host:port")
    if parts.username or parts.password:
        raise ConfigError("server.base_url: must not contain credentials")
    if parts.query or parts.fragment:
        raise ConfigError("server.base_url: must not contain a query string or fragment")
    return url.rstrip("/")


def load_settings(
    profile: str | None = None,
    *,
    config_dir: Path | str | None = None,
    env: Mapping[str, str] | None = None,
    overrides: Mapping[str, Mapping[str, Any]] | None = None,
    require_server: bool | None = None,
) -> Settings:
    """Load and validate the effective configuration.

    ``env`` defaults to ``os.environ`` layered over ``<project>/.env``. ``require_server`` defaults
    to "the profile is live"; pass ``False`` for tools that never open a connection.
    """
    environ: Mapping[str, str] = os.environ if env is None else env
    cfg_dir = Path(config_dir or environ.get(ENV_PREFIX + "CONFIG_DIR") or default_config_dir()).resolve()
    if env is None:
        environ = {**read_dotenv(cfg_dir.parent / ".env"), **os.environ}

    profile = profile or environ.get(ENV_PREFIX + "PROFILE") or ""
    if profile not in PROFILES:
        raise ConfigError(
            f"no valid profile selected (got {profile!r}); set {ENV_PREFIX}PROFILE or pass --profile "
            f"with one of: {', '.join(PROFILES)}"
        )

    merged: dict[str, Any] = {}
    for path in (cfg_dir / "defaults.toml", cfg_dir / "profiles" / f"{profile}.toml"):
        data = _read_toml(path)
        for section_name, cls in _SECTIONS.items():
            for f in dataclasses.fields(cls):
                if f.metadata.get("env_only") and f.name in data.get(section_name, {}):
                    raise ConfigError(
                        f"{path.name}: {section_name}.{f.name} must not be stored in a file; "
                        f"set it in the environment instead"
                    )
        _merge(merged, data, path.name)

    unknown_sections = sorted(set(merged) - set(_SECTIONS) - set(_FREE_SECTIONS))
    if unknown_sections:
        raise ConfigError(f"unknown configuration section(s): {', '.join(unknown_sections)}")

    env_keys: dict[str, set[str]] = {}

    def set_from_env(section: str, key: str, value: str, var: str) -> None:
        if section in _FREE_SECTIONS:
            # Free-form sections may be nested: SPICEBOT_STRATEGY__ADAPTIVE__ROLL_CONTRACTS=false.
            # Their values have no declared type, so they are read like TOML/JSON scalars.
            path = key.split("__")
            if not all(path):
                raise ConfigError(f"{var}: empty name between '__'")
            target = merged.setdefault(section, {})
            for part in path[:-1]:
                if not isinstance(target.setdefault(part, {}), dict):
                    raise ConfigError(f"{var}: {section}.{part} is a value, not a table")
                target = target[part]
            target[path[-1]] = _scalar(value)
            return
        if section not in _SECTIONS:
            raise ConfigError(f"{var}: unknown configuration section {section!r}")
        merged.setdefault(section, {})[key] = value
        env_keys.setdefault(section, set()).add(key)

    for var, value in environ.items():
        if not var.startswith(ENV_PREFIX):
            continue
        name = var[len(ENV_PREFIX) :]
        if name in _SHORTCUTS:
            if value != "":
                set_from_env(*_SHORTCUTS[name], value, var)
        elif "__" in name:
            section, _, key = name.partition("__")
            set_from_env(section.lower(), key.lower(), value, var)
        elif name not in _RESERVED:
            raise ConfigError(f"{var}: unrecognised variable (expected {ENV_PREFIX}<SECTION>__<KEY>)")

    for section, values in (overrides or {}).items():
        if section not in _SECTIONS and section not in _FREE_SECTIONS:
            raise ConfigError(f"override: unknown configuration section {section!r}")
        if section in _FREE_SECTIONS:
            _deep_update(merged.setdefault(section, {}), values)  # change one key, keep the rest
        else:
            merged.setdefault(section, {}).update(values)
        env_keys.get(section, set()).difference_update(values)

    built = {
        name: _build_section(name, cls, merged.get(name, {}), env_keys.get(name, set()))
        for name, cls in _SECTIONS.items()
    }
    server: ServerSettings = built["server"]
    needs_server = profile in LIVE_PROFILES if require_server is None else require_server
    if server.base_url:
        built["server"] = server = dataclasses.replace(server, base_url=_validate_url(server.base_url))
    if server.api_key is not None and not _API_KEY_RE.fullmatch(server.api_key):
        raise ConfigError("server.api_key: malformed (expected 1-64 characters of A-Z a-z 0-9 _ -)")
    if needs_server:
        if not server.base_url:
            raise ConfigError(f"server.base_url is required for profile {profile!r}; set {ENV_PREFIX}URL")
        if not server.api_key:
            raise ConfigError(f"server.api_key is required for profile {profile!r}; set {ENV_PREFIX}API_KEY")

    http: HttpSettings = built["http"]
    if http.max_keepalive_connections > http.max_connections:
        raise ConfigError("http.max_keepalive_connections must not exceed http.max_connections")
    retry: RetrySettings = built["retry"]
    if retry.backoff_base_s > retry.backoff_cap_s:
        raise ConfigError("retry.backoff_base_s must not exceed retry.backoff_cap_s")
    stream: StreamSettings = built["stream"]
    if stream.reconnect_base_s > stream.reconnect_cap_s:
        raise ConfigError("stream.reconnect_base_s must not exceed stream.reconnect_cap_s")
    for name in ("overrides", "priors"):
        g: GameParamValues = built[name]
        lo, mid, hi = g.min_rating, g.initial_rating, g.max_rating
        ordered = [v for v in (lo, mid, hi) if v is not None]
        if ordered != sorted(ordered):
            raise ConfigError(f"[{name}] ratings must satisfy min_rating <= initial_rating <= max_rating")

    return Settings(
        profile=profile,
        config_dir=cfg_dir,
        strategy=MappingProxyType(dict(merged.get("strategy", {}))),
        **built,
    )


# --------------------------------------------------------------------------- reuse by other modules


def setting(
    *,
    gt: float | None = None,
    ge: float | None = None,
    le: float | None = None,
    choices: tuple[str, ...] | None = None,
) -> Any:
    """Declare a validated field on a settings dataclass defined outside this module."""
    return _f(gt=gt, ge=ge, le=le, choices=choices)


def parse_section(name: str, cls: type, raw: Mapping[str, Any]) -> Any:
    """Build a settings dataclass from a mapping with the same checks as the core sections:
    unknown keys, missing keys, wrong types and out-of-range values are all errors."""
    if not isinstance(raw, Mapping):
        raise ConfigError(f"[{name}] must be a table")
    return _build_section(name, cls, raw, set())
