"""Opponents of the "realfield" group (clones of the teams of the practice server): registration,
legality of whole games for every clone and every line-up (both auction modes, the three maps of the
practice games), the line-ups behind the ``real`` cells of apex_bench, and the rules that the
clones were fitted to (docs/apex/realfield.md)."""

from __future__ import annotations

import math
import random
from typing import Any

import pytest
from arena.apex_bench import FIELDS as BENCH_FIELDS
from arena.apex_bench import REAL, SETS, _cells, _split
from arena.duel import FIELD_PARAMS, FIELDS, FOCUS, SAVED_MAPS
from arena.fastsim import expand_roster, play_one

from sim_harness import DEFAULT_RULES, play, random_world, round_for
from spicebot.api.contract import PHASE_AUCTION
from spicebot.core.model import CancelContract, SubmitContract
from spicebot.sim.adapter import observe
from spicebot.sim.opponents import ARENA_GROUPS, GROUPS, all_opponents
from spicebot.sim.opponents import realfield as R
from spicebot.sim.opponents.base import BaseOpponent

each_class = pytest.mark.parametrize("cls", R.OPPONENTS, ids=lambda c: c.name)
LINE_UPS = ("real20", "real13", "real17", "real20b", "realg20")


def test_group_is_an_arena_group_with_unique_names() -> None:
    assert "realfield" in ARENA_GROUPS
    names = [cls.name for cls in R.OPPONENTS]
    assert len(set(names)) == len(names)
    assert tuple(all_opponents(("realfield",))) == tuple(names)
    assert not set(names) & set(all_opponents(GROUPS))
    for cls in R.OPPONENTS:
        assert cls.description and "\n" not in cls.description
        assert cls.name.startswith("real_") and cls.name == cls.name.lower() and " " not in cls.name


def test_every_seat_of_every_match_is_a_registered_clone() -> None:
    names = {cls.name for cls in R.OPPONENTS}
    assert set(R.REAL_TEAMS) == {"game7", "game12", "game13", "game17", "game20"}
    for match, seats in R.REAL_TEAMS.items():
        teams = [team for team, _ in seats]
        assert len(set(teams)) == len(teams), match
        assert {clone for _, clone in seats if clone} <= names, match


@each_class
@pytest.mark.parametrize("seed", (11, 12))
def test_whole_games_among_copies_are_legal(cls: type[BaseOpponent], seed: int) -> None:
    rng = random.Random(seed)
    teams, ticks = rng.randint(4, 6), rng.randint(40, 80)
    world = random_world(seed, teams=teams, ticks=ticks)
    agents = {team: cls(random.Random(seed * 100 + i)) for i, team in enumerate(world.balance)}
    result = play(world, agents, seed=seed)
    assert world.finished
    assert result.rejected_total == 0
    assert result.overspend == []


@each_class
def test_same_seed_same_game(cls: type[BaseOpponent]) -> None:
    def scores() -> dict[str, int]:
        world = random_world(31, teams=4, ticks=40)
        return play(world, {t: cls(random.Random(i)) for i, t in enumerate(world.balance)}, seed=31).scores

    assert scores() == scores()


# ---------------------------------------------------------------- line-ups and cells


def _play(field: str, game_map: str, auction: str, *, ticks: int = 40, seed: str = "rf") -> dict[str, Any]:
    roster = [{"kind": "spicebot", "strategy": "enhanced_v3", "label": FOCUS}, *FIELDS[field]]
    record = play_one({
        "index": 0, "series": 0, "seed": f"{seed}/{field}/{game_map}/{auction}", "map_seed": f"{seed}/{game_map}",
        "seats": expand_roster(roster),
        "params": {"map": game_map, "playingTicks": ticks, "auctionStrategy": auction, "announceLength": False,
                   **FIELD_PARAMS[field]},
    })
    assert record["error"] is None, record["error"]
    return record


@pytest.mark.parametrize("auction", ("SEQUENTIAL", "ZONE_PARALLEL"))
@pytest.mark.parametrize("game_map", SAVED_MAPS)
@pytest.mark.parametrize("field", LINE_UPS)
def test_line_ups_play_whole_games_without_an_exception_or_a_rejected_action(field: str, game_map: str,
                                                                           auction: str) -> None:
    record = _play(field, game_map, auction)
    rows = {row["team"]: row for row in record["rows"]}
    assert len(rows) == 1 + len(FIELDS[field])
    for team, row in rows.items():
        assert (row["rejected"], row["errors"]) == (0, 0), team
    # Clones are there to play: apart from the idle seats of game 17, nearly all of them get a store.
    idle = {e["label"] for e in FIELDS[field] if e.get("name") == "real_idle"}
    storeless = [t for t, row in rows.items() if row["stores"] == 0 and t not in idle]
    assert len(storeless) <= 3, storeless


def test_the_real_cells_build_from_their_names() -> None:
    assert SETS["real"] == REAL
    par = _cells("realpar")
    assert [c.replace(":par", ":seq") for c in par] == list(REAL)
    cells = _cells("real")
    assert {_split(c)[0] for c in cells} == set(LINE_UPS)
    for cell in cells:
        field, game_map, auction, scenario = _split(cell)
        assert field in FIELDS and BENCH_FIELDS[field] is FIELDS[field]
        assert game_map in SAVED_MAPS and auction == "seq" and scenario is None
        assert FIELD_PARAMS[field] == {"auctionRoundDurationSeconds": 10}
    maps = {_split(c)[0]: _split(c)[1] for c in cells}
    assert maps == {"real20": "sunday40", "real13": "practice13", "real17": "practice17", "real20b": "sunday40",
                    "realg20": "practice20"}
    # One seat less than the match had (the focus seat takes our first entry): 20, 20, 19, 20 teams; game 20
    # had no bot of ours, the focus seat is a 20th team there.
    seats = {f: sum(int(e.get("count", 1)) for e in FIELDS[f]) for f in LINE_UPS}
    assert seats == {"real20": 19, "real13": 19, "real17": 18, "real20b": 19, "realg20": 19}
    labels = [e.get("label") for f in LINE_UPS for e in FIELDS[f]]
    assert all(labels), "every seat of a real line-up carries its team's name"


# ---------------------------------------------------------------- the shop


def _owned_obs(agent_team: str = "T0", *, balance: int = 12_000, seed: int = 5):
    world = random_world(seed, teams=4, ticks=500, balance=balance)
    return world, observe(world, agent_team, auction=DEFAULT_RULES, reveal_game_length=True)


def test_little_cash_is_shared_between_both_stores_from_the_first_tick() -> None:
    _, obs = _owned_obs()
    assert len(obs.my_store_ids) == 2
    bot = R.Andrei30(random.Random(0))
    orders = [a for a in bot.actions(obs) if isinstance(a, SubmitContract)]
    assert {o.store_id for o in orders} == set(obs.my_store_ids)
    assert sum(o.cost for o in orders) <= obs.balance
    assert min(o.duration for o in orders) >= bot.start_duration


def test_no_new_order_where_an_order_of_an_earlier_tick_still_waits() -> None:
    world, obs = _owned_obs(balance=200_000)
    cheapest = min(world.suppliers.values(), key=lambda s: (s.price, s.id))
    cheapest.used = cheapest.capacity  # full: the order below stays queued
    store = obs.my_store_ids[0]
    world.submit_contract("T0", cheapest.id, store, 5, cheapest.price, 10)
    world.step()
    obs = observe(world, "T0", auction=DEFAULT_RULES, reveal_game_length=True)
    queued = [c for c in obs.contracts if not c.active]
    assert queued and queued[0].supplier_id == cheapest.id
    cheapest.used = 0  # room again: a naive bot would stack a second order there
    obs = observe(world, "T0", auction=DEFAULT_RULES, reveal_game_length=True)
    actions = R.Andrei30(random.Random(0)).actions(obs)
    assert not [a for a in actions if isinstance(a, SubmitContract) and a.supplier_id == cheapest.id]
    assert not [a for a in actions if isinstance(a, CancelContract)]  # patience: not given up after one tick


def test_diana_buys_only_at_the_cheapest_price_levels() -> None:
    world, obs = _owned_obs(balance=200_000)
    floor = min(s.price for s in world.suppliers.values())
    for sup in world.suppliers.values():
        sup.used = sup.capacity if sup.price <= floor + 1 else 0
    obs = observe(world, "T0", auction=DEFAULT_RULES, reveal_game_length=True)
    orders = [a for a in R.Diana13(random.Random(0)).actions(obs) if isinstance(a, SubmitContract)]
    assert orders == []


# ---------------------------------------------------------------- the auction rules read from the logs


def _auction_obs(rounds_closed: int = 0, *, seed: int = 7):
    """An auction seen by T0, and the best store of the map (customers at equal ratings)."""
    world = random_world(seed, teams=4, ticks=500, owned=False)
    sid = max(world.stores, key=lambda s: sum(z.population / len(z.store_ids) for z in world.zones if s in z.store_ids))
    obs = observe(world, "T0", auction=DEFAULT_RULES, phase=PHASE_AUCTION, rounds_closed=rounds_closed,
                  reveal_game_length=True)
    return world, obs, sid


def _slices() -> int:
    return round(DEFAULT_RULES.round_duration_s * 1000 / DEFAULT_RULES.poll_interval_ms)


def test_the_fixed_bidder_bids_35750_at_nine_seconds_from_round_eighteen_of_forty() -> None:
    world, obs, sid = _auction_obs()
    closed = math.ceil(17 / 40 * len(obs.stores))  # the rounds closed before round 18 of 40, scaled
    world, obs, sid = _auction_obs(rounds_closed=closed)
    bot = R.FixedBidder(random.Random(0))
    n = _slices()
    rnd = round_for(world, sid)
    for index in range(n):
        bot.auction_slice(index, n)
        bid = bot.auction_bid(obs, rnd, final=index == n - 1)
        assert bid == (35_750 if index == n - 4 else None), index
    _, early, _ = _auction_obs(rounds_closed=closed - 1)
    bot = R.FixedBidder(random.Random(0))
    bot.auction_slice(n - 4, n)
    assert bot.auction_bid(early, rnd, final=False) is None


def test_stefan_never_bids_more_than_86_percent_of_its_cash() -> None:
    world, obs, sid = _auction_obs()
    n = _slices()
    for seed in range(20):
        bot = R.Stefan13(random.Random(seed))
        bot.auction_slice(n - 1, n)
        bid = bot.auction_bid(obs, round_for(world, sid), final=True)
        assert bid is None or bid <= 0.86 * obs.balance


def test_stefan_2_of_game_20_is_silent_until_seventy_percent_of_the_rounds() -> None:
    world, obs, sid = _auction_obs()
    n = _slices()
    early_closed = math.floor(0.6 * len(obs.stores))
    late_closed = math.ceil(0.7 * len(obs.stores))
    for closed, silent in ((early_closed, True), (late_closed, False)):
        world, obs, sid = _auction_obs(rounds_closed=closed)
        bot = R.Stefan2g20(random.Random(3))
        bot.auction_slice(n - 1, n)
        bid = bot.auction_bid(obs, round_for(world, sid), final=True)
        assert (bid is None) == silent, closed


def test_a_diana_bids_on_no_top_store_before_its_start() -> None:
    world, _, sid = _auction_obs()
    n = _slices()
    for seed in range(30):
        bot = R.Diana17(random.Random(seed))
        assert bot._start == 0.0 or 0.3 <= bot._start <= 0.85
        world, obs, sid = _auction_obs(rounds_closed=0)
        bids = []
        for index in range(n):
            bot.auction_slice(index, n)
            bids.append(bot.auction_bid(obs, round_for(world, sid), final=index == n - 1))
        top_bids = [b for b in bids if b is not None and b > 0.5 * obs.balance]
        if bot._start > 0:
            assert top_bids == [], seed
        else:
            assert len(top_bids) == 1 and 0.85 * obs.balance <= top_bids[0] <= 0.93 * obs.balance, seed


def test_the_erikobot_bids_on_some_good_stores_up_to_93_percent_and_never_on_small_ones() -> None:
    world, obs, sid = _auction_obs()
    n = _slices()

    def quality(s: int) -> float:
        return sum(z.population / len(z.store_ids) for z in world.zones if s in z.store_ids)

    small = min(world.stores, key=quality)
    assert quality(small) < 0.45 * quality(sid)
    keen = 0
    for seed in range(200):
        for store, high in ((sid, 80_000), (small, 5_000)):
            bot = R.Erikobot(random.Random(seed))
            rnd = round_for(world, store, high_bid=high, leader="T1")
            bids = []
            for index in range(n):
                bot.auction_slice(index, n)
                bids.append(bot.auction_bid(obs, rnd, final=index == n - 1))
            placed = [b for b in bids if b is not None]
            assert all(b <= 0.93 * obs.balance for b in placed)
            if store == small:
                assert placed == [], seed
            else:
                keen += bool(placed)
    assert 15 < keen < 70  # two stores in five, and only where its cap is over the visible bid


def test_kappa_ladders_to_at_most_78_percent() -> None:
    world, obs, sid = _auction_obs(rounds_closed=5)
    n = _slices()
    for seed in range(20):
        bot = R.Kappa(random.Random(seed))
        bot.auction_slice(0, n)
        opening = bot.auction_bid(obs, round_for(world, sid), final=False)
        assert opening is None or opening * bot.steps <= 0.78 * obs.balance + bot.steps


def test_the_ladder_answers_late_bids_by_one_opening_bid_only() -> None:
    world, obs, sid = _auction_obs()
    n = _slices()
    bot = R.Andrei(random.Random(1))
    bot.auction_slice(0, n)
    opening = bot.auction_bid(obs, round_for(world, sid), final=False)
    assert opening is not None and opening > 0
    high = 10 * opening  # under its cap (18 opening bids)
    bot.auction_slice(n - 3, n)
    late = bot.auction_bid(obs, round_for(world, sid, high_bid=high, leader="T1"), final=False)
    assert late is None or late == high + opening
