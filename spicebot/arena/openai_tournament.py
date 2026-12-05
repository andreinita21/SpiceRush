"""SpiceBot against the bots OpenAI models proposed (group ``openai_plans``), in the simulator.

A field of 20 at about 500 ticks, as the organizers announced: our two strategies (``enhanced_v2``,
the one in use, and ``adaptive``), the twelve OpenAI plans and six of the arena's challengers.
Three formats: a generated map with SEQUENTIAL and with ZONE_PARALLEL auctions, and the Default map
(24 stores for 20 teams, so some teams get nothing). Uses the arena's fast mode unchanged
(``arena/fastsim.py``); nothing here changes the bot.

    .venv/bin/python -m arena.openai_tournament --games 24 --workers 10
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from arena.fastsim import plan_jobs, play_one, summarize
from spicebot.sim.opponents import all_opponents
from spicebot.sim.opponents.openai_plans import OPPONENTS_V2

V2 = [cls.name for cls in OPPONENTS_V2]
OPENAI = [n for n in all_opponents(("openai_plans",)) if n not in V2]
#: The five strongest round-1 bots, kept in the round-2 field for comparison.
BEST_R1 = ["gpt6_atlas", "sol_zone_pincer", "astra_merchant", "gpt6_vampire", "kelly_bidder"]
OTHERS = ["claude_plan", "gemini_plan", "shark", "monopolist", "kelly_bidder", "zone_average_follower"]


#: The plans aimed at a careful 60%-capped sniper, three copies each (plus two of Atlas): the
#: hardest field these models describe for us.
HOSTILE = {"gpt62_sovereign": 3, "astra_cap_breaker": 3, "gpt6_fortress": 3, "gpt6_vampire": 3,
           "gpt62_blackout": 2, "sol_zone_pincer": 2, "gpt6_atlas": 2}


def roster(field: str = "mixed") -> list[dict[str, Any]]:
    ours = [
        {"kind": "spicebot", "strategy": "enhanced_v2", "label": "SpiceBot enhanced_v2"},
        {"kind": "spicebot", "strategy": "adaptive", "label": "SpiceBot adaptive"},
    ]
    if field == "v2":
        return ours + [{"kind": "opponent", "name": n, "label": n} for n in V2 + BEST_R1]
    if field == "hostile":
        return ours + [{"kind": "opponent", "name": n, "label": n, "count": c} for n, c in HOSTILE.items()]
    return ours + [{"kind": "opponent", "name": n, "label": n} for n in OPENAI + OTHERS]


FORMATS = {
    "generated-seq": {"map": "generated", "auctionStrategy": "SEQUENTIAL"},
    "generated-par": {"map": "generated", "auctionStrategy": "ZONE_PARALLEL"},
    "default-seq": {"map": "default", "auctionStrategy": "SEQUENTIAL"},
}


def render(name: str, summary: dict[str, Any]) -> str:
    lines = [f"\n## {name}: {summary['teams']} echipe, {summary.get('games', '?')} jocuri\n",
             "| Echipă | loc mediu | loc 1 | top 7 | DNQ | avere / buget | cel mai slab | magazine | plătit |",
             "|---|---|---|---|---|---|---|---|---|"]
    for e in summary["entries"]:
        lines.append(
            f"| {e['entry']} | {e['rank']:.1f} | {e['win']:.0%} | {e['top7']:.0%} | {e['dnq']:.0%} | "
            f"{e['nw']:.2f} ± {e['nw_ci']:.2f} | {e['nw_worst']:.2f} | {e['stores']:.2f} | {e['paid']:.0%} |"
        )
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--games", type=int, default=24)
    ap.add_argument("--ticks", type=int, default=500)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--seed", default="openai-20261205")
    ap.add_argument("--format", action="append", choices=sorted(FORMATS))
    ap.add_argument("--field", default="mixed", choices=("mixed", "hostile", "v2"),
                    help="mixed: the 12 round-1 plans and 6 challengers; hostile: copies of the plans aimed at a "
                         "sniper; v2: the 13 round-2 bots and the 5 best of round 1")
    ap.add_argument("--out", default="var/arena/openai")
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {"roster": roster(args.field), "field": args.field, "ticks": args.ticks, "seed": args.seed, "results": {}}
    md = [f"# SpiceBot contra planurilor OpenAI (simulator, câmp {args.field}, {args.ticks} tick-uri, sămânța {args.seed})"]
    for name in args.format or list(FORMATS):
        params = {"playingTicks": args.ticks, "announceLength": False, **FORMATS[name]}
        jobs = plan_jobs(roster(args.field), params, args.games, 1, f"{args.seed}/{name}")
        started = time.perf_counter()
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            records = list(pool.map(play_one, jobs))
        errors = [r["error"] for r in records if r.get("error")]
        summary = summarize(records, roster(args.field), 1)
        summary["games"] = len(records) - len(errors)
        report["results"][name] = {"params": params, "summary": summary, "errors": errors[:3]}
        text = render(name, summary)
        print(text, f"\n({time.perf_counter() - started:.0f} s, {len(errors)} erori)", flush=True)
        md.append(text)
    (out_dir / "summary.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    (out_dir / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
