# Benchmark-uri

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

## B1 — Strategia folosită față de cea de bază, pe toate familiile de scenarii

`current` este strategia `adaptive` cu configurația din `config/defaults.toml`; `baseline` este strategia de bază, pe aceleași jocuri. Rezultate: `experiments/results/B1_all_families.json`; rulat 2026-12-04 15:27, commit `c8f792a` (cu modificări necomise în arborele de lucru), seed 1, 30 de jocuri per familie, 12 familii, 22 de tipuri de adversari, 12 procese, 217 s; 720 de jocuri jucate, 0 eșuate.

### Pe familii

| contender | family | games | win | top 3 | finalist | DNQ | rank mean | net worth / budget | worst | stores | portfolio | profit / customer-tick | paid |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| current | all | 360 | 35% | 61% | 82% | 0% | 4,2 | 14,37 ± 1,61 | 0,44 | 1,74 | 1,57 | 11,31 | 39% |
| current | organizers | 30 | 70% | 90% | 100% | 0% | 1,6 | 23,76 ± 6,43 | 2,85 | 2,00 | 1,93 | 10,71 | 36% |
| current | organizers-parallel | 30 | 77% | 97% | 100% | 0% | 1,5 | 22,87 ± 6,88 | 2,61 | 2,00 | 2,34 | 10,70 | 38% |
| current | announced | 30 | 63% | 97% | 100% | 0% | 1,6 | 18,40 ± 5,74 | 2,66 | 2,00 | 1,84 | 10,64 | 31% |
| current | misbelief | 30 | 67% | 97% | 100% | 0% | 1,6 | 14,50 ± 4,71 | 1,44 | 2,00 | 1,87 | 10,52 | 33% |
| current | randomized | 30 | 27% | 53% | 80% | 0% | 4,8 | 21,44 ± 10,87 | 0,44 | 1,47 | 1,58 | 18,96 | 44% |
| current | selfplay | 30 | 10% | 20% | 47% | 0% | 8,1 | 7,42 ± 1,94 | 1,64 | 2,00 | 1,14 | 10,23 | 26% |
| current | mirror | 30 | 3% | 17% | 40% | 0% | 9,9 | 7,02 ± 2,07 | 1,67 | 2,00 | 1,03 | 10,10 | 15% |
| current | scarce | 30 | 27% | 57% | 100% | 0% | 3,2 | 9,40 ± 2,94 | 2,00 | 1,00 | 1,41 | 10,66 | 55% |
| current | scarce-parallel | 30 | 27% | 77% | 93% | 0% | 2,8 | 13,98 ± 3,76 | 1,89 | 1,23 | 1,72 | 10,90 | 57% |
| current | scarce-mirror | 30 | 7% | 30% | 67% | 0% | 6,6 | 7,02 ± 2,22 | 1,63 | 1,13 | 1,20 | 10,42 | 45% |
| current | blind | 30 | 30% | 70% | 87% | 0% | 3,4 | 16,96 ± 4,96 | 2,21 | 2,00 | 1,40 | 11,44 | 44% |
| current | blind-mirror | 30 | 13% | 33% | 70% | 0% | 5,5 | 9,62 ± 2,38 | 2,20 | 2,00 | 1,32 | 10,42 | 41% |
| baseline | all | 360 | 12% | 36% | 62% | 0% | 7,2 | 9,94 ± 1,04 | 0,11 | 1,61 | 1,31 | 9,32 | 21% |
| baseline | organizers | 30 | 23% | 63% | 90% | 0% | 3,7 | 17,80 ± 5,29 | 2,26 | 2,00 | 1,53 | 9,57 | 11% |
| baseline | organizers-parallel | 30 | 47% | 80% | 100% | 0% | 2,1 | 17,55 ± 5,16 | 2,60 | 2,00 | 1,79 | 10,29 | 15% |
| baseline | announced | 30 | 13% | 67% | 97% | 0% | 3,4 | 14,93 ± 4,58 | 2,53 | 2,00 | 1,62 | 9,55 | 17% |
| baseline | misbelief | 30 | 10% | 27% | 53% | 0% | 9,3 | 7,38 ± 2,33 | 0,11 | 2,00 | 1,56 | 5,81 | 15% |
| baseline | randomized | 30 | 3% | 17% | 37% | 3% | 10,3 | 6,07 ± 4,32 | 0,12 | 1,20 | 1,23 | 10,12 | 24% |
| baseline | selfplay | 30 | 10% | 27% | 53% | 0% | 7,8 | 7,53 ± 1,94 | 1,81 | 1,70 | 1,10 | 9,68 | 1% |
| baseline | mirror | 30 | 7% | 23% | 37% | 0% | 10,6 | 7,72 ± 2,46 | 1,70 | 1,43 | 1,07 | 9,56 | 1% |
| baseline | scarce | 30 | 10% | 37% | 90% | 0% | 4,3 | 8,17 ± 2,52 | 1,81 | 1,00 | 1,41 | 9,14 | 40% |
| baseline | scarce-parallel | 30 | 7% | 40% | 77% | 0% | 5,0 | 9,62 ± 2,35 | 2,09 | 1,00 | 1,43 | 9,11 | 38% |
| baseline | scarce-mirror | 30 | 3% | 17% | 47% | 0% | 8,6 | 6,54 ± 2,19 | 0,59 | 1,00 | 1,06 | 9,57 | 29% |
| baseline | blind | 30 | 7% | 13% | 27% | 0% | 11,6 | 8,39 ± 2,19 | 1,47 | 2,00 | 0,87 | 9,69 | 34% |
| baseline | blind-mirror | 30 | 7% | 23% | 37% | 0% | 9,7 | 7,55 ± 1,95 | 1,46 | 2,00 | 1,02 | 9,83 | 25% |

Ce se vede:

- **Fără magazin (DNQ):** strategia folosită 0 din 360 de jocuri, copiile ei 0 din 1.500; strategia de bază 1 din 360, copiile ei 9 din 1.500.
- **Împotriva unor adversari diferiți de noi** (`organizers`, `organizers-parallel`, `announced`, `misbelief`): locul 1 în 63–77% din jocuri, primii 3 în 90–97%, primii 7 în 100%.
- **Parametri ascunși diferiți de cei crezuți** (`misbelief`): strategia de bază este în primii 3 în 27% din jocuri, cu cel mai slab joc la 0,11 din buget; cea folosită în 97%, cu cel mai slab joc la 1,44.
- **Harta fără geometrie** (`blind`): primii 3 în 70% din jocuri, față de 13%; portofoliu 1,40 față de 0,87.
- **Când alții joacă la fel ca noi** (rang mediu: `selfplay` 8,1, `mirror` 9,9, `scarce-mirror` 6,6, `blind-mirror` 5,5): botul ajunge spre mijlocul clasamentului, cum e de așteptat; o strategie nu își poate bate propriile copii. Aici contează DNQ și cel mai slab joc.
- **Penurie de magazine** (`scarce`, `scarce-parallel`, `scarce-mirror`): 45–57% din buget se duc pe magazine, de regulă pe unul singur (1,00–1,23 magazine în medie).
- **Cel mai slab joc al strategiei folosite:** 0,44 din buget, în familia `randomized`. În `randomized` apar și jocuri de 10 tick-uri, în care limita de durată a contractelor este 1 și nimeni nu poate vinde nimic: acolo rezultatul este bugetul minus ce s-a plătit pe magazine.

### Serii de trei runde, clasate ca în concurs

| contender | family | series | win | top 3 | finalist | with a DNQ | rank mean | worst rank |
|---|---|---|---|---|---|---|---|---|
| current | all | 120 × 3 | 46% | 67% | 83% | 0% | 3,5 | 21 |
| current | organizers | 10 × 3 | 80% | 90% | 100% | 0% | 1,4 | 4 |
| current | organizers-parallel | 10 × 3 | 90% | 100% | 100% | 0% | 1,1 | 2 |
| current | announced | 10 × 3 | 80% | 100% | 100% | 0% | 1,2 | 2 |
| current | misbelief | 10 × 3 | 80% | 90% | 100% | 0% | 1,6 | 5 |
| current | randomized | 10 × 3 | 60% | 80% | 100% | 0% | 1,9 | 5 |
| current | selfplay | 10 × 3 | 10% | 20% | 40% | 0% | 7,9 | 16 |
| current | mirror | 10 × 3 | 0% | 20% | 40% | 0% | 9,1 | 21 |
| current | scarce | 10 × 3 | 20% | 90% | 100% | 0% | 2,4 | 5 |
| current | scarce-parallel | 10 × 3 | 50% | 70% | 100% | 0% | 2,2 | 4 |
| current | scarce-mirror | 10 × 3 | 0% | 10% | 60% | 0% | 6,7 | 13 |
| current | blind | 10 × 3 | 50% | 90% | 100% | 0% | 2,0 | 6 |
| current | blind-mirror | 10 × 3 | 30% | 40% | 60% | 0% | 5,0 | 10 |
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

Pe toate familiile la un loc, strategia folosită câștigă 46% din serii și este în primii 7 în 83%; cea de bază, 12% și 65%. Seriile în afara primilor 7 sunt în familiile cu „clone”, unde locul botului nostru este, în medie, cel al unui bot oarecare dintre cele identice.

### Comparația pereche

În aceleași 360 de jocuri, strategia de bază a ieșit mai slab decât cea folosită în 280 și mai bine în 80; în medie cu 4,43 ± 1,00 bugete mai puțin și cu 3,0 locuri mai jos.

### După lungimea jocului (strategia folosită)

| ticks | games | win | top 3 | DNQ | rank mean | net worth / budget |
|---|---|---|---|---|---|---|
| 10 | 6 | 0% | 0% | 0% | 10,7 | 0,63 ± 0,13 |
| 25 | 3 | 33% | 33% | 0% | 5,7 | 1,59 ± 1,68 |
| 50 | 131 | 28% | 56% | 0% | 4,7 | 2,85 ± 0,15 |
| 100 | 4 | 75% | 75% | 0% | 4,2 | 19,65 ± 21,62 |
| 150 | 46 | 59% | 93% | 0% | 2,0 | 11,19 ± 1,24 |
| 200 | 5 | 60% | 100% | 0% | 1,4 | 39,90 ± 30,55 |
| 300 | 120 | 26% | 49% | 0% | 5,1 | 17,55 ± 1,29 |
| 400 | 5 | 20% | 80% | 0% | 2,6 | 35,42 ± 20,50 |
| 600 | 36 | 64% | 86% | 0% | 1,9 | 42,73 ± 3,71 |
| 800 | 4 | 0% | 25% | 0% | 4,5 | 43,65 ± 52,55 |

Lungimile de 50 și 300 de tick-uri apar în toate familiile, inclusiv în cele cu „clone” și cu penurie, de aceea au rang mediu mai slab decât cele de 150 și 600, care apar doar în familiile cu adversari diferiți. Celelalte lungimi vin doar din `randomized` și au puține jocuri.

### Adversarii (în jocurile strategiei folosite)

| agent | games | win | top 3 | DNQ | rank mean | net worth / budget | portfolio | profit / customer-tick | paid | rejected | errors | ms / decision |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| current | 360 | 35% | 61% | 0% | 4,2 | 14,37 | 1,57 | 11,31 | 39% | 0 | 0 | 2,56 |
| lookahead_optimizer | 243 | 7% | 29% | 0% | 6,9 | 11,60 | 1,29 | 10,11 | 66% | 0 | 0 | 0,57 |
| monte_carlo_planner | 258 | 6% | 25% | 0% | 7,3 | 11,12 | 1,20 | 11,11 | 59% | 0 | 0 | 0,89 |
| zone_average_follower | 261 | 4% | 26% | 0% | 7,4 | 11,14 | 1,23 | 10,35 | 54% | 0 | 0 | 0,14 |
| bayesian_estimator | 258 | 5% | 21% | 0% | 8,0 | 10,51 | 1,17 | 10,51 | 61% | 0 | 0 | 0,31 |
| leader_hunter | 249 | 4% | 17% | 0% | 8,2 | 10,18 | 1,28 | 9,07 | 57% | 0 | 0 | 0,15 |
| market_controller | 240 | 8% | 19% | 0% | 8,7 | 10,42 | 1,29 | 9,57 | 67% | 0 | 0 | 0,15 |
| clone | 1500 | 7% | 20% | 0% | 9,1 | 7,28 | 1,08 | 10,28 | 29% | 0 | 0 | 2,58 |
| contrarian | 255 | 2% | 11% | 0% | 10,1 | 8,11 | 1,34 | 6,99 | 48% | 0 | 0 | 0,14 |
| efficiency_maximizer | 273 | 2% | 9% | 7% | 10,2 | 7,19 | 0,77 | 10,38 | 21% | 0 | 0 | 0,12 |
| opportunist | 270 | 0% | 6% | 1% | 10,3 | 7,48 | 0,87 | 10,43 | 26% | 0 | 0 | 0,09 |
| incremental_bidder | 258 | 7% | 16% | 5% | 10,7 | 7,88 | 1,01 | 9,30 | 54% | 0 | 0 | 0,10 |
| phase_switcher | 249 | 1% | 7% | 5% | 10,9 | 7,30 | 0,80 | 10,30 | 25% | 0 | 0 | 0,14 |
| margin_maximizer | 261 | 0% | 6% | 6% | 11,6 | 6,51 | 0,76 | 9,55 | 26% | 0 | 0 | 0,14 |
| early_dominator | 243 | 1% | 7% | 18% | 12,3 | 7,54 | 0,73 | 10,37 | 46% | 0 | 0 | 0,09 |
| rating_builder | 270 | 2% | 6% | 2% | 12,8 | 6,55 | 0,81 | 9,13 | 39% | 0 | 0 | 0,14 |
| risk_manager | 264 | 1% | 5% | 13% | 12,9 | 4,59 | 0,72 | 7,94 | 6% | 0 | 0 | 0,16 |
| jump_bidder | 270 | 1% | 5% | 2% | 13,2 | 5,90 | 0,80 | 8,81 | 59% | 0 | 0 | 0,08 |
| late_patient | 231 | 0% | 3% | 0% | 14,0 | 4,83 | 1,00 | 5,60 | 29% | 0 | 0 | 0,14 |
| sell_through_greedy | 264 | 1% | 2% | 15% | 15,2 | 4,60 | 0,70 | 6,14 | 10% | 0 | 0 | 0,03 |
| conservative | 255 | 0% | 2% | 10% | 16,0 | 2,88 | 0,77 | 4,28 | 5% | 0 | 0 | 0,11 |
| stochastic | 252 | 0% | 1% | 0% | 15,9 | 5,08 | 0,95 | 5,05 | 52% | 0 | 0 | 0,10 |
| reference_fixed | 240 | 0% | 0% | 1% | 19,1 | 1,17 | 0,95 | -0,10 | 49% | 0 | 0 | 0,02 |
| reference_naive | 252 | 0% | 0% | 81% | 20,4 | 0,94 | 0,11 | 0,11 | 7% | 2272 | 0 | 0,00 |

Boți cu excepții: niciunul. Boți cu acțiuni respinse de reguli: `reference_naive` (`reference_naive` reproduce intenționat defectele botului de referință).

### Metrici operaționale ale strategiei folosite

- Acțiuni respinse de reguli: 0; excepții ale strategiei: 0; oferte refuzate la licitație (de regulă ajunse după o ofertă mai mare din aceeași clipă): 1.932.
- Timpul unei decizii, pe 77.785 de decizii: medie 2,56 ms, p50 2,23, p95 5,73, p99 7,61, maxim 41,0 ms, măsurat cu 12 procese în paralel pe aceeași mașină. Fereastra de decizie pe serverul real este de 1.200 ms la tick-uri de 2 s.
- Latența cererilor, termenele ratate și reconectările nu există în simulator. Ele sunt măsurate în meciurile de pe serverul local ([EXPERIMENTS.md](EXPERIMENTS.md)): E8 și E14 (rețea locală: 0 termene ratate, 0 acțiuni respinse), E15 (tick-uri de 500 ms), E17 (latență de 150–400 ms și conexiuni tăiate: 0–3 termene ratate, o scriere incertă, neretrimisă).

## B2 — Fiecare adăugire, oprită pe rând

Fiecare variantă diferă de strategia folosită printr-un singur lucru și joacă aceleași jocuri. Rezultate: `experiments/results/B2_leave_one_out.json`; rulat 2026-12-04 15:35, commit `c8f792a` (cu modificări necomise în arborele de lucru), seed 1, 24 de jocuri per familie, 5 familii, 22 de tipuri de adversari, 12 procese, 432 s; 1320 de jocuri jucate, 0 eșuate. Familii: `organizers`, `blind`, `organizers-parallel`, `misbelief`, `scarce-mirror`.

| Variantă | Avere netă față de strategia folosită | Jocuri mai bune / mai rele | Rang | Familia unde contează | Acolo, strategia folosită | Acolo, varianta |
|---|---|---|---|---|---|---|
| fără învățarea cererii | −1,03 ± 0,72 | 52 / 68 | +1,10 | `misbelief` | 15,39 / 1,5 / 100% / 0% | 9,79 / 7,3 / 58% / 0% |
| fără estimarea vecinilor nevăzuți | −1,70 ± 0,94 | 0 / 24 | +1,73 | `blind` | 18,56 / 2,9 / 92% / 0% | 10,08 / 11,5 / 21% / 0% |
| prag de calitate 0,6, fără raportul de locuri | −2,37 ± 0,87 | 17 / 64 | +0,80 | `organizers` | 24,48 / 1,5 / 100% / 0% | 20,51 / 3,4 / 92% / 0% |
| fără prețurile învățate din ultima clipă | −1,08 ± 0,93 | 73 / 45 | +0,50 | `organizers` | 24,48 / 1,5 / 100% / 0% | 22,75 / 2,0 / 96% / 0% |
| fără preț pentru rating | −0,81 ± 0,41 | 38 / 80 | +0,31 | `organizers` | 24,48 / 1,5 / 100% / 0% | 23,74 / 1,8 / 100% / 0% |
| fără rularea contractelor | −0,64 ± 0,49 | 20 / 100 | +0,35 | `organizers` | 24,48 / 1,5 / 100% / 0% | 23,89 / 1,9 / 100% / 0% |
| fără lungimea contractului după numerar | −0,57 ± 0,47 | 43 / 52 | +0,18 | `organizers` | 24,48 / 1,5 / 100% / 0% | 23,63 / 1,8 / 100% / 0% |
| fără selecția la runde paralele | +0,03 ± 0,42 | 8 / 9 | −0,05 | `organizers-parallel` | 23,85 / 1,6 / 100% / 0% | 24,03 / 1,3 / 100% / 0% |
| fără plafonul rezervei de lucru | −0,03 ± 0,09 | 5 / 3 | +0,02 | `scarce-mirror` | 7,92 / 6,2 / 67% / 0% | 7,76 / 6,2 / 62% / 0% |
| cu escaladarea pentru primul magazin (oprită implicit) | −0,33 ± 0,24 | 7 / 17 | +0,57 | `scarce-mirror` | 7,92 / 6,2 / 67% / 0% | 6,29 / 9,0 / 50% / 0% |

Ultimele două coloane sunt: avere netă / rang mediu / primii 7 / DNQ. O diferență negativă în coloana a doua înseamnă că varianta este mai slabă, deci adăugirea ajută; rangul pozitiv înseamnă locuri pierdute.

Citire:

- Un interval care nu atinge zero înseamnă un efect măsurat; unul care îl cuprinde înseamnă că, pe aceste jocuri, efectul nu se distinge de zgomot. Adăugirile de acest fel rămân pornite doar dacă au un motiv independent (de exemplu o cale verificată pe serverul real) și sunt numite ca atare în [STRATEGY.md](STRATEGY.md).
- Unele adăugiri acționează într-o singură familie, iar în celelalte varianta joacă identic cu strategia folosită: învățarea cererii contează în `misbelief`, estimarea vecinilor nevăzuți în `blind`, selecția la runde paralele în `organizers-parallel`. De aceea numărul de jocuri „mai bune / mai rele” este mic la ele.
- Calibrarea parametrilor de licitație și încercările respinse sunt în [EXPERIMENTS.md](EXPERIMENTS.md), E19 și E20.
