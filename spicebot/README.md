# SpiceBot — botul echipei pentru The Spice Rush (HackITall 2026)

Tot ce produce echipa stă în acest director. Restul repository-ului (`README.md`, `docs/`, `game-server/`, `playbot/`, `player-console/`, `map-renderer/`) este materialul organizatorilor, păstrat nemodificat și sincronizabil din remote-ul `upstream`.

## Stadiu

| Fază | Stare |
|---|---|
| 1. Cercetare și înțelegere | Încheiată: reguli extrase din manual, slide-uri și cod, validate pe serverul local. |
| 2. Mediu și arhitectură | Încheiată: mediu reproductibil, configurare stratificată, client REST și flux SSE robuste, verificare înainte de rundă. |
| 3. Simulator și adversari | Încheiată: licitație, hărți, jocuri complete, 22 de adversari de dezvoltare și 8 de evaluare, turnee pereche în paralel ([SIMULATION.md](docs/SIMULATION.md)). |
| 4. Strategie | Strategia `adaptive` este cea implicită; cea de bază rămâne reper și rezervă ([STRATEGY.md](docs/STRATEGY.md)). |
| 5. Optimizare și validare | Încheiată pentru această iterație: fiecare adăugire măsurată pe rând, audit al valorilor scrise în cod, evaluare pe jocuri, scenarii și adversari nefolosiți la dezvoltare, reparații și confirmare pe jocuri noi ([BENCHMARKS.md](docs/BENCHMARKS.md)). Nu mai există un set de adversari pe care strategia curentă să nu-l fi văzut. |
| 6. Producție | Parțial: repornire, instanță unică, rețea degradată și rezervă de strategie sunt testate pe serverul local; nimic nu a fost exersat pe serverul de concurs ([PRODUCTION_CHECKLIST.md](docs/PRODUCTION_CHECKLIST.md)). |

**Botul joacă un meci complet, nesupravegheat**, de la lobby la scorul final, și își revine singur după o repornire în orice fază (E10, E14).

**5 decembrie:** botul a jucat 86 de meciuri pe serverul organizatorilor contra adversarilor de evaluare și a provocatorilor arenei, fiecare joc reconstituit și verificat față de server ([arena/README.md](arena/README.md); [EXPERIMENTS.md](docs/EXPERIMENTS.md), E29–E35). Diferența față de cel mai bun rival venea aproape toată din licitație, așa că plafoanele de ofertă ale strategiei au urcat de la 35% și 25% la 60% din numerar: pe serverul real, în primii 7 în 90% din jocuri față de 55%. Tabelele de mai jos și [BENCHMARKS.md](docs/BENCHMARKS.md) (B1–B5) sunt măsurate cu plafoanele vechi.

**Tot pe 5 decembrie:** catalogul modelelor de boți, ale noastre și ale rivalilor din arenă, cu ce propun modelele AI pentru această temă: [BOT_MODELS.md](docs/BOT_MODELS.md) (E36). **Strategia folosită este, din seara de 5 decembrie, `enhanced_v2`** (magazinul din `adaptive`, licitație care cumpără clienți, logică proprie pentru licitația paralelă). Organizatorii au anunțat meciuri de circa 500 de tick-uri; la această lungime, pe serverul real, singur în meci: locul mediu 4,0 și în primii 7 în 15 din 16 meciuri, față de 6,7 și 11 din 16 pentru `adaptive` (E37–E39). Revenirea: `SPICEBOT_STRATEGY__NAME=adaptive`. Tabelele de mai jos descriu `adaptive`.

### Rezultate în simulator

Pe scenariile și adversarii cu care a fost construită strategia (B1: 720 de jocuri, 12 familii de scenarii, 22 de tipuri de adversari):

| | Strategia folosită (`adaptive`) | Strategia de bază |
|---|---|---|
| Fără magazin (DNQ) | 0 din 360 de jocuri | 1 din 360 |
| Toate familiile: locul 1 / primii 3 / primii 7 | 36% / 61% / 82% | 12% / 36% / 62% |
| Scenariul implicit al organizatorilor: locul 1 / primii 3 / primii 7 | 73% / 90% / 100% | 23% / 63% / 90% |
| Parametri ascunși diferiți de cei impliciți: primii 3 | 93% | 27% |
| Zonele magazinelor ascunse până la licitația fiecăruia (server care nu le publică): primii 3 | 70% | 13% |
| Toate familiile: serii de trei runde câștigate / în primii 7 | 44% / 84% | 12% / 65% |
| Acțiuni respinse de reguli, erori ale strategiei | 0, 0 | 0, 0 |

Contra a opt adversari scriși separat, pe care strategia nu-i văzuse (B5: jocuri noi, aceleași pentru ambele coloane, câte 360 per rând):

| | După reparații | Înaintea reparațiilor |
|---|---|---|
| Scenarii de dezvoltare: locul 1 / primii 7 | 14% / 48% | 14% / 49% |
| — fără magazin | 0 din 360 | 9 din 360 |
| — serii de trei runde în primii 7 / cu un DNQ | 51% / 0% | 48% / 6% |
| Scenarii de evaluare: locul 1 / primii 7 | 15% / 52% | 14% / 48% |
| — fără magazin | 3 din 360 | 31 din 360 |
| — serii de trei runde în primii 7 / cu un DNQ | 52% / 2% | 44% / 12% |

Ce spun cifrele:

- Contra adversarilor de evaluare avantajul scade mult: botul este în primii 7 în circa jumătate din jocuri, față de 79–95% contra celor de dezvoltare. Prima evaluare (B3) a găsit patru defecte; reparațiile au eliminat aproape toate rundele fără magazin, dar nu au ridicat media.
- Protecția împotriva rundelor fără magazin are un preț: în piețe cu mai puține magazine decât echipe, contra unor rivali care plătesc aproape tot, botul dă 90–97% din buget pe magazin ([EXPERIMENTS.md](docs/EXPERIMENTS.md), E25).
- De la modificarea organizatorilor din 4 decembrie, serverul spune de la început ce magazine servește fiecare zonă. Rândul „Scenariul implicit al organizatorilor” descrie deci și harta Default; rândul cu zonele ascunse descrie doar un server care nu publică această informație.
- Sunt comparații între variante ale strategiei noastre pe aceleași jocuri, împotriva unor adversari scriși tot de noi; nu sunt o predicție pentru concurs. Când jumătate sau toate echipele joacă la fel ca noi, botul ajunge la mijlocul clasamentului, cum e de așteptat.

## Pornire rapidă

Necesită [`uv`](https://docs.astral.sh/uv/); Python 3.12 și dependențele fixate în `uv.lock` sunt instalate de el.

```bash
./scripts/setup.sh
```

Scriptul creează mediul virtual, copiază `.env.example` în `.env` și validează configurarea. Completează în `.env` profilul, URL-ul serverului și cheia echipei, apoi:

```bash
make check-config
```

```bash
make test
```

```bash
make smoke
```

Pornirea botului (se oprește curat cu Ctrl+C; implicit așteaptă și jocul următor):

```bash
uv run spicebot run
```

`make smoke` este o verificare doar-citire a serverului configurat: cheie acceptată, faza curentă, dimensiunea hărții, latență, decalaj de ceas, flux de evenimente. Nu o rula cât timp botul e conectat cu aceeași cheie (sau folosește `uv run spicebot smoke --no-stream`): un al doilea stream îl închide pe primul.

Pe aceeași mașină nu pot porni două instanțe cu aceeași cheie: a doua iese cu codul 3 (E10).

## Simulator

Fără rețea și fără cheie:

```bash
uv run spicebot simulate --ticks 300
```

```bash
uv run spicebot benchmark --family organizers --games 30
```

Compararea unei variante pe aceleași jocuri (aici: fără prețul orientat spre rating):

```bash
uv run spicebot benchmark --family organizers --games 30 --variant "fara_rating:rating_weight=0"
```

Familiile de scenarii sunt în `config/scenarios.toml`; detalii în [SIMULATION.md](docs/SIMULATION.md).

Scenariile din `config/holdout.toml` și adversarii din grupa `holdout` sunt puși deoparte pentru evaluare: nu se folosesc la reglarea strategiei. Evaluarea s-a rulat o singură dată, pe strategia înghețată (`./experiments/run_evaluation.sh`; [BENCHMARKS.md](docs/BENCHMARKS.md), B3). De atunci aceste scenarii și acești adversari au fost folosiți la reparații, deci nu mai sunt nevăzuți: o nouă evaluare are nevoie de un set nou.

Lista tuturor numerelor scrise în codul botului, cu motivul fiecăruia:

```bash
make audit
```

## Configurare

| Ce | Unde |
|---|---|
| Toate valorile implicite, inclusiv parametrii strategiilor | `config/defaults.toml` |
| Familiile de scenarii pentru simulator | `config/scenarios.toml` (dezvoltare), `config/holdout.toml` (doar evaluare) |
| Diferențe pe mediu (`development`, `simulation`, `demo`, `production`) | `config/profiles/<profil>.toml` |
| URL, cheie, profil | `.env` (ignorat de git) sau variabile `SPICEBOT_*` |
| Orice altă setare, punctual | `SPICEBOT_<SECȚIUNE>__<CHEIE>=valoare` sau `--set secțiune.cheie=valoare` |
| Valori anunțate de organizatori | secțiunea `[overrides]` (de exemplu `SPICEBOT_OVERRIDES__PLAYING_TICKS=1800`) |

Trecerea de la serverul local la cel de concurs înseamnă doar `SPICEBOT_PROFILE=production`, `SPICEBOT_URL` și `SPICEBOT_API_KEY`. Detalii în [ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Documentație

| Fișier | Conținut |
|---|---|
| [docs/GAME_RULES.md](docs/GAME_RULES.md) | Reguli, formule și mecanici, fiecare cu sursa și statutul. |
| [docs/API_ANALYSIS.md](docs/API_ANALYSIS.md) | Endpoint-uri, forme de răspuns, coduri de eroare, limite de trafic, SSE, concurență. |
| [docs/EDGE_CASES.md](docs/EDGE_CASES.md) | Situații-limită și cum sunt tratate. |
| [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md) | Fapte confirmate, deducții, ipoteze de validat, contradicții între surse. |
| [docs/QUESTIONS.md](docs/QUESTIONS.md) | Întrebări pentru organizatori și pentru echipă, pe priorități. |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Componente, configurare, politica de reîncercări, ce e implementat și ce e planificat. |
| [docs/STRATEGY.md](docs/STRATEGY.md) | Analiza strategică, strategia de bază și strategia folosită, cu dovada fiecărei adăugiri. |
| [docs/FINANCIAL_STRATEGY.md](docs/FINANCIAL_STRATEGY.md) | Fluxul de numerar, costul real al aprovizionării, regulile de alocare a bugetului. |
| [docs/SIMULATION.md](docs/SIMULATION.md) | Simulatorul: ce e fidel, ce e simplificat, familii de scenarii, turnee, adversari. |
| [docs/BENCHMARKS.md](docs/BENCHMARKS.md) | Rezultatele turneelor: de dezvoltare (B1, B2, B4), evaluarea pe jocuri nefolosite la dezvoltare (B3) și confirmarea de după reparații (B5), cu comenzile care le reproduc. |
| [docs/HARDCODING_AUDIT.md](docs/HARDCODING_AUDIT.md) | Auditul valorilor scrise în cod: ce s-a găsit, ce s-a mutat în configurare, ce rămâne și de ce. |
| [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md) | Jurnalul experimentelor rulate, cu limitările lor. |
| [docs/PRODUCTION_CHECKLIST.md](docs/PRODUCTION_CHECKLIST.md) | Pașii pentru ziua concursului. |

## Serverul local al organizatorilor

Necesită un JDK ≥ 25 și Maven ≥ 3.9 (verificat cu OpenJDK 27 și Maven 3.10 din Homebrew).

```bash
make server
```

Serverul ascultă pe `http://127.0.0.1:8080`; cheile demo și secretul de administrare local sunt în README-ul organizatorilor. Fiecare repornire șterge baza de date din memorie.

Cu serverul pornit, testul cap-coadă joacă un meci scurt complet prin clientul nostru:

```bash
make test-integration
```

## Meci local împotriva boților de referință

```bash
uv run python experiments/local_match.py --rivals 3 --ticks 50 --tick-ms 500 --round-s 2 --playbot-contract-dur 5 --playbot <cale către playbot>
```

Botul nostru rulează prin punctul lui real de intrare, ca proces separat; rezultatul și jurnalele ajung în `var/local_match/`.

## Experimentele din Faza 1

Scripturile din `experiments/phase1/` folosesc doar biblioteca standard și vorbesc exclusiv cu serverul local; comenzile sunt în [EXPERIMENTS.md](docs/EXPERIMENTS.md).

## Sincronizarea cu materialul organizatorilor

```bash
git fetch upstream
```

```bash
git merge upstream/main
```

Push-ul către `upstream` este dezactivat local; `origin` este repository-ul privat al echipei, iar munca echipei stă pe branch-ul `spicebot`.

Ultima sincronizare: 4 decembrie, până la commit-ul `1144c9b` al organizatorilor. Aceștia au adăugat în `GET /game/state` lista magazinelor fiecărei zone; botul o citește din primul răspuns și vede astfel toată harta înainte de licitație, inclusiv pe harta Default, care nu are geometrie ([EXPERIMENTS.md](docs/EXPERIMENTS.md), E28).
