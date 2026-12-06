# ruff: noqa
"""Whole games of a real-field line-up (auction and shop, as apex_bench plays them) against the real match.

    PYTHONPATH=src python experiments/realfield/lineup_check.py real20 [--games 4] [--seed realfield-dev] [--workers 2]

The focus seat is played by the bot that sat there in the match (FOCUS below). Per team: final score,
customers at equal ratings, share of the budget paid, mean over the games, against the real team; then the
winner's score and the score of places 1, 4 and 10.
"""
import argparse, os, statistics as st, sys
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, ROOT, os.path.join(ROOT, "src")]

import extract  # noqa: E402
from replay import MATCHES  # noqa: E402
from arena.duel import FIELD_PARAMS, FIELDS, FOCUS  # noqa: E402
from arena.fastsim import expand_roster, play_one  # noqa: E402

LINE_UPS = {
    "real20": ("game12", "sunday40", {"kind": "spicebot", "strategy": "enhanced_v2"}),
    "real13": ("game13", "practice13", {"kind": "opponent", "name": "gpt62_apex_v2"}),
    "real17": ("game17", "practice17", {"kind": "opponent", "name": "gemini_plan"}),
    "real20b": ("game7", "sunday40", {"kind": "spicebot", "strategy": "enhanced_v2"}),
    "realg20": ("game20", "practice20", {"kind": "spicebot", "strategy": "enhanced_v3"}),
}
#: The team whose seat the focus takes (None: an extra team).
FOCUS_TEAM = {"real20": "Byte M3 Pro", "real13": "Byte M3 Pro", "real17": "Byte M3 Pro", "real20b": "Byte M3 Pro", "realg20": None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("field", choices=sorted(LINE_UPS))
    ap.add_argument("--games", type=int, default=4)
    ap.add_argument("--seed", default="realfield-dev")
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()
    match, game_map, focus = LINE_UPS[args.field]
    data = extract.load(os.path.join(ROOT, "battles", "exports", MATCHES[match][0]))
    roster = [{**focus, "label": FOCUS}] + FIELDS[args.field]
    jobs = [{"index": i, "series": 0, "seed": f"{args.seed}/{args.field}/{i}", "map_seed": f"{args.seed}/{game_map}",
             "seats": expand_roster(roster),
             "params": {"map": game_map, "playingTicks": 500, "auctionStrategy": "SEQUENTIAL", "announceLength": False,
                        **FIELD_PARAMS[args.field]}} for i in range(args.games)]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        records = list(pool.map(play_one, jobs))
    errors = [r["error"] for r in records if r["error"]]
    if errors:
        print("errors:", errors[0])
    records = [r for r in records if not r["error"]]
    real = {t["team"]: t for t in data["teams"]}
    label_of = {e.get("label"): e.get("label") for e in FIELDS[args.field]}
    print(f"{args.field} ({match} on {game_map}): {len(records)} whole games, seed '{args.seed}'; focus = {focus}")
    print("rk team             real score -> sim mean (ratio) | sim rank | customers real -> sim | paid % real -> sim")
    for t in data["teams"]:
        team = t["team"]
        name = FOCUS if team == FOCUS_TEAM[args.field] else team
        rows = [row for r in records for row in r["rows"] if row["team"] == name]
        if not rows:
            continue
        score = st.fmean(r["score"] for r in rows)
        cust = sum(s["cust0"] for s in t["stores"])
        paid = sum(s["price"] for s in t["stores"]) / 1000
        print(f"{t['rank']:2d} {team[:16]:16s} {t['score']:9,d} -> {score:9,.0f} ({score / max(1, t['score']):4.2f}) | {st.fmean(r['rank'] for r in rows):4.1f} |"
              f" {cust:4.0f} -> {st.fmean(r['customers'] for r in rows):4.0f} | {paid:3.0f} -> {100 * st.fmean(r['paid'] for r in rows):3.0f}")
    if FOCUS_TEAM[args.field] is None:
        rows = [row for r in records for row in r["rows"] if row["team"] == FOCUS]
        print(f"   focus (extra seat) sim mean {st.fmean(r['score'] for r in rows):9,.0f} | rank {st.fmean(r['rank'] for r in rows):4.1f}")
    scores = sorted((t["score"] for t in data["teams"]), reverse=True)
    for place in (1, 4, 10):
        sim = st.fmean(sorted((row["score"] for row in r["rows"]), reverse=True)[place - 1] for r in records)
        print(f"place {place}: real {scores[place - 1]:9,d}, sim {sim:9,.0f} ({sim / scores[place - 1]:.2f})")


if __name__ == "__main__":
    main()
