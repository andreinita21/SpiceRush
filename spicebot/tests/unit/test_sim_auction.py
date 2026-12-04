"""The simulated auction follows the server's rules (docs/GAME_RULES.md, section 4)."""

from __future__ import annotations

import dataclasses
import random
from collections.abc import Callable, Sequence

import pytest

from conftest import make_settings
from sim_harness import DEFAULT_PARAMS
from spicebot.core.model import Action, AuctionRules, Observation, RoundInfo, SetPrice, SubmitContract
from spicebot.rules.engine import Store, Supplier, World, Zone
from spicebot.sim.auction import SEQUENTIAL, ZONE_PARALLEL, run_auction, zone_batches
from spicebot.sim.mapgen import MapSpec, generate_map
from spicebot.strategy.baseline import BaselineAgent, BaselineConfig

# One-second rounds polled every 250 ms: four slices per round, cooldown of two slices.
RULES = AuctionRules(1000, 1, 250, 500, 2, 1, 1_000_000)
BidFn = Callable[[Observation, RoundInfo, bool], int | None]


class Scripted:
    """An agent driven by plain functions; remembers everything it was shown."""

    def __init__(
        self,
        name: str,
        bid: BidFn | None = None,
        acts: Callable[[Observation], Sequence[Action]] | None = None,
    ) -> None:
        self.name = name
        self._bid = bid
        self._acts = acts
        self.shown: list[tuple[int | None, int, str | None, bool]] = []
        self.observations: list[Observation] = []

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        self.shown.append((rnd.store_id, rnd.high_bid, rnd.leader, final))
        self.observations.append(obs)
        return self._bid(obs, rnd, final) if self._bid else None

    def actions(self, obs: Observation) -> Sequence[Action]:
        return self._acts(obs) if self._acts else []


def small_world(
    n_stores: int = 1,
    teams: Sequence[str] = ("A", "B", "C"),
    balance: int = 1000,
    zones: Sequence[Zone] | None = None,
) -> World:
    stores = [Store(i, f"S{i}", 100, None, DEFAULT_PARAMS.initial_rating) for i in range(1, n_stores + 1)]
    return World(
        DEFAULT_PARAMS,
        playing_ticks=20,
        zones=zones or [Zone(1, "Z1", 300, tuple(s.id for s in stores))],
        stores=stores,
        suppliers=[Supplier(1, "Sup", 20, 1000)],
        balances=dict.fromkeys(teams, balance),
    )


def opening(amount: int) -> BidFn:
    """Bid ``amount`` once, while nobody has bid yet."""
    return lambda obs, rnd, final: amount if rnd.high_bid == 0 else None


@pytest.mark.parametrize("seed", range(6))
def test_highest_bid_wins_and_pays_exactly_what_it_bid(seed: int) -> None:
    world = small_world()
    agents = {"A": Scripted("a", opening(100)), "B": Scripted("b", opening(150)), "C": Scripted("c")}
    result = run_auction(world, agents, RULES, random.Random(seed))
    (record,) = result.rounds
    assert (record.winner, record.price, record.outcome) == ("B", 150, "HIGH_BIDDER")
    assert world.stores[1].owner == "B"
    assert world.balance == {"A": 1000, "B": 850, "C": 1000}
    assert result.paid == {"A": 0, "B": 150, "C": 0}
    assert result.closing_bids == [150]


def test_equal_bid_is_refused_and_the_leader_cannot_raise_itself() -> None:
    world = small_world()

    def a_bid(obs: Observation, rnd: RoundInfo, final: bool) -> int | None:
        return 100 if rnd.high_bid == 0 else 200  # second call: tries to raise its own leading bid

    agents = {
        "A": Scripted("a", a_bid),
        "B": Scripted("b", lambda obs, rnd, final: 100 if final else None),
    }
    result = run_auction(world, agents, RULES, random.Random(1))
    (record,) = result.rounds
    assert (record.winner, record.price) == ("A", 100)
    assert result.refused_bids == {"A": 1, "B": 1}
    assert world.balance["A"] == 900


@pytest.mark.parametrize(("cooldown_ms", "attempts"), [(500, 2), (250, 4), (300, 2), (1000, 1)])
def test_cooldown_limits_attempts_and_refused_bids_consume_it(cooldown_ms: int, attempts: int) -> None:
    world = small_world(teams=("A", "B"))
    rules = dataclasses.replace(RULES, bid_cooldown_ms=cooldown_ms)
    eager: BidFn = lambda obs, rnd, final: rnd.high_bid + 1  # noqa: E731 - bids whenever asked
    agents = {"A": Scripted("a", eager), "B": Scripted("b", eager)}
    result = run_auction(world, agents, rules, random.Random(2))
    for team in agents:
        assert result.accepted_bids[team] + result.refused_bids[team] == attempts


@pytest.mark.parametrize("seed", range(6))
def test_a_bid_in_the_last_poll_window_cannot_be_answered(seed: int) -> None:
    world = small_world()
    responder = Scripted("c", lambda obs, rnd, final: None if rnd.leader == obs.me else rnd.high_bid + 5)
    agents = {
        "A": Scripted("a", opening(10)),
        "B": Scripted("b", lambda obs, rnd, final: rnd.high_bid + 1 if final else None),
        "C": responder,
    }
    result = run_auction(world, agents, RULES, random.Random(seed))
    (record,) = result.rounds
    assert (record.winner, record.price) == ("B", 16)
    assert max(high for _, high, _, _ in responder.shown) < 16, "the sniping bid was never published"


def test_store_cap_and_balance_are_enforced_on_bids() -> None:
    world = small_world(n_stores=2)
    rules = dataclasses.replace(RULES, max_stores_per_team=1)
    agents = {
        "A": Scripted("a", opening(100)),  # wins the first store, is refused on the second
        "B": Scripted("b", opening(5000)),  # cannot afford its own bid
        "C": Scripted("c"),
    }
    result = run_auction(world, agents, rules, random.Random(3))
    assert sorted(r.outcome for r in result.rounds) == ["HIGH_BIDDER", "NO_BIDS"]
    assert sum(1 for s in world.stores.values() if s.owner == "A") == 1
    assert result.accepted_bids == {"A": 1, "B": 0, "C": 0}
    assert result.refused_bids["A"] >= 1 and result.refused_bids["B"] >= 2
    assert world.balance == {"A": 900, "B": 1000, "C": 1000}


def test_bids_outside_the_allowed_range_or_malformed_are_refused() -> None:
    world = small_world(teams=("A", "B", "C", "D"))
    rules = dataclasses.replace(RULES, min_bid=10, max_bid=500)
    agents = {
        "A": Scripted("a", opening(5)),  # below the minimum
        "B": Scripted("b", opening(501)),  # above the maximum
        "C": Scripted("c", lambda obs, rnd, final: 99.5 if rnd.high_bid == 0 else None),  # type: ignore[arg-type,return-value]
        "D": Scripted("d", lambda obs, rnd, final: 20 if final else None),
    }
    result = run_auction(world, agents, rules, random.Random(4))
    (record,) = result.rounds
    assert (record.winner, record.price) == ("D", 20)
    assert result.accepted_bids == {"A": 0, "B": 0, "C": 0, "D": 1}
    assert all(result.refused_bids[t] >= 1 for t in "ABC") and result.refused_bids["D"] == 0


def _parallel_agents(with_rival: bool = True) -> dict[str, Scripted]:
    def a_bid(obs: Observation, rnd: RoundInfo, final: bool) -> int | None:
        if rnd.store_id == 1 and rnd.leader != obs.me and rnd.high_bid < 300:
            return 300
        # Waits until B's bid has been published, so that both bids exist when the round closes.
        if rnd.store_id == 2 and rnd.leader != obs.me and rnd.high_bid == (150 if with_rival else 0):
            return 200
        return None

    return {
        "A": Scripted("a", a_bid),
        "B": Scripted(
            "b",
            (lambda obs, rnd, final: 150 if rnd.store_id == 2 and rnd.high_bid == 0 else None)
            if with_rival
            else None,
        ),
        "C": Scripted("c", lambda obs, rnd, final: 100 if rnd.store_id == 3 and rnd.high_bid == 0 else None),
    }


@pytest.mark.parametrize("seed", range(6))
def test_zone_parallel_falls_back_when_the_leader_already_holds_its_quota(seed: int) -> None:
    world = small_world(n_stores=3)
    rules = dataclasses.replace(RULES, max_stores_per_team=1)
    result = run_auction(world, _parallel_agents(), rules, random.Random(seed), strategy=ZONE_PARALLEL)
    assert {sid: s.owner for sid, s in world.stores.items()} == {1: "A", 2: "B", 3: "C"}
    by_store = {r.store_id: r for r in result.rounds}
    assert [r.store_id for r in result.rounds] == [1, 2, 3], "rounds close in descending high bid"
    assert (by_store[2].leader, by_store[2].winner, by_store[2].price) == ("A", "B", 150)
    assert by_store[2].high_bid == 200 and by_store[2].outcome == "FALLBACK"
    assert world.balance == {"A": 700, "B": 850, "C": 900}


@pytest.mark.parametrize("seed", range(6))
def test_zone_parallel_reserves_nothing_so_a_leader_can_run_out_of_cash(seed: int) -> None:
    world = small_world(n_stores=3, balance=400)
    result = run_auction(world, _parallel_agents(), RULES, random.Random(seed), strategy=ZONE_PARALLEL)
    assert {sid: s.owner for sid, s in world.stores.items()} == {1: "A", 2: "B", 3: "C"}
    assert world.balance == {"A": 100, "B": 250, "C": 300}
    assert all(v >= 0 for v in world.balance.values())
    assert {r.store_id: r.outcome for r in result.rounds}[2] == "FALLBACK"


def test_zone_parallel_round_without_an_eligible_bidder_stays_unsold() -> None:
    world = small_world(n_stores=3)
    rules = dataclasses.replace(RULES, max_stores_per_team=1)
    agents = _parallel_agents(with_rival=False)
    result = run_auction(world, agents, rules, random.Random(5), strategy=ZONE_PARALLEL)
    by_store = {r.store_id: r for r in result.rounds}
    assert world.stores[2].owner is None
    assert (by_store[2].outcome, by_store[2].winner, by_store[2].price) == ("NO_WINNER", None, 0)
    assert world.balance["A"] == 700


def test_nobody_bids_nothing_is_sold() -> None:
    world = small_world(n_stores=3)
    agents = {t: Scripted(t.lower()) for t in "ABC"}
    result = run_auction(world, agents, RULES, random.Random(6))
    assert [r.outcome for r in result.rounds] == ["NO_BIDS"] * 3
    assert result.closing_bids == [0, 0, 0]
    assert all(s.owner is None for s in world.stores.values())
    assert world.balance == dict.fromkeys("ABC", 1000)


def test_a_crashing_agent_is_counted_and_does_not_stop_the_auction() -> None:
    def boom(obs: Observation, rnd: RoundInfo, final: bool) -> int | None:
        raise RuntimeError("bug in the bot")

    def boom_actions(obs: Observation) -> Sequence[Action]:
        raise RuntimeError("bug in the bot")

    world = small_world(n_stores=2)
    agents = {"A": Scripted("a", boom, boom_actions), "B": Scripted("b", opening(50)), "C": Scripted("c")}
    result = run_auction(world, agents, RULES, random.Random(7))
    assert result.agent_errors["A"] > 0 and result.agent_errors["B"] == 0
    assert all(s.owner == "B" for s in world.stores.values())


def test_prices_can_be_set_between_rounds_and_nothing_else() -> None:
    world = small_world(n_stores=2)

    def acts(obs: Observation) -> Sequence[Action]:
        return [
            *(SetPrice(sid, 55) for sid in obs.my_store_ids),
            *(SubmitContract(1, sid, 10, 20, 5) for sid in obs.my_store_ids),
        ]

    agents = {"A": Scripted("a", opening(50), acts), "B": Scripted("b"), "C": Scripted("c")}
    run_auction(world, agents, RULES, random.Random(8))
    assert [s.price for s in world.stores.values()] == [55, 55]
    assert world.live_contracts() == [] and world.balance["A"] == 900


@pytest.mark.parametrize("reveal", [False, True])
def test_game_length_is_hidden_during_the_auction_unless_announced(reveal: bool) -> None:
    world = small_world()
    watcher = Scripted("a")
    run_auction(world, {"A": watcher, "B": Scripted("b")}, RULES, random.Random(9), reveal_game_length=reveal)
    assert watcher.observations
    for obs in watcher.observations:
        assert (obs.playing_ticks, obs.max_contract_duration) == ((20, 2) if reveal else (None, None))
        assert obs.playing_ticks_exact is reveal


def test_observation_during_the_auction_tracks_progress() -> None:
    world = small_world(n_stores=3, zones=[Zone(1, "Z1", 300, (1, 2)), Zone(2, "Z2", 200, (3,))])
    watcher = Scripted("a")
    agents = {"A": watcher, "B": Scripted("b", opening(40))}
    run_auction(world, agents, RULES, random.Random(10))
    closed = [obs.rounds_closed for obs in watcher.observations]
    assert closed == sorted(closed) and closed[0] == 0 and closed[-1] == 2
    last = watcher.observations[-1]
    assert len(last.auctioned_store_ids) == 2 and last.closing_bids == (40, 40)
    (open_round,) = last.open_rounds
    assert open_round.store_id not in last.auctioned_store_ids
    assert open_round.zone_names == tuple(z.name for z in world.zones if open_round.store_id in z.store_ids)


def test_without_map_geometry_a_stores_zones_are_revealed_only_by_its_round() -> None:
    world = small_world(n_stores=4, zones=[Zone(1, "Z1", 300, (1, 2)), Zone(2, "Z2", 200, (3, 4))])
    watcher = Scripted("a")
    run_auction(world, {"A": watcher, "B": Scripted("b")}, RULES, random.Random(11), membership_known=False)
    placed_counts = []
    for obs in watcher.observations:
        (open_round,) = obs.open_rounds
        placed = {sid for sid, s in obs.stores.items() if s.zone_ids is not None}
        assert placed == obs.auctioned_store_ids | {open_round.store_id}
        assert open_round.zone_names, "the round itself says where the store is"
        assert all(s.capacity is None for sid, s in obs.stores.items() if sid not in placed)
        for zone in obs.zones.values():
            assert set(zone.store_ids) <= placed and not zone.complete
        placed_counts.append(len(placed))
    assert placed_counts[0] == 1 and placed_counts[-1] == 4

    told = Scripted("a")
    run_auction(small_world(n_stores=4), {"A": told, "B": Scripted("b")}, RULES, random.Random(11))
    assert all(s.zone_ids is not None for obs in told.observations for s in obs.stores.values())


def test_zone_batches_cover_every_store_once_and_merge_single_store_batches() -> None:
    world = small_world(
        n_stores=5,
        zones=[Zone(1, "Z1", 100, (1,)), Zone(2, "Z2", 100, (2, 3)), Zone(3, "Z3", 100, (1, 4))],
    )
    batches = zone_batches(world, [5, 4, 3, 2, 1])
    assert sorted(sid for batch in batches for sid in batch) == [1, 2, 3, 4, 5]
    assert all(len(batch) > 1 for batch in batches)
    # Store 1 belongs to its lowest-numbered zone, whose single-store batch joins the next one.
    assert batches[0] == [2, 3, 1]


@pytest.mark.parametrize("strategy", [SEQUENTIAL, ZONE_PARALLEL])
@pytest.mark.parametrize("seed", range(4))
def test_money_and_ownership_stay_consistent_with_real_bidders(strategy: str, seed: int) -> None:
    rng = random.Random(seed)
    teams = [f"T{i}" for i in range(6)]
    game_map = generate_map(MapSpec.from_organizers(len(teams)), rng)
    zones, stores, suppliers = game_map.fresh(DEFAULT_PARAMS.initial_rating)
    rules = AuctionRules(100_000, 2, 250, 500, 2, 1, 1_000_000)
    world = World(
        DEFAULT_PARAMS,
        playing_ticks=50,
        zones=zones,
        stores=stores,
        suppliers=suppliers,
        balances=dict.fromkeys(teams, rules.starting_balance),
    )
    config = BaselineConfig.from_strategy(make_settings(profile="simulation").strategy)
    agents = {t: BaselineAgent(config) for t in teams}
    result = run_auction(world, agents, rules, rng, strategy=strategy)

    assert sorted(r.store_id for r in result.rounds) == sorted(world.stores)
    assert len({r.round_id for r in result.rounds}) == len(result.rounds)
    for team in teams:
        assert world.balance[team] == rules.starting_balance - result.paid[team] >= 0
        assert len(world.stores_of(team)) <= rules.max_stores_per_team
        assert result.agent_errors[team] == 0
    for record in result.rounds:
        assert world.stores[record.store_id].owner == record.winner
        assert (record.winner is None) == (record.outcome in ("NO_BIDS", "NO_WINNER"))
        assert record.price <= record.high_bid
    assert sum(result.paid.values()) == sum(r.price for r in result.rounds)
    assert world.tick == 0, "the auction happens before the first tick"
