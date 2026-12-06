"""No unexplained numbers and no addresses on the bot's path (docs/HARDCODING_AUDIT.md).

The rules are in :mod:`spicebot.tools.literal_audit`. A number that is not 0 or 1 has to be a
setting, a named and commented constant, of a recognised kind (unit conversion, HTTP status, ...)
or justified one by one; otherwise these tests fail.
"""

from __future__ import annotations

import dataclasses

from spicebot.config import (
    AuctionTimingSettings,
    BreakerSettings,
    HttpSettings,
    LifecycleSettings,
    PlayingTimingSettings,
    SimulationSettings,
    StreamSettings,
)
from spicebot.strategy.adaptive import AdaptiveConfig
from spicebot.strategy.apex_predator import ApexPredatorConfig
from spicebot.strategy.baseline import BaselineConfig
from spicebot.strategy.enhanced_v2 import EnhancedV2Config
from spicebot.strategy.enhanced_v3 import EnhancedV3Config
from spicebot.strategy.gemini_carbon import GeminiCarbonConfig
from spicebot.tools import literal_audit
from spicebot.tools.literal_audit import JUSTIFIED, NAMED, address_literals, scan, stale_justifications


def test_every_number_on_the_bots_path_is_a_setting_a_named_constant_or_justified() -> None:
    found = scan()
    assert len(found) > 100 and {NAMED, JUSTIFIED} <= {x.kind for x in found}, "the scan sees the code"
    unexplained = [x for x in found if x.kind is None]
    assert not unexplained, "numbers without a name, a setting or a justification:\n" + "\n".join(
        f"  {x.file}:{x.line}  in {x.function}: {x.value!r}" for x in unexplained
    )
    stale = stale_justifications(found)
    assert not stale, f"justifications that no longer match any code: {stale}"


def test_the_audit_catches_a_number_slipped_into_the_code(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    (tmp_path / "strategy").mkdir()
    (tmp_path / "strategy" / "sneaky.py").write_text(
        '"""A module with one of each."""\n'
        "#: Documented, so it passes.\n"
        "LIMIT = 250\n\n"
        "UNDOCUMENTED = 77\n\n"
        "def decide(cash: float, ms: float) -> float:\n"
        "    return cash * 0.35 + ms / 1000.0\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(literal_audit, "ROOT", tmp_path)
    monkeypatch.setattr(literal_audit, "SCOPE", ("strategy",))
    by_value = {x.value: x.kind for x in scan()}
    assert by_value == {250: NAMED, 77: None, 0.35: None, 1000.0: literal_audit.UNIT}


def test_settings_and_strategy_parameters_have_no_default_in_code() -> None:
    """A tunable left out of the configuration files is an error at start-up, never a silent default."""
    for cls in (
        HttpSettings,
        BreakerSettings,
        StreamSettings,
        AuctionTimingSettings,
        PlayingTimingSettings,
        LifecycleSettings,
        SimulationSettings,
        BaselineConfig,
        AdaptiveConfig,
        EnhancedV2Config,
        EnhancedV3Config,
        ApexPredatorConfig,
        GeminiCarbonConfig,
    ):
        with_default = [
            f.name
            for f in dataclasses.fields(cls)
            if f.default is not dataclasses.MISSING or f.default_factory is not dataclasses.MISSING
        ]
        assert not with_default, f"{cls.__name__}: {with_default} carry a default in code"


def test_no_server_address_is_written_in_the_code() -> None:
    assert not address_literals(), "server addresses belong in configuration"
