"""`apex_444` (src/spicebot/strategy/apex_444.py): the auction of `4:44_comeback` and the shop of
`apex_predator`, each asked for its half of the game and neither changed."""

from __future__ import annotations

import dataclasses
from types import SimpleNamespace
from typing import Any

import pytest
from arena.fastsim import expand_roster, play_one

from conftest import make_settings
from spicebot.config import ConfigError
from spicebot.strategy.apex_444 import PARALLEL_APEX, PARALLEL_COMEBACK, Apex444Agent, Apex444Config
from spicebot.strategy.apex_predator import ApexPredatorAgent
from spicebot.strategy.enhanced_v4 import EnhancedV4Agent
from spicebot.strategy.fallback import FallbackAgent
from spicebot.strategy.registry import STRATEGIES, make_agent, make_agent_from

STRATEGY = make_settings(profile="simulation").strategy


class Scripted:
    """An agent that answers what it is told to and remembers what it was asked."""

    def __init__(self, name: str, bid: int | None = None, actions: tuple[str, ...] = (), fail: bool = False) -> None:
        self.name = name
        self.bid = bid
        self.out = actions
        self.fail = fail
        self.asked: list[tuple[str, Any]] = []

    def auction_bid(self, obs: Any, rnd: Any, *, final: bool) -> int | None:
        self.asked.append(("bid", rnd, final))
        if self.fail:
            raise RuntimeError(f"{self.name} cannot bid")
        return self.bid

    def actions(self, obs: Any) -> tuple[str, ...]:
        self.asked.append(("actions", obs))
        if self.fail:
            raise RuntimeError(f"{self.name} cannot act")
        return self.out


def obs_with(rounds: int, cap: int = 2) -> Any:
    return SimpleNamespace(
        open_rounds={i: object() for i in range(rounds)}, auction=SimpleNamespace(max_stores_per_team=cap)
    )


def built(parallel: str = PARALLEL_COMEBACK, **kw: Any) -> tuple[Apex444Agent, Scripted, Scripted]:
    auction = Scripted("4:44_comeback", bid=kw.get("auction_bid", 111), fail=kw.get("auction_fails", False))
    shop = Scripted("apex_predator", bid=kw.get("shop_bid", 222), actions=("order",), fail=kw.get("shop_fails", False))
    cfg = Apex444Config(
        parallel=parallel, playing_teams=kw.get("playing_teams", False), store_cap_from=2, store_cap_to=2
    )
    return Apex444Agent(cfg, auction, shop), auction, shop


def test_it_is_built_by_name_from_the_two_strategies_as_they_are_configured() -> None:
    assert "apex_444" in STRATEGIES
    agent = make_agent_from({**STRATEGY, "name": "apex_444"})
    assert isinstance(agent, Apex444Agent) and agent.name == "apex_444"
    assert type(agent.auction) is EnhancedV4Agent and type(agent.shop) is ApexPredatorAgent
    # Each half reads its parent's tables: what is measured and set for a parent holds here too,
    # but for what [strategy.apex_444.auction] and [strategy.apex_444.shop] say otherwise.
    own_auction, own_shop = STRATEGY["apex_444"]["auction"], STRATEGY["apex_444"]["shop"]
    assert own_auction == {} and own_shop == {"rating_weight": 0.8}
    assert agent.auction.cfg == make_agent_from({**STRATEGY, "name": "4:44_comeback"}).cfg
    parent_shop = make_agent_from({**STRATEGY, "name": "apex_predator"}).cfg
    assert agent.shop.cfg == dataclasses.replace(parent_shop, **own_shop) and parent_shop.rating_weight == 0.5
    assert agent.cfg.parallel == PARALLEL_COMEBACK


def test_its_own_tables_change_one_half_and_leave_the_parents_as_they_are() -> None:
    plain = make_agent_from({**STRATEGY, "name": "apex_444"})
    own = {**STRATEGY["apex_444"], "shop": {"rating_weight": 0.9}, "auction": {"late_guard": 0.6}}
    tuned = make_agent_from({**STRATEGY, "name": "apex_444", "apex_444": own})
    assert tuned.shop.cfg.rating_weight == 0.9 and tuned.auction.cfg.late_guard == 0.6
    assert dataclasses.replace(tuned.shop.cfg, rating_weight=plain.shop.cfg.rating_weight) == plain.shop.cfg
    assert dataclasses.replace(tuned.auction.cfg, late_guard=plain.auction.cfg.late_guard) == plain.auction.cfg
    # The halves do not read each other's table, and the parents by their own names are untouched.
    assert tuned.auction.cfg.rating_weight == plain.auction.cfg.rating_weight
    parent = make_agent_from({**STRATEGY, "name": "apex_predator"}).cfg
    assert make_agent_from({**STRATEGY, "name": "apex_predator", "apex_444": own}).cfg == parent
    # A key the parent does not have is refused by the parent's own checks.
    for half in ("shop", "auction"):
        with pytest.raises(ConfigError):
            make_agent_from({**STRATEGY, "name": "apex_444", "apex_444": {**STRATEGY["apex_444"], half: {"no_such_key": 1}}})
    with pytest.raises(ConfigError):
        make_agent_from({**STRATEGY, "name": "apex_444", "apex_444": {**STRATEGY["apex_444"], "shop": 3}})


def test_the_live_bot_wraps_it_with_the_baseline_like_every_other_strategy() -> None:
    settings = make_settings(profile="simulation")
    live = make_agent(dataclasses.replace(settings, strategy={**settings.strategy, "name": "apex_444"}))
    assert isinstance(live, FallbackAgent) and isinstance(live.primary, Apex444Agent)


def test_a_wrong_value_for_parallel_is_refused() -> None:
    with pytest.raises(ConfigError):
        make_agent_from({**STRATEGY, "name": "apex_444", "apex_444": {**STRATEGY["apex_444"], "parallel": "somebody else"}})
    with pytest.raises(ConfigError):
        make_agent_from({**STRATEGY, "name": "apex_444", "apex_444": {**STRATEGY["apex_444"], "extra": 1}})


def test_one_round_at_a_time_is_bid_by_the_comeback_auction_and_the_shop_agent_sees_the_round_too() -> None:
    for parallel in (PARALLEL_COMEBACK, PARALLEL_APEX):
        agent, auction, shop = built(parallel)
        assert agent.auction_bid(obs_with(1), "round", final=True) == 111
        assert auction.asked == [("bid", "round", True)] and shop.asked == [("bid", "round", True)]


def test_rounds_open_together_are_bid_by_the_strategy_named_in_the_settings() -> None:
    agent, auction, shop = built(PARALLEL_COMEBACK)
    assert agent.auction_bid(obs_with(3), "round", final=False) == 111
    agent, auction, shop = built(PARALLEL_APEX)
    assert agent.auction_bid(obs_with(3), "round", final=False) == 222
    assert len(auction.asked) == 1 and len(shop.asked) == 1, "both saw the round"


@dataclasses.dataclass(frozen=True)
class LobbyObs:
    """What the count of playing teams is read from: 20 teams in the standings, a lobby of 24."""

    open_rounds: Any
    standings: Any
    team_count: int
    me: str
    stores: Any
    auction: Any = dataclasses.field(default_factory=lambda: SimpleNamespace(max_stores_per_team=2))


class TeamCounter(Scripted):
    def auction_bid(self, obs: Any, rnd: Any, *, final: bool) -> int | None:
        self.asked.append(("teams", obs.team_count))
        return self.bid


def test_the_auction_agent_counts_the_teams_that_play_and_the_shop_agent_gets_what_came() -> None:
    assert make_agent_from({**STRATEGY, "name": "apex_444"}).cfg.playing_teams is True, "on as shipped"
    standings = tuple(SimpleNamespace(team=f"T{i}") for i in range(20))
    obs = LobbyObs(open_rounds={1: object()}, standings=standings, team_count=24, me="T0", stores={})
    for playing_teams, expected in ((True, 20), (False, 24)):
        auction, shop = TeamCounter("4:44_comeback", bid=111), TeamCounter("apex_predator", bid=222)
        cfg = Apex444Config(parallel=PARALLEL_COMEBACK, playing_teams=playing_teams, store_cap_from=2, store_cap_to=2)
        agent = Apex444Agent(cfg, auction, shop)
        assert agent.auction_bid(obs, "round", final=True) == 111
        assert auction.asked == [("teams", expected)]
        assert shop.asked == [("teams", 24)], "apex_predator corrects the count itself, inside"


def test_under_a_store_cap_it_was_not_measured_on_every_bid_is_apex_predators() -> None:
    for cap, expected in ((1, 222), (2, 111), (3, 222)):  # `built` measures on two stores only
        agent, auction, shop = built()
        assert agent.auction_bid(obs_with(1, cap), "round", final=True) == expected, cap
        assert len(auction.asked) == 1 and len(shop.asked) == 1, "both saw the round"
    shipped = make_agent_from({**STRATEGY, "name": "apex_444"}).cfg
    assert (shipped.store_cap_from, shipped.store_cap_to) == (2, 3), "one store a team is apex_predator's to bid"


def test_a_bid_the_auction_agent_fails_on_is_taken_from_the_shop_agent() -> None:
    agent, _, _ = built(auction_fails=True)
    assert agent.auction_bid(obs_with(1), "round", final=True) == 222
    assert agent.handovers == 1


def test_a_failure_of_the_agent_that_does_not_decide_changes_nothing() -> None:
    agent, _, _ = built(shop_fails=True)
    assert agent.auction_bid(obs_with(1), "round", final=True) == 111
    assert agent.handovers == 0


def test_when_both_fail_on_a_bid_the_error_reaches_the_caller() -> None:
    agent, _, _ = built(auction_fails=True, shop_fails=True)
    with pytest.raises(RuntimeError):
        agent.auction_bid(obs_with(1), "round", final=True)


def test_the_shop_is_run_by_apex_predator_alone() -> None:
    agent, auction, shop = built()
    assert agent.actions("obs") == ("order",)
    assert shop.asked == [("actions", "obs")] and auction.asked == []
    agent, auction, _ = built(shop_fails=True)
    with pytest.raises(RuntimeError):  # no handover: the other agent has not followed the shop
        agent.actions("obs")
    assert auction.asked == []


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


def test_it_plays_whole_games_without_an_error_or_a_rejected_action() -> None:
    for parallel in (PARALLEL_COMEBACK, PARALLEL_APEX):
        spec = {"kind": "spicebot", "strategy": "apex_444", "set": {"parallel": parallel}}
        for auction in ("SEQUENTIAL", "ZONE_PARALLEL"):
            me = next(r for r in _play(spec, auction, "apex-444-clean") if r[0] == "Focus")
            assert me[3] >= 1, "it owns a store"
            assert me[6] == 0 and me[7] == 0, f"{parallel}, {auction}: rejected actions {me[6]}, errors {me[7]}"


def test_in_a_whole_game_it_buys_what_the_comeback_auction_buys_for_the_same_money() -> None:
    """The rivals of the simulator do not look at our shop while the auction runs, so the same
    bids give the same auction: the stores and the money are those of `4:44_comeback` in that seat."""
    for seed in ("apex-444-auction-1", "apex-444-auction-2"):
        ours = next(r for r in _play({"kind": "spicebot", "strategy": "apex_444"}, "SEQUENTIAL", seed) if r[0] == "Focus")
        parent = next(r for r in _play({"kind": "spicebot", "strategy": "4:44_comeback"}, "SEQUENTIAL", seed) if r[0] == "Focus")
        assert (ours[3], ours[4]) == (parent[3], parent[4]), seed


def test_with_the_parallel_auction_left_to_apex_predator_and_its_shop_as_shipped_a_parallel_game_is_its_game() -> None:
    spec = {"kind": "spicebot", "strategy": "apex_444", "set": {"parallel": PARALLEL_APEX, "shop": {}}}
    for seed in ("apex-444-parallel-1", "apex-444-parallel-2"):
        assert _play(spec, "ZONE_PARALLEL", seed) == _play({"kind": "spicebot", "strategy": "apex_predator"}, "ZONE_PARALLEL", seed), seed
