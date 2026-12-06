"""League tables: our strategies among the arena's models, every team's standing, in the simulator.

    .venv/bin/python -m arena.apex_league --field arena --format sunday40-seq --games 30 --workers 8

Where ``arena/apex_bench.py`` compares two versions of our bot seat for seat, this plays whole
fields and prints where every team ends: mean place, wins, top 3, top 7, games without a store,
net worth in budgets, and how a team ranks over a series of three games scored as in the
competition (teams with a store in every game first, then by total score).

Fields (20 teams each; ``--ours`` says which of our strategies take part, default all three):

* ``arena``   the six Opus rivals, the eight strongest round-2 OpenAI bots, three market fighters;
* ``openai``  the thirteen round-2 OpenAI bots and the five best of round 1 (E40);
* ``strong``  the arena's strongest classic rivals (evaluation set, challengers, development set);
* ``real``    the clones of the practice-server teams (group ``realfield``), when that group exists.
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from arena.core import VAR
from arena.duel import CHALLENGERS, DEV, FIELDS, HOLDOUT
from arena.fastsim import plan_jobs, play_one, summarize

#: Games per series: the competition scores three rounds together.
SERIES = 3

OURS = ("apex_predator", "enhanced_v3", "enhanced_v2")

ARENA = ["opus-apex", "opus-panther", "opus-geno", "opus-alpha", "opus-beta", "opus-gamma",
         "gpt62_apex_v2", "gpt6_atlas_v2", "gpt6_fortress_v2", "gpt6_vampire_v2", "gpt6_hydra",
         "sol_compounder_v2", "sol_capacity_fortress_v2", "gpt62_sovereign_v2",
         "kelly_bidder", "price_warrior", "supply_baron", "monopolist", "shark", "claude_plan"]
OPENAI = ["gpt62_apex_v2", "gpt62_sovereign_v2", "gpt62_blackout_v2", "gpt6_atlas_v2", "gpt6_fortress_v2",
          "gpt6_vampire_v2", "gpt6_hydra", "astra_merchant_v2", "astra_portfolio_breaker", "astra_capacity_raider_v2",
          "sol_compounder_v2", "sol_capacity_fortress_v2", "sol_zone_pincer_v2", "gpt6_atlas", "sol_zone_pincer",
          "astra_merchant", "gpt6_vampire", "kelly_bidder", "price_warrior", "supply_baron"]
STRONG = HOLDOUT + CHALLENGERS + DEV + ["opus-panther"]

FORMATS = {
    "sunday40-seq": {"map": "sunday40", "auctionStrategy": "SEQUENTIAL"},
    "sunday40-par": {"map": "sunday40", "auctionStrategy": "ZONE_PARALLEL"},
    "generated-seq": {"map": "generated", "auctionStrategy": "SEQUENTIAL"},
    "generated-par": {"map": "generated", "auctionStrategy": "ZONE_PARALLEL"},
    "default-seq": {"map": "default", "auctionStrategy": "SEQUENTIAL"},
    "default-par": {"map": "default", "auctionStrategy": "ZONE_PARALLEL"},
}

TEAMS = 20


def roster(field: str, ours: list[str]) -> list[dict[str, Any]]:
    mine = [{"kind": "spicebot", "strategy": s, "label": f"SpiceBot {s}"} for s in ours]
    if field == "real":
        if "real20" not in FIELDS:
            raise SystemExit("terenul `real` are nevoie de grupa `realfield` (FIELDS['real20'])")
        rivals = [dict(e) for e in FIELDS["real20"]]
        seats = sum(int(e.get("count", 1)) for e in rivals)
        while seats + len(mine) > TEAMS and rivals:  # make room for our entries, last rivals first
            last = rivals[-1]
            if int(last.get("count", 1)) > 1:
                last["count"] = int(last["count"]) - 1
            else:
                rivals.pop()
            seats -= 1
        return mine + rivals
    names = {"arena": ARENA, "openai": OPENAI, "strong": STRONG}[field]
    return mine + [{"kind": "opponent", "name": n, "label": n} for n in names[: TEAMS - len(mine)]]


def render(title: str, summary: dict[str, Any]) -> str:
    series = {r["entry"]: r for r in summary.get("series", [])}
    lines = [f"\n## {title}: {summary['teams']} echipe, {summary['games_ok']} jocuri"
             + (f", {summary['games_failed']} eșuate" if summary["games_failed"] else "") + "\n",
             "| Echipă | loc mediu | loc 1 | top 3 | top 7 | DNQ | avere / buget | cel mai slab | plătit | erori | loc în serii de 3 |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for e in summary["entries"]:
        s = series.get(e["entry"])
        in_series = f"{s['rank']:.2f} ({s['win']:.0%} loc 1)" if s else "-"
        lines.append(
            f"| {e['entry']} | {e['rank']:.2f} | {e['win']:.0%} | {e['top3']:.0%} | {e['top7']:.0%} | {e['dnq']:.0%} | "
            f"{e['nw']:.2f} ± {e['nw_ci']:.2f} | {e['nw_worst']:.2f} | {e['paid']:.0%} | {e['errors']} | {in_series} |"
        )
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Clasamentul complet al unui teren, în simulator")
    ap.add_argument("--field", action="append", choices=("arena", "openai", "strong", "real"))
    ap.add_argument("--format", action="append", choices=sorted(FORMATS))
    ap.add_argument("--ours", default=",".join(OURS), help="strategiile noastre din meci, separate prin virgulă")
    ap.add_argument("--games", type=int, default=30, help="jocuri pe celulă (multiplu de 3 pentru serii)")
    ap.add_argument("--ticks", type=int, default=500)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--seed", default="league-dev")
    ap.add_argument("--out", default=None, help="director pentru summary.json și report.md")
    args = ap.parse_args()
    ours = [s for s in args.ours.split(",") if s]
    out_dir = Path(args.out) if args.out else VAR / "apex" / f"league-{time.strftime('%Y%m%d-%H%M%S')}"
    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {"ours": ours, "ticks": args.ticks, "seed": args.seed, "results": {}}
    md = [f"# Clasamente în simulator ({args.ticks} tick-uri, sămânța {args.seed}, ai noștri: {', '.join(ours)})"]
    for field in args.field or ["arena"]:
        entries = roster(field, ours)
        for name in args.format or ["sunday40-seq"]:
            params = {"playingTicks": args.ticks, "announceLength": False, "auctionRoundDurationSeconds": 2,
                      **FORMATS[name]}
            jobs = plan_jobs(entries, params, args.games, SERIES, f"{args.seed}/{field}/{name}")
            started = time.perf_counter()
            with ProcessPoolExecutor(max_workers=args.workers) as pool:
                records = list(pool.map(play_one, jobs))
            errors = [r["error"] for r in records if r.get("error")]
            summary = summarize(records, entries, SERIES)
            summary.pop("games", None)
            report["results"][f"{field}/{name}"] = {"params": params, "summary": summary, "errors": errors[:3]}
            text = render(f"{field} / {name}", summary)
            print(text, f"\n({time.perf_counter() - started:.0f} s)", flush=True)
            md.append(text)
            (out_dir / "summary.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
            (out_dir / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\ndetalii: {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
