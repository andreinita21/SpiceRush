# Benchmark-uri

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

## B1 — Strategia folosită față de cea de bază, pe toate familiile de scenarii

`current` este strategia `adaptive` cu configurația din `config/defaults.toml`; `baseline` este strategia de bază, pe aceleași jocuri. Rezultate: `experiments/results/B1_all_families.json`; rulat 2026-12-04 20:22, commit `f05b1dc`, seed 1, 30 de jocuri per familie, 12 familii, 22 de tipuri de adversari, 12 procese, 248 s; 720 de jocuri jucate, 0 eșuate.

### Pe familii

| contender | family | games | win | top 3 | top 5 | finalist | DNQ | rank mean / median | net worth / budget | worst / median / best | stores | portfolio | profit / customer-tick | paid |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| current | all | 360 | 36% | 61% | 74% | 82% | 0% | 4,2 / 2 | 14,50 ± 1,73 | 0,47 / 10,58 / 144,38 | 1,73 | 1,56 | 11,36 | 38% |
| current | organizers | 30 | 73% | 90% | 97% | 100% | 0% | 1,6 / 1 | 23,94 ± 6,50 | 2,85 / 22,05 / 55,60 | 2,00 | 1,93 | 10,76 | 36% |
| current | organizers-parallel | 30 | 73% | 97% | 97% | 100% | 0% | 1,5 / 1 | 22,88 ± 6,83 | 2,61 / 15,13 / 66,59 | 2,00 | 2,34 | 10,72 | 38% |
| current | announced | 30 | 63% | 97% | 100% | 100% | 0% | 1,6 / 1 | 18,37 ± 5,69 | 2,68 / 10,95 / 49,28 | 2,00 | 1,84 | 10,63 | 29% |
| current | misbelief | 30 | 67% | 93% | 93% | 100% | 0% | 1,7 / 1 | 14,17 ± 4,64 | 1,45 / 12,73 / 55,93 | 2,00 | 1,87 | 10,46 | 33% |
| current | randomized | 30 | 33% | 50% | 73% | 80% | 0% | 4,4 / 4 | 23,17 ± 13,12 | 0,47 / 7,47 / 144,38 | 1,50 | 1,56 | 19,25 | 39% |
| current | selfplay | 30 | 10% | 20% | 37% | 47% | 0% | 8,1 / 8 | 7,41 ± 1,93 | 1,64 / 5,83 / 21,42 | 2,00 | 1,14 | 10,22 | 26% |
| current | mirror | 30 | 3% | 17% | 37% | 40% | 0% | 9,9 / 10 | 7,03 ± 2,07 | 1,67 / 3,06 / 19,15 | 2,00 | 1,03 | 10,10 | 15% |
| current | scarce | 30 | 23% | 57% | 83% | 100% | 0% | 3,2 / 3 | 9,42 ± 2,95 | 2,00 / 3,32 / 24,25 | 1,00 | 1,41 | 10,67 | 55% |
| current | scarce-parallel | 30 | 37% | 77% | 93% | 93% | 0% | 2,6 / 2 | 13,97 ± 3,69 | 2,30 / 13,73 / 40,45 | 1,13 | 1,74 | 11,19 | 55% |
| current | scarce-mirror | 30 | 7% | 30% | 47% | 67% | 0% | 6,4 / 6 | 7,02 ± 2,21 | 1,62 / 3,27 / 21,98 | 1,13 | 1,20 | 10,43 | 45% |
| current | blind | 30 | 30% | 70% | 80% | 87% | 0% | 3,4 / 2 | 17,01 ± 5,00 | 2,21 / 12,24 / 54,18 | 2,00 | 1,40 | 11,45 | 44% |
| current | blind-mirror | 30 | 13% | 33% | 53% | 67% | 0% | 5,6 / 5 | 9,66 ± 2,39 | 2,20 / 11,19 / 21,59 | 2,00 | 1,32 | 10,43 | 39% |
| baseline | all | 360 | 12% | 36% | 51% | 62% | 0% | 7,2 / 5 | 9,94 ± 1,04 | 0,11 / 7,08 / 53,33 | 1,61 | 1,31 | 9,32 | 21% |
| baseline | organizers | 30 | 23% | 63% | 73% | 90% | 0% | 3,7 / 3 | 17,80 ± 5,29 | 2,26 / 13,40 / 49,65 | 2,00 | 1,53 | 9,57 | 11% |
| baseline | organizers-parallel | 30 | 47% | 80% | 97% | 100% | 0% | 2,1 / 2 | 17,55 ± 5,16 | 2,60 / 11,18 / 53,33 | 2,00 | 1,79 | 10,29 | 15% |
| baseline | announced | 30 | 13% | 67% | 80% | 97% | 0% | 3,4 / 3 | 14,93 ± 4,58 | 2,53 / 9,20 / 46,76 | 2,00 | 1,62 | 9,55 | 17% |
| baseline | misbelief | 30 | 10% | 27% | 47% | 53% | 0% | 9,3 / 6 | 7,38 ± 2,33 | 0,11 / 6,75 / 23,67 | 2,00 | 1,56 | 5,81 | 15% |
| baseline | randomized | 30 | 3% | 17% | 30% | 37% | 3% | 10,3 / 10 | 6,07 ± 4,32 | 0,12 / 1,08 / 48,18 | 1,20 | 1,23 | 10,12 | 24% |
| baseline | selfplay | 30 | 10% | 27% | 37% | 53% | 0% | 7,8 / 6 | 7,53 ± 1,94 | 1,81 / 4,74 / 18,21 | 1,70 | 1,10 | 9,68 | 1% |
| baseline | mirror | 30 | 7% | 23% | 30% | 37% | 0% | 10,6 / 11 | 7,72 ± 2,46 | 1,70 / 2,88 / 21,49 | 1,43 | 1,07 | 9,56 | 1% |
| baseline | scarce | 30 | 10% | 37% | 80% | 90% | 0% | 4,3 / 4 | 8,17 ± 2,52 | 1,81 / 3,34 / 22,67 | 1,00 | 1,41 | 9,14 | 40% |
| baseline | scarce-parallel | 30 | 7% | 40% | 63% | 77% | 0% | 5,0 / 4 | 9,62 ± 2,35 | 2,09 / 9,69 / 23,75 | 1,00 | 1,43 | 9,11 | 38% |
| baseline | scarce-mirror | 30 | 3% | 17% | 33% | 47% | 0% | 8,6 / 8 | 6,54 ± 2,19 | 0,59 / 2,89 / 19,99 | 1,00 | 1,06 | 9,57 | 29% |
| baseline | blind | 30 | 7% | 13% | 20% | 27% | 0% | 11,6 / 14 | 8,39 ± 2,19 | 1,47 / 6,30 / 25,02 | 2,00 | 0,87 | 9,69 | 34% |
| baseline | blind-mirror | 30 | 7% | 23% | 27% | 37% | 0% | 9,7 / 10 | 7,55 ± 1,95 | 1,46 / 7,36 / 17,62 | 2,00 | 1,02 | 9,83 | 25% |

Ce se vede:

- **Fără magazin (DNQ):** strategia folosită 0 din 360 de jocuri, copiile ei 0 din 1.500; strategia de bază 1 din 360, copiile ei 9 din 1.500.
- **Împotriva unor adversari diferiți de noi** (`organizers`, `organizers-parallel`, `announced`, `misbelief`): locul 1 în 63–73% din jocuri, primii 3 în 90–97%, primii 7 în 100%.
- **Parametri ascunși diferiți de cei crezuți** (`misbelief`): strategia de bază este în primii 3 în 27% din jocuri, cu cel mai slab joc la 0,11 din buget; cea folosită în 93%, cu cel mai slab joc la 1,45.
- **Zonele magazinelor ascunse până la licitația fiecăruia** (`blind`): primii 3 în 70% din jocuri, față de 13%; portofoliu 1,40 față de 0,87.
- **Ce valorează harta cunoscută de la început.** `organizers` și `blind` diferă doar prin asta. Strategia folosită, cu harta cunoscută: locul 1 în 73% din jocuri, primii 3 în 90%, rang mediu 1,6, portofoliu 1,93, 36% din buget plătit pe magazine; cu zonele ascunse: 30%, 70%, 3,4, 1,40, 44%. De la modificarea organizatorilor din 4 decembrie, serverul publică magazinele fiecărei zone, deci prima situație este cea de pe harta Default ([EXPERIMENTS.md](EXPERIMENTS.md), E28). Cele două familii nu joacă aceleași jocuri, deci comparația nu este pe perechi.
- **Când alții joacă la fel ca noi** (rang mediu: `selfplay` 8,1, `mirror` 9,9, `scarce-mirror` 6,4, `blind-mirror` 5,6): botul ajunge spre mijlocul clasamentului, cum e de așteptat; o strategie nu își poate bate propriile copii. Aici contează DNQ și cel mai slab joc.
- **Penurie de magazine** (`scarce`, `scarce-parallel`, `scarce-mirror`): 45–55% din buget se duc pe magazine, de regulă pe unul singur (1,00–1,13 magazine în medie).
- **Cel mai slab joc al strategiei folosite:** 0,47 din buget, în familia `randomized`. În `randomized` apar și jocuri de 10 tick-uri, în care limita de durată a contractelor este 1 și nimeni nu poate vinde nimic: acolo rezultatul este bugetul minus ce s-a plătit pe magazine.

### Serii de trei runde, clasate ca în concurs

| contender | family | series | win | top 3 | finalist | with a DNQ | rank mean | worst rank |
|---|---|---|---|---|---|---|---|---|
| current | all | 120 × 3 | 44% | 69% | 84% | 0% | 3,5 | 21 |
| current | organizers | 10 × 3 | 80% | 90% | 100% | 0% | 1,4 | 4 |
| current | organizers-parallel | 10 × 3 | 90% | 100% | 100% | 0% | 1,1 | 2 |
| current | announced | 10 × 3 | 80% | 100% | 100% | 0% | 1,2 | 2 |
| current | misbelief | 10 × 3 | 70% | 90% | 100% | 0% | 1,7 | 5 |
| current | randomized | 10 × 3 | 50% | 100% | 100% | 0% | 1,8 | 3 |
| current | selfplay | 10 × 3 | 10% | 20% | 40% | 0% | 8,1 | 17 |
| current | mirror | 10 × 3 | 0% | 20% | 50% | 0% | 9,0 | 21 |
| current | scarce | 10 × 3 | 20% | 90% | 100% | 0% | 2,4 | 5 |
| current | scarce-parallel | 10 × 3 | 50% | 80% | 100% | 0% | 2,3 | 7 |
| current | scarce-mirror | 10 × 3 | 0% | 10% | 60% | 0% | 6,7 | 13 |
| current | blind | 10 × 3 | 50% | 90% | 100% | 0% | 1,9 | 6 |
| current | blind-mirror | 10 × 3 | 30% | 40% | 60% | 0% | 4,9 | 10 |
| baseline | all | 120 × 3 | 12% | 35% | 65% | 1% | 6,9 | 21 |
| baseline | organizers | 10 × 3 | 10% | 50% | 80% | 0% | 4,4 | 9 |
| baseline | organizers-parallel | 10 × 3 | 40% | 80% | 100% | 0% | 2,3 | 4 |
| baseline | announced | 10 × 3 | 30% | 80% | 100% | 0% | 2,5 | 6 |
| baseline | misbelief | 10 × 3 | 10% | 20% | 50% | 0% | 8,8 | 18 |
| baseline | randomized | 10 × 3 | 0% | 10% | 40% | 10% | 9,8 | 21 |
| baseline | selfplay | 10 × 3 | 10% | 30% | 60% | 0% | 7,3 | 15 |
| baseline | mirror | 10 × 3 | 10% | 30% | 50% | 0% | 8,9 | 20 |
| baseline | scarce | 10 × 3 | 10% | 50% | 90% | 0% | 4,0 | 12 |
| baseline | scarce-parallel | 10 × 3 | 0% | 30% | 90% | 0% | 5,2 | 8 |
| baseline | scarce-mirror | 10 × 3 | 20% | 30% | 60% | 0% | 6,9 | 16 |
| baseline | blind | 10 × 3 | 0% | 0% | 20% | 0% | 13,3 | 19 |
| baseline | blind-mirror | 10 × 3 | 0% | 10% | 40% | 0% | 9,5 | 15 |

Pe toate familiile la un loc, strategia folosită câștigă 44% din serii și este în primii 7 în 84%; cea de bază, 12% și 65%. Seriile în afara primilor 7 sunt în familiile cu „clone”, unde locul botului nostru este, în medie, cel al unui bot oarecare dintre cele identice.

### Comparația pereche

În aceleași 360 de jocuri, strategia de bază a ieșit mai slab decât cea folosită în 279 și mai bine în 81; în medie cu 4,57 ± 1,12 bugete mai puțin și cu 3,0 locuri mai jos.

### După lungimea jocului (strategia folosită)

| ticks | games | win | top 3 | DNQ | rank mean | net worth / budget |
|---|---|---|---|---|---|---|
| 10 | 6 | 0% | 0% | 0% | 8,8 | 0,69 ± 0,12 |
| 25 | 3 | 33% | 33% | 0% | 5,7 | 1,59 ± 1,68 |
| 50 | 131 | 30% | 56% | 0% | 4,6 | 2,89 ± 0,16 |
| 100 | 4 | 75% | 75% | 0% | 3,2 | 20,24 ± 22,00 |
| 150 | 46 | 59% | 93% | 0% | 2,0 | 11,22 ± 1,25 |
| 200 | 5 | 60% | 80% | 0% | 1,8 | 45,82 ± 48,95 |
| 300 | 120 | 26% | 49% | 0% | 5,1 | 17,55 ± 1,30 |
| 400 | 5 | 60% | 80% | 0% | 2,0 | 35,96 ± 20,17 |
| 600 | 36 | 64% | 83% | 0% | 2,0 | 42,49 ± 3,85 |
| 800 | 4 | 0% | 25% | 0% | 3,8 | 47,88 ± 59,81 |

Lungimile de 50 și 300 de tick-uri apar în toate familiile, inclusiv în cele cu „clone” și cu penurie, de aceea au rang mediu mai slab decât cele de 150 și 600, care apar doar în familiile cu adversari diferiți. Celelalte lungimi vin doar din `randomized` și au puține jocuri.

### Adversarii (în jocurile strategiei folosite)

| agent | games | win | top 3 | DNQ | rank mean | net worth / budget | portfolio | profit / customer-tick | paid | rejected | errors | ms / decision |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| current | 360 | 36% | 61% | 0% | 4,2 | 14,50 | 1,56 | 11,36 | 38% | 0 | 0 | 2,86 |
| lookahead_optimizer | 243 | 7% | 29% | 0% | 7,0 | 11,46 | 1,28 | 10,02 | 65% | 0 | 0 | 0,64 |
| zone_average_follower | 261 | 4% | 26% | 0% | 7,3 | 11,21 | 1,24 | 10,37 | 54% | 0 | 0 | 0,16 |
| monte_carlo_planner | 258 | 5% | 23% | 0% | 7,5 | 10,87 | 1,18 | 11,07 | 59% | 0 | 0 | 0,97 |
| bayesian_estimator | 258 | 6% | 21% | 0% | 7,8 | 10,67 | 1,18 | 10,56 | 62% | 0 | 0 | 0,35 |
| leader_hunter | 249 | 4% | 16% | 0% | 8,3 | 10,05 | 1,27 | 9,02 | 57% | 0 | 0 | 0,17 |
| market_controller | 240 | 5% | 16% | 0% | 8,8 | 10,18 | 1,27 | 9,55 | 67% | 0 | 0 | 0,17 |
| clone | 1500 | 7% | 20% | 0% | 9,1 | 7,28 | 1,08 | 10,28 | 29% | 0 | 0 | 2,96 |
| opportunist | 270 | 1% | 6% | 1% | 10,2 | 7,49 | 0,87 | 10,39 | 26% | 0 | 0 | 0,11 |
| contrarian | 255 | 2% | 11% | 0% | 10,1 | 8,20 | 1,35 | 7,04 | 48% | 0 | 0 | 0,16 |
| efficiency_maximizer | 273 | 2% | 9% | 8% | 10,4 | 7,18 | 0,75 | 10,46 | 21% | 0 | 0 | 0,13 |
| phase_switcher | 249 | 1% | 8% | 4% | 10,7 | 7,53 | 0,83 | 10,23 | 26% | 0 | 0 | 0,16 |
| incremental_bidder | 258 | 7% | 18% | 5% | 10,8 | 7,97 | 1,02 | 9,33 | 54% | 0 | 0 | 0,12 |
| margin_maximizer | 261 | 0% | 7% | 5% | 11,4 | 6,69 | 0,79 | 9,51 | 26% | 0 | 0 | 0,16 |
| early_dominator | 243 | 1% | 7% | 18% | 12,4 | 7,44 | 0,73 | 10,36 | 46% | 0 | 0 | 0,11 |
| risk_manager | 264 | 1% | 6% | 10% | 12,6 | 4,79 | 0,75 | 7,89 | 6% | 0 | 0 | 0,19 |
| rating_builder | 270 | 1% | 5% | 3% | 13,0 | 6,39 | 0,80 | 9,13 | 39% | 0 | 0 | 0,16 |
| jump_bidder | 270 | 1% | 6% | 2% | 13,3 | 5,82 | 0,80 | 8,69 | 60% | 0 | 0 | 0,09 |
| late_patient | 231 | 0% | 3% | 0% | 13,9 | 4,82 | 0,99 | 5,60 | 29% | 0 | 0 | 0,16 |
| sell_through_greedy | 264 | 1% | 1% | 16% | 15,2 | 4,41 | 0,69 | 6,11 | 10% | 0 | 0 | 0,03 |
| conservative | 255 | 0% | 2% | 9% | 16,0 | 2,99 | 0,78 | 4,34 | 6% | 0 | 0 | 0,13 |
| stochastic | 252 | 0% | 1% | 0% | 15,9 | 5,06 | 0,95 | 5,04 | 53% | 0 | 0 | 0,12 |
| reference_fixed | 240 | 0% | 0% | 2% | 19,2 | 1,19 | 0,92 | -0,07 | 48% | 0 | 0 | 0,02 |
| reference_naive | 252 | 0% | 0% | 82% | 20,4 | 0,94 | 0,11 | 0,11 | 7% | 2128 | 0 | 0,00 |

Boți cu excepții: niciunul. Boți cu acțiuni respinse de reguli: `reference_naive` (`reference_naive` reproduce intenționat defectele botului de referință).

### Metrici operaționale ale strategiei folosite

- Acțiuni respinse de reguli: 0; excepții ale strategiei: 0; oferte refuzate la licitație (de regulă ajunse după o ofertă mai mare din aceeași clipă): 1.955.
- Timpul unei decizii, pe 77.785 de decizii: medie 2,86 ms, p50 2,40, p95 6,32, p99 9,83, maxim 87,9 ms, măsurat cu 12 procese în paralel pe aceeași mașină. Fereastra de decizie pe serverul real este de 1.200 ms la tick-uri de 2 s.
- Resurse pentru întregul turneu: 2625 s de procesor în total, cel mult 53 MB de memorie per proces. Botul real, într-un meci întreg pe serverul local: circa 1,3 s de procesor și 48 MB (E23, E26, E28 în [EXPERIMENTS.md](EXPERIMENTS.md)).
- Latența cererilor, termenele ratate și reconectările nu există în simulator. Ele sunt măsurate în meciurile de pe serverul local ([EXPERIMENTS.md](EXPERIMENTS.md)): E8, E14 și E28 (rețea locală: 0 termene ratate, 0 acțiuni respinse), E15 (tick-uri de 500 ms), E17 și E26 (latență de 150–400 ms și conexiuni tăiate: 0–3 termene ratate la tick-uri de 2 s, o scriere incertă, neretrimisă; la tick-uri de 500 ms aceeași rețea depășește fereastra de decizie), E27 (limite de trafic de 50–100 de ori sub cele documentate: botul rămâne funcțional, dar trimite 20–60% din acțiuni).

## B2 — Fiecare adăugire, oprită pe rând

Fiecare variantă diferă de strategia folosită printr-un singur lucru și joacă aceleași jocuri. Rezultate: `experiments/results/B2_leave_one_out.json`; rulat 2026-12-04 20:33, commit `f05b1dc`, seed 1, 24 de jocuri per familie, 5 familii, 22 de tipuri de adversari, 12 procese, 677 s; 1920 de jocuri jucate, 0 eșuate. Familii: `organizers`, `blind`, `organizers-parallel`, `misbelief`, `scarce-mirror`.

| Variantă | Avere netă față de strategia folosită | Jocuri mai bune / mai rele | Rang | Familia unde contează | Acolo, strategia folosită | Acolo, varianta |
|---|---|---|---|---|---|---|
| fără învățarea cererii | −0,91 ± 0,66 | 52 / 68 | +1,08 | `misbelief` | 14,93 / 1,7 / 100% / 0% | 9,90 / 7,2 / 58% / 0% |
| fără estimarea vecinilor nevăzuți | −1,71 ± 0,95 | 0 / 24 | +1,73 | `blind` | 18,63 / 2,9 / 92% / 0% | 10,10 / 11,5 / 21% / 0% |
| prag de calitate 0,6, fără raportul de locuri | −2,31 ± 0,92 | 18 / 63 | +0,76 | `organizers` | 24,63 / 1,5 / 100% / 0% | 20,47 / 3,4 / 92% / 0% |
| fără prețurile învățate din ultima clipă | −1,05 ± 0,94 | 72 / 45 | +0,44 | `organizers` | 24,63 / 1,5 / 100% / 0% | 22,73 / 2,0 / 96% / 0% |
| fără preț pentru rating | −0,67 ± 0,33 | 39 / 79 | +0,28 | `organizers` | 24,63 / 1,5 / 100% / 0% | 23,73 / 1,8 / 100% / 0% |
| fără rularea contractelor | −0,54 ± 0,30 | 12 / 108 | +0,38 | `organizers` | 24,63 / 1,5 / 100% / 0% | 24,11 / 1,8 / 100% / 0% |
| fără lungimea contractului după numerar | −0,43 ± 0,21 | 41 / 53 | +0,05 | `organizers` | 24,63 / 1,5 / 100% / 0% | 23,49 / 1,7 / 100% / 0% |
| fără selecția la runde paralele | +0,06 ± 0,38 | 8 / 9 | −0,05 | `organizers-parallel` | 23,80 / 1,6 / 100% / 0% | 24,12 / 1,4 / 100% / 0% |
| fără plafonul rezervei de lucru | −0,06 ± 0,08 | 4 / 4 | +0,05 | `scarce-mirror` | 7,91 / 6,0 / 67% / 0% | 7,66 / 6,2 / 62% / 0% |
| cu escaladarea pentru primul magazin (oprită implicit) | −0,33 ± 0,23 | 7 / 17 | +0,57 | `scarce-mirror` | 7,91 / 6,0 / 67% / 0% | 6,24 / 8,8 / 50% / 0% |
| fără plafonul de valoare la licitație | −0,00 ± 0,00 | 0 / 1 | +0,00 | `organizers` | 24,63 / 1,5 / 100% / 0% | 24,63 / 1,5 / 100% / 0% |
| fără garda de stoc la prețul pentru rating | +0,01 ± 0,02 | 6 / 5 | −0,02 | `misbelief` | 14,93 / 1,7 / 100% / 0% | 14,98 / 1,7 / 100% / 0% |
| fără protecția primului magazin în piețe aglomerate | +0,00 ± 0,00 | 3 / 2 | +0,00 | `scarce-mirror` | 7,91 / 6,0 / 67% / 0% | 7,93 / 6,0 / 67% / 0% |
| fără lungimea contractului după marjă | −0,00 ± 0,10 | 17 / 25 | +0,02 | `misbelief` | 14,93 / 1,7 / 100% / 0% | 15,03 / 1,7 / 100% / 0% |
| fără limita după soldul rivalilor | +0,00 ± 0,02 | 2 / 1 | +0,00 | `scarce-mirror` | 7,91 / 6,0 / 67% / 0% | 7,91 / 6,0 / 67% / 0% |

Ultimele două coloane sunt: avere netă / rang mediu / primii 7 / DNQ. O diferență negativă în coloana a doua înseamnă că varianta este mai slabă, deci adăugirea ajută; rangul pozitiv înseamnă locuri pierdute.

Citire:

- Un interval care nu atinge zero înseamnă un efect măsurat; unul care îl cuprinde înseamnă că, pe aceste jocuri, efectul nu se distinge de zgomot. Adăugirile de acest fel rămân pornite doar dacă au un motiv independent (de exemplu o cale verificată pe serverul real) și sunt numite ca atare în [STRATEGY.md](STRATEGY.md).
- Unele adăugiri acționează într-o singură familie, iar în celelalte varianta joacă identic cu strategia folosită: învățarea cererii contează în `misbelief`, estimarea vecinilor nevăzuți în `blind`, selecția la runde paralele în `organizers-parallel`. De aceea numărul de jocuri „mai bune / mai rele” este mic la ele.
- Calibrarea parametrilor de licitație și încercările respinse sunt în [EXPERIMENTS.md](EXPERIMENTS.md), E19 și E20.
- Ultimele cinci adăugiri (plafonul de valoare, garda de stoc, protecția primului magazin, lungimea după marjă, limita după soldul rivalilor) aproape nu se ating pe aceste familii: au fost făcute pentru condiții pe care familiile de dezvoltare nu le conțin. Efectul lor este măsurat în B4 și B5.

## B4 — Altă scară a economiei (E22)

Scenarii de dezvoltare din [`experiments/scenarios/scale.toml`](../experiments/scenarios/scale.toml): marfă de zece ori mai scumpă, de aproape patru ori mai ieftină și o piață de douăzeci de ori mai mică, cu același buget. Rezultate: `experiments/results/E22_value_ceiling.json`; rulat 2026-12-04 20:34, commit `f05b1dc`, seed 1, 30 de jocuri per familie, 3 familii, 22 de tipuri de adversari, 12 procese, 74 s; 360 de jocuri jucate, 0 eșuate.

### Plafonul de valoare la licitație

| variantă | family | win | top 3 | finalist | rank mean / median | net worth / budget | worst | paid |
|---|---|---|---|---|---|---|---|---|
| fără plafon | all | 28% | 49% | 70% | 5,4 / 4 | 33,84 ± 17,17 | 0,67 | 33% |
| fără plafon | dear-goods | 67% | 97% | 100% | 1,5 / 1 | 98,04 ± 43,54 | 4,25 | 31% |
| fără plafon | cheap-goods | 7% | 30% | 73% | 5,5 / 4 | 2,30 ± 0,56 | 0,72 | 39% |
| fără plafon | tiny-market | 10% | 20% | 37% | 9,2 / 10 | 1,17 ± 0,11 | 0,67 | 30% |
| plafon 1,0 | all | 29% | 50% | 73% | 4,9 / 4 | 33,86 ± 17,17 | 0,72 | 31% |
| plafon 1,0 | dear-goods | 67% | 97% | 100% | 1,5 / 1 | 98,04 ± 43,54 | 4,25 | 31% |
| plafon 1,0 | cheap-goods | 7% | 30% | 77% | 5,4 / 4 | 2,31 ± 0,55 | 0,72 | 39% |
| plafon 1,0 | tiny-market | 13% | 23% | 43% | 7,8 / 8 | 1,23 ± 0,11 | 0,76 | 24% |
| plafon 0,5 | all | 31% | 57% | 81% | 4,1 / 3 | 33,89 ± 17,17 | 0,78 | 28% |
| plafon 0,5 | dear-goods | 67% | 97% | 100% | 1,5 / 1 | 98,04 ± 43,54 | 4,25 | 31% |
| plafon 0,5 | cheap-goods | 7% | 33% | 77% | 5,1 / 4 | 2,33 ± 0,55 | 0,78 | 37% |
| plafon 0,5 | tiny-market | 20% | 40% | 67% | 5,8 / 4 | 1,29 ± 0,10 | 0,91 | 16% |
| plafon 0,25 (folosit) | all | 28% | 56% | 86% | 3,8 / 3 | 33,89 ± 17,17 | 0,91 | 25% |
| plafon 0,25 (folosit) | dear-goods | 67% | 97% | 100% | 1,5 / 1 | 98,04 ± 43,54 | 4,25 | 31% |
| plafon 0,25 (folosit) | cheap-goods | 3% | 27% | 73% | 5,3 / 4 | 2,30 ± 0,53 | 0,91 | 34% |
| plafon 0,25 (folosit) | tiny-market | 13% | 43% | 83% | 4,6 / 4 | 1,31 ± 0,09 | 1,01 | 9% |

Față de strategia folosită, pe aceleași jocuri:

- fără plafon: mai slabă în 36 din 90 de jocuri, mai bună în 8; în medie −0,05 ± 0,03 bugete și +1,6 locuri.
- plafon 1,0: mai slabă în 35 din 90 de jocuri, mai bună în 9; în medie −0,03 ± 0,03 bugete și +1,1 locuri.
- plafon 0,5: mai slabă în 31 din 90 de jocuri, mai bună în 11; în medie +0,00 ± 0,02 bugete și +0,3 locuri.

Serii de trei runde terminate în primii 7: fără plafon: 73%, plafon 1,0: 83%, plafon 0,5: 90%, plafon 0,25 (folosit): 100%.

### Parametri în unități absolute, aduși la scara scenariului

| family | schimbare | avere netă față de strategia folosită | jocuri mai bune / mai rele / egale | rang |
|---|---|---|---|---|
| `dear-goods` | `demand_min_spread` 2 → 20 credite | −1,29 ± 2,04 | 3 / 14 / 13 | +0,00 |
| `cheap-goods` | `demand_min_spread` 2 → 0,55 credite | +0,01 ± 0,01 | 12 / 5 / 13 | −0,33 |
| `tiny-market` | `min_order_qty` 3 → 1 | +0,01 ± 0,01 | 16 / 14 / 0 | +0,00 |

## B3 — Evaluare pe jocuri nefolosite la dezvoltare

Strategia și configurația ei au fost înghețate (commit `b44c2f7`) înainte de aceste rulări, care s-au făcut o singură dată, cu seed 20261206 (dezvoltarea a folosit seed-uri de o cifră). Familiile de evaluare sunt în [`config/holdout.toml`](../config/holdout.toml); adversarii de evaluare, în `sim/opponents/holdout.py`, au fost scriși separat, fără acces la strategia noastră. Înaintea acestor rulări au jucat în același câmp cu ea o singură dată: un turneu de 30 de jocuri prin care autorul lor le-a verificat legalitatea; din el, la dezvoltarea strategiei s-au văzut doar rândurile adversarilor noi, iar strategia nu s-a mai schimbat după aceea. Unde joacă doar adversarii de evaluare, fiecare tip apare de mai multe ori în același joc. Rândul de reper este benchmarkul de dezvoltare al aceleiași strategii înghețate.

O precizare despre cât de „nevăzute” sunt scenariile: familiile de evaluare au fost definite înaintea experimentului E22, iar plafonul de valoare a fost adăugat după aceea, pe scenarii de dezvoltare separate, dar știind că printre familiile de evaluare sunt și economii la altă scară (`eval-rich`, `eval-poor`, `eval-dear-goods`). Niciun joc din ele nu a fost rulat înainte de înghețare.

| ce este nou | scenarii | adversari | contender | games | win | top 3 | top 5 | finalist | DNQ | rank mean / median | net worth / budget | worst / median / best | series won | series in top 7 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nimic (reperul de dezvoltare) | de dezvoltare | de dezvoltare | current | 360 | 35% | 61% | 74% | 82% | 0% | 4,2 / 2 | 14,37 ± 1,61 | 0,44 / 10,53 / 119,13 | 46% | 83% |
| nimic (reperul de dezvoltare) | de dezvoltare | de dezvoltare | baseline | 360 | 12% | 36% | 51% | 62% | 0% | 7,2 / 5 | 9,94 ± 1,04 | 0,11 / 7,08 / 53,33 | 12% | 65% |
| doar jocurile | de dezvoltare | de dezvoltare | current | 360 | 33% | 61% | 72% | 79% | 0% | 4,4 / 2 | 15,74 ± 2,10 | 0,30 / 10,84 / 245,69 | 44% | 80% |
| doar jocurile | de dezvoltare | de dezvoltare | baseline | 360 | 14% | 34% | 48% | 61% | 1% | 7,4 / 6 | 10,63 ± 1,12 | 0,09 / 7,62 / 55,53 | 12% | 59% |
| scenariile | de evaluare | de dezvoltare | current | 360 | 52% | 83% | 91% | 93% | 1% | 2,6 / 1 | 38,70 ± 13,22 | 0,00 / 10,52 / 1710,65 | 76% | 97% |
| scenariile | de evaluare | de dezvoltare | baseline | 360 | 22% | 43% | 61% | 69% | 0% | 6,1 / 4 | 17,80 ± 3,23 | 0,06 / 7,48 / 224,07 | 26% | 76% |
| adversarii | de dezvoltare | doar cei de evaluare | current | 360 | 12% | 26% | 38% | 48% | 3% | 9,2 / 8 | 8,64 ± 1,22 | 0,13 / 6,33 / 173,63 | 9% | 38% |
| adversarii | de dezvoltare | doar cei de evaluare | baseline | 360 | 6% | 15% | 22% | 29% | 9% | 13,2 / 15 | 5,21 ± 0,54 | 0,00 / 3,07 / 49,11 | 4% | 13% |
| scenariile și adversarii | de evaluare | doar cei de evaluare | current | 360 | 13% | 26% | 40% | 49% | 9% | 9,5 / 8 | 16,98 ± 5,29 | 0,00 / 5,29 / 617,06 | 10% | 52% |
| scenariile și adversarii | de evaluare | doar cei de evaluare | baseline | 360 | 8% | 16% | 24% | 32% | 9% | 13,8 / 15 | 7,93 ± 1,28 | 0,00 / 4,24 / 159,57 | 4% | 28% |

Rulările:

- `experiments/results/B3_new_games.json`: rulat 2026-12-04 17:45, commit `b44c2f7`, seed 20261206, 30 de jocuri per familie, 12 familii, 22 de tipuri de adversari, 12 procese, 257 s; 720 de jocuri jucate, 0 eșuate.
- `experiments/results/B3_new_scenarios.json`: rulat 2026-12-04 17:48, commit `b44c2f7`, seed 20261206, 30 de jocuri per familie, 12 familii, 22 de tipuri de adversari, 12 procese, 190 s; 720 de jocuri jucate, 0 eșuate.
- `experiments/results/B3_new_opponents.json`: rulat 2026-12-04 17:53, commit `b44c2f7`, seed 20261206, 30 de jocuri per familie, 12 familii, 8 tipuri de adversari, 12 procese, 274 s; 720 de jocuri jucate, 0 eșuate.
- `experiments/results/B3_new_scenarios_and_opponents.json`: rulat 2026-12-04 17:57, commit `b44c2f7`, seed 20261206, 30 de jocuri per familie, 12 familii, 8 tipuri de adversari, 12 procese, 235 s; 720 de jocuri jucate, 0 eșuate.

Comparația pereche cu strategia de bază, pe aceleași jocuri:

- nou: doar jocurile — strategia de bază este mai slabă în 280 din 360 de jocuri, mai bună în 80; în medie −5,12 ± 1,49 bugete și +3,0 locuri.
- nou: scenariile — strategia de bază este mai slabă în 293 din 360 de jocuri, mai bună în 67; în medie −20,90 ± 11,09 bugete și +3,5 locuri.
- nou: adversarii — strategia de bază este mai slabă în 263 din 360 de jocuri, mai bună în 91; în medie −3,44 ± 1,05 bugete și +4,0 locuri.
- nou: scenariile și adversarii — strategia de bază este mai slabă în 264 din 360 de jocuri, mai bună în 77; în medie −9,05 ± 4,75 bugete și +4,3 locuri.

**Ce a urmat.** Rezultatele de mai sus au arătat patru defecte, descrise în [EXPERIMENTS.md](EXPERIMENTS.md), E24. Strategia a fost schimbată din cauza lor (E25), deci B3 este evaluarea strategiei de la commit-ul de mai sus, nu a celei folosite acum; pentru aceea vezi B5.

### Pe familiile de evaluare (nou: scenariile)

| contender | family | games | win | top 3 | top 5 | finalist | DNQ | rank mean / median | net worth / budget | worst / median / best | stores | portfolio | profit / customer-tick | paid |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| current | all | 360 | 52% | 83% | 91% | 93% | 1% | 2,6 / 1 | 38,70 ± 13,22 | 0,00 / 10,52 / 1710,65 | 1,94 | 1,76 | 20,88 | 37% |
| current | eval-lengths | 30 | 70% | 90% | 100% | 100% | 0% | 1,6 / 1 | 15,81 ± 3,88 | 3,62 / 13,57 / 43,04 | 2,00 | 2,04 | 10,68 | 43% |
| current | eval-three-slots | 30 | 53% | 90% | 93% | 97% | 0% | 2,3 / 1 | 7,11 ± 1,64 | 2,74 / 4,61 / 16,22 | 3,00 | 1,42 | 10,47 | 49% |
| current | eval-crowded | 30 | 43% | 67% | 87% | 93% | 0% | 3,0 / 2 | 12,24 ± 2,84 | 2,62 / 9,14 / 24,31 | 1,00 | 1,94 | 10,76 | 59% |
| current | eval-poor | 30 | 60% | 97% | 97% | 97% | 0% | 1,8 / 1 | 43,90 ± 10,30 | 9,70 / 26,31 / 97,72 | 2,00 | 1,98 | 9,49 | 33% |
| current | eval-rich | 30 | 30% | 63% | 80% | 83% | 0% | 3,6 / 3 | 1,72 ± 0,19 | 1,08 / 1,88 / 2,67 | 2,00 | 1,44 | 10,87 | 16% |
| current | eval-tight-supply | 30 | 50% | 97% | 100% | 100% | 0% | 1,8 / 2 | 19,71 ± 4,06 | 6,03 / 24,20 / 36,94 | 2,00 | 1,90 | 10,22 | 36% |
| current | eval-dear-goods | 30 | 73% | 97% | 100% | 100% | 0% | 1,4 / 1 | 188,35 ± 48,91 | 51,50 / 105,36 / 421,42 | 2,00 | 2,26 | 95,26 | 28% |
| current | eval-small-field | 30 | 63% | 93% | 100% | 100% | 0% | 1,5 / 1 | 9,17 ± 1,77 | 2,31 / 9,50 / 17,51 | 2,00 | 1,36 | 10,08 | 36% |
| current | eval-large-field | 30 | 50% | 83% | 93% | 97% | 0% | 2,5 / 2 | 13,19 ± 2,94 | 3,39 / 14,29 / 27,02 | 2,00 | 1,97 | 10,50 | 38% |
| current | eval-wrong-beliefs | 30 | 43% | 70% | 80% | 83% | 0% | 3,2 / 2 | 16,11 ± 8,01 | 0,63 / 8,42 / 94,76 | 1,83 | 1,53 | 11,64 | 30% |
| current | eval-slow-bids | 30 | 70% | 100% | 100% | 100% | 0% | 1,4 / 1 | 8,85 ± 0,61 | 5,72 / 8,85 / 12,28 | 2,00 | 1,94 | 10,56 | 38% |
| current | eval-everything | 30 | 17% | 47% | 63% | 67% | 7% | 6,5 / 4 | 128,26 ± 135,68 | 0,00 / 6,88 / 1710,65 | 1,47 | 1,27 | 52,09 | 37% |
| baseline | all | 360 | 22% | 43% | 61% | 69% | 0% | 6,1 / 4 | 17,80 ± 3,23 | 0,06 / 7,48 / 224,07 | 1,86 | 1,41 | 17,60 | 22% |
| baseline | eval-lengths | 30 | 20% | 40% | 40% | 53% | 0% | 7,4 / 7 | 10,77 ± 3,90 | 2,02 / 6,14 / 41,62 | 2,00 | 1,27 | 9,92 | 21% |
| baseline | eval-three-slots | 30 | 53% | 73% | 80% | 83% | 0% | 3,6 / 1 | 6,65 ± 1,63 | 1,70 / 4,39 / 16,67 | 3,00 | 1,43 | 9,45 | 40% |
| baseline | eval-crowded | 30 | 30% | 37% | 63% | 73% | 0% | 5,0 / 4 | 9,86 ± 2,58 | 2,26 / 8,00 / 23,37 | 1,00 | 1,71 | 9,40 | 47% |
| baseline | eval-poor | 30 | 30% | 73% | 93% | 97% | 0% | 2,6 / 2 | 37,01 ± 8,24 | 15,30 / 24,76 / 92,09 | 2,00 | 1,62 | 9,93 | 8% |
| baseline | eval-rich | 30 | 20% | 30% | 43% | 50% | 0% | 6,6 / 7 | 1,58 ± 0,19 | 0,92 / 1,58 / 2,59 | 2,00 | 1,51 | 9,66 | 26% |
| baseline | eval-tight-supply | 30 | 30% | 63% | 87% | 97% | 0% | 3,0 / 3 | 16,52 ± 3,66 | 5,22 / 15,81 / 34,74 | 2,00 | 1,65 | 9,45 | 17% |
| baseline | eval-dear-goods | 30 | 3% | 17% | 37% | 63% | 0% | 7,3 / 7 | 82,45 ± 20,40 | 25,03 / 59,92 / 211,76 | 1,07 | 1,08 | 97,76 | 4% |
| baseline | eval-small-field | 30 | 40% | 83% | 97% | 100% | 0% | 2,2 / 2 | 7,78 ± 1,77 | 1,47 / 6,23 / 19,67 | 1,97 | 1,17 | 9,38 | 16% |
| baseline | eval-large-field | 30 | 17% | 30% | 47% | 57% | 0% | 9,1 / 6 | 9,56 ± 2,33 | 1,98 / 8,01 / 22,28 | 2,00 | 1,40 | 9,87 | 28% |
| baseline | eval-wrong-beliefs | 30 | 3% | 10% | 20% | 27% | 0% | 12,2 / 14 | 5,30 ± 2,26 | 0,06 / 2,76 / 22,34 | 2,00 | 1,44 | 4,37 | 27% |
| baseline | eval-slow-bids | 30 | 23% | 57% | 90% | 97% | 0% | 3,1 / 3 | 7,48 ± 0,69 | 4,56 / 7,05 / 12,52 | 2,00 | 1,60 | 10,31 | 15% |
| baseline | eval-everything | 30 | 0% | 7% | 30% | 37% | 3% | 11,1 / 10 | 18,69 ± 17,05 | 0,16 / 3,04 / 224,07 | 1,23 | 0,97 | 21,90 | 18% |

Familiile: `eval-lengths`: Default rules with game lengths never used in development; mixed auction modes, half of the maps without geometry; `eval-three-slots`: Three stores allowed per team, exactly as many stores as slots; `eval-crowded`: Fewer stores than teams (0.7 per team): at least 30% of the field ends without a store; `eval-poor`: A fifth of the usual budget with the usual goods prices: working capital is the limit; `eval-rich`: Ten times the usual budget: money is not the limit, stores and suppliers are; `eval-tight-supply`: Three suppliers that together cover half of the demand; `eval-dear-goods`: Goods eight times dearer against the same budget, with wide price gaps between suppliers; `eval-small-field`: Four to eight teams; `eval-large-field`: Thirty-five to fifty teams, more than in any development scenario; `eval-wrong-beliefs`: Hidden rule parameters up to 70% away from the documented defaults; `eval-slow-bids`: Short rounds, slow polling and a cooldown as long as the round: one bid attempt per round; `eval-everything`: Far from every default at once: map, hidden parameters, auction settings, 8 to 40 teams, 40 to 1000 ticks, three teams playing our own strategy.

Cele mai slabe trei familii ale strategiei folosite: `eval-everything` (rang mediu 6,5, primii 7 în 67%), `eval-rich` (rang mediu 3,6, primii 7 în 83%), `eval-wrong-beliefs` (rang mediu 3,2, primii 7 în 83%).

### Pe familiile de evaluare (nou: scenariile și adversarii)

| contender | family | games | win | top 3 | top 5 | finalist | DNQ | rank mean / median | net worth / budget | worst / median / best | stores | portfolio | profit / customer-tick | paid |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| current | all | 360 | 13% | 26% | 40% | 49% | 9% | 9,5 / 8 | 16,98 ± 5,29 | 0,00 / 5,29 / 617,06 | 1,84 | 0,95 | 20,50 | 27% |
| current | eval-lengths | 30 | 33% | 57% | 67% | 70% | 0% | 6,0 / 3 | 10,55 ± 2,72 | 2,09 / 9,64 / 39,91 | 2,00 | 1,51 | 9,92 | 18% |
| current | eval-three-slots | 30 | 47% | 57% | 63% | 63% | 0% | 6,0 / 2 | 5,26 ± 1,18 | 2,00 / 4,04 / 13,54 | 3,00 | 1,14 | 9,67 | 46% |
| current | eval-crowded | 30 | 0% | 0% | 3% | 3% | 97% | 18,1 / 19 | 1,08 ± 0,16 | 1,00 / 1,00 / 3,46 | 0,03 | 0,04 | 9,35 | 2% |
| current | eval-poor | 30 | 3% | 10% | 33% | 50% | 0% | 10,1 / 8 | 21,72 ± 5,29 | 8,30 / 12,92 / 51,74 | 2,00 | 0,94 | 9,61 | 28% |
| current | eval-rich | 30 | 0% | 0% | 0% | 17% | 0% | 13,2 / 14 | 1,30 ± 0,09 | 0,78 / 1,27 / 1,67 | 2,00 | 0,83 | 9,87 | 13% |
| current | eval-tight-supply | 30 | 0% | 10% | 23% | 37% | 0% | 11,0 / 10 | 8,48 ± 1,53 | 3,86 / 8,36 / 16,70 | 2,00 | 0,93 | 9,19 | 35% |
| current | eval-dear-goods | 30 | 0% | 10% | 23% | 27% | 0% | 11,2 / 10 | 68,09 ± 16,51 | 15,97 / 42,35 / 152,41 | 2,00 | 0,92 | 88,74 | 29% |
| current | eval-small-field | 30 | 13% | 57% | 90% | 100% | 0% | 3,4 / 3 | 5,97 ± 0,98 | 2,49 / 6,20 / 11,38 | 2,00 | 0,88 | 9,71 | 19% |
| current | eval-large-field | 30 | 20% | 23% | 33% | 40% | 0% | 11,3 / 10 | 7,11 ± 1,39 | 2,52 / 6,80 / 14,89 | 2,00 | 1,11 | 9,85 | 29% |
| current | eval-wrong-beliefs | 30 | 23% | 33% | 50% | 53% | 0% | 7,3 / 6 | 7,78 ± 3,00 | 0,64 / 4,64 / 32,62 | 1,83 | 1,05 | 9,38 | 26% |
| current | eval-slow-bids | 30 | 10% | 23% | 50% | 63% | 0% | 6,3 / 6 | 5,02 ± 0,30 | 3,75 / 4,95 / 7,48 | 2,00 | 1,07 | 10,22 | 40% |
| current | eval-everything | 30 | 7% | 30% | 43% | 63% | 13% | 10,0 / 6 | 61,39 ± 55,37 | 0,00 / 3,54 / 617,06 | 1,27 | 0,94 | 54,17 | 34% |
| baseline | all | 360 | 8% | 16% | 24% | 32% | 9% | 13,8 / 15 | 7,93 ± 1,28 | 0,00 / 4,24 / 159,57 | 1,69 | 0,87 | 15,16 | 20% |
| baseline | eval-lengths | 30 | 37% | 47% | 47% | 50% | 0% | 9,3 / 8 | 9,27 ± 2,93 | 2,00 / 7,24 / 40,30 | 1,93 | 1,49 | 8,63 | 10% |
| baseline | eval-three-slots | 30 | 17% | 40% | 50% | 53% | 0% | 8,9 / 5 | 4,18 ± 0,85 | 1,66 / 3,31 / 9,95 | 2,83 | 1,01 | 8,52 | 40% |
| baseline | eval-crowded | 30 | 0% | 3% | 3% | 3% | 93% | 18,0 / 19 | 1,15 ± 0,21 | 1,00 / 1,00 / 3,89 | 0,07 | 0,08 | 8,46 | 3% |
| baseline | eval-poor | 30 | 7% | 7% | 20% | 30% | 0% | 12,4 / 12 | 18,11 ± 4,00 | 4,14 / 13,73 / 45,86 | 1,73 | 0,88 | 9,00 | 26% |
| baseline | eval-rich | 30 | 7% | 17% | 23% | 43% | 0% | 11,8 / 13 | 1,33 ± 0,11 | 0,76 / 1,33 / 1,84 | 2,00 | 1,18 | 8,63 | 20% |
| baseline | eval-tight-supply | 30 | 7% | 10% | 10% | 13% | 0% | 15,1 / 16 | 5,72 ± 1,11 | 2,04 / 4,45 / 12,14 | 1,83 | 0,84 | 7,09 | 30% |
| baseline | eval-dear-goods | 30 | 0% | 0% | 0% | 0% | 0% | 19,7 / 21 | 26,12 ± 4,63 | 9,12 / 23,15 / 55,22 | 1,03 | 0,48 | 76,96 | 22% |
| baseline | eval-small-field | 30 | 3% | 37% | 80% | 97% | 0% | 4,1 / 4 | 5,36 ± 0,97 | 0,91 / 5,94 / 10,49 | 1,87 | 0,82 | 8,86 | 20% |
| baseline | eval-large-field | 30 | 3% | 13% | 13% | 17% | 0% | 22,5 / 20 | 5,74 ± 1,25 | 1,00 / 5,48 / 14,96 | 1,93 | 0,93 | 8,81 | 13% |
| baseline | eval-wrong-beliefs | 30 | 0% | 0% | 0% | 3% | 0% | 19,2 / 21 | 2,76 ± 1,09 | 0,10 / 1,82 / 10,36 | 1,93 | 0,96 | 3,18 | 15% |
| baseline | eval-slow-bids | 30 | 10% | 17% | 27% | 47% | 0% | 10,3 / 8 | 4,50 ± 0,31 | 3,04 / 4,50 / 7,31 | 2,00 | 0,99 | 9,41 | 24% |
| baseline | eval-everything | 30 | 0% | 7% | 10% | 27% | 13% | 13,9 / 13 | 10,92 ± 10,62 | 0,00 / 1,71 / 159,57 | 1,10 | 0,77 | 18,60 | 17% |

Familiile: `eval-lengths`: Default rules with game lengths never used in development; mixed auction modes, half of the maps without geometry; `eval-three-slots`: Three stores allowed per team, exactly as many stores as slots; `eval-crowded`: Fewer stores than teams (0.7 per team): at least 30% of the field ends without a store; `eval-poor`: A fifth of the usual budget with the usual goods prices: working capital is the limit; `eval-rich`: Ten times the usual budget: money is not the limit, stores and suppliers are; `eval-tight-supply`: Three suppliers that together cover half of the demand; `eval-dear-goods`: Goods eight times dearer against the same budget, with wide price gaps between suppliers; `eval-small-field`: Four to eight teams; `eval-large-field`: Thirty-five to fifty teams, more than in any development scenario; `eval-wrong-beliefs`: Hidden rule parameters up to 70% away from the documented defaults; `eval-slow-bids`: Short rounds, slow polling and a cooldown as long as the round: one bid attempt per round; `eval-everything`: Far from every default at once: map, hidden parameters, auction settings, 8 to 40 teams, 40 to 1000 ticks, three teams playing our own strategy.

Cele mai slabe trei familii ale strategiei folosite: `eval-crowded` (rang mediu 18,1, primii 7 în 3%), `eval-rich` (rang mediu 13,2, primii 7 în 17%), `eval-large-field` (rang mediu 11,3, primii 7 în 40%).

### Adversarii de evaluare (nou: adversarii)

| agent | games | win | top 3 | DNQ | rank mean | net worth / budget | portfolio | profit / customer-tick | paid | rejected | errors |
|---|---|---|---|---|---|---|---|---|---|---|---|
| current | 360 | 12% | 26% | 3% | 9,2 | 8,64 | 0,98 | 10,23 | 39% | 0 | 0 |
| zone_diversifier | 690 | 7% | 18% | 1% | 10,5 | 8,64 | 1,07 | 9,04 | 73% | 0 | 0 |
| kelly_bidder | 654 | 7% | 19% | 1% | 10,3 | 8,64 | 1,00 | 9,44 | 65% | 0 | 0 |
| clone | 1500 | 5% | 15% | 0% | 10,7 | 7,04 | 0,98 | 10,06 | 32% | 0 | 0 |
| pid_controller | 660 | 4% | 14% | 0% | 11,0 | 8,20 | 0,96 | 9,38 | 57% | 0 | 0 |
| supply_ladder | 708 | 4% | 16% | 1% | 11,1 | 8,30 | 0,95 | 9,32 | 52% | 0 | 0 |
| minimax_regret | 750 | 4% | 12% | 0% | 11,1 | 8,77 | 0,99 | 9,57 | 72% | 0 | 0 |
| scoreboard_gambler | 675 | 4% | 12% | 1% | 11,1 | 9,14 | 1,07 | 9,28 | 75% | 0 | 0 |
| bandit_pricer | 639 | 3% | 11% | 1% | 11,5 | 8,24 | 1,02 | 8,95 | 66% | 0 | 0 |
| tit_for_tat | 699 | 3% | 9% | 1% | 11,6 | 8,28 | 0,97 | 9,44 | 62% | 0 | 0 |

### Adversarii de evaluare (nou: scenariile și adversarii)

| agent | games | win | top 3 | DNQ | rank mean | net worth / budget | portfolio | profit / customer-tick | paid | rejected | errors |
|---|---|---|---|---|---|---|---|---|---|---|---|
| current | 360 | 13% | 26% | 9% | 9,5 | 16,98 | 0,95 | 20,50 | 27% | 0 | 0 |
| kelly_bidder | 909 | 8% | 22% | 2% | 11,8 | 15,37 | 1,03 | 16,61 | 61% | 0 | 0 |
| clone | 90 | 10% | 28% | 13% | 9,5 | 82,25 | 0,94 | 55,12 | 29% | 0 | 0 |
| supply_ladder | 873 | 5% | 19% | 2% | 12,1 | 12,66 | 0,98 | 14,71 | 38% | 0 | 0 |
| zone_diversifier | 909 | 4% | 14% | 2% | 12,5 | 15,74 | 1,03 | 16,38 | 60% | 0 | 0 |
| pid_controller | 894 | 4% | 12% | 2% | 13,6 | 12,96 | 0,94 | 16,41 | 43% | 0 | 0 |
| scoreboard_gambler | 918 | 3% | 9% | 3% | 12,8 | 12,87 | 1,04 | 16,06 | 62% | 0 | 0 |
| bandit_pricer | 876 | 3% | 11% | 1% | 13,5 | 15,88 | 1,04 | 17,20 | 56% | 0 | 0 |
| tit_for_tat | 984 | 3% | 10% | 4% | 13,4 | 14,75 | 0,96 | 17,02 | 47% | 0 | 0 |
| minimax_regret | 906 | 3% | 10% | 2% | 14,4 | 11,84 | 0,94 | 15,86 | 60% | 0 | 0 |

## B5 — După reparații, pe jocuri noi

Evaluarea B3 a scos la iveală patru defecte ([EXPERIMENTS.md](EXPERIMENTS.md), E24), reparate în E25. Reparațiile au fost construite pe jocurile din B3, deci acelea nu mai pot spune dacă reparațiile țin. Aici strategia reparată joacă jocuri pe care nu le-a văzut nimeni (seed 20261207), în aceleași patru combinații. **Scenariile și adversarii sunt însă cei din B3, deci nu mai sunt nevăzuți:** B5 verifică doar că reparațiile nu sunt potrivite pe un seed, nu că generalizează la alți adversari. `frozen` este strategia așa cum a fost evaluată în B3 (toate reparațiile oprite), pe aceleași jocuri.

| scenarii | adversari | contender | games | win | top 3 | top 5 | finalist | DNQ | rank mean / median | net worth / budget | worst / median / best | series won | series in top 7 | series with a DNQ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| de dezvoltare | de dezvoltare | current | 360 | 34% | 63% | 72% | 79% | 0 din 360 | 4,3 / 2 | 17,61 ± 5,15 | 0,48 / 10,72 / 885,75 | 48% | 82% | 0% |
| de dezvoltare | de dezvoltare | frozen | 360 | 35% | 62% | 72% | 79% | 0 din 360 | 4,2 / 2 | 17,08 ± 4,25 | 0,48 / 10,70 / 702,39 | 48% | 82% | 0% |
| de dezvoltare | de dezvoltare | baseline | 360 | 16% | 35% | 53% | 64% | 0 din 360 | 6,8 / 5 | 10,85 ± 1,30 | 0,12 / 7,92 / 132,96 | 14% | 63% | 0% |
| de evaluare | de dezvoltare | current | 360 | 53% | 84% | 92% | 95% | 0 din 360 | 2,4 / 1 | 39,66 ± 13,03 | 0,20 / 9,36 / 1977,09 | 70% | 99% | 0% |
| de evaluare | de dezvoltare | frozen | 360 | 53% | 84% | 92% | 96% | 0 din 360 | 2,3 / 1 | 39,63 ± 12,91 | 0,10 / 9,34 / 1946,71 | 71% | 99% | 0% |
| de evaluare | de dezvoltare | baseline | 360 | 20% | 45% | 59% | 67% | 1 din 360 | 6,4 / 4 | 18,68 ± 3,42 | 0,03 / 7,21 / 228,30 | 28% | 78% | 1% |
| de dezvoltare | de evaluare | current | 360 | 14% | 29% | 39% | 48% | 0 din 360 | 8,5 / 8 | 10,24 ± 3,00 | 0,40 / 6,69 / 528,17 | 9% | 51% | 0% |
| de dezvoltare | de evaluare | frozen | 360 | 14% | 30% | 40% | 49% | 9 din 360 | 8,7 / 8 | 9,89 ± 2,53 | 0,11 / 6,17 / 432,50 | 4% | 48% | 6% |
| de dezvoltare | de evaluare | baseline | 360 | 4% | 12% | 20% | 27% | 33 din 360 | 13,3 / 15 | 5,24 ± 0,51 | 0,00 / 3,54 / 50,77 | 0% | 12% | 17% |
| de evaluare | de evaluare | current | 360 | 15% | 32% | 44% | 52% | 3 din 360 | 9,0 / 7 | 16,65 ± 3,60 | 0,00 / 6,07 / 278,44 | 17% | 52% | 2% |
| de evaluare | de evaluare | frozen | 360 | 14% | 29% | 41% | 48% | 31 din 360 | 10,1 / 8 | 17,00 ± 4,37 | 0,10 / 5,27 / 487,46 | 15% | 44% | 12% |
| de evaluare | de evaluare | baseline | 360 | 9% | 18% | 24% | 30% | 34 din 360 | 14,6 / 16 | 7,28 ± 1,00 | 0,00 / 4,20 / 82,45 | 7% | 24% | 11% |

Rulările:

- `experiments/results/B5_known_scenarios_known_opponents.json`: rulat 2026-12-04 20:52, commit `f05b1dc`, seed 20261207, 30 de jocuri per familie, 12 familii, 22 de tipuri de adversari, 12 procese, 1034 s; 2520 de jocuri jucate, 0 eșuate.
- `experiments/results/B5_evaluation_scenarios_known_opponents.json`: rulat 2026-12-04 21:04, commit `f05b1dc`, seed 20261207, 30 de jocuri per familie, 12 familii, 22 de tipuri de adversari, 12 procese, 737 s; 2520 de jocuri jucate, 0 eșuate.
- `experiments/results/B5_known_scenarios_evaluation_opponents.json`: rulat 2026-12-04 21:23, commit `f05b1dc`, seed 20261207, 30 de jocuri per familie, 12 familii, 8 tipuri de adversari, 12 procese, 1088 s; 2520 de jocuri jucate, 0 eșuate.
- `experiments/results/B5_evaluation_scenarios_evaluation_opponents.json`: rulat 2026-12-04 21:38, commit `f05b1dc`, seed 20261207, 30 de jocuri per familie, 12 familii, 8 tipuri de adversari, 12 procese, 938 s; 2520 de jocuri jucate, 0 eșuate.

### Fiecare reparație, oprită pe rând

Aceleași jocuri; diferențele sunt ale variantei față de strategia folosită. La avere netă, o valoare negativă înseamnă că varianta fără reparație iese mai slab, deci reparația ajută. La rang este invers: o valoare pozitivă înseamnă că varianta ajunge mai jos în clasament. „Mai bune / mai rele” numără jocurile în care varianta a ieșit mai bine, respectiv mai rău decât strategia folosită.

| scenarii | adversari | variantă | avere netă | jocuri mai bune / mai rele / egale | rang | DNQ: varianta / strategia folosită | cel mai slab joc: varianta / strategia folosită |
|---|---|---|---|---|---|---|---|
| de dezvoltare | de dezvoltare | toate oprite (strategia evaluată în B3) | −0,53 ± 1,01 | 83 / 82 / 195 | −0,03 ± 0,11 | 0 din 360 / 0 din 360 | 0,48 / 0,48 |
| de dezvoltare | de dezvoltare | fără protecția primului magazin | −0,45 ± 0,79 | 22 / 22 / 316 | −0,01 ± 0,10 | 0 din 360 / 0 din 360 | 0,48 / 0,48 |
| de dezvoltare | de dezvoltare | fără garda de stoc la prețul pentru rating | +0,01 ± 0,05 | 34 / 39 / 287 | +0,02 ± 0,02 | 0 din 360 / 0 din 360 | 0,48 / 0,48 |
| de dezvoltare | de dezvoltare | fără lungimea contractului după marjă | +0,02 ± 0,08 | 51 / 55 / 254 | −0,00 ± 0,03 | 0 din 360 / 0 din 360 | 0,48 / 0,48 |
| de dezvoltare | de dezvoltare | fără limita după soldul rivalilor | −0,01 ± 0,01 | 19 / 21 / 320 | −0,00 ± 0,02 | 0 din 360 / 0 din 360 | 0,48 / 0,48 |
| de evaluare | de dezvoltare | toate oprite (strategia evaluată în B3) | −0,02 ± 0,30 | 56 / 84 / 220 | −0,04 ± 0,11 | 0 din 360 / 0 din 360 | 0,10 / 0,20 |
| de evaluare | de dezvoltare | fără protecția primului magazin | −0,10 ± 0,34 | 14 / 11 / 335 | −0,06 ± 0,11 | 0 din 360 / 0 din 360 | 0,20 / 0,20 |
| de evaluare | de dezvoltare | fără garda de stoc la prețul pentru rating | +0,91 ± 1,96 | 26 / 23 / 311 | +0,00 ± 0,02 | 0 din 360 / 0 din 360 | 0,20 / 0,20 |
| de evaluare | de dezvoltare | fără lungimea contractului după marjă | −0,60 ± 1,41 | 39 / 63 / 258 | +0,04 ± 0,04 | 0 din 360 / 0 din 360 | 0,19 / 0,20 |
| de evaluare | de dezvoltare | fără limita după soldul rivalilor | −0,01 ± 0,01 | 3 / 13 / 344 | +0,00 ± 0,01 | 0 din 360 / 0 din 360 | 0,20 / 0,20 |
| de dezvoltare | de evaluare | toate oprite (strategia evaluată în B3) | −0,35 ± 0,54 | 63 / 104 / 193 | +0,19 ± 0,33 | 9 din 360 / 0 din 360 | 0,11 / 0,40 |
| de dezvoltare | de evaluare | fără protecția primului magazin | −0,26 ± 0,54 | 35 / 31 / 294 | −0,16 ± 0,29 | 9 din 360 / 0 din 360 | 0,38 / 0,40 |
| de dezvoltare | de evaluare | fără garda de stoc la prețul pentru rating | +0,00 ± 0,01 | 27 / 19 / 314 | +0,02 ± 0,02 | 0 din 360 / 0 din 360 | 0,40 / 0,40 |
| de dezvoltare | de evaluare | fără lungimea contractului după marjă | +0,00 ± 0,02 | 37 / 44 / 279 | +0,01 ± 0,03 | 0 din 360 / 0 din 360 | 0,40 / 0,40 |
| de dezvoltare | de evaluare | fără limita după soldul rivalilor | −0,13 ± 0,05 | 39 / 73 / 248 | +0,60 ± 0,25 | 0 din 360 / 0 din 360 | 0,10 / 0,40 |
| de evaluare | de evaluare | toate oprite (strategia evaluată în B3) | +0,35 ± 1,46 | 31 / 99 / 230 | +1,02 ± 0,37 | 31 din 360 / 3 din 360 | 0,10 / 0,00 |
| de evaluare | de evaluare | fără protecția primului magazin | −0,39 ± 0,37 | 7 / 39 / 314 | +0,87 ± 0,35 | 31 din 360 / 3 din 360 | 0,33 / 0,00 |
| de evaluare | de evaluare | fără garda de stoc la prețul pentru rating | +0,85 ± 1,38 | 31 / 21 / 308 | −0,01 ± 0,04 | 3 din 360 / 3 din 360 | 0,00 / 0,00 |
| de evaluare | de evaluare | fără lungimea contractului după marjă | +0,25 ± 0,45 | 24 / 64 / 272 | +0,04 ± 0,05 | 3 din 360 / 3 din 360 | 0,00 / 0,00 |
| de evaluare | de evaluare | fără limita după soldul rivalilor | +0,74 ± 1,47 | 4 / 27 / 329 | +0,13 ± 0,12 | 3 din 360 / 3 din 360 | 0,00 / 0,00 |

### Familiile în care reparațiile schimbă rezultatul

Toate familiile, din toate cele patru combinații, în care rangul mediu diferă cu cel puțin 0,3 locuri sau diferă numărul de jocuri fără magazin; restul nu sunt listate. În fiecare celulă: strategia reparată / strategia înghețată, pe aceleași jocuri. Sunt câte 30 de jocuri per familie, deci diferențele mici de rang nu se disting de zgomot; tabelul există ca să se vadă și unde reparațiile costă, nu doar unde ajută.

| scenarii | adversari | familie | rang mediu | primii 7 | DNQ | plătit pe magazine | avere netă / buget | cel mai slab joc |
|---|---|---|---|---|---|---|---|---|
| de evaluare | de dezvoltare | `eval-crowded` | 3,6 / 2,9 | 83% / 90% | 0 din 30 / 0 din 30 | 62% / 63% | 12,51 / 13,02 | 2,88 / 3,36 |
| de dezvoltare | de evaluare | `organizers` | 8,0 / 8,3 | 57% / 53% | 0 din 30 / 0 din 30 | 32% / 37% | 10,10 / 10,04 | 2,12 / 1,40 |
| de dezvoltare | de evaluare | `announced` | 8,0 / 8,4 | 47% / 47% | 0 din 30 / 0 din 30 | 32% / 38% | 8,73 / 8,68 | 1,72 / 1,72 |
| de dezvoltare | de evaluare | `randomized` | 6,3 / 6,5 | 67% / 60% | 0 din 30 / 2 din 30 | 45% / 42% | 32,60 / 29,64 | 0,40 / 0,11 |
| de dezvoltare | de evaluare | `scarce` | 6,4 / 9,3 | 63% / 47% | 0 din 30 / 0 din 30 | 40% / 84% | 7,24 / 6,47 | 1,54 / 0,96 |
| de dezvoltare | de evaluare | `scarce-parallel` | 10,9 / 9,0 | 30% / 60% | 0 din 30 / 7 din 30 | 90% / 55% | 5,78 / 5,50 | 0,67 / 1,00 |
| de evaluare | de evaluare | `eval-crowded` | 7,3 / 16,4 | 53% / 13% | 0 din 30 / 26 din 30 | 97% / 10% | 8,41 / 2,23 | 1,72 / 1,00 |
| de evaluare | de evaluare | `eval-rich` | 11,9 / 13,5 | 30% / 23% | 0 din 30 / 0 din 30 | 8% / 12% | 1,36 / 1,32 | 1,07 / 0,91 |
| de evaluare | de evaluare | `eval-everything` | 11,9 / 13,3 | 50% / 43% | 3 din 30 / 5 din 30 | 42% / 39% | 47,59 / 57,55 | 0,00 / 0,10 |

### Pe familii: scenarii de dezvoltare, adversari de evaluare

| contender | family | games | win | top 3 | top 5 | finalist | DNQ | rank mean / median | net worth / budget | worst / median / best | stores | portfolio | profit / customer-tick | paid |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| current | all | 360 | 14% | 29% | 39% | 48% | 0% | 8,5 / 8 | 10,24 ± 3,00 | 0,40 / 6,69 / 528,17 | 1,73 | 1,03 | 11,44 | 38% |
| current | organizers | 30 | 27% | 30% | 43% | 57% | 0% | 8,0 / 6 | 10,10 ± 2,74 | 2,12 / 7,90 / 23,98 | 2,00 | 1,03 | 9,70 | 32% |
| current | organizers-parallel | 30 | 13% | 40% | 53% | 57% | 0% | 7,3 / 4 | 8,29 ± 2,92 | 1,63 / 4,60 / 32,00 | 2,00 | 0,99 | 9,90 | 30% |
| current | announced | 30 | 17% | 30% | 40% | 47% | 0% | 8,0 / 8 | 8,73 ± 2,75 | 1,72 / 5,98 / 28,33 | 2,00 | 1,01 | 9,77 | 32% |
| current | misbelief | 30 | 20% | 37% | 50% | 63% | 0% | 7,3 / 6 | 8,98 ± 2,53 | 0,81 / 6,92 / 23,10 | 2,00 | 0,99 | 10,19 | 35% |
| current | randomized | 30 | 27% | 40% | 53% | 67% | 0% | 6,3 / 5 | 32,60 ± 34,55 | 0,40 / 4,27 / 528,17 | 1,77 | 1,13 | 29,27 | 45% |
| current | selfplay | 30 | 0% | 13% | 20% | 23% | 0% | 10,5 / 10 | 8,13 ± 1,66 | 1,77 / 9,63 / 14,57 | 2,00 | 0,94 | 10,06 | 30% |
| current | mirror | 30 | 10% | 17% | 30% | 40% | 0% | 10,9 / 13 | 7,17 ± 1,89 | 1,81 / 5,60 / 16,71 | 2,00 | 0,99 | 10,21 | 15% |
| current | scarce | 30 | 27% | 43% | 50% | 63% | 0% | 6,4 / 6 | 7,24 ± 2,16 | 1,54 / 6,66 / 20,02 | 1,00 | 1,03 | 9,71 | 40% |
| current | scarce-parallel | 30 | 3% | 10% | 23% | 30% | 0% | 10,9 / 10 | 5,78 ± 1,82 | 0,67 / 5,00 / 21,01 | 1,03 | 1,14 | 8,56 | 90% |
| current | scarce-mirror | 30 | 7% | 27% | 30% | 37% | 0% | 9,8 / 10 | 7,20 ± 2,06 | 1,04 / 6,02 / 22,04 | 1,00 | 0,98 | 9,92 | 54% |
| current | blind | 30 | 13% | 43% | 43% | 53% | 0% | 7,4 / 7 | 11,80 ± 3,98 | 2,04 / 9,06 / 52,51 | 2,00 | 1,09 | 10,09 | 13% |
| current | blind-mirror | 30 | 10% | 20% | 33% | 43% | 0% | 9,8 / 12 | 6,80 ± 1,68 | 1,66 / 7,41 / 16,04 | 2,00 | 1,01 | 9,93 | 37% |
| frozen | all | 360 | 14% | 30% | 40% | 49% | 2% | 8,7 / 8 | 9,89 ± 2,53 | 0,11 / 6,17 / 432,50 | 1,72 | 1,02 | 11,51 | 39% |
| frozen | organizers | 30 | 23% | 30% | 40% | 53% | 0% | 8,3 / 7 | 10,04 ± 2,76 | 1,40 / 7,90 / 23,98 | 2,00 | 1,03 | 9,65 | 37% |
| frozen | organizers-parallel | 30 | 13% | 37% | 53% | 57% | 0% | 7,3 / 4 | 8,28 ± 2,92 | 1,63 / 4,60 / 32,00 | 2,00 | 0,99 | 9,90 | 30% |
| frozen | announced | 30 | 7% | 27% | 37% | 47% | 0% | 8,4 / 8 | 8,68 ± 2,78 | 1,72 / 5,82 / 28,33 | 2,00 | 1,01 | 9,74 | 38% |
| frozen | misbelief | 30 | 20% | 37% | 50% | 63% | 0% | 7,3 / 6 | 9,00 ± 2,53 | 0,81 / 6,92 / 23,10 | 2,00 | 0,99 | 10,21 | 35% |
| frozen | randomized | 30 | 27% | 37% | 53% | 60% | 7% | 6,5 / 5 | 29,64 ± 28,63 | 0,11 / 3,73 / 432,50 | 1,67 | 1,08 | 30,61 | 42% |
| frozen | selfplay | 30 | 0% | 13% | 20% | 23% | 0% | 10,6 / 10 | 8,09 ± 1,65 | 1,77 / 9,61 / 14,57 | 2,00 | 0,94 | 10,05 | 31% |
| frozen | mirror | 30 | 10% | 20% | 23% | 40% | 0% | 10,9 / 13 | 7,18 ± 1,90 | 1,81 / 5,58 / 16,87 | 2,00 | 0,99 | 10,21 | 16% |
| frozen | scarce | 30 | 17% | 30% | 40% | 47% | 0% | 9,3 / 10 | 6,47 ± 2,04 | 0,96 / 5,80 / 18,39 | 1,00 | 1,03 | 9,29 | 84% |
| frozen | scarce-parallel | 30 | 20% | 43% | 57% | 60% | 23% | 9,0 / 5 | 5,50 ± 1,97 | 1,00 / 3,02 / 21,33 | 1,00 | 1,11 | 9,25 | 55% |
| frozen | scarce-mirror | 30 | 3% | 27% | 30% | 37% | 0% | 9,9 / 11 | 7,21 ± 2,07 | 1,03 / 6,10 / 22,68 | 1,00 | 0,98 | 9,91 | 54% |
| frozen | blind | 30 | 13% | 43% | 43% | 53% | 0% | 7,4 / 7 | 11,79 ± 3,97 | 2,04 / 9,06 / 52,51 | 2,00 | 1,09 | 10,08 | 13% |
| frozen | blind-mirror | 30 | 10% | 20% | 33% | 43% | 0% | 9,8 / 12 | 6,80 ± 1,67 | 1,66 / 7,40 / 16,04 | 2,00 | 1,01 | 9,92 | 37% |

Cele mai slabe trei familii ale strategiei folosite: `mirror` (rang mediu 10,9, primii 7 în 40%, DNQ 0 din 30), `scarce-parallel` (rang mediu 10,9, primii 7 în 30%, DNQ 0 din 30), `selfplay` (rang mediu 10,5, primii 7 în 23%, DNQ 0 din 30).

### Pe familii: scenarii de evaluare, adversari de evaluare

| contender | family | games | win | top 3 | top 5 | finalist | DNQ | rank mean / median | net worth / budget | worst / median / best | stores | portfolio | profit / customer-tick | paid |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| current | all | 360 | 15% | 32% | 44% | 52% | 1% | 9,0 / 7 | 16,65 ± 3,60 | 0,00 / 6,07 / 278,44 | 1,92 | 1,06 | 19,41 | 34% |
| current | eval-lengths | 30 | 30% | 60% | 67% | 70% | 0% | 5,3 / 3 | 8,78 ± 1,83 | 2,38 / 7,65 / 21,23 | 2,00 | 1,47 | 10,03 | 27% |
| current | eval-three-slots | 30 | 47% | 50% | 57% | 63% | 0% | 6,5 / 4 | 6,05 ± 1,28 | 2,12 / 4,71 / 13,58 | 3,00 | 1,15 | 9,88 | 45% |
| current | eval-crowded | 30 | 13% | 30% | 50% | 53% | 0% | 7,3 / 6 | 8,41 ± 2,10 | 1,72 / 5,97 / 22,21 | 1,00 | 1,71 | 8,43 | 97% |
| current | eval-poor | 30 | 0% | 17% | 30% | 37% | 0% | 11,2 / 10 | 22,96 ± 4,39 | 8,85 / 20,34 / 52,69 | 2,00 | 0,90 | 9,77 | 26% |
| current | eval-rich | 30 | 13% | 13% | 23% | 30% | 0% | 11,9 / 12 | 1,36 ± 0,09 | 1,07 / 1,41 / 1,98 | 2,00 | 0,80 | 9,86 | 8% |
| current | eval-tight-supply | 30 | 7% | 20% | 27% | 43% | 0% | 10,7 / 10 | 7,26 ± 1,66 | 2,88 / 4,89 / 16,29 | 2,00 | 0,93 | 9,28 | 33% |
| current | eval-dear-goods | 30 | 3% | 23% | 23% | 33% | 0% | 11,1 / 10 | 69,73 ± 16,31 | 17,72 / 46,67 / 166,36 | 2,00 | 0,90 | 87,87 | 25% |
| current | eval-small-field | 30 | 20% | 67% | 97% | 97% | 0% | 3,0 / 3 | 6,19 ± 1,07 | 2,25 / 6,41 / 12,58 | 2,00 | 0,96 | 10,00 | 23% |
| current | eval-large-field | 30 | 7% | 13% | 20% | 23% | 0% | 14,4 / 15 | 6,43 ± 1,38 | 2,61 / 6,05 / 16,89 | 2,00 | 1,01 | 9,99 | 28% |
| current | eval-wrong-beliefs | 30 | 20% | 47% | 60% | 77% | 0% | 6,2 / 4 | 10,42 ± 3,84 | 0,33 / 7,41 / 40,78 | 1,90 | 0,99 | 10,52 | 19% |
| current | eval-slow-bids | 30 | 7% | 27% | 50% | 53% | 0% | 8,9 / 6 | 4,64 ± 0,36 | 2,92 / 4,71 / 6,94 | 2,00 | 0,97 | 10,18 | 32% |
| current | eval-everything | 30 | 13% | 17% | 27% | 50% | 10% | 11,9 / 8 | 47,59 ± 31,22 | 0,00 / 6,12 / 278,44 | 1,10 | 0,88 | 50,16 | 42% |
| frozen | all | 360 | 14% | 29% | 41% | 48% | 9% | 10,1 / 8 | 17,00 ± 4,37 | 0,10 / 5,27 / 487,46 | 1,84 | 0,93 | 20,63 | 28% |
| frozen | eval-lengths | 30 | 30% | 60% | 67% | 70% | 0% | 5,3 / 3 | 8,77 ± 1,83 | 2,38 / 7,65 / 21,23 | 2,00 | 1,47 | 10,03 | 28% |
| frozen | eval-three-slots | 30 | 47% | 50% | 57% | 63% | 0% | 6,5 / 4 | 6,05 ± 1,28 | 2,12 / 4,71 / 13,58 | 3,00 | 1,15 | 9,88 | 45% |
| frozen | eval-crowded | 30 | 10% | 10% | 13% | 13% | 87% | 16,4 / 18 | 2,23 ± 1,42 | 1,00 / 1,00 / 20,87 | 0,13 | 0,27 | 9,52 | 10% |
| frozen | eval-poor | 30 | 0% | 17% | 30% | 37% | 0% | 11,4 / 10 | 22,65 ± 4,33 | 8,85 / 20,22 / 51,83 | 2,00 | 0,90 | 9,63 | 27% |
| frozen | eval-rich | 30 | 3% | 7% | 17% | 23% | 0% | 13,5 / 13 | 1,32 ± 0,09 | 0,91 / 1,37 / 1,98 | 2,00 | 0,80 | 9,87 | 12% |
| frozen | eval-tight-supply | 30 | 7% | 20% | 27% | 43% | 0% | 10,7 / 10 | 7,26 ± 1,66 | 2,88 / 4,89 / 16,29 | 2,00 | 0,93 | 9,28 | 34% |
| frozen | eval-dear-goods | 30 | 7% | 23% | 23% | 33% | 0% | 11,1 / 10 | 70,38 ± 16,70 | 17,47 / 46,10 / 166,15 | 2,00 | 0,90 | 87,99 | 27% |
| frozen | eval-small-field | 30 | 20% | 63% | 93% | 97% | 0% | 3,0 / 3 | 6,15 ± 1,07 | 2,16 / 6,15 / 12,58 | 2,00 | 0,96 | 10,00 | 27% |
| frozen | eval-large-field | 30 | 7% | 13% | 20% | 23% | 0% | 14,4 / 15 | 6,43 ± 1,38 | 2,61 / 5,97 / 16,89 | 2,00 | 1,01 | 9,99 | 28% |
| frozen | eval-wrong-beliefs | 30 | 20% | 47% | 67% | 80% | 0% | 6,0 / 4 | 10,53 ± 3,94 | 0,33 / 7,38 / 41,26 | 1,90 | 0,99 | 10,59 | 21% |
| frozen | eval-slow-bids | 30 | 7% | 27% | 50% | 53% | 0% | 8,9 / 6 | 4,63 ± 0,36 | 2,92 / 4,71 / 6,94 | 2,00 | 0,97 | 10,18 | 33% |
| frozen | eval-everything | 30 | 10% | 17% | 27% | 43% | 17% | 13,3 / 12 | 57,55 ± 41,86 | 0,10 / 5,56 / 487,46 | 1,00 | 0,83 | 56,97 | 39% |

Cele mai slabe trei familii ale strategiei folosite: `eval-large-field` (rang mediu 14,4, primii 7 în 23%, DNQ 0 din 30), `eval-rich` (rang mediu 11,9, primii 7 în 30%, DNQ 0 din 30), `eval-everything` (rang mediu 11,9, primii 7 în 50%, DNQ 3 din 30).

### Jocurile din B3, jucate din nou de strategia reparată

Date de dezvoltare, nu evaluare: reparațiile au fost construite uitându-ne la aceste jocuri. Arată doar că defectele găsite acolo nu mai apar acolo.

| scenarii | adversari | strategia | win | top 3 | finalist | DNQ | rank mean / median | worst | series in top 7 | series with a DNQ |
|---|---|---|---|---|---|---|---|---|---|---|
| de dezvoltare | de dezvoltare | înghețată (B3) | 33% | 61% | 79% | 0 din 360 | 4,4 / 2 | 0,30 | 80% | 0% |
| de dezvoltare | de dezvoltare | reparată | 34% | 62% | 80% | 0 din 360 | 4,4 / 2 | 0,30 | 81% | 0% |
| de evaluare | de dezvoltare | înghețată (B3) | 52% | 83% | 93% | 2 din 360 | 2,6 / 1 | 0,00 | 97% | 2% |
| de evaluare | de dezvoltare | reparată | 52% | 82% | 94% | 1 din 360 | 2,5 / 1 | 0,38 | 98% | 1% |
| de dezvoltare | de evaluare | înghețată (B3) | 12% | 26% | 48% | 10 din 360 | 9,2 / 8 | 0,13 | 38% | 7% |
| de dezvoltare | de evaluare | reparată | 15% | 28% | 48% | 0 din 360 | 9,1 / 8 | 0,02 | 44% | 0% |
| de evaluare | de evaluare | înghețată (B3) | 13% | 26% | 49% | 33 din 360 | 9,5 / 8 | 0,00 | 52% | 12% |
| de evaluare | de evaluare | reparată | 15% | 30% | 55% | 1 din 360 | 8,3 / 6 | 0,00 | 66% | 1% |
