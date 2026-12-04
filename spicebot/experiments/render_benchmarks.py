#!/usr/bin/env python3
"""Write docs/BENCHMARKS.md from the results of experiments/run_benchmarks.sh (B1, B2, B4) and
experiments/run_evaluation.sh (B3).

Every number in the document, in tables and in sentences, is read from the JSON files in
experiments/results/, so the text cannot drift away from the measurements. A section whose
results are missing is left out, with a warning.

    uv run python experiments/render_benchmarks.py [--results DIR] [--out FILE]
"""

# ruff: noqa: RUF001  (the document is Romanian prose: en dashes, minus and multiplication signs are meant)
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

PROJECT = Path(__file__).resolve().parent.parent
RESULTS = PROJECT / "experiments" / "results"

HEADER = """# Benchmark-uri

Toate cifrele de aici vin din turnee rulate în simulatorul local ([SIMULATION.md](SIMULATION.md)) și sunt scrise în acest fișier de `experiments/render_benchmarks.py`, direct din rezultatele salvate în `experiments/results/`. Sunt comparații între variante ale strategiei noastre pe **aceleași jocuri**, împotriva unor adversari scriși de noi. Nu sunt o predicție pentru concurs.

Sunt două feluri de rezultate, ținute separat:

- **de dezvoltare** (B1, B2, B4): pe scenariile și adversarii cu care strategia a fost construită și calibrată. Spun ce aduce fiecare decizie, nu cât de bine generalizează.
- **de evaluare** (B3): pe jocuri, scenarii și adversari care nu fuseseră folosiți la dezvoltare, rulate o singură dată, după ce strategia a fost înghețată. Evaluarea a găsit defecte, strategia a fost reparată, iar **B5** arată strategia reparată pe jocuri noi de același fel.

Reproducere (circa 20 de minute și o oră pe 12 nuclee; B3 nu se mai rulează: rezultatele lui sunt păstrate așa cum au ieșit):

```bash
./experiments/run_benchmarks.sh
```

```bash
./experiments/run_confirmation.sh
```

```bash
uv run python experiments/render_benchmarks.py
```

## Cum se citesc tabelele

| Coloană | Înseamnă |
|---|---|
| `win`, `top 3`, `top 5`, `finalist` | în câte jocuri botul a terminat pe locul 1, în primii 3, în primii 5, în primii 7 (câți merg la pitch) |
| `DNQ` | în câte jocuri a rămas fără magazin |
| `rank` | locul mediu și cel median, din 21 de echipe dacă familia nu spune altfel |
| `net worth / budget` | scorul final împărțit la bugetul inițial; `±` este intervalul de 95% al mediei |
| `worst / median / best` | cel mai slab joc, jocul median și cel mai bun, în aceeași unitate |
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
    ("no_value_ceiling", "fără plafonul de valoare la licitație", "organizers"),
    ("no_stock_guard", "fără garda de stoc la prețul pentru rating", "misbelief"),
    ("no_first_store_protection", "fără protecția primului magazin în piețe aglomerate", "scarce-mirror"),
    ("no_margin_length", "fără lungimea contractului după marjă", "misbelief"),
    ("no_cash_cap", "fără limita după soldul rivalilor", "scarce-mirror"),
]

#: Held-out evaluation runs: (file stem, what is new, scenario families, opponents).
EVALUATION = [
    ("B3_new_games", "doar jocurile", "de dezvoltare", "de dezvoltare"),
    ("B3_new_scenarios", "scenariile", "de evaluare", "de dezvoltare"),
    ("B3_new_opponents", "adversarii", "de dezvoltare", "doar cei de evaluare"),
    ("B3_new_scenarios_and_opponents", "scenariile și adversarii", "de evaluare", "doar cei de evaluare"),
]

#: After the repairs (E25): (file stem, scenario families, opponents, the B3 run on other games
#: of the same kind, and the same B3 games played again by the repaired strategy).
CONFIRMATION = [
    ("B5_known_scenarios_known_opponents", "de dezvoltare", "de dezvoltare", "B3_new_games"),
    ("B5_evaluation_scenarios_known_opponents", "de evaluare", "de dezvoltare", "B3_new_scenarios"),
    ("B5_known_scenarios_evaluation_opponents", "de dezvoltare", "de evaluare", "B3_new_opponents"),
    (
        "B5_evaluation_scenarios_evaluation_opponents",
        "de evaluare",
        "de evaluare",
        "B3_new_scenarios_and_opponents",
    ),
]
#: A family is listed among those the repairs changed when its mean rank moved by at least this much.
MOVED_RANKS = 0.3
REPAIRS = [
    ("frozen", "toate oprite (strategia evaluată în B3)"),
    ("no_first_store_protection", "fără protecția primului magazin"),
    ("no_stock_guard", "fără garda de stoc la prețul pentru rating"),
    ("no_margin_length", "fără lungimea contractului după marjă"),
    ("no_cash_cap", "fără limita după soldul rivalilor"),
]

#: Scale experiment (E22): (file stem, family, variant key, what the variant changes).
SCALE_PARAMETERS = [
    ("E22_spread_dear_goods", "dear-goods", "spread_scaled", "`demand_min_spread` 2 → 20 credite"),
    ("E22_spread_cheap_goods", "cheap-goods", "spread_scaled", "`demand_min_spread` 2 → 0,55 credite"),
    ("E22_min_order_tiny_market", "tiny-market", "min_order_1", "`min_order_qty` 3 → 1"),
]
CEILINGS = [
    ("no_value_ceiling", "fără plafon"),
    ("ceiling_100", "plafon 1,0"),
    ("ceiling_050", "plafon 0,5"),
    ("current", "plafon 0,25 (folosit)"),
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


def counted(value: int, noun: str) -> str:
    """A count with its noun, the Romanian way: "8 tipuri", but "22 de tipuri" and "120 de jocuri"."""
    tail = value % 100
    return f"{value} {noun}" if 0 < tail < 20 else f"{value} de {noun}"


def run_line(doc: dict[str, Any]) -> str:
    git = doc["git"]
    dirty = " (cu modificări necomise în cod sau în configurare)" if git.get("uncommitted_changes") else ""
    return (
        f"rulat {doc['created'][:16].replace('T', ' ')}, commit `{(git.get('commit') or '?')[:7]}`{dirty}, "
        f"seed {doc['seed']}, {counted(doc['games_per_family'], 'jocuri')} per familie, "
        f"{counted(len(doc['families']), 'familii')}, {counted(len(doc['opponents']), 'tipuri de adversari')}, "
        f"{counted(doc['workers'], 'procese')}, {doc['wall_s']:.0f} s; "
        f"{counted(doc['summary']['games_played'], 'jocuri')} jucate, {doc['summary']['games_failed']} eșuate"
    )


FAMILY_HEADER = [
    "contender",
    "family",
    "games",
    "win",
    "top 3",
    "top 5",
    "finalist",
    "DNQ",
    "rank mean / median",
    "net worth / budget",
    "worst / median / best",
    "stores",
    "portfolio",
    "profit / customer-tick",
    "paid",
]


def spread(d: dict[str, Any]) -> str:
    return f"{ro(d['min'])} / {ro(d['median'])} / {ro(d['max'])}"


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
                pct(m["top5_rate"]),
                pct(m["finalist_rate"]),
                pct(m["dnq_rate"]),
                f"{ro(m['rank']['mean'], 1)} / {m['rank']['median']:.0f}",
                f"{ro(m['multiple']['mean'])} ± {ro(m['multiple']['ci95'])}",
                spread(m["multiple"]),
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
    out.append(table(FAMILY_HEADER, family_rows("current", cur) + family_rows("baseline", base)))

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
            f"- **Zonele magazinelor ascunse până la licitația fiecăruia** (`blind`): primii 3 în "
            f"{pct(cur['blind']['top3_rate'])} din jocuri, față de {pct(base['blind']['top3_rate'])}; portofoliu "
            f"{ro(cur['blind']['portfolio_mean'])} față de {ro(base['blind']['portfolio_mean'])}."
        )
        if "organizers" in cur:
            seen, hidden = cur["organizers"], cur["blind"]
            out.append(
                "- **Ce valorează harta cunoscută de la început.** `organizers` și `blind` diferă doar prin asta. "
                f"Strategia folosită, cu harta cunoscută: locul 1 în {pct(seen['win_rate'])} din jocuri, primii 3 în "
                f"{pct(seen['top3_rate'])}, rang mediu {ro(seen['rank']['mean'], 1)}, portofoliu "
                f"{ro(seen['portfolio_mean'])}, {pct(seen['paid_share_mean'])} din buget plătit pe magazine; cu zonele "
                f"ascunse: {pct(hidden['win_rate'])}, {pct(hidden['top3_rate'])}, {ro(hidden['rank']['mean'], 1)}, "
                f"{ro(hidden['portfolio_mean'])}, {pct(hidden['paid_share_mean'])}. De la modificarea organizatorilor din "
                "4 decembrie, serverul publică magazinele fiecărei zone, deci prima situație este cea de pe harta "
                "Default ([EXPERIMENTS.md](EXPERIMENTS.md), E28). Cele două familii nu joacă aceleași jocuri, deci "
                "comparația nu este pe perechi."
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
    usage = doc.get("process")
    if usage:
        out.append(
            f"- Resurse pentru întregul turneu: {ro(usage['cpu_s'], 0)} s de procesor în total, cel mult "
            f"{ro(usage['max_rss_mb'], 0)} MB de memorie per proces. Botul real, într-un meci întreg pe serverul local: "
            "circa 1,3 s de procesor și 48 MB (E23, E26, E28 în [EXPERIMENTS.md](EXPERIMENTS.md))."
        )
    out.append(
        "- Latența cererilor, termenele ratate și reconectările nu există în simulator. Ele sunt măsurate în meciurile de pe "
        "serverul local ([EXPERIMENTS.md](EXPERIMENTS.md)): E8, E14 și E28 (rețea locală: 0 termene ratate, 0 acțiuni respinse), "
        "E15 (tick-uri de 500 ms), E17 și E26 (latență de 150–400 ms și conexiuni tăiate: 0–3 termene ratate la tick-uri de 2 s, "
        "o scriere incertă, neretrimisă; la tick-uri de 500 ms aceeași rețea depășește fereastra de decizie), "
        "E27 (limite de trafic de 50–100 de ori sub cele documentate: botul rămâne funcțional, dar trimite 20–60% din acțiuni)."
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
        "- Ultimele cinci adăugiri (plafonul de valoare, garda de stoc, protecția primului magazin, lungimea după marjă, "
        "limita după soldul rivalilor) "
        "aproape nu se ating pe aceste familii: au fost făcute pentru condiții pe care familiile de dezvoltare nu le conțin. "
        "Efectul lor este măsurat în B4 și B5.",
    ]
    return "\n".join(out)


def paired_sentence(p: dict[str, Any]) -> str:
    d = p["multiple_delta"]
    return (
        f"mai slabă în {p['worse']} din {p['games']} de jocuri, mai bună în {p['better']}; în medie "
        f"{signed(d['mean'])} ± {ro(d['ci95'])} bugete și {signed(p['rank_delta']['mean'], 1)} locuri"
    )


def b3(docs: dict[str, dict[str, Any]], reference: dict[str, Any]) -> str:
    first = next(iter(docs.values()))
    out = ["## B3 — Evaluare pe jocuri nefolosite la dezvoltare", ""]
    out.append(
        f"Strategia și configurația ei au fost înghețate (commit `{(first['git'].get('commit') or '?')[:7]}`) înainte de "
        f"aceste rulări, care s-au făcut o singură dată, cu seed {first['seed']} (dezvoltarea a folosit seed-uri de o cifră). "
        "Familiile de evaluare sunt în [`config/holdout.toml`](../config/holdout.toml); adversarii de evaluare, în "
        "`sim/opponents/holdout.py`, au fost scriși separat, fără acces la strategia noastră. Înaintea acestor rulări au "
        "jucat în același câmp cu ea o singură dată: un turneu de 30 de jocuri prin care autorul lor le-a verificat "
        "legalitatea; din el, la dezvoltarea strategiei s-au văzut doar rândurile adversarilor noi, iar strategia nu s-a "
        "mai schimbat după aceea. Unde joacă doar adversarii de evaluare, fiecare tip apare de mai multe ori în același "
        "joc. Rândul de reper este benchmarkul de dezvoltare al aceleiași strategii înghețate."
    )
    out.append("")
    out.append(
        "O precizare despre cât de „nevăzute” sunt scenariile: familiile de evaluare au fost definite înaintea "
        "experimentului E22, iar plafonul de valoare a fost adăugat după aceea, pe scenarii de dezvoltare separate, dar "
        "știind că printre familiile de evaluare sunt și economii la altă scară (`eval-rich`, `eval-poor`, "
        "`eval-dear-goods`). Niciun joc din ele nu a fost rulat înainte de înghețare."
    )
    out.append("")
    header = [
        "ce este nou",
        "scenarii",
        "adversari",
        "contender",
        "games",
        "win",
        "top 3",
        "top 5",
        "finalist",
        "DNQ",
        "rank mean / median",
        "net worth / budget",
        "worst / median / best",
        "series won",
        "series in top 7",
    ]

    def rows(label: str, families: str, opponents: str, doc: dict[str, Any]) -> list[list[str]]:
        result = []
        for name in ("current", "baseline"):
            m = doc["summary"]["contenders"][name]["by_family"]["all"]
            x = m["series"]
            result.append(
                [
                    label,
                    families,
                    opponents,
                    name,
                    str(m["games"]),
                    pct(m["win_rate"]),
                    pct(m["top3_rate"]),
                    pct(m["top5_rate"]),
                    pct(m["finalist_rate"]),
                    pct(m["dnq_rate"]),
                    f"{ro(m['rank']['mean'], 1)} / {m['rank']['median']:.0f}",
                    f"{ro(m['multiple']['mean'])} ± {ro(m['multiple']['ci95'])}",
                    spread(m["multiple"]),
                    pct(x["win_rate"]),
                    pct(x["finalist_rate"]),
                ]
            )
        return result

    body = rows("nimic (reperul de dezvoltare)", "de dezvoltare", "de dezvoltare", reference)
    for stem, label, families, opponents in EVALUATION:
        if stem in docs:
            body += rows(label, families, opponents, docs[stem])
    out.append(table(header, body))
    out += ["", "Rulările:", ""]
    for stem, _, _, _ in EVALUATION:
        if stem in docs:
            out.append(f"- `experiments/results/{stem}.json`: {run_line(docs[stem])}.")
    out += ["", "Comparația pereche cu strategia de bază, pe aceleași jocuri:", ""]
    for stem, label, _, _ in EVALUATION:
        if stem in docs:
            p = docs[stem]["summary"]["paired"]["baseline vs current"]
            out.append(f"- nou: {label} — strategia de bază este {paired_sentence(p)}.")

    out += [
        "",
        "**Ce a urmat.** Rezultatele de mai sus au arătat patru defecte, descrise în "
        "[EXPERIMENTS.md](EXPERIMENTS.md), E24. Strategia a fost schimbată din cauza lor (E25), deci B3 este "
        "evaluarea strategiei de la commit-ul de mai sus, nu a celei folosite acum; pentru aceea vezi B5.",
    ]
    for stem, label, _, _ in EVALUATION:
        if stem not in docs or "scenarios" not in stem:
            continue
        doc = docs[stem]
        cur = doc["summary"]["contenders"]["current"]["by_family"]
        base = doc["summary"]["contenders"]["baseline"]["by_family"]
        out += ["", f"### Pe familiile de evaluare (nou: {label})", ""]
        out.append(table(FAMILY_HEADER, family_rows("current", cur) + family_rows("baseline", base)))
        described = "; ".join(f"`{f['name']}`: {f['description'].rstrip('.')}" for f in doc["families"])
        out += ["", f"Familiile: {described}."]
        ranked = sorted((f["name"] for f in doc["families"]), key=lambda f: -cur[f]["rank"]["mean"])
        weakest = ", ".join(
            f"`{f}` (rang mediu {ro(cur[f]['rank']['mean'], 1)}, primii 7 în {pct(cur[f]['finalist_rate'])})"
            for f in ranked[:3]
        )
        out += ["", f"Cele mai slabe trei familii ale strategiei folosite: {weakest}."]

    for stem, label, _, _ in EVALUATION:
        if stem not in docs or "opponents" not in stem:
            continue
        s = docs[stem]["summary"]
        out += ["", f"### Adversarii de evaluare (nou: {label})", ""]
        body = []
        for agent, m in s["field"]["current"].items():
            body.append(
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
                ],
                body,
            )
        )
    return "\n".join(out)


def games(rate: float, total: int) -> str:
    return f"{round(rate * total)} din {total}"


def b5(docs: dict[str, dict[str, Any]], evaluation: dict[str, dict[str, Any]], results: Path) -> str:
    first = next(iter(docs.values()))
    out = ["## B5 — După reparații, pe jocuri noi", ""]
    out.append(
        "Evaluarea B3 a scos la iveală patru defecte ([EXPERIMENTS.md](EXPERIMENTS.md), E24), reparate în E25. "
        "Reparațiile au fost construite pe jocurile din B3, deci acelea nu mai pot spune dacă reparațiile țin. Aici "
        f"strategia reparată joacă jocuri pe care nu le-a văzut nimeni (seed {first['seed']}), în aceleași patru combinații. "
        "**Scenariile și adversarii sunt însă cei din B3, deci nu mai sunt nevăzuți:** B5 verifică doar că reparațiile "
        "nu sunt potrivite pe un seed, nu că generalizează la alți adversari. `frozen` este strategia așa cum a fost "
        "evaluată în B3 (toate reparațiile oprite), pe aceleași jocuri."
    )
    out.append("")
    header = [
        "scenarii",
        "adversari",
        "contender",
        "games",
        "win",
        "top 3",
        "top 5",
        "finalist",
        "DNQ",
        "rank mean / median",
        "net worth / budget",
        "worst / median / best",
        "series won",
        "series in top 7",
        "series with a DNQ",
    ]
    body = []
    for stem, families, opponents, _ in CONFIRMATION:
        if stem not in docs:
            continue
        for name in ("current", "frozen", "baseline"):
            m = docs[stem]["summary"]["contenders"][name]["by_family"]["all"]
            x = m["series"]
            body.append(
                [
                    families,
                    opponents,
                    name,
                    str(m["games"]),
                    pct(m["win_rate"]),
                    pct(m["top3_rate"]),
                    pct(m["top5_rate"]),
                    pct(m["finalist_rate"]),
                    games(m["dnq_rate"], m["games"]),
                    f"{ro(m['rank']['mean'], 1)} / {m['rank']['median']:.0f}",
                    f"{ro(m['multiple']['mean'])} ± {ro(m['multiple']['ci95'])}",
                    spread(m["multiple"]),
                    pct(x["win_rate"]),
                    pct(x["finalist_rate"]),
                    pct(x["with_dnq_rate"]),
                ]
            )
    out.append(table(header, body))
    out += ["", "Rulările:", ""]
    for stem, *_ in CONFIRMATION:
        if stem in docs:
            out.append(f"- `experiments/results/{stem}.json`: {run_line(docs[stem])}.")

    out += ["", "### Fiecare reparație, oprită pe rând", ""]
    out.append(
        "Aceleași jocuri; diferențele sunt ale variantei față de strategia folosită. La avere netă, o valoare negativă "
        "înseamnă că varianta fără reparație iese mai slab, deci reparația ajută. La rang este invers: o valoare "
        "pozitivă înseamnă că varianta ajunge mai jos în clasament. „Mai bune / mai rele” numără jocurile în care "
        "varianta a ieșit mai bine, respectiv mai rău decât strategia folosită."
    )
    out.append("")
    body = []
    for stem, families, opponents, _ in CONFIRMATION:
        if stem not in docs:
            continue
        s = docs[stem]["summary"]
        cur = s["contenders"]["current"]["by_family"]["all"]
        for key, label in REPAIRS:
            p = s["paired"].get(f"{key} vs current")
            if p is None:
                continue
            v = s["contenders"][key]["by_family"]["all"]
            d = p["multiple_delta"]
            body.append(
                [
                    families,
                    opponents,
                    label,
                    f"{signed(d['mean'])} ± {ro(d['ci95'])}",
                    f"{p['better']} / {p['worse']} / {p['equal']}",
                    f"{signed(p['rank_delta']['mean'])} ± {ro(p['rank_delta']['ci95'])}",
                    f"{games(v['dnq_rate'], v['games'])} / {games(cur['dnq_rate'], cur['games'])}",
                    f"{ro(v['multiple']['min'])} / {ro(cur['multiple']['min'])}",
                ]
            )
    out.append(
        table(
            [
                "scenarii",
                "adversari",
                "variantă",
                "avere netă",
                "jocuri mai bune / mai rele / egale",
                "rang",
                "DNQ: varianta / strategia folosită",
                "cel mai slab joc: varianta / strategia folosită",
            ],
            body,
        )
    )

    moved = []
    for stem, families, opponents, _ in CONFIRMATION:
        if stem not in docs:
            continue
        contenders = docs[stem]["summary"]["contenders"]
        cur, old = contenders["current"]["by_family"], contenders["frozen"]["by_family"]
        for family in (f["name"] for f in docs[stem]["families"]):
            a, b = cur[family], old[family]
            if abs(a["rank"]["mean"] - b["rank"]["mean"]) < MOVED_RANKS and a["dnq_rate"] == b["dnq_rate"]:
                continue
            moved.append(
                [
                    families,
                    opponents,
                    f"`{family}`",
                    f"{ro(a['rank']['mean'], 1)} / {ro(b['rank']['mean'], 1)}",
                    f"{pct(a['finalist_rate'])} / {pct(b['finalist_rate'])}",
                    f"{games(a['dnq_rate'], a['games'])} / {games(b['dnq_rate'], b['games'])}",
                    f"{pct(a['paid_share_mean'])} / {pct(b['paid_share_mean'])}",
                    f"{ro(a['multiple']['mean'])} / {ro(b['multiple']['mean'])}",
                    f"{ro(a['multiple']['min'])} / {ro(b['multiple']['min'])}",
                ]
            )
    if moved:
        out += ["", "### Familiile în care reparațiile schimbă rezultatul", ""]
        out.append(
            "Toate familiile, din toate cele patru combinații, în care rangul mediu diferă cu cel puțin "
            f"{ro(MOVED_RANKS, 1)} locuri sau diferă numărul de jocuri fără magazin; restul nu sunt listate. În fiecare "
            "celulă: strategia reparată / strategia înghețată, pe aceleași jocuri. Sunt câte 30 de jocuri per familie, "
            "deci diferențele mici de rang nu se disting de zgomot; tabelul există ca să se vadă și unde reparațiile "
            "costă, nu doar unde ajută."
        )
        out.append("")
        out.append(
            table(
                [
                    "scenarii",
                    "adversari",
                    "familie",
                    "rang mediu",
                    "primii 7",
                    "DNQ",
                    "plătit pe magazine",
                    "avere netă / buget",
                    "cel mai slab joc",
                ],
                moved,
            )
        )

    for stem, families, opponents, _ in CONFIRMATION:
        if stem not in docs or opponents != "de evaluare":
            continue
        doc = docs[stem]
        cur = doc["summary"]["contenders"]["current"]["by_family"]
        old = doc["summary"]["contenders"]["frozen"]["by_family"]
        out += ["", f"### Pe familii: scenarii {families}, adversari {opponents}", ""]
        out.append(table(FAMILY_HEADER, family_rows("current", cur) + family_rows("frozen", old)))
        names = [f["name"] for f in doc["families"]]
        ranked = sorted(names, key=lambda f: -cur[f]["rank"]["mean"])
        weakest = ", ".join(
            f"`{f}` (rang mediu {ro(cur[f]['rank']['mean'], 1)}, primii 7 în {pct(cur[f]['finalist_rate'])}, "
            f"DNQ {games(cur[f]['dnq_rate'], cur[f]['games'])})"
            for f in ranked[:3]
        )
        out += ["", f"Cele mai slabe trei familii ale strategiei folosite: {weakest}."]

    replays = []
    for _, families, opponents, before_stem in CONFIRMATION:
        before = evaluation.get(before_stem)
        after = load(results, before_stem.replace("B3_", "B3_after_repairs_"))
        if before is None or after is None:
            continue
        for label, doc in (("înghețată (B3)", before), ("reparată", after)):
            m = doc["summary"]["contenders"]["current"]["by_family"]["all"]
            x = m["series"]
            replays.append(
                [
                    families,
                    opponents,
                    label,
                    pct(m["win_rate"]),
                    pct(m["top3_rate"]),
                    pct(m["finalist_rate"]),
                    games(m["dnq_rate"], m["games"]),
                    f"{ro(m['rank']['mean'], 1)} / {m['rank']['median']:.0f}",
                    ro(m["multiple"]["min"]),
                    pct(x["finalist_rate"]),
                    pct(x["with_dnq_rate"]),
                ]
            )
    if replays:
        out += ["", "### Jocurile din B3, jucate din nou de strategia reparată", ""]
        out.append(
            "Date de dezvoltare, nu evaluare: reparațiile au fost construite uitându-ne la aceste jocuri. Arată doar "
            "că defectele găsite acolo nu mai apar acolo."
        )
        out.append("")
        out.append(
            table(
                [
                    "scenarii",
                    "adversari",
                    "strategia",
                    "win",
                    "top 3",
                    "finalist",
                    "DNQ",
                    "rank mean / median",
                    "worst",
                    "series in top 7",
                    "series with a DNQ",
                ],
                replays,
            )
        )
    return "\n".join(out)


def b4(ceiling: dict[str, Any], parameters: dict[str, dict[str, Any]]) -> str:
    s = ceiling["summary"]
    families = [f["name"] for f in ceiling["families"]]
    out = ["## B4 — Altă scară a economiei (E22)", ""]
    out.append(
        "Scenarii de dezvoltare din [`experiments/scenarios/scale.toml`](../experiments/scenarios/scale.toml): marfă de zece "
        "ori mai scumpă, de aproape patru ori mai ieftină și o piață de douăzeci de ori mai mică, cu același buget. "
        f"Rezultate: `experiments/results/E22_value_ceiling.json`; {run_line(ceiling)}."
    )
    out += ["", "### Plafonul de valoare la licitație", ""]
    header = [
        "variantă",
        "family",
        "win",
        "top 3",
        "finalist",
        "rank mean / median",
        "net worth / budget",
        "worst",
        "paid",
    ]
    body = []
    for key, label in CEILINGS:
        by_family = s["contenders"][key]["by_family"]
        for family in ["all", *families]:
            m = by_family[family]
            body.append(
                [
                    label,
                    family,
                    pct(m["win_rate"]),
                    pct(m["top3_rate"]),
                    pct(m["finalist_rate"]),
                    f"{ro(m['rank']['mean'], 1)} / {m['rank']['median']:.0f}",
                    f"{ro(m['multiple']['mean'])} ± {ro(m['multiple']['ci95'])}",
                    ro(m["multiple"]["min"]),
                    pct(m["paid_share_mean"]),
                ]
            )
    out.append(table(header, body))
    out += ["", "Față de strategia folosită, pe aceleași jocuri:", ""]
    for key, label in CEILINGS:
        p = s["paired"].get(f"{key} vs current")
        if p is not None:
            out.append(f"- {label}: {paired_sentence(p)}.")
    series = ", ".join(
        f"{label}: {pct(s['contenders'][key]['by_family']['all']['series']['finalist_rate'])}"
        for key, label in CEILINGS
    )
    out += ["", f"Serii de trei runde terminate în primii 7: {series}."]
    if parameters:
        out += ["", "### Parametri în unități absolute, aduși la scara scenariului", ""]
        body = []
        for stem, family, key, label in SCALE_PARAMETERS:
            doc = parameters.get(stem)
            if doc is None:
                continue
            p = doc["summary"]["paired"][f"{key} vs current"]
            d = p["multiple_delta"]
            body.append(
                [
                    f"`{family}`",
                    label,
                    f"{signed(d['mean'])} ± {ro(d['ci95'])}",
                    f"{p['better']} / {p['worse']} / {p['equal']}",
                    signed(p["rank_delta"]["mean"]),
                ]
            )
        out.append(
            table(
                [
                    "family",
                    "schimbare",
                    "avere netă față de strategia folosită",
                    "jocuri mai bune / mai rele / egale",
                    "rang",
                ],
                body,
            )
        )
    return "\n".join(out)


def load(results: Path, stem: str) -> dict[str, Any] | None:
    path = results / f"{stem}.json"
    if not path.exists():
        print(f"missing: {path}", file=sys.stderr)
        return None
    return json.loads(path.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", default=str(RESULTS), help="directory holding the JSON results")
    ap.add_argument("--out", default=str(PROJECT / "docs" / "BENCHMARKS.md"), help="file to write")
    args = ap.parse_args()
    results = Path(args.results)
    first, second = load(results, "B1_all_families"), load(results, "B2_leave_one_out")
    if first is None or second is None:
        print("B1 and B2 are required (run experiments/run_benchmarks.sh first)", file=sys.stderr)
        return 1
    sections = [HEADER.rstrip(), b1(first), b2(second)]
    ceiling = load(results, "E22_value_ceiling")
    if ceiling is not None:
        parameters = {stem: doc for stem, *_ in SCALE_PARAMETERS if (doc := load(results, stem)) is not None}
        sections.append(b4(ceiling, parameters))
    evaluation = {stem: doc for stem, *_ in EVALUATION if (doc := load(results, stem)) is not None}
    if evaluation:
        # The reference row of B3 is the development benchmark of the strategy that was evaluated,
        # not of the one in use now.
        sections.append(b3(evaluation, load(results, "B3_reference_development") or first))
    confirmation = {stem: doc for stem, *_ in CONFIRMATION if (doc := load(results, stem)) is not None}
    if confirmation:
        sections.append(b5(confirmation, evaluation, results))
    text = "\n\n".join(sections) + "\n"
    Path(args.out).write_text(text, encoding="utf-8")
    print(f"written: {args.out} ({len(text.splitlines())} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
