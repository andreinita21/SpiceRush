"""Red-team acceptance suite: the confirmed attacks against a bot, one line each, in one command.

    PYTHONPATH=src:. .venv/bin/python -m arena.hostile_acceptance --seed <prefix> \\
        [--focus '{"kind": "spicebot", "strategy": "apex_predator"}'] [--workers 2] [--scale 1]

Every cell plays the same games twice or more (arena/hostile_probe.py): with the ordinary line-up, and with
the attackers in the seats of its weakest rivals; the focus seat holds the bot under test. The attackers'
model of their target (``REDTEAM_SHADOW``, sim/opponents/hostile.py) is set to the focus's strategy, as
shipped (a spec's ``set`` or ``modules`` are not modelled: the line says so). One line per attack:

* the share of games in which the focus ends with one store, and with none (DNQ), for the attack and for the
  same games without it;
* the paired change against the same games without the attack, with its 95% interval and the count
  worse / better: of the final score for cells of whole games, of the customers bought for cells that play
  the auction alone (a customer is worth about 4,700 credits of score over 500 ticks: docs/apex/auction.md);
* the attackers' own stores, and whether any ended without one.

The cells are the attacks confirmed in docs/apex/redteam.md (A1-A3, C1, R):

* ``second-slot``: Sunday40, sequential, ``arena20``; no attacker (the one-store rate of A1), one closer, three
  closers (A2); the auction alone.
* ``zone-arena``, ``zone-real``: two dumpers and the predator (C1, R), 500 ticks, in ``arena20`` and in the clones
  of practice game 12 (``real20``, 10 s rounds); whole games.
* ``deniers-seq``, ``deniers-par``: the Default map (24 stores for 20 teams), two deniers in the sequential
  auction, four in ZONE_PARALLEL (A3); the auction alone.

Cost at ``--scale 1``: about 2,400 worker-seconds on a loaded 16-core machine (20 minutes with 2 workers).
Seeds: ``<prefix>/<cell>/...``; the same prefix gives the same games, so two bots can be compared line by line.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from arena.core import VAR, dumps, merged_params
from arena.duel import FIELDS, FOCUS
from arena.hostile_probe import AUCTIONS, HOSTILE_PREFIX, run
from spicebot.sim.opponents.hostile import SHADOW_ENV

#: Rounds of the practice server (the real-field clones time their bids against it), and of the arena.
REAL_ROUND_S = 10
ARENA_ROUND_S = 2


@dataclass(frozen=True)
class Cell:
    name: str
    base: str
    attacks: tuple[tuple[str, str], ...]  # (label, line-up)
    game_map: str
    auction: str
    ticks: int
    games: int
    auction_only: bool
    round_s: int = ARENA_ROUND_S


CELLS: tuple[Cell, ...] = (
    Cell("second-slot", "arena20", (("closer x1", "hostile_closer19"), ("closer x3", "hostile_closer3_19")),
         "sunday40", "seq", 500, 20, True),
    Cell("zone-arena", "arena20", (("2 dumpers", "hostile_zone2_19"), ("predator", "hostile_predator19")),
         "sunday40", "seq", 500, 6, False),
    Cell("zone-real", "real20", (("2 dumpers", "hostile_zone2_real20"), ("predator", "hostile_predator_real20")),
         "sunday40", "seq", 500, 8, False, REAL_ROUND_S),
    Cell("deniers-seq", "arena20", (("2 deniers", "hostile_coalition2_19"),), "default", "seq", 500, 24, True),
    Cell("deniers-par", "arena20", (("4 deniers", "hostile_coalition19"),), "default", "par", 500, 16, True),
)


def _ci(values: list[float]) -> tuple[float, float]:
    if not values:
        return math.nan, math.nan
    mean = statistics.fmean(values)
    return mean, (1.96 * statistics.stdev(values) / math.sqrt(len(values)) if len(values) > 1 else math.nan)


def focus_outcomes(record: dict[str, Any]) -> dict[str, float] | None:
    """(stores, dnq, value) of the focus in one record of the probe: value is the final score of a whole
    game, the customers bought in an auction played alone. ``None`` for a failed game."""
    if record.get("error"):
        return None
    if "teams" in record:  # the auction alone
        mine = record["teams"][FOCUS]
        return {"stores": mine["stores"], "dnq": float(mine["stores"] == 0), "value": mine["customers"]}
    row = next(r for r in record["rows"] if r["team"] == FOCUS)
    return {"stores": row["stores"], "dnq": float(bool(row["dnq"])), "value": row["score"]}


def attacker_outcomes(record: dict[str, Any]) -> list[int]:
    """Stores of every hostile team in one record."""
    if record.get("error"):
        return []
    if "teams" in record:
        return [v["stores"] for t, v in record["teams"].items() if t.startswith(HOSTILE_PREFIX)]
    return [r["stores"] for r in record["rows"] if r["team"].startswith(HOSTILE_PREFIX)]


def summarize_cell(cell: Cell, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One summary per arm of the cell: the base first, then each attack paired against it."""
    by: dict[str, dict[int, dict[str, Any]]] = {}
    for r in records:
        by.setdefault(r["arm"], {})[r["index"]] = r
    base = {i: focus_outcomes(r) for i, r in by.get(cell.base, {}).items()}
    out = []
    for label, arm in (("no attacker", cell.base), *cell.attacks):
        games = {i: focus_outcomes(r) for i, r in by.get(arm, {}).items()}
        ok = {i: g for i, g in games.items() if g is not None}
        entry: dict[str, Any] = {
            "cell": cell.name, "attack": label, "line_up": arm, "games": len(ok), "failed": len(games) - len(ok),
            "one_store": sum(g["stores"] == 1 for g in ok.values()), "dnq": int(sum(g["dnq"] for g in ok.values())),
            "measure": "customers" if cell.auction_only else "score",
            "mean": statistics.fmean(g["value"] for g in ok.values()) if ok else math.nan,
        }
        if arm != cell.base:
            common = [i for i in ok if base.get(i) is not None]
            diffs = [ok[i]["value"] - base[i]["value"] for i in common]  # type: ignore[index]
            ratios = [ok[i]["value"] / base[i]["value"] - 1 for i in common if base[i]["value"]]  # type: ignore[index]
            entry["change"], entry["change_ci"] = _ci(diffs)
            entry["ratio"], entry["ratio_ci"] = _ci(ratios)
            entry["worse"] = sum(d < 0 for d in diffs)
            entry["better"] = sum(d > 0 for d in diffs)
            stores = [s for i in by.get(arm, {}) for s in attacker_outcomes(by[arm][i])]
            entry["attacker_stores"] = statistics.fmean(stores) if stores else math.nan
            entry["attacker_storeless"] = sum(s == 0 for s in stores)
        out.append(entry)
    return out


def render_line(e: dict[str, Any]) -> str:
    n = e["games"]
    head = (f"{e['cell']:12s} {e['attack']:12s} n={n:3d}  one store {e['one_store']:2d}/{n:<3d} "
            f"DNQ {e['dnq']:2d}/{n:<3d}")
    if e["attack"] == "no attacker":
        unit = f"{e['mean']:,.0f} customers" if e["measure"] == "customers" else f"score {e['mean']:,.0f}"
        tail = f"  ({unit})"
    elif e["measure"] == "customers":
        tail = (f"  customers {e['change']:+7.1f} ± {e['change_ci']:5.1f} ({100 * e['ratio']:+5.1f}% ± "
                f"{100 * e['ratio_ci']:4.1f}%)  worse/better {e['worse']}/{e['better']}")
    else:
        tail = (f"  score {100 * e['ratio']:+6.1f}% ± {100 * e['ratio_ci']:4.1f}%  "
                f"worse/better {e['worse']}/{e['better']}")
    if e["attack"] != "no attacker":
        tail += f"  attackers {e['attacker_stores']:.2f} stores"
        if e["attacker_storeless"]:
            tail += f", {e['attacker_storeless']} without one"
    if e["failed"]:
        tail += f"  FAILED GAMES {e['failed']}"
    return head + tail


def cell_jobs(cell: Cell, scale: float) -> int:
    return max(2, round(cell.games * scale))


def main() -> int:
    ap = argparse.ArgumentParser(description="Red-team acceptance suite: the confirmed attacks, one line each")
    ap.add_argument("--seed", required=True, help="seed prefix (the same prefix gives the same games)")
    ap.add_argument("--focus", default='{"kind": "spicebot", "strategy": "apex_predator"}')
    ap.add_argument("--shadow", default=None, help="strategy the attackers model (default: the focus's)")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--scale", type=float, default=1.0, help="multiplies the games of every cell")
    ap.add_argument("--cells", default=",".join(c.name for c in CELLS), help="cells to play, comma-separated")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    focus = json.loads(args.focus)
    shadow = args.shadow or (focus.get("strategy") if focus.get("kind") == "spicebot" else None)
    if shadow:
        os.environ[SHADOW_ENV] = shadow  # the workers inherit it: the attackers model the bot under test
    wanted = [c for c in CELLS if c.name in set(args.cells.split(","))]
    for cell in wanted:
        for arm in (cell.base, *(a for _, a in cell.attacks)):
            if arm not in FIELDS:
                raise SystemExit(f"unknown line-up {arm}")
    started = time.time()
    print(f"red-team acceptance, focus {dumps(focus)}, attackers' model {shadow or 'enhanced_v3'}, seed {args.seed}"
          + ("" if not ({"set", "modules"} & set(focus)) else "  (the model ignores the spec's set/modules)"))
    summaries, records_all = [], {}
    for cell in wanted:
        params = merged_params({"map": cell.game_map, "playingTicks": cell.ticks, "auctionStrategy": AUCTIONS[cell.auction],
                                "announceLength": False, "auctionRoundDurationSeconds": cell.round_s})
        t0 = time.time()
        records = run(focus, [cell.base, *(a for _, a in cell.attacks)], params, cell_jobs(cell, args.scale),
                      f"{args.seed}/{cell.name}", args.workers, [], auction_only=cell.auction_only)
        records_all[cell.name] = records
        what = "auction only" if cell.auction_only else f"{cell.ticks} ticks"
        print(f"-- {cell.name}: {cell.base}:{cell.game_map}:{cell.auction}, {what} ({time.time() - t0:.0f} s)")
        for entry in summarize_cell(cell, records):
            summaries.append(entry)
            print(render_line(entry), flush=True)
    print(f"({time.time() - started:.0f} s, {args.workers} workers)")
    out = Path(args.out) if args.out else VAR / "redteam" / f"acceptance-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps({"args": vars(args), "shadow": shadow, "summary": summaries, "records": records_all}),
                   encoding="utf-8")
    print(f"details: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
