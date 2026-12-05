# Simulatorul local

Simulatorul joacă partide complete în proces, fără rețea: licitația, tick-urile, clasamentul. Aceeași logică de decizie (`Agent`) rulează neschimbată aici și pe serverul real; diferă doar cine construiește observația și cine execută acțiunile ([ARCHITECTURE.md](ARCHITECTURE.md), secțiunea 6).

Scopul lui este să compare strategii pe aceleași jocuri, repede și reproductibil. Nu înlocuiește serverul organizatorilor: orice concluzie care contează se verifică și pe serverul local real ([EXPERIMENTS.md](EXPERIMENTS.md), E8, E10, E14).

## 1. Componente

| Modul | Rol | Sursa regulilor |
|---|---|---|
| `rules/engine.py` | Un tick: livrări, cozi la furnizori, expirări, cumpărături, ratinguri, scor. | Portat din `SimulationEngine.java` și serviciile aferente; reproduce exact un joc de 40 de tick-uri înregistrat pe server (testul „golden”, E2). |
| `sim/auction.py` | Licitația pe un ceas virtual, în felii de un interval de polling. | `AuctionService`, `SimulationEngine.auctionTick`; comportamente verificate pe server în E2 și E3. |
| `sim/mapgen.py` | Hărți cu forma celor ale organizatorilor (setările se citesc la rulare din `game-server/.../generation.json`) și hărți deliberat diferite. | Reconstrucție din setările generatorului și din harta Default; **nu** avem generatorul. |
| `sim/game.py` | Un joc complet și foaia de rezultate în ordinea de concurs (echipele fără magazin, DNQ, la coadă). | `GameService.getCompetitionClassification`. |
| `sim/adapter.py` | Observația: doar ce ar vedea echipa prin API. Prețurile, stocurile și contractele rivalilor lipsesc. | [API_ANALYSIS.md](API_ANALYSIS.md). |
| `sim/scenarios.py`, `config/scenarios.toml` | Familii de scenarii, ca date. | — |
| `sim/tournament.py` | Turnee: jocuri identice pentru toți concurenții, serii, procese paralele, metrici. | — |
| `sim/opponents/` | 22 de adversari de dezvoltare, în trei grupe, și 8 de evaluare, într-a patra (`holdout`). | Secțiunea 5. |

## 2. Ce este fidel și ce este simplificat

**Fidel (verificat):** ordinea operațiilor într-un tick, rotunjirile (`Math.round` din Java), împărțirea stocului pe zone, formulele de cerere și de rating, contractele (plată în avans, activare, livrări, expirare, rambursare, penalizare), limitele de contracte per echipă, scorul.

**Licitația, modelată:**

- O rundă este tăiată în felii de un interval de polling. În fiecare felie boții văd starea publicată la sfârșitul feliei precedente; ofertele din aceeași felie sunt procesate în ordine aleatoare (pe server decide latența).
- Ofertele din ultima felie nu mai sunt publicate înainte de închidere, deci nu mai pot fi contracarate. Este exact proprietatea pe care se bazează oferta noastră „din ultima clipă”.
- Fiecare încercare, acceptată sau nu, pornește cooldown-ul echipei.
- `ZONE_PARALLEL`: nimic nu se rezervă; rundele se închid în ordinea descrescătoare a ofertei maxime, cu trecere la următorul ofertant care mai poate plăti și mai are loc.

**Simplificări, de avut în vedere când citim rezultatele:**

| Simplificare | Efect posibil |
|---|---|
| Oferta din ultima felie ajunge întotdeauna la timp. | Pe server, o ofertă trimisă prea târziu este refuzată. Botul real își ia marja din latența măsurată (E8: acceptate în 7–14 ms local); cu latență mare riscul există și nu este în simulator. |
| Un bot este întrebat cel mult o dată pe felie și numai când s-a schimbat ceva. | Boții care ar licita de mai multe ori pe secundă sunt ușor dezavantajați. |
| Toți boții decid pe aceeași stare, apoi acțiunile se aplică în ordine aleatoare. | Pe server ordinea o dă viteza fiecărui bot; contează la furnizorii disputați (prioritatea la egalitate de preț o dă ordinea sosirii). |
| Fără latență, erori de rețea, limite de trafic. | Acestea se testează separat: teste unitare pe client și pe ciclul de viață, meciuri pe serverul local. |
| Implicit, boții văd de la început ce magazine deservesc fiecare zonă. | Corect pentru serverul actual: de la modificarea organizatorilor din 4 decembrie, `GET /game/state` listează magazinele fiecărei zone pe orice hartă (E28). Familiile `blind` modelează un server care nu le publică (cum era harta Default până atunci, E18). |
| Hărțile sunt o reconstrucție. | Dacă hărțile de concurs au altă structură (O2), concluziile despre licitație se pot schimba. De aceea există familia `randomized`. |

## 3. Familii de scenarii

Definite în [`config/scenarios.toml`](../config/scenarios.toml); fiecare joc își trage condițiile din propriul seed. Lungimea reală a jocului nu este cunoscută (O1), deci fiecare familie acoperă mai multe lungimi.

| Familie | Ce verifică |
|---|---|
| `organizers` | Forma hărților organizatorilor și regulile implicite; 50, 150, 300 și 600 de tick-uri. |
| `organizers-parallel` | La fel, cu licitație `ZONE_PARALLEL`. |
| `announced` | Lungimea jocului anunțată înainte de licitație. |
| `misbelief` | Parametrii ascunși (cerere per client, elasticitate, rating, penalizare, fracția de durată) diferă cu până la ±40% de valorile implicite pe care le cred boții. |
| `randomized` | Totul variază: 3–30 de echipe, 0,8–4 magazine per echipă, zone mici sau mari, 1–12 furnizori, prețuri de la 0,3× la 20×, ofertă strânsă sau largă, parametri ascunși, setări de licitație, 10–800 de tick-uri. |
| `selfplay` | Jumătate din echipe joacă strategia noastră (efecte de turmă). |
| `mirror` | Toate echipele joacă strategia noastră. |
| `blind`, `blind-mirror` | Zonele unui magazin se află abia când intră la licitație (E18). Așa era harta Default a organizatorilor până la modificarea lor din 4 decembrie; acum modelează doar un server care nu publică `zones[].storeIds` (E28). |
| `scarce`, `scarce-parallel`, `scarce-mirror` | Tot atâtea magazine câte echipe, cu plafon 2: o parte din echipe rămân sigur fără magazin (DNQ). |

O familie nouă înseamnă o tabelă nouă în fișier; codul nu se modifică.

### Scenarii de evaluare, ținute separat

Familiile de mai sus sunt cele cu care strategia a fost construită și calibrată. Pentru a vedea dacă merge doar pe ele, există un al doilea fișier, [`config/holdout.toml`](../config/holdout.toml), folosit **doar** la evaluarea finală (B3 în [BENCHMARKS.md](BENCHMARKS.md)), cu `--scenarios holdout.toml`:

| Familie | Ce are diferit față de orice scenariu de dezvoltare |
|---|---|
| `eval-lengths` | Lungimi de joc nefolosite (75, 120, 240, 450), moduri de licitație amestecate, jumătate din hărți fără geometrie. |
| `eval-three-slots` | Trei magazine permise per echipă, exact câte magazine sunt. |
| `eval-crowded` | Mai puține magazine decât echipe (0,7 per echipă). |
| `eval-poor`, `eval-rich` | O cincime, respectiv de zece ori bugetul obișnuit, la aceleași prețuri. |
| `eval-tight-supply` | Trei furnizori care acoperă împreună jumătate din cerere. |
| `eval-dear-goods` | Marfă de opt ori mai scumpă, cu diferențe mari între furnizori. |
| `eval-small-field`, `eval-large-field` | 4–8 echipe, respectiv 35–50. |
| `eval-wrong-beliefs` | Parametri ascunși la până la ±70% de valorile documentate. |
| `eval-slow-bids` | Runde scurte și cooldown cât runda: o singură ofertă per rundă. |
| `eval-everything` | Totul departe de valorile implicite, deodată, plus trei echipe care joacă strategia noastră. |

Regula de folosire: se rulează o dată, după ce strategia este înghețată. Dacă strategia se schimbă din cauza a ceea ce arată, aceste scenarii devin scenarii de dezvoltare și trebuie construit alt set de evaluare.

**Stadiu (4 decembrie):** evaluarea a fost rulată o dată, la commit-ul `b44c2f7` (B3). A arătat patru defecte, strategia a fost schimbată din cauza lor (E24, E25), deci atât aceste familii, cât și adversarii de evaluare de mai jos sunt de acum date de dezvoltare. Nu există în acest moment un set pe care strategia curentă să nu-l fi văzut; B5 o verifică doar pe jocuri noi de același fel.

Experimentele care au nevoie de scenarii proprii le țin lângă ele, de exemplu `experiments/scenarios/scale.toml` (E22).

## 4. Turnee

```bash
uv run spicebot benchmark --family organizers --games 30
```

- **Scenarii și adversari.** `--scenarios fișier.toml` alege alt fișier de familii (un nume din `config/` sau o cale). `--opponents grupă` (repetabil) alege din ce grupe se trag adversarii; implicit, cele trei grupe de dezvoltare.
- **Concurenți.** Strategia configurată (`current`) și, opțional, variante: `--variant nume:cheie=valoare,...` schimbă chei ale strategiei active, iar `name=<strategie>` schimbă strategia. Toți concurenții joacă **exact aceleași jocuri**: aceeași hartă, aceiași adversari pe aceleași locuri, aceleași numere aleatoare. Diferențele sunt deci pereche, ceea ce elimină cea mai mare parte din zgomot.
- **Serii.** Jocurile sunt grupate câte `simulation.rounds_per_series` (3, ca rundele punctate) cu aceleași echipe. O serie este clasată ca în concurs: întâi echipele clasificate în toate rundele, apoi după scorul total.
- **Reproductibilitate.** Totul derivă dintr-un seed; rezultatul nu depinde de numărul de procese (testat). `--out fișier.json` salvează configurația completă, commit-ul, seed-ul, fiecare joc și tabelele.
- **Un joc care crapă** (defect în simulator) este raportat în tabel și dă cod de ieșire 1; nu oprește turneul și nu dispare.

**Metrici per concurent:** victorii, top 3, top 5, „finalist” (primii `simulation.finalists`, adică 7), rata DNQ, rang mediu și median, percentilă în clasament, avere netă raportată la bugetul inițial (medie, interval de 95%, cel mai slab, median și cel mai bun joc), magazine, marfă pierdută, acțiuni respinse, erori ale strategiei, timp de decizie (p50, p95, p99, maxim). Fișierul de rezultate mai conține timpul de procesor al tuturor proceselor și vârful de memorie al celui mai mare.

**Două măsuri de diagnostic** separă cele două jumătăți ale unui rezultat:

- *portofoliu*: clienții obținuți la licitație raportați la o împărțire egală a populației (1,0 = partea echitabilă);
- *profit per client și tick*: profitul din operare (fără plata magazinelor) împărțit la clienții de la începutul jocului și la numărul de tick-uri.

Un singur joc, cu foaia lui de rezultate:

```bash
uv run spicebot simulate --family organizers --ticks 300 --seed 7
```

## 5. Adversarii

30 de boți în două seturi ținute separat: 22 de dezvoltare și 8 de evaluare. Fiecare este o subclasă a `BaseOpponent`, cu aceleași informații și aceleași limite ca orice echipă reală (primesc aceeași `Observation`). Niciunul nu este slăbit intenționat; cei doi boți „de referință” reproduc botul organizatorilor, cu și fără defectele lui, pentru că este probabil ca unele echipe să pornească de la el.

### Adversarii de dezvoltare

Cu ei a fost construită și calibrată strategia; din ei se trage implicit câmpul oricărui turneu.

Lista cu descrierea fiecăruia se generează din cod:

```bash
uv run python -c "from spicebot.sim.opponents import all_opponents; [print(f'{n:24s} {c.description}') for n, c in all_opponents().items()]"
```

| Grupă | Boți | Ce îi deosebește |
|---|---|---|
| `bidders.py` (licitație) | `reference_naive`, `reference_fixed`, `jump_bidder`, `incremental_bidder`, `early_dominator`, `late_patient`, `opportunist` | Cum și când licitează: o singură ofertă mare, urcare în trepte, dominare timpurie, răbdare, vânătoare de chilipiruri în ultima clipă. |
| `traders.py` (preț și aprovizionare) | `conservative`, `margin_maximizer`, `rating_builder`, `sell_through_greedy`, `risk_manager`, `efficiency_maximizer`, `stochastic`, `phase_switcher` | Cum vând: marjă maximă pe tick, rating înaintea profitului, reguli fără model, gestiunea riscului, cost minim de contractare, comportament aleator, strategie pe faze. |
| `strategists.py` (modele și adaptare) | `bayesian_estimator`, `lookahead_optimizer`, `monte_carlo_planner`, `zone_average_follower`, `market_controller`, `contrarian`, `leader_hunter` | Estimare bayesiană a cererii, optimizare cu model exact pe câteva tick-uri, planificare Monte Carlo, urmărirea prețului mediu al zonei, control al furnizorilor ieftini, contrarian, bot construit împotriva liderului și a ofertelor din ultima clipă. |

Categoriile cerute în brief și boții care le acoperă: agresiv (`jump_bidder`, `early_dominator`), defensiv și conservator (`conservative`, `risk_manager`), profit imediat (`margin_maximizer`), termen lung (`rating_builder`, `phase_switcher`), dominare timpurie (`early_dominator`), acumulare târzie (`late_patient`), oportunist (`opportunist`), adaptiv (`bayesian_estimator`, `zone_average_follower`), probabilistic și stocastic (`stochastic`, `monte_carlo_planner`), optimizare matematică (`lookahead_optimizer`), greedy (`sell_through_greedy`), Monte Carlo (`monte_carlo_planner`), gestiunea riscului (`risk_manager`), eficiența resurselor (`efficiency_maximizer`), controlul pieței (`market_controller`), contrarian (`contrarian`), hibrid (`phase_switcher`), contra botului nostru (`leader_hunter`).

### Adversarii de evaluare

`sim/opponents/holdout.py`, grupa `holdout`. Au fost scriși separat, de un agent care nu a avut voie să citească strategia noastră, documentele despre ea sau rezultatele experimentelor, cu cerința explicită de a nu fi slabi și de a nu fi reglați împotriva botului nostru. Intră într-un turneu doar cu `--opponents holdout`. Au fost folosiți întâi la evaluarea B3, apoi, după ce aceasta a scos la iveală defecte, la repararea lor (E25).

| Bot | Ideea |
|---|---|
| `kelly_bidder` | Mizează pe un magazin suma care maximizează șansa de câștig × creșterea logaritmică a banilor, peste mai multe lungimi posibile ale jocului; citește „prețul pieței” per client din rundele închise. |
| `minimax_regret` | Licitează la jumătatea distanței dintre prețul vizibil și valoarea lui; alege prețul și stocul care minimizează regretul în cel mai rău caz, peste parametrii de cerere pe care vânzările lui nu i-au exclus. |
| `pid_controller` | Două bucle de reglaj: ritmul ofertelor după cât a rămas în urmă față de planul de achiziție, prețul după un regulator PID care ține stocul la o țintă. |
| `bandit_pricer` | Thompson sampling peste o grilă de prețuri, recompensat cu profitul realizat și cu schimbarea de rating. |
| `zone_diversifier` | Evaluează un magazin după clienții pe care îi adaugă portofoliului (fără al doilea magazin în aceeași zonă) și împarte fiecare comandă pe mai mulți furnizori. |
| `supply_ladder` | Blochează furnizorii ieftini cu o primă și cu contracte de lungimi eșalonate, apoi alege prețul care vinde exact ce are contractat. |
| `tit_for_tat` | Ține prețul de profit maxim până când rivalii din zonă coboară sub el; atunci coboară puțin sub ei o vreme, apoi urcă la loc. |
| `scoreboard_gambler` | Își dimensionează ofertele după banii pe care îi mai au rivalii cu locuri libere; riscă mai mult cu cât e mai jos în clasament. |

Ce trebuie știut despre ei, din raportul autorului lor:

- Cei opt au o bază comună (aceeași regulă de evaluare a unui magazin, aceeași protecție a raftului, aceeași regulă „trebuie să câștig”), deci sunt mai puțin independenți între ei decât opt echipe reale.
- Cheltuiesc mult și uniform la licitație: 54–82% din buget, față de 5–67% la adversarii de dezvoltare. Când magazinele nu ajung pentru toți, plătesc până la 95% din buget.
- În turneul scurt cu care autorul le-a verificat legalitatea (30 de jocuri, alături de adversarii de dezvoltare), șapte din opt s-au clasat peste toți cei 22 de adversari de dezvoltare.
- `scoreboard_gambler` se bazează pe soldurile celorlalte echipe din clasament în timpul licitației; simulatorul le publică, iar pe serverul real nu am verificat că apar în acel moment.

## 6. Limite cunoscute

- Adversarii sunt scriși de noi, inclusiv cei de evaluare: aceștia din urmă nu au fost văzuți la dezvoltare, dar vin din același fel de autor. Echipele reale pot face lucruri la care nu ne-am gândit; de aceea contează familiile `mirror` și `selfplay` (ce se întâmplă dacă alții joacă exact ca noi) mai mult decât rata de victorii împotriva boților.
- Un clasament bun în simulator nu este o predicție pentru concurs. Este o măsură relativă între variante ale strategiei noastre, pe aceleași jocuri.
- Botul real (cu HTTP și SSE) joacă acum contra acestor adversari pe serverul organizatorilor, prin arenă: fiecare adversar rulează ca proces separat, prin același runtime ([arena/README.md](../arena/README.md)). Campaniile verificate (`arena/lab.py`) reconstituie fiecare joc din jurnalul serverului și îl rejoacă prin `rules/engine.py`: în campania `concurs-a`, 34 de jocuri din 34 (23.700 de tick-uri, 8 și 20 de echipe, până la 1.800 de tick-uri) au dat exact cifrele serverului ([EXPERIMENTS.md](EXPERIMENTS.md), E30). Tick-ul simulatorului este deci verificat pe meciuri întregi; licitația lui rămâne un model.
- Familiile de dezvoltare se opresc la 600 de tick-uri (800 în `randomized`), iar exemplul de joc din README-ul organizatorilor are 1.800. Familiile `long` din `experiments/scenarios/long.toml` acoperă această lungime (E32).
