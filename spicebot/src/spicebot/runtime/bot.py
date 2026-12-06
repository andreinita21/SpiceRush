"""The live bot: connects an :class:`Agent` to the real game server.

Responsibilities kept here, away from the decision logic:
  * lifecycle across LOBBY -> AUCTION -> PLAYING -> FINISHED, and on to the next game;
  * discovery of the world and resynchronisation after every (re)connection;
  * *when* things are sent: the decisive bid shortly before a round's deadline, tick actions
    before the next tick;
  * carrying out actions safely: order, deduplication, deadlines, no blind resend of payments;
  * degraded behaviour when information is stale or the agent fails.

The agent only decides *what* to do (see :mod:`spicebot.core.model`).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from spicebot.api import contract as c
from spicebot.api.client import ApiClient
from spicebot.api.errors import (
    ApiError,
    AuthError,
    Conflict,
    DeadlineExceeded,
    RateLimited,
    Rejected,
    SchemaError,
    UncertainOutcome,
)
from spicebot.api.models import AuctionEvent, ContractsEvent, MarketEvent, TickEvent, ZoneStatsEvent
from spicebot.api.sse import EventStream, SignalKind, StreamEvent, StreamSignal
from spicebot.config import Settings
from spicebot.core.model import Action, Agent, CancelContract, SetPrice, SubmitContract
from spicebot.logging_setup import Journal, event
from spicebot.runtime.state import GameState
from spicebot.util.procinfo import resource_usage
from spicebot.util.timeutil import SYSTEM_CLOCK, Clock

log = logging.getLogger("spicebot.bot")

#: While a tick waits for its market and contracts events, the grace period (playing.event_grace_ms)
#: is checked this many times, but never more often than every _SHORTEST_TIMER_S. Loop mechanics:
#: neither depends on the server or on the game.
_GRACE_CHECKS = 4
_SHORTEST_TIMER_S = 0.005

_DURATION_LIMIT_RE = re.compile(r"limit of (\d+) ticks")


@dataclass(slots=True)
class Counters:
    """Operational metrics for one process lifetime (reported at the end and in the journal)."""

    decisions: int = 0
    decision_ms_max: float = 0.0
    actions_sent: int = 0
    actions_rejected: int = 0
    actions_skipped: int = 0
    deadlines_missed: int = 0
    uncertain_writes: int = 0
    agent_errors: int = 0
    bids_accepted: int = 0
    bids_refused: int = 0
    resyncs: int = 0
    games_finished: int = 0
    results: list[dict[str, Any]] = field(default_factory=list)


class LiveBot:
    def __init__(
        self,
        settings: Settings,
        agent: Agent,
        *,
        api: ApiClient | None = None,
        stream: EventStream | None = None,
        clock: Clock = SYSTEM_CLOCK,
        journal: Journal | None = None,
    ) -> None:
        self.settings = settings
        self.agent = agent
        self.clock = clock
        self.journal = journal or Journal(None)
        self.api = api or ApiClient(
            settings, clock=clock, observer=lambda rec: self.journal.write("write", **rec)
        )
        self.stream = stream or EventStream(settings, clock=clock)
        self.state = GameState(settings.overrides, settings.priors)
        self.counters = Counters()
        self._queue: asyncio.Queue[StreamEvent | StreamSignal | BaseException] = asyncio.Queue()
        self._stop = False
        self._round_tasks: dict[int, asyncio.Task[None]] = {}
        self._round_first_seen_ms: dict[int, float] = {}
        #: Open rounds the agent is to be asked about before their final call; one worker asks.
        self._early_rounds: set[int] = set()
        self._early_task: asyncio.Task[None] | None = None
        self._bids_in_flight = 0
        self._bid_sent_at = 0.0
        self._bid_warm_task: asyncio.Task[None] | None = None
        #: Local wall time at which this game was last seen in its lobby, and whether the stream
        #: has been reconnected since (then rounds may have opened and closed unseen).
        self._lobby_seen_wall_ms: float | None = None
        self._reconnected_since_lobby = False
        #: Orders sent and not answered yet, and the first tick whose contracts event is sure to
        #: show every order accepted so far: until then the agent cannot see them in its state.
        self._orders_in_flight = 0
        self._orders_visible_from_tick = -1
        self._background: set[asyncio.Task[Any]] = set()
        self._generation = 0
        self._discovered_generation = -1
        self._playing_started = False
        self._playing_since: float | None = None
        #: The game was seen in LOBBY or AUCTION by this process, so it cannot have contracts yet.
        self._saw_pre_playing = False
        self._active_generation = -1  # generation seen in AUCTION or PLAYING
        self._finished_generation = -1  # generation whose end has been recorded
        self._stream_opened_at: float | None = None
        self._quick_closes = 0
        self._pending_tick: int | None = None
        self._pending_since = 0.0
        self._decided_tick = -1
        self._contracts_tick = -1
        self._last_tick_at: float | None = None
        self._tick_interval_s: float | None = (
            settings.overrides.tick_interval_ms / 1000.0 if settings.overrides.tick_interval_ms else None
        )
        self._next_identify = 0.0
        self._next_poll = 0.0
        self._suppliers_task: asyncio.Task[None] | None = None
        self._calibrated = False

    # ------------------------------------------------------------------ entry point

    def stop(self) -> None:
        """Ask the main loop to finish after the current step (controlled shutdown)."""
        self._stop = True

    async def run(self) -> Counters:
        pump: asyncio.Task[None] | None = None
        try:
            me = await self.api.get_me()  # also identifies the team; a bad key fails here, once
            self.state.me, self.state.balance = me.team_name, me.balance
            event(log, logging.INFO, "identified", team=me.team_name, balance=me.balance)
            await self._discover(full=True)
            pump = asyncio.ensure_future(self._pump())
            while not self._stop:
                await self._step()
        finally:
            if pump is not None:
                pump.cancel()
            for task in [*self._round_tasks.values(), *self._background]:
                task.cancel()
            await self.stream.aclose()
            event(log, logging.INFO, "bot_stopped", **self.report())
            self.journal.write("stopped", **self.report())
            await self.api.aclose()
            self.journal.close()
        return self.counters

    def report(self) -> dict[str, Any]:
        """What this run did and what it cost: counters, the client's request statistics, and the
        CPU time and peak memory of the process."""
        return {"counters": self._counter_summary(), "api": self.api.stats(), "process": resource_usage()}

    async def _pump(self) -> None:
        try:
            async for item in self.stream:
                await self._queue.put(item)
        except asyncio.CancelledError:
            raise
        except BaseException as exc:  # rejected credentials, or a bug in the reader: surface it
            await self._queue.put(exc)

    async def _step(self) -> None:
        try:
            item = await asyncio.wait_for(self._queue.get(), timeout=self._timer_delay())
        except TimeoutError:
            item = None
        if isinstance(item, BaseException):
            raise item
        if isinstance(item, StreamSignal):
            await self._on_signal(item)
        elif isinstance(item, StreamEvent):
            await self._on_event(item)
        await self._housekeeping()

    def _timer_delay(self) -> float:
        if self._pending_tick is not None:
            grace_s = self.settings.playing.event_grace_ms / 1000.0
            return max(_SHORTEST_TIMER_S, grace_s / _GRACE_CHECKS)
        return self.settings.lifecycle.housekeeping_s

    # ------------------------------------------------------------------ discovery and resync

    async def _discover(self, *, full: bool) -> None:
        """Read the world from the server. ``full`` also fetches the map and per-store details."""
        st = self.state
        try:
            st.apply_state(await self.api.get_state())
            if st.auction is not None:
                self.api.set_bid_cooldown_ms(st.auction.bid_cooldown_ms)
            st.apply_suppliers(await self.api.get_suppliers())
            if st.team_count == 0 and st.phase != c.PHASE_LOBBY:
                # Joined after the lobby (a restart): the list of lobby teams is gone, count standings.
                st.note_team_count(len(await self.api.get_leaderboard()))
            if full or self._discovered_generation != st.generation:
                st.apply_map(await self.api.get_map())
                missing = [s.id for s in st.stores.values() if s.capacity is None]
                details = await asyncio.gather(
                    *(self.api.get_store(i) for i in missing), return_exceptions=True
                )
                for d in details:
                    if not isinstance(d, BaseException):
                        st.apply_store_detail(d)
                self._discovered_generation = st.generation
                rules = st.auction
                slots = st.team_count * rules.max_stores_per_team if rules and st.team_count else None
                event(
                    log,
                    logging.INFO,
                    "world_discovered",
                    phase=st.phase,
                    stores=len(st.stores),
                    zones=len(st.zones),
                    suppliers=len(st.suppliers),
                    teams=st.team_count,
                    store_slots=slots,
                    membership_known=sum(1 for s in st.stores.values() if s.zone_ids is not None),
                    capacities_known=sum(1 for s in st.stores.values() if s.capacity is not None),
                    game=st.game_name,
                    map_id=st.map_id,
                )
                self.journal.write(
                    "discovered",
                    phase=st.phase,
                    stores=len(st.stores),
                    zones=len(st.zones),
                    teams=st.team_count,
                )
        except (ApiError, SchemaError) as exc:
            if isinstance(exc, AuthError):
                raise
            event(log, logging.WARNING, "discovery_failed", error=str(exc))
            return
        await self._sync_phase()

    async def _sync_phase(self) -> None:
        """React to the phase the server reports, however it was learned (event, poll or resync).

        Every path that refreshes the state ends here, so a transition cannot be missed because
        it was first seen by the "wrong" path (E10: a restarted bot never started playing).
        """
        st = self.state
        if st.generation != self._generation:
            await self._new_game()
        if st.phase == c.PHASE_LOBBY:
            self._lobby_seen_wall_ms = self.clock.wall_ms()
            self._reconnected_since_lobby = False
        if st.phase in (c.PHASE_LOBBY, c.PHASE_AUCTION):
            self._saw_pre_playing = True
        if st.phase in (c.PHASE_AUCTION, c.PHASE_PLAYING):
            self._active_generation = st.generation
        if st.phase == c.PHASE_PLAYING and not self._playing_started:
            await self._begin_playing()
        elif (
            st.phase == c.PHASE_FINISHED
            and self._active_generation == st.generation
            and self._finished_generation != st.generation
        ):
            self._finish_game()

    async def _on_signal(self, signal: StreamSignal) -> None:
        self.journal.write("stream", kind=signal.kind.value, reason=signal.reason)
        now = self.clock.monotonic()
        if signal.kind is SignalKind.CONNECTED:
            self._stream_opened_at = now
            self._reconnected_since_lobby = True
            # The stream reached the server, so the network is back: without this, the breaker
            # opened by the outage refused every request (a final bid too) for up to open_s more.
            self.api.note_server_reachable()
            # Events may have been missed while disconnected: rebuild from the server, then let the
            # snapshot that follows on the stream fill in market, contracts and open rounds.
            self.counters.resyncs += 1
            await self._refresh_identity()
            await self._discover(full=False)
            return
        # The server keeps one stream per key and closes the older one when a new one opens. A
        # stream that dies right after opening, again and again, means somebody else is connected
        # with our key (a second bot, the web console, a smoke check).
        opened, self._stream_opened_at = self._stream_opened_at, None
        cfg = self.settings.stream
        if opened is not None and now - opened < cfg.contested_window_s:
            self._quick_closes += 1
            if self._quick_closes == cfg.contested_closes:
                event(
                    log,
                    logging.ERROR,
                    "stream_contested",
                    closes=self._quick_closes,
                    note="the stream keeps closing right after it opens: another client is probably "
                    "connected with the same API key; stop it, the bot is half blind until then",
                )
        elif opened is not None:
            self._quick_closes = 0

    async def _refresh_identity(self) -> None:
        try:
            me = await self.api.get_me()
        except AuthError:
            raise
        except ApiError as exc:
            event(log, logging.WARNING, "identify_failed", error=str(exc))
            return
        self.state.me = me.team_name
        if self.state.phase != c.PHASE_LOBBY:
            self.state.balance = me.balance

    # ------------------------------------------------------------------ stream events

    async def _on_event(self, ev: StreamEvent) -> None:
        st = self.state
        try:
            if ev.name == c.EVENT_TICK:
                await self._on_tick(TickEvent.from_json(ev.data), ev)
            elif ev.name == c.EVENT_ZONE_STATS:
                st.apply_zone_stats(ZoneStatsEvent.from_json(ev.data))
            elif ev.name == c.EVENT_MARKET:
                st.apply_market(MarketEvent.from_json(ev.data))
            elif ev.name == c.EVENT_CONTRACTS:
                st.apply_contracts(ContractsEvent.from_json(ev.data))
                self._contracts_tick = st.tick
                if self._pending_tick is not None:
                    await self._decide()
            elif ev.name == c.EVENT_AUCTION:
                await self._on_auction(AuctionEvent.from_json(ev.data), ev)
            elif ev.name != c.EVENT_HEARTBEAT:
                event(log, logging.DEBUG, "unknown_event", name=ev.name)
        except SchemaError as exc:
            # A malformed event must not take the bot down; the next snapshot or event repairs state.
            event(log, logging.WARNING, "bad_event", name=ev.name, error=str(exc))

    async def _on_tick(self, tick: TickEvent, ev: StreamEvent) -> None:
        st = self.state
        previous_tick = st.tick
        st.apply_tick(tick)
        await self._sync_phase()
        if st.phase == c.PHASE_PLAYING and st.tick > previous_tick:
            if (
                self._last_tick_at is not None
                and st.tick == previous_tick + 1
                and not self.settings.overrides.tick_interval_ms
            ):
                gap = ev.recv_monotonic - self._last_tick_at
                weight = self.settings.playing.tick_interval_smoothing
                self._tick_interval_s = (
                    gap
                    if self._tick_interval_s is None
                    else (1.0 - weight) * self._tick_interval_s + weight * gap
                )
            self._last_tick_at = ev.recv_monotonic
            self.journal.write(
                "tick",
                tick=st.tick,
                balance=st.balance,
                standings=[(s.team, s.score) for s in st.standings[:5]],
            )
            self._pending_tick, self._pending_since = st.tick, ev.recv_monotonic
            self._refresh_suppliers()

    async def _new_game(self) -> None:
        self._generation = self.state.generation
        for task in self._round_tasks.values():
            task.cancel()
        self._round_tasks.clear()
        self._round_first_seen_ms.clear()
        self._early_rounds.clear()
        if self._early_task is not None:
            self._early_task.cancel()
        self._playing_started = False
        self._playing_since = None
        self._saw_pre_playing = False
        self._lobby_seen_wall_ms = None
        self._reconnected_since_lobby = False
        self._pending_tick = None
        self._decided_tick = self._contracts_tick = -1
        self._orders_visible_from_tick = -1
        self._last_tick_at = None
        self._calibrated = False
        self._next_identify = 0.0
        await self._discover(full=True)
        if self.state.phase != c.PHASE_LOBBY:
            # First seen after its lobby: the cash we hold is still the previous game's.
            await self._refresh_identity()

    def _finish_game(self) -> None:
        st = self.state
        self._finished_generation = st.generation
        self._pending_tick = None
        self.counters.games_finished += 1
        mine = next((s for s in st.standings if s.team == st.me), None)
        rank = next((i + 1 for i, s in enumerate(st.standings) if s.team == st.me), None)
        result = {
            "game": st.game_name,
            "tick": st.tick,
            "rank": rank,
            "teams": len(st.standings),
            "score": mine.score if mine else None,
            "classification": mine.classification if mine else None,
            "top": [(s.team, s.score, s.classification) for s in st.standings[:5]],
        }
        self.counters.results.append(result)
        event(log, logging.INFO, "game_finished", **result)
        self.journal.write("game_finished", **result, counters=self._counter_summary())
        if not self.settings.lifecycle.forever:
            self._stop = True

    # ------------------------------------------------------------------ periodic work

    async def _housekeeping(self) -> None:
        st = self.state
        now = self.clock.monotonic()
        if (
            self._pending_tick is not None
            and now - self._pending_since >= self.settings.playing.event_grace_ms / 1000.0
        ):
            await self._decide()  # market/contracts did not arrive in time: decide with what we have
        if st.phase == c.PHASE_LOBBY and now >= self._next_identify:
            self._next_identify = now + self.settings.lifecycle.identify_interval_s
            await self._refresh_identity()
            if not self._calibrated:
                self._calibrated = True
                self._spawn(self._calibrate_clock())
        if st.phase != c.PHASE_PLAYING and now >= self._next_poll:
            self._next_poll = now + self.settings.lifecycle.state_poll_s
            await self._poll_state(in_order=True)
        last_heard = self._last_tick_at if self._last_tick_at is not None else self._playing_since
        if st.phase == c.PHASE_PLAYING and last_heard is not None:
            interval = self._tick_interval_s or self.settings.playing.assumed_tick_ms / 1000.0
            if now - last_heard > self.settings.playing.watchdog_ticks * interval and now >= self._next_poll:
                self._next_poll = now + max(interval, self.settings.lifecycle.state_poll_s)
                event(log, logging.WARNING, "tick_watchdog", silent_s=round(now - last_heard, 2))
                self.counters.resyncs += 1
                await self._poll_state(in_order=True)
                await self._decide_without_stream()

    async def _poll_state(self, *, in_order: bool = False) -> None:
        """``in_order``: called from the main loop, which handles nothing else while it waits for
        the answer (see :meth:`GameState.apply_state`)."""
        st = self.state
        try:
            st.apply_state(await self.api.get_state(), in_order=in_order)
        except (ApiError, SchemaError) as exc:
            if isinstance(exc, AuthError):
                raise
            event(log, logging.DEBUG, "state_poll_failed", error=str(exc))
            return
        await self._sync_phase()

    async def _decide_without_stream(self) -> None:
        """The stream is silent but the game goes on: keep prices in step with the shelves.

        Stock and prices are read per store; contracts cannot be read without the stream, so
        :meth:`_act` withholds orders and cancellations until a contracts event arrives.
        """
        st = self.state
        stores = st.my_store_ids()
        if st.phase != c.PHASE_PLAYING or st.tick <= self._decided_tick or not stores:
            return
        details = await asyncio.gather(*(self.api.get_store(i) for i in stores), return_exceptions=True)
        for d in details:
            if not isinstance(d, BaseException):
                st.apply_store_detail(d)
        await self._refresh_identity()
        event(log, logging.WARNING, "deciding_without_stream", tick=st.tick)
        self._pending_tick, self._pending_since = st.tick, self.clock.monotonic()
        await self._decide()

    async def _calibrate_clock(self) -> None:
        """A short burst of light requests so Date headers pin down the server clock offset."""
        cfg = self.settings.auction
        for _ in range(cfg.calibration_samples):
            try:
                await self.api.get_leaderboard()
            except (ApiError, SchemaError):
                break
            await self.clock.sleep(cfg.calibration_spacing_ms / 1000.0)
        est = self.api.clock_sync.estimate()
        if est is not None:
            event(
                log,
                logging.INFO,
                "clock_calibrated",
                offset_ms=round(est.offset_ms, 1),
                uncertainty_ms=round(est.uncertainty_ms, 1),
                samples=est.samples,
            )

    def _refresh_suppliers(self) -> None:
        async def go() -> None:
            try:
                self.state.apply_suppliers(await self.api.get_suppliers())
            except (ApiError, SchemaError) as exc:
                event(log, logging.DEBUG, "suppliers_refresh_failed", error=str(exc))

        if self._suppliers_task is None or self._suppliers_task.done():
            self._suppliers_task = self._spawn(go())

    def _spawn(self, coro: Any) -> asyncio.Task[Any]:
        task = asyncio.ensure_future(coro)
        self._background.add(task)
        task.add_done_callback(self._background.discard)
        return task

    # ------------------------------------------------------------------ auction

    async def _on_auction(self, ev: AuctionEvent, raw: StreamEvent) -> None:
        st = self.state
        if st.phase == c.PHASE_LOBBY:
            st.phase = c.PHASE_AUCTION
            # Starting balances are assigned when the auction starts; in the lobby ours was 0.
            await self._refresh_identity()
        first_frame = not (st.open_rounds or st.closed_rounds or st.missed_rounds)
        rnd = st.apply_auction(ev)
        if first_frame and rnd is not None:
            self._estimate_rounds_missed_before(rnd, raw)
        self.journal.write(
            "auction",
            round_id=ev.round_id,
            store=ev.store_name,
            status=ev.status,
            high=ev.current_high_bid,
            leader=ev.current_leader,
            outcome=ev.win_outcome,
            rounds_closed=st.rounds_closed(),
            rounds_open=len(st.open_rounds),
        )
        if rnd is None:
            self._early_rounds.discard(ev.round_id)
            task = self._round_tasks.pop(ev.round_id, None)
            if task is not None:
                task.cancel()
            if ev.status == c.ROUND_CLOSED:
                self._spawn(self._after_round_closed(ev))
            return
        if ev.round_id not in self._round_first_seen_ms:
            self._round_first_seen_ms[ev.round_id] = raw.recv_wall_ms
            if st.auction is not None:
                # The first frame of a round is sent right after it opens: a tight clock sample.
                self.api.clock_sync.observe_server_stamp(
                    ev.ends_at_epoch_ms - st.auction.round_duration_s * 1000.0, raw.recv_wall_ms
                )
        if ev.round_id not in self._round_tasks:
            self._round_tasks[ev.round_id] = asyncio.ensure_future(self._play_round(ev.round_id))
        else:
            self._request_early_bid(ev.round_id)

    def _estimate_rounds_missed_before(self, rnd: Any, raw: StreamEvent) -> None:
        """The first round of this game we see arrived after a reconnect: rounds may have opened
        and closed while we were away (game 13: rounds 1 to 6), and nothing on the server lists
        them. Count how many fit between the last time we saw the lobby and the start of this
        round. Rounded down with the bare round duration as the step, the estimate can only err
        towards more rounds closed, which brings the "last rounds" rules earlier, never later."""
        st = self.state
        if not self._reconnected_since_lobby or self._lobby_seen_wall_ms is None or st.auction is None:
            return
        round_ms = st.auction.round_duration_s * 1000.0
        if round_ms <= 0:
            return
        started = self.api.clock_sync.to_local_ms(rnd.ends_at_ms - round_ms)
        started = raw.recv_wall_ms if started is None else min(started, raw.recv_wall_ms)
        missed = max(0, int((started - self._lobby_seen_wall_ms) // round_ms))
        st.rounds_missed_before = missed
        event(
            log,
            logging.WARNING if missed else logging.INFO,
            "rounds_missed_estimated",
            round_id=rnd.round_id,
            missed=missed,
            away_s=round((started - self._lobby_seen_wall_ms) / 1000.0, 1),
        )
        self.journal.write("rounds_missed", round_id=rnd.round_id, missed=missed)

    def _request_early_bid(self, round_id: int) -> None:
        """Ask the agent about ``round_id`` before its final call, as soon as a bid can be admitted.

        Every auction event of an open round asks. Before, each request was a task of its own that
        decided its amount, slept out the bid cooldown and then sent it: requests made during one
        cooldown all woke together, so all but one met HTTP 429 or were already below the new high
        bid (game 13: 52 and 51 of 146 bids of one bot), and the last of them could start a
        cooldown that ran into the final call. Now one worker asks, one round at a time.
        """
        self._early_rounds.add(round_id)
        if self._early_task is None or self._early_task.done():
            self._early_task = self._spawn(self._early_bids())

    async def _early_bids(self) -> None:
        """Wait until a bid can be admitted, then decide from the state as it is at that moment."""
        while self._early_rounds and not self._stop:
            wait = self._bid_wait_s()
            if wait > 0:
                await self.clock.sleep(wait)
                continue
            round_id = min(self._early_rounds, key=self._ends_at)
            self._early_rounds.discard(round_id)
            try:
                await self._bid(round_id, final=False, deadline=None)
            except asyncio.CancelledError:
                raise
            except Exception:  # e.g. an amount that is not an int: count it, keep the worker alive
                self.counters.agent_errors += 1
                log.exception("early_bid_failed")

    def _ends_at(self, round_id: int) -> float:
        rnd = self.state.open_rounds.get(round_id)
        return float(rnd.ends_at_ms) if rnd is not None else 0.0

    def _bid_wait_s(self) -> float:
        """Seconds before the server can admit another bid of ours: the cooldown of the last bid
        answered and, while one is unanswered, a whole cooldown from the moment it left (the
        server may have admitted it already)."""
        wait = self.api.bid_cooldown_remaining_s()
        auction = self.state.auction
        if self._bids_in_flight and auction is not None:
            unanswered = self._bid_sent_at + auction.bid_cooldown_ms / 1000.0 - self.clock.monotonic()
            wait = max(wait, unanswered)
        return wait

    def _bid_timing(self, round_id: int) -> tuple[float, float] | None:
        """Monotonic (send_at, deadline) for the decisive bid, erring on the early side."""
        st = self.state
        rnd = st.open_rounds.get(round_id)
        if rnd is None or st.auction is None:
            return None
        cfg = self.settings.auction
        now_m, now_w = self.clock.monotonic(), self.clock.wall_ms()
        local_deadline_ms = self.api.clock_sync.latest_safe_local_ms(rnd.ends_at_ms)
        first_seen = self._round_first_seen_ms.get(round_id)
        if first_seen is not None:
            # Independent bound from our own clock: the round cannot end later than this locally.
            by_arrival = first_seen + st.auction.round_duration_s * 1000.0
            local_deadline_ms = (
                by_arrival if local_deadline_ms is None else min(local_deadline_ms, by_arrival)
            )
        if local_deadline_ms is None:
            return None
        measured = self._measured_rtt_ms(c.ROUTE_BID)
        if measured is None:
            measured = self._measured_rtt_ms(c.ROUTE_STATE)
        rtt = max(measured or 0.0, cfg.assumed_rtt_ms if measured is None else 0.0)
        send_ms = local_deadline_ms - rtt - cfg.snipe_margin_ms
        return now_m + (send_ms - now_w) / 1000.0, now_m + (local_deadline_ms - now_w) / 1000.0

    def _measured_rtt_ms(self, route: str) -> float | None:
        """The configured percentile of the latency measured on ``route``, once there are enough
        measurements to rely on it."""
        cfg = self.settings.auction
        lat = self.api.latency(route)
        if lat is None or lat.count < cfg.latency_min_samples:
            return None
        return lat.percentile(cfg.latency_percentile)

    def _early_bid_would_block_final(self) -> bool:
        """Every bid starts the cooldown. An early bid sent too close to the end of the rounds now
        open would still be cooling down when the decisive bid has to leave, and that is the bid
        rivals cannot answer."""
        st = self.state
        if st.auction is None:
            return False
        measured = self._measured_rtt_ms(c.ROUTE_BID)
        rtt_ms = measured if measured is not None else self.settings.auction.assumed_rtt_ms
        busy_s = (st.auction.bid_cooldown_ms + rtt_ms + self.settings.auction.snipe_margin_ms) / 1000.0
        now = self.clock.monotonic()
        for round_id in st.open_rounds:
            timing = self._bid_timing(round_id)
            if timing is not None and now + busy_s >= timing[0]:
                return True
        return False

    async def _play_round(self, round_id: int) -> None:
        try:
            self._request_early_bid(round_id)
            timing = self._bid_timing(round_id)
            if timing is None:
                event(log, logging.WARNING, "bid_timing_unknown", round_id=round_id)
                await self._bid(round_id, final=True, deadline=None)
                return
            send_at, _ = timing
            cfg = self.settings.auction
            if cfg.bid_connection:
                # Never later than the refresh below: a connection of its own that is cold when
                # the bid leaves would be worse than sharing the pool.
                lead_ms = max(cfg.bid_warm_ms, cfg.prewarm_ms)
                await self.clock.sleep(send_at - lead_ms / 1000.0 - self.clock.monotonic())
                if round_id not in self.state.open_rounds:
                    return
                self._warm_bid_connection(send_at)
                await asyncio.sleep(0)  # let that request leave now, before we wait for the refresh
            prewarm_at = send_at - cfg.prewarm_ms / 1000.0
            await self.clock.sleep(prewarm_at - self.clock.monotonic())
            if round_id not in self.state.open_rounds:
                return
            await asyncio.gather(self._refresh_before_bid(send_at), self._refresh_standings(send_at))
            timing = self._bid_timing(round_id) or timing  # latency may have been measured meanwhile
            send_at, deadline = timing
            await self.clock.sleep(send_at - self.clock.monotonic())
            await self._bid(round_id, final=True, deadline=deadline)
        except asyncio.CancelledError:
            raise
        except Exception:
            self.counters.agent_errors += 1
            log.exception("round_task_failed")

    def _warm_bid_connection(self, deadline: float) -> None:
        """Have the bids' own connection opened or checked, in the background: it must be idle and
        alive when the decisive bid leaves, and nothing waits for it. One at a time (rounds that
        end together share it)."""
        if self._bid_warm_task is None or self._bid_warm_task.done():
            self._bid_warm_task = self._spawn(self._bid_connection_warmed(deadline))

    async def _bid_connection_warmed(self, deadline: float) -> None:
        with contextlib.suppress(ApiError):
            await self.api.warm_bid_connection(deadline=deadline)

    async def _refresh_before_bid(self, deadline: float) -> None:
        """Keeps connections warm and refreshes owners and our balance just before deciding."""
        with contextlib.suppress(ApiError, SchemaError):
            snap, me = await asyncio.gather(
                self.api.get_state(deadline=deadline), self.api.get_me(deadline=deadline)
            )
            self.state.apply_state(snap)
            self.state.balance = me.balance

    async def _refresh_standings(self, deadline: float) -> None:
        """What cash every rival has left: no tick carries the standings during the auction. Apart
        from the reads above, so that a failure here costs them nothing."""
        with contextlib.suppress(ApiError, SchemaError):
            self.state.apply_leaderboard(await self.api.get_leaderboard(deadline=deadline))

    async def _bid(self, round_id: int, *, final: bool, deadline: float | None) -> None:
        st = self.state
        rnd = st.open_rounds.get(round_id)
        if rnd is None or st.me is None:
            return
        if not final and self._early_bid_would_block_final():
            return
        try:
            amount = self.agent.auction_bid(st.observation(), rnd, final=final)
        except Exception:
            self.counters.agent_errors += 1
            log.exception("agent_auction_bid_failed")
            return
        if amount is None:
            return
        wait = self._bid_wait_s()
        if wait > 0 and not final:
            # Only the worker sends early bids, after the wait: an amount decided now would be
            # stale by then. Ask again once the cooldown is over.
            self._request_early_bid(round_id)
            return
        if wait > 0:
            if deadline is not None and self.clock.monotonic() + wait >= deadline:
                self.counters.bids_refused += 1
                event(
                    log, logging.INFO, "bid_skipped_cooldown", round_id=round_id, wait_ms=round(wait * 1000)
                )
                return
            await self.clock.sleep(wait)
        info = {
            "round_id": round_id,
            "store": rnd.store_name,
            "amount": amount,
            "final": final,
            "high_bid": rnd.high_bid,
        }
        self._bids_in_flight += 1
        self._bid_sent_at = self.clock.monotonic()
        try:
            res = await self.api.place_bid(round_id, amount, deadline=deadline)
        except (Rejected, Conflict, RateLimited, DeadlineExceeded) as exc:
            self.counters.bids_refused += 1
            event(log, logging.INFO, "bid_refused", **info, code=exc.code, error=exc.message)
            self.journal.write("bid", **info, accepted=False, code=exc.code)
        except ApiError as exc:
            self.counters.bids_refused += 1
            event(log, logging.WARNING, "bid_failed", **info, error=str(exc))
            self.journal.write("bid", **info, accepted=None, error=str(exc))
        else:
            self.counters.bids_accepted += 1
            event(log, logging.INFO, "bid_accepted", **info, ms=round(res.elapsed_ms, 1))
            self.journal.write("bid", **info, accepted=True, ms=round(res.elapsed_ms, 1))
        finally:
            self._bids_in_flight -= 1

    async def _after_round_closed(self, ev: AuctionEvent) -> None:
        """Confirm who really owns the store (the event's leader is not always the winner), then
        let the agent act on stores we now own (prices are legal during the auction)."""
        st = self.state
        try:
            st.apply_state(await self.api.get_state())
            await self._refresh_identity()
        except (ApiError, SchemaError) as exc:
            event(log, logging.DEBUG, "post_round_refresh_failed", error=str(exc))
        sid = st.store_id(ev.store_name)
        owner = st.stores[sid].owner if sid is not None and sid in st.stores else None
        if owner is not None and owner == st.me:
            event(
                log,
                logging.INFO,
                "store_won",
                store=ev.store_name,
                price=ev.current_high_bid,
                outcome=ev.win_outcome,
                balance=st.balance,
            )
        await self._sync_phase()
        if st.phase != c.PHASE_AUCTION:
            return  # PLAYING has begun (or the game is gone): the playing loop takes over
        if st.me is not None and st.my_store_ids():
            await self._act(deadline=None)
        if st.auction_complete:
            await self._await_playing()

    async def _await_playing(self) -> None:
        """All rounds are closed: PLAYING starts at the server's next auction poll. Catch it quickly,
        because contracts signed before the first tick deliver one tick earlier."""
        cfg = self.settings.auction
        # Without published auction settings there is no poll interval to count in: only the fixed part.
        poll_s = self.state.auction.poll_interval_ms / 1000.0 if self.state.auction else 0.0
        give_up = self.clock.monotonic() + cfg.playing_wait_polls * poll_s + cfg.playing_wait_extra_s
        while not self._playing_started and self.clock.monotonic() < give_up and not self._stop:
            await self._poll_state()
            if self._playing_started:
                return
            await self.clock.sleep(cfg.playing_wait_step_ms / 1000.0)

    # ------------------------------------------------------------------ playing

    async def _begin_playing(self) -> None:
        if self._playing_started:
            return
        self._playing_started = True
        self._playing_since = self.clock.monotonic()
        st = self.state
        st.phase = c.PHASE_PLAYING
        event(
            log,
            logging.INFO,
            "playing_started",
            tick=st.tick,
            stores=[st.stores[i].name for i in st.my_store_ids()],
            balance=st.balance,
        )
        if not st.my_store_ids():
            event(log, logging.ERROR, "no_store_owned", note="nothing to trade this game (DNQ)")
            return
        await self._probe_duration_limit()
        with contextlib.suppress(ApiError, SchemaError):
            st.apply_suppliers(await self.api.get_suppliers())
        if st.tick == 0 and self._saw_pre_playing:
            # Tick 0: sign the first contracts before the first tick fires. Only if this process saw
            # the game before PLAYING; otherwise an earlier run of ours may already have ordered.
            # The cash first: PLAYING can be found before the CLOSED frame of a last round we won
            # (V4D: 55,155 paid, the three first orders sized with the cash from before, all refused).
            await self._refresh_identity()
            await self._act(deadline=None)

    async def _probe_duration_limit(self) -> None:
        """Ask for an impossibly long contract; the refusal names the real limit and costs nothing.

        The duration check runs before any payment (ContractService.submitContract), and no game
        can be longer than ``MAX_PLAYING_TICKS``, so this request can never be accepted.
        """
        st = self.state
        stores = st.my_store_ids()
        if st.max_contract_duration is not None and st.playing_ticks_exact:
            return
        if not stores or not st.suppliers:
            return
        cheapest = min(st.suppliers.values(), key=lambda s: (s.price, s.id))
        try:
            await self.api.submit_contract(
                supplier_id=cheapest.id,
                store_id=stores[0],
                quantity_per_tick=1,
                offered_price=cheapest.price,
                duration_ticks=c.MAX_PLAYING_TICKS + 1,
            )
        except Rejected as exc:
            match = _DURATION_LIMIT_RE.search(exc.message)
            if match:
                st.note_duration_limit(int(match.group(1)))
            else:
                event(log, logging.WARNING, "duration_probe_unexpected", error=exc.message)
        except ApiError as exc:
            event(log, logging.WARNING, "duration_probe_failed", error=str(exc))
        else:
            event(log, logging.ERROR, "duration_probe_accepted", note="server accepted an over-long contract")

    async def _decide(self) -> None:
        st = self.state
        tick = self._pending_tick
        self._pending_tick = None
        if tick is None or tick <= self._decided_tick or st.phase != c.PHASE_PLAYING:
            return
        self._decided_tick = tick
        if self._suppliers_task is not None and not self._suppliers_task.done():
            with contextlib.suppress(TimeoutError):  # decide with the previous supplier snapshot
                await asyncio.wait_for(
                    asyncio.shield(self._suppliers_task),
                    timeout=self.settings.playing.supplier_wait_ms / 1000.0,
                )
        interval = self._tick_interval_s or self.settings.playing.assumed_tick_ms / 1000.0
        deadline = self._pending_since + interval * self.settings.playing.decision_fraction
        await self._act(deadline=deadline)

    async def _act(self, *, deadline: float | None) -> None:
        st = self.state
        if st.me is None:
            return
        started = self.clock.monotonic()
        try:
            actions = list(self.agent.actions(st.observation()))
        except Exception:
            # The fallback for a failing strategy is to change nothing this tick: prices persist
            # and live contracts keep delivering, which is safe.
            self.counters.agent_errors += 1
            log.exception("agent_actions_failed")
            return
        took_ms = (self.clock.monotonic() - started) * 1000.0
        self.counters.decisions += 1
        self.counters.decision_ms_max = max(self.counters.decision_ms_max, took_ms)
        stale = st.phase == c.PHASE_PLAYING and self._contracts_tick < st.tick - 1 and st.tick > 0
        # Orders of an earlier decision that the agent cannot see yet: still unanswered, or accepted
        # after the contracts event it was given was made. Game R1 of the post-mortem: the orders of
        # tick 0 took 425 ms, the decision of tick 1 did not see them and ordered the same again.
        unseen = self._orders_in_flight > 0 or self._contracts_tick < self._orders_visible_from_tick
        if stale or unseen:
            # Our view of live contracts is stale (missed events, or orders it does not show yet):
            # ordering could double supply and cancelling could hit a contract that has become
            # active since. Prices are always safe.
            kept = [a for a in actions if isinstance(a, SetPrice)]
            self.counters.actions_skipped += len(actions) - len(kept)
            if len(kept) != len(actions):
                event(
                    log,
                    logging.WARNING if stale else logging.INFO,
                    "orders_withheld_stale_contracts" if stale else "orders_withheld_unseen_orders",
                    tick=st.tick,
                    contracts_tick=self._contracts_tick,
                    in_flight=self._orders_in_flight,
                )
            actions = kept
        if actions:
            await self._execute(actions, deadline)
        event(
            log, logging.DEBUG, "decided", tick=st.tick, actions=len(actions), decision_ms=round(took_ms, 2)
        )

    async def _execute(self, actions: Sequence[Action], deadline: float | None) -> None:
        """Send everything at once: the whole decision then costs one round trip, not one per
        action, which is what keeps it inside the tick on a slow link.

        The actions of one decision do not depend on each other's outcome: the strategy sizes its
        orders from the cash it has now, not from refunds of the cancellations it asks for. Orders
        are still checked against the running balance first, in the strategy's order of priority,
        so that together they can never ask for more than we hold.
        """
        cancels = [a for a in actions if isinstance(a, CancelContract)]
        prices = [a for a in actions if isinstance(a, SetPrice)]
        available = self.state.balance
        orders: list[SubmitContract] = []
        for a in actions:
            if not isinstance(a, SubmitContract):
                continue
            if a.cost > available:
                self.counters.actions_skipped += 1
                self._record("order", a, "skipped_unaffordable", balance=available)
                continue
            available -= a.cost
            orders.append(a)
        await asyncio.gather(
            *(self._do_cancel(a, deadline) for a in cancels),
            *(self._do_price(a, deadline) for a in prices),
            *(self._do_order(a, deadline) for a in orders),
        )

    def _record(self, kind: str, action: Action, outcome: str, **extra: Any) -> None:
        self.journal.write(
            "action", action=kind, tick=self.state.tick, outcome=outcome, detail=repr(action), **extra
        )

    async def _do_price(self, a: SetPrice, deadline: float | None) -> None:
        st = self.state
        if st.prices.get(a.store_id) == a.price:
            return  # already in force: prices persist until overwritten
        if st.sku is None:
            self.counters.actions_skipped += 1
            return
        try:
            await self.api.set_price(a.store_id, st.sku, a.price, deadline=deadline)
        except DeadlineExceeded:
            self.counters.deadlines_missed += 1
            self._record("price", a, "deadline")
        except ApiError as exc:
            self.counters.actions_rejected += 1
            event(log, logging.WARNING, "price_failed", store_id=a.store_id, price=a.price, error=str(exc))
            self._record("price", a, "failed", error=str(exc))
        else:
            self.counters.actions_sent += 1
            st.note_price_set(a.store_id, a.price)
            self._record("price", a, "ok")

    async def _do_cancel(self, a: CancelContract, deadline: float | None) -> None:
        try:
            await self.api.cancel_contract(a.contract_id, deadline=deadline)
        except DeadlineExceeded:
            self.counters.deadlines_missed += 1
            self._record("cancel", a, "deadline")
        except Conflict as exc:
            self._record("cancel", a, "already_terminal", error=exc.message)  # expired or cancelled meanwhile
        except ApiError as exc:
            self.counters.actions_rejected += 1
            event(log, logging.WARNING, "cancel_failed", contract_id=a.contract_id, error=str(exc))
            self._record("cancel", a, "failed", error=str(exc))
        else:
            self.counters.actions_sent += 1
            self.state.contracts.pop(a.contract_id, None)
            self._record("cancel", a, "ok")

    async def _do_order(self, a: SubmitContract, deadline: float | None) -> None:
        self._orders_in_flight += 1
        try:
            await self._send_order(a, deadline)
        finally:
            self._orders_in_flight -= 1

    def _note_order_may_exist(self) -> None:
        """An order was accepted (or may have been) now: the contracts event of the next tick is
        the first one sure to show it."""
        self._orders_visible_from_tick = max(self._orders_visible_from_tick, self.state.tick + 1)

    async def _send_order(self, a: SubmitContract, deadline: float | None) -> None:
        st = self.state
        try:
            await self.api.submit_contract(
                supplier_id=a.supplier_id,
                store_id=a.store_id,
                quantity_per_tick=a.qty,
                offered_price=a.price,
                duration_ticks=a.duration,
                deadline=deadline,
            )
        except DeadlineExceeded:
            self.counters.deadlines_missed += 1
            self._record("order", a, "deadline")
        except UncertainOutcome as exc:
            # Never resend a payment blindly. Ask the server for the balance; the next contracts
            # event shows whether the contract exists.
            self.counters.uncertain_writes += 1
            self._note_order_may_exist()
            event(log, logging.WARNING, "order_uncertain", error=str(exc), cost=a.cost)
            self._record("order", a, "uncertain", error=str(exc))
            await self._refresh_identity()
        except Rejected as exc:
            self.counters.actions_rejected += 1
            match = _DURATION_LIMIT_RE.search(exc.message)
            if match:
                st.note_duration_limit(int(match.group(1)))
            event(log, logging.WARNING, "order_rejected", error=exc.message, order=repr(a))
            self._record("order", a, "rejected", error=exc.message)
        except ApiError as exc:
            self.counters.actions_rejected += 1
            event(log, logging.WARNING, "order_failed", error=str(exc), order=repr(a))
            self._record("order", a, "failed", error=str(exc))
        else:
            self.counters.actions_sent += 1
            self._note_order_may_exist()
            st.note_spent(a.cost)
            self._record("order", a, "ok")

    # ------------------------------------------------------------------ reporting

    def _counter_summary(self) -> dict[str, Any]:
        k = self.counters
        return {
            "decisions": k.decisions,
            "decision_ms_max": round(k.decision_ms_max, 2),
            "actions_sent": k.actions_sent,
            "actions_rejected": k.actions_rejected,
            "actions_skipped": k.actions_skipped,
            "deadlines_missed": k.deadlines_missed,
            "uncertain_writes": k.uncertain_writes,
            "agent_errors": k.agent_errors,
            # Calls the configured strategy failed on and the fallback strategy answered.
            "strategy_fallbacks": getattr(self.agent, "failures", 0),
            "bids_accepted": k.bids_accepted,
            "bids_refused": k.bids_refused,
            "resyncs": k.resyncs,
            "games_finished": k.games_finished,
        }
