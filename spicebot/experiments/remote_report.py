"""Turn a bot run on a real server (arena/remote.py) into a report: every auction round (closing
price, winner, outcome), our bids, our balance per tick, the standings over time, the final
ranking, the bot's counters and every warning or error of its log. Reads only the run's files.

    .venv/bin/python experiments/remote_report.py var/remote/<run> [--team "Byte M3 Pro"]

Writes <run>/report.md and <run>/report.json; one section per game in the journal.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import statistics
from pathlib import Path
from typing import Any


def load(run: Path) -> list[dict[str, Any]]:
    out = []
    for path in sorted((run / "journal").glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def team_name(run: Path) -> str | None:
    for path in sorted((run / "logs").glob("*.log")) + [run / "bot.out"]:
        if path.exists():
            m = re.search(r'identified team="([^"]+)"', path.read_text(encoding="utf-8", errors="replace"))
            if m:
                return m.group(1)
    return None


def games(events: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Split the journal at each game_finished (a run waits for the next lobby and plays again)."""
    out, cur = [], []
    for e in events:
        cur.append(e)
        if e.get("kind") == "game_finished":
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def analyse(ev: list[dict[str, Any]], me: str | None) -> dict[str, Any]:
    disc = next((e for e in ev if e.get("kind") == "discovered"), {})
    rounds: dict[Any, dict[str, Any]] = {}
    for e in ev:
        if e.get("kind") == "auction":
            r = rounds.setdefault(e.get("round_id"), {"round": e.get("round_id"), "store": e.get("store"), "bids_seen": 0})
            if e.get("status") == "OPEN":
                r["bids_seen"] += 1
                r["first_t"] = r.get("first_t", e.get("t"))
            r.update({"status": e.get("status"), "high": e.get("high"), "leader": e.get("leader"),
                      "outcome": e.get("outcome"), "t": e.get("t")})
    closed = [r for r in rounds.values() if r.get("status") == "CLOSED"]
    sold = [r for r in closed if r.get("outcome") in ("HIGH_BIDDER", "FALLBACK")]
    buyers = collections.Counter(r["leader"] for r in sold)
    spent = collections.Counter()
    for r in sold:
        spent[r["leader"]] += r.get("high") or 0
    bids = [e for e in ev if e.get("kind") == "bid"]
    ticks = [e for e in ev if e.get("kind") == "tick"]
    fin = next((e for e in ev if e.get("kind") == "game_finished"), None)
    writes = [e for e in ev if e.get("kind") == "write"]
    rejected = [e for e in writes if (e.get("status") or 200) >= 400 and e.get("route") != "POST /auction/bid"]
    actions = collections.Counter((e.get("action"), e.get("outcome")) for e in ev if e.get("kind") == "action")
    leaders = []
    for t in ticks[:: max(1, len(ticks) // 25)] + ticks[-1:]:
        leaders.append({"tick": t.get("tick"), "top": t.get("standings")})
    prices = [r.get("high") for r in sold if r.get("high")]
    return {
        "discovered": disc,
        "rounds": len(rounds),
        "sold": len(sold),
        "unsold": len(closed) - len(sold),
        "fallbacks": sum(r.get("outcome") == "FALLBACK" for r in sold),
        "price_median": statistics.median(prices) if prices else None,
        "price_max": max(prices) if prices else None,
        "price_min": min(prices) if prices else None,
        "auction": sorted(closed, key=lambda r: r.get("t") or 0),
        "buyers": buyers.most_common(),
        "spent": spent.most_common(),
        "ours": [r for r in sold if me and r.get("leader") == me],
        "bids": [{k: b.get(k) for k in ("store", "amount", "high_bid", "final", "accepted", "code")} for b in bids],
        "balance": [[t.get("tick"), t.get("balance")] for t in ticks],
        "standings_over_time": leaders,
        "finished": fin,
        "rejected_writes": [{k: w.get(k) for k in ("route", "status", "code")} for w in rejected][:50],
        "actions": {f"{a}:{o}": n for (a, o), n in actions.items()},
        "counters": next((e.get("counters") for e in ev if e.get("kind") == "stopped"), None),
    }


def render(i: int, g: dict[str, Any], me: str | None) -> str:
    d = g["discovered"]
    fin = g["finished"] or {}
    lines = [f"## Partida {i}" + (f": `{fin.get('game')}`" if fin else " (în desfășurare)"), ""]
    lines.append(f"Hartă: {d.get('stores')} magazine, {d.get('zones')} zone, {d.get('teams')} echipe.")
    if fin:
        lines.append(f"**Rezultat: locul {fin.get('rank')} din {fin.get('teams')}, scor {fin.get('score'):,}**"
                     + (f", clasificare {fin.get('classification')}" if fin.get("classification") else "") + ".")
    lines += ["", "### Licitația", "",
              f"Runde: {g['rounds']}; vândute {g['sold']} (din care {g['fallbacks']} FALLBACK), nevândute {g['unsold']}. "
              f"Preț de închidere: median {g['price_median']}, între {g['price_min']} și {g['price_max']}.", ""]
    if g["ours"]:
        lines.append("Câștigate de noi: " + ", ".join(f"{r['store']} ({r['high']:,})" for r in g["ours"]) + ".")
    lines += ["", "| Echipă | magazine | plătit |", "|---|---|---|"]
    spent = dict(g["spent"])
    for team, n in g["buyers"]:
        mark = " **(noi)**" if team == me else ""
        lines.append(f"| {team}{mark} | {n} | {spent.get(team, 0):,} |")
    lines += ["", "| Magazin | Preț | Câștigător | Adjudecare | Actualizări văzute |", "|---|---|---|---|---|"]
    for r in g["auction"]:
        lines.append(f"| {r['store']} | {r.get('high') or 0:,} | {r.get('leader') or '-'} | {r.get('outcome')} | {r['bids_seen']} |")
    lines += ["", "### Ofertele noastre", "", "| Magazin | Ofertă | Vizibil | Final | Rezultat |", "|---|---|---|---|---|"]
    for b in g["bids"]:
        lines.append(f"| {b['store']} | {b['amount']:,} | {b.get('high_bid') or 0:,} | {b.get('final')} | "
                     f"{'acceptată' if b.get('accepted') else b.get('code')} |")
    if g["balance"]:
        b = g["balance"]
        lines += ["", "### Joc", "", f"Sold: {b[0][1]:,} la tick {b[0][0]}, {b[-1][1]:,} la tick {b[-1][0]}."]
    if fin.get("top"):
        lines += ["", "### Clasament final", "", "| Loc | Echipă | Scor | Clasificare |", "|---|---|---|---|"]
        for k, row in enumerate(fin["top"], 1):
            name = row[0]
            lines.append(f"| {k} | {name}{' **(noi)**' if name == me else ''} | {row[1]:,} | {row[2] or ''} |")
    lines += ["", f"Acțiuni: {g['actions']}", "", f"Scrieri respinse (în afară de oferte): {len(g['rejected_writes'])}"]
    if g["counters"]:
        lines += ["", f"Contoarele botului la oprire: {g['counters']}"]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--team")
    args = ap.parse_args()
    run = Path(args.run)
    me = args.team or team_name(run)
    out = [analyse(g, me) for g in games(load(run))]
    md = [f"# Rulare pe serverul real: `{run.name}`", "", f"Echipa noastră: **{me}**", ""]
    md += [render(i, g, me) for i, g in enumerate(out, 1)]
    (run / "report.md").write_text("\n\n".join(md) + "\n", encoding="utf-8")
    (run / "report.json").write_text(json.dumps({"team": me, "games": out}, indent=1, default=str), encoding="utf-8")
    print(run / "report.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
