"""Copy finished runs on a real server (var/remote/<run>, git-ignored) into spicebot/battles/, the
history kept in the repository, and rebuild its index.

    .venv/bin/python experiments/battles_archive.py                  every finished run not yet archived
    .venv/bin/python experiments/battles_archive.py var/remote/<run>  one run
    .venv/bin/python experiments/battles_archive.py --unfinished var/remote/<run>
                                                                     a run stopped before its game ended
    .venv/bin/python experiments/battles_archive.py --export FILE.zip [--export ...]
                                                                     a full export of the practice server

Per battle: report.md and report.json (experiments/remote_report.py), the bot's journal and log,
meta.json and, when the launcher collected them, the snapshots of the whole game. A run whose
files contain anything that looks like an API key is refused, never copied.

A full export of the practice server (a zip with every team's contracts, prices, sales, bids and
the server's own log) goes to battles/exports/: the zip as it came, and next to it, unpacked,
everything but the three raw logs (events.jsonl, server.log, snapshots.jsonl: 20 MB a game, they
stay in the zip), so the analysis scripts (experiments/match_export/, experiments/auction_replay.py)
read the folder directly. An export is data from outside: it is scanned the same way and never run.
"""

from __future__ import annotations

import contextlib
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REMOTE = ROOT / "var" / "remote"
BATTLES = ROOT / "battles"
KEY = re.compile(r"team\d+-\d{4,}|X-Api-Key|SPICEBOT_API_KEY=\S")
FILES = ("report.md", "report.json", "meta.json", "bot.out", "snapshots.jsonl")
EXPORTS = BATTLES / "exports"
RAW_LOGS = ("events.jsonl", "server.log", "snapshots.jsonl")  # kept in the zip only


def finished_games(run: Path) -> list[dict]:
    out = []
    for path in sorted((run / "journal").glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if '"game_finished"' in line:
                with contextlib.suppress(ValueError):
                    out.append(json.loads(line))
    return out


def team_of(run: Path) -> str | None:
    log = run / "bot.out"
    found = re.findall(r'identified team="([^"]+)"', log.read_text(encoding="utf-8", errors="replace")) if log.exists() else []
    return found[-1] if found else None


def has_secret(run: Path) -> str | None:
    for path in run.rglob("*"):
        if path.is_file() and KEY.search(path.read_text(encoding="utf-8", errors="replace")):
            return str(path)
    return None


def archive(run: Path, *, unfinished: bool = False) -> Path | None:
    games = [g for g in finished_games(run) if (g.get("tick") or 0) > 0]
    if not games and not unfinished:
        return None  # nothing played to the end (a cancelled game, or a bot stopped in the lobby)
    leak = has_secret(run)
    if leak:
        print(f"REFUZAT {run.name}: ceva care arată ca o cheie API în {leak}", file=sys.stderr)
        return None
    subprocess.run([sys.executable, str(ROOT / "experiments" / "remote_report.py"), str(run)], check=True,
                   stdout=subprocess.DEVNULL)
    team = (team_of(run) or "echipa").replace(" ", "_")
    dest = BATTLES / f"{run.name}-{team}"
    dest.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        if (run / name).exists():
            shutil.copy2(run / name, dest / name)
    for sub in ("journal",):
        if (run / sub).is_dir():
            shutil.copytree(run / sub, dest / sub, dirs_exist_ok=True)
    return dest


def add_export(archive_path: Path) -> Path | None:
    """One export zip of the practice server into battles/exports/: the zip and its tables."""
    with zipfile.ZipFile(archive_path) as zf:
        names = [n for n in zf.namelist() if not n.endswith("/")]
        tops = {n.split("/", 1)[0] for n in names}
        if len(tops) != 1 or any(n.startswith("/") or ".." in Path(n).parts for n in names):
            print(f"REFUZAT {archive_path.name}: arhiva nu are un singur folder sau are căi în afara lui", file=sys.stderr)
            return None
        for n in names:
            if KEY.search(zf.read(n).decode("utf-8", errors="replace")):
                print(f"REFUZAT {archive_path.name}: ceva care arată ca o cheie API în {n}", file=sys.stderr)
                return None
        EXPORTS.mkdir(parents=True, exist_ok=True)
        shutil.copy2(archive_path, EXPORTS / archive_path.name)
        dest = EXPORTS / tops.pop()
        for n in names:
            rel = Path(n.split("/", 1)[1])
            if rel.name in RAW_LOGS:
                continue
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zf.read(n))
    return dest


def exports_index() -> list[str]:
    if not EXPORTS.is_dir():
        return []
    rows = []
    for d in sorted(p for p in EXPORTS.iterdir() if p.is_dir()):
        game = json.loads((d / "game.json").read_text()).get("status", {}) if (d / "game.json").exists() else {}
        results = json.loads((d / "results.json").read_text()) if (d / "results.json").exists() else {}
        table = results.get("standings") or []
        top = table[0] if table else {}
        score = top.get("finalScore")
        rows.append(
            f"| [{d.name}](exports/{d.name}/SUMMARY.md) | {game.get('gameId', '?')} ({game.get('gameName', '?')}) | "
            f"{game.get('mapName', '?')} | {len(table) or '?'} | {game.get('playingTicks', '?')} | "
            f"{top.get('teamName', '?')}{f' {score:,}' if isinstance(score, int) else ''} | "
            f"[zip](exports/{d.name}.zip) |"
        )
    return rows


def index() -> None:
    rows = []
    for d in sorted(p for p in BATTLES.iterdir() if p.is_dir() and p != EXPORTS):
        meta = json.loads((d / "meta.json").read_text()) if (d / "meta.json").exists() else {}
        rep = json.loads((d / "report.json").read_text()) if (d / "report.json").exists() else {"games": []}
        for g in rep.get("games", []):
            fin = g.get("finished")
            if not fin or not fin.get("tick"):
                played = len(g.get("balance") or [])
                if played:  # a run stopped before the end of its game
                    ours = g.get("ours") or []
                    rows.append(
                        f"| [{d.name}]({d.name}/report.md) | {meta.get('strategy', '?')} | {rep.get('team')} | - | "
                        f"oprit la tick {played} | - | - | "
                        f"{', '.join(f'{o['store']} ({o['high']:,})' for o in ours) or '-'} | {g['discovered'].get('teams')} |"
                    )
                continue
            ours = g.get("ours") or []
            winner = (fin.get("top") or [[None, None]])[0]
            rows.append(
                f"| [{d.name}]({d.name}/report.md) | {meta.get('strategy', '?')} | {rep.get('team')} | {fin.get('game')} | "
                f"**{fin.get('rank')} / {fin.get('teams')}** | {fin.get('score'):,} | {winner[0]} {winner[1]:,} | "
                f"{', '.join(f'{o['store']} ({o['high']:,})' for o in ours) or '-'} | {g['discovered'].get('teams')} |"
            )
    text = [
        "# Battles: istoricul meciurilor de antrenament jucate pe serverul neoficial al echipelor",
        "",
        "Serverul (`sap-hackathon-2026.durlea.com`) NU este al organizatorilor: este un server ținut de echipe între ele, "
        "ca să se compare înaintea concursului. Harta, setările și rivalii sunt cei aleși acolo, nu neapărat cei de la concurs. "
        "Fiecare folder este o rulare a botului pornită din `arena/remote.py`: raportul (`report.md`), jurnalul botului "
        "(`journal/*.jsonl`: fiecare eveniment, ofertă, acțiune și răspuns), logul (`bot.out`) și, unde lansatorul a "
        "colectat date, instantaneele jocului (`snapshots.jsonl`: clasament complet și starea tuturor magazinelor la 20 s). "
        "Indexul se reface cu `python experiments/battles_archive.py`. Analizele sunt în `docs/EXPERIMENTS.md` (E42 și următoarele).",
        "",
        "| Rulare | Strategie | Echipa | Joc | Loc | Scor | Câștigător | Magazine (preț) | Echipe în lobby |",
        "|---|---|---|---|---|---|---|---|---|",
        *rows,
        "",
    ]
    exports = exports_index()
    if exports:
        text += [
            "## Exporturile complete ale serverului (toate echipele)",
            "",
            "Arhivele primite de la cei care țin serverul, câte una pe meci: contractele, prețurile, vânzările și ofertele "
            "fiecărei echipe (`db/*.csv`), starea pe tick a echipelor și a magazinelor (`teams_by_tick.csv`, "
            "`stores_by_tick.csv`), harta (`world.json`) și rezultatul. Folderul despachetat are tot în afară de cele trei "
            "loguri brute (`events.jsonl`, `server.log`, `snapshots.jsonl`, circa 20 MB pe meci), care rămân în arhiva zip "
            "de lângă el. Analiza: `python3 -I experiments/match_export/teams.py battles/exports/<meci>/` (și `zones.py`, "
            "`suppliers.py`, `costs.py`, `auction.py`, `late_jump.py`), iar `experiments/auction_replay.py --export "
            "battles/exports/<meci>/` reia licitația reală cu unul dintre boții noștri în locul unei echipe.",
            "",
            "| Meci | Joc | Hartă | Echipe | Tickuri | Câștigător | Arhiva completă |",
            "|---|---|---|---|---|---|---|",
            *exports,
            "",
        ]
    (BATTLES / "README.md").write_text("\n".join(text), encoding="utf-8")


def main() -> int:
    BATTLES.mkdir(exist_ok=True)
    args = sys.argv[1:]
    unfinished = "--unfinished" in args
    zips = [Path(args[i + 1]).expanduser() for i, a in enumerate(args[:-1]) if a == "--export"]
    named = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] != "--export")]
    for path in zips:
        dest = add_export(path)
        if dest:
            print("export:", dest.relative_to(ROOT))
    runs = [Path(a) if Path(a).is_absolute() else ROOT / a for a in named]
    if not runs and not zips:
        runs = sorted(p for p in REMOTE.iterdir() if p.is_dir())
    for run in runs:
        dest = archive(run, unfinished=unfinished)
        if dest:
            print("arhivat:", dest.relative_to(ROOT))
    index()
    print((BATTLES / "README.md").relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
