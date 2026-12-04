# Jurnalul experimentelor

Doar experimente rulate efectiv. Scripturile sunt în [`../experiments/phase1/`](../experiments/phase1/), iar ieșirile brute în [`../experiments/phase1/results/`](../experiments/phase1/results/).

## Mediu

| | |
|---|---|
| Data | 4 decembrie 2026 |
| Server | `game-server` din repository, commit upstream `b5efca4`, profil `local` (H2 în memorie), `http://127.0.0.1:8080` |
| Java / Maven | OpenJDK 27.0.1 (Homebrew) / Maven 3.10.0 — proiectul țintește Java 25 și rulează corect pe 27 |
| Hartă | Default (8 zone, 24 de magazine, 7 furnizori), dacă nu se spune altfel |
| Echipe | cele 8 echipe demo din README, controlate integral de scripturi |
| Mașină | MacBook, Apple M4 Pro, client și server pe aceeași mașină |

Limitări comune: latențele sunt locale (sub 20 ms) și nu spun nimic despre producție; nu există adversari reali; baza de date este H2, nu cea de producție.

## E1 — Citiri și erori în LOBBY

- **Ipoteză:** formele răspunsurilor și codurile de eroare corespund documentației.
- **Metodă:** cereri `curl` către toate endpoint-urile de citire și către cele de scriere în faza greșită.
- **Rezultat:** `401` fără cheie; `400` cu cheia în URL; `404` la magazin din afara hărții; `403` la `/admin/supplier-links`; `409 WRONG_PHASE` la ofertă, contract și preț în LOBBY. `/game/map` întoarce `{"mapId":1,"data":null}` pe harta Default. `/game/state` nu conține apartenența magazinelor la zone. Soldul este 0 până la pornirea licitației.
- **Concluzie:** documentația e corectă; apartenența la zone nu e disponibilă înainte de licitație pe harta Default.

## E2 — Joc scriptat complet, comparat tick cu tick cu modelul de referință

- **Ipoteză:** citirea noastră a regulilor din cod reproduce exact serverul.
- **Configurație:** 40 de tick-uri × 1.000 ms, runde de licitație de 3 s, 8 echipe, restul implicit. Comandă: `python3 scenario_main.py 40 1000 3`.
- **Metodă:** scriptul conduce toate echipele după un plan fix (9 magazine atribuite, un magazin de test, o echipă care licitează fără să câștige, una doar identificată, una absentă). Aceleași acțiuni sunt aplicate în `engine_ref.py`, o portare a `SimulationEngine`, `ContractService`, `ContractRefundCalculator` și `ScoringService`. După fiecare tick se compară ratingul fiecărui magazin, stocul, soldul, venitul și scorul fiecărei echipe.
- **Rezultat:** **0 tick-uri cu diferențe din 40** (rating la toleranță 1e-9; restul exact). Scorurile finale ale modelului coincid cu clasamentul serverului pentru toate cele 8 echipe.
- **Verificări punctuale:**
  - Licitație: `429 BID_RATE_LIMITED` (cu `retryAfterMs`), `BID_TOO_LOW`, `ALREADY_LEADING`, `INSUFFICIENT_FUNDS`, `BID_OUT_OF_RANGE`, `NO_OPEN_ROUND`, `STORE_LIMIT_REACHED`, `ROUND_EXPIRED` la 30 ms după termen; încercările respinse și cele malformate consumă cooldown-ul; o ofertă trimisă cu 23 ms înainte de termen a fost acceptată.
  - Tick 1: magazinul cu preț 1.000.000 a rămas la rating 3,0; celelalte nouă au coborât la 2,96.
  - Contracte: durata 1 a expirat fără livrare; furnizorul de 18 (capacitate 593) a activat 400 la preț 19 și 150 la preț 18, iar comanda de 200 a rămas QUEUED.
  - Rambursări: 11.520 (QUEUED, 200 × 18 × 4), 1.824 și 10.560 (ACTIVE, două tick-uri scurse) — identice cu formula.
  - Proba de durată: „Contract duration must not exceed the limit of 4 ticks”.
  - Final: evenimentul tick-ului 40 are faza `FINISHED`; contractele vii contează la valoarea de anulare; clasificări `DNQ`, `DNQ`, `DNS` pentru cele trei echipe fără magazin.
  - Sincronizare: PLAYING observat la 261 ms după ultimul termen de licitație; primul tick la 772 ms; intervale de tick de 991–1.008 ms.
  - O conexiune HTTP inactivă circa 78 s a fost închisă de server.
- **Limitări:** un singur joc, un singur set de parametri, fără latență de rețea. Nu acoperă ratinguri la limite (0,5 / 5,0) și nici jocuri lungi.
- **Ieșire brută:** `results/E2_scripted_game.out`.

## E3 — Hartă încărcată cu geometrie, licitație ZONE_PARALLEL, limite SSE

- **Ipoteze:** (a) `/game/map` expune zonele fiecărui magazin când harta are geometrie; (b) în licitația paralelă ofertele nu rezervă bani, iar închiderea merge descrescător cu trecere la următorul ofertant; (c) un al doilea stream îl înlocuiește pe primul și există o limită de reconectări.
- **Configurație:** harta Default reîncărcată ca arhivă ZIP împreună cu fișierele de geometrie din `player-console/assets`; `auctionStrategy: ZONE_PARALLEL`, runde de 4 s. Comandă: `python3 scenario_extra.py parallel`.
- **Rezultat:**
  - (a) `data.stores[]` conține `zones` pentru toate cele 24 de magazine; numele primesc sufixul „ 2” la încărcare.
  - (b) Primul lot a avut 4 runde cu același termen. Echipa cu două oferte de 60.000 a câștigat una; pentru a doua nu a mai avut bani, iar magazinul a mers la oferta de 1.000 a altei echipe, cu `winOutcome: FALLBACK` și `currentLeader` rămas pe echipa cu 60.000. O echipă a licitat tot soldul (100.000) și a rămas cu 0.
  - (c) Primul stream s-a închis la deschiderea celui de-al doilea. După 12 deschideri într-un minut, următoarea a primit `500` fără corp cu `Accept: text/event-stream` și `429` cu `Accept: */*` sau `text/event-stream, application/json`; headerele `Retry-After: 1` și `X-Limit-Budget: stream_reconnects` au fost prezente în ambele cazuri.
- **Limitări:** scriptul a detectat greșit granițele loturilor, așa că toate ofertele au căzut în primul lot; concluziile de la (b) rămân valabile pentru acel lot. Loturile următoare nu au fost testate.
- **Ieșire brută:** `results/E3_map_parallel_sse.out`.

## E4 — Patru boți de referință nemodificați

- **Ipoteză:** botul de referință, cu opțiunile implicite, este un adversar slab.
- **Configurație:** 4 instanțe `playbot` (compilate cu Go 1.25.5), 50 de tick-uri × 500 ms, runde de 2 s. Comandă: `python3 scenario_extra.py playbots`.
- **Rezultat:** fiecare bot a câștigat exact un magazin, pentru 1 credit. Toate contractele au fost respinse cu `400` (durata implicită 20 depășește limita de 5). Venit total 0; scor final 99.999 pentru toți.
- **Explicație din cod:** botul își citește soldul la pornire, în LOBBY, când este 0, deci „30% din sold” devine 0 și licitează oferta maximă + 1. După prima ofertă acceptată nu mai licitează niciodată (`pendingBids` nu se resetează).
- **Limitări:** în jocuri de cel puțin 200 de tick-uri contractele botului ar fi acceptate (10 unități pe tick, un singur magazin, preț +20% peste furnizor); cazul nu a fost rulat.
- **Ieșire brută:** `results/E4_reference_bots.out`.

## E5 — Studiu numeric al economiei

- **Ipoteză:** prețul optim depinde puternic de durata jocului și de concurența pe zonă.
- **Metodă:** `econ.py` aplică formulele validate în E2 pentru o singură zonă, cu prețuri fixe pe tot jocul și stoc nelimitat la cost 20,4. Nu rulează serverul.
- **Rezultat:** preț miop optim 43 (rezervă 65,6); monopol pe o zonă de 335: 3.910 pe tick; în duopol cu rival la 43, prețul nostru optim scade de la 41 (50 de tick-uri) la 36 (300) și 33 (600); prețul de echilibru simetric coboară de la 41–42 (50 de tick-uri) la 32 (2 magazine, 1.800 de tick-uri) și 25 (4 magazine, 1.800 de tick-uri); împotriva unui rival care primește doar 10 unități pe tick, optimul rămâne 42–43, iar rivalul ajunge la rating 0,5 în 300 de tick-uri.
- **Limitări:** prețuri statice, o singură zonă, fără constrângeri de raft, de numerar sau de capacitate la furnizori, rivali care nu reacționează în tabelul 2. Indică direcții, nu valori de folosit direct.
- **Ieșire brută:** `results/E5_econ.out`.

## E6 — Clientul nostru, cap-coadă pe serverul real

- **Ipoteză:** `ApiClient` și `EventStream` (Faza 2) respectă contractul real al serverului pe tot parcursul unui joc.
- **Configurație:** hartă minusculă încărcată prin API-ul de administrare (3 magazine, 2 zone, 2 furnizori), două echipe create pe loc, 20 de tick-uri × 500 ms, runde de licitație de 2 s. Comandă: `make test-integration` (`tests/integration/test_live_api.py`).
- **Rezultat:** testul trece (un joc, circa 17 s). Verificat prin clientul nostru: identificare, instantaneul SSE din LOBBY, raportul `smoke` (0,75 magazine pe loc de echipă, fără geometrie), ofertă acceptată, cooldown raportat cu `retryAfterMs` sub 500 ms și bugetul `auction_bid`, `ALREADY_LEADING`, `INSUFFICIENT_FUNDS`, preț setat în AUCTION, proba de durată („limit of 2 ticks” la 20 de tick-uri), respingerea prețului sub listă, două contracte semnate și soldul scăzut exact cu costul lor, id-urile primite prin evenimentul `contracts`, anulare și a doua anulare respinsă cu 409, evenimentul final cu faza `FINISHED` la tick-ul 20, clasificarea `DNS` a echipei absente, `WRONG_PHASE` după final.
- **Constatare nouă:** după `FINISHED`, `/game/state` întoarce `gameName: null` și setările de licitație implicite ale serverului, nu pe cele ale jocului încheiat. Setările trebuie citite în LOBBY sau în timpul jocului.
- **Limitări:** un singur joc, latență locală, o singură echipă activă.

## E7 — Strategia de bază împotriva propriilor copii, în motorul intern

- **Ipoteză:** strategia de bază face doar acțiuni legale, nu rămâne fără stoc și nu risipește marfă; gărzile împotriva aglomerării la furnizorii ieftini aduc profit măsurabil.
- **Configurație:** harta Default (din urma înregistrată de pe server), fiecare echipă primește două magazine la întâmplare (licitația nu e simulată încă), parametri impliciți, sold 100.000. Comandă: `uv run python experiments/mirror_baseline.py --ticks T --teams N --seed S`.
- **Rezultate** (profit = scor final − 100.000; fișier: `experiments/results/E7_mirror_baseline.txt`):

| Tick-uri | Echipe | Seed | Profit mediu | Profit min – max | Acțiuni respinse | Unități risipite | Magazin-tick-uri sub ținta de onorare |
|---|---|---|---|---|---|---|---|
| 50 | 8 | 1 | 138.039 | 88.668 – 229.148 | 0 | 7 | 0 |
| 50 | 8 | 2 | 138.178 | 80.392 – 232.270 | 0 | 0 | 0 |
| 50 | 8 | 3 | 130.131 | 84.573 – 197.320 | 0 | 0 | 0 |
| 50 | 12 | 4 | 92.380 | 69.873 – 146.162 | 0 | 0 | 0 |
| 50 | 4 | 5 | 207.172 | 127.472 – 357.527 | 0 | 358 | 0 |
| 300 | 8 | 1 | 1.094.714 | 669.307 – 1.858.742 | 0 | 713 | 0 |
| 1.800 | 8 | 1 | 6.721.466 | 4.473.242 – 10.827.025 | 0 | 4.616 | 47 |

- **Comparație A/B pe aceleași seed-uri** (50 de tick-uri, 8 echipe), cu gărzile de aglomerare oprite (`fair_share_factor=1000`, `queue_premium=0`): profit mediu 95.284 (seed 1) și 93.039 (seed 2), față de 138.039 și 138.178 cu ele pornite; 9 și 12 magazin-tick-uri sub ținta de onorare față de 0.
- **Concluzii:**
  1. Când toți comandă simultan la furnizorul cel mai ieftin, contractele care nu încap rămân în coadă cu banii blocați, iar vânzările încep cu câteva tick-uri mai târziu. Limitarea la cota proporțională din fiecare furnizor și o primă de 1 credit păstrează toate comenzile active din primul tick.
  2. Diferența mare dintre cel mai bun și cel mai slab rezultat vine doar din magazinele primite: alegerea magazinelor la licitație cântărește cât toată strategia de preț.
  3. Risipa rămâne sub 0,2% din unitățile vândute.
- **Limitări:** adversarii sunt copii ale aceleiași strategii; licitația lipsește; un singur seed la 300 și 1.800 de tick-uri. Nu spune nimic despre adversari diferiți.

## E8 — Botul complet pe serverul real, împotriva boților de referință

- **Ipoteză:** botul joacă singur un meci complet, de la lobby la scorul final, fără erori operaționale.
- **Configurație:** serverul local, harta Default, 4 echipe create pe loc: botul nostru pornit prin `spicebot run --once` ca proces separat și 3 boți de referință (`playbot`, cu `--contract-dur 5` ca să poată contracta într-un joc de 50 de tick-uri); 50 de tick-uri × 500 ms, runde de 2 s. Comandă: `uv run python experiments/local_match.py --rivals 3 --ticks 50 --tick-ms 500 --round-s 2 --playbot-contract-dur 5 --playbot <cale>`.
- **Rezultate** (fișiere: `experiments/results/E8_local_match_50ticks_run1.json`, `..._run2.json`):

| Rulare | Scorul nostru | Magazine | Scoruri boți de referință | Oferte acceptate | Acțiuni trimise / respinse | Termene ratate | Decizie maximă |
|---|---|---|---|---|---|---|---|
| 1 | 344.234 | 2 (598 și 351 credite) | 100.000 (fără magazin), 98.749, 98.659 | 2 din 2 | 79 / 0 | 0 | 0,44 ms |
| 2 | 448.000 | 2 (598 și 352 credite) | 100.000, 100.000 (fără magazin), 98.585 | 2 din 2 | 57 / 0 | 0 | 0,42 ms |

- **Observații din jurnal:** ceasul a fost aliniat la ±12–28 ms din 30 de cereri; ambele oferte au fost trimise în ultima fereastră și acceptate în 12–14 ms; limita de durată (5) a fost citită din refuzul serverului, de unde „cel puțin 50 de tick-uri”; primele contracte au fost semnate înainte de primul tick și au livrat la tick-ul 2.
- **Limitări:** latență locală; adversari foarte slabi (unii rămân fără magazin din cauza propriului lor defect de licitație); două rulări. Diferența dintre rulări vine din ce magazine au apărut primele la licitație.

## E9 — Defect găsit de testul de integrare: licitație cu tot bugetul

- **Context:** `tests/integration/test_live_bot.py` (hartă de 3 magazine, 2 echipe, 30 de tick-uri) a eșuat la prima rulare: botul a terminat pe locul 2 din 2, cu 26.218.
- **Cauză** (din jurnalul rulării): două probleme independente. (1) În prima rundă soldul era încă 0 în oglinda locală, pentru că serverul atribuie soldul abia la pornirea licitației, deci botul nu a licitat. (2) În runda următoare regula „nu rămâne fără magazin” a oferit tot bugetul disponibil, 96.000, deși nimeni altcineva nu licita.
- **Corecții:** soldul se recitește la primul eveniment de licitație și imediat înaintea fiecărei oferte decisive; oferta „urgentă” urcă doar până peste prețurile la care s-au închis rundele anterioare (`urgent_markup`), iar tot bugetul rămâne doar plafon.
- **Verificare:** testul trece (2 magazine, locul 1, scor peste soldul inițial); testul unitar `test_last_chance_bid_follows_the_competition_seen_not_the_budget` fixează comportamentul.
- **Ce rămâne:** dacă un rival licitează prima dată foarte mult chiar în ultima rundă, oferta bazată pe istoric poate pierde. Riscul se reduce cumpărând devreme; cuantificarea lui cere simulatorul de licitație.

## E10 — Bot omorât și repornit în timpul jocului; mai multe instanțe pe aceeași cheie

- **Ipoteză:** botul oprit brusc (SIGKILL) și repornit după câteva secunde reia singur jocul, și în licitație, și în faza de joc.
- **Configurație:** serverul local, harta Default, 4 echipe (botul nostru și 3 boți de referință), 60 de tick-uri × 500 ms, runde de 2 s. Botul este omorât la 21 s de la pornirea licitației (în licitație, după ce și-a cumpărat magazinele) și la 62 s (în jurul tick-ului 24), apoi repornit după 3 s cu aceeași comandă. Comandă: `uv run python experiments/local_match.py --rivals 3 --ticks 60 --tick-ms 500 --round-s 2 --playbot-contract-dur 6 --kill-after 21 --kill-after 62 --down-s 3 --playbot <cale>`.

**Rularea 1 (cu un defect în scriptul de test, păstrată pentru ce a scos la iveală).** Scriptul omora doar procesul `uv run`, nu și botul pornit de el, așa că **trei instanțe ale botului au rulat simultan cu aceeași cheie**. Din log: 22 de conectări la stream și 20 de închideri „closed by server”, 8 deschideri amânate de propriul buget de reconectări (câte ~10 s), `tick_watchdog` până la 18,6 s fără niciun tick. O instanță a rămas fără tick-uri în ultima parte a jocului, alta a preluat de la tick-ul 25, iar a treia (cea repornită în licitație) **nu a mai intrat deloc în faza de joc și nu a observat sfârșitul jocului**. Scorul final a fost totuși 698.054 (locul 1 față de boții de referință), pentru că în fiecare moment una dintre instanțe avea stream-ul.

- **Cauze găsite:**
  1. Serverul păstrează un singur stream per cheie, deci instanțele își închid stream-ul una alteia la nesfârșit.
  2. O schimbare de fază aflată printr-o resincronizare (la reconectarea stream-ului), nu printr-un eveniment sau prin polling, actualiza starea fără să pornească jocul; iar `tick_watchdog` se arma abia după primul eveniment `tick`. Un bot fără stream rămânea blocat.
  3. Un `FINISHED` aflat pe aceeași cale nu era înregistrat niciodată (cu `--once` procesul nu se mai oprea).
- **Corecții** (`runtime/bot.py`, `runtime/instance_lock.py`, `cli.py`):
  - toate căile care citesc starea trec prin `LiveBot._sync_phase`, singurul loc care tratează joc nou, început de joc și sfârșit;
  - watchdog-ul pornește de la începutul fazei de joc; când stream-ul tace, botul citește stocul per magazin și **ajustează doar prețurile** (`deciding_without_stream`);
  - cât timp imaginea contractelor este veche nu se trimit nici comenzi, nici anulări (înainte se rețineau doar comenzile);
  - comenzile de la tick-ul 0 se trimit doar dacă procesul a văzut jocul înainte de PLAYING (altfel o rulare anterioară poate să fi comandat deja);
  - după o repornire numărul de echipe se ia din clasament (lista din lobby nu mai există);
  - blocaj de instanță unică per server și cheie (`spicebot run` iese cu codul 3 dacă altă instanță rulează pe aceeași mașină) și eroarea `stream_contested` când stream-ul este închis repetat imediat după deschidere (altcineva folosește cheia de pe altă mașină);
  - logul JSON conține `pid`, ca să se poată separa procesele care scriu în același fișier.

**Rularea 2 (după corecții, cu botul omorât efectiv).** Fișier: `experiments/results/E10_restart_match_run2.json`.

| Moment | Ce s-a întâmplat |
|---|---|
| 21,0 s | proces omorât în licitație; ambele magazine (598 și 352 de credite) erau deja cumpărate |
| 24,0 s | repornit: `world_discovered` cu faza AUCTION și 4 echipe; a așteptat sfârșitul licitației |
| început PLAYING | `playing_started` la tick-ul 0, limită de durată 6 citită din refuzul serverului, primele contracte semnate înainte de primul tick |
| 62,0 s | proces omorât în joc |
| 65,0 s | repornit: `world_discovered` cu faza PLAYING, `playing_started` la tick-ul 25 |
| final | locul 1, 551.825, 2 magazine; 3 conectări la stream în total (una per proces); 0 acțiuni respinse, 0 termene ratate, niciun avertisment în log |

- **Teste care fixează comportamentul:** `tests/unit/test_bot_lifecycle.py` (6 teste, pe un server simulat prin `httpx.MockTransport`).
- **Limitări:** latență locală; o singură rulare după corecții; pauză de 3 s; nu a fost încercată o repornire în ultimele secunde ale unei runde de licitație (oferta decisivă a acelei runde s-ar pierde); două instanțe pe mașini diferite sunt doar detectate și raportate, nu rezolvate. Scorurile celor două rulări nu sunt comparabile între ele (magazine diferite la licitație).

## Neexecutat încă

Latență și erori de rețea injectate între bot și server, limitele de trafic sub încărcare, ratinguri la limite, jocuri de sute sau mii de tick-uri pe serverul real, repornire chiar înaintea termenului unei runde de licitație.
