from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from conftest import TEST_KEY, TEST_URL, make_settings
from spicebot.config import PROFILES, ConfigError, default_config_dir, load_settings, read_dotenv


def write_config(tmp_path: Path, defaults: str, profile: str = "", name: str = "development") -> Path:
    cfg = tmp_path / "config"
    (cfg / "profiles").mkdir(parents=True)
    (cfg / "defaults.toml").write_text(defaults, encoding="utf-8")
    (cfg / "profiles" / f"{name}.toml").write_text(profile, encoding="utf-8")
    return cfg


SHIPPED = (default_config_dir() / "defaults.toml").read_text(encoding="utf-8")


@pytest.mark.parametrize("profile", PROFILES)
def test_every_shipped_profile_loads(profile: str) -> None:
    s = make_settings(profile=profile)
    assert s.profile == profile
    assert s.priors.demand_per_customer is not None  # priors come from the file, not from code
    assert s.overrides.known() == {}  # nothing is announced by default


def test_precedence_defaults_profile_env_overrides() -> None:
    base = make_settings(profile="production")
    assert base.runtime.log_level == "INFO"
    assert base.stream.opens_per_minute == 4.0  # production profile overrides the default of 6
    via_env = make_settings(profile="production", env={"SPICEBOT_STREAM__OPENS_PER_MINUTE": "3"})
    assert via_env.stream.opens_per_minute == 3.0
    via_cli = make_settings(
        {"stream": {"opens_per_minute": 2.0}},
        profile="production",
        env={"SPICEBOT_STREAM__OPENS_PER_MINUTE": "3"},
    )
    assert via_cli.stream.opens_per_minute == 2.0


def test_env_values_are_coerced_to_the_declared_type() -> None:
    s = make_settings(
        env={
            "SPICEBOT_OVERRIDES__PLAYING_TICKS": "1800",
            "SPICEBOT_RUNTIME__JOURNAL": "false",
            "SPICEBOT_HTTP__READ_TIMEOUT_S": "2",
        }
    )
    assert s.overrides.playing_ticks == 1800
    assert s.overrides.known() == {"playing_ticks": 1800}
    assert s.runtime.journal is False
    assert s.http.read_timeout_s == 2.0


def test_profile_is_mandatory() -> None:
    with pytest.raises(ConfigError, match="no valid profile"):
        load_settings(None, env={"SPICEBOT_URL": TEST_URL, "SPICEBOT_API_KEY": TEST_KEY})
    with pytest.raises(ConfigError, match="no valid profile"):
        load_settings("prod", env={})


def test_live_profiles_need_url_and_key_but_simulation_does_not() -> None:
    with pytest.raises(ConfigError, match="base_url is required"):
        load_settings("production", env={"SPICEBOT_API_KEY": TEST_KEY})
    with pytest.raises(ConfigError, match="api_key is required"):
        load_settings("production", env={"SPICEBOT_URL": TEST_URL})
    sim = load_settings("simulation", env={})
    assert not sim.is_live and sim.server.api_key is None


@pytest.mark.parametrize(
    "url", ["game.test", "ftp://game.test", "http://user:pw@game.test", "http://game.test/?apiKey=x"]
)
def test_bad_urls_are_rejected(url: str) -> None:
    with pytest.raises(ConfigError, match="base_url"):
        make_settings(env={"SPICEBOT_URL": url})


def test_trailing_slash_is_normalised() -> None:
    assert (
        make_settings(env={"SPICEBOT_URL": "https://game.test:8443/"}).server.base_url
        == "https://game.test:8443"
    )


def test_malformed_api_key_fails_before_any_request() -> None:
    with pytest.raises(ConfigError, match="api_key: malformed"):
        make_settings(env={"SPICEBOT_API_KEY": "has spaces and $ymbols"})


def test_api_key_in_a_file_is_rejected(tmp_path: Path) -> None:
    cfg = write_config(tmp_path, SHIPPED, '[server]\napi_key = "abc"\n')
    with pytest.raises(ConfigError, match="must not be stored in a file"):
        load_settings("development", config_dir=cfg, env={"SPICEBOT_URL": TEST_URL})


def test_unknown_names_are_errors_not_silent_defaults(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="unknown setting"):
        load_settings(
            "development",
            config_dir=write_config(tmp_path / "a", SHIPPED, "[http]\nread_timeout = 1.0\n"),
            env={"SPICEBOT_URL": TEST_URL, "SPICEBOT_API_KEY": TEST_KEY},
        )
    with pytest.raises(ConfigError, match="unknown configuration section"):
        load_settings(
            "development",
            config_dir=write_config(tmp_path / "b", SHIPPED, "[htpp]\nx = 1\n"),
            env={"SPICEBOT_URL": TEST_URL, "SPICEBOT_API_KEY": TEST_KEY},
        )
    with pytest.raises(ConfigError, match="unknown setting"):
        make_settings(env={"SPICEBOT_HTTP__NOPE": "1"})
    with pytest.raises(ConfigError, match="unrecognised variable"):
        make_settings(env={"SPICEBOT_TYPO": "1"})


def test_the_local_tooling_variables_do_not_stop_the_bot() -> None:
    """SPICEBOT_TEST_* tell the test tooling where the local server is. A shell that still has them
    set must neither keep the bot from starting nor change which server it talks to."""
    s = make_settings(
        env={"SPICEBOT_TEST_URL": "http://127.0.0.1:1", "SPICEBOT_TEST_ADMIN_SECRET": "not-for-the-bot"}
    )
    assert s.server.base_url == TEST_URL
    with pytest.raises(ConfigError, match="unrecognised variable"):
        make_settings(env={"SPICEBOT_TEST_SOMETHING_ELSE": "1"})


def test_missing_required_setting_is_reported(tmp_path: Path) -> None:
    broken = SHIPPED.replace("read_timeout_s = 5.0", "")
    with pytest.raises(ConfigError, match=r"http\.read_timeout_s: required setting is missing"):
        load_settings(
            "development",
            config_dir=write_config(tmp_path, broken),
            env={"SPICEBOT_URL": TEST_URL, "SPICEBOT_API_KEY": TEST_KEY},
        )


@pytest.mark.parametrize(
    ("var", "value", "match"),
    [
        ("SPICEBOT_HTTP__READ_TIMEOUT_S", "0", "must be > 0"),
        ("SPICEBOT_HTTP__READ_TIMEOUT_S", "fast", "expected float"),
        ("SPICEBOT_RETRY__JITTER", "1.5", "must be <= 1"),
        ("SPICEBOT_RUNTIME__LOG_LEVEL", "LOUD", "must be one of"),
        ("SPICEBOT_RUNTIME__JOURNAL", "maybe", "expected a boolean"),
        ("SPICEBOT_OVERRIDES__PLAYING_TICKS", "1.5", "expected int"),
        ("SPICEBOT_OVERRIDES__CONTRACT_CANCEL_PENALTY_PERCENT", "120", "must be <= 100"),
        ("SPICEBOT_HTTP__MAX_KEEPALIVE_CONNECTIONS", "99", "must not exceed"),
        ("SPICEBOT_RETRY__BACKOFF_BASE_S", "9", "must not exceed"),
        ("SPICEBOT_PRIORS__MIN_RATING", "4", "min_rating <= initial_rating"),
    ],
)
def test_invalid_values_are_rejected(var: str, value: str, match: str) -> None:
    with pytest.raises(ConfigError, match=match):
        make_settings(env={var: value})


def test_secrets_never_appear_in_repr_or_description() -> None:
    s = make_settings()
    assert TEST_KEY not in repr(s) and TEST_KEY not in repr(s.server)
    described = s.describe()
    assert TEST_KEY not in str(described)
    assert described["server"]["api_key"] == "<set>"
    assert s.secrets() == (TEST_KEY,)


def test_dotenv_parsing(tmp_path: Path) -> None:
    p = tmp_path / ".env"
    p.write_text(
        "# comment\n\nSPICEBOT_PROFILE=demo\nexport SPICEBOT_URL='https://x.test'\nSPICEBOT_API_KEY=\"k-1\"\n",
        encoding="utf-8",
    )
    assert read_dotenv(p) == {
        "SPICEBOT_PROFILE": "demo",
        "SPICEBOT_URL": "https://x.test",
        "SPICEBOT_API_KEY": "k-1",
    }
    p.write_text("not a pair\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="expected KEY=VALUE"):
        read_dotenv(p)
    assert read_dotenv(tmp_path / "missing") == {}


def test_strategy_section_is_free_form_and_merges_deeply(tmp_path: Path) -> None:
    cfg = write_config(
        tmp_path, SHIPPED, "[strategy.baseline]\nshare_first = 0.5\n[strategy.custom]\nanything = 'goes'\n"
    )
    s = load_settings(
        "development", config_dir=cfg, env={"SPICEBOT_URL": TEST_URL, "SPICEBOT_API_KEY": TEST_KEY}
    )
    shipped = make_settings().strategy
    assert s.strategy["name"] == shipped["name"]
    assert s.strategy["baseline"]["share_first"] == 0.5  # overridden by the profile
    assert s.strategy["baseline"]["min_duration"] == shipped["baseline"]["min_duration"]  # the rest is kept
    assert s.strategy["custom"] == {"anything": "goes"}


# ---------------------------------------------------------------- strategy switches at run time


def test_one_strategy_switch_can_be_changed_without_touching_the_rest() -> None:
    from spicebot.cli import _parse_set

    overrides = _parse_set(
        ["strategy.adaptive.roll_contracts=false", "strategy.name=baseline", "http.max_connections=4"]
    )
    assert overrides == {
        "strategy": {"adaptive": {"roll_contracts": False}, "name": "baseline"},
        "http": {"max_connections": 4},
    }
    base = make_settings(profile="simulation")
    changed = make_settings(overrides, profile="simulation")
    assert changed.strategy["name"] == "baseline" and changed.http.max_connections == 4
    assert changed.strategy["adaptive"]["roll_contracts"] is False
    untouched = {k: v for k, v in changed.strategy["adaptive"].items() if k != "roll_contracts"}
    assert untouched == {k: v for k, v in base.strategy["adaptive"].items() if k != "roll_contracts"}
    assert changed.strategy["baseline"] == base.strategy["baseline"]


def test_strategy_switches_can_come_from_the_environment() -> None:
    env = {
        "SPICEBOT_STRATEGY__NAME": "baseline",
        "SPICEBOT_STRATEGY__ADAPTIVE__RATING_WEIGHT": "0.25",
        "SPICEBOT_STRATEGY__ADAPTIVE__LEARN_DEMAND": "false",
    }
    s = make_settings(profile="simulation", env=env)
    assert s.strategy["name"] == "baseline"
    assert s.strategy["adaptive"]["rating_weight"] == 0.25 and s.strategy["adaptive"]["learn_demand"] is False
    assert s.strategy["adaptive"]["roll_contracts"] is True, "other keys keep their file values"


@pytest.mark.parametrize(
    "bad",
    [
        {"strategy": {"adaptive.roll_contracts": False}},  # a dotted name is not a nested table
        {"strategy": {"adaptve": {"roll_contracts": False}}},  # misspelt strategy
        {"strategy": {"adaptive": {"roll_contract": False}}},  # misspelt switch
        {"strategy": {"adaptive": {"rating_weight": "high"}}},  # wrong type
    ],
)
def test_a_strategy_setting_that_would_be_ignored_is_an_error(bad: dict[str, Any]) -> None:
    from spicebot.strategy.registry import make_agent

    settings = make_settings(bad, profile="simulation")
    with pytest.raises(ConfigError):
        make_agent(settings)


def test_malformed_set_arguments_are_rejected() -> None:
    from spicebot.cli import _parse_set

    for bad in ("strategy=1", "strategy.=1", ".name=1", "strategy.name", "strategy..x=1"):
        with pytest.raises(ConfigError):
            _parse_set([bad])
