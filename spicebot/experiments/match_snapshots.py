"""What every team did in a match one of our bots played, from what that bot's launcher collected.

    .venv/bin/python experiments/match_snapshots.py --run var/remote/<run> [--rounds 921-960]

A launcher started with data collection writes ``snapshots.jsonl`` in the run's folder: the public
state and the leaderboard, every few ticks. The bot's journal holds every auction round it saw on
the stream. Together they give, for each team: the stores it bought and for how much, the
customers its stores drew over the game (zone population shared by the ratings of the owned
stores, the server's own rule), its revenue and its final score. No export of the server is needed,
so the table is there the moment the match ends.

``profit/client`` is what the team earned from its stores (final score, less the cash it had left
after the auction) per customer drawn on average: the measure of how well a shop is run,
whatever was paid for it.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def load_snapshots(path: Path) -> list[dict[str, Any]]:
    out = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def auction_results(journal: Path, first: int | None, last: int | None) -> dict[str, tuple[str | None, int]]:
    """Store name -> (winner, price) of the rounds ``first..last`` (all of them when not given;
    a later round of the same store replaces an earlier one, so the last game in the journal wins)."""
    closed: dict[str, tuple[str | None, int]] = {}
    with open(journal, encoding="utf-8") as fh:
        for line in fh:
            if '"kind":"auction"' not in line:
                continue
            e = json.loads(line)
            if e.get("status") != "CLOSED":
                continue
            if first is not None and not (first <= e["round_id"] <= (last or first)):
                continue
            closed[e["store"]] = (e.get("leader"), int(e.get("high") or 0))
    return closed


def customers(state: dict[str, Any]) -> dict[str, float]:
    """Customers per team at one snapshot: each zone's population shared by the ratings of the
    owned stores that serve it."""
    rating = {s["id"]: float(s.get("rating") or 0.0) for s in state["stores"]}
    owner = {s["id"]: s.get("owner") for s in state["stores"]}
    out: dict[str, float] = {}
    for zone in state["zones"]:
        owned = [sid for sid in zone["storeIds"] if owner.get(sid)]
        total = sum(rating[sid] for sid in owned)
        if total <= 0:
            continue
        for sid in owned:
            out[owner[sid]] = out.get(owner[sid], 0.0) + zone["population"] * rating[sid] / total
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True, help="the launcher's folder of one bot (var/remote/<run>)")
    ap.add_argument("--rounds", default="", help="first-last round id of the auction in the journal")
    ap.add_argument("--mark", default="", help="team names to mark with a star, separated by ';'")
    args = ap.parse_args()
    run = Path(args.run)
    snaps = load_snapshots(run / "snapshots.jsonl")
    journals = sorted((run / "journal").glob("*.jsonl"))
    first = last = None
    if args.rounds:
        first, last = (int(x) for x in args.rounds.split("-"))
    sold = auction_results(journals[-1], first, last) if journals else {}
    marks = {t for t in args.mark.split(";") if t}

    playing = [s for s in snaps if (s.get("state") or {}).get("phase") in ("PLAYING", "FINISHED") and s.get("leaderboard")]
    if not playing:
        print("niciun instantaneu din faza de joc")
        return 1
    # The last game in the file: ticks fall back to 0 when a new game starts.
    start = 0
    for i in range(1, len(playing)):
        if playing[i]["state"]["tick"] < playing[i - 1]["state"]["tick"]:
            start = i
    playing = playing[start:]
    final = playing[-1]
    state = final["state"]
    zones_of: dict[int, int] = {}
    for zone in state["zones"]:
        for sid in zone["storeIds"]:
            zones_of[sid] = zones_of.get(sid, 0) + 1
    by_team: dict[str, list[dict[str, Any]]] = {}
    for s in state["stores"]:
        if s.get("owner"):
            by_team.setdefault(s["owner"], []).append(s)

    mean_customers: dict[str, float] = {}
    for snap in playing:
        for team, n in customers(snap["state"]).items():
            mean_customers[team] = mean_customers.get(team, 0.0) + n / len(playing)
    last_customers = customers(state)
    starting = state["auctionSettings"]["startingBalance"]

    print(f"{run.name}: tick {state['tick']} ({state['phase']}), {len(playing)} instantanee, {len(final['leaderboard'])} echipe")
    print(f"{'loc':>3} {'echipa':22s} {'scor':>10} {'venituri':>10} {'plătit':>7} {'clienți med':>11} {'final':>6} "
          f"{'profit/client':>13} {'venit/client':>12}  magazine (zone, preț, rating final)")
    for rank, row in enumerate(sorted(final["leaderboard"], key=lambda r: -r["score"]), 1):
        team = row["teamName"]
        stores = by_team.get(team, [])
        paid = sum(sold.get(s["name"], (None, 0))[1] for s in stores if sold.get(s["name"], (None, 0))[0] == team)
        mean = mean_customers.get(team, 0.0)
        profit = row["score"] - (starting - paid)
        text = ", ".join(
            f"{s['name'].replace('Outpost ', 'O')} ({zones_of.get(s['id'], 0)}z, "
            f"{sold.get(s['name'], (None, 0))[1]:,}, {float(s.get('rating') or 0):.2f})"
            for s in stores
        )
        star = "*" if team in marks else " "
        print(f"{rank:3d}{star}{team[:22]:22s} {row['score']:10,d} {row.get('totalRevenue', 0):10,d} {paid:7,d} {mean:11.1f} "
              f"{last_customers.get(team, 0.0):6.0f} {profit / mean if mean else 0:13,.0f} "
              f"{row.get('totalRevenue', 0) / mean if mean else 0:12,.0f}  {text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
