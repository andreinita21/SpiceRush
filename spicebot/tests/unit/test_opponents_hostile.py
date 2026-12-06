"""Opponents of the "hostile" group (the red team of apex_predator, docs/apex/redteam.md): legality in
whole games on the three arena maps and both auction types, determinism, a clean start when the same
object plays another game, and the move that sets each one apart."""

from __future__ import annotations

import dataclasses
import random
from typing import Any

import pytest
from arena.apex_bench import FIELDS as BENCH_FIELDS
from arena.duel import FIELDS, FOCUS, SUFFIX, WEAK
from arena.fastsim import expand_roster, play_one

from sim_harness import DEFAULT_PARAMS as P
from sim_harness import play, random_world, round_for
from spicebot.api.contract import PHASE_AUCTION
from spicebot.core.model import AuctionRules, ContractInfo, Observation, SubmitContract
from spicebot.rules.engine import Limits, World
from spicebot.sim.adapter import observe
from spicebot.sim.auction import SEQUENTIAL, ZONE_PARALLEL
from spicebot.sim.game import GameConfig, run_game
from spicebot.sim.mapgen import MapSpec, generate_map
from spicebot.sim.opponents import ALL_GROUPS, ARENA_GROUPS, GROUPS, all_opponents
from spicebot.sim.opponents import hostile as H
from spicebot.sim.opponents.base import BaseOpponent

FAST_RULES = AuctionRules(100_000, 2, 250, 500, 2, 1, 1_000_000)
each_class = pytest.mark.parametrize("cls", H.OPPONENTS, ids=lambda c: c.name)
ORDINARY = ("kelly_bidder", "shark", "price_warrior", "supply_baron", "monopolist", "claude_plan")


def test_group_is_an_arena_group_with_unique_names() -> None:
    assert "hostile" in ARENA_GROUPS
    names = [cls.name for cls in H.OPPONENTS]
    assert tuple(all_opponents(("hostile",))) == tuple(names)
    assert not set(names) & set(all_opponents(GROUPS))
    for cls in H.OPPONENTS:
        assert cls.description and "\n" not in cls.description
        assert cls.name == cls.name.lower() and " " not in cls.name
        assert cls.name.startswith(H.ALLY_PREFIX), "members recognise each other by this prefix"
        assert cls.kind in {"exploiter", "griefer", "coalition", "control"}
    # No name is the beginning of another: a coalition finds its members by its own name.
    assert not [(a, b) for a in names for b in names if a != b and b.startswith(a)]


# ---------------------------------------------------------------- legality and determinism


@each_class
@pytest.mark.parametrize("seed", (11, 12))
def test_whole_games_among_copies_are_legal(cls: type[BaseOpponent], seed: int) -> None:
    rng = random.Random(seed)
    teams, ticks = rng.randint(4, 6), rng.randint(40, 80)
    world = random_world(seed, teams=teams, ticks=ticks)
    agents = {team: cls(random.Random(seed * 100 + i)) for i, team in enumerate(world.balance)}
    result = play(world, agents, seed=seed, rules=FAST_RULES)
    assert world.finished
    assert result.rejected_total == 0
    assert result.overspend == []


@each_class
def test_same_seed_same_game(cls: type[BaseOpponent]) -> None:
    def scores() -> dict[str, int]:
        world = random_world(31, teams=4, ticks=40)
        agents = {t: cls(random.Random(i)) for i, t in enumerate(world.balance)}
        return play(world, agents, seed=31, rules=FAST_RULES).scores

    assert scores() == scores()


def _roster(*, focus: bool = True, extra: tuple[dict[str, Any], ...] = ()) -> list[dict[str, Any]]:
    roster: list[dict[str, Any]] = []
    if focus:
        roster.append({"kind": "spicebot", "strategy": "enhanced_v3", "label": FOCUS})
    roster += [{"kind": "opponent", "name": cls.name, "label": cls.name} for cls in H.OPPONENTS]
    roster.append({"kind": "opponent", "name": "hostile_denier", "label": "hostile_denier #2"})
    roster += [{"kind": "opponent", "name": name, "label": name} for name in ORDINARY]
    return [*roster, *extra]


def _play(roster: list[dict[str, Any]], *, game_map: str, auction: str, ticks: int = 30, seed: str = "t") -> dict[str, Any]:
    record = play_one({
        "index": 0, "series": 0, "seed": f"{seed}/{game_map}/{auction}", "map_seed": f"{seed}/{game_map}",
        "seats": expand_roster(roster),
        "params": {"map": game_map, "playingTicks": ticks, "auctionStrategy": auction},
    })
    assert record["error"] is None, record["error"]
    return record


@pytest.mark.parametrize("auction", ("SEQUENTIAL", "ZONE_PARALLEL"))
@pytest.mark.parametrize("game_map", ("generated", "default", "sunday40"))
def test_whole_games_against_the_target_have_no_rejected_action_and_no_exception(game_map: str, auction: str) -> None:
    """Everybody at once, the target included, on the maps and with the auctions of the arena."""
    record = _play(_roster(), game_map=game_map, auction=auction)
    rows = {row["team"]: row for row in record["rows"]}
    assert len(rows) == len(H.OPPONENTS) + 2 + len(ORDINARY)
    for team, row in rows.items():
        if team.startswith(H.ALLY_PREFIX) or team == FOCUS:
            assert (row["rejected"], row["errors"]) == (0, 0), team
    # Hostile or not, they are there to play: at most one of them ends without a store where
    # stores are plentiful. Where they are scarce (the Default map: 24 stores for the 21 teams of
    # this line-up) some teams end without one whatever they do, the controls included, and the
    # coalitions give their own up by design: at most half of the hostile teams.
    storeless = [t for t, row in rows.items() if t.startswith(H.ALLY_PREFIX) and row["stores"] == 0]
    hostile = sum(1 for t in rows if t.startswith(H.ALLY_PREFIX))
    assert len(storeless) <= (1 if game_map == "sunday40" else hostile // 2), storeless


def _config(strategy: str, ticks: int = 25) -> GameConfig:
    return GameConfig(P, ticks, FAST_RULES, auction_strategy=strategy, reveal_game_length=False,
                      limits=Limits(256, 5000), beliefs=P, membership_known=True)


def _others(seed: int) -> dict[str, Any]:
    ordinary = all_opponents(ALL_GROUPS)
    agents: dict[str, Any] = {FOCUS: H.spicebot_copy("enhanced_v3")}
    for i, name in enumerate(ORDINARY):
        agents[name] = ordinary[name](random.Random(f"{seed}/{i}"))
    return agents


def _hostile_agents(seed: int) -> dict[str, Any]:
    agents = {cls.name: cls(random.Random(f"{seed}/{cls.name}")) for cls in H.OPPONENTS}
    agents["hostile_denier #2"] = H.HostileDenier(random.Random(f"{seed}/second"))
    return agents


@pytest.mark.parametrize("strategy", (SEQUENTIAL, ZONE_PARALLEL))
def test_the_same_objects_start_clean_in_a_second_game(strategy: str) -> None:
    """A second game played by objects that have already played one ends exactly like the same game
    played by new objects: nothing of the first game is left in them."""

    def second_game(hostile: dict[str, Any]) -> dict[str, tuple[int, int]]:
        agents = {**_others(2), **hostile}
        game_map = generate_map(MapSpec.from_organizers(len(agents)), random.Random("second/map"))
        result = run_game(game_map, agents, _config(strategy), random.Random("second/game"))
        assert all(row.rejected_actions == 0 and row.agent_errors == 0 for row in result.teams.values())
        return {team: (row.score, row.stores) for team, row in result.teams.items()}

    used = _hostile_agents(7)
    first = {**_others(1), **used}
    first_map = generate_map(MapSpec.from_organizers(len(first)), random.Random("first/map"))
    run_game(first_map, first, _config(strategy, ticks=31), random.Random("first/game"))
    assert second_game(used) == second_game(_hostile_agents(7))


# ---------------------------------------------------------------- the model of the target


class _Listening:
    """Wraps an agent and notes what it answered every time it was asked."""

    def __init__(self, agent: Any) -> None:
        self.agent, self.name, self.heard = agent, agent.name, {}

    def auction_bid(self, obs: Any, rnd: Any, *, final: bool) -> int | None:
        amount = self.agent.auction_bid(obs, rnd, final=final)
        self.heard[(rnd.store_id, final, rnd.high_bid, rnd.leader)] = amount
        return amount

    def actions(self, obs: Any) -> Any:
        return self.agent.actions(obs)


class _Spy(H.HostileSniper):
    """Asks the shadow like the sniper and never acts on the answer."""

    def _reset(self) -> None:
        super()._reset()
        self.predicted: dict[Any, int | None] = {}

    def _move(self, obs: Observation, rnd: Any, own: int | None, *, final: bool) -> int | None:
        theirs = self._target_plan(obs, H.find_target(obs), final=final).get(rnd.round_id)
        self.predicted[(rnd.store_id, final, rnd.high_bid, rnd.leader)] = theirs
        return None


@pytest.mark.parametrize("strategy", (SEQUENTIAL, ZONE_PARALLEL))
@pytest.mark.parametrize("scarce", (False, True), ids=("plenty", "scarce"))
def test_the_shadow_names_every_bid_of_the_target(strategy: str, scarce: bool) -> None:
    """From public data alone: the published state of the auction and the target's published cash."""
    agents = _others(5)
    target = _Listening(agents[FOCUS])
    spy = _Spy(random.Random(0))
    agents = {**agents, FOCUS: target, "hostile_spy": spy}
    spec = MapSpec.from_organizers(len(agents))
    if scarce:
        spec = dataclasses.replace(spec, stores_per_player=1.1)
    game_map = generate_map(spec, random.Random("shadow/map"))
    run_game(game_map, agents, _config(strategy, ticks=3), random.Random("shadow/game"))
    common = set(target.heard) & set(spy.predicted)
    assert len(common) >= 0.8 * len(target.heard)
    assert sum(target.heard[k] is not None for k in common) >= (1 if scarce else 2)
    assert {k: spy.predicted[k] for k in common} == {k: target.heard[k] for k in common}


@pytest.mark.parametrize("target_strategy", ("enhanced_v4", "apex_predator"))
@pytest.mark.parametrize("strategy", (SEQUENTIAL, ZONE_PARALLEL))
def test_the_shadow_names_the_bids_of_the_other_spicebot_strategies(
        strategy: str, target_strategy: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """The attackers can be pointed at another of our strategies (``REDTEAM_SHADOW``): their
    model then reproduces that strategy's bids from public data, as it does `enhanced_v3`'s."""
    monkeypatch.setenv(H.SHADOW_ENV, target_strategy)
    agents = _others(5)
    target = _Listening(H.spicebot_copy(target_strategy))
    spy = _Spy(random.Random(0))
    agents = {**agents, FOCUS: target, "hostile_spy": spy}
    game_map = generate_map(MapSpec.from_organizers(len(agents)), random.Random("shadow/map"))
    run_game(game_map, agents, _config(strategy, ticks=3), random.Random("shadow/game"))
    common = set(target.heard) & set(spy.predicted)
    assert len(common) >= 0.8 * len(target.heard)
    if strategy == ZONE_PARALLEL and target_strategy == "enhanced_v4":
        # Its early seed bid (gemini-carbon's parallel_seed) goes to the first acceptable round it is
        # shown, and the simulator shows each bot the open rounds in its own random order: the amount
        # is predicted, the store is not. The bids of the final call, which the attacks answer, are.
        seeds = sorted(v for k, v in target.heard.items() if k in common and not k[1] and v is not None)
        assert seeds == sorted(v for k, v in spy.predicted.items() if k in common and not k[1] and v is not None)
        common = {k for k in common if k[1]}
    assert sum(target.heard[k] is not None for k in common) >= 2
    assert {k: spy.predicted[k] for k in common} == {k: target.heard[k] for k in common}


def test_without_the_target_a_mirror_is_spicebot_itself() -> None:
    """The opponents built on SpiceBot differ from it by their move against the target and by nothing
    else: with no target in the game they play SpiceBot's game, decision for decision."""
    def row(seat: dict[str, Any]) -> tuple[int, int, float]:
        roster = [{**seat, "label": "X"}, *({"kind": "opponent", "name": n, "label": n} for n in ORDINARY)]
        record = _play(roster, game_map="generated", auction="SEQUENTIAL", ticks=40, seed="mirror")
        mine = next(r for r in record["rows"] if r["team"] == "X")
        return mine["score"], mine["stores"], mine["paid"]

    plain = row({"kind": "spicebot", "strategy": "enhanced_v3"})
    assert row({"kind": "opponent", "name": "hostile_sniper"}) == plain
    assert row({"kind": "opponent", "name": "hostile_shill"}) == plain
    assert row({"kind": "opponent", "name": "hostile_raider"}) == plain
    assert row({"kind": "opponent", "name": "hostile_mirror"}) == plain


# ---------------------------------------------------------------- the moves


def _auction_world(names: tuple[str, ...], seed: int = 5, *, stores_per_team: float | None = None) -> World:
    base = random_world(seed, teams=len(names), ticks=500, owned=False)
    stores = list(base.stores.values())
    if stores_per_team is not None:
        stores = stores[: max(2, round(stores_per_team * len(names)))]
    keep = {s.id for s in stores}
    zones = [dataclasses.replace(z, store_ids=tuple(i for i in z.store_ids if i in keep)) for z in base.zones]
    return World(base.params, playing_ticks=500, zones=[z for z in zones if z.store_ids], stores=stores,
                 suppliers=base.suppliers.values(), balances=dict.fromkeys(names, 100_000))


def _obs(world: World, team: str, store_id: int, *, high_bid: int = 0, leader: str | None = None) -> tuple[Observation, Any]:
    rnd = round_for(world, store_id, high_bid=high_bid, leader=leader)
    obs = observe(world, team, auction=FAST_RULES, phase=PHASE_AUCTION, rounds_closed=0,
                  auctioned_store_ids=(), open_rounds=(rnd,), reveal_game_length=False)
    return obs, rnd


def _wanted_store(world: World, team: str) -> tuple[int, int]:
    """A store SpiceBot bids for when it opens the auction, and its bid."""
    for sid in world.stores:
        obs, rnd = _obs(world, team, sid)
        amount = H.spicebot_copy("enhanced_v3").auction_bid(obs, rnd, final=True)
        if amount is not None:
            return sid, amount
    raise AssertionError("no store worth a bid")


def test_the_sniper_bids_one_credit_over_the_target_for_a_store_both_want() -> None:
    world = _auction_world((FOCUS, "hostile_sniper", "A", "B"))
    sid, theirs = _wanted_store(world, FOCUS)
    sniper = H.HostileSniper(random.Random(0))
    obs, rnd = _obs(world, "hostile_sniper", sid)
    assert sniper.auction_bid(obs, rnd, final=False) is None  # like SpiceBot: only at the final call
    assert sniper.auction_bid(obs, rnd, final=True) == theirs + 1
    assert sniper.counters == {"topped": 1}
    # A target that is much richer bids more than the sniper would pay: it keeps to its own bid.
    world.balance["hostile_sniper"] = 40_000
    obs, rnd = _obs(world, "hostile_sniper", sid)
    poor = H.HostileSniper(random.Random(0))
    own = H.spicebot_copy("enhanced_v3").auction_bid(obs, rnd, final=True)
    assert poor.auction_bid(obs, rnd, final=True) == own and (own is None or own < theirs)


def test_the_raider_takes_one_of_the_best_stores_a_credit_over_the_target_and_only_once() -> None:
    names = (FOCUS, "hostile_raider #1", "hostile_raider #2", "A")
    world = _auction_world(names)
    raider = H.HostileRaider(random.Random(0))
    obs0, _ = _obs(world, "hostile_raider #1", next(iter(world.stores)))
    best = max(world.stores, key=lambda sid: raider._quality(obs0, sid))
    worst = min(world.stores, key=lambda sid: raider._quality(obs0, sid))
    obs, rnd = _obs(world, FOCUS, best)
    theirs = H.spicebot_copy("enhanced_v3").auction_bid(obs, rnd, final=True)
    assert theirs is not None
    obs, rnd = _obs(world, "hostile_raider #1", best)
    assert raider._is_top(obs, rnd) and raider.auction_bid(obs, rnd, final=True) == theirs + 1
    # The second raider waits for its turn: it plays SpiceBot's own bid.
    obs, rnd = _obs(world, "hostile_raider #2", best)
    assert H.HostileRaider(random.Random(0)).auction_bid(obs, rnd, final=True) == theirs
    # A bid in view above the target's ceiling: one credit over that, within 90% of its cash.
    obs, rnd = _obs(world, "hostile_raider #1", best, high_bid=theirs + 4_000, leader="A")
    assert H.HostileRaider(random.Random(0)).auction_bid(obs, rnd, final=True) == theirs + 4_001
    obs, rnd = _obs(world, "hostile_raider #1", best, high_bid=95_000, leader="A")
    assert H.HostileRaider(random.Random(0)).auction_bid(obs, rnd, final=True) is None
    # An ordinary store is left to SpiceBot's own rules.
    obs, rnd = _obs(world, "hostile_raider #1", worst)
    own = H.spicebot_copy("enhanced_v3").auction_bid(obs, rnd, final=True)
    assert H.HostileRaider(random.Random(0)).auction_bid(obs, rnd, final=True) == own


def test_one_member_of_the_coalition_tops_the_target_and_the_poorest_that_can_goes_first() -> None:
    names = (FOCUS, "hostile_denier #1", "hostile_denier #2", "A")
    world = _auction_world(names)
    sid, theirs = _wanted_store(world, FOCUS)
    world.balance["hostile_denier #2"] = theirs + 500  # poorer, and still able to pay

    def bid(team: str, *, final: bool = True) -> int | None:
        obs, rnd = _obs(world, team, sid)
        return H.HostileDenier(random.Random(0)).auction_bid(obs, rnd, final=final)

    assert (bid("hostile_denier #1"), bid("hostile_denier #2")) == (None, theirs + 1)
    world.balance["hostile_denier #2"] = theirs  # cannot pay one more: the other member steps in
    assert (bid("hostile_denier #1"), bid("hostile_denier #2")) == (theirs + 1, None)
    assert bid("hostile_denier #1", final=False) is None  # the target has not bid: nothing to top yet


def test_the_coalition_answers_a_bid_the_target_shows_early() -> None:
    names = (FOCUS, "hostile_denier #1", "hostile_denier #2", "A")
    world = _auction_world(names)
    sid, _ = _wanted_store(world, FOCUS)
    obs, rnd = _obs(world, "hostile_denier #1", sid, high_bid=61_000, leader=FOCUS)
    denier = H.HostileDenier(random.Random(0))
    assert denier.auction_bid(obs, rnd, final=False) is None  # at the final call, where it cannot be answered
    assert denier.auction_bid(obs, rnd, final=True) == 61_001
    assert denier.counters == {"answered": 1}


def test_the_closer_leaves_the_target_its_first_store_and_tops_every_bid_for_the_second() -> None:
    names = (FOCUS, "hostile_closer #1", "hostile_closer #2", "A")
    world = _auction_world(names)
    sid, _ = _wanted_store(world, FOCUS)

    def bid(team: str, store_id: int) -> int | None:
        obs, rnd = _obs(world, team, store_id)
        return H.HostileCloser(random.Random(0)).auction_bid(obs, rnd, final=True)

    # The target has no store yet: the members keep their slots and their cash.
    assert (bid("hostile_closer #1", sid), bid("hostile_closer #2", sid)) == (None, None)
    world.stores[sid].owner = FOCUS
    second, theirs = _wanted_store(world, FOCUS)
    world.balance["hostile_closer #2"] = theirs + 500  # the poorer member that can pay goes first
    assert (bid("hostile_closer #1", second), bid("hostile_closer #2", second)) == (None, theirs + 1)
    # A member without a store buys one when the auction is about to end, whatever the target does.
    closer = H.HostileCloser(random.Random(0))
    obs, rnd = _obs(world, "hostile_closer #1", second)
    late = dataclasses.replace(obs, rounds_closed=len(world.stores) - 1)
    assert closer._last_resort(late, rnd, None, final=True) == rnd.high_bid + 1
    assert closer._last_resort(obs, rnd, None, final=True) is None
    # ... and takes a store nobody has bid on by the final call, for a small sum, while it has none.
    cheap = round(H.HostileCloser.free_store_share * FAST_RULES.starting_balance)
    assert closer._free_store(obs, rnd, None, final=True) == cheap
    assert closer._free_store(obs, rnd, None, final=False) is None
    bid_on, rnd_bid_on = _obs(world, "hostile_closer #1", second, high_bid=500, leader="A")
    assert closer._free_store(bid_on, rnd_bid_on, None, final=True) is None


def test_the_flooder_walls_a_batch_the_target_is_about_to_bid_in() -> None:
    names = (FOCUS, "hostile_flooder", "A", "B")
    world = _auction_world(names)
    obs = rounds = None
    for zone in sorted(world.zones, key=lambda z: (-len(z.store_ids), z.id)):
        rounds = tuple(round_for(world, sid, round_id=i + 1) for i, sid in enumerate(zone.store_ids))
        obs = observe(world, "hostile_flooder", auction=FAST_RULES, phase=PHASE_AUCTION, rounds_closed=0,
                      auctioned_store_ids=(), open_rounds=rounds, reveal_game_length=False)
        if len(rounds) >= 2 and H._Shadow().probe(obs, FOCUS, final=True):
            break
    assert obs is not None and rounds is not None and len(rounds) >= 2
    flooder = H.HostileFlooder(random.Random(0))
    assert flooder.auction_slice(0, 8) is True  # asked at every slice it may bid in
    bids = {r.store_id: flooder.auction_bid(obs, r, final=False) for r in rounds}
    assert None not in bids.values(), "every store of the batch gets a bid of the wall"
    low = min(bids.values())  # type: ignore[type-var]
    assert sorted(bids.values()) == list(range(low, low + len(rounds)))  # type: ignore[arg-type]
    # Shown on every store, the wall leaves the target with nothing to bid; a credit under it does not.
    shown = {r.round_id: (bids[r.store_id], "hostile_flooder") for r in rounds}
    assert H._Shadow().probe(obs, FOCUS, shown, final=True) == {}
    assert flooder.counters["walls"] == 1 and flooder.counters["wall_stores"] == len(rounds)
    # In a sequential auction it is SpiceBot.
    one = (rounds[0],)
    seq = dataclasses.replace(obs, open_rounds=one)
    assert H.HostileFlooder(random.Random(0)).auction_bid(seq, rounds[0], final=True) == \
        H.spicebot_copy("enhanced_v3").auction_bid(seq, rounds[0], final=True)


def test_the_shill_shows_a_bid_the_target_tops_where_the_target_does_not_bid_its_ceiling() -> None:
    names = (FOCUS, "hostile_shill", *(f"T{i}" for i in range(8)))
    world = _auction_world(names, stores_per_team=1.1)  # fewer stores than rivals have room for
    shill = H.HostileShill(random.Random(0))
    shadow = H._Shadow()
    pushed = 0
    for sid in world.stores:
        obs, rnd = _obs(world, "hostile_shill", sid)
        alone = shadow.probe(obs, FOCUS).get(rnd.round_id)
        shown = H.HostileShill(random.Random(0)).auction_bid(obs, rnd, final=False)
        if shown is None:
            continue
        pushed += 1
        answer = shadow.probe(obs, FOCUS, {rnd.round_id: (shown, "hostile_shill")}).get(rnd.round_id)
        assert alone is not None and answer is not None and answer > shown > alone
        assert answer - alone >= shill.min_gain * FAST_RULES.starting_balance
        assert shown <= shill.max_risk * obs.balance
    assert pushed >= 1
    # Where SpiceBot bids its ceiling whatever is in view, there is nothing to push.
    plenty = _auction_world(names)
    sid, _ = _wanted_store(plenty, FOCUS)
    obs, rnd = _obs(plenty, "hostile_shill", sid)
    assert H.HostileShill(random.Random(0)).auction_bid(obs, rnd, final=False) is None


def _playing_world(names: tuple[str, ...], owners: dict[int, str], seed: int = 5) -> World:
    world = _auction_world(names, seed)
    for sid, team in owners.items():
        world.stores[sid].owner = team
    return world


def _shared_zone(world: World) -> tuple[int, int, int]:
    """(a, b, c): stores a and b share a zone, store c shares none with a."""
    for zone in world.zones:
        if len(zone.store_ids) >= 2:
            a, b = zone.store_ids[:2]
            zones_a = {z.id for z in world.zones if a in z.store_ids}
            for c in world.stores:
                if c not in (a, b) and not zones_a & {z.id for z in world.zones if c in z.store_ids}:
                    return a, b, c
    raise AssertionError("no zone with two stores")


def test_the_dumper_follows_the_target_into_its_zone_and_sells_there_at_cost() -> None:
    names = (FOCUS, "hostile_dumper", "A", "B")
    world = _auction_world(names)
    a, b, c = _shared_zone(world)
    world.stores[a].owner = FOCUS
    dumper = H.HostileDumper(random.Random(0))
    obs, rnd = _obs(world, "hostile_dumper", b)
    assert dumper.auction_bid(obs, rnd, final=False) is None
    bid = dumper.auction_bid(obs, rnd, final=True)
    assert bid == int(dumper.follow_share * FAST_RULES.starting_balance)
    obs, rnd = _obs(world, "hostile_dumper", c)
    assert dumper.auction_bid(obs, rnd, final=True) is None  # its slots wait for the target's zones

    world = _playing_world(names, {a: FOCUS, b: "hostile_dumper", c: "hostile_dumper"})
    world.stores[b].stock = world.stores[c].stock = 200
    obs = observe(world, "hostile_dumper", auction=FAST_RULES, reveal_game_length=False)
    cost = dumper.unit_cost(obs, b)
    assert dumper._contact(obs, b) and not dumper._contact(obs, c)
    assert dumper._price(obs, b, 10_000, cost) == dumper._dump_price(cost) == -(-cost // 1)
    assert dumper._price(obs, c, 10_000, cost) > 1.3 * cost  # elsewhere it sells for profit
    assert dumper._target_units(obs, b, cost) >= dumper._target_units(obs, c, cost)


def test_the_predator_stops_dumping_at_the_top_rating_and_starts_again_when_it_has_worn_down() -> None:
    names = (FOCUS, "hostile_predator", "A", "B")
    a, b, _ = _shared_zone(_auction_world(names))
    world = _playing_world(names, {a: FOCUS, b: "hostile_predator"})
    predator = H.HostilePredator(random.Random(0))

    def dumping(rating: float) -> bool:
        world.stores[b].rating = rating
        return predator._dumping(observe(world, "hostile_predator", auction=FAST_RULES, reveal_game_length=False), b)

    assert [dumping(r) for r in (3.0, 4.6, 4.8, 4.2, 3.95, 3.8, 4.5, 4.75)] == [
        True, True, False, False, False, True, True, False]


def test_the_blinker_takes_visible_room_at_the_cheapest_suppliers_with_short_contracts_at_a_top_offer() -> None:
    names = ("hostile_blinker", "A", "B", "C")
    world = _auction_world(names)
    mine = list(world.stores)[:2]
    for sid in mine:
        world.stores[sid].owner = "hostile_blinker"
    blinker = H.HostileBlinker(random.Random(0))
    obs = observe(world, "hostile_blinker", auction=FAST_RULES, reveal_game_length=False)
    orders = [a for a in blinker.actions(obs) if isinstance(a, SubmitContract)]
    cheapest = sorted(obs.suppliers.values(), key=lambda s: (s.price, s.id))[: blinker.trap_suppliers]
    blocks = [o for o in orders if o.duration == H.BLOCK_TICKS]
    assert blocks and {o.supplier_id for o in blocks} <= {s.id for s in cheapest}
    for o in blocks:
        sup = obs.suppliers[o.supplier_id]
        dearer = min((s.price for s in obs.suppliers.values() if s.price > sup.price), default=sup.price)
        assert o.price == min(dearer + blinker.top_margin, int(blinker.max_offer_factor * sup.price))
        assert o.qty <= sup.free
    # The rest of its supply comes from the other suppliers, with ordinary contracts.
    assert all(o.supplier_id not in {s.id for s in cheapest} for o in orders if o not in blocks)
    # A block that did not activate is offered at more the next time.
    contract = ContractInfo(1, blocks[0].supplier_id, blocks[0].store_id, blocks[0].qty, blocks[0].price,
                            H.BLOCK_TICKS, None, obs.tick + H.BLOCK_TICKS, "QUEUED")
    blinker._blocks.add(1)
    later = dataclasses.replace(obs, tick=obs.tick + 1, contracts=(contract,))
    blinker._pending = []
    blinker.actions(later)
    assert blinker._raised == {blocks[0].supplier_id: blinker.raise_step}


# ---------------------------------------------------------------- the line-ups


def test_hostile_line_ups_seat_the_opponents_in_place_of_ordinary_rivals() -> None:
    names = {cls.name for cls in H.OPPONENTS}
    mine = {k: v for k, v in FIELDS.items() if k.startswith("hostile")}
    assert {"hostile_supply19", "hostile_auction19", "hostile_zone19", "hostile_coalition19", "hostile_mix19"} <= set(mine)
    for key, roster in mine.items():
        assert BENCH_FIELDS[key] is roster, "arena.apex_bench plays them by the same name"
        seats = expand_roster(roster)
        base_key = next(b for b in WEAK if key.endswith(SUFFIX[b]) or key.endswith(SUFFIX[b].lstrip("_")))
        assert len(seats) == len(expand_roster(FIELDS[base_key])), key
        teams = [s["team"] for s in seats]
        assert len(set(teams)) == len(teams) and FOCUS not in teams
        hostile = [s for s in seats if s["spec"].get("kind") == "opponent" and s["spec"].get("name") in names]
        assert hostile and all(s["team"].startswith(H.ALLY_PREFIX) for s in hostile), key
        assert all(s["team"].startswith(s["spec"]["name"]) for s in hostile)
    base = {s["team"] for s in expand_roster(FIELDS["arena20"])}
    zone2 = {s["team"] for s in expand_roster(FIELDS["hostile_zone2_19"])}
    assert len(base - zone2) == 2 and zone2 - base == {"hostile_dumper #1", "hostile_dumper #2"}
    # An opponent built on SpiceBot takes the seat of the plain copy of our bot.
    auction = {s["team"] for s in expand_roster(FIELDS["hostile_auction19"])}
    assert base - auction == {"SpiceBot enhanced v3"} and auction - base == {"hostile_sniper"}


# ---------------------------------------------------------------- the acceptance suite


def test_the_acceptance_suite_names_line_ups_that_exist_and_summarizes_paired_games() -> None:
    from arena import hostile_acceptance as A

    for cell in A.CELLS:
        for arm in (cell.base, *(a for _, a in cell.attacks)):
            assert arm in FIELDS, arm
        assert cell.auction in ("seq", "par") and cell.games >= 2
    cell = A.Cell("t", "arena20", (("x", "hostile_zone2_19"),), "sunday40", "seq", 500, 2, False)

    def game(arm: str, index: int, score: int, stores: int, hostile: int = 2) -> dict[str, Any]:
        rows = [{"team": FOCUS, "score": score, "stores": stores, "dnq": stores == 0},
                {"team": "hostile_dumper #1", "score": 1, "stores": hostile, "dnq": hostile == 0}]
        return {"arm": arm, "index": index, "rows": rows, "error": None}

    records = [game("arena20", 0, 1000, 2), game("arena20", 1, 2000, 2),
               game("hostile_zone2_19", 0, 800, 1, hostile=0), game("hostile_zone2_19", 1, 2000, 2)]
    base, attack = A.summarize_cell(cell, records)
    assert (base["games"], base["one_store"], base["dnq"]) == (2, 0, 0)
    assert (attack["one_store"], attack["worse"], attack["better"], attack["attacker_storeless"]) == (1, 1, 0, 1)
    assert attack["ratio"] == pytest.approx(-0.1) and attack["measure"] == "score"
    line = A.render_line(attack)
    assert "one store  1/2" in line and "DNQ  0/2" in line and "-10.0%" in line and "1 without one" in line
    # The auction alone: customers instead of score; a failed game is counted, not used.
    cell = A.Cell("t", "arena20", (("x", "hostile_closer19"),), "sunday40", "seq", 500, 2, True)

    def auction(arm: str, index: int, customers: float, stores: int) -> dict[str, Any]:
        teams = {FOCUS: {"stores": stores, "customers": customers}, "hostile_closer": {"stores": 2}}
        return {"arm": arm, "index": index, "teams": teams, "error": None}

    records = [auction("arena20", 0, 400.0, 2), auction("arena20", 1, 300.0, 2), auction("hostile_closer19", 0, 100.0, 1),
               {"arm": "hostile_closer19", "index": 1, "error": "boom"}]
    _, attack = A.summarize_cell(cell, records)
    assert (attack["games"], attack["failed"], attack["one_store"], attack["change"]) == (1, 1, 1, -300.0)
    assert "customers" in A.render_line(attack) and "FAILED GAMES 1" in A.render_line(attack)
