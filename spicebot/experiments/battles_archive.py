"""Copy finished runs on a real server (var/remote/<run>, git-ignored) into spicebot/battles/, the
history kept in the repository, and rebuild its index.

    .venv/bin/python experiments/battles_archive.py                  every finished run not yet archived
    .venv/bin/python experiments/battles_archive.py var/remote/<run>  one run

Per battle: report.md and report.json (experiments/remote_report.py), the bot's journal and log,
meta.json and, when the launcher collected them, the snapshots of the whole game. A run whose
files contain anything that looks like an API key is refused, never copied.
"""

from __future__ import annotations

import contextlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REMOTE = ROOT / "var" / "remote"
BATTLES = ROOT / "battles"
KEY = re.compile(r"team\d+-\d{4,}|X-Api-Key|SPICEBOT_API_KEY=\S")
FILES = ("report.md", "report.json", "meta.json", "bot.out", "snapshots.jsonl")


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


def archive(run: Path) -> Path | None:
    games = [g for g in finished_games(run) if (g.get("tick") or 0) > 0]
    if not games:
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


def index() -> None:
    rows = []
    for d in sorted(p for p in BATTLES.iterdir() if p.is_dir()):
        meta = json.loads((d / "meta.json").read_text()) if (d / "meta.json").exists() else {}
        rep = json.loads((d / "report.json").read_text()) if (d / "report.json").exists() else {"games": []}
        for g in rep.get("games", []):
            fin = g.get("finished")
            if not fin or not fin.get("tick"):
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
    (BATTLES / "README.md").write_text("\n".join(text), encoding="utf-8")


def main() -> int:
    BATTLES.mkdir(exist_ok=True)
    runs = [Path(a) if Path(a).is_absolute() else ROOT / a for a in sys.argv[1:]] or sorted(p for p in REMOTE.iterdir() if p.is_dir())
    for run in runs:
        dest = archive(run)
        if dest:
            print("arhivat:", dest.relative_to(ROOT))
    index()
    print((BATTLES / "README.md").relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
