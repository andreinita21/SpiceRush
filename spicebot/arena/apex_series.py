"""Series of rounds played by one agent object, as in the competition (three rounds, scores summed).

    .venv/bin/python -m arena.apex_series --b '{"kind":"spicebot","strategy":"apex_predator"}' --series 8

On a real server the bot builds its strategy once and plays every round with the same object
(``runtime/bot.py``), so whatever the strategy remembers is still there when the next round starts.
That is a risk (state of the previous round that was not reset) and an opportunity (what the
previous round taught about the map and the rivals). ``arena/duel.py`` builds a fresh agent for
every game and shows neither.

Here a series is ``--rounds`` games on the same map with the same rivals. Each arm plays it in the
focus seat, on exactly the same games as the other arm; an arm listed in ``--keep`` (default: both)
keeps its agent object from one round to the next, the other gets a fresh one every round. Two
uses:

* ``--a X --b X --keep b``: a kept object against fresh ones, for a strategy that carries nothing
  over. Every game must come out identical; a difference is state that was not reset.
* ``--a OLD --b NEW``: the paired result round by round and over the series. A strategy that
  learns from one round to the next shows a ratio that grows from round 1 to round 3.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import arena.fastsim as fastsim
from arena.apex_bench import AUCTIONS, FIELDS, SCENARIOS, _cells, _split
from arena.core import VAR, base_settings, dumps, merged_params, validate_spec
from arena.duel import FOCUS

_KEPT: dict[str, Any] = {}
_build = fastsim.build_agent


def _keeping_build(spec: dict[str, Any], *args: Any, **kwargs: Any) -> Any:
    key = spec.get("keep")
    if key is None:
        return _build(spec, *args, **kwargs)
    if key not in _KEPT:
        _KEPT[key] = _build({k: v for k, v in spec.items() if k != "keep"}, *args, **kwargs)
    return _KEPT[key]


def _series(job: dict[str, Any]) -> dict[str, Any]:
    """One series for both arms, in a worker process."""
    fastsim.build_agent = _keeping_build
    out: dict[str, Any] = {"index": job["index"]}
    for arm in ("a", "b"):
        _KEPT.clear()
        rounds = []
        for r in range(job["rounds"]):
            spec = dict(job[arm])
            if arm in job["keep"]:
                spec["keep"] = arm
            seats = [dict(s) for s in job["seats"]]
            for s in seats:
                if s["entry"] == FOCUS:
                    s["spec"] = spec
            rec = fastsim.play_one({"index": r, "series": job["index"], "seed": f"{job['seed']}/r{r}",
                                    "map_seed": job["seed"], "seats": seats, "params": job["params"]})
            if rec.get("error"):
                rounds.append({"error": rec["error"]})
                continue
            me = next(row for row in rec["rows"] if row["entry"] == FOCUS)
            rounds.append({**{k: me[k] for k in ("rank", "score", "dnq", "stores", "paid", "customers", "rejected",
                                                 "errors")},
                           "scores": {row["team"]: (row["score"], row["dnq"]) for row in rec["rows"]},
                           "me": me["team"]})
        out[arm] = rounds
    _KEPT.clear()
    return out


def _series_rank(rounds: list[dict[str, Any]]) -> int:
    """Place over the series as the competition ranks it: teams classified in every round first,
    then by total score."""
    total: dict[str, int] = {}
    clean: dict[str, bool] = {}
    for r in rounds:
        for team, (score, dnq) in r["scores"].items():
            total[team] = total.get(team, 0) + score
            clean[team] = clean.get(team, True) and not dnq
    ranked = sorted(total, key=lambda t: (not clean[t], -total[t]))
    return ranked.index(rounds[0]["me"]) + 1


def _ci(values: list[float]) -> str:
    if len(values) < 2:
        return "n/a"
    return f"{statistics.fmean(values):+.3f} ± {1.96 * statistics.stdev(values) / len(values) ** 0.5:.3f}"


def main() -> int:
    ap = argparse.ArgumentParser(description="Serii de runde jucate de același obiect-agent")
    ap.add_argument("--a", default='{"kind": "spicebot", "strategy": "enhanced_v3"}')
    ap.add_argument("--b", required=True)
    ap.add_argument("--keep", default="ab", help="brațele care își păstrează agentul între runde: a, b, ab sau -")
    ap.add_argument("--cells", default="arena20:sunday40:seq")
    ap.add_argument("--series", type=int, default=8, help="serii pe celulă")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--ticks", type=int, default=500)
    ap.add_argument("--seed", default="series-dev")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    a, b = json.loads(args.a), json.loads(args.b)
    strategy = dict(base_settings().strategy)
    report: dict[str, Any] = {"a": a, "b": b, "keep": args.keep, "seed": args.seed, "cells": {}}
    print(f"A = {dumps(a)}\nB = {dumps(b)}\npăstrează agentul: {args.keep}", flush=True)
    identical = True
    started = time.time()
    for cell in _cells(args.cells):
        field, game_map, auction, scenario = _split(cell)
        for spec in (a, b, *FIELDS[field]):
            validate_spec(spec, strategy)
        params = merged_params({"map": game_map, "playingTicks": args.ticks, "auctionStrategy": AUCTIONS[auction],
                                "announceLength": False, "auctionRoundDurationSeconds": 2,
                                **SCENARIOS.get(scenario or "", {})})
        seats = fastsim.expand_roster([{"kind": "spicebot", "label": FOCUS}, *FIELDS[field]])
        jobs = [{"index": i, "seed": f"{args.seed}/{cell}/s{i}", "seats": seats, "params": params, "a": a, "b": b,
                 "rounds": args.rounds, "keep": args.keep} for i in range(args.series)]
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            results = list(pool.map(_series, jobs))
        ok = [s for s in results if all("error" not in r for arm in ("a", "b") for r in s[arm])]
        failed = len(results) - len(ok)
        report["cells"][cell] = {"series": results}
        print(f"\n{cell}: {len(ok)} serii de {args.rounds} runde" + (f", {failed} eșuate" if failed else ""))
        if not ok:
            for s in results:
                for arm in ("a", "b"):
                    for r in s[arm]:
                        if "error" in r:
                            print("  ", r["error"].splitlines()[0])
            continue
        for r in range(args.rounds):
            ra = [s["a"][r] for s in ok]
            rb = [s["b"][r] for s in ok]
            same = sum(x["score"] == y["score"] for x, y in zip(ra, rb, strict=True))
            identical = identical and same == len(ok)
            flags = "".join(
                f" {arm}: DNQ {sum(bool(x['dnq']) for x in rows)} erori {sum(x['errors'] for x in rows)} "
                f"respinse {sum(x['rejected'] for x in rows)}"
                for arm, rows in (("A", ra), ("B", rb))
                if any(x["dnq"] or x["errors"] or x["rejected"] for x in rows))
            print(f"  runda {r + 1}: loc A {statistics.fmean(x['rank'] for x in ra):5.2f}  B "
                  f"{statistics.fmean(x['rank'] for x in rb):5.2f}   scor B/A-1 "
                  f"{_ci([y['score'] / x['score'] - 1 for x, y in zip(ra, rb, strict=True) if x['score']])}   "
                  f"identice {same}/{len(ok)}{flags}")
        rank_a = [_series_rank(s["a"]) for s in ok]
        rank_b = [_series_rank(s["b"]) for s in ok]
        tot = [sum(r["score"] for r in s["b"]) / max(1, sum(r["score"] for r in s["a"])) - 1 for s in ok]
        print(f"  serie:   loc A {statistics.fmean(rank_a):5.2f}  B {statistics.fmean(rank_b):5.2f}   scor B/A-1 {_ci(tot)}   "
              f"loc 1: A {sum(x == 1 for x in rank_a)}/{len(ok)}  B {sum(x == 1 for x in rank_b)}/{len(ok)}", flush=True)
    print(f"\n({time.time() - started:.0f} s)" + ("  toate jocurile identice între brațe" if identical else ""))
    out = Path(args.out) if args.out else VAR / "apex" / f"series-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps(report), encoding="utf-8")
    print(f"detalii: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
