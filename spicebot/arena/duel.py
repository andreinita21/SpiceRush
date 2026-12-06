"""Duel: two versions of our bot on exactly the same simulated games.

    .venv/bin/python -m arena.duel --b '{"kind":"prototype","name":"prize_auction"}' --ticks 300 --games 60

Each game is played twice in the fast simulator (arena/fastsim.py): once with arm A in the focus
seat and once with arm B, with the same map, the same opponents in the same seats and the same
random numbers. The difference between the two results is then the effect of the arm alone, and
it is reported per game (paired), which removes most of the noise of an auction.

The simulator's tick is verified against the official server by the X-ray (arena/xray.py); its
auction is a model (docs/SIMULATION.md). A result that matters is confirmed in live matches.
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

from arena.core import VAR, base_settings, dumps, merged_params, validate_spec
from arena.fastsim import expand_roster, play_one
from spicebot.sim.opponents.realfield import REAL_TEAMS

FOCUS = "Focus"


def _o(name: str, count: int = 1) -> dict[str, Any]:
    return {"kind": "opponent", "name": name, "label": name, "count": count}


HOLDOUT = ["kelly_bidder", "minimax_regret", "pid_controller", "bandit_pricer", "zone_diversifier", "supply_ladder",
           "tit_for_tat", "scoreboard_gambler"]
CHALLENGERS = ["claude_plan", "gemini_plan", "shark", "monopolist", "price_warrior", "supply_baron"]
DEV = ["lookahead_optimizer", "zone_average_follower", "market_controller", "leader_hunter", "rating_builder"]


def _real(match: str, ours: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A practice match as it was: every real team by its clone (labelled with the real team's name,
    so siblings of one kind keep their own seats), then the arena bots standing in for our other
    entries; the focus seat takes the place of our first entry."""
    return [{"kind": "opponent", "name": clone, "label": team, "count": 1}
            for team, clone in REAL_TEAMS[match] if clone] + ours


#: Maps kept in arena/maps/: the three maps of the practice games on the teams' unofficial server
#: (Sunday40: games 7 and 12; Practice13: game 13; Practice17: game 17; Practice20: game 20).
SAVED_MAPS = ("sunday40", "practice13", "practice17", "practice20")

#: Line-ups around the focus seat. ``copies5`` adds five teams that play the adaptive strategy (what
#: "SpiceBot" was when the field was first used), ``v2copies5`` five that play ``enhanced_v2``.
FIELDS: dict[str, list[dict[str, Any]]] = {
    "strong19": [_o(n) for n in HOLDOUT + CHALLENGERS + DEV],
    "copies5": [{"kind": "spicebot", "strategy": "adaptive", "label": "Copie SpiceBot", "count": 5}]
               + [_o(n) for n in HOLDOUT[:6] + CHALLENGERS + DEV[:2]],
    "v2copies5": [{"kind": "spicebot", "strategy": "enhanced_v2", "label": "Copie enhanced_v2", "count": 5}]
                 + [_o(n) for n in HOLDOUT[:6] + CHALLENGERS + DEV[:2]],
    "best7": [_o(n) for n in ["kelly_bidder", "claude_plan", "monopolist", "shark", "supply_baron", "price_warrior",
                              "zone_average_follower"]],
    # Rivals that pay little at the auction (14-41% of their budget in the 1,800-tick benchmark):
    # does a higher ceiling of ours overpay when nobody pushes prices up?
    # The round-2 OpenAI bots (E40) that beat enhanced_v2 in ZONE_PARALLEL auctions, the five best of
    # round 1 and one adaptive SpiceBot: 19 rivals who all want two stores and pay 75-90% for them.
    "openai2": [_o(n) for n in ["gpt62_apex_v2", "gpt62_sovereign_v2", "gpt62_blackout_v2", "gpt6_atlas_v2",
                                "gpt6_fortress_v2", "gpt6_vampire_v2", "gpt6_hydra", "astra_merchant_v2",
                                "astra_portfolio_breaker", "astra_capacity_raider_v2", "sol_compounder_v2",
                                "sol_capacity_fortress_v2", "sol_zone_pincer_v2", "gpt6_atlas", "sol_zone_pincer",
                                "astra_merchant", "gpt6_vampire", "kelly_bidder"]]
               + [{"kind": "spicebot", "strategy": "adaptive", "label": "SpiceBot adaptive"}],
    # Rivals like the leaders of the practice game of 5 December on the teams' unofficial server (E42): they price well
    # below the profit price from the first ticks, keep the 18-credit suppliers 90% full and roll
    # long contracts.
    "pricewar19": [_o("price_warrior", 4), _o("supply_baron", 3), _o("gpt6_vampire", 2), _o("gpt62_blackout_v2", 2),
                   _o("astra_capacity_raider", 2), _o("kelly_bidder", 2), _o("gpt6_atlas_v2", 2),
                   _o("sol_compounder_v2", 2)],
    # The field of the practice matches as the exports show it (E42, E43): leaders that sell at 0.7-0.8
    # of the profit price and hold the cheap suppliers, and a tail of teams priced out of their zones.
    "observed19": [_o("house_leader", 7), _o("human_leader", 5), _o("high_pricer", 5), _o("zone_average_follower", 2)],
    # Practice game 20 (E47): a third of the field sells at 0.64 of the profit price until mid-game.
    "investors19": [_o("rating_investor", 7), _o("house_leader", 5), _o("human_leader", 4), _o("high_pricer", 3)],
    "frugal19": [_o("claude_plan", 4), _o("gemini_plan", 4), _o("supply_baron", 3), _o("price_warrior", 3),
                 _o("supply_ladder", 3), _o("rating_builder", 2)],
    # The models added to the arena in December 2026, together: the six Opus rivals, the eight strongest
    # round-2 OpenAI bots, three rivals that pay little or fight on price and supply, and one copy each
    # of enhanced_v2 and enhanced_v3 (the bots a new strategy has to beat in the same match).
    "arena20": [_o(n) for n in ["opus-apex", "opus-panther", "opus-geno", "opus-alpha", "opus-beta", "opus-gamma",
                                "gpt62_apex_v2", "gpt6_atlas_v2", "gpt6_fortress_v2", "gpt6_vampire_v2", "gpt6_hydra",
                                "sol_compounder_v2", "sol_capacity_fortress_v2", "gpt62_sovereign_v2",
                                "kelly_bidder", "price_warrior", "supply_baron"]]
               + [{"kind": "spicebot", "strategy": "enhanced_v2", "label": "SpiceBot enhanced v2"},
                  {"kind": "spicebot", "strategy": "enhanced_v3", "label": "SpiceBot enhanced v3"}],
    "v3copies5": [{"kind": "spicebot", "strategy": "enhanced_v3", "label": "Copie enhanced_v3", "count": 5}]
                 + [_o(n) for n in HOLDOUT[:6] + CHALLENGERS + DEV[:2]],
    # Game 12 as it was: the 18 real teams as clones and our adaptive bot (Byte M3 Pro 2); the focus seat
    # is where enhanced_v2 sat (Byte M3 Pro, 7th). Validation against the match: docs/apex/realfield.md.
    "real20": _real("game12", [{"kind": "spicebot", "strategy": "adaptive", "label": "Byte M3 Pro 2", "count": 1}]),
    # Game 13 on its own map (practice13): 18 clones and gpt62_blackout_v2, which played Byte M3 Pro 2 there;
    # the focus seat is Byte M3 Pro (gpt62_apex_v2, 11th).
    "real13": _real("game13", [{"kind": "opponent", "name": "gpt62_blackout_v2", "label": "Byte M3 Pro 2", "count": 1}]),
    # Game 17 on practice17: 15 clones, the three Stefan teams idle as they were (no bid, DNQ), the focus seat
    # where Byte M3 Pro sat (14th): 19 teams.
    "real17": _real("game17", []),
    # Game 7 on Sunday40: 19 clones (the Andrei ladder of the day before, the "House" teams, the five of one
    # author selling at 41); the focus seat is Byte M3 Pro (enhanced_v2, 5th).
    "real20b": _real("game7", []),
    # Game 20 on practice20, where no bot of ours played: its 19 teams as clones, the focus seat as a 20th team.
    "realg20": _real("game20", []),
}

#: Game parameters a line-up brings with it (``--param`` still overrides them). The real-field clones
#: time their bids against the deadline of a round, so their line-ups are played with the practice
#: server's 10 s rounds (40 polling slices) instead of the arena's 2 s (8 slices).
FIELD_PARAMS: dict[str, dict[str, Any]] = {name: {"auctionRoundDurationSeconds": 10} for name in ("real20", "real13", "real17", "real20b", "realg20")}


def _hostile(base: str, swaps: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """Line-up ``base`` with the rivals labelled by the first element of each pair of ``swaps``
    replaced, seat for seat, by the hostile opponent named by the second (group ``hostile``,
    sim/opponents/hostile.py). An entry that seats several copies gives up one copy per pair, and the
    hostile seat follows it. A name used several times gets numbered labels, so every seat keeps its
    own team name."""
    wanted: dict[str, list[str]] = {}
    for label, name in swaps:
        wanted.setdefault(label, []).append(name)
    copies = {name: sum(1 for _, v in swaps if v == name) for _, name in swaps}
    seen: dict[str, int] = {}
    out = []
    for entry in FIELDS[base]:
        label = entry.get("label") or entry.get("name")
        names = wanted.pop(label, [])
        count = int(entry.get("count", 1))
        if len(names) > count:
            raise ValueError(f"{base}: {label} seats {count}, {len(names)} asked")
        if count > len(names):
            out.append({**entry, "count": count - len(names)} if names else entry)
        for name in names:
            seen[name] = seen.get(name, 0) + 1
            out.append({"kind": "opponent", "name": name,
                        "label": name if copies[name] == 1 else f"{name} #{seen[name]}", "count": 1})
    if wanted:
        raise ValueError(f"{base}: no seat labelled {sorted(wanted)}")
    return out


#: The weakest ordinary rivals of each base line-up (measured on sunday40, docs/apex/redteam.md), in
#: the order in which hostile opponents take their seats, and the seat of the plain copy of our
#: own bot, which the opponents built on SpiceBot itself take (their move is then the only difference).
WEAK = {
    "arena20": ["supply_baron", "opus-beta", "opus-alpha", "opus-apex"],
    "openai2": ["astra_portfolio_breaker", "gpt6_vampire", "astra_merchant_v2", "astra_capacity_raider_v2"],
    "strong19": ["kelly_bidder", "rating_builder", "shark", "market_controller"],
    # Practice game 20's field (E47): a background of legitimate strong rivals; the attackers take the
    # seats of the teams priced out of their zones first, then of the copies of the human leader.
    "investors19": ["high_pricer", "high_pricer", "human_leader", "human_leader"],
    # The clones of practice game 12 (realfield): the attackers take the seats of the last four of its
    # final ranking. Play these line-ups with the real 10 s rounds (--param auctionRoundDurationSeconds=10).
    "real20": ["Echipa 14", "Sniper", "Rival Leader", "Echipa 13"],
    # The other real-field cells (sim/opponents/realfield.py): the last four clones of each match's ranking.
    "real13": ["Erikobot-1", "Echipa 13", "Bot 3", "Bot 6"],
    "real17": ["Erikobot-1", "Stefan 1", "Stefan 2", "Stefan 3"],
    "real20b": ["Sniper", "Echipa 13", "Q Jumper", "Echipa 14"],
    "realg20": ["Diana 2", "γ", "φ", "κ"],  # noqa: RUF001  (the real teams of game 20 are named by Greek letters)
}
COPY = {"arena20": "SpiceBot enhanced v3", "openai2": "SpiceBot adaptive", "real20": "Byte M3 Pro 2"}
#: Hostile opponents built on SpiceBot itself.
MIRRORS = ("hostile_sniper", "hostile_shill", "hostile_raider", "hostile_mirror")
#: Suffix of the line-up names per base line-up.
SUFFIX = {"arena20": "19", "openai2": "_openai", "strong19": "_strong", "investors19": "_investors", "real20": "_real20", "real13": "_real13",
          "real17": "_real17", "real20b": "_real20b", "realg20": "_realg20"}
#: Attacks: line-up name -> the hostile opponents that enter.
ATTACKS = {
    "plain": ("hostile_plain",),
    "plain4": ("hostile_plain",) * 4,
    "copy": ("hostile_mirror",),
    "copy3": ("hostile_mirror",) * 3,
    "auction": ("hostile_sniper",),
    "raid": ("hostile_raider",),
    "raid3": ("hostile_raider",) * 3,
    "shill": ("hostile_shill",),
    "zone": ("hostile_dumper",),
    "zone2": ("hostile_dumper",) * 2,
    "predator": ("hostile_predator",),
    "supply": ("hostile_blinker",),
    "supply4": ("hostile_blinker",) * 4,
    "coalition2": ("hostile_denier",) * 2,
    "coalition3": ("hostile_denier",) * 3,
    "coalition": ("hostile_denier",) * 4,
    "closer": ("hostile_closer",),
    "closer2": ("hostile_closer",) * 2,
    "closer3": ("hostile_closer",) * 3,
    "flood": ("hostile_flooder",),
    "flood2": ("hostile_flooder",) * 2,
    "flood4": ("hostile_flooder",) * 4,
    "mix": ("hostile_sniper", "hostile_dumper", "hostile_blinker", "hostile_denier"),
}


def hostile_field(base: str, names: tuple[str, ...]) -> list[dict[str, Any]]:
    """``base`` with the opponents ``names`` seated: one built on SpiceBot takes the seat of the
    plain copy of our bot, the others the weakest ordinary rivals."""
    swaps: list[tuple[str, str]] = []
    weak = iter(WEAK[base])
    copy_free = True
    for name in names:
        if name in MIRRORS and copy_free and base in COPY:
            swaps.append((COPY[base], name))
            copy_free = False
        else:
            swaps.append((next(weak), name))
    return _hostile(base, swaps)


# Red-team line-ups (docs/apex/redteam.md): a base line-up with some seats taken by hostile opponents,
# e.g. hostile_zone19 (arena20), hostile_zone_openai (openai2), hostile_zone_strong (strong19).
def hostile_name(attack: str, base: str) -> str:
    suffix = SUFFIX[base]
    return f"hostile_{attack}{'_' if attack[-1].isdigit() and suffix[0].isdigit() else ''}{suffix}"


FIELDS.update({hostile_name(attack, base): hostile_field(base, names) for base in WEAK for attack, names in ATTACKS.items()})


def _game(job: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for arm in ("a", "b"):
        seats = [dict(s) for s in job["seats"]]
        for s in seats:
            if s["entry"] == FOCUS:
                s["spec"] = job[arm]
        rec = play_one({"index": job["index"], "series": job["index"], "seed": job["seed"], "map_seed": job["seed"],
                        "seats": seats, "params": job["params"]})
        if rec.get("error"):
            out[arm] = {"error": rec["error"]}
            continue
        me = next(r for r in rec["rows"] if r["entry"] == FOCUS)
        best_other = max((r["score"] for r in rec["rows"] if r["entry"] != FOCUS), default=0)
        out[arm] = {k: me[k] for k in ("rank", "score", "nw", "dnq", "stores", "paid", "customers", "rejected", "errors")}
        out[arm]["vs_best"] = me["score"] / best_other if best_other else None
        out[arm]["teams"] = len(rec["rows"])
        out[arm]["wall_s"] = rec["wall_s"]
    return {"index": job["index"], "seed": job["seed"], **out}


def _ci(values: list[float]) -> tuple[float, float]:
    if not values:
        return 0.0, float("nan")
    mean = statistics.fmean(values)
    return mean, (1.96 * statistics.stdev(values) / len(values) ** 0.5 if len(values) > 1 else float("nan"))


def summarize(games: list[dict[str, Any]]) -> dict[str, Any]:
    ok = [g for g in games if "error" not in g["a"] and "error" not in g["b"]]
    out: dict[str, Any] = {"games": len(ok), "failed": len(games) - len(ok)}
    if not ok:
        return out
    for arm in ("a", "b"):
        rows = [g[arm] for g in ok]
        n = len(rows)
        out[arm] = {
            "win": sum(r["rank"] == 1 for r in rows) / n,
            "top3": sum(r["rank"] <= 3 for r in rows) / n,
            "top7": sum(r["rank"] <= 7 for r in rows) / n,
            "dnq": sum(bool(r["dnq"]) for r in rows) / n,
            "rank": statistics.fmean(r["rank"] for r in rows),
            "score": statistics.fmean(r["score"] for r in rows),
            "vs_best": statistics.fmean(r["vs_best"] for r in rows if r["vs_best"] is not None),
            "paid": statistics.fmean(r["paid"] for r in rows),
            "customers": statistics.fmean(r["customers"] for r in rows),
            "stores": statistics.fmean(r["stores"] for r in rows),
            "rejected": sum(r["rejected"] for r in rows),
            "errors": sum(r["errors"] for r in rows),
        }
    out["paired"] = {
        "rank": _ci([g["b"]["rank"] - g["a"]["rank"] for g in ok]),             # negative = B ranks better
        "score_ratio": _ci([g["b"]["score"] / g["a"]["score"] - 1 for g in ok if g["a"]["score"]]),
        "customers": _ci([g["b"]["customers"] - g["a"]["customers"] for g in ok]),
        "b_better": sum(g["b"]["score"] > g["a"]["score"] for g in ok),
        "a_better": sum(g["b"]["score"] < g["a"]["score"] for g in ok),
    }
    return out


def render(title: str, s: dict[str, Any]) -> str:
    if not s.get("games"):
        return f"{title}: niciun joc reușit ({s.get('failed', 0)} eșuate)"
    lines = [f"{title}: {s['games']} jocuri pereche" + (f", {s['failed']} eșuate" if s["failed"] else "")]
    lines.append(f"  {'':3} {'loc1':>5} {'top3':>5} {'top7':>5} {'DNQ':>4} {'loc':>6} {'scor':>10} {'/rival':>7} {'plătit':>8} {'clienți':>8}")
    for arm in ("a", "b"):
        r = s[arm]
        lines.append(f"  {arm.upper():3} {100 * r['win']:4.0f}% {100 * r['top3']:4.0f}% {100 * r['top7']:4.0f}% {100 * r['dnq']:3.0f}% "
                     f"{r['rank']:6.2f} {r['score']:10.0f} {r['vs_best']:7.3f} {100 * r['paid']:7.1f}% {r['customers']:8.0f}")
    p = s["paired"]
    lines.append(f"  B față de A, pe aceleași jocuri: loc {p['rank'][0]:+.2f} ± {p['rank'][1]:.2f}; "
                 f"scor {100 * p['score_ratio'][0]:+.1f}% ± {100 * p['score_ratio'][1]:.1f}%; "
                 f"clienți {p['customers'][0]:+.0f} ± {p['customers'][1]:.0f}; "
                 f"B mai bun în {p['b_better']}, A în {p['a_better']}")
    return "\n".join(lines)


def run(a: dict[str, Any], b: dict[str, Any], field: list[dict[str, Any]], params: dict[str, Any], games: int,
        seed: str, workers: int) -> list[dict[str, Any]]:
    strategy = dict(base_settings().strategy)
    for spec in (a, b, *field):
        validate_spec(spec, strategy)
    seats = expand_roster([{"kind": "spicebot", "label": FOCUS}, *field])
    jobs = [{"index": i, "seed": f"{seed}/g{i}", "seats": seats, "params": params, "a": a, "b": b} for i in range(games)]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(_game, jobs))


def main() -> int:
    ap = argparse.ArgumentParser(description="Duel pereche între două variante ale botului, în simulator")
    ap.add_argument("--a", default='{"kind": "spicebot"}', help="brațul A, ca spec de arenă (JSON)")
    ap.add_argument("--b", required=True, help="brațul B, ca spec de arenă (JSON)")
    ap.add_argument("--field", default="strong19", choices=sorted(FIELDS))
    ap.add_argument("--ticks", type=int, action="append", help="lungimea jocului; repetabil")
    ap.add_argument("--games", type=int, default=40)
    ap.add_argument("--map", default="generated", choices=("generated", "default", *SAVED_MAPS))
    ap.add_argument("--auction", default="SEQUENTIAL", choices=("SEQUENTIAL", "ZONE_PARALLEL"))
    ap.add_argument("--announce", action="store_true", help="lungimea jocului este anunțată boților")
    ap.add_argument("--param", action="append", default=[], help="alt parametru de joc, cheie=valoare (JSON)")
    ap.add_argument("--seed", default="duel")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default=None, help="fișier JSON cu fiecare joc")
    args = ap.parse_args()
    a, b = json.loads(args.a), json.loads(args.b)
    extra = {k: json.loads(v) for k, v in (item.split("=", 1) for item in args.param)}
    report: dict[str, Any] = {"a": a, "b": b, "field": args.field, "results": {}}
    for ticks in args.ticks or [300]:
        params = merged_params({"map": args.map, "playingTicks": ticks, "auctionStrategy": args.auction,
                                "announceLength": args.announce, "auctionRoundDurationSeconds": 2,
                                **FIELD_PARAMS.get(args.field, {}), **extra})
        started = time.time()
        games = run(a, b, FIELDS[args.field], params, args.games, f"{args.seed}/{ticks}", args.workers)
        summary = summarize(games)
        report["results"][str(ticks)] = {"summary": summary, "games": games, "params": params}
        print(render(f"{ticks} tick-uri, câmp {args.field}, hartă {args.map}, licitație {args.auction}", summary))
        print(f"  ({time.time() - started:.0f} s)", flush=True)
    out = Path(args.out) if args.out else VAR / "duel" / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps(report), encoding="utf-8")
    print(f"detalii: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
