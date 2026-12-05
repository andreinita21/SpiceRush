"""Live comparison of bot runs started by arena/remote.py, from their own files only.

    .venv/bin/python experiments/remote_live.py var/remote/<run A> var/remote/<run B>

Per run: phase, auction (rounds seen, our bids, stores won with customers at equal ratings), and
during play: tick, balance, score and rank from the sampler's leaderboard, ratings of our stores,
contract lengths, warnings. Then the field: customers and auction spend per team.
"""

from __future__ import annotations

import collections
import contextlib
import glob
import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAP = json.loads((ROOT / "arena" / "maps" / "sunday40.json").read_text())
NAME = {s["name"]: s["id"] for s in MAP["stores"]}
ZONES = {z["id"]: z for z in MAP["zones"]}
SZ: dict[int, list[int]] = collections.defaultdict(list)
for _z in MAP["zones"]:
    for _s in _z["stores"]:
        SZ[_s].append(_z["id"])


def load(run: str) -> dict:
    files = sorted(glob.glob(f"{run}/journal/*.jsonl"))
    ev = [json.loads(line) for line in Path(files[-1]).read_text(encoding="utf-8").splitlines()] if files else []
    # only the game in progress: everything after the last game_finished
    last = max((i for i, e in enumerate(ev) if e.get("kind") == "game_finished"), default=-1)
    cur = ev[last + 1 :] if any(e.get("kind") in ("auction", "tick") for e in ev[last + 1 :]) else ev
    snaps = []
    p = Path(run) / "snapshots.jsonl"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            with contextlib.suppress(ValueError):
                snaps.append(json.loads(line))
    out = Path(run) / "bot.out"
    log = out.read_text(encoding="utf-8", errors="replace") if out.exists() else ""
    team = (re.findall(r'identified team="([^"]+)"', log) or [None])[-1]
    return {"run": run, "ev": cur, "snaps": snaps, "team": team, "log": log,
            "strategy": run.rstrip("/").split("-")[-1] if "-" in run else "?"}


def owners(ev: list[dict]) -> tuple[dict[int, str], dict[int, int], int]:
    rounds: dict = {}
    for e in ev:
        if e.get("kind") == "auction":
            rounds[e.get("round_id")] = e
    owner, price = {}, {}
    for r in rounds.values():
        if r.get("status") == "CLOSED" and r.get("outcome") in ("HIGH_BIDDER", "FALLBACK") and r.get("store") in NAME:
            owner[NAME[r["store"]]] = r["leader"]
            price[NAME[r["store"]]] = r.get("high") or 0
    return owner, price, len(rounds)


def cust(store: int, owner: dict[int, str]) -> float:
    return sum(ZONES[z]["population"] / max(1, sum(1 for x in ZONES[z]["stores"] if x in owner)) for z in SZ[store])


def main() -> int:
    runs = [load(r) for r in sys.argv[1:]]
    for r in runs:
        ev, me = r["ev"], r["team"]
        owner, price, n_rounds = owners(ev)
        bids = [e for e in ev if e.get("kind") == "bid"]
        ticks = [e for e in ev if e.get("kind") == "tick"]
        fin = [e for e in ev if e.get("kind") == "game_finished"]
        mine = [s for s, o in owner.items() if o == me]
        print(f"\n=== {r['strategy']} = {me}  ({r['run']})")
        print(f"licitație: {n_rounds} runde văzute, {len(owner)} vândute | oferte {sum(bool(b.get('accepted')) for b in bids)} acceptate, "
              f"{sum(not b.get('accepted') for b in bids)} refuzate")
        for b in bids:
            print(f"   ofertă {b.get('store')}: {b.get('amount'):,} (vizibil {b.get('high_bid'):,}) -> {'acceptată' if b.get('accepted') else b.get('code')}")
        for s in mine:
            z = ", ".join(f"{ZONES[x]['name']} {ZONES[x]['population']}/{sum(1 for y in ZONES[x]['stores'] if y in owner)}" for x in SZ[s])
            print(f"   magazin Outpost {s:02d}: {price[s]:,}, {cust(s, owner):.0f} clienți ({z})")
        if mine:
            print(f"   total: {sum(price[s] for s in mine):,} plătit, {sum(cust(s, owner) for s in mine):.0f} clienți")
        if ticks:
            t = ticks[-1]
            dt = (ticks[-1]["t"] - ticks[0]["t"]) / max(1, ticks[-1]["tick"] - ticks[0]["tick"])
            print(f"joc: tick {t['tick']} ({dt:.1f} s/tick), sold {t['balance']:,}")
            marks = [x for x in ticks if x["tick"] in (1, 10, 30, 60, 100, 150, 200, 300, 400, 499)]
            print("   sold pe tick: " + ", ".join(f"t{x['tick']}={x['balance']:,}" for x in marks))
        durs: dict[int, list[int]] = collections.defaultdict(list)
        acts = collections.Counter()
        tick = 0
        for e in ev:
            if e.get("kind") == "tick":
                tick = e["tick"]
            elif e.get("kind") == "action":
                acts[(e["action"], e["outcome"])] += 1
                m = re.search(r"duration=(\d+)", e.get("detail", "")) if e["action"] == "order" else None
                if m:
                    durs[e.get("tick", tick)].append(int(m[1]))
        if durs:
            def med(a: int, b: int, durs: dict[int, list[int]] = durs) -> str:
                x = [d for t in range(a, b + 1) for d in durs.get(t, [])]
                return f"{len(x)}x D{statistics.median(x):.0f}" if x else "-"
            print("   contracte (număr x durată mediană): " + ", ".join(f"t{a}-{b}: {med(a, b)}" for a, b in ((0, 10), (11, 30), (31, 60), (61, 150), (151, 300), (301, 500))))
            print("   acțiuni: " + ", ".join(f"{a}:{o}={n}" for (a, o), n in sorted(acts.items())))
        # sampler: full leaderboard and our ratings
        boards = [s for s in r["snaps"] if isinstance(s.get("leaderboard"), list) and s["leaderboard"]]
        if boards and ticks:
            lb = boards[-1]["leaderboard"]
            rows = sorted(lb, key=lambda x: -(x.get("score") or 0))
            pos = next((i for i, x in enumerate(rows, 1) if x.get("teamName") == me), None)
            mine_row = next((x for x in rows if x.get("teamName") == me), {})
            st = boards[-1].get("state") or {}
            print(f"   clasament complet (tick {st.get('tick')}): locul {pos} din {len(rows)}, scor {mine_row.get('score'):,}; lider {rows[0].get('teamName')} {rows[0].get('score'):,}")
            ratings = {x["name"]: x.get("rating") for x in st.get("stores", []) if x.get("owner") == me}
            if ratings:
                print("   rating magazine: " + ", ".join(f"{k} {v:.2f}" for k, v in ratings.items()))
        warn = [line for line in r["log"].splitlines() if " WARNING " in line or " ERROR " in line]
        print(f"   avertismente/erori în log: {len(warn)}" + (f" (ultimul: {warn[-1][:150]})" if warn else ""))
        for f in fin:
            print(f"   TERMINAT: locul {f.get('rank')}/{f.get('teams')}, scor {f.get('score'):,}, {f.get('classification') or ''}")
    # the field, from the first run that has auction data
    for r in runs:
        owner, price, _ = owners(r["ev"])
        if owner:
            team = collections.defaultdict(lambda: [0.0, 0, 0])
            for s, o in owner.items():
                team[o][0] += cust(s, owner)
                team[o][1] += price[s]
                team[o][2] += 1
            ours = {x["team"] for x in runs}
            print(f"\n=== Terenul după licitație: {len(owner)} magazine vândute, {len(team)} echipe cu magazin")
            for i, (o, (c, p, n)) in enumerate(sorted(team.items(), key=lambda x: -x[1][0]), 1):
                print(f"{i:2d} {o[:28]:28s} {c:5.0f} clienți  {p:7,d} plătit  {n} mag{'   <== NOI' if o in ours else ''}")
            break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
