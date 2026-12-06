"""Robust REST client for the game server.

Responsibilities:
  * one pooled HTTP client, authenticated by header, with per-phase timeouts;
  * client-side rate limiting far below the server budgets, adapting when the server says 429;
  * retries with exponential backoff and jitter, differentiated by how safe a retry is;
  * a circuit breaker so a dead server costs milliseconds, not timeouts;
  * deadline-aware execution: a call that cannot finish in time is not sent at all;
  * request de-duplication for concurrent identical reads;
  * latency statistics per route and clock-offset samples from ``Date`` headers.

Retry policy by request kind (see docs/API_ANALYSIS.md, section 6):

    READ              retried on transport errors, 5xx and 429
    IDEMPOTENT_WRITE  PUT price / DELETE contract: retried like reads
    UNSAFE_WRITE      POST /contracts: retried only when the server certainly did not execute it
                      (connection never established, or an explicit 429). Anything ambiguous
                      raises UncertainOutcome and the caller must reconcile against the server.
    BID               one attempt; timing is the caller's decision
"""

from __future__ import annotations

import asyncio
import email.utils
import json as jsonlib
import logging
import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Any

import httpx

from spicebot.api import contract as c
from spicebot.api.errors import (
    ApiError,
    AuthError,
    CircuitOpen,
    Conflict,
    DeadlineExceeded,
    Forbidden,
    NotFound,
    PayloadTooLarge,
    RateLimited,
    Rejected,
    SchemaError,
    ServerError,
    TransportError,
    UncertainOutcome,
)
from spicebot.api.models import (
    GameStateSnapshot,
    LeaderboardEntry,
    MapData,
    StoreDetail,
    SupplierInfo,
    TeamInfo,
)
from spicebot.config import Settings
from spicebot.logging_setup import event
from spicebot.util.clocksync import ClockSync
from spicebot.util.ratelimit import AdaptiveTokenBucket, Cooldown
from spicebot.util.resilience import CircuitBreaker, LatencyStats, backoff_delay
from spicebot.util.timeutil import SYSTEM_CLOCK, Clock

log = logging.getLogger("spicebot.api")


#: The light read that opens or checks the bids' own connection (its latency is kept apart).
ROUTE_BID_WARM = "GET /teams/me (bid connection)"


class RequestKind(Enum):
    READ = "read"
    IDEMPOTENT_WRITE = "idempotent_write"
    UNSAFE_WRITE = "unsafe_write"
    BID = "bid"


@dataclass(frozen=True, slots=True)
class CallResult:
    status: int
    body: Any
    headers: Mapping[str, str]
    elapsed_ms: float
    attempts: int


#: Bid rejections decided before the server's cooldown check; they do not start a cooldown.
_NO_COOLDOWN_CODES = frozenset({c.CODE_WRONG_PHASE, c.CODE_NOT_PARTICIPANT, c.CODE_GAME_RESET})

CallObserver = Callable[[dict[str, Any]], None]


def _require_int(name: str, value: Any, *, lo: int | None = None, hi: int | None = None) -> int:
    """The server rejects decimals, strings and booleans; catch programming errors before sending."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an int, got {type(value).__name__}")
    if lo is not None and value < lo:
        raise ValueError(f"{name} must be >= {lo}, got {value}")
    if hi is not None and value > hi:
        raise ValueError(f"{name} must be <= {hi}, got {value}")
    return value


class ApiClient:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Clock = SYSTEM_CLOCK,
        rng: random.Random | None = None,
        observer: CallObserver | None = None,
    ) -> None:
        if not settings.server.base_url or not settings.server.api_key:
            raise ValueError("ApiClient needs server.base_url and server.api_key")
        self._settings = settings
        self._clock = clock
        self._rng = rng or random.Random()
        self._observer = observer
        h = settings.http
        self._timeout = httpx.Timeout(
            connect=h.connect_timeout_s, read=h.read_timeout_s, write=h.write_timeout_s, pool=h.pool_timeout_s
        )
        self._http = self._new_http(transport)
        #: A pool of its own for bids, so that no other request can hold or lose the connection a
        #: decisive bid is about to use (``auction.bid_connection``).
        self._bid_http = self._new_http(transport) if settings.auction.bid_connection else None
        rl = settings.rate_limit
        common = {
            "decrease_factor": rl.decrease_factor,
            "min_rate_fraction": rl.min_rate_fraction,
            "recovery_s": rl.recovery_s,
        }
        self._requests = AdaptiveTokenBucket(rl.requests_per_s, rl.requests_burst, clock, **common)
        self._mutations = AdaptiveTokenBucket(rl.mutations_per_s, rl.mutations_burst, clock, **common)
        self._breaker = CircuitBreaker(settings.breaker.failure_threshold, settings.breaker.open_s, clock)
        self._bid_cooldown = Cooldown(clock)
        self._bid_cooldown_s: float | None = None
        self._latency: dict[str, LatencyStats] = {}
        self._counts: dict[str, int] = {}
        self._inflight: dict[str, asyncio.Future[CallResult]] = {}
        self.clock_sync = ClockSync()

    def _new_http(self, transport: httpx.AsyncBaseTransport | None) -> httpx.AsyncClient:
        h = self._settings.http
        return httpx.AsyncClient(
            base_url=self._settings.server.base_url,
            headers={c.HEADER_API_KEY: self._settings.server.api_key, "Accept": "application/json"},
            timeout=self._timeout,
            limits=httpx.Limits(
                max_connections=h.max_connections,
                max_keepalive_connections=h.max_keepalive_connections,
                keepalive_expiry=h.keepalive_expiry_s,
            ),
            verify=self._settings.server.verify_tls,
            transport=transport,
            follow_redirects=False,
        )

    async def aclose(self) -> None:
        await self._http.aclose()
        if self._bid_http is not None:
            await self._bid_http.aclose()

    async def __aenter__(self) -> ApiClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    # ------------------------------------------------------------------ typed endpoints: reads

    async def get_me(self, *, deadline: float | None = None) -> TeamInfo:
        """Team name and balance. Also marks the team as identified (needed to avoid DNS)."""
        return TeamInfo.from_json((await self._get(c.PATH_ME, "GET /teams/me", deadline)).body)

    async def get_state(self, *, deadline: float | None = None) -> GameStateSnapshot:
        return GameStateSnapshot.from_json((await self._get(c.PATH_STATE, c.ROUTE_STATE, deadline)).body)

    async def get_store(self, store_id: int, *, deadline: float | None = None) -> StoreDetail:
        _require_int("store_id", store_id, lo=1)
        return StoreDetail.from_json(
            (await self._get(c.path_store(store_id), "GET /stores/{id}", deadline)).body
        )

    async def get_suppliers(self, *, deadline: float | None = None) -> tuple[SupplierInfo, ...]:
        body = (await self._get(c.PATH_SUPPLIERS, "GET /suppliers", deadline)).body
        if not isinstance(body, list):
            raise SchemaError("suppliers", "expected an array")
        return tuple(SupplierInfo.from_json(s) for s in body)

    async def get_leaderboard(self, *, deadline: float | None = None) -> tuple[LeaderboardEntry, ...]:
        body = (await self._get(c.PATH_LEADERBOARD, "GET /leaderboard", deadline)).body
        if not isinstance(body, list):
            raise SchemaError("leaderboard", "expected an array")
        return tuple(LeaderboardEntry.from_json(e) for e in body)

    async def get_map(self, *, deadline: float | None = None) -> MapData:
        return MapData.from_json((await self._get(c.PATH_MAP, "GET /game/map", deadline)).body)

    # ------------------------------------------------------------------ typed endpoints: writes

    async def set_display_name(self, display_name: str, *, deadline: float | None = None) -> TeamInfo:
        res = await self._execute(
            "PUT",
            c.PATH_ME,
            route="PUT /teams/me",
            kind=RequestKind.IDEMPOTENT_WRITE,
            json_body={"displayName": display_name},
            deadline=deadline,
        )
        return TeamInfo.from_json(res.body)

    async def warm_bid_connection(self, *, deadline: float | None = None) -> None:
        """Open, or check, the connection bids go out on, with a light read. Nothing when bids
        share the pool (``auction.bid_connection`` off). Not through :meth:`_get`: that would
        share the request of a concurrent ``get_me``, which is on the other pool."""
        if self._bid_http is None:
            return
        await self._execute(
            "GET",
            c.PATH_ME,
            route=ROUTE_BID_WARM,
            kind=RequestKind.READ,
            deadline=deadline,
            http=self._bid_http,
        )

    async def place_bid(self, round_id: int, amount: int, *, deadline: float | None = None) -> CallResult:
        """Single bid attempt. Raises Rejected/Conflict/RateLimited with the server's code on refusal."""
        body = {
            "roundId": _require_int("round_id", round_id, lo=1),
            "amount": _require_int("amount", amount, lo=1),
        }
        try:
            res = await self._execute(
                "POST",
                c.PATH_BID,
                route=c.ROUTE_BID,
                kind=RequestKind.BID,
                json_body=body,
                deadline=deadline,
                http=self._bid_http,
            )
        except RateLimited as e:
            if e.budget == c.BUDGET_AUCTION_BID or e.code == c.CODE_BID_RATE_LIMITED:
                self._bid_cooldown.push(e.retry_after_s)
            raise
        except (Rejected, Conflict) as e:
            if e.code not in _NO_COOLDOWN_CODES:
                self._mark_bid_admitted()
            raise
        except (TransportError, ServerError):
            self._mark_bid_admitted()  # it may have been admitted: assume the cooldown is running
            raise
        self._mark_bid_admitted()
        return res

    async def set_price(
        self, store_id: int, sku: tuple[str, str], price: int, *, deadline: float | None = None
    ) -> CallResult:
        body = {
            "productCategory": sku[0],
            "qualityTier": sku[1],
            "price": _require_int("price", price, lo=c.MIN_RETAIL_PRICE, hi=c.MAX_RETAIL_PRICE),
        }
        return await self._execute(
            "PUT",
            c.path_pricing(_require_int("store_id", store_id, lo=1)),
            route="PUT /stores/{id}/pricing",
            kind=RequestKind.IDEMPOTENT_WRITE,
            json_body=body,
            deadline=deadline,
        )

    async def submit_contract(
        self,
        *,
        supplier_id: int,
        store_id: int,
        quantity_per_tick: int,
        offered_price: int,
        duration_ticks: int,
        deadline: float | None = None,
    ) -> CallResult:
        """Sign a prepaid contract. The server returns no contract id; it arrives in the next
        ``contracts`` event. On :class:`UncertainOutcome` do not resend: compare the balance
        (``get_me``) and the next ``contracts`` event first."""
        body = {
            "supplierId": _require_int("supplier_id", supplier_id, lo=1),
            "storeId": _require_int("store_id", store_id, lo=1),
            "quantityPerTick": _require_int("quantity_per_tick", quantity_per_tick, lo=1),
            "offeredPrice": _require_int("offered_price", offered_price, lo=1, hi=c.MAX_OFFERED_PRICE),
            "durationTicks": _require_int("duration_ticks", duration_ticks, lo=c.MIN_CONTRACT_DURATION),
        }
        return await self._execute(
            "POST",
            c.PATH_CONTRACTS,
            route="POST /contracts",
            kind=RequestKind.UNSAFE_WRITE,
            json_body=body,
            deadline=deadline,
        )

    async def cancel_contract(self, contract_id: int, *, deadline: float | None = None) -> CallResult:
        """Cancel one of our contracts. A repeat call answers 409 "already CANCELLED", so retrying is safe."""
        return await self._execute(
            "DELETE",
            c.path_contract(_require_int("contract_id", contract_id, lo=1)),
            route="DELETE /contracts/{id}",
            kind=RequestKind.IDEMPOTENT_WRITE,
            deadline=deadline,
        )

    def note_server_reachable(self) -> None:
        """Another connection (the event stream) has just reached the server: the failures that
        opened the circuit breaker are over, so requests need not wait for its probe."""
        self._breaker.record_success()

    # ------------------------------------------------------------------ bid cooldown

    def set_bid_cooldown_ms(self, cooldown_ms: int | None) -> None:
        """Tell the client the server's per-team bid cooldown (auctionSettings.bidCooldownMs)."""
        self._bid_cooldown_s = None if cooldown_ms is None else max(0.0, cooldown_ms / 1000.0)

    def bid_cooldown_remaining_s(self) -> float:
        return self._bid_cooldown.remaining()

    def _mark_bid_admitted(self) -> None:
        if self._bid_cooldown_s is not None:
            self._bid_cooldown.mark(self._bid_cooldown_s)

    # ------------------------------------------------------------------ introspection

    def latency(self, route: str) -> LatencyStats | None:
        return self._latency.get(route)

    def stats(self) -> dict[str, Any]:
        est = self.clock_sync.estimate()
        return {
            "latency": {route: s.summary() for route, s in sorted(self._latency.items())},
            "counts": dict(sorted(self._counts.items())),
            "requests_budget": self._requests.snapshot(),
            "mutations_budget": self._mutations.snapshot(),
            "breaker": {"state": self._breaker.state.value, "opened_count": self._breaker.opened_count},
            "clock_offset_ms": None
            if est is None
            else {
                "offset": round(est.offset_ms, 1),
                "low": round(est.low_ms, 1),
                "high": round(est.high_ms, 1),
                "samples": est.samples,
            },
        }

    # ------------------------------------------------------------------ core

    async def _get(self, path: str, route: str, deadline: float | None) -> CallResult:
        """GET with single-flight: concurrent identical reads share one request."""
        pending = self._inflight.get(path)
        if pending is None:
            pending = asyncio.ensure_future(
                self._execute("GET", path, route=route, kind=RequestKind.READ, deadline=deadline)
            )
            self._inflight[path] = pending
            pending.add_done_callback(lambda _f, p=path: self._inflight.pop(p, None))
        else:
            self._count("deduplicated")
        return await asyncio.shield(pending)

    def _count(self, key: str) -> None:
        self._counts[key] = self._counts.get(key, 0) + 1

    def _remaining(self, deadline: float | None, route: str) -> float | None:
        if deadline is None:
            return None
        left = deadline - self._clock.monotonic()
        if left <= 0:
            self._count("deadline_exceeded")
            raise DeadlineExceeded("no time left before the deadline; request not sent", route=route)
        return left

    async def _acquire_tokens(self, kind: RequestKind, deadline: float | None, route: str) -> None:
        buckets = [self._requests] if kind is RequestKind.READ else [self._requests, self._mutations]
        for bucket in buckets:
            while True:
                wait = bucket.try_acquire()
                if wait <= 0:
                    break
                left = self._remaining(deadline, route)
                if left is not None and wait >= left:
                    self._count("deadline_exceeded")
                    raise DeadlineExceeded(
                        f"rate-limit wait of {wait:.3f}s exceeds the deadline", route=route
                    )
                self._count("throttled_locally")
                await self._clock.sleep(wait)

    def _max_attempts(self, kind: RequestKind) -> int:
        r = self._settings.retry
        if kind is RequestKind.READ:
            return r.read_attempts
        if kind is RequestKind.BID:
            return 1
        return r.idempotent_write_attempts

    async def _execute(
        self,
        method: str,
        path: str,
        *,
        route: str,
        kind: RequestKind,
        json_body: Any = None,
        deadline: float | None = None,
        http: httpx.AsyncClient | None = None,
    ) -> CallResult:
        """``http``: the pool to send on (the bids' own, when there is one); the common pool otherwise."""
        http = http or self._http
        # A bid is one request that cannot wait for a probe: with a connection of its own it goes
        # out whatever the breaker has seen on the other requests.
        gated = not (kind is RequestKind.BID and self._bid_http is not None)
        max_attempts = self._max_attempts(kind)
        r = self._settings.retry
        attempt = 0
        started = self._clock.monotonic()
        last_error: ApiError | None = None
        while True:
            attempt += 1
            left = self._remaining(deadline, route)
            if gated and not self._breaker.allow():
                self._count("circuit_open")
                if last_error is not None:
                    raise last_error  # the breaker opened during our own retries: report the real cause
                raise CircuitOpen("circuit breaker is open", route=route, retry_in_s=self._breaker.retry_in())
            try:
                await self._acquire_tokens(kind, deadline, route)
                left = self._remaining(deadline, route)
            except BaseException:
                self._breaker.record_neutral()
                raise
            timeout = (
                self._timeout
                if left is None
                else httpx.Timeout(
                    connect=min(self._settings.http.connect_timeout_s, left),
                    read=min(self._settings.http.read_timeout_s, left),
                    write=min(self._settings.http.write_timeout_s, left),
                    pool=min(self._settings.http.pool_timeout_s, left),
                )
            )
            t_send_m, t_send_w = self._clock.monotonic(), self._clock.wall_ms()
            error: ApiError
            delay: float | None = None  # None = do not retry
            try:
                response = await http.request(method, path, json=json_body, timeout=timeout)
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout) as exc:
                # The request never reached the server, so repeating it is safe for every kind.
                self._breaker.record_failure()
                self._count("transport_error")
                error = TransportError(f"could not connect: {type(exc).__name__}", route=route, sent=False)
                if attempt < max_attempts:
                    delay = backoff_delay(
                        attempt - 1,
                        base_s=r.backoff_base_s,
                        cap_s=r.backoff_cap_s,
                        jitter=r.jitter,
                        rng=self._rng,
                    )
            except httpx.TransportError as exc:
                # Timeouts, resets and protocol errors: the server may or may not have acted.
                self._breaker.record_failure()
                self._count("transport_error")
                if kind is RequestKind.UNSAFE_WRITE:
                    self._count("uncertain_outcome")
                    error = UncertainOutcome(
                        f"no response ({type(exc).__name__}); the write may have been applied", route=route
                    )
                else:
                    error = TransportError(f"no response: {type(exc).__name__}", route=route, sent=None)
                    if attempt < max_attempts:
                        delay = backoff_delay(
                            attempt - 1,
                            base_s=r.backoff_base_s,
                            cap_s=r.backoff_cap_s,
                            jitter=r.jitter,
                            rng=self._rng,
                        )
            except BaseException:
                self._breaker.record_neutral()  # cancelled: tells us nothing about server health
                raise
            else:
                elapsed_ms = (self._clock.monotonic() - t_send_m) * 1000.0
                self._latency.setdefault(route, LatencyStats()).add(elapsed_ms)
                self._observe_date(response, t_send_w)
                body = self._decode(response)
                status = response.status_code
                self._count(f"http_{status}")
                if 200 <= status < 300:
                    self._breaker.record_success()
                    self._notify(route, method, status, elapsed_ms, attempt, None, json_body)
                    return CallResult(status, body, response.headers, elapsed_ms, attempt)
                error, delay = self._classify_failure(response, body, route, kind, attempt, max_attempts)
                self._notify(route, method, status, elapsed_ms, attempt, error.code, json_body)

            last_error = error
            if delay is None:
                raise error
            left = None if deadline is None else deadline - self._clock.monotonic()
            if left is not None and delay >= left:
                raise error  # retrying would overrun the deadline: report the real failure
            self._count("retries")
            event(
                log,
                logging.DEBUG,
                "retry",
                route=route,
                attempt=attempt,
                delay_s=round(delay, 3),
                reason=str(error),
                waited_s=round(self._clock.monotonic() - started, 3),
            )
            await self._clock.sleep(delay)

    def _classify_failure(
        self,
        response: httpx.Response,
        body: Any,
        route: str,
        kind: RequestKind,
        attempt: int,
        max_attempts: int,
    ) -> tuple[ApiError, float | None]:
        """Map a non-2xx response to an error and, if a retry is safe and allowed, a delay."""
        status = response.status_code
        code = body.get("code") if isinstance(body, Mapping) else None
        if isinstance(body, Mapping):
            message = (
                body.get("error")
                or (jsonlib.dumps(body["errors"]) if "errors" in body else "")
                or f"HTTP {status}"
            )
        else:
            message = (str(body)[:200] if body else "") or f"HTTP {status}"
        kw = {"route": route, "status": status, "code": code, "body": body}
        r = self._settings.retry
        retry_ok = attempt < max_attempts and kind is not RequestKind.BID

        if status == 429:
            self._breaker.record_success()
            retry_after = self._retry_after_s(response, body)
            budget = response.headers.get(c.HEADER_LIMIT_BUDGET)
            err = RateLimited(str(message), retry_after_s=retry_after, budget=budget, **kw)
            if budget == c.BUDGET_MUTATIONS:
                self._mutations.penalize(retry_after)
            elif budget in (c.BUDGET_REQUESTS, c.BUDGET_AUTHENTICATION) or (
                budget is None and code == c.CODE_REQUEST_LIMIT
            ):
                self._requests.penalize(retry_after)
            # A 429 is an explicit "not executed", so even an unsafe write may be repeated - except
            # when the budget will not refill by waiting (contract quota, failed logins, bid cooldown).
            terminal = code == c.CODE_CONTRACT_LIMIT or budget in (
                c.BUDGET_FAILED_AUTHENTICATION,
                c.BUDGET_AUCTION_BID,
            )
            return err, (retry_after if retry_ok and not terminal else None)

        if status >= 500:
            self._breaker.record_failure()
            if kind is RequestKind.UNSAFE_WRITE:
                self._count("uncertain_outcome")
                return UncertainOutcome(
                    f"server answered {status}; the write may have been applied", **kw
                ), None
            delay = backoff_delay(
                attempt - 1, base_s=r.backoff_base_s, cap_s=r.backoff_cap_s, jitter=r.jitter, rng=self._rng
            )
            return ServerError(str(message), **kw), (delay if retry_ok else None)

        self._breaker.record_success()  # any 4xx proves the server is alive
        cls: type[ApiError] = {
            400: Rejected,
            401: AuthError,
            403: Forbidden,
            404: NotFound,
            409: Conflict,
            413: PayloadTooLarge,
        }.get(status, Rejected)
        return cls(str(message), **kw), None

    def _retry_after_s(self, response: httpx.Response, body: Any) -> float:
        """Prefer the precise body hint (``retryAfterMs``) over the whole-second header."""
        if isinstance(body, Mapping):
            ms = body.get("retryAfterMs")
            if isinstance(ms, (int, float)) and not isinstance(ms, bool) and ms >= 0:
                return float(ms) / 1000.0
        raw = response.headers.get(c.HEADER_RETRY_AFTER)
        if raw:
            try:
                return max(0.0, float(raw))
            except ValueError:
                pass
        return self._settings.retry.backoff_cap_s

    @staticmethod
    def _decode(response: httpx.Response) -> Any:
        if not response.content:
            return None
        try:
            return response.json()
        except ValueError:
            return response.text[:500]

    def _observe_date(self, response: httpx.Response, t_send_wall_ms: float) -> None:
        raw = response.headers.get("Date")
        if not raw:
            return
        try:
            server_s = int(email.utils.parsedate_to_datetime(raw).timestamp())
        except (TypeError, ValueError):
            return
        self.clock_sync.observe_date_header(t_send_wall_ms, self._clock.wall_ms(), server_s)

    def _notify(
        self,
        route: str,
        method: str,
        status: int,
        elapsed_ms: float,
        attempt: int,
        code: str | None,
        body: Any,
    ) -> None:
        level = logging.DEBUG if status < 400 else logging.INFO
        event(
            log,
            level,
            "http",
            route=route,
            status=status,
            ms=round(elapsed_ms, 1),
            attempt=attempt,
            code=code,
        )
        if self._observer is not None and method != "GET":
            self._observer(
                {
                    "route": route,
                    "status": status,
                    "ms": round(elapsed_ms, 1),
                    "attempt": attempt,
                    "code": code,
                    "request": body,
                }
            )
