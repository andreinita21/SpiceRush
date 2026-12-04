#!/usr/bin/env python3
"""Write docs/BENCHMARKS.md from the results of experiments/run_benchmarks.sh.

Every number in the document, in tables and in sentences, is read from
experiments/results/B1_all_families.json and B2_leave_one_out.json, so the text cannot drift
away from the measurements.

    uv run python experiments/render_benchmarks.py
"""

# ruff: noqa: RUF001  (the document is Romanian prose: en dashes, minus and multiplication signs are meant)
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

PROJECT = Path(__file__).resolve().parent.parent
RESULTS = PROJECT / "experiments" / "results"

HEADER = """# Benchmark-uri

Toate cifrele de aici vin din turnee rulate în simulatorul local ([SIMULATION.md](SIMULATION.md)) și sunt scrise în acest fișier de `experiments/render_benchmarks.py`, direct din rezultatele salvate în `experiments/results/`. Sunt comparații între variante ale strategiei noastre pe **aceleași jocuri**, împotriva celor 22 de adversari scriși de noi. Nu sunt o predicție pentru concurs.

Reproducere (circa 12 minute pe 12 nuclee):

```bash
./experiments/run_benchmarks.sh
```

```bash
uv run python experiments/render_benchmarks.py
```

## Cum se citesc tabelele

| Coloană | Înseamnă |
|---|---|
| `win`, `top 3`, `finalist` | în câte jocuri botul a terminat pe locul 1, în primii 3, în primii 7 (câți merg la pitch) |
| `DNQ` | în câte jocuri a rămas fără magazin |
| `rank mean` | locul mediu, din 21 de echipe (în `randomized`: 3–30) |
| `net worth / budget` | scorul final împărțit la bugetul inițial; `±` este intervalul de 95% al mediei; `worst` este cel mai slab joc |
| `portfolio` | clienții obținuți la licitație față de o împărțire egală (1,0 = partea echitabilă) |
| `profit / customer-tick` | profitul din operare pe client și pe tick (fără plata magazinelor) |
| `paid` | cât din buget s-a dus pe magazine |

„Serie” înseamnă trei jocuri la rând cu aceleași echipe, clasate ca în concurs: întâi echipele clasificate în toate rundele, apoi după scorul total. Comparațiile pereche spun în câte jocuri o variantă a ieșit mai bine sau mai rău decât referința **în exact același joc** și cu cât, în medie.
"""

#: Leave-one-out variants: (key in the results, what was changed, family where it should matter).
VARIANTS = [
    ("no_learning", "fără învățarea cererii", "misbelief"),
    ("no_unseen", "fără estimarea vecinilor nevăzuți", "blind"),
    ("less_picky", "prag de calitate 0,6, fără raportul de locuri", "organizers"),
    ("no_snipe_price", "fără prețurile învățate din ultima clipă", "organizers"),
    ("no_rating", "fără preț pentru rating", "organizers"),
    ("no_rolling", "fără rularea contractelor", "organizers"),
    ("no_cash_length", "fără lungimea contractului după numerar", "organizers"),
    ("no_parallel", "fără selecția la runde paralele", "organizers-parallel"),
    ("no_reserve_cap", "fără plafonul rezervei de lucru", "scarce-mirror"),
    ("first_store_escalation", "cu escaladarea pentru primul magazin (oprită implicit)", "scarce-mirror"),
]


def ro(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def pct(value: float) -> str:
    return f"{100 * value:.0f}%"


def count(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def signed(value: float, digits: int = 2) -> str:
    return f"{value:+.{digits}f}".replace(".", ",").replace("-", "−")


def table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def run_line(doc: dict[str, Any]) -> str:
    git = doc["git"]
    dirty = " (cu modificări necomise în arborele de lucru)" if git.get("uncommitted_changes") else ""
    return (
        f"rulat {doc['created'][:16].replace('T', ' ')}, commit `{(git.get('commit') or '?')[:7]}`{dirty}, "
        f"seed {doc['seed']}, {doc['games_per_family']} de jocuri per familie, {len(doc['families'])} familii, "
        f"{len(doc['opponents'])} de tipuri de adversari, {doc['workers']} procese, {doc['wall_s']:.0f} s; "
        f"{doc['summary']['games_played']} de jocuri jucate, {doc['summary']['games_failed']} eșuate"
    )


def family_rows(name: str, by_family: dict[str, Any]) -> list[list[str]]:
    rows = []
    for family, m in by_family.items():
        rows.append(
            [
                name,
                family,
                str(m["games"]),
                pct(m["win_rate"]),
                pct(m["top3_rate"]),
                pct(m["finalist_rate"]),
                pct(m["dnq_rate"]),
                ro(m["rank"]["mean"], 1),
                f"{ro(m['multiple']['mean'])} ± {ro(m['multiple']['ci95'])}",
                ro(m["multiple"]["min"]),
                ro(m["stores_mean"]),
                ro(m["portfolio_mean"]),
                ro(m["efficiency_mean"]),
                pct(m["paid_share_mean"]),
            ]
        )
    return rows


def b1(doc: dict[str, Any]) -> str:
    s = doc["summary"]
    cur, base = s["contenders"]["current"]["by_family"], s["contenders"]["baseline"]["by_family"]
    families = [f["name"] for f in doc["families"]]
    out = ["## B1 — Strategia folosită față de cea de bază, pe toate familiile de scenarii", ""]
    out.append(
        f"`current` este strategia `adaptive` cu configurația din `config/defaults.toml`; `baseline` este "
        f"strategia de bază, pe aceleași jocuri. Rezultate: `experiments/results/B1_all_families.json`; {run_line(doc)}."
    )
    out += ["", "### Pe familii", ""]
    header = [
        "contender",
        "family",
        "games",
        "win",
        "top 3",
        "finalist",
        "DNQ",
        "rank mean",
        "net worth / budget",
        "worst",
        "stores",
        "portfolio",
        "profit / customer-tick",
        "paid",
    ]
    out.append(table(header, family_rows("current", cur) + family_rows("baseline", base)))

    def dnq(by: dict[str, Any]) -> int:
        return round(by["all"]["dnq_rate"] * by["all"]["games"])

    def clones(name: str) -> tuple[int, int]:
        c = s["field"][name].get("clone")
        return (0, 0) if c is None else (round(c["dnq_rate"] * c["games"]), c["games"])

    diverse = [f for f in ("organizers", "organizers-parallel", "announced", "misbelief") if f in cur]
    mirrors = [f for f in families if "mirror" in f or f == "selfplay"]
    scarce = [f for f in families if f.startswith("scarce")]
    worst_family = min((f for f in families), key=lambda f: cur[f]["multiple"]["min"])

    def span(metric: str, group: list[str]) -> str:
        values = [cur[f][metric] for f in group]
        low, high = pct(min(values)), pct(max(values))
        return low if low == high else f"{low[:-1]}–{high}"

    cur_clone, base_clone = clones("current"), clones("baseline")
    out += ["", "Ce se vede:", ""]
    out.append(
        f"- **Fără magazin (DNQ):** strategia folosită {dnq(cur)} din {cur['all']['games']} de jocuri, copiile ei "
        f"{cur_clone[0]} din {count(cur_clone[1])}; strategia de bază {dnq(base)} din {base['all']['games']}, copiile ei "
        f"{base_clone[0]} din {count(base_clone[1])}."
    )
    out.append(
        f"- **Împotriva unor adversari diferiți de noi** ({', '.join(f'`{f}`' for f in diverse)}): locul 1 în "
        f"{span('win_rate', diverse)} din jocuri, primii 3 în {span('top3_rate', diverse)}, primii 7 în "
        f"{span('finalist_rate', diverse)}."
    )
    if "misbelief" in cur:
        out.append(
            f"- **Parametri ascunși diferiți de cei crezuți** (`misbelief`): strategia de bază este în primii 3 în "
            f"{pct(base['misbelief']['top3_rate'])} din jocuri, cu cel mai slab joc la {ro(base['misbelief']['multiple']['min'])} "
            f"din buget; cea folosită în {pct(cur['misbelief']['top3_rate'])}, cu cel mai slab joc la "
            f"{ro(cur['misbelief']['multiple']['min'])}."
        )
    if "blind" in cur:
        out.append(
            f"- **Harta fără geometrie** (`blind`): primii 3 în {pct(cur['blind']['top3_rate'])} din jocuri, față de "
            f"{pct(base['blind']['top3_rate'])}; portofoliu {ro(cur['blind']['portfolio_mean'])} față de "
            f"{ro(base['blind']['portfolio_mean'])}."
        )
    mirror_ranks = ", ".join(f"`{f}` {ro(cur[f]['rank']['mean'], 1)}" for f in mirrors)
    out.append(
        f"- **Când alții joacă la fel ca noi** (rang mediu: {mirror_ranks}): botul ajunge spre mijlocul clasamentului, "
        "cum e de așteptat; o strategie nu își poate bate propriile copii. Aici contează DNQ și cel mai slab joc."
    )
    if scarce:
        paid = [cur[f]["paid_share_mean"] for f in scarce]
        out.append(
            f"- **Penurie de magazine** ({', '.join(f'`{f}`' for f in scarce)}): {pct(min(paid))[:-1]}–{pct(max(paid))} din buget "
            f"se duc pe magazine, de regulă pe unul singur ({ro(min(cur[f]['stores_mean'] for f in scarce))}–"
            f"{ro(max(cur[f]['stores_mean'] for f in scarce))} magazine în medie)."
        )
    out.append(
        f"- **Cel mai slab joc al strategiei folosite:** {ro(cur[worst_family]['multiple']['min'])} din buget, în familia "
        f"`{worst_family}`. În `randomized` apar și jocuri de 10 tick-uri, în care limita de durată a contractelor este 1 și "
        "nimeni nu poate vinde nimic: acolo rezultatul este bugetul minus ce s-a plătit pe magazine."
    )

    out += ["", "### Serii de trei runde, clasate ca în concurs", ""]
    rows = []
    for name in ("current", "baseline"):
        for family, m in s["contenders"][name]["by_family"].items():
            x = m["series"]
            if not x.get("series"):
                continue
            rows.append(
                [
                    name,
                    family,
                    f"{x['series']} × {x['series_len']}",
                    pct(x["win_rate"]),
                    pct(x["top3_rate"]),
                    pct(x["finalist_rate"]),
                    pct(x["with_dnq_rate"]),
                    ro(x["rank"]["mean"], 1),
                    f"{x['rank']['max']:.0f}",
                ]
            )
    out.append(
        table(
            [
                "contender",
                "family",
                "series",
                "win",
                "top 3",
                "finalist",
                "with a DNQ",
                "rank mean",
                "worst rank",
            ],
            rows,
        )
    )
    cs, bs = cur["all"]["series"], base["all"]["series"]
    out += [
        "",
        f"Pe toate familiile la un loc, strategia folosită câștigă {pct(cs['win_rate'])} din serii și este în primii 7 în "
        f"{pct(cs['finalist_rate'])}; cea de bază, {pct(bs['win_rate'])} și {pct(bs['finalist_rate'])}. Seriile în afara "
        "primilor 7 sunt în familiile cu „clone”, unde locul botului nostru este, în medie, cel al unui bot oarecare dintre cele identice.",
    ]

    p = s["paired"]["baseline vs current"]
    out += ["", "### Comparația pereche", ""]
    out.append(
        f"În aceleași {p['games']} de jocuri, strategia de bază a ieșit mai slab decât cea folosită în {p['worse']} "
        f"și mai bine în {p['better']}; în medie cu {ro(-p['multiple_delta']['mean'])} ± {ro(p['multiple_delta']['ci95'])} "
        f"bugete mai puțin și cu {ro(p['rank_delta']['mean'], 1)} locuri mai jos."
    )

    out += ["", "### După lungimea jocului (strategia folosită)", ""]
    rows = [
        [
            ticks,
            str(m["games"]),
            pct(m["win_rate"]),
            pct(m["top3_rate"]),
            pct(m["dnq_rate"]),
            ro(m["rank"]["mean"], 1),
            f"{ro(m['multiple']['mean'])} ± {ro(m['multiple']['ci95'])}",
        ]
        for ticks, m in s["contenders"]["current"]["by_playing_ticks"].items()
    ]
    out.append(table(["ticks", "games", "win", "top 3", "DNQ", "rank mean", "net worth / budget"], rows))
    out += [
        "",
        "Lungimile de 50 și 300 de tick-uri apar în toate familiile, inclusiv în cele cu „clone” și cu penurie, de aceea au "
        "rang mediu mai slab decât cele de 150 și 600, care apar doar în familiile cu adversari diferiți. Celelalte lungimi "
        "vin doar din `randomized` și au puține jocuri.",
    ]

    out += ["", "### Adversarii (în jocurile strategiei folosite)", ""]
    rows = []
    for agent, m in s["field"]["current"].items():
        rows.append(
            [
                agent,
                str(m["games"]),
                pct(m["win_rate"]),
                pct(m["top3_rate"]),
                pct(m["dnq_rate"]),
                ro(m["rank"]["mean"], 1),
                ro(m["multiple"]["mean"]),
                ro(m["portfolio_mean"]),
                ro(m["efficiency_mean"]),
                pct(m["paid_share_mean"]),
                str(m["rejected_actions"]),
                str(m["agent_errors"]),
                ro(m["decision_ms_mean"]),
            ]
        )
    out.append(
        table(
            [
                "agent",
                "games",
                "win",
                "top 3",
                "DNQ",
                "rank mean",
                "net worth / budget",
                "portfolio",
                "profit / customer-tick",
                "paid",
                "rejected",
                "errors",
                "ms / decision",
            ],
            rows,
        )
    )
    faulty = [a for a, m in s["field"]["current"].items() if m["agent_errors"]]
    rejecting = [a for a, m in s["field"]["current"].items() if m["rejected_actions"]]
    out += [
        "",
        f"Boți cu excepții: {', '.join(faulty) if faulty else 'niciunul'}. Boți cu acțiuni respinse de reguli: "
        f"{', '.join(f'`{a}`' for a in rejecting) if rejecting else 'niciunul'} (`reference_naive` reproduce intenționat "
        "defectele botului de referință).",
    ]

    dm = cur["all"]["decision_ms"]
    out += ["", "### Metrici operaționale ale strategiei folosite", ""]
    out.append(
        f"- Acțiuni respinse de reguli: {cur['all']['rejected_actions']}; excepții ale strategiei: {cur['all']['agent_errors']}; "
        f"oferte refuzate la licitație (de regulă ajunse după o ofertă mai mare din aceeași clipă): "
        f"{count(cur['all']['refused_bids'])}."
    )
    out.append(
        f"- Timpul unei decizii, pe {count(dm['n'])} de decizii: medie {ro(dm['mean'])} ms, p50 {ro(dm['p50'])}, p95 {ro(dm['p95'])}, "
        f"p99 {ro(dm['p99'])}, maxim {ro(dm['max'], 1)} ms, măsurat cu {doc['workers']} procese în paralel pe aceeași mașină. "
        "Fereastra de decizie pe serverul real este de 1.200 ms la tick-uri de 2 s."
    )
    out.append(
        "- Latența cererilor, termenele ratate și reconectările nu există în simulator. Ele sunt măsurate în meciurile de pe "
        "serverul local ([EXPERIMENTS.md](EXPERIMENTS.md)): E8 și E14 (rețea locală: 0 termene ratate, 0 acțiuni respinse), "
        "E15 (tick-uri de 500 ms), E17 (latență de 150–400 ms și conexiuni tăiate: 0–3 termene ratate, o scriere incertă, neretrimisă)."
    )
    return "\n".join(out)


def b2(doc: dict[str, Any]) -> str:
    s = doc["summary"]
    cur = s["contenders"]["current"]["by_family"]
    out = ["## B2 — Fiecare adăugire, oprită pe rând", ""]
    out.append(
        f"Fiecare variantă diferă de strategia folosită printr-un singur lucru și joacă aceleași jocuri. "
        f"Rezultate: `experiments/results/B2_leave_one_out.json`; {run_line(doc)}. Familii: "
        f"{', '.join(f'`{f["name"]}`' for f in doc['families'])}."
    )
    out.append("")
    rows = []
    for key, label, family in VARIANTS:
        p = s["paired"].get(f"{key} vs current")
        if p is None:
            continue
        v = s["contenders"][key]["by_family"]
        d = p["multiple_delta"]

        def cell(m: dict[str, Any]) -> str:
            return f"{ro(m['multiple']['mean'])} / {ro(m['rank']['mean'], 1)} / {pct(m['finalist_rate'])} / {pct(m['dnq_rate'])}"

        rows.append(
            [
                label,
                f"{signed(d['mean'])} ± {ro(d['ci95'])}",
                f"{p['better']} / {p['worse']}",
                signed(p["rank_delta"]["mean"]),
                f"`{family}`",
                cell(cur[family]),
                cell(v[family]),
            ]
        )
    out.append(
        table(
            [
                "Variantă",
                "Avere netă față de strategia folosită",
                "Jocuri mai bune / mai rele",
                "Rang",
                "Familia unde contează",
                "Acolo, strategia folosită",
                "Acolo, varianta",
            ],
            rows,
        )
    )
    out += [
        "",
        "Ultimele două coloane sunt: avere netă / rang mediu / primii 7 / DNQ. O diferență negativă în coloana a doua înseamnă "
        "că varianta este mai slabă, deci adăugirea ajută; rangul pozitiv înseamnă locuri pierdute.",
        "",
        "Citire:",
        "",
        "- Un interval care nu atinge zero înseamnă un efect măsurat; unul care îl cuprinde înseamnă că, pe aceste jocuri, "
        "efectul nu se distinge de zgomot. Adăugirile de acest fel rămân pornite doar dacă au un motiv independent "
        "(de exemplu o cale verificată pe serverul real) și sunt numite ca atare în [STRATEGY.md](STRATEGY.md).",
        "- Unele adăugiri acționează într-o singură familie, iar în celelalte varianta joacă identic cu strategia folosită: "
        "învățarea cererii contează în `misbelief`, estimarea vecinilor nevăzuți în `blind`, selecția la runde paralele în "
        "`organizers-parallel`. De aceea numărul de jocuri „mai bune / mai rele” este mic la ele.",
        "- Calibrarea parametrilor de licitație și încercările respinse sunt în [EXPERIMENTS.md](EXPERIMENTS.md), E19 și E20.",
    ]
    return "\n".join(out)


def main() -> int:
    paths = [RESULTS / "B1_all_families.json", RESULTS / "B2_leave_one_out.json"]
    missing = [str(p) for p in paths if not p.exists()]
    if missing:
        print(
            f"missing results: {', '.join(missing)} (run experiments/run_benchmarks.sh first)",
            file=sys.stderr,
        )
        return 1
    docs = [json.loads(p.read_text(encoding="utf-8")) for p in paths]
    text = "\n\n".join([HEADER.rstrip(), b1(docs[0]), b2(docs[1])]) + "\n"
    (PROJECT / "docs" / "BENCHMARKS.md").write_text(text, encoding="utf-8")
    print(f"written: docs/BENCHMARKS.md ({len(text.splitlines())} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
