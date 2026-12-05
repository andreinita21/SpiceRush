"""Scenario families, tournament planning, aggregation and reproducibility."""

from __future__ import annotations

import dataclasses
import math
import random
from pathlib import Path

import pytest

from conftest import make_settings
from sim_harness import DEFAULT_PARAMS
from spicebot.cli import _pick_opponents
from spicebot.config import ConfigError
from spicebot.sim import tournament
from spicebot.sim.auction import SEQUENTIAL, ZONE_PARALLEL
from spicebot.sim.opponents import ALL_GROUPS, ARENA_GROUPS, GROUPS, HELD_OUT_GROUPS, all_opponents
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.sim.scenarios import (
    Family,
    draw_scenario,
    jitter_params,
    jitter_rules,
    load_families,
    parse_family,
)
from spicebot.sim.tournament import (
    CLONE,
    HERO,
    OPPONENT,
    GameRecord,
    TeamRow,
    describe,
    plan_games,
    quantile,
    rank_percentile,
    render,
    resolve_workers,
    run_tournament,
    series_standings,
    summarize,
)

SETTINGS = make_settings(profile="simulation")
SIM = dataclasses.replace(SETTINGS.simulation, teams=4, round_duration_s=1, workers=1)
TINY = Family("tiny", "", "organizers", (6,))
KINDS = [f"kind{i}" for i in range(5)]


# --------------------------------------------------------------------------- scenario families


def test_shipped_scenario_file_is_valid_and_covers_the_default_and_out_of_distribution_cases() -> None:
    families = load_families(SETTINGS.config_dir)
    assert {"organizers", "randomized"} <= set(families)
    assert families["organizers"].param_jitter == 0 and families["organizers"].map == "organizers"
    assert families["randomized"].map == "randomized" and families["randomized"].param_jitter > 0
    assert all(len(f.playing_ticks) > 1 for f in families.values()), "the real game length is unknown"


@pytest.mark.parametrize(
    "raw",
    [
        {"map": "moon", "playing_ticks": [10]},
        {"map": "organizers"},
        {"map": "organizers", "playing_ticks": []},
        {"map": "organizers", "playing_ticks": [0]},
        {"map": "organizers", "playing_ticks": [10], "teams": [5, 3]},
        {"map": "organizers", "playing_ticks": [10], "teams": [1, 3]},
        {"map": "organizers", "playing_ticks": [10], "param_jitter": 1.5},
        {"map": "organizers", "playing_ticks": [10], "zone_parallel_share": -0.1},
        {"map": "organizers", "playing_ticks": [10], "clones": -1},
        {"map": "organizers", "playing_ticks": [10], "typo": 1},
    ],
)
def test_invalid_family_definitions_are_rejected(raw: dict[str, object]) -> None:
    with pytest.raises(ConfigError):
        parse_family("bad", raw)


def test_missing_scenario_file_is_a_configuration_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="scenario file not found"):
        load_families(tmp_path)


def test_evaluation_scenarios_are_a_separate_valid_file_with_their_own_names() -> None:
    development = load_families(SETTINGS.config_dir)
    evaluation = load_families(SETTINGS.config_dir, "holdout.toml")
    assert evaluation and not set(evaluation) & set(development)
    assert all(name.startswith("eval-") for name in evaluation)
    for family in evaluation.values():  # every one can be drawn, at both ends of its team range
        for teams in family.teams or (SIM.teams, SIM.teams):
            scenario = draw_scenario(
                family, teams=teams, sim=SIM, beliefs=DEFAULT_PARAMS, rng=random.Random(1)
            )
            assert scenario.config.playing_ticks in family.playing_ticks


def test_a_scenario_file_can_be_given_by_path(tmp_path: Path) -> None:
    path = tmp_path / "mine.toml"
    path.write_text('[one]\nmap = "organizers"\nplaying_ticks = [5, 6]\n', encoding="utf-8")
    assert list(load_families(SETTINGS.config_dir, path)) == ["one"]
    with pytest.raises(ConfigError, match="scenario file not found"):
        load_families(SETTINGS.config_dir, "no-such-file.toml")


def test_held_out_opponents_are_never_part_of_the_default_field() -> None:
    development, held_out = all_opponents(), all_opponents(HELD_OUT_GROUPS)
    arena = all_opponents(ARENA_GROUPS)
    assert len(development) >= 20 and not set(development) & set(held_out)
    assert not set(arena) & (set(development) | set(held_out)), "arena challengers stay out of both sets"
    assert set(all_opponents(ALL_GROUPS)) == set(development) | set(held_out) | set(arena), "names are unique overall"
    groups, names = _pick_opponents(None)
    assert tuple(groups) == GROUPS and names == sorted(development)
    with pytest.raises(ValueError, match="unknown opponent group"):
        all_opponents(("nobody",))


def test_default_family_plays_the_believed_rules_and_the_configured_auction() -> None:
    scenario = draw_scenario(TINY, teams=4, sim=SIM, beliefs=DEFAULT_PARAMS, rng=random.Random(1))
    cfg = scenario.config
    assert cfg.params == DEFAULT_PARAMS and cfg.beliefs == DEFAULT_PARAMS
    assert cfg.playing_ticks == 6 and cfg.auction_strategy == SEQUENTIAL and not cfg.reveal_game_length
    assert cfg.rules.starting_balance == SIM.starting_balance
    assert cfg.rules.max_stores_per_team == SIM.max_stores_per_team
    assert cfg.limits is not None and cfg.limits.max_live_contracts == SIM.max_live_contracts
    assert scenario.map_spec.players == 4


def test_drawing_is_deterministic_and_varies_with_the_seed() -> None:
    wild = Family("wild", "", "randomized", (10, 20, 40), None, 0.5, 0.5, 0.4, 0.5)
    draws = [
        draw_scenario(wild, teams=8, sim=SIM, beliefs=DEFAULT_PARAMS, rng=random.Random(seed))
        for seed in (1, 1, 2)
    ]
    assert draws[0] == draws[1] != draws[2]


def test_jittered_parameters_stay_inside_what_the_server_accepts() -> None:
    wild = Family("wild", "", "randomized", (10, 20, 40), None, 0.5, 0.5, 0.9, 0.9)
    strategies = set()
    for seed in range(200):
        cfg = draw_scenario(wild, teams=6, sim=SIM, beliefs=DEFAULT_PARAMS, rng=random.Random(seed)).config
        p = cfg.params
        assert p.demand_per_customer >= 0 and p.demand_elasticity_k > 0
        assert 0 <= p.fulfillment_target <= 1 and 0 < p.max_contract_duration_fraction <= 1
        assert 0 <= p.contract_cancel_penalty_percent <= 100
        assert isinstance(p.contract_cancel_penalty_percent, int)
        assert (p.initial_rating, p.min_rating, p.max_rating) == (3.0, 0.5, 5.0)
        assert cfg.beliefs == DEFAULT_PARAMS and p != DEFAULT_PARAMS
        r = cfg.rules
        assert r.starting_balance >= r.min_bid and r.max_stores_per_team >= 1
        assert r.round_duration_s >= 1 and r.bid_cooldown_ms >= 1
        strategies.add(cfg.auction_strategy)
    assert strategies == {SEQUENTIAL, ZONE_PARALLEL}


def test_no_jitter_means_no_change() -> None:
    rng = random.Random(3)
    rules = tournament.draw_scenario(TINY, teams=3, sim=SIM, beliefs=DEFAULT_PARAMS, rng=rng).config.rules
    assert jitter_params(DEFAULT_PARAMS, 0.0, rng) is DEFAULT_PARAMS
    assert jitter_rules(rules, 0.0, rng) is rules


# --------------------------------------------------------------------------- planning


def test_plans_are_reproducible_and_series_keep_the_same_teams() -> None:
    wild = dataclasses.replace(TINY, name="wild", teams=(3, 12))
    kwargs = {"games": 7, "series_len": 3, "sim": SIM, "opponents": KINDS}
    plans = plan_games([TINY, wild], seed=5, **kwargs)  # type: ignore[arg-type]
    assert plans == plan_games([TINY, wild], seed=5, **kwargs)  # type: ignore[arg-type]
    assert plans != plan_games([TINY, wild], seed=6, **kwargs)  # type: ignore[arg-type]
    assert len(plans) == 14 and len({p.seed for p in plans}) == 14
    for plan in plans:
        assert plan.series == plan.index // 3
        assert len(plan.seats) == plan.teams and plan.seats.count(HERO) == 1
        twins = [p for p in plans if p.family == plan.family and p.series == plan.series]
        assert all(p.seats == plan.seats for p in twins)
    assert len({p.teams for p in plans if p.family.name == "wild"}) > 1
    assert all(p.teams == SIM.teams for p in plans if p.family.name == "tiny")


def test_line_ups_use_as_many_different_opponents_as_fit() -> None:
    def seats(teams: int, clones: int = 0, kinds: list[str] = KINDS) -> tuple[str, ...]:
        family = dataclasses.replace(TINY, teams=(teams, teams), clones=clones)
        (plan,) = plan_games([family], games=1, series_len=1, seed=1, sim=SIM, opponents=kinds)
        return plan.seats

    small = seats(4)
    assert len(set(small)) == 4 and small.count(HERO) == 1 and CLONE not in small
    big = seats(12)
    assert set(KINDS) <= set(big) and len(big) == 12, "every kind plays before any repeats"
    mixed = seats(6, clones=2)
    assert mixed.count(CLONE) == 2 and mixed.count(HERO) == 1 and len(set(mixed) & set(KINDS)) == 3
    assert seats(5, clones=50).count(CLONE) == 4, "clones never push the hero out"
    assert seats(5, kinds=[]).count(CLONE) == 4, "without opponents the field is self-play"


# --------------------------------------------------------------------------- aggregation


def row(team: str, rank: int, score: int, *, role: str = OPPONENT, classified: bool = True) -> TeamRow:
    agent = {HERO: "current", CLONE: CLONE}.get(role, f"bot-{team}")
    return TeamRow(
        team,
        agent,
        role,
        score,
        rank,
        classified,
        2 if classified else 0,
        10,
        50,
        100,
        5,
        1,
        0,
        0,
        0,
        10,
        1.0,
        0.5,
        customers=100.0 if classified else 0.0,
    )


def game(index: int, rows: list[TeamRow], *, contender: str = "current", series_len: int = 3) -> GameRecord:
    return GameRecord(
        index,
        index // series_len,
        "fam",
        contender,
        f"s/{index}",
        len(rows),
        playing_ticks=10,
        auction_strategy=SEQUENTIAL,
        starting_balance=100,
        stores_total=6,
        stores_owned=4,
        population=300,
        rows=rows,
        hero_decision_ms=[1.0, 2.0, 3.0, 4.0],
    )


def test_series_put_teams_with_a_dnq_last_whatever_their_total() -> None:
    games = [
        game(0, [row("A", 1, 500), row("B", 2, 300), row("H", 3, 200, role=HERO)]),
        game(1, [row("B", 1, 300), row("H", 2, 250, role=HERO), row("A", 3, 100, classified=False)]),
        game(2, [row("A", 1, 900), row("H", 2, 240, role=HERO), row("B", 3, 50)]),
    ]
    assert series_standings(games) == [("H", 690, True), ("B", 650, True), ("A", 1500, False)]
    summary = summarize(games, series_len=3, finalists=2)
    series = summary["contenders"]["current"]["by_family"]["fam"]["series"]
    assert (series["series"], series["win_rate"], series["with_dnq_rate"]) == (1, 1.0, 0.0)


def test_summary_metrics_on_known_results() -> None:
    games = [
        game(0, [row("H", 1, 300, role=HERO), row("A", 2, 200), row("B", 3, 100)]),
        game(1, [row("A", 1, 300), row("H", 2, 150, role=HERO), row("B", 3, 100)]),
        game(2, [row("A", 1, 300), row("B", 2, 200), row("H", 3, 100, role=HERO, classified=False)]),
        game(3, [row("H", 1, 400, role=HERO), row("A", 2, 200), row("B", 3, 100)]),
    ]
    summary = summarize(games, series_len=3, finalists=2)
    m = summary["contenders"]["current"]["by_family"]["all"]
    assert (m["games"], m["win_rate"], m["top3_rate"], m["finalist_rate"], m["dnq_rate"]) == (
        4,
        0.5,
        1.0,
        0.75,
        0.25,
    )
    assert m["rank"]["mean"] == pytest.approx(1.75) and m["rank"]["median"] == pytest.approx(1.5)
    assert m["rank_percentile"]["mean"] == pytest.approx((1 + 0.5 + 0 + 1) / 4)
    assert m["multiple"]["mean"] == pytest.approx((3 + 1.5 + 1 + 4) / 4) and m["multiple"]["min"] == 1.0
    assert m["score"]["max"] == 400 and m["decision_ms"]["p50"] == 2.0 and m["decision_ms"]["max"] == 4.0
    assert m["stores_owned_share"] == pytest.approx(4 / 6)
    # 100 customers of a population of 300 among 3 teams is exactly the fair share, in 3 of 4 games.
    assert m["portfolio_mean"] == pytest.approx(0.75)
    # Operating profit (score - budget 100 + paid 10) per customer (100) and tick (10), where it traded.
    assert m["efficiency_mean"] == pytest.approx((210 + 60 + 310) / 3 / 1000)
    assert m["series"]["series"] == 1, "the fourth game is an incomplete series and is left out"
    field = summary["field"]["current"]
    assert next(iter(field)) == "bot-A", "the field table is ordered from strongest to weakest"
    assert field["bot-B"]["games"] == 4 and field["current"]["win_rate"] == 0.5
    assert summary["games_failed"] == 0 and "bot-A" in render(summary)


def test_paired_comparison_counts_games_where_the_variant_ranked_better() -> None:
    base = [
        game(0, [row("A", 1, 300), row("H", 2, 200, role=HERO)]),
        game(1, [row("H", 1, 300, role=HERO), row("A", 2, 100)]),
        game(2, [row("H", 1, 300, role=HERO), row("A", 2, 100)]),
    ]
    variant = [
        game(0, [row("H", 1, 400, role=HERO), row("A", 2, 300)], contender="variant"),  # better rank
        game(1, [row("H", 1, 350, role=HERO), row("A", 2, 100)], contender="variant"),  # same rank, more
        game(2, [row("A", 1, 400), row("H", 2, 100, role=HERO)], contender="variant"),  # worse
    ]
    paired = summarize(base + variant, series_len=3, finalists=1)["paired"]["variant vs current"]
    assert (paired["games"], paired["better"], paired["worse"], paired["equal"]) == (3, 2, 1, 0)
    assert paired["multiple_delta"]["mean"] == pytest.approx((2.0 + 0.5 - 2.0) / 3)
    assert paired["rank_delta"]["mean"] == pytest.approx((-1 + 0 + 1) / 3)


def test_statistics_helpers() -> None:
    assert describe([]) == {"n": 0}
    one = describe([5])
    assert (one["mean"], one["sd"], one["ci95"]) == (5, 0.0, 0.0)
    many = describe([1, 2, 3, 4])
    assert many["mean"] == 2.5 and many["median"] == 2.5 and many["min"] == 1 and many["max"] == 4
    assert many["ci95"] == pytest.approx(1.96 * many["sd"] / 2)
    assert quantile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 0.95) == 10 and quantile([1, 2, 3, 4], 0.5) == 2
    assert math.isnan(quantile([], 0.5))
    assert rank_percentile(1, 21) == 1.0 and rank_percentile(21, 21) == 0.0 and rank_percentile(1, 1) == 1.0
    assert resolve_workers(4, 2) == 2 and resolve_workers(1, 9) == 1 and resolve_workers(0, 1) == 1
    assert resolve_workers(0, 10_000) >= 1


# --------------------------------------------------------------------------- end to end


class Undercutter(BaseOpponent):
    """A minimal real opponent for end-to-end tests: one cheap bid, then idle."""

    name = "kind0"

    def auction_bid(self, obs, rnd, *, final):  # type: ignore[no-untyped-def]
        return self.legal_bid(obs, rnd, self.rng.randint(1, 50)) if final else None


def sheets(records: list[GameRecord]) -> list[object]:
    return [
        (
            r.contender,
            r.family,
            r.index,
            r.playing_ticks,
            [(t.team, t.agent, t.rank, t.score) for t in r.rows],
        )
        for r in records
    ]


def tiny_tournament(workers: int, **kwargs: object) -> list[GameRecord]:
    options: dict[str, object] = {
        "contenders": {"current": SETTINGS.strategy},
        "families": [TINY],
        "games": 3,
        "seed": 7,
        "sim": SIM,
        "beliefs": DEFAULT_PARAMS,
        "series_len": 3,
        "opponents": [],
        "workers": workers,
    }
    options.update(kwargs)
    return run_tournament(**options)  # type: ignore[arg-type]


def test_every_contender_plays_the_same_games(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tournament, "all_opponents", lambda groups=(): {"kind0": Undercutter})
    eager = {**SETTINGS.strategy, "baseline": {**SETTINGS.strategy["baseline"], "min_quality": 0.0}}
    calls: list[tuple[int, int]] = []
    records = tiny_tournament(
        1,
        contenders={"current": SETTINGS.strategy, "eager": eager},
        opponents=["kind0"],
        progress=lambda done, total: calls.append((done, total)),
    )
    assert calls == [(i, 6) for i in range(1, 7)]
    assert [r.error for r in records] == [None] * 6
    first, second = records[0], records[1]
    assert (first.contender, second.contender) == ("current", "eager") and first.seed == second.seed
    assert [(t.team, t.role) for t in sorted(first.rows, key=lambda t: t.team)] == [
        (t.team, t.role) for t in sorted(second.rows, key=lambda t: t.team)
    ]
    assert {t.agent for t in first.rows} == {"current", "kind0"}
    assert first.hero.role == HERO and len(first.hero_decision_ms) == first.playing_ticks == 6
    summary = summarize(records, series_len=3, finalists=SETTINGS.simulation.finalists)
    assert set(summary["contenders"]) == {"current", "eager"} and "eager vs current" in summary["paired"]
    assert summary["contenders"]["current"]["by_family"]["tiny"]["series"]["series"] == 1
    assert "Paired comparison" in render(summary)


def test_results_do_not_depend_on_the_number_of_worker_processes() -> None:
    assert sheets(tiny_tournament(1)) == sheets(tiny_tournament(2))


def test_a_game_that_breaks_is_reported_instead_of_stopping_the_tournament(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(*args: object, **kwargs: object) -> None:
        raise ZeroDivisionError("simulator bug")

    monkeypatch.setattr(tournament, "run_game", broken)
    records = tiny_tournament(1, games=2)
    assert all(r.error and r.error.startswith("ZeroDivisionError: simulator bug") for r in records)
    summary = summarize(records, series_len=3, finalists=7)
    assert (summary["games_played"], summary["games_failed"]) == (0, 2)
    assert "FAILED tiny#0: ZeroDivisionError" in render(summary)
