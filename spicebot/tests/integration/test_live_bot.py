"""The whole bot (stream + client + state + baseline strategy) plays a short game on the real server.

Run with the server up:  uv run pytest -m integration
"""

from __future__ import annotations

import asyncio

import pytest

from conftest import make_settings
from spicebot.core.model import Observation
from spicebot.runtime.bot import LiveBot
from spicebot.strategy.registry import make_agent
from spicebot.tools.local_organizer import URL, Organizer, server_available

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not server_available(), reason=f"no game server at {URL}"),
]

START = 100_000


def test_bot_plays_a_complete_game_unattended() -> None:
    org = Organizer()
    org.stop_running_games()
    us, idle = org.create_teams(2)
    map_id = org.upload_map(
        stores={"North Post": 300, "South Post": 200, "East Post": 250},
        zones={"Upper": (300, ["North Post", "East Post"]), "Lower": (200, ["South Post", "East Post"])},
        suppliers={"Cheap Drill": (10, 400), "Dear Drill": (14, 900)},
    )
    game_id = org.new_game(
        [us.id, idle.id],
        map_id=map_id,
        playing_ticks=30,
        tick_interval_ms=500,
        auction_round_s=2,
        startingBalance=START,
    )
    settings = make_settings(
        {"lifecycle": {"forever": False, "state_poll_s": 0.5}, "runtime": {"journal": False}},
        env={"SPICEBOT_URL": URL, "SPICEBOT_API_KEY": us.api_key},
    )

    async def play() -> tuple[LiveBot, Observation]:
        bot = LiveBot(settings, make_agent(settings))
        task = asyncio.ensure_future(bot.run())
        await asyncio.sleep(2.0)  # the bot identifies and connects in the lobby, like on competition day
        lobby = bot.state.observation()  # what it knows before any auction round
        org.start_auction(game_id)
        await asyncio.wait_for(task, timeout=90)
        return bot, lobby

    try:
        bot, lobby = asyncio.run(play())
        results = org.results(game_id)
    finally:
        org.close()

    # The whole map is known before the first round, although it has no geometry: the server lists
    # every zone's stores in the game state (organizers' change of 2026-12-04).
    assert len(lobby.stores) == 3 and all(s.zone_ids for s in lobby.stores.values())
    assert all(z.complete for z in lobby.zones.values())
    # The uploaded map's names carry a suffix that makes them unique on the server.
    serves = {s.name.split(" Post")[0]: len(s.zone_ids or ()) for s in lobby.stores.values()}
    assert serves == {"North": 1, "South": 1, "East": 2}

    k = bot.counters
    assert k.games_finished == 1 and len(k.results) == 1
    result = k.results[0]
    assert result["classification"] is None and result["rank"] == 1 and result["tick"] == 30
    ours = next(s for s in results["standings"] if s["teamName"] == us.name)
    assert ours["ownedStores"] == 2  # the cap; the rival never bids
    assert ours["finalScore"] == result["score"] > START  # paid for stores and still ended ahead
    assert ours["totalRevenue"] > 0
    # Operational cleanliness: nothing rejected, nothing late, nothing uncertain, no strategy error.
    assert (k.actions_rejected, k.deadlines_missed, k.uncertain_writes, k.agent_errors) == (0, 0, 0, 0)
    assert k.bids_accepted == 2 and k.actions_sent > 0
    # What the bot discovered rather than assumed.
    assert (
        bot.state.max_contract_duration == 3
        and bot.state.playing_ticks == 30
        and not bot.state.playing_ticks_exact
    )
    stats = bot.api.stats()
    assert stats["breaker"]["state"] == "closed" and stats["counts"].get("http_429", 0) == 0
