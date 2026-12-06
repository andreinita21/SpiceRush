"""The benchmark every apex_predator change is measured on: paired duels over a fixed matrix.

    .venv/bin/python -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator"}' --cells quick --games 20

Arm B (the candidate) against arm A (default: ``enhanced_v3``) in the focus seat of exactly the
same simulated games (arena/duel.py), one cell at a time. A cell is ``field:map:auction``:

* fields (arena/duel.py ``FIELDS``): ``arena20`` (the Opus and round-2 OpenAI bots with one
  enhanced_v2 and one enhanced_v3), ``openai2`` (the OpenAI field of E40/E41), ``pricewar19``
  (rivals that price low and fill the cheap suppliers, like the leaders of the practice games),
  ``strong19`` (strong rivals that do not fight over suppliers), ``v3copies5`` (five enhanced_v3),
  ``real20`` (clones of the 18 real teams of practice game 12; set name ``real``; 10 s rounds),
  ``real13`` (game 13 on its map ``practice13``: 18 clones and gpt62_blackout_v2), ``real17`` (game 17 on
  ``practice17``: 15 clones and 3 idle seats), ``real20b`` (game 7 on Sunday40: 19 clones), ``realg20`` (game 20
  on ``practice20``: 19 clones, the focus seat a 20th team); set ``realpar``:
  the same four with ZONE_PARALLEL auctions (an extrapolation: the real teams never played one);
* maps: ``sunday40`` (the practice server's map), ``generated`` (the organizers' generator),
  ``default`` (24 stores for 20 teams: stores are scarce);
* auctions: ``seq`` (SEQUENTIAL) and ``par`` (ZONE_PARALLEL).

A cell may end in ``@scenario`` (``SCENARIOS``): the same line-up under game settings that differ
from the documented ones (a short or a long game, another demand curve, faster or slower ratings,
another cancellation penalty or contract limit, another budget or store cap, 10-second rounds), for
example ``arena20:generated:seq@k2``. The set ``robust`` plays one cell for each of them, and
``sizes`` the same models with 8, 12 and 30 teams. ``--param key=value`` changes a setting for
every cell of a run.

Games are 500 ticks unless ``--ticks`` or a scenario says otherwise. Explore on one seed, confirm
on another: a result found and confirmed on the same games is not confirmed.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any

from arena.core import VAR, dumps, merged_params
from arena.duel import FIELD_PARAMS, SAVED_MAPS, run, summarize
from arena.duel import FIELDS as DUEL_FIELDS


def _o(name: str) -> dict[str, Any]:
    return {"kind": "opponent", "name": name, "label": name}


def _ours(strategy: str, count: int = 1) -> dict[str, Any]:
    return {"kind": "spicebot", "strategy": strategy, "label": f"SpiceBot {strategy}", "count": count}


_ARENA8 = ["opus-panther", "opus-geno", "gpt62_apex_v2", "gpt6_atlas_v2", "sol_compounder_v2", "kelly_bidder"]
_ARENA12 = [*_ARENA8, "gpt62_sovereign_v2", "gpt6_hydra", "opus-gamma", "sol_capacity_fortress_v2"]
_MORE10 = ["gpt62_blackout_v2", "astra_merchant_v2", "astra_portfolio_breaker", "astra_capacity_raider_v2",
           "sol_zone_pincer_v2", "claude_plan", "shark", "monopolist", "minimax_regret", "zone_diversifier"]

#: Line-ups of this benchmark only (arena/duel.py holds the shared ones): the arena's models with 8,
#: 12 and 30 teams, and fields in which several teams play the candidate strategy itself.
FIELDS: dict[str, list[dict[str, Any]]] = {
    **DUEL_FIELDS,
    "arena8": [_o(n) for n in _ARENA8] + [_ours("enhanced_v3")],
    "arena12": [_o(n) for n in _ARENA12] + [_ours("enhanced_v3")],
    "arena30": [*DUEL_FIELDS["arena20"], *[_o(n) for n in _MORE10]],
    "apexcopies5": [_ours("apex_predator", 5), *DUEL_FIELDS["v3copies5"][1:]],
    "apexcopies10": [_ours("apex_predator", 10), _ours("enhanced_v3"),
                     *[_o(n) for n in ["opus-panther", "opus-geno", "gpt62_apex_v2", "gpt6_atlas_v2",
                                       "sol_compounder_v2", "kelly_bidder", "price_warrior", "supply_baron"]]],
}

#: Game settings that differ from the documented ones (docs/ASSUMPTIONS.md I2 to I5): the bot is told
#: none of them and has to cope. Keys are those of arena/core.py ``DEFAULT_PARAMS``.
SCENARIOS: dict[str, dict[str, Any]] = {
    "short": {"playingTicks": 150},
    "mid": {"playingTicks": 300},
    "long": {"playingTicks": 1000},
    "announced": {"announceLength": True},
    "dpc1": {"demandPerCustomer": 1.0},
    "dpc25": {"demandPerCustomer": 2.5},
    "k2": {"demandElasticityK": 2.0},
    "k45": {"demandElasticityK": 4.5},
    "ratefast": {"fulfillmentRewardScale": 0.04, "stockoutPenaltyScale": 0.1, "ratingDeltaScale": 0.1},
    "rateslow": {"fulfillmentRewardScale": 0.01, "stockoutPenaltyScale": 0.025, "ratingDeltaScale": 0.025},
    "target95": {"fulfillmentTarget": 0.95},
    "pen50": {"contractCancelPenaltyPercent": 50},
    "pen0": {"contractCancelPenaltyPercent": 0},
    "dur05": {"maxContractDurationFraction": 0.05},
    "dur25": {"maxContractDurationFraction": 0.25},
    "cash50": {"startingBalance": 50_000},
    "cash300": {"startingBalance": 300_000},
    "cap1": {"auctionMaxStoresPerTeam": 1},
    "cap3": {"auctionMaxStoresPerTeam": 3},
    "round10": {"auctionRoundDurationSeconds": 10},
    # Generated maps only.
    "cheap": {"basePriceFactor": 0.5},
    "dear": {"basePriceFactor": 2.0},
    "fewstores": {"storesPerPlayer": 1.5},
    "manystores": {"storesPerPlayer": 5.0},
    "suppliers4": {"supplierCount": 4},
    "crowded": {"populationPerPlayer": 150.0},
}

AUCTIONS = {"seq": "SEQUENTIAL", "par": "ZONE_PARALLEL"}
QUICK = ("arena20:sunday40:seq", "openai2:sunday40:seq", "pricewar19:sunday40:seq", "arena20:generated:par")
FULL = (
    "arena20:sunday40:seq", "arena20:generated:seq", "arena20:generated:par", "arena20:default:seq",
    "arena20:sunday40:par",
    "openai2:sunday40:seq", "openai2:generated:seq", "openai2:generated:par", "openai2:default:seq",
    "pricewar19:sunday40:seq", "pricewar19:generated:par",
    "strong19:sunday40:seq", "strong19:generated:seq", "strong19:generated:par", "strong19:default:seq",
    "v3copies5:sunday40:seq", "v3copies5:generated:par",
)
#: One cell per scenario; those that change the map generator need a generated map.
ROBUST = (
    *[f"arena20:sunday40:seq@{s}" for s in ("short", "mid", "long", "announced", "dpc1", "dpc25", "k2", "k45",
                                             "ratefast", "rateslow", "target95", "pen50", "pen0", "dur05", "dur25",
                                             "cash50", "cash300", "cap1", "cap3", "round10")],
    *[f"arena20:generated:seq@{s}" for s in ("cheap", "dear", "fewstores", "manystores", "suppliers4", "crowded")],
    *[f"arena20:generated:par@{s}" for s in ("short", "long", "cash50", "cap3", "fewstores", "round10")],
)
SIZES = ("arena8:sunday40:seq", "arena8:generated:seq", "arena8:generated:par", "arena8:default:seq",
         "arena12:sunday40:seq", "arena12:generated:par", "arena12:default:seq",
         "arena30:sunday40:seq", "arena30:generated:seq", "arena30:generated:par", "arena30:default:seq")
COPIES = ("apexcopies5:sunday40:seq", "apexcopies5:generated:seq", "apexcopies5:generated:par",
          "apexcopies5:default:seq", "apexcopies10:sunday40:seq", "apexcopies10:generated:par")
#: The field of the practice games, cloned from their logs (sim/opponents/realfield.py, docs/apex/realfield.md).
REAL = ("real20:sunday40:seq", "real13:practice13:seq", "real17:practice17:seq", "real20b:sunday40:seq",
        "realg20:practice20:seq")
#: The same line-ups with ZONE_PARALLEL auctions: an extrapolation (the practice server has only played
#: SEQUENTIAL auctions; the clones keep their per-round timing and amounts in a zone lot).
REAL_PAR = ("real20:sunday40:par", "real13:practice13:par", "real17:practice17:par", "real20b:sunday40:par",
            "realg20:practice20:par")
SETS = {"quick": QUICK, "full": FULL, "robust": ROBUST, "sizes": SIZES, "copies": COPIES, "real": REAL,
        "realpar": REAL_PAR}


def _split(cell: str) -> tuple[str, str, str, str | None]:
    base, _, scenario = cell.partition("@")
    field, game_map, auction = base.split(":")
    return field, game_map, auction, scenario or None


def _cells(arg: str) -> list[str]:
    out: list[str] = []
    for item in arg.split(","):
        out.extend(SETS.get(item, (item,)))
    for cell in out:
        try:
            field, game_map, auction, scenario = _split(cell)
        except ValueError:
            raise SystemExit(f"celulă necunoscută: {cell}") from None
        if (field not in FIELDS or game_map not in ("generated", "default", *SAVED_MAPS) or auction not in AUCTIONS
                or (scenario is not None and scenario not in SCENARIOS)):
            raise SystemExit(f"celulă necunoscută: {cell}")
    return out


def _value(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError:
        return text


def _line(cell: str, s: dict[str, Any]) -> str:
    if not s.get("games"):
        return f"{cell:34s} niciun joc reușit ({s.get('failed', 0)} eșuate)"
    a, b, p = s["a"], s["b"], s["paired"]
    flags = ""
    for arm, r in (("A", a), ("B", b)):
        if r["dnq"] or r["errors"] or r["rejected"]:
            flags += f" {arm}: DNQ {100 * r['dnq']:.0f}% erori {r['errors']} respinse {r['rejected']}"
    return (f"{cell:34s} {s['games']:3d}  {a['rank']:5.2f} {b['rank']:5.2f}  {p['rank'][0]:+5.2f} ± {p['rank'][1]:4.2f}  "
            f"{100 * p['score_ratio'][0]:+6.1f}% ± {100 * p['score_ratio'][1]:4.1f}%  {p['b_better']:3d}/{p['a_better']:<3d} "
            f"{100 * a['win']:3.0f}%/{100 * b['win']:3.0f}%  {100 * a['top3']:3.0f}%/{100 * b['top3']:3.0f}%  "
            f"{a['customers']:4.0f}/{b['customers']:4.0f}  {100 * a['paid']:3.0f}%/{100 * b['paid']:3.0f}%{flags}")


HEADER = (f"{'celulă (teren:hartă:licitație@scenariu)':34s} {'n':>3s}  {'locA':>5s} {'locB':>5s}  {'loc B-A':>12s}  "
          f"{'scor B/A':>15s}  {'B/A mai bun':>7s} {'loc 1 A/B':>9s}  {'top3 A/B':>9s}  {'clienți':>9s}  {'plătit':>9s}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Matricea de dueluri pereche pentru apex_predator")
    ap.add_argument("--a", default='{"kind": "spicebot", "strategy": "enhanced_v3"}', help="brațul A (referința)")
    ap.add_argument("--b", required=True, help="brațul B (candidatul), ca spec de arenă (JSON)")
    ap.add_argument("--cells", default="quick", help="quick, full sau celule teren:hartă:licitație, separate prin virgulă")
    ap.add_argument("--games", type=int, default=20, help="jocuri pereche pe celulă")
    ap.add_argument("--ticks", type=int, default=500)
    ap.add_argument("--param", action="append", default=[], help="alt parametru de joc, cheie=valoare (JSON), "
                    "pentru toate celulele")
    ap.add_argument("--seed", default="apex-dev")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    a, b = json.loads(args.a), json.loads(args.b)
    extra = {k: _value(v) for k, _, v in (item.partition("=") for item in args.param)}
    report: dict[str, Any] = {"a": a, "b": b, "seed": args.seed, "ticks": args.ticks, "params": extra, "cells": {}}
    print(f"A = {dumps(a)}\nB = {dumps(b)}\n{HEADER}", flush=True)
    pooled_rank: list[float] = []
    pooled_score: list[float] = []
    started = time.time()
    for cell in _cells(args.cells):
        field, game_map, auction, scenario = _split(cell)
        params = merged_params({"map": game_map, "playingTicks": args.ticks, "auctionStrategy": AUCTIONS[auction],
                                "announceLength": False, "auctionRoundDurationSeconds": 2,
                                **FIELD_PARAMS.get(field, {}), **extra, **SCENARIOS.get(scenario or "", {})})
        games = run(a, b, FIELDS[field], params, args.games, f"{args.seed}/{cell}/{args.ticks}", args.workers)
        summary = summarize(games)
        report["cells"][cell] = {"summary": summary, "games": games}
        print(_line(cell, summary), flush=True)
        for g in games:
            if "error" not in g["a"] and "error" not in g["b"] and g["a"]["score"]:
                pooled_rank.append(g["b"]["rank"] - g["a"]["rank"])
                pooled_score.append(g["b"]["score"] / g["a"]["score"] - 1)
    if len(pooled_rank) > 1:
        def ci(v: list[float]) -> str:
            return f"{statistics.fmean(v):+.3f} ± {1.96 * statistics.stdev(v) / len(v) ** 0.5:.3f}"
        print(f"toate celulele, {len(pooled_rank)} jocuri pereche: loc B-A {ci(pooled_rank)}; "
              f"scor B/A-1 {ci(pooled_score)}  ({time.time() - started:.0f} s)")
    out = Path(args.out) if args.out else VAR / "apex" / f"bench-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps(report), encoding="utf-8")
    print(f"detalii: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
