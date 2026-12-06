"""ApiClient behaviour against a scripted transport: retries, safety of writes, limits, deadlines."""

from __future__ import annotations

import asyncio
import json
import random
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from conftest import TEST_KEY, fixture_json, make_settings, run
from spicebot.api.client import ApiClient
from spicebot.api.errors import (
    AuthError,
    CircuitOpen,
    Conflict,
    DeadlineExceeded,
    Forbidden,
    NotFound,
    RateLimited,
    Rejected,
    SchemaError,
    ServerError,
    TransportError,
    UncertainOutcome,
)
from spicebot.util.timeutil import FakeClock

SKU = ("PRODUCE", "STANDARD")
CONTRACT = {
    "supplier_id": 2,
    "store_id": 9,
    "quantity_per_tick": 150,
    "offered_price": 18,
    "duration_ticks": 4,
}


class Script:
    """Scripted server: a list of responses/exceptions/callables consumed one per request."""

    def __init__(self, *steps: Any) -> None:
        self.steps = list(steps)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if not self.steps:
            raise AssertionError(f"unexpected extra request: {request.method} {request.url}")
        step = self.steps.pop(0)
        if isinstance(step, Callable):  # type: ignore[arg-type]
            step = step(request)
        if isinstance(step, Exception):
            raise step
        return step

    @property
    def bodies(self) -> list[Any]:
        return [json.loads(r.content) if r.content else None for r in self.requests]


def ok(payload: Any = None) -> httpx.Response:
    return httpx.Response(200, json=payload) if payload is not None else httpx.Response(200)


def err(
    status: int,
    code: str | None = None,
    message: str = "nope",
    headers: dict[str, str] | None = None,
    **extra: Any,
) -> httpx.Response:
    body = {"error": message, **extra}
    if code:
        body["code"] = code
    return httpx.Response(status, json=body, headers=headers)


def client(
    script: Script, clock: FakeClock | None = None, overrides: dict[str, dict[str, Any]] | None = None
) -> ApiClient:
    return ApiClient(
        make_settings(overrides),
        transport=httpx.MockTransport(script),
        clock=clock or FakeClock(),
        rng=random.Random(0),
    )


def call(
    script: Script,
    fn: Callable[[ApiClient], Any],
    clock: FakeClock | None = None,
    overrides: dict[str, dict[str, Any]] | None = None,
) -> Any:
    async def go() -> Any:
        async with client(script, clock, overrides) as api:
            return await fn(api)

    return run(go())


# ---------------------------------------------------------------- happy paths and request shape


def test_reads_are_parsed_and_authenticated_by_header_only() -> None:
    script = Script(
        ok(fixture_json("teams_me.json")),
        ok(fixture_json("game_state.json")),
        ok(fixture_json("suppliers.json")),
        ok(fixture_json("store_own.json")),
        ok(fixture_json("leaderboard.json")),
        ok(fixture_json("game_map_no_geometry.json")),
    )

    async def go(api: ApiClient) -> tuple[Any, ...]:
        return (
            await api.get_me(),
            await api.get_state(),
            await api.get_suppliers(),
            await api.get_store(9),
            await api.get_leaderboard(),
            await api.get_map(),
        )

    me, state, suppliers, store, board, game_map = call(script, go)
    assert me.team_name == "Team Alpha" and len(state.stores) == 24 and len(suppliers) == 7
    assert store.inventory == {SKU: 72} and len(board) == 4 and game_map.store_zones is None
    assert [r.url.path for r in script.requests] == [
        "/teams/me",
        "/game/state",
        "/suppliers",
        "/stores/9",
        "/leaderboard",
        "/game/map",
    ]
    for r in script.requests:
        assert r.headers["x-api-key"] == TEST_KEY and TEST_KEY not in str(r.url) and not r.url.query


def test_writes_send_integer_json_bodies() -> None:
    script = Script(ok(), ok(), ok(), ok())

    async def go(api: ApiClient) -> None:
        await api.place_bid(7, 1234)
        await api.set_price(9, SKU, 40)
        await api.submit_contract(**CONTRACT)
        await api.cancel_contract(55)

    call(script, go)
    assert [(r.method, r.url.path) for r in script.requests] == [
        ("POST", "/auction/bid"),
        ("PUT", "/stores/9/pricing"),
        ("POST", "/contracts"),
        ("DELETE", "/contracts/55"),
    ]
    assert script.bodies == [
        {"roundId": 7, "amount": 1234},
        {"productCategory": "PRODUCE", "qualityTier": "STANDARD", "price": 40},
        {"supplierId": 2, "storeId": 9, "quantityPerTick": 150, "offeredPrice": 18, "durationTicks": 4},
        None,
    ]


@pytest.mark.parametrize(
    "bad",
    [
        lambda api: api.place_bid(7, 12.0),  # the server rejects decimals
        lambda api: api.place_bid(7, True),
        lambda api: api.place_bid(7, 0),
        lambda api: api.place_bid("7", 5),
        lambda api: api.set_price(9, SKU, 0),
        lambda api: api.set_price(9, SKU, 1_000_001),
        lambda api: api.submit_contract(**{**CONTRACT, "quantity_per_tick": 0}),
        lambda api: api.submit_contract(**{**CONTRACT, "offered_price": 1.5}),
        lambda api: api.cancel_contract(-1),
    ],
)
def test_invalid_arguments_never_reach_the_network(bad: Callable[[ApiClient], Any]) -> None:
    script = Script()
    with pytest.raises(ValueError):
        call(script, bad)
    assert script.requests == []


def test_unexpected_payload_shape_is_a_schema_error() -> None:
    with pytest.raises(SchemaError):
        call(Script(ok({"not": "a list"})), lambda api: api.get_suppliers())


# ---------------------------------------------------------------- retries for reads


def test_read_retries_5xx_and_transport_errors_with_backoff() -> None:
    script = Script(httpx.Response(503), httpx.ReadTimeout("slow"), ok(fixture_json("teams_me.json")))
    clock = FakeClock()
    me = call(script, lambda api: api.get_me(), clock)
    assert me.team_name == "Team Alpha" and len(script.requests) == 3
    assert len(clock.slept) == 2 and 0.05 <= clock.slept[0] <= 0.1 and 0.1 <= clock.slept[1] <= 0.2


def test_read_gives_up_after_configured_attempts() -> None:
    script = Script(*[httpx.Response(500) for _ in range(4)])
    with pytest.raises(ServerError) as e:
        call(script, lambda api: api.get_state())
    assert e.value.status == 500 and len(script.requests) == 4


def test_read_honours_retry_after_and_slows_down() -> None:
    limited = err(429, "REQUEST_LIMIT", headers={"Retry-After": "1", "X-Limit-Budget": "requests"})
    script = Script(limited, ok(fixture_json("teams_me.json")))
    clock = FakeClock()

    async def go(api: ApiClient) -> dict[str, Any]:
        await api.get_me()
        return api.stats()

    stats = call(script, go, clock)
    assert clock.slept[0] == 1.0
    assert (
        stats["requests_budget"]["throttled_count"] == 1
        and stats["requests_budget"]["rate"] < stats["requests_budget"]["nominal_rate"]
    )
    assert stats["counts"]["http_429"] == 1 and stats["counts"]["retries"] == 1


@pytest.mark.parametrize(
    ("status", "exc"), [(401, AuthError), (403, Forbidden), (404, NotFound), (400, Rejected), (409, Conflict)]
)
def test_client_errors_are_not_retried(status: int, exc: type[Exception]) -> None:
    script = Script(err(status, "SOME_CODE", "explained"))
    with pytest.raises(exc) as e:
        call(script, lambda api: api.get_store(999))
    assert len(script.requests) == 1 and e.value.code == "SOME_CODE" and "explained" in str(e.value)  # type: ignore[attr-defined]


def test_field_validation_errors_are_readable() -> None:
    script = Script(httpx.Response(400, json={"errors": {"amount": "bid amount must be at least 1"}}))
    with pytest.raises(Rejected, match="bid amount must be at least 1"):
        call(script, lambda api: api.place_bid(1, 5))


# ---------------------------------------------------------------- money-changing writes


def test_contract_with_no_response_is_uncertain_and_never_resent() -> None:
    script = Script(httpx.ReadTimeout("no answer"))
    with pytest.raises(UncertainOutcome) as e:
        call(script, lambda api: api.submit_contract(**CONTRACT))
    assert len(script.requests) == 1 and e.value.executed is None


@pytest.mark.parametrize(
    "exc", [httpx.RemoteProtocolError("reset"), httpx.ReadError("eof"), httpx.WriteError("pipe")]
)
def test_contract_connection_loss_mid_request_is_uncertain(exc: Exception) -> None:
    script = Script(exc)
    with pytest.raises(UncertainOutcome):
        call(script, lambda api: api.submit_contract(**CONTRACT))
    assert len(script.requests) == 1


def test_contract_5xx_is_uncertain() -> None:
    script = Script(httpx.Response(502, text="bad gateway"))
    with pytest.raises(UncertainOutcome) as e:
        call(script, lambda api: api.submit_contract(**CONTRACT))
    assert e.value.status == 502 and len(script.requests) == 1


def test_contract_is_resent_only_when_it_provably_never_arrived() -> None:
    script = Script(httpx.ConnectError("refused"), httpx.ConnectTimeout("syn"), ok())
    res = call(script, lambda api: api.submit_contract(**CONTRACT))
    assert res.attempts == 3 and len(script.requests) == 3


def test_contract_rate_limit_is_an_explicit_no_so_it_is_retried() -> None:
    script = Script(
        err(429, "REQUEST_LIMIT", headers={"Retry-After": "1", "X-Limit-Budget": "mutations"}), ok()
    )
    clock = FakeClock()

    async def go(api: ApiClient) -> dict[str, Any]:
        await api.submit_contract(**CONTRACT)
        return api.stats()

    stats = call(script, go, clock)
    assert len(script.requests) == 2 and stats["mutations_budget"]["throttled_count"] == 1


def test_contract_quota_is_not_retried() -> None:
    script = Script(err(429, "CONTRACT_LIMIT", headers={"Retry-After": "1"}))
    with pytest.raises(RateLimited) as e:
        call(script, lambda api: api.submit_contract(**CONTRACT))
    assert e.value.code == "CONTRACT_LIMIT" and len(script.requests) == 1


def test_contract_rule_rejection_carries_the_server_message() -> None:
    script = Script(
        httpx.Response(400, json={"error": "Contract duration must not exceed the limit of 4 ticks"})
    )
    with pytest.raises(Rejected, match="limit of 4 ticks") as e:
        call(script, lambda api: api.submit_contract(**{**CONTRACT, "duration_ticks": 9999}))
    assert e.value.executed is False


def test_idempotent_writes_are_retried() -> None:
    script = Script(httpx.ReadTimeout("slow"), ok(), httpx.RemoteProtocolError("reset"), ok())

    async def go(api: ApiClient) -> None:
        await api.set_price(9, SKU, 40)
        await api.cancel_contract(55)

    call(script, go)
    assert [r.method for r in script.requests] == ["PUT", "PUT", "DELETE", "DELETE"]


# ---------------------------------------------------------------- bids


def test_bid_is_a_single_attempt() -> None:
    script = Script(httpx.ReadTimeout("slow"))
    with pytest.raises(TransportError) as e:
        call(script, lambda api: api.place_bid(1, 100))
    assert e.value.sent is None and len(script.requests) == 1


def test_bid_cooldown_from_server_hint() -> None:
    limited = err(
        429,
        "BID_RATE_LIMITED",
        "Wait before bidding again",
        headers={"Retry-After": "1", "X-Limit-Budget": "auction_bid"},
        retryAfterMs=483,
    )
    script = Script(limited)
    clock = FakeClock()

    async def go(api: ApiClient) -> tuple[float, float]:
        with pytest.raises(RateLimited) as e:
            await api.place_bid(1, 100)
        return e.value.retry_after_s, api.bid_cooldown_remaining_s()

    retry_after, remaining = call(script, go, clock)
    assert retry_after == 0.483  # the body is precise; the header only says "1"
    assert abs(remaining - 0.483) < 1e-9 and len(script.requests) == 1 and clock.slept == []


def test_bid_cooldown_starts_on_admitted_attempts_only() -> None:
    script = Script(ok(), err(400, "BID_TOO_LOW"), err(409, "WRONG_PHASE"), err(409, "ALREADY_LEADING"))
    clock = FakeClock()

    async def go(api: ApiClient) -> list[float]:
        api.set_bid_cooldown_ms(500)
        out = []
        await api.place_bid(1, 100)
        out.append(api.bid_cooldown_remaining_s())
        clock.advance(1)
        with pytest.raises(Rejected):
            await api.place_bid(1, 50)
        out.append(api.bid_cooldown_remaining_s())  # rejected attempts consume the cooldown too (E2)
        clock.advance(1)
        with pytest.raises(Conflict):
            await api.place_bid(1, 60)
        out.append(api.bid_cooldown_remaining_s())  # WRONG_PHASE is decided before the cooldown check
        with pytest.raises(Conflict):
            await api.place_bid(1, 70)
        out.append(api.bid_cooldown_remaining_s())
        return out

    assert call(script, go, clock) == [0.5, 0.5, 0.0, 0.5]


# ---------------------------------------------------------------- deadlines, breaker, limits, dedup


def test_expired_deadline_sends_nothing() -> None:
    script = Script()
    clock = FakeClock()
    with pytest.raises(DeadlineExceeded):
        call(script, lambda api: api.place_bid(1, 100, deadline=clock.monotonic() - 0.001), clock)
    assert script.requests == []


def test_retry_that_would_overrun_the_deadline_reports_the_real_error() -> None:
    script = Script(httpx.Response(503))
    clock = FakeClock()
    with pytest.raises(ServerError):
        call(script, lambda api: api.get_state(deadline=clock.monotonic() + 0.01), clock)
    assert len(script.requests) == 1 and clock.slept == []


def test_deadline_caps_the_request_timeout() -> None:
    seen: list[dict[str, float]] = []

    def capture(request: httpx.Request) -> httpx.Response:
        seen.append(dict(request.extensions["timeout"]))
        return ok(fixture_json("teams_me.json"))

    clock = FakeClock()
    call(Script(capture), lambda api: api.get_me(deadline=clock.monotonic() + 0.25), clock)
    assert seen[0]["read"] == 0.25 and seen[0]["connect"] == 0.25


def test_local_rate_limit_spaces_requests() -> None:
    script = Script(*[ok(fixture_json("teams_me.json")) for _ in range(5)])
    clock = FakeClock()
    overrides = {"rate_limit": {"requests_per_s": 2.0, "requests_burst": 2.0}}

    async def go(api: ApiClient) -> None:
        for _ in range(5):
            await api.get_me()

    call(script, go, clock, overrides)
    assert len(clock.slept) == 3 and all(abs(s - 0.5) < 1e-6 for s in clock.slept)


def test_rate_limit_wait_beyond_deadline_is_refused() -> None:
    script = Script(ok(fixture_json("teams_me.json")))
    clock = FakeClock()
    overrides = {"rate_limit": {"requests_per_s": 1.0, "requests_burst": 1.0}}

    async def go(api: ApiClient) -> None:
        await api.get_me()
        await api.get_me(deadline=clock.monotonic() + 0.2)

    with pytest.raises(DeadlineExceeded, match="rate-limit wait"):
        call(script, go, clock, overrides)
    assert len(script.requests) == 1


def test_circuit_breaker_fails_fast_then_probes() -> None:
    overrides = {"breaker": {"failure_threshold": 2, "open_s": 5.0}, "retry": {"read_attempts": 1}}
    script = Script(httpx.ConnectError("down"), httpx.ConnectError("down"), ok(fixture_json("teams_me.json")))
    clock = FakeClock()

    async def go(api: ApiClient) -> str:
        for _ in range(2):
            with pytest.raises(TransportError):
                await api.get_me()
        with pytest.raises(CircuitOpen) as e:
            await api.get_me()
        assert 0 < e.value.retry_in_s <= 5.0 and len(script.requests) == 2  # nothing sent while open
        clock.advance(5.0)
        me = await api.get_me()  # the probe succeeds and closes the circuit
        assert api.stats()["breaker"] == {"state": "closed", "opened_count": 1}
        return me.team_name

    assert call(script, go, clock, overrides) == "Team Alpha"


# ---------------------------------------------------------------- the bids' own connection

BID_CONNECTION = {"auction": {"bid_connection": True}}


def test_bids_share_the_pool_unless_the_setting_gives_them_a_connection_of_their_own() -> None:
    script = Script(ok())

    async def go(api: ApiClient) -> None:
        assert api._bid_http is None
        await api.warm_bid_connection()  # nothing to warm: nothing is sent
        assert script.requests == []
        await api.place_bid(1, 100)

    call(script, go)
    assert [(r.method, r.url.path) for r in script.requests] == [("POST", "/auction/bid")]


def test_with_a_connection_of_their_own_bids_and_the_warming_read_never_use_the_common_pool() -> None:
    script = Script(ok(fixture_json("teams_me.json")), ok(), ok(fixture_json("teams_me.json")))

    async def go(api: ApiClient) -> None:
        assert api._bid_http is not None and api._bid_http is not api._http
        common, used = api._http.request, []

        async def watched(*args: Any, **kwargs: Any) -> httpx.Response:
            used.append(args)
            return await common(*args, **kwargs)

        api._http.request = watched  # type: ignore[method-assign]
        await api.warm_bid_connection()
        await api.place_bid(1, 100)
        assert used == [], "neither went through the common pool"
        await api.get_me()
        assert len(used) == 1, "every other request still does"

    call(script, go, overrides=BID_CONNECTION)
    assert [(r.method, r.url.path) for r in script.requests] == [
        ("GET", "/teams/me"),
        ("POST", "/auction/bid"),
        ("GET", "/teams/me"),
    ]
    assert all(r.headers["x-api-key"] == TEST_KEY for r in script.requests)


def test_the_warming_read_is_not_shared_with_a_read_of_the_same_path_on_the_common_pool() -> None:
    script = Script(ok(fixture_json("teams_me.json")), ok(fixture_json("teams_me.json")))

    async def go(api: ApiClient) -> None:
        await asyncio.gather(api.get_me(), api.warm_bid_connection())

    call(script, go, overrides=BID_CONNECTION)
    assert len(script.requests) == 2, "two requests: one would have left the bids' connection cold"


def test_a_bid_with_its_own_connection_goes_out_while_the_breaker_is_open() -> None:
    overrides = {"breaker": {"failure_threshold": 2, "open_s": 5.0}, "retry": {"read_attempts": 1}, **BID_CONNECTION}
    script = Script(httpx.ConnectError("down"), httpx.ConnectError("down"), ok())

    async def go(api: ApiClient) -> int:
        for _ in range(2):
            with pytest.raises(TransportError):
                await api.get_me()
        with pytest.raises(CircuitOpen):
            await api.get_me()  # every other request still waits for the probe
        return (await api.place_bid(1, 100)).status

    assert call(script, go, overrides=overrides) == 200


def test_without_it_an_open_breaker_holds_the_bid_back_as_before() -> None:
    overrides = {"breaker": {"failure_threshold": 2, "open_s": 5.0}, "retry": {"read_attempts": 1}}
    script = Script(httpx.ConnectError("down"), httpx.ConnectError("down"))

    async def go(api: ApiClient) -> None:
        for _ in range(2):
            with pytest.raises(TransportError):
                await api.get_me()
        with pytest.raises(CircuitOpen):
            await api.place_bid(1, 100)

    call(script, go, overrides=overrides)
    assert len(script.requests) == 2


def test_game_rule_rejections_do_not_trip_the_breaker() -> None:
    overrides = {"breaker": {"failure_threshold": 2, "open_s": 5.0}}
    script = Script(*[err(409, "WRONG_PHASE") for _ in range(5)])

    async def go(api: ApiClient) -> str:
        for _ in range(5):
            with pytest.raises(Conflict):
                await api.place_bid(1, 100)
        return api.stats()["breaker"]["state"]

    assert call(script, go, None, overrides) == "closed"


def test_concurrent_identical_reads_share_one_request() -> None:
    gate = asyncio.Event()

    async def slow(request: httpx.Request) -> httpx.Response:
        await gate.wait()
        return ok(fixture_json("game_state.json"))

    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return await slow(request)

    async def go() -> tuple[int, int]:
        api = ApiClient(make_settings(), transport=httpx.MockTransport(handler), clock=FakeClock())
        tasks = [asyncio.ensure_future(api.get_state()) for _ in range(5)]
        await asyncio.sleep(0)
        gate.set()
        results = await asyncio.gather(*tasks)
        await api.aclose()
        return len({id(r) for r in results}), api.stats()["counts"].get("deduplicated", 0)

    _, deduplicated = run(go())
    assert len(requests) == 1 and deduplicated == 4


def test_latency_and_clock_samples_are_collected() -> None:
    headers = {"Date": "Fri, 04 Dec 2026 09:16:11 GMT"}
    script = Script(
        *[httpx.Response(200, json=fixture_json("teams_me.json"), headers=headers) for _ in range(3)]
    )

    async def go(api: ApiClient) -> dict[str, Any]:
        for _ in range(3):
            await api.get_me()
        return api.stats()

    stats = call(script, go)
    assert stats["latency"]["GET /teams/me"]["count"] == 3
    assert (
        stats["clock_offset_ms"]["samples"] == 6
        and stats["clock_offset_ms"]["low"] <= stats["clock_offset_ms"]["high"]
    )


def test_observer_sees_writes_but_not_reads_and_no_secrets() -> None:
    seen: list[dict[str, Any]] = []
    script = Script(ok(fixture_json("teams_me.json")), ok(), err(409, "WRONG_PHASE"))

    async def go() -> None:
        api = ApiClient(
            make_settings(), transport=httpx.MockTransport(script), clock=FakeClock(), observer=seen.append
        )
        await api.get_me()
        await api.set_price(9, SKU, 40)
        with pytest.raises(Conflict):
            await api.submit_contract(**CONTRACT)
        await api.aclose()

    run(go())
    assert [(s["route"], s["status"], s["code"]) for s in seen] == [
        ("PUT /stores/{id}/pricing", 200, None),
        ("POST /contracts", 409, "WRONG_PHASE"),
    ]
    assert TEST_KEY not in json.dumps(seen)
