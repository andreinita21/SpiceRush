"""Replay a trace recorded from the organizers' real server through our rules engine.

``tests/fixtures/e2_server_trace.json`` holds what experiment E2 sent to the server (prices,
contracts, cancellations, by tick) and what the server reported after every tick (ratings,
shelf stock, score/balance/revenue per team). If our port of the rules drifts from the server
in any way that this scenario exercises, this test fails.

The scenario covers: tick-1 stock-outs and the closed-shop price, an unpriced store, a store
serving two zones with scarce stock, a one-owned-store zone, supplier queue priority and a
contract that never activates, 1- and 2-tick contracts, overflow, cancellations of queued and
active contracts, expiry, and contracts still alive when the game ends.
"""

from __future__ import annotations

from typing import Any

import pytest

from conftest import fixture_json, make_settings
from spicebot.rules.engine import Store, Supplier, World, Zone
from spicebot.rules.formulas import GameParams


def params_from_shipped_priors() -> GameParams:
    """The recording server ran with its defaults, which are exactly our configured priors."""
    pr = make_settings(profile="simulation").priors
    return GameParams(
        demand_per_customer=pr.demand_per_customer,  # type: ignore[arg-type]
        demand_elasticity_k=pr.demand_elasticity_k,  # type: ignore[arg-type]
        fulfillment_target=pr.fulfillment_target,  # type: ignore[arg-type]
        fulfillment_reward_scale=pr.fulfillment_reward_scale,  # type: ignore[arg-type]
        stockout_penalty_scale=pr.stockout_penalty_scale,  # type: ignore[arg-type]
        rating_delta_scale=pr.rating_delta_scale,  # type: ignore[arg-type]
        initial_rating=pr.initial_rating,  # type: ignore[arg-type]
        min_rating=pr.min_rating,  # type: ignore[arg-type]
        max_rating=pr.max_rating,  # type: ignore[arg-type]
        contract_cancel_penalty_percent=pr.contract_cancel_penalty_percent,  # type: ignore[arg-type]
        max_contract_duration_fraction=pr.max_contract_duration_fraction,  # type: ignore[arg-type]
    )


@pytest.fixture(scope="module")
def trace() -> dict[str, Any]:
    return fixture_json("e2_server_trace.json")


def build_world(trace: dict[str, Any]) -> World:
    setup = trace["setup"]
    params = params_from_shipped_priors()
    return World(
        params,
        playing_ticks=setup["playing_ticks"],
        zones=[Zone(z["id"], z["name"], z["population"], tuple(z["stores"])) for z in setup["zones"]],
        stores=[
            Store(s["id"], s["name"], s["capacity"], s["owner"], params.initial_rating)
            for s in setup["stores"]
        ],
        suppliers=[Supplier(s["id"], s["name"], s["price"], s["capacity"]) for s in setup["suppliers"]],
        balances=setup["balances"],
    )


def test_engine_reproduces_the_recorded_server_game(trace: dict[str, Any]) -> None:
    world = build_world(trace)
    by_tick: dict[int, list[dict[str, Any]]] = {}
    for action in trace["actions"]:
        by_tick.setdefault(action["after_tick"], []).append(action)
    contract_ids: dict[int, int] = {}
    owners = {s["id"]: s["owner"] for s in trace["setup"]["stores"]}
    checked = 0

    for row in trace["ticks"]:
        for a in by_tick.get(world.tick, []):
            if a["type"] == "price":
                world.set_price(a["team"], a["store"], a["price"])
            elif a["type"] == "contract":
                c = world.submit_contract(
                    a["team"], a["supplier"], a["store"], a["qty"], a["price"], a["duration"]
                )
                contract_ids[a["ref"]] = c.id
            else:
                assert world.cancel_contract(a["team"], contract_ids[a["ref"]]) == a["refund"], (
                    f"refund differs at tick {world.tick}"
                )
        report = world.step()
        tick = row["tick"]
        assert report.tick == tick
        for sid, rating in row["ratings"].items():
            assert world.stores[int(sid)].rating == pytest.approx(rating, abs=1e-9), (
                f"rating of store {sid} at tick {tick}"
            )
        for sid, stock in row["stock"].items():
            if owners[int(sid)] is not None:
                assert (world.stores[int(sid)].stock or 0) == stock, f"stock of store {sid} at tick {tick}"
        for team, (score, balance, revenue) in row["leaderboard"].items():
            if team not in world.balance:
                # Teams on the roster that the script did not drive: they never traded.
                assert revenue == 0 and score == balance
                continue
            assert world.balance[team] == balance, f"balance of {team} at tick {tick}"
            assert world.revenue[team] == revenue, f"revenue of {team} at tick {tick}"
            assert world.score(team) == score, f"score of {team} at tick {tick}"
        checked += 1

    assert checked == trace["setup"]["playing_ticks"] == 40
    assert trace["ticks"][-1]["phase"] == "FINISHED" and world.finished


def test_trace_actually_exercises_the_interesting_cases(trace: dict[str, Any]) -> None:
    """Guard against the golden test silently becoming trivial if the fixture is replaced."""
    world = build_world(trace)
    by_tick: dict[int, list[dict[str, Any]]] = {}
    for action in trace["actions"]:
        by_tick.setdefault(action["after_tick"], []).append(action)
    refs: dict[int, int] = {}
    wasted = expired_queued = multi_zone_short = price_signal = cancelled = 0
    for _ in trace["ticks"]:
        for a in by_tick.get(world.tick, []):
            if a["type"] == "price":
                world.set_price(a["team"], a["store"], a["price"])
            elif a["type"] == "contract":
                refs[a["ref"]] = world.submit_contract(
                    a["team"], a["supplier"], a["store"], a["qty"], a["price"], a["duration"]
                ).id
            else:
                world.cancel_contract(a["team"], refs[a["ref"]])
                cancelled += 1
        report = world.step()
        for st in report.stores.values():
            wasted += st.wasted
            price_signal += st.price_delta != 0.0
            multi_zone_short += len(st.pools) > 1 and 0 < st.sold < st.willing
        expired_queued += sum(1 for cid in report.expired if world.contracts[cid].start_tick is None)
    assert (
        wasted > 0 and expired_queued >= 1 and multi_zone_short >= 1 and price_signal > 0 and cancelled == 3
    )
    assert any(c.live for c in world.contracts.values())  # contracts alive at the end are part of the score
    assert len({s.owner for s in world.stores.values() if s.owner}) == 5
