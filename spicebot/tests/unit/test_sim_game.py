"""A complete simulated game: auction, ticks, result sheet in competition order."""

from __future__ import annotations

import dataclasses
import random
from collections.abc import Sequence

import pytest

from conftest import make_settings
from sim_harness import DEFAULT_PARAMS
from spicebot.api.contract import CLASS_DNQ, PHASE_AUCTION, PHASE_PLAYING
from spicebot.core.model import Action, Agent, AuctionRules, Observation, RoundInfo, SetPrice, SubmitContract
from spicebot.rules.engine import Limits
from spicebot.sim.game import GameConfig, GameResult, run_game
from spicebot.sim.mapgen import MapSpec, generate_map
from spicebot.strategy.baseline import BaselineAgent, BaselineConfig

RULES = AuctionRules(100_000, 2, 250, 500, 2, 1, 1_000_000)
STRATEGY = make_settings(profile="simulation").strategy


def baseline() -> BaselineAgent:
    return BaselineAgent(BaselineConfig.from_strategy(STRATEGY))


def config(ticks: int = 30, **changes: object) -> GameConfig:
    base = GameConfig(DEFAULT_PARAMS, ticks, RULES, limits=Limits(256, 5000))
    return dataclasses.replace(base, **changes)  # type: ignore[arg-type]


class Idle:
    """Never bids, never acts: ends without a store."""

    name = "idle"

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        return None

    def actions(self, obs: Observation) -> Sequence[Action]:
        return []


class Recorder(Idle):
    name = "recorder"

    def __init__(self) -> None:
        self.playing: list[Observation] = []

    def actions(self, obs: Observation) -> Sequence[Action]:
        if obs.phase == PHASE_PLAYING:
            self.playing.append(obs)
        return []


class Clumsy:
    """Buys a store for one credit, then sends an illegal contract every tick."""

    name = "clumsy"

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        return 1 if final and not obs.my_store_ids and rnd.leader != obs.me else None

    def actions(self, obs: Observation) -> Sequence[Action]:
        if obs.phase == PHASE_AUCTION:
            return []
        supplier = next(iter(obs.suppliers))
        return [SubmitContract(supplier, sid, 10, 1, 10_000) for sid in obs.my_store_ids]


class Crashing(Clumsy):
    name = "crashing"

    def actions(self, obs: Observation) -> Sequence[Action]:
        if obs.phase == PHASE_AUCTION:
            return [SetPrice(sid, 40) for sid in obs.my_store_ids]
        raise RuntimeError("bug in the bot")


def play(agents: dict[str, Agent], seed: int = 1, **changes: object) -> GameResult:
    rng = random.Random(seed)
    game_map = generate_map(MapSpec.from_organizers(len(agents)), rng)
    return run_game(game_map, agents, config(**changes), rng)


def sheet(result: GameResult) -> list[tuple[object, ...]]:
    """The deterministic part of a result (timings differ from run to run)."""
    return [
        (t.team, t.rank, t.score, t.classification, t.stores, t.paid_at_auction, t.revenue, t.units_sold)
        for t in result.ranking()
    ]


def test_game_runs_to_the_last_tick_and_the_sheet_adds_up() -> None:
    agents: dict[str, Agent] = {f"T{i}": baseline() for i in range(5)}
    result = play(agents, ticks=30)
    assert result.ticks == 30
    assert sorted(t.rank for t in result.teams.values()) == [1, 2, 3, 4, 5]
    assert result.stores_owned == sum(t.stores for t in result.teams.values()) <= result.stores_total
    assert 0 < sum(t.customers for t in result.teams.values()) <= result.population
    assert all((t.customers > 0) == (t.stores > 0) for t in result.teams.values())
    assert set(result.final_ratings) == {r.store_id for r in result.auction.rounds if r.winner}
    for t in result.teams.values():
        assert t.agent == "baseline" and t.agent_errors == 0 and t.rejected_actions == 0
        assert t.decisions == 30 and t.decision_ms_max >= 0
        assert t.paid_at_auction == result.auction.paid[t.team]
        assert (t.classification is None) == (t.stores > 0)
    ranking = result.ranking()
    classified = [t for t in ranking if t.classification is None]
    assert [t.score for t in classified] == sorted((t.score for t in classified), reverse=True)


def test_a_team_without_a_store_ranks_below_every_classified_team_whatever_its_score() -> None:
    agents: dict[str, Agent] = {"A": Clumsy(), "B": Idle(), "C": Clumsy()}
    result = play(agents, ticks=5)
    idle = result.teams["B"]
    assert idle.classification == CLASS_DNQ and idle.stores == 0
    assert idle.score == RULES.starting_balance, "it kept all its money"
    assert all(t.score < idle.score for t in result.teams.values() if t is not idle)
    assert idle.rank == 3, "a DNQ comes after classified teams even with the highest net worth"


def test_rejected_actions_and_agent_crashes_are_counted_and_the_game_goes_on() -> None:
    agents: dict[str, Agent] = {"A": Clumsy(), "B": Crashing(), "C": baseline()}
    result = play(agents, ticks=6)
    assert result.ticks == 6
    assert result.teams["A"].rejected_actions == 6 * result.teams["A"].stores > 0
    assert result.teams["B"].agent_errors == 6 and result.teams["B"].rejected_actions == 0
    assert result.teams["C"].agent_errors == 0


@pytest.mark.parametrize("reveal", [False, True])
def test_bots_learn_only_a_lower_bound_of_the_game_length_unless_it_is_announced(reveal: bool) -> None:
    recorder = Recorder()
    agents: dict[str, Agent] = {"A": recorder, "B": baseline()}
    play(agents, ticks=57, reveal_game_length=reveal)
    assert len(recorder.playing) == 57
    for obs in recorder.playing:
        assert obs.max_contract_duration == 5
        assert obs.playing_ticks_exact is reveal
        assert obs.playing_ticks == (57 if reveal else 50)  # the limit 5 only says "50 to 59 ticks"
        assert obs.closing_bids, "the auction history stays available during play"


def test_bots_are_told_the_configured_beliefs_not_the_true_parameters() -> None:
    truth = dataclasses.replace(DEFAULT_PARAMS, demand_per_customer=2.5, max_contract_duration_fraction=0.2)
    recorder = Recorder()
    agents: dict[str, Agent] = {"A": recorder, "B": baseline()}
    play(agents, ticks=40, params=truth, beliefs=DEFAULT_PARAMS)
    obs = recorder.playing[0]
    assert obs.params == DEFAULT_PARAMS
    assert obs.max_contract_duration == 8  # the server's refusal reveals the true limit
    assert obs.playing_ticks == 80  # ... which the believed fraction of 0.1 turns into a wrong length


def test_same_seed_same_game() -> None:
    def once(seed: int) -> list[tuple[object, ...]]:
        return sheet(play({f"T{i}": baseline() for i in range(6)}, seed=seed, ticks=25))

    assert once(11) == once(11)
    assert once(11) != once(12)


def test_decision_times_are_sampled_only_for_tracked_teams() -> None:
    rng = random.Random(2)
    agents: dict[str, Agent] = {"A": baseline(), "B": baseline()}
    game_map = generate_map(MapSpec.from_organizers(2), rng)
    result = run_game(game_map, agents, config(ticks=8), rng, track=("A",))
    assert len(result.teams["A"].decision_samples) == 8
    assert result.teams["B"].decision_samples == []
    assert max(result.teams["A"].decision_samples) == pytest.approx(result.teams["A"].decision_ms_max)
