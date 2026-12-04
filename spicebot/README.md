# SpiceBot — botul echipei pentru The Spice Rush (HackITall 2026)

Tot ce produce echipa stă în acest director. Restul repository-ului (`README.md`, `docs/`, `game-server/`, `playbot/`, `player-console/`, `map-renderer/`) este materialul organizatorilor, păstrat nemodificat și sincronizabil din remote-ul `upstream`.

## Stadiu

| Fază | Stare |
|---|---|
| 1. Cercetare și înțelegere | Încheiată: reguli extrase din manual, slide-uri și cod, validate pe serverul local. |
| 2. Mediu și arhitectură | Neîncepută — așteaptă răspunsurile din [QUESTIONS.md](docs/QUESTIONS.md). |
| 3. Simulator și adversari | Neîncepută. Există doar portarea de referință a tick-ului, folosită la validare. |
| 4–6. Strategie, optimizare, producție | Neîncepute. |

Încă nu există cod de bot. Nicio decizie de strategie nu este luată; [STRATEGY.md](docs/STRATEGY.md) conține doar oportunități de validat.

## Documentație

| Fișier | Conținut |
|---|---|
| [docs/GAME_RULES.md](docs/GAME_RULES.md) | Reguli, formule și mecanici, fiecare cu sursa și statutul (documentat / din cod / verificat experimental). |
| [docs/API_ANALYSIS.md](docs/API_ANALYSIS.md) | Endpoint-uri, forme de răspuns, coduri de eroare, limite de trafic, SSE, concurență. |
| [docs/EDGE_CASES.md](docs/EDGE_CASES.md) | Situații-limită și cum vor fi tratate. |
| [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md) | Fapte confirmate, deducții, ipoteze de validat, contradicții între surse. |
| [docs/QUESTIONS.md](docs/QUESTIONS.md) | Întrebări pentru organizatori și pentru echipă, pe priorități. |
| [docs/STRATEGY.md](docs/STRATEGY.md) | Oportunități și riscuri strategice identificate (preliminar). |
| [docs/FINANCIAL_STRATEGY.md](docs/FINANCIAL_STRATEGY.md) | Fluxul de numerar, costul real al aprovizionării, capital de lucru. |
| [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md) | Jurnalul experimentelor rulate, cu limitările lor. |

Urmează, în fazele următoare: `ARCHITECTURE.md`, `SIMULATION.md`, `BENCHMARKS.md`, `PRODUCTION_CHECKLIST.md`.

## Rularea serverului local al organizatorilor

Necesită un JDK ≥ 25 și Maven ≥ 3.9 (verificat cu OpenJDK 27 și Maven 3.10 din Homebrew).

```bash
mvn -f game-server/pom.xml spring-boot:run -Dspring-boot.run.profiles=local
```

Serverul ascultă pe `http://127.0.0.1:8080`; cheile demo și secretul de administrare local sunt în README-ul organizatorilor. Fiecare repornire șterge baza de date din memorie.

## Reproducerea experimentelor din Faza 1

Scripturile folosesc doar biblioteca standard Python și vorbesc exclusiv cu serverul local.

```bash
python3 spicebot/experiments/phase1/scenario_main.py 40 1000 3
```

```bash
python3 spicebot/experiments/phase1/scenario_extra.py parallel
```

```bash
python3 spicebot/experiments/phase1/econ.py
```

Pentru `scenario_extra.py playbots` trebuie întâi compilat botul de referință în directorul de rezultate:

```bash
cd playbot && go build -o ../spicebot/experiments/phase1/results/playbot_bin ./cmd/bot
```

## Sincronizarea cu materialul organizatorilor

```bash
git fetch upstream
```

```bash
git merge upstream/main
```

Push-ul către `upstream` este dezactivat local; `origin` este repository-ul privat al echipei.
