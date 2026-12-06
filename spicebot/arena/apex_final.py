"""The final live set: the bot under test against the other candidates, on the same live games.

    export ARENA_JAVA=$HOME/.local/opt/sapmachine-jdk-25.0.5.1/bin/java
    .venv/bin/python -m arena.apex_final --tag final-live --snapshot /tmp/apex-final-snap     (about 2 h)
    .venv/bin/python -m arena.apex_final --tag final-live --dry-run                           (the plan only)
    .venv/bin/python -m arena.apex_final --tag final-live --summary                           (the tables again)

Two blocks, every match through the organizers' server with the real runtime (``arena/apex_live.py``):

* **Paired**: every arm plays the same cells with the same ``--pair-seed`` (same map, same server
  settings, the same random choices for every rival), so the games differ only in the focus bot and
  in live timing. The arms' order is rotated from one cell to the next, so that a slow spell of the
  machine does not fall on one arm. Default: the practice map SEQUENTIAL twice, a generated map
  ZONE_PARALLEL, the organizers' Default map, all at 500 ms ticks: 4 games per arm.
* **Safety**, the first arm only: two games with one process, a restart at tick 120 in a parallel
  auction, real time (2,000 ms ticks, 10 s rounds), and the game-13 outage (``--outage a10:60``).

``--snapshot DIR`` plays from a copy of the current commit (``git archive``), so that a bot restarted
during a game, or a change made meanwhile, cannot mix two versions. One server at a time, port 8080
(and 8081 for the outage); run nothing heavy alongside. The paired table says which arm placed
better in each game; with four games it is a safety check and a sanity check, not a measure of
strength (that is the simulator's paired duels).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from arena.core import PROJECT, VAR
from arena.duel import FOCUS

ARMS = {
    "apex": {"kind": "spicebot", "strategy": "apex_predator"},
    "v4": {"kind": "spicebot", "strategy": "enhanced_v4"},
    "v3": {"kind": "spicebot", "strategy": "enhanced_v3"},
}
#: (cell name, apex_live arguments) of the paired block.
PAIRED = [
    ("seq1", ["--format", "sunday-seq", "--ticks", "500", "--tick-ms", "500"]),
    ("par", ["--format", "generated-par", "--ticks", "500", "--tick-ms", "500"]),
    ("seq2", ["--format", "sunday-seq", "--ticks", "500", "--tick-ms", "500"]),
    ("default", ["--format", "default-seq", "--ticks", "500", "--tick-ms", "500"]),
]
#: (cell name, apex_live arguments) of the safety block, played by the first arm only.
SAFETY = [
    ("A-series", ["--format", "sunday-seq", "--rounds", "2", "--keep", "--ticks", "500", "--tick-ms", "500"]),
    ("C-restart", ["--format", "generated-par", "--ticks", "500", "--tick-ms", "500", "--restart-at", "120"]),
    ("O-outage", ["--format", "sunday-seq", "--ticks", "100", "--tick-ms", "500", "--round-s", "4", "--outage", "a10:60"]),
    ("B-realtime", ["--format", "sunday-seq", "--ticks", "500", "--tick-ms", "2000", "--round-s", "10"]),
]
#: Wall time of each cell, minutes, as measured on this machine on 6 December (setup, lobby, auction and
#: 500 ticks; the series pays the setup once).
MINUTES = {"seq1": 6.4, "seq2": 6.4, "par": 5.5, "default": 6, "A-series": 13, "C-restart": 5.5, "O-outage": 4.5,
           "B-realtime": 24.5}
COUNTERS = ("rejected", "deadlines_missed", "late_bids", "late_actions", "ticks_unseen", "fallbacks", "exceptions",
            "uncertain_writes", "http_429", "withheld_stale")


def plan(arms: list[str], seed: str) -> list[tuple[str, str, list[str]]]:
    """(run name, arm, apex_live arguments) in the order they are played."""
    runs = []
    for k, (cell, cell_args) in enumerate(PAIRED):
        order = arms[k % len(arms):] + arms[:k % len(arms)]
        for arm in order:
            runs.append((f"{cell}-{arm}", arm, [*cell_args, "--pair-seed", f"{seed}/{cell}"]))
    for cell, cell_args in SAFETY:
        runs.append((f"{cell}-{arms[0]}", arms[0], cell_args))
    return runs


def snapshot(dest: Path) -> Path:
    """A copy of the current commit to play from; returns its ``spicebot`` directory."""
    repo = PROJECT.parent
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit(f"{dest} is not empty: give a new directory")
    dest.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(["git", "-C", str(repo), "archive", "HEAD", "spicebot"], check=True, capture_output=True)
    subprocess.run(["tar", "-x", "-C", str(dest)], input=archive.stdout, check=True)
    (dest / "game-server" / "target").mkdir(parents=True)
    for jar in (repo / "game-server" / "target").glob("*.jar"):
        (dest / "game-server" / "target" / jar.name).symlink_to(jar)
    (dest / "game-server" / "src").symlink_to(repo / "game-server" / "src")
    commit = subprocess.run(["git", "-C", str(repo), "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    (dest / "COMMIT").write_text(commit.stdout, encoding="utf-8")
    return dest / "spicebot"


def _focus_games(run: Path) -> list[dict[str, Any]]:
    """Rank, score and stores of the focus seat in each game of a run, from its match records."""
    games = []
    for path in sorted((run / "matches").glob("*.json")):
        for g in json.loads(path.read_text(encoding="utf-8")).get("games", []):
            games += [t for t in g.get("teams", []) if t.get("entry") == FOCUS]
    return games


def summary(out: Path, arms: list[str], seed: str) -> str:
    rows: dict[str, dict[str, Any]] = {}
    games: dict[str, list[dict[str, Any]]] = {}
    for name, _, _ in plan(arms, seed):
        rep = out / name / "report.json"
        if rep.exists():
            rows[name] = json.loads(rep.read_text(encoding="utf-8")).get("summary", {})
            games[name] = _focus_games(out / name)
    lines = ["| run | games | rank (mean) | score (mean) | " + " | ".join(COUNTERS) + " | invalid games |",
             "|---|---|---|---|" + "---|" * len(COUNTERS) + "---|"]
    for name, s in rows.items():
        lines.append(f"| {name} | {s.get('games', 0)} | {s.get('rank_mean', '')} | {s.get('score_mean', '')} | "
                     + " | ".join(str(s.get(c, "")) for c in COUNTERS) + f" | {s.get('invalid_games', '')} |")
    lines += ["", "Paired games: rank, score and stores won by each arm on the same game:", "",
              "| cell | " + " | ".join(arms) + " |", "|---|" + "---|" * len(arms)]
    for cell, _ in PAIRED:
        cells = []
        for arm in arms:
            g = games.get(f"{cell}-{arm}") or []
            cells.append("; ".join(f"#{t.get('rank')}, {t.get('score'):,}, {t.get('stores')} st" for t in g) or "-")
        lines.append(f"| {cell} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="The final live set, paired across arms")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--arms", default="apex,v4,v3", help=f"comma-separated, the first is the bot under test: {', '.join(ARMS)}")
    ap.add_argument("--field", default="arena20")
    ap.add_argument("--seed", default="postmortem-live", help="pair seed: the same value plays the same games again")
    ap.add_argument("--snapshot", default=None, help="play from a git-archive copy of HEAD made in this new directory")
    ap.add_argument("--only", default="", help="comma-separated run names to play (default: all)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--summary", action="store_true", help="print the tables of runs already played")
    args = ap.parse_args()
    arms = args.arms.split(",")
    unknown = [a for a in arms if a not in ARMS]
    if unknown:
        raise SystemExit(f"unknown arm(s) {unknown}: one of {', '.join(ARMS)}")
    out = VAR / "apex" / "live" / args.tag
    runs = [r for r in plan(arms, args.seed) if not args.only or r[0] in args.only.split(",")]
    if args.summary:
        print(summary(out, arms, args.seed))
        return 0
    total = sum(MINUTES[name.rsplit("-", 1)[0]] for name, _, _ in runs)
    print(f"{len(runs)} runs, about {total:.0f} min; output in {out}")
    for name, arm, run_args in runs:
        print(f"  {name:22s} {json.dumps(ARMS[arm])} {' '.join(run_args)}")
    if args.dry_run:
        return 0
    cwd = snapshot(Path(args.snapshot)) if args.snapshot else PROJECT
    env = {**os.environ, "PYTHONPATH": "src"}
    out.mkdir(parents=True, exist_ok=True)
    for name, arm, run_args in runs:
        started = time.time()
        cmd = [sys.executable, "-m", "arena.apex_live", "--focus", json.dumps(ARMS[arm]), "--field", args.field,
               "--tag", f"{args.tag}-{name}", "--out", str(out / name), *run_args]
        with (out / f"{name}.log").open("w", encoding="utf-8") as log:
            code = subprocess.run(cmd, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
        print(f"{time.strftime('%H:%M:%S')} {name}: exit {code}, {(time.time() - started) / 60:.1f} min", flush=True)
    print(summary(out, arms, args.seed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
