"""Test-only helpers that play the organizer's role on a LOCAL game server.

The bot itself never uses admin endpoints. These helpers exist so integration tests (and later
the local benchmark runner) can create maps, teams and games on a server started with the
organizers' ``local`` profile.

Defaults below are the public local-development values from the organizers' README; they only
work on a server started with ``-Dspring-boot.run.profiles=local``. Override through the
environment to point the tests elsewhere:

    SPICEBOT_TEST_URL            default http://127.0.0.1:8080
    SPICEBOT_TEST_ADMIN_SECRET   default: the README's local admin secret
"""

from __future__ import annotations

import io
import os
import uuid
import zipfile
from dataclasses import dataclass
from typing import Any

import httpx

URL = os.environ.get("SPICEBOT_TEST_URL", "http://127.0.0.1:8080")
ADMIN_SECRET = os.environ.get("SPICEBOT_TEST_ADMIN_SECRET", "changeme-local")


def server_available() -> bool:
    try:
        return httpx.get(f"{URL}/health", timeout=1.0).status_code == 200
    except httpx.HTTPError:
        return False


@dataclass(frozen=True)
class Team:
    id: int
    name: str
    api_key: str


class Organizer:
    """Thin synchronous wrapper over the admin API."""

    def __init__(self) -> None:
        self._http = httpx.Client(base_url=URL, headers={"X-Admin-Secret": ADMIN_SECRET}, timeout=15.0)

    def close(self) -> None:
        self._http.close()

    def _call(self, method: str, path: str, **kw: Any) -> Any:
        r = self._http.request(method, path, **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"admin {method} {path}: HTTP {r.status_code} {r.text[:300]}")
        return r.json() if r.content else None

    def stop_running_games(self) -> None:
        for g in self._call("GET", "/admin/games"):
            if g["status"] in ("CREATED", "AUCTION", "PLAYING"):
                self._call("POST", f"/admin/game/{g['gameId']}/cancel")

    def create_teams(self, count: int) -> list[Team]:
        """Create fresh random teams; the server returns each generated key exactly once."""
        created = self._call("POST", "/admin/teams/bulk", json={"count": count})
        return [Team(t["id"], t["name"], t["apiKey"]) for t in created]

    def upload_map(
        self,
        *,
        stores: dict[str, int],
        zones: dict[str, tuple[int, list[str]]],
        suppliers: dict[str, tuple[int, int]],
    ) -> int:
        """Upload a map. ``zones``: name -> (population, [store names]); ``suppliers``: name -> (price, capacity).

        Names get a random tag because the server requires globally unique location names.
        """
        tag = uuid.uuid4().hex[:6]

        def n(name: str) -> str:
            return f"{name} {tag}"

        lines = {
            "map.yaml": f"name: it-{tag}\ndescription: integration test map\n",
            "stores.yaml": "stores:\n"
            + "".join(f"  - name: {n(s)}\n    shelfCapacity: {cap}\n" for s, cap in stores.items()),
            "zones.yaml": "zones:\n"
            + "".join(
                f"  - name: {n(z)}\n    population: {pop}\n    stores:\n"
                + "".join(f"      - {n(s)}\n" for s in members)
                for z, (pop, members) in zones.items()
            ),
            "suppliers.yaml": "suppliers:\n"
            + "".join(
                f"  - name: {n(s)}\n    productCategory: PRODUCE\n    qualityTier: STANDARD\n    pricePerUnit: {price}\n    capacityPerTick: {cap}\n"
                for s, (price, cap) in suppliers.items()
            ),
        }
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for name, text in lines.items():
                z.writestr(name, text)
        return self._call(
            "POST", "/admin/map/upload", files={"file": ("map.zip", buf.getvalue(), "application/zip")}
        )["mapId"]

    def new_game(
        self,
        team_ids: list[int],
        *,
        map_id: int | None,
        playing_ticks: int,
        tick_interval_ms: int,
        auction_round_s: int,
        starting_balance: int = 100_000,
        **extra: Any,
    ) -> int:
        body = {
            "name": f"it-{uuid.uuid4().hex[:6]}",
            "tickIntervalMs": tick_interval_ms,
            "playingTicks": playing_ticks,
            "auctionRoundDurationSeconds": auction_round_s,
            "startingBalance": starting_balance,
            "participatingTeamIds": team_ids,
            "mapId": map_id,
            **extra,
        }
        game_id = self._call("POST", "/admin/game/init", json=body)["gameId"]
        self._call("POST", f"/admin/game/{game_id}/publish")
        return game_id

    def start_auction(self, game_id: int) -> None:
        self._call("POST", f"/admin/game/{game_id}/start-auction")

    def cancel(self, game_id: int) -> None:
        self._call("POST", f"/admin/game/{game_id}/cancel")

    def results(self, game_id: int) -> Any:
        return self._call("GET", f"/admin/game/{game_id}/results")
