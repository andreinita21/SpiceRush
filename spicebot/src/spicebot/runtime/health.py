"""Pre-flight check against a game server.

Answers, before a round starts: is the key accepted, which phase are we in, what does the world
look like, how far away is the server (latency, clock offset) and does the event stream work.
It only reads; it never bids, prices or contracts.

Opening the stream replaces any other stream using the same key, so never run this while the
bot itself is connected (pass ``check_stream=False`` in that case).
"""

from __future__ import annotations

import asyncio
from typing import Any

from spicebot.api import contract as c
from spicebot.api.client import ApiClient
from spicebot.api.errors import ApiError, SchemaError
from spicebot.api.sse import EventStream, StreamEvent
from spicebot.config import Settings


async def _check(report: dict[str, Any], name: str, coro: Any) -> Any:
    try:
        value = await coro
    except (ApiError, SchemaError) as exc:
        report["checks"][name] = {"ok": False, "error": str(exc)}
        return None
    report["checks"][name] = {"ok": True}
    return value


async def _first_tick(stream: EventStream, timeout_s: float) -> dict[str, Any]:
    async def read() -> dict[str, Any]:
        names: list[str] = []
        async for item in stream:
            if isinstance(item, StreamEvent):
                names.append(item.name)
                if item.name == c.EVENT_TICK and isinstance(item.data, dict):
                    return {
                        "ok": True,
                        "phase": item.data.get("phase"),
                        "tick": item.data.get("tick"),
                        "first_events": names,
                    }
        return {"ok": False, "error": "stream ended before a tick snapshot"}

    try:
        return await asyncio.wait_for(read(), timeout_s)
    except TimeoutError:
        return {"ok": False, "error": f"no tick snapshot within {timeout_s:g}s"}
    except ApiError as exc:
        return {"ok": False, "error": str(exc)}


async def smoke_check(
    settings: Settings, *, latency_samples: int = 10, check_stream: bool = True, stream_timeout_s: float = 8.0
) -> dict[str, Any]:
    """Run all checks and return a JSON-serialisable report with an overall ``ok`` flag."""
    report: dict[str, Any] = {"profile": settings.profile, "server": settings.server.base_url, "checks": {}}
    async with ApiClient(settings) as api:
        me = await _check(report, "identify", api.get_me())
        if me is not None:
            report["team"] = {"name": me.team_name, "display_name": me.display_name, "balance": me.balance}
        state = await _check(report, "game_state", api.get_state())
        if state is not None:
            owned = sum(1 for s in state.stores if s.owner)
            report["game"] = {
                "phase": state.phase,
                "tick": state.tick,
                "name": state.game_name,
                "map_id": state.map_id,
                "stores": len(state.stores),
                "stores_owned": owned,
                "zones": len(state.zones),
                # Whether the state lists every zone's stores: the whole map is then known before
                # the auction, even without map geometry.
                "zone_stores_published": bool(state.zones)
                and all(z.store_ids is not None for z in state.zones),
                "population": sum(z.population for z in state.zones),
                "lobby_teams": None if state.lobby_teams is None else len(state.lobby_teams),
                "lobby_connected": None
                if state.lobby_teams is None
                else sum(t.connected for t in state.lobby_teams),
            }
            if state.auction is not None:
                a = state.auction
                report["auction_settings"] = {
                    "starting_balance": a.starting_balance,
                    "round_duration_s": a.round_duration_s,
                    "poll_interval_ms": a.poll_interval_ms,
                    "bid_cooldown_ms": a.bid_cooldown_ms,
                    "max_stores_per_team": a.max_stores_per_team,
                    "min_bid": a.min_bid,
                    "max_bid": a.max_bid,
                }
                teams = len(state.lobby_teams) if state.lobby_teams else None
                if teams:
                    slots = teams * a.max_stores_per_team
                    # > 1 means more stores than the teams can hold together; < 1 means some team must go without.
                    report["game"]["stores_per_team_slot"] = round(len(state.stores) / slots, 2)
            else:
                report["checks"]["game_state"] = {
                    "ok": False,
                    "error": "auctionSettings missing from /game/state",
                }
        suppliers = await _check(report, "suppliers", api.get_suppliers())
        if suppliers:
            prices = [s.price_per_unit for s in suppliers]
            report["suppliers"] = {
                "count": len(suppliers),
                "min_price": min(prices),
                "max_price": max(prices),
                "mean_price": round(sum(prices) / len(prices), 3),
                "capacity_per_tick": sum(s.capacity_per_tick for s in suppliers),
                "used_capacity": sum(s.used_capacity for s in suppliers),
                "products": sorted({"/".join(s.sku) for s in suppliers}),
            }
        game_map = await _check(report, "map", api.get_map())
        if game_map is not None:
            report["map"] = {
                "map_id": game_map.map_id,
                "zone_membership_available": game_map.store_zones is not None,
            }
        for _ in range(max(0, latency_samples)):
            try:
                await api.get_state()
            except (ApiError, SchemaError):
                break
        stats = api.stats()
        report["latency"] = stats["latency"].get(c.ROUTE_STATE)
        report["clock_offset_ms"] = stats["clock_offset_ms"]
        report["http_counts"] = stats["counts"]
    if check_stream:
        stream = EventStream(settings)
        try:
            report["checks"]["stream"] = await _first_tick(stream, stream_timeout_s)
        finally:
            await stream.aclose()
    report["ok"] = all(v.get("ok") for v in report["checks"].values())
    return report
