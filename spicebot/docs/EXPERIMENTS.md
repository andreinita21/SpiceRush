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

## E11 — Primele turnee în simulator: unde se câștigă

- **Întrebare:** cât de bună este strategia de bază împotriva unor adversari diferiți și de unde îi vine rezultatul?
- **Configurație:** `spicebot benchmark --family organizers`, 21 de echipe (botul nostru și 20 de adversari), hărți cu forma celor ale organizatorilor, 50–600 de tick-uri, parametri impliciți. La momentul rulării existau doar cei 7 adversari axați pe licitație, în versiuni intermediare; cifrele finale, cu toți cei 22, sunt în [BENCHMARKS.md](BENCHMARKS.md).
- **Rezultat (12 jocuri):** strategia de bază a câștigat 42% din jocuri, a fost în primii 3 în 67% și în primii 7 în toate; toate cele 4 serii de câte 3 runde câștigate.
- **Diagnosticul care a contat:** am separat rezultatul în *portofoliu* (clienții obținuți la licitație față de o împărțire egală) și *profit per client și tick* (operare). Strategia de bază avea portofoliul 1,93, adversarii 0,94–1,19, iar la operare toți boții rezonabili erau între 8,8 și 10,3 (maximul teoretic cu preț miop este 11,67 minus costul contractării). **Avantajul venea aproape integral din licitație**: botul alege magazine în zone unde vecinii rămân nevânduți și le ia în ultima clipă, pe sume mici (18% din buget, față de 60–70% la adversarii agresivi).
- **Consecințe:** (1) îmbunătățirile de operare (contracte, preț) valorează câteva procente fiecare; (2) orice schimbare la licitație trebuie măsurată întâi pe portofoliu; (3) adversarii care învață să aleagă magazinele la fel reduc avantajul, deci familiile `mirror` și `selfplay` sunt testul relevant.
- **Limitări:** adversari scriși de noi; 12 jocuri; hărți reconstruite.

## E12 — Parametrii ascunși diferă de cei crezuți: de la faliment la 94–99% din optim

- **Ipoteză de risc:** organizatorii pot rula concursul cu alți parametri economici decât cei impliciți (întrebarea O4). API-ul nu îi expune.
- **Ce am găsit** (familiile `misbelief` și `randomized`, strategia de bază și prima variantă `adaptive` fără învățare): în jocurile cu elasticitate mai mică decât cea crezută botul **nu vindea nimic** și termina cu 0,12–0,18 din buget. Exemplu: `k` real 1,84 înseamnă preț de rezervare 40,5; botul, crezând `k = 3`, cerea 44–45, peste ce plătește oricine, și continua să cumpere marfă. Cu cerere per client mai mică decât cea crezută, comanda dublu, iar marfa se pierdea pe raft.
- **Corecție:** `strategy/estimator.py` învață din vânzările proprii cererea per client și prețul de rezervare. Un tick cu marfă rămasă pe raft dă un punct exact al dreptei cererii; un raft golit dă o limită inferioară; un raft plin la care nu a cumpărat nimeni dă o limită superioară pentru prețul de rezervare. Până când curba este măsurată (două prețuri diferite cu marfă rămasă): prima comandă este 60% din cererea crezută, unul dintre magazine pornește cu un preț prudent și celălalt cu prețul crezut optim, iar un raft care se golește urcă prețul.
- **Verificare izolată** (hartă de 4 magazine, un singur bot activ, 40 de tick-uri; profit = scor − 100.000):

| Parametri reali (cerere per client, `k`) | Învață | Se încrede în valorile implicite | Cunoaște adevărul din start | Estimare finală |
|---|---|---|---|---|
| 1,5 / 3,0 (chiar cei impliciți) | 111.006 | 111.195 | 111.195 | 1,49 / 3,01 |
| 1,5 / 1,84 | 18.215 | −90.776 | 19.230 | 1,47 / 1,85 |
| 2,2 / 4,0 | 284.928 | 114.673 | 291.842 | 2,19 / 4,01 |
| 0,9 / 2,4 | 37.265 | −89.958 | 38.310 | 0,92 / 2,39 |
| 0,75 / 4,2 | 122.501 | 80.348 | 129.892 | 0,75 / 4,21 |
| 2,4 / 1,9 | 28.163 | −90.776 | 28.245 | 2,41 / 1,91 |

  Curba a fost măsurată în toate cazurile până la tick-ul 3–5. Când valorile implicite sunt corecte, învățarea costă 0,2% din profit.
- **Două defecte găsite pe drum:** (1) starea „curbă măsurată” se baza pe varianța prețurilor, care scade când se adună observații la același preț, așa că botul reintra în explorare; acum se bazează pe suma abaterilor pătratice, care nu scade niciodată. (2) Când strategia anula un contract în aceeași decizie, stocul așteptat (din care deduce vânzările) era prea mare, iar un punct fals strica dreapta; memoria se corectează acum după decizie (`test_sales_are_read_against_the_stock_that_really_arrives`).
- **În turnee** (24 de jocuri per familie, 14 adversari la momentul rulării, aceleași jocuri cu și fără învățare): `misbelief` 10,13 → 14,38 × buget în medie, cel mai slab joc 0,13 → 1,97; `randomized` 7,01 → 21,47; `organizers` 23,14 → 22,75.
- **Limitări:** parametrii de rating și penalizarea de anulare nu sunt învățați (doar crezuți); modelul presupune cerere liniară, ca în codul serverului. Dacă serverul de producție calculează altfel cererea, estimatorul va potrivi cea mai apropiată dreaptă.

## E13 — Riscul de a rămâne fără magazin (DNQ) când magazinele sunt puține

- **De ce contează:** în clasamentul combinat, o echipă cu DNQ într-o rundă stă sub toate echipele clasificate, indiferent de scor.
- **Ce am găsit:** cu tot atâtea magazine câte echipe și jumătate din echipe jucând strategia noastră (`scarce-mirror`), botul rămânea fără magazin în **21% din jocuri** (24 de jocuri; la fel și strategia de bază). Cauza: toate copiile licitează aceeași sumă în ultima clipă (loterie), iar regula de urgență pornea abia în ultimele 3 runde, când nu mai ajungeau magazinele.
- **Încercări, pe aceleași jocuri:**

| Variantă | DNQ în `scarce-mirror` | Efect în rest |
|---|---|---|
| Fără protecție suplimentară | 21% | — |
| Tot bugetul de la prima rundă, când magazinele abia acoperă echipele | 0% | `scarce`: rang mediu 3,6 → 8,2; `scarce-parallel`: 2,3 → 11,0 (plătea 85% pe primul magazin apărut) |
| Oferta urcă după fiecare ofertă pierdută, oriunde | 0% | în jocurile normale plătea 29–76% din buget fără motiv (`organizers`: 23,0 → 20,4) |
| **Aleasă:** plafonul urcă cu penuria; oferta urcă doar după oferte pierdute *și* doar când e penurie; tot bugetul abia când rămân mai puține magazine decât echipe fără magazin și s-a pierdut deja o ofertă | 0% | `scarce`: rang mediu 4,7; `scarce-parallel`: 2,7; `organizers`, `mirror`: neschimbate |

- **Alte două defecte găsite:** (1) într-o lume cu marfă scumpă față de buget, rezerva de capital de lucru depășea tot bugetul, toate ofertele ieșeau sub prețul vizibil și botul nu a licitat deloc în 26 de runde; rezerva este acum plafonată la 30% din numerar. (2) Varianta care licita absolut tot numerarul lăsa botul fără bani de marfă (avere medie 0,93 × buget); se păstrează acum o rezervă de ultimă instanță de 10%, din care vânzările refac numerarul (4,92 × buget, tot 0% DNQ).
- **Verificare finală:** 5 familii × 48 de jocuri cu 22 de adversari: **0 DNQ în 240 de jocuri** pentru botul nostru și 0 în 1.440 de jocuri ale copiilor lui.
- **Actualizare:** după calibrarea licitației (E19) aceeași verificare dă 0 DNQ și fără această regulă, la un cost mai mic; regula a fost oprită implicit (E20). Plafonarea rezervei de lucru a rămas.
- **Limitări:** zero din 240 nu înseamnă risc zero; limita superioară de încredere de 95% este în jur de 1,2%. Împotriva unor echipe care licitează tot bugetul din prima rundă, fără rezervă, protecția noastră intră în joc abia după prima ofertă pierdută.

## E14 — Strategia `adaptive` pe serverul real

- **Configurație:** ca în E8 (serverul local, harta Default, botul nostru și 3 boți de referință, 50 de tick-uri × 500 ms, runde de 2 s), cu `--set 'strategy.name="adaptive"'`.
- **Rezultate** (`experiments/results/E14_adaptive_local_match_run1.json`, `..._run2.json`): locul 1 în ambele, 474.903 și 282.925; câte 2 magazine; 249 și 196 de acțiuni trimise, **0 respinse, 0 termene ratate, 0 erori de strategie**; decizie maximă 0,82 și 1,75 ms.
- **Licitație `ZONE_PARALLEL`** (`--auction-strategy ZONE_PARALLEL`, tick-uri de 1 s, runde de 6 s; `experiments/results/E14_adaptive_local_match_zone_parallel.json`): locul 1 cu 321.330 și 2 magazine. Primul a fost luat cu oferta din ultima clipă a unui lot, al doilea cu o ofertă timpurie în lotul următor, pe care boții de referință nu au depășit-o; 206 acțiuni trimise, 0 respinse, 0 termene ratate. Este prima rulare pe serverul real a căii cu mai multe runde deschise deodată.
- **Ce arată și ce nu:** că strategia nouă funcționează prin tot lanțul real (HTTP, SSE, starea locală). Nu arată că e mai bună decât cea de bază: scorurile nu sunt comparabile între rulări (alte magazine la licitație); comparația se face în simulator, pe aceleași jocuri.

## E15 — Testul de integrare a picat cu strategia nouă: termene ratate

- **Context:** după ce `adaptive` a devenit strategia implicită, `tests/integration/test_live_bot.py` (30 de tick-uri × 500 ms) a raportat 8 termene ratate.
- **Cauză:** într-un joc de 30 de tick-uri limita de durată este 3, deci fiecare contract este înlocuit și anulat la fiecare tick: circa 8–10 scrieri pe tick, adică 16–20 pe secundă, peste limita pe care ne-o impuneam singuri (10 pe secundă). Cererile așteptau jetoane și depășeau fereastra de decizie. În plus, contractele noi se trimiteau unul după altul.
- **Corecții:** toate acțiunile unei decizii pleacă simultan, după ce comenzile au fost verificate pe rând față de sold (decizia costă un singur drum dus-întors); limita proprie de scrieri este 30 pe secundă (serverul documentează 100).
- **Verificare:** testele de integrare trec din nou (0 respinse, 0 termene ratate, 0 scrieri incerte).
- **De reținut:** cu tick-uri de 2 s, cum este implicit pe server, aceeași strategie trimite sub 5 scrieri pe secundă.

## E16 — Cât aduce fiecare adăugire de operare; ponderea ratingului în preț

- **Metodă:** turnee pereche; fiecare variantă joacă exact aceleași jocuri ca referința. Adversarii erau în versiuni intermediare la momentul acestor rulări (14, apoi 22 de tipuri); tabelul final, cu adversarii definitivi, este în [BENCHMARKS.md](BENCHMARKS.md).
- **Adăugirile, pornite una câte una peste strategia de bază** (familia `organizers`, 24 de jocuri, 14 tipuri de adversari):

| Variantă | Avere netă / buget | Diferență față de bază (medie ± interval 95%) | Jocuri mai bune / mai rele |
|---|---|---|---|
| strategia de bază | 21,48 | — | — |
| toate comutatoarele oprite | 21,48 | −0,001 ± 0,003 | (sub o miime; apoi făcută identică) |
| doar rularea contractelor | 21,79 | +0,304 ± 0,214 | 20 / 4 |
| doar lungimea după numerar | 21,62 | +0,140 ± 0,361 | 11 / 13 |
| doar preț pentru rating (pondere 0,5) | 22,87 | +1,391 ± 0,680 | 19 / 5 |
| toate trei | 23,71 | +2,225 ± 0,853 | 24 / 0 |

  Pe lungimi de joc, rularea contractelor aduce +12,6% la 50 de tick-uri (3,09 → 3,48) și +1,8% la 300; prețul pentru rating aduce +8,4% la 600 de tick-uri și nimic la 50.
- **Ponderea ratingului** (5 familii, 120 de jocuri pereche, 22 de tipuri de adversari):

| `rating_weight` | Avere netă / buget | Față de 0,5 | Serii câștigate |
|---|---|---|---|
| 0 | 15,27 | −0,904 ± 0,415 | 30% |
| 0,25 | 16,06 | −0,110 ± 0,114 | 40% |
| 0,5 | 16,17 | — | 48% |
| 1,0 | 16,11 | −0,060 ± 0,198 | 45% |
| 2,0 | 15,91 | −0,268 ± 0,361 | 45% |

- **Concluzii:** prețul orientat spre rating contează (+6%, aproape tot în jocurile lungi), iar rezultatul este plat între 0,25 și 1, deci 0,5 nu este o valoare fragilă. Lungimea contractelor după numerar nu are efect măsurabil în medie; rămâne pornită pentru cazul în care licitația lasă puțin numerar.
- **Limitări:** adversarii s-au schimbat între rulări, deci cifrele absolute din tabele diferite nu se compară între ele; doar diferențele pereche din același tabel.

## E17 — Rețea cu latență și conexiuni tăiate, între bot și serverul local

- **Ipoteză:** cu latență mare și variabilă și cu conexiuni care cad, botul rămâne funcțional: câștigă magazine, nu retrimite plăți, nu rămâne blocat.
- **Configurație:** `experiments/chaos_proxy.py`, un proxy TCP prin care trece **doar** botul nostru (boții de referință se conectează direct): întârzie fiecare bucată de date și taie brusc o parte din conexiuni. Harta Default, 3 boți de referință, 50 de tick-uri × 2 s (intervalul implicit al serverului), runde de licitație de 4 s. Comandă: `uv run python experiments/local_match.py --rivals 3 --ticks 50 --tick-ms 2000 --round-s 4 --playbot-contract-dur 5 --chaos <latență>,<variație>,<rată> --playbot <cale>`.
- **Rezultate** (`experiments/results/E17_chaos_match_150ms_run1.json`, `E17_chaos_match_400ms_run1.json`):

| Rețea (dus-întors) | Loc, scor, magazine | Oferte | Acțiuni trimise / respinse | Termene ratate | Scrieri incerte | Erori de transport | p95 `POST /contracts` |
|---|---|---|---|---|---|---|---|
| 150 ± 100 ms, 3% conexiuni tăiate | 1, 529.370, 2 | 3 acceptate, una depășită după ce a ajuns prea devreme | 202 / 0 | 0 | 0 | 1 | 244 ms |
| 400 ± 250 ms, 10% conexiuni tăiate | 1, 513.553, 2 | 3 acceptate, una pierdută (fără răspuns) | 275 / 0 | 3 | 1 | 31 | 649 ms |

- **Observații:**
  - Oferta „din ultima clipă” nu mai este garantat invizibilă când latența variază cu sute de milisecunde: botul o trimite mai devreme ca să nu rateze termenul, iar uneori ajunge cu mai mult de un interval de polling înainte de închidere și un rival apucă să răspundă. În ambele meciuri a pierdut astfel câte o rundă și a câștigat runde următoare.
  - Comanda cu răspuns pierdut nu a fost retrimisă (`order_uncertain`); soldul a fost recitit de la server.
  - În al doilea meci faza de joc a fost observată abia la tick-ul 1, deci primele contracte au plecat cu un tick mai târziu decât ar fi putut.
  - Întrerupătorul de circuit nu s-a deschis; stream-ul a fost refăcut după fiecare tăiere.
- **Limitări:** un singur meci per configurație; adversari slabi; latența adăugată este simetrică și uniformă, nu are rafale; proxy-ul nu simulează pierderi de pachete la nivel TCP, ci doar conexiuni închise.

## E18 — Simulatorul le spunea boților mai mult decât spune serverul: harta fără geometrie

- **Ce am observat:** pe serverul local, cu harta Default, `GET /game/map` întoarce `data: null` (E1, E3), deci în timpul licitației un bot află zonele unui magazin abia când magazinul intră în rundă. Simulatorul dădea de la început toată harta. În meciurile locale (E8, E14) botul lua, de fapt, primele două magazine apărute.
- **Modelare:** scenariile au acum `hidden_membership_share`; familiile `blind` și `blind-mirror` ascund apartenența la zone până când se deschide runda fiecărui magazin (`sim/adapter.mask_membership`).
- **Măsurătoare** (24 de jocuri per familie, 22 de adversari, aceleași jocuri):

| Familie | Variantă | Portofoliu | Avere netă / buget | Rang mediu | Primii 3 | Primii 7 |
|---|---|---|---|---|---|---|
| `organizers` (harta cunoscută) | oricare | 1,52 | 20,58 | 2,8 | 75% | 96% |
| `blind` | fără estimare | 0,88 | 10,26 | 10,2 | 21% | 38% |
| `blind` | cu estimarea vecinilor nevăzuți | 1,30 | 16,95 | 3,5 | 62% | 92% |
| `blind-mirror` | fără estimare | 1,05 | 8,30 | 8,5 | 25% | 38% |
| `blind-mirror` | cu estimare | 1,14 | 9,85 | 7,3 | 25% | 42% |

- **Cauză:** la începutul licitației orice magazin pare singur în zona lui, pentru că vecinii nu au apărut încă; botul îl credea monopol și plătea până la plafon (34% din buget în medie) pentru magazine obișnuite.
- **Corecție** (`AdaptiveAgent._unseen_neighbours`): numărul magazinelor încă neplasate și numărul mediu de zone per magazin văzut până atunci dau câți vecini mai sunt de așteptat în fiecare zonă. Ei intră atât în evaluarea magazinului, cât și în comparația cu „ce ar mai putea apărea”.
- **Ce rămâne:** cu harta ascunsă portofoliul este 1,30, față de 1,52 cu harta cunoscută; diferența este prețul informației lipsă. Dacă serverul de producție publică geometria (întrebarea O10), botul o folosește automat. Adversarii din simulator au și ei aceeași informație redusă.

## E19 — Calibrarea licitației

- **De ce:** după E11 și E16, licitația rămânea locul unde se decide cel mai mult. Cu adversarii definitivi, botul cheltuia 7–15% din buget și obținea un portofoliu de 1,5, în timp ce adversarii „strategi” plăteau 60–75% pentru 1,3–1,5.
- **Metodă:** turnee pereche, 24 de jocuri per familie, 22 de tipuri de adversari. Fiecare tabel compară variante pe aceleași jocuri; referința este setarea de dinainte (prag de calitate 0,6; cote 0,35 / 0,25).

**1. Plafoane și prag de calitate** (`organizers`, `blind`, `organizers-parallel`, `misbelief`; 96 de jocuri):

| Variantă | Avere netă / buget | Față de referință | Victorii | Portofoliu | Plătit |
|---|---|---|---|---|---|
| referință (0,35 / 0,25; prag 0,6) | 17,97 | — | 41% | 1,57 | 18% |
| cote 0,5 / 0,4; prag 0,75 | 18,73 | +0,76 ± 1,11 | 49% | 1,76 | 27% |
| cote 0,5 / 0,4; prag 0,85 | 19,27 | +1,30 ± 1,38 | 54% | 1,84 | 24% |
| cote 0,6 / 0,5; prag 0,85 | 19,33 | +1,36 ± 1,34 | 57% | 1,84 | 28% |
| cote 0,6 / 0,5; prag 0,92 | 19,38 | +1,41 ± 1,37 | 58% | 1,84 | 23% |

  Cote mai mari *fără* prag mai strict strică rezultatul (în alt tabel: −0,84 și −0,55 față de referință); câștigul vine din a fi mai pretențios, nu din a plăti mai mult.

**2. Când jumătate din echipe joacă la fel ca noi** (`selfplay`): cu pragul 0,85 botul rămânea cu 1,33–1,42 magazine în loc de 2, pentru că toate copiile vor aceleași magazine. Trei remedii încercate:

| Remediu | Efect măsurat | Decizie |
|---|---|---|
| Pragul scade spre zero pe ultimul sfert din runde | 2 magazine în `selfplay`, dar `organizers` 23,47 → 21,28 (cumpără un magazin mediocru în loc să-l aștepte pe cel bun) | respins; păstrată doar o fereastră de 6% din runde |
| Pragul scade cu 15% la fiecare ofertă pierdută | 15,95 → 14,74 pe cinci familii (−8%): ofertele se pierd des și împotriva adversarilor obișnuiți | respins |
| Pragul urmează raportul dintre magazinele care mai urmează și locurile libere (ale noastre și ale rivalilor) | 2,00 magazine în toate familiile; `selfplay` 6,02 → 7,01 | **adoptat** (`quality_slack_full`) |

**3. Cât să licităm în ultima clipă.** Urmele licitațiilor au arătat că botul pierdea des magazine foarte bune cu oferte de ~500 de credite, în fața altor oferte din ultima clipă. Rundele care se închid peste oferta vizibilă la apelul final arată cât costă o astfel de victorie; botul țintește acum peste cele mai recente (`snipe_markup`).

| Variantă (cinci familii, 120 de jocuri) | Avere netă / buget | Față de referință | Victorii | Primii 3 | Magazine | Plătit |
|---|---|---|---|---|---|---|
| referință | 15,91 | — | 35% | 70% | 1,98 | 15% |
| prag 0,85 | 16,84 | +0,92 ± 1,07 | 49% | 73% | 1,88 | 13% |
| prag 0,85 + raport de locuri | 16,61 | +0,70 ± 1,00 | 48% | 72% | 2,00 | 11% |
| prag 0,85 + prețuri din ultima clipă | 17,97 | +2,05 ± 1,04 | 51% | 78% | 1,89 | 35% |
| toate trei (**adoptat**; raport 1,3) | 17,85 | +1,94 ± 1,02 | 51% | 78% | 2,00 | 35% |
| la fel, dar doar magazine de calitate apropiată (±0,15) | 17,20 | +1,29 ± 1,11 | 45% | 75% | 2,00 | 33% |
| toate trei + cote 0,5 / 0,4 | 16,83 | +0,91 ± 1,13 | 44% | 69% | 2,00 | 50% |

  Pe lungimi de joc, plata mai mare pentru magazine este neutră la 50 de tick-uri (3,42 → 3,31) și aduce +6–8% la 300 și 600.
- **La nivel de serie** (trei runde combinate, 8 serii per familie): varianta adoptată câștigă 68% din serii față de 38% și are același rang mediu (2,4). În `selfplay`, botul nostru individual a ieșit mai slab (50% în primii 7, față de 88%), dar grupul celor 11 boți identici are același rezultat cu ambele setări (rang mediu 7,7–8,0 și avere 6,84–6,94 pe 240 de jocuri-bot); diferența botului individual este zgomot de eșantionare pe 8 serii.
- **Limitări:** calibrat împotriva adversarilor noștri, pe hărți reconstruite, cu un amestec egal de lungimi de joc (50–600 de tick-uri). Dacă rundele reale sunt foarte scurte, plata mai mare la licitație nu se mai amortizează; dacă se anunță o lungime sub ~100 de tick-uri, `snipe_markup = 0` este alegerea prudentă.

## E20 — După calibrare, escaladarea pentru primul magazin nu mai previne niciun DNQ

- **De ce am verificat:** în testul „câte o adăugire oprită” ([BENCHMARKS.md](BENCHMARKS.md), B2), varianta fără regula din E13 a ieșit mai bine în `scarce-mirror` și tot fără DNQ. Regula fusese introdusă înainte de calibrarea licitației (E19).
- **Metodă:** 5 familii × 48 de jocuri, aceleași jocuri cu regula pornită (`first_store_cover = 2.0`) și oprită (`1.0`); plafonarea rezervei de lucru rămâne pornită în ambele.

| Familie | Cu escaladare: rang mediu / avere / plătit / primii 7 | Fără: rang mediu / avere / plătit / primii 7 |
|---|---|---|
| `scarce` | 3,4 / 9,83 / 51% / 92% | 3,1 / 9,65 / 54% / 96% |
| `scarce-parallel` | 3,0 / 13,67 / 59% / 92% | 2,6 / 14,55 / 57% / 96% |
| `scarce-mirror` | 9,3 / 6,13 / 78% / 44% | 6,9 / 6,72 / 42% / 62% |
| `randomized` | 5,0 / 30,99 / 46% / 77% (cel mai slab joc 0,04) | 4,6 / 34,99 / 42% / 81% (cel mai slab 0,32) |
| `mirror` | identic | identic |

- **DNQ:** 0 din 240 de jocuri pentru botul nostru și 0 din 1.440 pentru copiile lui, **în ambele variante**. Pereche, fără escaladare față de cu: +1,06 ± 1,04 bugete și −0,70 ± 0,39 locuri (65 de jocuri mai bune, 50 mai slabe, 125 identice).
- **De ce nu mai e nevoie de ea:** ce a rezolvat de fapt problema din E13 este acum în logica obișnuită a licitației: pragul de calitate dispare când magazinele care urmează abia acoperă locurile dorite, oferta din ultima clipă țintește peste ce au plătit alții pentru astfel de victorii, plafonul urcă oricum când magazinele se împuținează (regula din strategia de bază), iar rezerva de lucru nu mai poate bloca ofertele.
- **Decizie:** escaladarea este oprită implicit și rămâne un comutator (`first_store_cover`). Zero din 1.680 de jocuri-bot înseamnă o limită superioară de încredere de 95% de aproximativ 0,2% pentru rata de DNQ în aceste familii.
- **Limitări:** concluzia ține pentru adversarii din simulator. Împotriva unor echipe care licitează tot bugetul pe primul magazin apărut, nicio variantă nu câștigă sigur; cu escaladarea pornită am pierde doar mai puțin des.

## E21 — Configurația finală pe serverul real

- **Ce s-a rulat**, după ultimele schimbări de configurare (E19, E20), pe serverul local al organizatorilor, cu harta Default și 3 boți de referință: testele de integrare (`make test-integration`) și două meciuri complete de 50 de tick-uri × 500 ms, cu runde de 2 s, prin `experiments/local_match.py`.

| Rulare | Loc și scor | Magazine | Acțiuni trimise / respinse | Termene ratate | Scrieri incerte | Erori de strategie / preluări de către strategia de bază | Avertismente în log |
|---|---|---|---|---|---|---|---|
| teste de integrare | 2 din 2 trecute | — | — | — | — | — | — |
| licitație `SEQUENTIAL` | 1, 681.688 | 2 (579 și 695 de credite) | 239 / 0 | 0 | 0 | 0 / 0 | niciunul |
| licitație `ZONE_PARALLEL` | 1, 357.314 | 2 (597 și 717 credite) | 230 / 0 | 0 | 0 | 0 / 0 | niciunul |

  Fișiere: `experiments/results/E21_final_local_match_sequential.json`, `E21_final_local_match_zone_parallel.json`.
- **Ce arată:** configurația care a ieșit din calibrare funcționează prin tot lanțul real, în ambele moduri de licitație, pe o hartă fără geometrie.
- **Ce nu arată:** nimic despre adversari puternici (boții de referință rămân la aproximativ 100.000) și nimic despre serverul de producție. Scorurile celor două rulări nu sunt comparabile între ele.

## E22 — Altă scară a economiei: botul plătea magazinele mai mult decât aduc

- **De ce:** auditul de hardcoding ([HARDCODING_AUDIT.md](HARDCODING_AUDIT.md)) a scos câțiva parametri exprimați în credite sau în unități, care nu se scalează singuri. Întrebarea: depinde ceva din strategie de nivelul prețurilor sau de mărimea pieței pe care le au, întâmplător, setările organizatorilor?
- **Configurație:** trei familii de scenarii de dezvoltare, în `experiments/scenarios/scale.toml`, pe harta organizatorilor și cu același buget: `dear-goods` (marfă de 10 ori mai scumpă), `cheap-goods` (de aproape 4 ori mai ieftină), `tiny-market` (populație de 20 de ori mai mică). Lungimi de 50, 150 și 300 de tick-uri, neanunțate; în primele două, parametrii ascunși diferă cu până la ±40% de cei crezuți. 30 de jocuri per familie, seed 1, cei 22 de adversari. Comenzile sunt în `experiments/run_benchmarks.sh`, tabelele complete în [BENCHMARKS.md](BENCHMARKS.md), secțiunea B4.
- **Rezultat 1, cel căutat:** parametrii în unități absolute nu sunt o problemă. `demand_min_spread` adus la scara prețurilor: −1,29 ± 2,04 bugete cu marfă scumpă, +0,01 ± 0,01 cu marfă ieftină. `min_order_qty` coborât la 1 în piața mică: +0,01 ± 0,01. Cu marfă scumpă botul este pe locul 1 în 67% din jocuri și în primii 3 în 97%.
- **Rezultat 2, necăutat:** în `tiny-market` botul era la mijlocul clasamentului: rang mediu 9,2, primii 7 în 37% din jocuri, iar în cel mai slab joc termina cu 0,67 din bugetul de pornire, adică mai rău decât dacă nu juca. La fel în jocurile de 50 de tick-uri din toate cele trei familii: primii 7 în 60%.
- **Cauza:** plătea 30% din buget pe magazine care, într-o piață atât de mică, aduc mai puțin de atât. Adversarii care estimează ce valorează un magazin plăteau 3–6% și terminau în față. Plafonul nostru de licitație era o cotă din numerar. Asta e corect cât timp un magazin aduce de multe ori bugetul, cum se întâmplă cu setările documentate (10–40 de bugete pe joc), și greșit când nu se întâmplă. Presupunerea nu era scrisă nicăieri.
- **Schimbare:** plafon de valoare (`value_bid_share`). Valoarea estimată a unui magazin este numărul de clienți așteptați × profitul maxim per client și tick pe curba de cerere crezută, cu marfa la prețul mediu al furnizorilor pe cele mai lungi contracte × lungimea jocului (cea asumată, `assumed_ticks`, cât timp nu e cunoscută). Oferta nu depășește cota configurată din această valoare. Excepție: primul magazin, când magazinele nu ajung pentru toți sau rundele sunt pe terminate; acolo alternativa este DNQ.
- **Măsurare** (aceleași 90 de jocuri pentru fiecare variantă):

| Plafon | Rang mediu | Primii 7 | Cel mai slab joc | Plătit pe magazine | Serii în primii 7 | `tiny-market`: rang, primii 7 |
|---|---|---|---|---|---|---|
| fără | 5,4 | 70% | 0,67 | 33% | 73% | 9,2; 37% |
| 1,0 | 4,9 | 73% | 0,72 | 31% | 83% | 7,8; 43% |
| 0,5 | 4,1 | 81% | 0,78 | 28% | 90% | 5,8; 67% |
| **0,25** | **3,8** | **86%** | **0,91** | **25%** | **100%** | **4,6; 83%** |

  Față de varianta fără plafon, cea cu 0,25 este mai bună în 36 de jocuri și mai slabă în 8, cu 1,6 locuri mai sus în medie. Cu marfă scumpă plafonul nu se atinge niciodată (rezultate identice).
- **Pe scenariile de dezvoltare obișnuite plafonul nu schimbă aproape nimic:** în B2, 119 din 120 de jocuri sunt identice cu și fără el; în B1, rezultatele pe familii sunt aceleași ca înainte, cu diferențe la a doua zecimală în trei familii din douăsprezece.
- **De ce 0,25 și nu 0,5:** 0,25 dă cel mai bun rang mediu, cele mai multe finale și cel mai bun „cel mai slab joc”. Costul lui se vede în jocurile de 300 de tick-uri, unde lungimea asumată (150) subestimează valoarea: botul câștigă 17% din ele, față de 30% fără plafon, deși rămâne în primii 7 în 96%. Dacă lungimea jocului se află și se setează (`SPICEBOT_OVERRIDES__PLAYING_TICKS`), acest cost dispare.
- **Limite:** valoarea se calculează din parametrii crezuți și dintr-o lungime asumată; cota a fost aleasă pe 90 de jocuri din trei familii. De aceea evaluarea B3 are familii cu buget de zece ori mai mare și de cinci ori mai mic, nefolosite aici. În piața mică rămâne o pierdere de marfă de aproximativ 8% (rotunjirea în sus a comenzilor mici), pe care cei mai buni adversari nu o au; nu a fost reparată.

## E23 — După audit: aceleași rezultate, și cât consumă botul

- **Ce s-a schimbat în cod:** numerele de reglaj scrise în cod au fost mutate în configurare, constantele care decurg din reguli au primit nume ([HARDCODING_AUDIT.md](HARDCODING_AUDIT.md)); botul raportează la oprire timpul de procesor, vârful de memorie și numărul de cereri.
- **Aceleași rezultate:** B1 reluat pe codul refăcut (înainte de plafonul de valoare din E22), comparat cu cel publicat la commit-ul `c8f792a`: 4.608 valori din rezumat comparate, 0 diferențe, 720 de jocuri. Fișier: `experiments/results/E23_B1_replay_after_audit.json`. Timpii de decizie nu intră în comparație.
- **La fel și pe codul final**, care are în plus plafonul de valoare: strategia de bază din B1 dă exact rezultatele publicate (1.262 de valori, 0 diferențe), iar strategia `adaptive` cu plafonul oprit (varianta `no_value_ceiling` din B2) dă exact rezultatele strategiei `adaptive` publicate (556 de valori, 0 diferențe). Tot ce diferă față de rezultatele publicate vine deci din plafonul de valoare.
- **Pe serverul local**, cu codul final (audit și plafon de valoare): testele de integrare, 2 din 2; două meciuri de 50 de tick-uri × 500 ms, cu runde de 2 s, harta Default și 3 boți de referință.

| Rulare | Loc și scor | Magazine | Acțiuni trimise / respinse | Termene ratate | Scrieri incerte | Erori de strategie / preluări | Cereri HTTP | Procesor | Memorie (vârf) |
|---|---|---|---|---|---|---|---|---|---|
| licitație `SEQUENTIAL` | 1, 428.069 | 2 (532 și 639 de credite) | 209 / 0 | 0 | 0 | 0 / 0 | 448 în 78 s | 1,21 s | 48,4 MB |
| licitație `ZONE_PARALLEL` | 1, 387.035 | 2 (597 și 717 credite) | 194 / 0 | 0 | 0 | 0 / 0 | 353 în 43 s | 1,04 s | 48,8 MB |

  Fișiere: `experiments/results/E23_local_match_sequential.json`, `E23_local_match_zone_parallel.json` (contoare, cereri și latență pe rută, resurse). Niciun avertisment în log.
- **Singura cerere răspunsă cu 400** în fiecare meci este cea prin care botul află limita de durată a contractelor: o cerere cu durată peste limita de validare a serverului, refuzată înainte de orice plată, al cărei mesaj de eroare numește limita.
- **Latența scrierilor** (local, deci fără valoare pentru producție): p95 între 8 și 13 ms pe rutele de scriere, maxim 13 ms.
- **În simulator:** timpul de procesor al unui turneu, vârful de memorie al proceselor și timpii de decizie se scriu la fiecare rulare în [BENCHMARKS.md](BENCHMARKS.md), la metricile operaționale ale B1. Ordinul de mărime: câteva secunde de procesor pentru un joc cu 21 de boți, în jur de 50 MB per proces, câteva milisecunde per decizie.
- **Ce nu arată:** adversarii din meciurile locale sunt boții de referință, care rămân la aproximativ 100.000; scorurile celor două meciuri nu sunt comparabile între ele sau cu E21 (alte hărți de magazine câștigate, altă ordine a rundelor).

## E24 — Evaluarea pe jocuri, scenarii și adversari nefolosiți la dezvoltare (B3)

- **Ce s-a rulat:** strategia și configurația înghețate la commit-ul `b44c2f7`; patru turnee de câte 720 de jocuri, cu seed 20261206, o singură dată (`experiments/run_evaluation.sh`). Familiile de evaluare sunt în `config/holdout.toml`, adversarii de evaluare în `sim/opponents/holdout.py` ([SIMULATION.md](SIMULATION.md)). Tabelele complete, pe familii: [BENCHMARKS.md](BENCHMARKS.md), B3.
- **Rezultatul**, pentru strategia `adaptive`, pe toate familiile:

| Ce este nou | Locul 1 | Primii 3 | Primii 7 | DNQ | Rang mediu / median | Serii câștigate / în primii 7 |
|---|---|---|---|---|---|---|
| nimic (benchmarkul de dezvoltare al aceleiași strategii înghețate) | 35% | 61% | 82% | 0% | 4,2 / 2 | 46% / 83% |
| doar jocurile (alt seed) | 33% | 61% | 79% | 0% | 4,4 / 2 | 44% / 80% |
| scenariile | 52% | 83% | 93% | 1% | 2,6 / 1 | 76% / 97% |
| adversarii | 12% | 26% | 48% | 3% | 9,2 / 8 | 9% / 38% |
| scenariile și adversarii | 13% | 26% | 49% | 9% | 9,5 / 8 | 10% / 52% |

- **Ce arată, în ordinea importanței:**
  1. **Rezultatele de dezvoltare nu erau noroc de seed**: pe jocuri noi, cu aceleași scenarii și aceiași adversari, cifrele sunt aproape aceleași.
  2. **Pe scenarii noi, cu adversarii cunoscuți, botul merge mai bine decât în dezvoltare.** Singura familie slabă este `eval-everything` (totul departe de valorile implicite): primii 7 în 67% din jocuri, două jocuri fără magazin și unul terminat cu 0,00 din buget.
  3. **Împotriva adversarilor noi, avantajul scade mult.** Botul rămâne cel mai bun tip din câmp ca rang mediu (9,2, față de 10,3–11,6 pentru adversari; o echipă oarecare dintre 21 ar avea 11) și câștigă de două ori și jumătate mai des decât partea echitabilă, dar este în primii 7 doar în jumătate din jocuri. Portofoliul obținut la licitație scade la partea echitabilă (0,98, față de 1,57 în B1). Adversarii noi cheltuiesc 54–82% din buget pe magazine și le evaluează bine; benchmarkul de dezvoltare supraestima deci avantajul nostru la licitație. Ce rămâne este avantajul din operare: profitul pe client și tick este cu 7–14% peste al lor.
  4. **Patru defecte pe care scenariile și adversarii de dezvoltare nu le-au putut arăta:**
     - **Fără magazin într-o piață aglomerată.** În `eval-crowded` (0,7 magazine per echipă) contra adversarilor noi, botul a rămas fără magazin în 29 din 30 de jocuri. Ei plătesc până la 95% din buget când magazinele nu ajung; plafonul nostru, după rezerva de lucru, era de 70–77%, deci pierdeam fiecare rundă. Escaladarea opțională (E13, E20) ducea plafonul doar la 90% și fusese oprită, pentru că pe adversarii de dezvoltare nu prevenea nimic.
     - **Fără magazin la licitația paralelă, deși rămâneau magazine nevândute.** Cu mai multe runde deschise deodată puneam o singură ofertă decisivă; dacă era bătută, nu mai exista alta. Într-un joc din `eval-everything` am fost singura echipă fără magazin, cu 11 magazine rămase fără cumpărător.
     - **Faliment prin „preț pentru rating”.** Într-un joc de 1.000 de tick-uri, cu puțin numerar față de cerere și cu o țintă de servire mai strictă decât cea crezută (0,95 în loc de 0,8), botul a coborât prețul până aproape de cost ca să câștige rating, a vândut tot ce avea în fiecare tick, a fost penalizat pentru clienții neserviți, ratingul i-a căzut la minim și a terminat cu 207 credite. Adversarii slabi au terminat acel joc cu milioane.
     - **Marje mici și contracte scurte.** Unde prețul maxim acceptat de clienți e doar cu 37% peste prețul furnizorilor, contractele de 3 tick-uri (alese când banii nu ajung pentru cele lungi) costă pe unitate mai mult decât se poate încasa.
- **Ce înseamnă pentru metodă:** B3 rămâne publicat așa cum a ieșit. Reparațiile din E25 au fost construite pe aceste jocuri, care au devenit astfel date de dezvoltare; după ele, B3 nu mai este o evaluare a strategiei curente. Confirmarea de după reparații s-a făcut pe jocuri noi (alt seed), ceea ce verifică doar că nu ne-am potrivit pe un seed, nu și generalizarea la alți adversari.
- **Limite:** adversarii de evaluare vin de la același fel de autor ca cei de dezvoltare și au o bază comună, deci nu sunt opt echipe independente. Faptul că au scos la iveală patru defecte spune că un al treilea set ar mai putea scoate altele.

## E25 — Reparațiile de după evaluare

- **De la ce am pornit:** cele patru defecte din E24. Pentru fiecare am reluat jocul în care a apărut, pas cu pas, până la mecanism; reparația a fost apoi măsurată pereche (cu și fără ea, pe aceleași jocuri) în cele patru combinații din B3. Aceste jocuri sunt de acum date de dezvoltare.
- **Cele cinci schimbări**, fiecare cu comutatorul ei în `[strategy.adaptive]`:

| Schimbare | Mecanismul găsit | Ce face acum |
|---|---|---|
| Garda de stoc la prețul pentru rating (`rating_within_stock`) | Prețul coborât pentru rating cerea mai multă marfă decât era pe raft: aceeași marfă vândută mai ieftin, clienți neserviți, rating în scădere. Cu numerar puțin și un joc lung: faliment | Prețul coborât pentru rating nu trece sub cel la care cererea ar depăși marfa de pe raft. Același joc de 1.000 de tick-uri: de la 207 credite la locul 1 |
| Protecția primului magazin (`first_store_protection`) | Rivalii plăteau până la 95% din buget; plafonul nostru era 70–77% | Vezi „Cum a ajuns regula la forma ei” mai jos |
| Ofertă de siguranță la licitația paralelă (`parallel_safety_bids`) | O singură ofertă decisivă pe lot; bătută, nu mai rămânea nimic, deși existau runde fără niciun ofertant | Fără magazin și cu un DNQ posibil: o ofertă mică, timpurie, și pe a doua alegere |
| Limita după soldul rivalilor (`cap_at_rival_cash`) | Găsită în timpul reparațiilor: în ultima rundă eram singura echipă fără magazin și ofeream 88–98% din buget, deși niciun rival nu mai avea nici jumătate | Nicio ofertă peste soldul celui mai bogat rival care mai are loc de un magazin, plus un credit. Botul citește clasamentul înaintea fiecărei oferte decisive |
| Lungimea contractului după marjă (`margin_aware_duration`) | Cu bani puțini alegeam contracte de 3 tick-uri pentru toată cantitatea; unde clienții plătesc doar 37% peste prețul furnizorului, costul lor pe unitate depășește orice preț de vânzare | Lungimea la care unitățile plătibile × ce rămâne din prețul maxim după costul lor este cel mai mare. Cu setările documentate alege la fel ca înainte |

- **Cum a ajuns regula de protecție la forma ei.** Prima versiune ridica plafonul la 90% imediat ce rămâneau mai puține magazine decât echipe fără magazin și licita peste prețurile recente. Elimina rundele fără magazin contra adversarilor de evaluare, dar contra celor de dezvoltare, într-o piață aglomerată, plătea circa 80% din buget unde logica veche lua un magazin cu circa 60%, și cobora de pe locul mediu 2,9 pe 5,4. Urma unui asemenea joc a arătat de ce: după ce rivalii puternici își iau magazinul, prețurile scad (de la 68–88 de mii la 30 de mii în ultimele runde), deci răbdarea era acolo calea ieftină. Contra adversarilor de evaluare prețurile rămân la 95% până la capăt. Regula finală folosește exact acest semn: răbdarea se termină devreme doar dacă *toate* magazinele recente s-au vândut peste tot ce suntem dispuși să plătim; altfel, abia în ultimele trei runde. Versiunile intermediare (plafon ridicat imediat, marjă de 50% peste prețurile recente de la început, trecerea peste rezerve după prima ofertă pierdută la plafon) au fost măsurate și abandonate; codul lor nu a fost păstrat, deci cifrele lor de mai sus nu se pot reproduce din repository.
- **Ce am mai încercat și nu a contat:** nivelul de încredere al regulii (0,8, 0,9, 0,99 dau același rezultat; 0,5 lasă să scape câteva runde fără magazin); cota plafonului de valoare în scenariul cu buget de zece ori mai mare (0,5 e ușor mai bună contra adversarilor de evaluare, 0,25 contra celor de dezvoltare; a rămas 0,25).
- **Rezultate pe jocuri noi** (B5: seed 20261207, cod la commit-ul `f05b1dc`, patru turnee de câte 2.520 de jocuri, `experiments/run_confirmation.sh`; tabelele complete sunt în [BENCHMARKS.md](BENCHMARKS.md)). „Înghețată” este strategia evaluată în B3, adică toate cele cinci reparații oprite, pe aceleași jocuri:

| Scenarii | Adversari | Fără magazin: reparată / înghețată | Rang mediu | Primii 7 | Serii în primii 7 | Serii cu un DNQ | Cu cât ajunge mai jos strategia înghețată, în același joc |
|---|---|---|---|---|---|---|---|
| de dezvoltare | de dezvoltare | 0 / 0 din 360 | 4,3 / 4,2 | 79% / 79% | 82% / 82% | 0% / 0% | −0,03 ± 0,11 locuri |
| de evaluare | de dezvoltare | 0 / 0 din 360 | 2,4 / 2,3 | 95% / 96% | 99% / 99% | 0% / 0% | −0,04 ± 0,11 |
| de dezvoltare | de evaluare | 0 / 9 din 360 | 8,5 / 8,7 | 48% / 49% | 51% / 48% | 0% / 6% | +0,19 ± 0,33 |
| de evaluare | de evaluare | 3 / 31 din 360 | 9,0 / 10,1 | 52% / 48% | 52% / 44% | 2% / 12% | +1,02 ± 0,37 |

- **Ce se confirmă pe jocuri noi:**
  1. **Rundele fără magazin aproape dispar.** Contra adversarilor de evaluare: 3 din 720 de jocuri, față de 40 din 720 fără reparații. În piața aglomerată (`eval-crowded`) contra lor: 0 din 30, față de 26 din 30; rang mediu 7,3 față de 16,4; serii în primii 7: 90% față de 0%. Cele trei jocuri rămase sunt toate în `eval-everything`.
  2. **Limita după soldul rivalilor** are efect semnificativ: fără ea botul ajunge cu 0,60 ± 0,25 locuri mai jos pe scenariile de dezvoltare contra adversarilor de evaluare (mai slab în 73 de jocuri, mai bine în 39). În `scarce`: rang mediu 13,1 în loc de 6,4 și 98% din buget plătit în loc de 40%.
  3. **Lungimea contractului după marjă** are un efect mic, în aceeași direcție în toate cele patru combinații: fără ea botul iese mai slab în 226 de jocuri și mai bine în 151, din 1.440; diferența de rang rămâne sub 0,05 locuri.
- **Ce nu se confirmă:**
  - **Garda de stoc** nu are efect măsurabil pe aceste jocuri: fără ea botul iese mai bine în 118 jocuri și mai slab în 102, din 1.440, cu diferențe de rang între −0,01 și +0,02. Situația pentru care a fost făcută (E24: preț coborât pentru rating cu raftul gol, joc lung, numerar puțin) nu a apărut în ele, deci B5 nici nu o confirmă, nici nu o infirmă. Rămâne pornită pentru că repară un faliment observat și nu are un cost măsurabil.
  - **Reparațiile nu fac botul mai bun în medie.** Contra adversarilor de dezvoltare diferențele sunt în zgomot. Contra celor de evaluare botul rămâne în primii 7 în circa jumătate din jocuri (48% și 52%). Ce s-a schimbat este coada rezultatelor: rundele fără magazin și seriile compromise de ele.
- **Ce costă protecția primului magazin** (toate pe jocurile noi):
  - **Penurie cu licitație paralelă, contra adversarilor de evaluare** (`scarce-parallel`): botul plătește 90% din buget, față de 55%, și este în primii 7 în 30% din jocuri, față de 60%. Fără protecție rămâne însă fără magazin în 7 jocuri din 30 și are un DNQ în jumătate din serii. Ca serii în primii 7, rezultatul este același (40%).
  - **Piață aglomerată, contra adversarilor de dezvoltare** (`eval-crowded`): rang mediu 3,6 față de 2,9. Reluat cu jocurile păstrate (`experiments/results/E25_crowded_market_protection_cost.json`): din 30 de jocuri, 6 ies mai slab cu protecția, 4 mai bine, 20 identic; diferența de rang este 0,73 ± 0,70. Toate jocurile care diferă au licitație paralelă. Urma unuia dintre ele arată că oferta decisivă a mers în ambele cazuri la cel mai bun magazin al lotului; ofertele timpurii diferite au mutat rivalii între runde, iar cu protecția botul a fost depășit cu 830 de credite și a rămas cu a doua alegere, câștigată prin oferta timpurie. Nu am reglat nimic pe aceste jocuri.
  - **Un joc terminat cu scor zero** (`eval-everything`, adversari de evaluare: 33 de echipe, 26 de magazine, 1.000 de tick-uri). Adversarii plăteau 95% din buget pe fiecare magazin. Familia conține și trei copii ale strategiei noastre: una a luat un magazin cu 98% din buget, oferta egală a botului a pierdut, iar în runda următoare botul a oferit tot numerarul, a câștigat și nu a mai avut cu ce cumpăra marfă. Ultimele trei magazine s-au vândut apoi tot cu 95%: rămânând la 98%, botul ar fi luat unul dintre ele și ar fi păstrat 2% pentru marfă. Escaladarea la tot numerarul a venit deci din concurența cu echipe care licitează ca noi. Runda este clasificată, cu scor 0; fără magazin ar fi rămas cu bugetul ca scor, dar sub toate echipele clasificate. Comutatorul este `first_store_all_in`. O regulă mai strânsă (tot numerarul doar la ultima șansă) nu a fost încercată: ar fi însemnat reglaj pe jocurile de confirmare.
- **Limite:**
  - Reparațiile au fost construite pe scenariile și adversarii din B3. B5 arată doar că țin pe alte jocuri de același fel.
  - Pentru costurile de mai sus am privit joc cu joc două familii din B5 și nu am schimbat nimic după aceea. Orice reglaj făcut de acum pe aceste jocuri are nevoie de un seed nou pentru confirmare.
  - Protecția nu poate garanta un magazin: dacă un rival oferă tot bugetul la deschiderea rundei înaintea noastră, câștigă el. Într-o piață aglomerată, contra unor rivali care plătesc aproape tot, magazinul obținut costă în medie 90–97% din buget pe jocurile de confirmare, deci scorul rundei este mic.
  - Limita după soldul rivalilor depinde de un clasament complet în timpul licitației. Pe serverul local `GET /leaderboard` răspunde în orice fază (E26); pe cel de concurs nu am verificat. Dacă lipsește, botul licitează ca fără ea.

## E26 — Serverul local, după reparații

- **Ce s-a rulat**, cu codul de la commit-ul `f05b1dc`: testele de integrare (2 din 2) și patru meciuri de 50 de tick-uri prin `experiments/local_match.py`, cu harta Default și 3 boți de referință.

| Rulare | Loc și scor | Magazine | Acțiuni trimise / eșuate | Termene ratate | Scrieri incerte | Erori de strategie / preluări | Erori de transport | Întrerupător deschis | Procesor, memorie |
|---|---|---|---|---|---|---|---|---|---|
| `SEQUENTIAL`, tick 500 ms | 1, 701.996 | 2 (598 și 718 credite) | 228 / 0 | 0 | 0 | 0 / 0 | 0 | 0 | 1,28 s, 48 MB |
| `ZONE_PARALLEL`, tick 500 ms | 1, 342.493 | 2 (597 și 717) | 223 / 0 | 0 | 0 | 0 / 0 | 0 | 0 | 1,10 s, 48 MB |
| rețea 150 ± 100 ms, 3% conexiuni tăiate, tick 2 s (ca în E17) | 1, 671.756 | 2 | 237 / 0 | 0 | 0 | 0 / 0 | 2, reluate | 0 | 2,52 s, 48 MB |
| aceeași rețea, tick 500 ms | 1, 465.186 | 2 | 75 / 105 | 0 | 73 | 0 / 0 | 179 | de 9 ori | 2,28 s, 49 MB |

  Fișiere: `experiments/results/E26_local_match_*.json`.
- **Ce arată:**
  - Codul reparat merge prin tot lanțul real, în ambele moduri de licitație. Citirea clasamentului înaintea ofertei decisive funcționează (54 și 38 de citiri în primele două meciuri).
  - Cu tick-uri de 2 s, rețeaua degradată din E17 nu costă nicio acțiune; p95 la `POST /contracts` este 245 ms (244 atunci).
  - Cu tick-uri de 500 ms, aceeași rețea depășește fereastra de decizie (300 ms): cele mai multe scrieri rămân fără răspuns până la termen. Botul nu retrimite nicio plată, întrerupătorul de circuit se deschide și se închide la loc, iar meciul se termină tot pe locul 1 contra boților de referință. Este o limită a rețelei, nu ceva ce botul poate repara.
- **O confuzie de evitat:** prima rulare cu rețea degradată a fost făcută din greșeală cu tick-uri de 500 ms și părea o regresie față de E17 (care a folosit 2 s). Reluată cu aceeași comandă ca E17, a dat rezultatul din rândul al treilea.
- **Ce nu arată:** nimic despre adversari care licitează serios pe serverul real (boții de referință nu o fac) și nimic despre serverul de concurs.

## E27 — Limite de trafic mult sub cele documentate

- **De ce:** limitele de trafic ale serverului de concurs sunt cunoscute doar din `application.yml` (1.000 de cereri și 100 de scrieri pe secundă per echipă), iar comentariul de acolo spune că sunt valori de pornire. Întrebarea: ce face botul dacă sunt mult mai mici.
- **Ce s-a rulat:** un al doilea server local pe portul 8081, pornit cu 10 cereri și 2 scrieri pe secundă (de 100 și de 50 de ori sub valorile documentate; rafala este dublul ratei). Limitele se dau prin variabile de mediu, deci fișierele organizatorilor rămân neatinse. Două meciuri de 50 de tick-uri, harta Default, 3 boți de referință, codul de la commit-ul `18becbe`, serverul în versiunea de după modificarea organizatorilor din 4 decembrie:

```bash
SECURITY_REQUESTS_PER_SECOND=10 SECURITY_MUTATIONS_PER_SECOND=2 SERVER_PORT=8081 MANAGEMENT_SERVER_PORT=8081 mvn -f ../game-server/pom.xml spring-boot:run -Dspring-boot.run.profiles=local
```

```bash
SPICEBOT_TEST_URL=http://127.0.0.1:8081 uv run python experiments/local_match.py --rivals 3 --ticks 50 --tick-ms 2000 --round-s 2 --playbot-contract-dur 5 --playbot <cale către playbot>
```

| Rulare | Loc și scor | Acțiuni trimise / respinse după reîncercări / abandonate la termen | Comenzi reușite | Prețuri reușite | Anulări reușite | Răspunsuri `429` | Scrieri incerte | Întrerupător deschis | Erori de strategie | Oferte acceptate |
|---|---|---|---|---|---|---|---|---|---|---|
| tick de 2 s | 1, 551.774 | 198 / 47 / 75 | 120 din 165 | 39 din 61 | 39 din 94 | 120 | 0 | 0 | 0 | 2 din 2 |
| tick de 500 ms | 1, 272.591 | 54 / 35 / 157 | 44 din 131 | 10 din 92 | 0 din 23 | 43 | 0 | 0 | 0 | 2 din 2 |
| reper: limite normale, tick de 500 ms (E28) | 1, 758.480 | 270 / 0 / 0 | 122 din 122 | 37 din 37 | 111 din 111 | 0 | 0 | 0 | 0 | 2 din 2 |

  Fișiere: `experiments/results/E27_tight_limits_2s_ticks.json`, `E27_tight_limits_500ms_ticks.json`.
- **Ce arată:**
  - Botul nu se blochează și nu intră într-o buclă de reîncercări. La fiecare `429` oprește bugetul vizat pe durata cerută de server și își reduce rata proprie (de la 30 la circa 4 scrieri pe secundă). Nicio plată nu a fost retrimisă fără confirmare, întrerupătorul de circuit nu s-a deschis, iar ofertele decisive de la licitație au ajuns amândouă.
  - Ce trece este cât permite bugetul serverului: circa 60% din acțiuni la tick-uri de 2 s (4 scrieri permise pe tick), circa 20% la 500 ms. Scorul scade pe măsură. Meciurile nu au aceleași magazine, deci comparația de scor cu reperul este orientativă.
- **Limită găsită și lăsată așa:** când bugetul de scrieri nu ajunge, botul nu alege ce trimite după valoare. Acțiunile unei decizii pleacă împreună, iar cele care nu mai încap în tick sunt abandonate; la 500 ms au trecut 10 actualizări de preț din 92. O ordine de prioritate (întâi comenzile, apoi prețurile, anulările la urmă) ar fi firească, dar nu am măsurat-o, iar limite de 50 de ori sub cele documentate sunt puțin probabile.
- **Ce nu arată:** limitele reale de concurs; comportamentul cu 20 de echipe conectate deodată; limita de autentificări per IP, comună tuturor echipelor din aceeași rețea.
- **Pe drum:** `experiments/local_match.py` îi transmitea botului și variabila `SPICEBOT_TEST_URL`, pe care configurarea botului o refuza ca necunoscută, deci scriptul nu putea fi îndreptat spre alt server. Reparat în script; în plus, configurarea acceptă acum cele două variabile ale uneltelor locale (`SPICEBOT_TEST_URL`, `SPICEBOT_TEST_ADMIN_SECRET`), ca un terminal pregătit pentru un meci de probă să nu oprească botul la pornire.

## E28 — Modificarea organizatorilor din 4 decembrie: magazinele fiecărei zone în `GET /game/state`

- **Ce au schimbat organizatorii** (`git fetch upstream`: commit-urile `82f6e7e` și `1144c9b`; 3 fișiere, 7 linii adăugate, 4 șterse): `GET /game/state` întoarce acum, pentru fiecare zonă, `storeIds`, lista magazinelor care o servesc, cu id-urile din `stores[].id`. README-ul și manualul lor documentează câmpul. Nicio regulă, formulă, limită, temporizare sau alt endpoint nu s-a schimbat.
- **Ce însemna pentru bot:** pe o hartă fără geometrie, cum e harta Default, botul afla zonele unui magazin abia când îi venea rândul la licitație (E18). Cu noul câmp, toată harta se știe din lobby. Fără adaptare nu se strica nimic, pentru că parserul ignoră câmpurile necunoscute (verificat), dar botul ar fi licitat cu informație parțială, în timp ce rivalii pot vedea tot.
- **Ce am schimbat** (commit `18becbe`): 47 de linii în 4 fișiere sursă din 50 (citirea câmpului, oglinda stării, raportul `smoke`, plus cele două variabile ale uneltelor locale din E27), 7 teste noi și un răspuns real înregistrat de pe serverul reconstruit. Strategia, simulatorul, adversarii și configurarea strategiei sunt neschimbate: strategia știa deja să lucreze și cu harta cunoscută, și cu una dezvăluită rundă cu rundă.
- **Reguli de prudență:** listele se folosesc doar dacă fiecare zonă o are pe a ei și fiecare magazin listat apare în același răspuns. Un magazin pe care nu-l listează nicio zonă rămâne „necunoscut”, nu „fără clienți”. Pe un server care nu publică listele, botul învață ca înainte.
- **Verificat pe serverul local reconstruit din codul nou al organizatorilor:**
  - Răspunsul real, harta Default: 8 zone, 24 de magazine, 29 de apartenențe; toate magazinele sunt listate, 5 dintre ele în câte două zone. Păstrat ca `tests/fixtures/game_state_zone_stores.json`.
  - Testele de integrare: 2 din 2, acum și cu verificarea că botul cunoaște toată harta înaintea primei runde, pe o hartă încărcată fără geometrie.
  - Două meciuri de 50 de tick-uri (harta Default, 3 boți de referință, tick de 500 ms):

| Rulare | Loc și scor | Zone cunoscute la descoperire, în lobby | Magazine cumpărate | Acțiuni trimise / respinse | Termene ratate | Scrieri incerte | Erori de strategie | Procesor, memorie |
|---|---|---|---|---|---|---|---|---|
| `SEQUENTIAL` | 1, 758.480 | 24 din 24 de magazine | Malachite Salt Shop (597 de credite), Badlands Spice Vault (717) | 270 / 0 | 0 | 0 | 0 | 1,35 s, 48 MB |
| `ZONE_PARALLEL` | 1, 470.778 | 24 din 24 | Addax Dry Goods (718), Creosote Dry Goods (862) | 300 / 0 | 0 | 0 | 0 | 1,14 s, 48 MB |

    Toate cele patru magazine cumpărate servesc câte două zone; pe hartă sunt cinci asemenea magazine din 24. Fișiere: `experiments/results/E28_local_match_sequential.json`, `E28_local_match_zone_parallel.json`.
- **Simulatorul dă aceleași rezultate:** B1 reluat pe codul adaptat (commit `18becbe`), comparat cu cel publicat (commit `f05b1dc`): 4.608 valori din rezumat comparate, 0 diferențe, 720 de jocuri. Fișier: `experiments/results/E28_B1_replay_after_upstream_change.json`. Benchmark-urile nu trebuie deci rulate din nou.
- **Efectul așteptat:** simulatorul avea deja ambele situații, în familii care diferă doar prin asta (B1, strategia folosită, adversarii de dezvoltare; nu sunt aceleași jocuri, deci comparația nu este pe perechi):

| Zonele magazinelor | Locul 1 | Primii 3 | Primii 7 | Rang mediu | Portofoliu | Plătit pe magazine |
|---|---|---|---|---|---|---|
| cunoscute de la început (`organizers`; serverul actual) | 73% | 90% | 100% | 1,6 | 1,93 | 36% din buget |
| aflate rundă cu rundă (`blind`; harta Default până la modificare) | 30% | 70% | 87% | 3,4 | 1,40 | 44% din buget |

- **Ce nu arată:**
  - Câștigul din tabel este față de adversarii noștri de dezvoltare, care în simulator primesc aceeași informație. Rivalii reali o primesc și ei; cât de bine o folosesc nu știm.
  - Nu știm ce versiune va rula serverul de concurs. Botul merge cu ambele; `make smoke` spune care este (`zone_stores_published`).
  - Boții de referință din meciurile locale nu licitează serios, deci alegerea magazinelor nu a fost pusă la încercare acolo.
- **De reținut:** organizatorii au schimbat serverul între kickoff și concurs. Înaintea fiecărei runde: `git fetch upstream` și citite diferențele ([PRODUCTION_CHECKLIST.md](PRODUCTION_CHECKLIST.md)).

## E29 — Ce simulare seamănă cel mai mult cu concursul; campania paralelă a arenei, pusă la încercare

- **Întrebarea:** pe branch-ul `arena` (coleg, 5 decembrie) există o aplicație care joacă meciuri 1:1 pe serverul organizatorilor, cu fiecare bot ca proces separat, și o „campanie” care rulează mai multe asemenea meciuri deodată. Care dintre ce avem este cel mai aproape de un test dur, ca la concurs?
- **Ce am comparat:**

| | Simulatorul nostru (`spicebot benchmark`, „turneu rapid” în arenă) | `experiments/local_match.py` | Meciul real al arenei (`arena/live.py`) |
|---|---|---|---|
| Regulile jocului | portul nostru al serverului | serverul organizatorilor | serverul organizatorilor |
| Botul nostru | doar logica de decizie | punctul real de intrare (HTTP, SSE, ceas) | runtime-ul real (HTTP, SSE, ceas) |
| Adversari | 36, în același proces | botul de referință al organizatorilor | aceiași 36, fiecare ca proces separat, prin același runtime |
| Licitația | model pe ferestre de polling; toate ofertele din ultima clipă ajung la timp | reală, dar fără adversari care licitează serios | reală: concurență, cooldown, termene |
| Jocuri identice pentru două variante | da | nu | nu (ordinea magazinelor o alege serverul) |
| Viteză | un joc de 1.800 de tick-uri în 22 s pe un nucleu | timp real | timp real |

- **Alegerea:** meciul real al arenei este cel mai apropiat de concurs și devine banca de probă. Boții de referință din `local_match.py` nu sunt adversari (în E26 termină cu 100.000 sau DNQ). Simulatorul rămâne instrumentul pentru comparații pe perechi, acum cu tick-ul verificat pe meciuri reale întregi (E30).
- **Campania arenei, așa cum este scrisă** (`arena/campaign.py`), pe MacBook-ul cu 12 nuclee: 5 meciuri × 7–8 echipe la tick de 1 s și 4 meciuri × 20 de echipe la 500 ms s-au încheiat fără termene ratate, cu tick-uri regulate (la 500 ms: mediana 500–503 ms, cel mai lung 705 ms). Problemele au apărut la jocuri lungi cu meciuri care pornesc pe parcurs (campania `concurs-a`, 6 meciuri deodată, 20 de echipe fiecare, jocuri de 1.800 de tick-uri):
  - când pornea un meci pe alt server (20 de procese de bot lansate în aceeași clipă), tick-urile jocurilor aflate în desfășurare veneau la 750–1.230 ms în loc de 500. În cele două jocuri verificate linie cu linie (16 tick-uri întârziate), 15 cad la 1–2 secunde după ce campania a pornit un alt meci, iar unul este ultimul tick al jocului, când serverul arhivează rezultatele. În total: 65 de tick-uri din 23.700, toate în cele zece jocuri de 1.800 de tick-uri (între 1 și 14 pe joc);
  - în acele momente cererile unor boți au expirat (`uncertain_writes`): la adversari în 9 jocuri, iar într-un joc la botul nostru (4 scrieri), joc pe care l-am scos din medii;
  - campania arenei nu verifică nimic din toate acestea, numără cu zero termene ratate un bot oprit înainte să-și scrie raportul, scrie același fișier din mai multe fire și pornește serverele cu `java` din PATH (aici JDK 24, iar jar-ul cere 25: serverul se oprește la pornire cu `UnsupportedClassVersionError`) și cu JIT-ul și colectorul schimbate.
- **Ce am făcut:** `arena/lab.py`, o campanie peste același meci real: alege un Java care poate rula jar-ul, pornește boții eșalonat și sub prioritatea serverelor, ține o fișă de sănătate per joc și folosește un joc doar dacă reconstituirea lui dă exact cifrele serverului (E30). Detalii în [arena/README.md](../arena/README.md).
- **Limitări:** după modificare, tick-urile întârziate nu au fost încă numărate pe o campanie la fel de lungă (prima campanie cu pornirile eșalonate este `concurs-b`, E33). Pe o mașină cu mai puțină memorie, efectul descris este probabil mai mare.

## E30 — Radiografia: fiecare meci real reconstituit din jurnalul serverului

- **Ce face:** serverul organizatorilor scrie în jurnal fiecare ofertă, adjudecare, contract și anulare și totalurile fiecărui tick; pornit cu `--logging.level.com.hackathon.retail.service.PricingService=DEBUG`, scrie și fiecare schimbare de preț. Liniile apar în ordinea în care acțiunile au luat lock-ul jocului. `arena/xray.py` rejoacă jocul din aceste linii prin `rules/engine.py` și obține, pentru fiecare magazin al fiecărei echipe și fiecare tick: preț, stoc, livrări, clienți, cerere, vânzări, rating.
- **Verificare:** totalurile fiecărui tick (livrat, activat, expirat, vândut, venit) și rândurile finale ale fiecărei echipe (scor, sold, venit, valoarea stocului, valoarea contractelor) trebuie să fie identice cu ale serverului.
- **Rezultat:** în campania `concurs-a`, **34 de jocuri din 34 reconstituite exact**: 23.700 de tick-uri, 608 rânduri finale de echipă, hărți de 24 și de 60 de magazine, 8 și 20 de echipe, licitație secvențială și paralelă, jocuri de 50, 300 și 1.800 de tick-uri. Până acum motorul era verificat pe un singur joc de 40 de tick-uri cu acțiuni scrise de mână (E2).
- **Ce nu acoperă:** licitația simulatorului (`sim/auction.py`) nu este verificată de radiografie; ea reconstituie licitația reală, nu o compară cu modelul.

## E31 — Campania `concurs-a`: unde pierde SpiceBot, pe serverul real

- **Ce am rulat:** 34 de meciuri reale (`arena/plans/competition.json`), șase deodată, SpiceBot nemodificat contra adversarilor de evaluare, provocatorilor arenei și celor mai buni cinci adversari de dezvoltare. Șapte scenarii: formatul din exemplul organizatorilor (README, secțiunea 3: 1.800 de tick-uri la 500 ms, runde de licitație de 2 s) cu lungimea neanunțată și anunțată, 300 de tick-uri, cinci copii ale SpiceBot în câmp, licitație paralelă, harta Default cu 20 de echipe, presetarea locală (8 echipe, 50 de tick-uri). 33 de jocuri folosite, unul scos (E29).
- **Rezultat** (raport: `experiments/results/E31_concurs-a_report.md`):

| Scenariu | Jocuri | Locurile SpiceBot | Primii 7 |
|---|---|---|---|
| 1.800 de tick-uri | 5 | 4, 12, 3, 3, 8 | 60% |
| 1.800, lungime anunțată | 4 | 11, 4, 6, 2 | 75% |
| 300 de tick-uri | 6 | 9, 2, 2, 1, 19, 2 | 67% |
| 300, cu cinci copii ale SpiceBot | 4 | 11, 1, 1, 19 | 50% |
| 300, licitație paralelă | 4 | 8, 9, 16, 3 | 25% |
| 300, harta Default cu 20 de echipe | 4 | 12, 13, 8, 6 | 25% |
| 50, presetarea locală (8 echipe) | 6 | 8, 1, 3, 5, 1, 4 | 83% |
| **Toate** | 33 | loc mediu 6,6 ± 1,8 | **58%**; locul 1 în 15% |

- **De unde vine diferența față de cel mai bun rival** (medie pe joc; suma celor trei este diferența): −887 de mii de credite = +21 de mii din licitație (SpiceBot plătește mai puțin) **− 836 de mii din portofoliu** (mai puțini clienți) − 72 de mii din eficiență. Portofoliul explică 94%.
- **Operarea este la nivelul celor mai buni:** profit per client și tick 10,07 față de 9,91 la cel mai bun rival; preț mediu 40,0 față de 40,0; cost per unitate primită 22,19 față de 22,23 (23,01 media rivalilor); cerere servită 100%; primul tick cu vânzări 2.
- **Licitația nu este:**
  - clienți la primul tick: 330, față de 460 la cel mai bun rival;
  - plătit la licitație: 35 de mii, față de 56 de mii;
  - într-o licitație de 60 de magazine SpiceBot face în medie **3 oferte**, iar prima vine după ce au trecut **61–73% din runde** (pragul de calitate de 0,85 față de cel mai bun magazin rămas îl ține pe margine);
  - ofertele sunt sub ce plătește piața, din cauza plafonului (35% din numerar pentru primul magazin, 25% din rest pentru al doilea, ambele înmulțite cu calitatea magazinului): în `concurs-a-m005` a oferit 18.989 pentru un magazin cu 405 clienți, vândut cu 32.263; în `concurs-a-m006` a rămas cu un singur magazin (97 de clienți, 34.020) și 66 de mii necheltuite, după o singură ofertă pentru al doilea: 10.657, la un magazin vândut cu 37.422;
  - cu copii ale lui în câmp, ofertele sunt identice la credit și câștigă cea sosită prima (`concurs-a-m004`: trei oferte refuzate cu `BID_TOO_LOW` la exact suma cu care a câștigat o copie: 31.100, 15.592 și 30.025);
  - **retrospectiv** (cea mai bună pereche de magazine plătibilă din buget, la prețurile la care s-a închis fiecare rundă): 717 clienți posibili, obținuți 330, adică 46%; cel mai bun rival obține 64% din ce îi era posibil. Corelația dintre această cotă și locul final al SpiceBot: −0,68.
- **Jocurile lungi au în plus o pierdere de preț:** în `concurs-a-m001`, un magazin ajuns la ratingul maxim a vândut la 35–36 de la tick-ul 300 până după tick-ul 1.200, lângă patru rivali cu preț mediu între 37 și 41. Botul află prețul rivalilor din mișcarea propriului rating; la plafon ratingul nu se mai mișcă și rămâne în vigoare ultima estimare, luată cât toți tăiau prețurile ca să urce.
- **Nicio ofertă a SpiceBot nu a ajuns după termen** (136 de oferte: 95 acceptate, 39 `BID_TOO_LOW`, 2 `STORE_LIMIT_REACHED`). În cele 33 de jocuri folosite: 0 acțiuni respinse, 0 termene ratate, 0 erori de strategie. În jocul scos din medii (`concurs-a-m016`), în timpul unei întârzieri a serverului: două schimbări de preț fără răspuns (`ReadTimeout`), patru scrieri incerte și un contract respins pentru sold insuficient.
- **Limitări:** 4–6 jocuri pe scenariu, deci intervalele sunt largi (loc mediu ± 3 până la ± 8 pe scenariu); adversarii sunt tot ai noștri; jocurile nu sunt perechi. Descompunerea și licitația retrospectivă sunt exacte pentru fiecare joc în parte; ce s-ar fi întâmplat dacă SpiceBot licita altfel se măsoară în E32.

## E32 — Cât costă plafonul de ofertă: dueluri pe aceleași jocuri

- **De ce ar conta:** un client aduce circa 10 credite pe tick: 3.000 într-un joc de 300 de tick-uri, 18.000 într-unul de 1.800. Tot bugetul (100.000) valorează cât 5–30 de clienți, iar scorurile finale sunt de 1–2 milioane la 300 de tick-uri și de 3–11 milioane la 1.800. Banii rămași după licitație nu mai cumpără nimic; clienții pierduți sunt pierduți tot jocul. Plafoanele de 35% și 25% au fost calibrate pe jocuri de 50–600 de tick-uri contra adversarilor de dezvoltare (E19).
- **Ce am măsurat** (pe Mac mini, 10 nuclee): fiecare joc jucat de două ori în simulator, o dată cu fiecare variantă pe același loc (`arena/duel.py`); câmp de 19 adversari (8 de evaluare, 6 provocatori, 5 de dezvoltare), hartă generată pentru 20 de echipe, dacă nu se spune altfel. Rezultate: `experiments/results/E32_duels_mac_mini.json`, `E32_S1_long_1800_variants.md`.
- **Varianta de configurare** (`share_first = 0.6`, `share_next = 0.6`; nimic altceva schimbat) față de SpiceBot:

| Condiții | Jocuri pereche | Loc mediu | Primii 7 | Scor |
|---|---|---|---|---|
| 50 de tick-uri, harta Default, 8 echipe | 80 | 3,10 → 2,99 | 100% → 100% | +3,1% ± 3,9% |
| 50 de tick-uri | 60 | 3,18 → 2,98 | 90% → 87% | +4,2% ± 4,0% |
| 150 | 60 | 6,78 → 4,33 | 63% → 82% | +10,9% ± 5,7% |
| 300 | 80 | 7,03 → 3,98 | 61% → 86% | +20,0% ± 5,7% |
| 300, cinci copii ale SpiceBot în câmp | 60 | 10,58 → 5,68 | 38% → 63% | +31,3% ± 11,9% |
| 300, licitație paralelă | 60 | 10,17 → 5,45 | 38% → 78% | +40,1% ± 12,1% |
| 300, harta Default cu 20 de echipe | 60 | 11,10 → 4,03 | 27% → 88% | +59,5% ± 12,8% |
| 1.800 (`spicebot benchmark`, 21 de echipe) | 48 | 6,8 → 3,5 | 62% → 94% | +14,2 ± 4,1 bugete |

  La 1.800 de tick-uri, în serii de trei runde clasate ca la concurs: locul 1 în 50% din serii față de 12%, primii 3 în 81% față de 44%. Fără DNQ în vreo variantă. Cu plafoane de 90% rezultatul este mai slab decât cu 60% (+9,6 ± 5,0 bugete): primul magazin ia prea mult și al doilea rămâne slab.
- **Prototipul de licitație** (`arena/prototypes.py`, `prize_auction`: evaluează fiecare magazin după clienții pe care îi adaugă după ce rivalii își umplu locurile, țintește magazinele din vârful celor încă disponibile și oferă 40–70% din numerar cât are două locuri libere și până la tot restul pentru ultimul loc, sub plafonul de valoare al SpiceBot):

| Condiții | Jocuri pereche | Față de SpiceBot: loc mediu | Primii 7 | Scor |
|---|---|---|---|---|
| 50 de tick-uri, harta Default, 8 echipe | 80 | 2,88 → 2,54 | 100% → 100% | +4,8% ± 5,1% |
| 300 | 80 | 7,34 → 3,34 | 61% → 90% | +27,2% ± 9,3% |
| 300, cinci copii ale SpiceBot în câmp | 60 | 11,55 → 3,57 | 30% → 95% | +49,7% ± 11,6% |
| 1.800 | 30 | 5,60 → 3,43 | 63% → 90% | +20,7% ± 11,2% |

  Față de varianta de configurare, pe aceleași jocuri: +4,4% ± 5,8% la 300 de tick-uri (nedistins de zero), +9,4% ± 7,5% la 1.800 (loc mediu 2,93 → 1,97).
- **Ce nu a adus nimic:** prețul căutat prin încercări la plafonul de rating (`cap_surf`): +0,6% ± 2,2% la 1.800 de tick-uri. Urcă prețul mediu la plafon cu 2–4 credite, dar curba profitului e plată acolo, iar câteva tick-uri sub plafon anulează câștigul. Cazul din E31 (preț 35 lângă rivali la 39–40) există, dar este rar în simulator. `rating_weight = 0` este mult mai slab la 1.800 de tick-uri (−13,1 ± 3,7 bugete), `rating_weight = 1` este la fel ca valoarea actuală, 0,5.
- **Limitări:** licitația simulatorului este un model; adversarii sunt ai noștri, iar opt dintre ei (cei de evaluare) cheltuiesc 54–82% din buget, deci un câmp real mai zgârcit sau mai agresiv poate muta optimul; jocurile de 1.800 de tick-uri sunt puține (30–48 de perechi). La data măsurătorilor niciuna dintre variante nu era activă în bot; varianta de configurare a fost adoptată apoi (E35), prototipul nu.

## E33 — Cap la cap pe serverul real: prototipul, varianta 60/60 și SpiceBot în același meci (`concurs-b`)

- **Ce am rulat:** 20 de meciuri reale (`arena/plans/prototype.json`), cu trei boți ai noștri în fiecare: prototipul de licitație, SpiceBot cu plafoanele la 60% și SpiceBot nemodificat, contra a 17 adversari (5 în presetarea locală). Este și prima campanie cu pornirile eșalonate din `lab.py`.
- **Sănătatea campaniei:** 20 de jocuri din 20 reconstituite exact și folosite; 2 tick-uri întârziate din 10.980 în toată campania (în cele patru jocuri lungi: 1, 1, 0 și 0, față de 1–14, cu mediana 6, în cele zece jocuri lungi din `concurs-a`); scrieri incerte într-un singur joc, la doi adversari.
- **Locurile celor trei:**

| Scenariu | Prototip | SpiceBot 60/60 | SpiceBot |
|---|---|---|---|
| 300 de tick-uri (6 jocuri) | 1, 2, 12, 1, 1, 2 | 10, 4, 4, 5, 9, 3 | 18, 9, 20, 9, 14, 4 |
| 1.800 de tick-uri (4) | 1, 4, 9, 2 | 8, 12, 13, 6 | 9, 15, 7, 12 |
| 300, harta Default cu 20 de echipe (3) | 17, 4, 17 | 10, 7, 7 | 7, 14, 15 |
| 300, licitație paralelă (3) | 17, 19, 19 | 18, 16, 7 | 3, 13, 17 |
| 50, presetarea locală, 8 echipe (4) | 1, 2, 8, 6 | 4, 8, 7, 7 | 2, 4, 6, 4 |

- **Ce confirmă:** la licitația secvențială cu destule magazine, ordinea din simulator se păstrează pe serverul real: prototipul a terminat înaintea SpiceBot în 11 din 14 jocuri (300, 1.800 și 50 de tick-uri), cu 516 clienți la 300 de tick-uri față de 407 ai variantei 60/60 și 292 ai SpiceBot.
- **Ce a scos la iveală:**
  - pe harta cu magazine puține, prototipul a plătit 97.000 pentru un singur magazin în toate cele trei jocuri: regula lui „tot numerarul când primul magazin e în pericol” plătea tot, nu cât era nevoie. Reparat (v3): în acest caz decide protecția SpiceBot, cu plafoane de 60%. În simulator, pe această hartă, v3 față de varianta 60/60: +11,8% ± 4,8% (60 de jocuri pereche);
  - la licitația paralelă prototipul folosește logica SpiceBot, iar trei boți cu aceeași logică în același meci își iau magazinele unul altuia; niciunul nu iese bine. Licitația paralelă rămâne punctul slab (în `concurs-a`, SpiceBot singur: 8, 9, 16, 3);
  - la 50 de tick-uri varianta 60/60 a ieșit sub SpiceBot în toate cele patru jocuri (cu trei boți ai noștri din opt echipe). În simulator, singură în câmp, este neutră la această lungime (E32).
- **Limitări:** cu trei boți ai noștri în același meci, cifrele nu spun ce ar face fiecare singur (SpiceBot singur avea locul mediu 5,8 la 300 de tick-uri în `concurs-a`; aici, 12,3). Prototipul a fost schimbat în timpul campaniei: 16 jocuri cu v2 și ultimele 4 cu v3, deci campania nu măsoară v3. Raport: `experiments/results/E33_concurs-b_report.md`.

## E34 — Varianta de configurare, singură în meci, pe serverul real (`concurs-c`)

- **Ce am rulat:** scenariile și câmpul din E31, cu SpiceBot având doar `share_first = 0.6` și `share_next = 0.6` (`arena/plans/config60.json`): 29 de meciuri reale, 15 pe MacBook (șase deodată) și 14 pe Mac mini (patru deodată; Arch Linux aarch64, 10 nuclee, Temurin 25).
- **Sănătatea campaniei:** 29 de jocuri din 29 reconstituite exact și folosite, pe ambele mașini; 2 tick-uri întârziate din 14.671 (în cele cinci jocuri lungi: 1, 1, 0, 0, 0); nicio scriere incertă, niciun termen ratat la botul nostru.
- **Locuri, lângă cele ale SpiceBot nemodificat din E31** (aceleași scenarii și același câmp, alte jocuri):

| Scenariu | SpiceBot (E31) | SpiceBot cu plafoane de 60% |
|---|---|---|
| 1.800 de tick-uri | 4, 12, 3, 3, 8 | 3, 1, 1, 4, 2 |
| 300 de tick-uri | 9, 2, 2, 1, 19, 2 | 4, 1, 7, 4, 3, 1 |
| 300, cu cinci copii ale SpiceBot | 11, 1, 1, 19 | 13, 1, 3, 4 |
| 300, licitație paralelă | 8, 9, 16, 3 | 7, 5, 15, 16 |
| 300, harta Default cu 20 de echipe | 12, 13, 8, 6 | 1, 3, 5, 2 |
| 50, presetarea locală (8 echipe) | 8, 1, 3, 5, 1, 4 | 3, 1, 1, 5, 1, 3 |
| **Toate** (29 și 29 de jocuri) | loc mediu 6,7; locul 1 în 17%; primii 3 în 41%; **primii 7 în 55%**; scor 0,76 din al celui mai bun rival | loc mediu 4,1; locul 1 în 31%; primii 3 în 59%; **primii 7 în 90%**; scor 0,91 |

- **Ce se vede în radiografie:** clienți la primul tick 410 față de 330; plătit la licitație 60 de mii față de 36 de mii; cota din clienții posibili retrospectiv urcă de la 55% la 70% în jocurile lungi și de la 34% la 59% pe harta Default cu 20 de echipe. Niciun DNQ.
- **Ce nu se confirmă:** la licitația paralelă nu apare niciun câștig pe serverul real (patru jocuri de fiecare parte), deși în simulator varianta aduce +40%. Modelul licitației paralele din simulator trebuie luat cu rezervă, iar licitația paralelă rămâne formatul în care botul este la mijlocul clasamentului.
- **Limitări:** jocurile nu sunt perechi și sunt 4–6 pe scenariu, deci diferențele pe un singur scenariu pot fi întâmplare; direcția este aceeași în cinci scenarii din șase și coincide cu duelurile pe perechi din E32. Adversarii sunt ai noștri.
- **Stare:** aprobată și făcută pe 5 decembrie: `share_first = 0.6` și `share_next = 0.6` în `[strategy.adaptive]` din `config/defaults.toml` (E35). Strategia de bază, care este și rezerva la orice eroare, rămâne la 0,35 și 0,25. Rapoarte: `experiments/results/E34_concurs-c_report.md`, `E34_concurs-c-mini_report.md`.

## E35 — Plafoanele de 60% devin valoarea folosită: verificări după schimbare

- **Ce s-a schimbat** (aprobat pe 5 decembrie): `share_first = 0.6` și `share_next = 0.6` în `[strategy.adaptive]` din `config/defaults.toml`. Niciun fișier de cod al botului nu s-a schimbat. Strategia de bază rămâne la 0,35 și 0,25. Un test adaptat: cel care folosea `share_first` ca exemplu de cheie moștenită din tabela de bază.
- **Turnee pe perechi, pe un seed nefolosit până acum (20261209):** `current` = plafoanele noi, `vechi` = 35% și 25%, pe aceleași jocuri. Fișiere: `experiments/results/E35_dev_families_new_ceilings.md`, `E35_eval_families.md`.

| | Familiile de dezvoltare, adversarii de dezvoltare (360 de jocuri) | Familiile de evaluare, adversarii de evaluare (360 de jocuri) |
|---|---|---|
| Fără magazin (DNQ), nou / vechi | 0% / 0% (în `scarce-mirror`: 0% / 3%) | 0% / 0% (în `eval-everything`: 3% / 3%) |
| Primii 7 | 79% / 80% | **67% / 49%** |
| Loc mediu | 4,5 / 4,6 | **6,6 / 9,5** |
| Avere netă, în bugete (diferență pe perechi) | 18,0 / 16,0 (+2,1 ± 2,2) | 23,1 / 20,0 (+3,1 ± 1,5) |
| Serii de trei runde: în primii 7 / cu un DNQ | 84% și 0% / 84% și 1% | 80% și 1% / 53% și 1% |
| Plătit la licitație | 59% / 39% din buget | 52% / 33% |

- **Unde ajută:** contra adversarilor de evaluare aproape peste tot (`eval-poor`: loc mediu 5,8 față de 13,7; `eval-dear-goods`: 4,7 față de 13,2; `eval-tight-supply`: 4,5 față de 9,0; `eval-large-field`: 9,3 față de 14,1; `eval-slow-bids`: 4,1 față de 8,8) și la penurie contra celor de dezvoltare (`scarce`: 2,0 față de 3,5, locul 1 în 53% din jocuri față de 13%).
- **Unde costă:** `blind` (un server care nu publică zonele magazinelor; nu este cazul serverului actual, E28): loc mediu 3,4 față de 2,3. `organizers-parallel` contra adversarilor de dezvoltare: 2,2 față de 1,5. `eval-three-slots`: 7,7 față de 7,0. Contra adversarilor de dezvoltare, care plătesc puțin, rezultatul de ansamblu este neutru.
- **Riscul de DNQ nu a crescut** în niciuna dintre cele 24 de familii: 0 jocuri din 360 pe familiile de dezvoltare, un joc din 360 pe cele de evaluare, la fel ca înainte.
- **Control pe serverul real, cu configurarea livrată** (`control-60`: 3 meciuri, 20 de echipe, 300 de tick-uri, adversarii din E31): locurile 4, 1 și 4; oferte câștigătoare de 41–56 de mii pentru primul magazin (vechiul plafon era de circa 31 de mii), 64–70 de mii plătiți în total; 0 acțiuni respinse, 0 termene ratate, toate trei jocurile reconstituite exact. Raport: `experiments/results/E35_control_live_report.md`.
- **Teste:** toate testele unitare trec; auditul valorilor scrise în cod este neschimbat (schimbarea este în configurare).
- **Ce nu s-a făcut:** tabelele B1–B5 din [BENCHMARKS.md](BENCHMARKS.md) nu au fost regenerate și descriu strategia cu plafoanele vechi; nimic nu a rulat pe serverul de producție. Revenirea, dacă e nevoie între runde: `SPICEBOT_STRATEGY__ADAPTIVE__SHARE_FIRST=0.35` și `SPICEBOT_STRATEGY__ADAPTIVE__SHARE_NEXT=0.25` ([PRODUCTION_CHECKLIST.md](PRODUCTION_CHECKLIST.md)).

## E36 — La ce să ne așteptăm de la celelalte echipe: aceeași temă dată mai multor modele AI

- **De ce:** toate echipele lucrează cu un asistent AI, deci boții lor vor semăna cu ce propune un model când primește tema. Rivalii din arenă sunt scriși de noi; doar `claude_plan` și `gemini_plan` vin dintr-un plan primit de la un model.
- **Cum:** 16 rulări independente, fiecare doar cu materialul organizatorilor (copie curată a `upstream/main`, fără `spicebot/`), cu cerința de a descrie botul câștigător într-o schemă fixă. Trei cereri (`experiments/prompts/S1.txt`, `S2.txt`, `S3.txt`): grăbită (doar README și manual), temeinică (și sursa serverului) și „meta” (toți folosesc AI: proiectați botul care bate un asemenea teren). Modele: Claude Haiku (2), Sonnet (4), Opus (4), Fable (2) și GPT (`gpt-6-astra`, 4 rulări prin `codex`, actualizat pentru asta de la 0.135 la 0.174). Gemini lipsește: clientul `gemini` a fost instalat, dar autentificarea cu contul Google este refuzată de serviciu (clientul nu mai este acceptat pentru conturi individuale); ar merge doar cu o cheie API, la care am renunțat. Răspunsurile, aduse la schema comună: `experiments/results/E36_prompt_samples.json`; textul întreg al fiecăruia: `experiments/results/E36_answers/` (un fișier pe rulare, `<model>_<nr>_<cerere>.md`). Nimic nu a fost rulat sau scris de modele; sunt planuri, nu boți.
- **Ce propun** (tabelul complet: [BOT_MODELS.md](BOT_MODELS.md), secțiunea 3):

| Decizie | Claude (12) | GPT (4) |
|---|---|---|
| Două magazine | 12 | 3 |
| Plafon primul / al doilea magazin (mediana) | 42,5% / 25% din buget (20–55% și 15–45%) | 37,5% / 22,5% (35–40% și 0–30%) |
| Cheltuială totală așteptată (mediana) | 42,5%; peste 50% doar cele două rulări Fable (70% și 85%) | 35% |
| Valoarea magazinului = profitul pe tot jocul / preferă magazinele de două zone | 11 / 11 | 4 / 2 |
| Ofertă doar în ultimul moment / una devreme și una târziu / pas cu pas | 7 / 4 / 1 | 0 / 4 / 0 |
| Preț peste media zonei, la toleranța ratingului (+5…+8%) / la optimul de profit, oriunde ar fi media / sub medie | 8 / 3 / 1 | 1 / 3 / 0 |
| Contracte de durată maximă, reînnoite înainte de sfârșit | 12 | 4 |
| Cifre reglate pentru 50 de tick-uri | 10 (jocul lung presupus doar de Fable) | 0 (nu presupun o lungime) |
| În licitația paralelă, oferte pe mai multe runde ale lotului | 9 | 3 |

- **Concluzii:**
  - terenul probabil seamănă cu `gemini_plan` și `claude_plan` (două magazine, 40% / 25%, ultimul moment), nu cu `monopolist`; plafoanele noastre (60% / 60% în `adaptive`, 40–70% plus tot restul în `enhanced`) sunt peste ale lor;
  - aproape toți își calibrează licitația pentru 50 de tick-uri: într-un joc lung plătesc prea puțin, într-unul scurt `enhanced` plătește prea mult;
  - prețurile vor fi sus (15 din 16 la media zonei sau peste ea; 6 din 16 direct la optimul de profit, unde `monopolist` își pierde clienții): bine pentru un bot care stă chiar sub plafonul de rating;
  - **în paralel rivalii vor conduce mai multe runde deodată**, iar serverul dă runda următorului ofertant când liderul nu mai are loc (`FALLBACK`). Boții din arena noastră nu licitează așa (1 `FALLBACK` din 424 de magazine vândute în paralel în E31–E35), deci arena nu măsoară acest caz;
  - modelele mari găsesc singure contractele rulate, prețul de magazin închis și media zonei citită din rating: operarea nu va fi un avantaj mare.
- **Limite:** fără Gemini; o rulare pe celulă; planuri neimplementate. Trei dintre cele patru rulări GPT au citit materialul printr-o unealtă a lui `codex` (`node_repl`) pe care modul lui „doar citire” nu o acoperă: jurnalul nu arată ce fișiere au deschis; ele declară doar fișiere ale organizatorilor.

## E37 — `enhanced_v2`: licitația paralelă și al doilea magazin

- **De ce:** în meciurile live din E31–E35, `monopolist` și `shark` ne băteau în două locuri: al doilea magazin (13.700 pentru 178 de clienți la `adaptive`, față de 15.500 pentru 189 la `monopolist` și 18.200 pentru 229 la câștigători) și licitația paralelă (`adaptive` 60/60: locul 12,0 în 7 jocuri). În paralel apar de 2,5 ori mai multe magazine de peste 330 de clienți decât în secvențial (2,3 față de 0,9 pe joc), 36% din magazine nu primesc nicio ofertă, iar zone întregi s-au vândut cu 8.000–18.000.
- **Ce este:** strategia `enhanced_v2` (`src/spicebot/strategy/enhanced_v2.py`, `[strategy.enhanced_v2]`), aleasă cu `strategy.name`; **strategia folosită rămâne `adaptive`**. O rundă pe rând este licitația `prize_auction` (v1), care dă al doilea magazin prin bugetul pe două locuri. Pentru rundele deschise împreună are logică proprie, descrisă în [BOT_MODELS.md](BOT_MODELS.md), secțiunea 1.4. Magazinul este cel din `adaptive`.
- **Live, pe serverul oficial** (`arena/lab.py`; campaniile `v2-a`, `v2-b`, `v2-c`; planul `arena/plans/enhanced_v2.json`): 30 de meciuri de 300 de tick-uri cu 20 de echipe, în fiecare `enhanced_v2`, `prize_auction` (v1) și `adaptive` plus aceiași 17 rivali. Toate 30 reconstituite exact, niciunul exclus, 0 tick-uri întârziate din 8.970, 0 acțiuni respinse, 0 termene ratate, 0 căderi pe strategia de rezervă. Rapoarte: `experiments/results/E37_v2-a_report.md`, `E37_v2-b_report.md`, `E37_v2-c_report.md`.

| Licitație paralelă, 20 de meciuri | `enhanced_v2` | v1 (`prize_auction`) | `adaptive` (livrat) | `monopolist` | `shark` |
|---|---|---|---|---|---|
| Loc mediu | **4,0** | 9,2 | 9,7 | 11,0 | 12,2 |
| În primii 7 | **18 din 20** | 9 | 8 | 6 | 3 |
| Locul 1 | 5 | 0 | 1 | 1 | 0 |
| Clienți la început | 494 | 344 | 352 | 320 | 305 |
| Plătit la licitație | 89.700 | 63.600 | 68.600 | 56.000 | 60.800 |
| v2 înaintea lui, din 20 | | 17 | 16 | 17 | 19 |

  - Primul magazin al lui v2: 50.200 pentru 262 de clienți (a doua ofertă: 37.000). Al doilea: 39.500 pentru 232 (28.700). `adaptive`: 38.600 pentru 191 și 30.000 pentru 161.
  - Pe forme: prima formă (`v2-a`, 8 meciuri) locul 3,5; forma finală ca prototip (`v2-b`, 8) 5,1; strategia din `src` (`v2-c`, 4) 3,0. Împreună, forma finală: 4,4 în 12 meciuri, în primii 7 în 11.
  - Greșeli rămase: în 6 din 40 de cumpărări, un magazin sub 150 de clienți plătit cu circa 45.000.
- **Licitația secvențială, 10 meciuri din aceleași campanii:** v2 3,6, v1 3,0, `adaptive` 4,5. În 6 dintre ele v2 avea forma de început (mai jos); în celelalte 4 este aceeași logică cu v1, iar cei doi își iau magazinele unul altuia. Al doilea magazin: 235 de clienți (v2) și 253 (v1) pentru 41.000–46.000, față de 177 pentru 13.600 la `adaptive`.
- **Simulator, dueluri pe aceleași jocuri** (`experiments/results/E37_duels.md`):

| Duel | Jocuri | Rezultat |
|---|---|---|
| v2 față de `adaptive`, paralel, 300 de tick-uri | 60 | locul 2,90 față de 6,85; scor +18,5% ± 8,8% (cât pierde `adaptive`); 575 de clienți față de 404 |
| v2 față de `adaptive`, paralel, 50 de tick-uri, 8 echipe, harta Default | 80 | locul 1 în 80 din 80; `adaptive` −37,4% ± 1,7% |
| v2 față de v1, secvențial, 300 de tick-uri | 40 | identice |
| strategia din `src` față de prototip: secvențial, harta Default cu 20 de echipe, paralel | 40 + 40 + 40 | identice în 119 din 120; în paralel un joc diferă (în strategie, contorul de oferte pierdute al lui `adaptive` merge și după ofertele v2) |

- **Încercat și scos: oferta coborâtă spre prețul pieței în licitația secvențială.** Ideea: v1 oferă tot plafonul, deci plătește diferența până la a doua ofertă (10.000–13.000 live). Prima formă a lui v2 oferea 1,1 × cel mai scump dintre ultimele 5 magazine vândute, urcând spre plafon când magazinul nu avea înlocuitor. În simulator, cinci dueluri față de v1, toate în marja de zgomot (+0,7% ± 0,8% la 300 de tick-uri; 0,0% pe harta Default cu 20 de echipe; −2,0% ± 2,6% cu cinci copii SpiceBot; +0,4% ± 2,5% la 50 de tick-uri; −0,2% ± 1,4% la 1.800). Live, în același meci cu v1 și cu aceeași evaluare a magazinelor, a pierdut magazinul dorit de amândoi: v1 înainte în 4 din 6 meciuri, cu 63 de clienți mai mult. Banii economisiți nu cumpărau nimic: al doilea magazin era deja câștigat la dublul celei de-a doua oferte.
- **Ce nu s-a măsurat:** jocuri de 50 și de 1.800 de tick-uri în paralel pe serverul oficial; harta Default; rivali care conduc mai multe runde ale unui lot (E36: 12 din 16 planuri) și premiile `FALLBACK` care urmează; mai mulți `enhanced` în același meci; serverul de producție.
- **Teste:** 8 teste noi (`tests/unit/test_enhanced_v2.py`), între ele egalitatea cu v1 în secvențial și cu prototipul măsurat; auditul valorilor scrise în cod acoperă și `EnhancedV2Config`.

## E38 — Lungimea anunțată de organizatori: `enhanced_v2` față de `adaptive` la 500 de tick-uri

- **De ce:** pe 5 decembrie am aflat de la organizatori că meciurile de concurs vor avea în jur de 500 de tick-uri. Măsurătorile noastre erau la 50, 150, 300 și 1.800, iar `enhanced_v2` nu jucase niciodată singur într-un meci (în E37 erau trei boți ai noștri în teren). Tipul licitației, numărul de echipe și harta rămân necunoscute.
- **Simulator, dueluri pe aceleași jocuri** (A = `enhanced_v2`, B = `adaptive`; `experiments/results/E38_duels_500.md`):

| Condiții | Jocuri | Loc mediu v2 / `adaptive` | Scorul lui `adaptive` față de v2 | Clienți v2 / `adaptive` |
|---|---|---|---|---|
| Secvențial, hartă generată | 60 | 3,5 / 3,9 | +3,3% ± 6,4% (egal) | 451 / 449 |
| Paralel, hartă generată | 60 | **2,6 / 4,8** | −13,2% ± 6,8% | 596 / 459 |
| Secvențial, harta Default cu 20 de echipe | 60 | **1,8 / 3,4** | −13,8% ± 4,6% | 256 / 200 |
| Paralel, harta Default cu 20 de echipe | 60 | **3,4 / 4,4** | −6,9% ± 3,8% | 224 / 199 |
| Secvențial, cinci copii SpiceBot în teren | 40 | **4,3 / 9,1** | −19,3% ± 6,3% | 467 / 349 |
| Paralel, cinci copii SpiceBot în teren | 40 | **3,1 / 10,4** | −35,2% ± 8,5% | 543 / 311 |

  Niciun joc fără magazin, pentru niciuna dintre variante. v2 plătește 73–90% din buget, `adaptive` 53–75%.
- **Live, pe serverul oficial** (`arena/plans/ticks500.json`; campaniile `t500-local` și `t500-mini`): 32 de meciuri de 500 de tick-uri cu 20 de echipe, în jumătate `enhanced_v2` singur contra a 19 rivali, în cealaltă jumătate `adaptive` singur contra acelorași 19. Toate 32 reconstituite exact, niciunul exclus, 0 tick-uri întârziate din 15.968, 0 acțiuni respinse, 0 termene ratate, 0 căderi pe strategia de rezervă. Fiecare meci: `experiments/results/E38_live_500.md`.

| Format | Meciuri pe variantă | Locurile lui `enhanced_v2` | Locurile lui `adaptive` | Loc mediu | În primii 7 |
|---|---|---|---|---|---|
| Secvențial, hartă generată | 6 | 1, 3, 4, 4, 6, 8 | 1, 1, 1, 3, 5, 13 | 4,3 / 4,0 | 5 / 5 |
| Paralel, hartă generată | 6 | 1, 2, 4, 5, 6, 7 | 1, 3, 3, 13, 16, 19 | **4,2 / 9,2** | **6 / 3** |
| Secvențial, harta Default | 2 | 2, 4 | 2, 6 | 3,0 / 4,0 | 2 / 2 |
| Paralel, harta Default | 2 | 3, 4 | 4, 16 | 3,5 / 10,0 | 2 / 1 |
| **Toate** | 16 | | | **4,0 / 6,7** | **15 / 11** |

  - Clienți la început, pe harta generată: 465 (v2) față de 399; plătit la licitație: 82.500 față de 60.500. Scor față de cel mai bun din meci: 0,81 față de 0,74 pe toate cele 16.
  - În secvențial pe harta generată cele două sunt la egalitate, ca în simulator; `adaptive` a câștigat 3 din 6 meciuri și a terminat o dată pe 13, v2 a fost între 1 și 8.
  - În paralel `adaptive` a terminat de trei ori pe locurile 13–19, o dată cu două magazine de câte 86 de clienți; v2 a fost de fiecare dată în primii 7.
  - Pe harta Default cu 20 de echipe v2 a dat de trei ori circa 79.000–84.000 pe primul magazin (în două dintre meciuri a rămas cu unul singur) și a terminat pe locurile 2–4.
- **Concluzie:** la 500 de tick-uri `enhanced_v2` nu este mai slab decât `adaptive` în nicio condiție măsurată și este mai bun în licitația paralelă, pe harta cu magazine puține și când în teren sunt boți care licitează la fel ca noi (ceea ce E36 anunță pentru concurs). În licitația secvențială pe o hartă cu magazine destule nu aduce nimic și costă cu 20.000 mai mult, bani care la 500 de tick-uri înseamnă circa 1% din scor.
- **Ce nu s-a măsurat aici:** rivali care conduc mai multe runde ale unui lot (E36); harta Default pe mai mult de 2 meciuri pe celulă; serverul de producție. Mai mulți `enhanced_v2` în același meci și un teren care plătește puțin: E39. Meciurile live de aici au rulat înaintea reparației din E39; drumul reparat nu a fost atins în ele (0 căderi pe strategia de rezervă).

## E39 — `enhanced_v2` devine strategia folosită; un defect găsit de controlul pe familiile de scenarii

- **Decizia** (aprobată pe 5 decembrie, seara): `strategy.name = "enhanced_v2"` în `config/defaults.toml`, după E38. Revenirea: `SPICEBOT_STRATEGY__NAME=adaptive`, și între runde. În arenă nu se schimbă nimic: un spec `{"kind": "spicebot"}` fără `"strategy"` joacă tot `adaptive`, iar planurile o spun acum explicit.
- **Controlul obișnuit înaintea unei schimbări** (ca în E35): turnee pe perechi pe cele 12 familii de dezvoltare și pe cele 12 de evaluare, seed nefolosit (20261210), `current` = `enhanced_v2`, variantă = `adaptive`, câte 360 de jocuri fiecare.
- **Ce a găsit prima rulare: un defect al meu.** La mutarea prototipului în `src` am numit o metodă nouă `_chances`. Numele exista deja în `adaptive` (câte runde mai are un bot fără magazin) și este folosit de oferta pentru un prim magazin în pericol în ultimele runde. Suprascris, fiecare asemenea ofertă arunca o eroare: în simulator, 669 de erori și jocuri fără magazin în 100% din `eval-crowded`, 37% din `eval-everything` și 13% din `randomized`. Pe serverul real eroarea ar fi dat decizia strategiei de rezervă; în cele 28 de meciuri live jucate până atunci cu strategia din `src` (`v2-c`, `t500-*`, `control-v2`) drumul acesta nu a fost atins niciodată (0 căderi pe rezervă). Prototipul din arenă, cel măsurat în E37, nu avea defectul.
- **Reparat:** metoda se numește `_owner_chances`; un test nou compară numele metodelor strategiei cu ale claselor pe care se sprijină și cade la orice suprascriere care nu e pe lista celor voite; altul joacă exact cazul primului magazin în pericol.
- **A doua slăbiciune, scoasă de aceeași rulare:** pe hărțile care nu publică zonele magazinelor decât la deschiderea rundei (`blind`, `blind-mirror`), licitația nu poate judeca „cel mai bun magazin care urmează” și lua ce avea în față cu tot plafonul: locul 10,4 față de 4,4 al lui `adaptive`, cu 94% din buget plătit. Acum, cât timp un magazin nevândut nu are zonele publicate, decide logica din `adaptive` (rezultate identice cu ea). Serverul actual publică zonele (E28).
- **După reparații** (`experiments/results/E39_dev_families.md`, `E39_eval_families.md`): 0 erori în 1.440 de jocuri.

| | Familiile de dezvoltare, adversarii de dezvoltare (360 de jocuri) | Familiile de evaluare, adversarii de evaluare (360 de jocuri) |
|---|---|---|
| Fără magazin (DNQ), `enhanced_v2` / `adaptive` | 0% / 0% | 1% / 1% (ambele doar în `eval-everything`: 7% / 7%) |
| Primii 7 | 77% / 79% | **75% / 64%** |
| Loc mediu | 4,9 / 4,5 | **5,5 / 6,9** |
| Avere netă, în bugete | 20,3 / 19,5 | 20,9 / 19,0 |
| Plătit la licitație | 74% / 58% | 63% / 54% |

  - Pe lungimi, contra adversarilor de evaluare, loc mediu v2 / `adaptive`: 75 de tick-uri 4,3 / 5,9; 120: 2,7 / 4,1; 240: 7,6 / 9,5; **450: 3,4 / 4,5**.
  - Contra adversarilor de dezvoltare, care plătesc puțin: 50 de tick-uri 5,6 / 5,3; 150: 3,1 / 2,3; 300: 5,1 / 4,7; 600: 1,9 / 1,8. Aici `adaptive` este mai bun pe harta organizatorilor în licitația secvențială (`organizers`: locul 1,5 față de 3,6), iar v2 în cea paralelă și la penurie (`organizers-parallel`: 1,5 față de 2,2; `scarce`: 1,1 față de 1,4).
- **Teren care plătește puțin, 500 de tick-uri** (dueluri, `frugal19`, câte 60 de jocuri; E36 anunță rivali cu plafoane mici): secvențial, egal (locul 2,8 față de 2,7); paralel, 1,5 față de 2,1; harta Default cu 20 de echipe, 1,1 față de 2,3 (scorul lui `adaptive`: −19% ± 3%).
- **Mai mulți `enhanced_v2` în același meci, 500 de tick-uri** (dueluri, cinci copii în teren, câte 40 de jocuri): avantajul dispare, fără să devină dezavantaj: secvențial 5,5 față de 6,7 (scor −3% ± 7%), paralel 7,0 față de 7,7 (scor +7% ± 15%).
- **Control live cu configurarea livrată** (`control-v2`, înaintea reparației, 6 meciuri de 500 de tick-uri): locurile 1, 1, 1, 2, 1 și 1; toate reconstituite exact, 0 acțiuni respinse, 0 termene ratate, 0 căderi pe rezervă. După reparație (`control-v2b`, 4 meciuri: secvențial și paralel, harta generată și harta Default): locurile 1, 2, 1 și 2, la fel de curate.
- **Teste:** 1.209 teste unitare trec.
- **Ce rămâne nemăsurat:** rivali care conduc mai multe runde ale unui lot (E36); serverul de producție. Tabelele B1–B5 din [BENCHMARKS.md](BENCHMARKS.md) descriu `adaptive` cu plafoanele vechi.

## E40 — Arena OpenAI: boții propuși de modelele OpenAI, contra SpiceBot

- **De ce:** E36 a arătat ce planuri dau modelele, dar doar două planuri (Claude, Gemini) jucau în arenă. Echipele vor folosi și modele OpenAI; vrem să vedem cum ar juca botul lor și ce idei ne pot bate.
- **Cum (runda 1):** cererea `experiments/prompts/O1.txt` (regulile exacte, ~20 de echipe, ~500 de tick-uri, „botul cel mai puternic, apoi două alternative agresive care bat un sniper atent cu plafon de 60% și un magazin strâns") dată prin contul de ChatGPT al echipei: GPT-6.2 și GPT-6 în ChatGPT (efort High, prin Claude in Chrome), `gpt-6-astra` și `gpt-6.1-sol` prin Codex (câte două rulări, efort High pentru Astra). Răspunsurile: `experiments/results/O1_answers/`. Cei 12 boți distincți: `src/spicebot/sim/opponents/openai_plans.py`, grupa de arenă `openai_plans` ([BOT_MODELS.md](BOT_MODELS.md), 2.4b). Branch `openai-arena`; botul nu a fost atins.
- **Ce propun modelele împotriva unui bot ca al nostru:** trei modele, independent, ajung la **spargerea plafonului** (oferta deschisă la 60% din cash-ul celui mai bogat rival + 1: SOVEREIGN, Cap Breaker, Fortress) și la **atacul pe media zonei** (prețuri cu 10–28% sub medie, ca rivalii care stau chiar sub pragul de toleranță să piardă rating cu raftul plin: Vampire, BLACKOUT, Capacity Raider). Toate deduc media ascunsă a zonei din propria variație de rating.
- **Un defect al meu, reparat înainte de rezultatele de mai jos:** în urgența anti-DNQ, boții ofereau la final doar „cea mai bună ofertă + un pas", deși planurile cer plafonul de urgență; `sol_compounder` rămânea fără magazin în 15–25% din jocuri și `gpt62_blackout` în 75% pe harta Default. Acum oferta de urgență este întregul plafon, și devreme, și la ultimul apel.
- **Simulator, 500 de tick-uri, 20 de echipe, 40 de jocuri pe celulă** (`python -m arena.openai_tournament`, sămânța `openai-20261205`). Loc mediu (top 7):

| Teren / format | `enhanced_v2` | `adaptive` | cel mai bun bot OpenAI |
|---|---|---|---|
| mixt (12 OpenAI + 6 provocatori), generat secvențial | **3,7** (95%) | 7,2 (57%) | `sol_zone_pincer` 6,5 |
| mixt, generat paralel | **2,9** (90%) | 8,9 (48%) | `gpt6_atlas` 5,7 |
| mixt, Default secvențial | **2,2** (100%) | 2,7 (100%) | `gpt6_vampire` 7,1 |
| ostil (câte 3 copii din spărgătorii de plafon și Vampire, câte 2 din BLACKOUT, Pincer, Atlas), generat secvențial | **2,2** (100%) | 3,9 (95%) | `sol_zone_pincer` 6,5 |
| ostil, generat paralel | **1,6** (100%) | 5,5 (82%) | `gpt6_vampire` 7,7 |
| ostil, Default secvențial | 2,5 (95%) | **2,0** (100%) | `gpt6_atlas` 8,2 |

  - Niciun bot al nostru fără magazin în cele 240 de jocuri.
  - **Singurul semnal de atenție:** pe harta Default în terenul ostil, spărgătorii de plafon urcă prețurile; `enhanced_v2` plătește 64% din buget (`adaptive` 40%), iar cel mai slab joc al lui coboară la 4,9 bugete față de 8,1.
  - Spărgătorii de plafon câștigă magazinul, dar nu și jocul: plătesc 73–98% din buget și termină pe locurile 12–18; `astra_cap_breaker` pe Default ajunge la 0,05 bugete (nu mai are bani de marfă).
- **Live, runda 1** (`arena/plans/openai.json`, campania `openai-live`, 8 meciuri de 20 de echipe și 500 de tick-uri pe serverul oficial, doar pe MacBook; `experiments/results/E40_live_round1.md`): toate 8 reconstituite exact, 0 termene ratate, 0 tick-uri întârziate. `enhanced_v2`: locurile 1, 2, 1, 4, 4, 1, 3, 5 (medie 2,6, top 7 în 8 din 8); secvențial 2,7, paralel 3,7, Default 1,0. `adaptive` 5,4. Cei mai buni boți OpenAI: `astra_merchant` 7,2 (a câștigat 2 din 3 meciuri secvențiale), `gpt6_vampire` 8,0, `gpt6_atlas` 8,2. Peste `enhanced_v2` au terminat cel mai des `astra_merchant` (3 meciuri), `gpt6_atlas` și `gpt62_apex` (câte 2). Diferența față de cel mai bun rival vine din portofoliu (clienți), nu din licitație sau eficiență.
- **Runda 2: fiecare model își îmbunătățește boții** (`experiments/prompts/O2_*.txt`, generate de `experiments/openai_feedback_prompts.py`; răspunsuri în `experiments/results/O2_answers/`). Fiecare model a primit același text, cu excepția părții despre boții proprii: cum i-am implementat, tabelele de mai sus (cu boții lui marcați), datele pe care un bot le vede și cererea „îmbunătățește-ți boții ca să bată câștigătorul (SpiceBot enhanced_v2); nimic altceva despre el nu se dezvăluie". GPT-6.2 și GPT-6 au răspuns în conversațiile lor din ChatGPT (același model, efort High), Astra și Sol prin Codex, cu răspunsurile lor din runda 1 atașate.
  - **Toate patru ajung la aceleași corecturi:** două magazine (al doilea plafon 75–92% din ce rămâne) sub un buget total de 85–92%; oferta finală spre „prețul pieței" învățat din rundele închise sau spre tot plafonul; filtrul de calitate se relaxează spre finalul licitației; în urgența anti-DNQ, plafonul crește, dar oferta rămâne cât trebuie ca să câștige; fără anularea de rutină a contractului vechi; contracte scurte la pornire; atacurile de preț scurte și doar cu aprovizionare sigură. Astra renunță singur la spărgătorul de plafon („cumpără certitudinea licitației, nu capacitate de câștig"). GPT-6.2 și GPT-6 (bot nou, `gpt6_hydra`) adaugă un preț ales de un optimizator care dă ratingului o valoare-umbră.
  - **13 boți noi** în aceeași grupă (`OPPONENTS_V2`, `_OpenAIPlanV2`): `gpt62_apex_v2`, `gpt62_sovereign_v2`, `gpt62_blackout_v2`, `gpt6_atlas_v2`, `gpt6_fortress_v2`, `gpt6_vampire_v2`, `gpt6_hydra`, `astra_merchant_v2`, `astra_portfolio_breaker`, `astra_capacity_raider_v2`, `sol_compounder_v2`, `sol_capacity_fortress_v2`, `sol_zone_pincer_v2`. Simplificări: programarea dinamică de final (Astra) și ansamblurile de scenarii (GPT-6.2) sunt reduse la regulile numerice; „preț comparabil ca calitate" se măsoară ca preț de închidere / valoare.
  - **Simulator, runda 2** (`--field v2`: cei 13 noi, cei mai buni 5 din runda 1 și cei doi SpiceBot; 40 de jocuri pe format; `experiments/results/E40_sim_round2.md`). Loc mediu:

| Format | `enhanced_v2` | `adaptive` | primii boți OpenAI |
|---|---|---|---|
| generat secvențial | **4,1** (top 7: 82%) | 5,4 | `gpt6_atlas_v2` 5,4, `gpt6_fortress_v2` 5,8, `gpt6_vampire_v2` 6,3 |
| generat paralel | 6,8 (top 7: 55%) | 9,2 | **`kelly_bidder` 5,4**, `gpt6_atlas_v2` 5,8, `gpt6_hydra` 6,7 |
| Default secvențial | **2,9** (top 7: 98%) | 3,9 | `sol_compounder_v2` 5,6, `sol_capacity_fortress_v2` 5,9 |

  - **Ce înseamnă pentru noi:** terenul devine mult mai greu. Averea netă a lui `enhanced_v2` scade de la 26,4 la 19,3 bugete (secvențial) și de la 31,0 la 17,7 (paralel), pentru că acum toți vor două magazine și plătesc 75–90%. **În licitația paralelă `enhanced_v2` nu mai este primul**: plătește 87% din buget, iar `kelly_bidder`, care plătește 30%, termină înaintea lui (19,3 față de 17,7 bugete). Rămâne primul în secvențial și pe harta Default, unde are în medie doar 1,43 magazine (24 de magazine la 20 de echipe care vor toate două).
  - **Live, runda 2** (`arena/plans/openai2.json`, campania `openai2-live`, 8 meciuri de 20 de echipe, 500 de tick-uri, doar pe MacBook; `experiments/results/E40_live_round2.md`): toate 8 reconstituite exact, 0 termene ratate, un singur tick întârziat (751 ms). `enhanced_v2`: locurile 3, 4, 10 în secvențial; **10, 2, 14 în paralel**; 1, 3 pe Default. Medie **5,9** (față de 2,6 în runda 1), top 7 în 5 din 8, primul o dată. Câștigătorii meciurilor: `kelly_bidder` (de 2 ori, ambele în paralel), `SpiceBot adaptive` (2), `gpt62_sovereign_v2`, `gpt6_vampire_v2`, `sol_capacity_fortress_v2` și `enhanced_v2` (câte 1). Pe scor, `enhanced_v2` face 0,75 din cel mai bun rival (0,88 în runda 1). **Confirmă simulatorul: în licitația paralelă, contra unui teren care vrea două magazine și plătește 75–90%, `enhanced_v2` pierde, iar cine plătește puțin (`kelly_bidder`, 30%) câștigă.**
  - **Boții Astra din runda 2 sunt mai slabi decât cei din runda 1** (locurile 17–19): noua lor regulă de aprovizionare („preț de listă, +1 doar după un eșec, niciodată mai mult") îi lasă la coadă în spatele celor care plătesc +3/+4, deci au rafturile goale (stoc 0–3) și ratingul cade de la 3,0 la 2,2. Este regula modelului, nu un defect al implementării (verificat pe un joc).
- **Limite:** planuri implementate de noi, nu boți scriși de modele; „ofertă cu 1,5–2 s înainte de închidere" a devenit oferta de la deschiderea rundei; modelele probabilistice ale lui GPT-6.2 sunt reduse la regulile lor numerice; rezultatele de simulator vin dintr-un model al licitației (docs/SIMULATION.md). Botul nostru nu a fost atins: tot ce s-a schimbat este în `src/spicebot/sim/opponents/`, `arena/`, `experiments/` și `docs/`.

## E41 — De ce pierde `enhanced_v2` licitația paralelă contra boților OpenAI din runda 2

- **Întrebarea:** în E40, runda 2 live, `enhanced_v2` a terminat pe locurile 10, 2 și 14 în licitația paralelă. Ce anume pierde, și se poate repara fără să schimbăm botul pe ghicite?
- **Radiografia meciurilor live** (`openai2-live`, scenariul paralel, 3 jocuri): diferența față de cel mai bun rival se împarte în **licitație −33.000** (a plătit 92.637, rivalul 59.703), **portofoliu −548.000** (367 de clienți la primul tick față de 419) și **eficiență −302.000** (profit per client și tick 7,63 față de 9,44). Partea de eficiență e nouă: în runda 1 costul nostru pe unitate primită era 21,7–21,9, la 0,8 de cel mai bun rival; în runda 2 e **26,3–29,1, cu 2,5–4,5 peste rivalii buni** (22–24,6). „Costul peste cel mai ieftin furnizor" ajunge la 0,84–1,12 milioane pe joc la noi (și la `adaptive`, care are același magazin), față de 0,35–0,6 milioane la ei.
- **Mecanismul:** magazinul comandă doar acolo unde furnizorul are loc liber acum și oferă cel mult `queue_premium = 1` peste listă la furnizorii disputați, plafonat la prețul de listă al următorului furnizor mai scump. Boții din runda 2 plătesc +2…+7 și semnează contracte de 24–50 de tick-uri: când capacitatea ieftină se eliberează, cererile lor trec înaintea noastră la activare, iar la fiecare rulare noi ajungem la furnizori mai scumpi.
- **Dueluri pereche în simulator** (`arena/duel.py`, câmp nou `openai2`: cei 13 boți din runda 2, cei mai buni 5 din runda 1 și un `adaptive`; 500 de tick-uri; brațul A = `enhanced_v2`; variantele se aplică doar proceselor din arenă). Explorare pe sămânța `e41-dev` (40 de jocuri), confirmare pe semințe noi:

| Variantă (B) | Teren | Loc B − A | Notă |
|---|---|---|---|
| `queue_premium` 5 | runda 2, paralel (80, `e41-confirm`) | **−0,70 ± 0,42** | B mai bun în 49 de jocuri, A în 31 |
| `queue_premium` 5 | runda 2, secvențial (80) | **−1,14 ± 0,48** | |
| `queue_premium` 5 | runda 2, Default (80) | +0,17 ± 0,16 | |
| `queue_premium` 5 | **`strong19`, secvențial / paralel (80 + 80)** | **+0,91 ± 0,31 / +0,51 ± 0,24** | A mai bun în 74 și 75 de jocuri: prima e risipă unde nimeni nu o plătește |
| `parallel_bar` 0,75 | runda 2, paralel | −0,47 ± 1,52 la explorare, **+0,49 ± 1,00 la confirmare** | nu se confirmă |
| `roll_contracts` false | runda 2, paralel (40) | +0,95 ± 0,51 (scor −7,9%) | rularea ajută, rămâne |
| `fair_share_factor` 2 | runda 2, paralel (40) | +2,02 ± 1,19 (scor −15%) | |
| `market_markup` 1,0; `margin_aware_duration` false | runda 2, paralel (40) | ≈ 0 | |

- **Prototipul `premium_on_evidence`** (`arena/prototypes.py`, în afara botului): prima urcă la 5 la un furnizor doar după ce un contract de-al nostru a rămas la coadă acolo un tick după ce ar fi putut intra în vigoare (dovada că lista + 1 pierde coada), timp de 50 de tick-uri; altfel rămâne 1. Comparat cu prototipul `enhanced_v2` (aceleași decizii ca strategia), deci diferența e doar prima:

| Teren (jocuri, sămânță) | Loc B − A | Scor | B mai bun / A mai bun |
|---|---|---|---|
| runda 2, paralel (60, `e41-ev`) | **−1,23 ± 0,57** | | 28 / 4 (top 7: 50% → 63%) |
| runda 2, paralel (80, `e41-ev2`) | **−1,02 ± 0,44** | **+10,8% ± 3,5%** | 31 / 5 (top 7: 69% → 75%) |
| runda 2, secvențial (60) | **−1,15 ± 0,47** | | 25 / 8 (top 7: 73% → 82%) |
| runda 2, Default (60) | 0,00 ± 0,21 | +0,1% | 28 / 31 |
| `strong19`, secvențial / paralel (60 + 60) | −0,03 ± 0,08 / −0,02 ± 0,07 | ≈ 0 | |
| cinci copii `enhanced_v2` în teren, secvențial / paralel (60 + 60) | +0,02 ± 0,07 / +0,02 ± 0,06 | −0,1% | |

- **Live** (`arena/plans/e41_premium.json`, campania `e41-premium`, 6 meciuri pe serverul oficial, doar pe MacBook, toate reconstituite exact, 0 termene ratate; `experiments/results/E41_live_premium.md`): `enhanced_v2` și prototipul în **același meci**, contra celor 18 boți OpenAI. Locuri v2 / prototip: paralel 7 / **3**, 12 / **1**, 12 / **1**, **1** / 2; secvențial 4 / **3**, **1** / 4. Media 6,2 față de **2,3**; prototipul a câștigat 2 din 4 meciuri paralele. Costul pe unitate primită e mai mic la prototip în toate cele 6 meciuri (21,9–26,2 față de 24,4–31,9). Limită: cei doi se bat și între ei pe furnizori, iar prototipul rulează ca prototip de arenă (aceleași decizii ca `enhanced_v2` până la primă), nu din `src/`.
- **Concluzie:** prima pe bază de dovezi păstrează câștigul primei mari acolo unde rivalii se bat pe furnizori și nu costă nimic unde nu se bat. Nu atinge partea de portofoliu (clienții), care rămâne cea mai mare din diferență și pentru care nicio variantă de licitație încercată nu s-a confirmat.
- **Limite:** simulatorul modelează licitația (docs/SIMULATION.md), dar coada furnizorilor este cea a serverului (verificată de radiografie); cele cinci copii din terenul `v2copies5` nu au prima nouă (nu s-a măsurat un teren în care toți o au); boții din runda 2 sunt planuri implementate de noi.

## E42 — Primul meci pe serverul de antrenament al echipelor: `enhanced_v2` pe locul 5 din 20, și de ce

- **Ce:** în noaptea de 5 spre 6 decembrie, `enhanced_v2` a jucat ca „Byte M3 Pro" un meci de antrenament pe un server **neoficial, ținut de echipe între ele** ca să se compare înaintea concursului (`https://sap-hackathon-2026.durlea.com`; nu este serverul organizatorilor, cum am scris inițial aici: corectat pe 6 decembrie după precizarea lui Andrei), jocul 7 „practice fixed", pornit din `arena/remote.py`): 20 de echipe, licitație secvențială de 40 de runde a câte 10 s, 500 de tick-uri de 2 s. Cei care țin serverul au dat exportul complet al meciului (toate ofertele, contractele, vânzările, prețurile și ratingurile, tick cu tick). Tabelele: `experiments/results/E42_practice_game7.md`, făcute cu `experiments/match_export/*.py`. Arhiva nu este în repo.
- **Harta se numește „Sunday40"**: 40 de magazine, 14 zone (populație 371–664, câte 3–4 magazine pe zonă), 7 furnizori (doi la 18, patru la 21, unul la 24; capacitate 12.566 pe tick). Numele trimite la duminică, dar este harta aleasă de cei care țin serverul neoficial: nu știm dacă organizatorii o folosesc la concurs. Este acum în arenă (`arena/maps/sunday40.json`, `--map sunday40` la dueluri).
- **Rezultat:** locul 5, 1.743.864 (câștigătorul, Nutmeg House: 2.530.504). 0 acțiuni respinse, 0 termene ratate. Pe parcurs: locul 17–18 până la tick-ul 100, 12 la 200, 8 la 300, 6 la 400.
- **De unde vine diferența de 787.000 față de locul 1** (scor = buget − licitație + profit; profit = clienți × profit per client):

| | Byte M3 Pro | Nutmeg House | Clove House | Ioan 1 | Stefan 1 |
|---|---|---|---|---|---|
| Plătit la licitație | 87.259 | 75.128 | 92.690 | 53.548 | 94.884 |
| Clienți la ratinguri egale | 390 | 474 | 364 | 432 | 400 |
| Unități vândute | 124.914 | 176.680 | 152.822 | 159.390 | 151.681 |
| Preț mediu de vânzare | 35,2 | 33,1 | 33,2 | 33,7 | 32,8 |
| Cost net pe unitate livrată | **21,35** | 18,93 | 18,83 | 20,42 | 19,68 |
| Rating la final | **4,16** | 5,00 | 5,00 | 4,93 | 5,00 |
| Scor la tick-ul 100 | **159.000** | 386.000 | 318.000 | 297.000 | 268.000 |

  1. **Pornirea (primele ~100 de tick-uri) este cea mai mare pierdere.** După licitație am rămas cu 12.741. Până la tick-ul 60 botul a semnat aproape numai contracte de 3–4 tick-uri (194 de contracte, cu 1–4 anulări pe tick), din care se livrează 42–65% din tick-urile plătite: marfa a costat de 1,4–1,5 ori prețul de listă, iar magazinul mic (Outpost 37) a stat închis în tick-urile 3–15, pentru că tot bugetul mergea la magazinul mare. Câștig pe tick în 0–60: ~1.000, față de 2.400–3.500 la primii patru. Stefan 1 a pornit cu mai puțin cash decât noi (5.116) și avea 268.000 la tick-ul 100: a început cu preț mare și puține unități (52 → 38 în 20 de tick-uri), pe contracte de 5, apoi 10–18 tick-uri. Din tick-ul 150 câștigăm cât locul 4 (3.700–4.400 pe tick).
  2. **Furnizorii.** Cei doi furnizori de 18 sunt plini în proporție de 90% din tick-ul 3 și rămân așa (contractele active nu pot fi dislocate, iar toți le rulează). Am luat de la ei 66% din marfă (la 19), restul de la 21–22; liderii iau 80–100% de la 18. Supracostul nostru peste oferta plătită este 6,6% (durate scurte și anulări), al lor 1,6–2,2%. La volumul nostru, 2,4 credite pe unitate înseamnă ~300.000.
  3. **Rating și preț.** Liderii vând la 31–34 de la început (sub prețul de profit de ~40) și ajung toți la rating 5,00 între tick-urile 300 și 400. Noi am ținut 30–34 până la tick-ul 200, apoi am urcat la 37–41; ratingul nostru a rămas la 4,1–4,2, iar vânzările magazinului mare au scăzut de la 215 la 150 pe tick. Zona noastră mare (T08, 664 de locuitori) o împărțim cu Stefan 1 și Andreea, amândoi la 5,00.
  4. **Licitația** contează puțin aici: am plătit 87.259 pentru 390 de clienți; Nutmeg 75.128 pentru 474, Ioan 1 53.548 pentru 432. Multe magazine de o zonă s-au vândut cu 1–9.000 (Cardamom House: două magazine cu 4.246, locul 14 cu 1.296.789).
- **Ce ar fi schimbat `enhanced_v3`** (prima pe bază de dovezi, E41), în simulator, pe harta Sunday40, contra unui teren care joacă precum liderii de aici (`pricewar19`: `price_warrior` ×4, `supply_baron` ×3, `gpt6_vampire` ×2, `gpt62_blackout_v2` ×2, `astra_capacity_raider` ×2, `kelly_bidder` ×2, `gpt6_atlas_v2` ×2, `sol_compounder_v2` ×2), dueluri pereche față de `enhanced_v2`, 500 de tick-uri:

| Variantă | Loc B − A | Scor | B mai bun / A mai bun |
|---|---|---|---|
| **`enhanced_v3`** (40 de jocuri, `e42-dev`) | **−1,35 ± 0,42** (3,30 → 1,95) | **+14,2% ± 1,7%** | **40 / 0** |
| `min_duration` 5 | +0,05 ± 0,24 | 0,0% ± 1,6% | 20 / 20 |
| `min_duration` 8 | −0,10 ± 0,40 | +1,4% ± 2,2% | 21 / 19 |
| **`enhanced_v3`**, confirmare (60 de jocuri, `e42-confirm`) | **−0,92 ± 0,31** (2,70 → 1,78) | **+13,4% ± 1,7%** | **60 / 0** |
| `enhanced_v3`, terenul `openai2` pe Sunday40 (40) | −1,93 ± 0,71 (3,35 → 1,43) | +24,3% ± 4,1% | 39 / 1 |
| `enhanced_v3`, terenul `strong19` pe Sunday40 (40) | +0,07 ± 0,13 (1,18 → 1,25) | **−1,9% ± 0,7%** | 9 / 31 |
| `seed_share` 0,08 (mai mult cash păstrat la licitație; 40) | −0,35 ± 0,46 | +2,3% ± 5,0% | 23 / 17 |

- **Concluzii:** (a) pe harta Sunday40, prima pe bază de dovezi este cea mai mare îmbunătățire măsurată până acum (+13% până la +24% scor acolo unde furnizorii ieftini sunt disputați, cum au fost în meciul real; −1,9% unde nu sunt); (b) durata minimă a contractelor și cash-ul păstrat la licitație nu schimbă nimic măsurabil în simulator; (c) pornirea lentă de la punctul 1 este o problemă reală a magazinului, văzută pe server, pentru care nu avem încă nici reproducere în simulator, nici reparație: alegerea duratei (`AdaptiveAgent._duration`) prețuiește unitățile la prețul de rezervă, deci când cash-ul e puțin ia mereu cel mai scurt contract care cumpără toate unitățile.
- **Limite:** un singur meci real, pe un server neoficial (harta și setările nu sunt neapărat cele de la concurs); rivalii din simulator sunt ai noștri, nu cei de pe server (acolo jumătate din teren sunt boți „House" cu același comportament); simulatorul iese din pornirea lentă mai repede decât serverul (contracte de 9–27 de tick-uri în tick-urile 31–60, față de 3–4 pe server), deci subestimează pierderea de la punctul 1 și nu poate încă măsura o reparație pentru ea.

## E43 — Al doilea export: `enhanced_v2` și `adaptive` în același meci (jocul 12)

- **Ce:** meciul de antrenament de la 01:06 din 6 decembrie, pe aceeași hartă Sunday40: `enhanced_v2` ca „Byte M3 Pro" (locul 7 din 20, 1.839.688) și `adaptive` ca „Byte M3 Pro 2" (locul 15, 1.062.186). Câștigător: Diana 2, 2.771.469. Exportul serverului neoficial analizat cu aceleași scripturi (`experiments/results/E43_practice_game12.md`; rulările sunt în `battles/`).
- **Tabelul:**

| | `enhanced_v2` | `adaptive` | Diana 2 (1) | Andrei 70% (2) | Stefan 1 (6) |
|---|---|---|---|---|---|
| Plătit la licitație | 57.006 | 20.060 | 90.161 | 48.255 | 93.243 |
| Clienți la ratinguri egale | 371 | 223 | 432 | 449 | 381 |
| Unități vândute pe client | 338 | 333 | **453** | 355 | 370 |
| Preț mediu | 35,0 | 34,0 | 33,4 | 33,8 | 33,6 |
| Cost net pe unitate livrată | 20,68 | 20,71 | 19,34 | 19,43 | 19,79 |
| Rating final (medie) | **3,99** | 4,30 | 5,00 | 4,70 | 5,00 |
| Profit pe client | 4.845 | 4.400 | 6.388 | 5.111 | 5.106 |

- **Ce confirmă față de E42:**
  1. **`adaptive` pierde la licitație, a treia oară la fel:** două magazine mici (223 de clienți, al 18-lea portofoliu), 80.000 necheltuiți. A coborât de pe locul 6 (tick 30) pe 15 (tick 100) și a rămas acolo. Operarea lui este cât a lui `enhanced_v2` pe client.
  2. **Costul mărfii:** 20,7 la noi, 19,0–19,8 la cei cu rating 5. Luăm 62% de la furnizorii de 18 (la 19); Diana 2 și Diana 3 iau 99–100% de acolo, tot la 19: îi ocupă din primele tick-uri și îi rulează. 33 de contracte ale lui `enhanced_v2` s-au activat cu întârziere și 3 niciodată, adică exact semnalul pe care îl folosește `enhanced_v3`.
  3. **Ratingul:** al nostru urcă la 3,6 până la tick-ul 150 (preț 28–32, ca rivalii), apoi botul urcă prețul treptat (34 la tick-ul 200, 37 la 300, 40–42 la final) și ratingul se oprește la 3,7–4,6. Liderii țin 31–34 până ating 5,00 și abia atunci urcă la 39–40. Cauza din cod: valoarea ratingului în preț scade liniar cu tick-urile rămase (`_rating_value`), înmulțită cu `rating_weight = 0,5`.
- **Ce e diferit față de E42:** pornirea a fost sănătoasă (43.000 după licitație; contracte de 5–6, apoi 11 și 50 de tick-uri; locul 5 la tick-urile 100–150). Am pierdut locuri în a doua jumătate: câștigăm 4.400–4.600 pe tick după tick-ul 300, Stefan 1 4.600–5.000, Diana 2 7.800–8.800.
- **De ce a câștigat Diana 2 atât de clar:** pe lângă rating 5 și marfă la 19,34, cinci echipe din teren s-au prăbușit la rating 0,5 (Q Jumper, Echipa 13, Rival Leader, Sniper, Echipa 14: servesc 70–77% din cerere), iar clienții lor au trecut la vecinii de zonă. Magazinul ei mare (Outpost 12) împarte zonele cu trei dintre ele. Aceleași echipe au avut ratinguri de 0,5–2,4 și în jocul 7.
- **Ponderea ratingului, în simulator** (Sunday40, terenul `pricewar19`, față de `enhanced_v3`, 30 de jocuri pereche, sămânța `e43-dev`): `rating_weight` 1,0: scor −4,4% ± 1,4% (mai bun în 4, mai slab în 26); 2,0: −22,5% ± 3,1% (0 / 30); 0: −19,3% ± 3,3% (0 / 30). **Valoarea de acum, 0,5, este cea mai bună dintre cele încercate**, deci simulatorul nu susține un preț mai mic pentru rating. Împotriva lui Stefan 1, care are rating 5, diferența noastră de profit pe client (261) este cât diferența de cost al mărfii (0,89 × 338 unități), deci nici exportul nu arată o pierdere netă din politica de preț.
- **Concluzii:** (a) `adaptive` nu trebuie jucat pe harta asta; (b) singura schimbare măsurată care atacă o pierdere văzută în ambele exporturi rămâne prima pe bază de dovezi (`enhanced_v3`); (c) ratingul mai mic al nostru este real, dar nu am o variantă de preț care să câștige în simulator; (d) echipele care se prăbușesc sunt aceleași de la un meci la altul, ceea ce licitația noastră nu folosește.
- **Limite:** două meciuri reale; în simulator rivalii sunt ai noștri și nu se prăbușesc; `enhanced_v3` nu a jucat încă pe serverul de antrenament; setările, harta și rivalii de acolo sunt alegerea echipelor care îl țin, nu neapărat cele de la concurs.

## E44 — Boții OpenAI pe serverul de antrenament (jocul 13): locurile 11 și 13

- **Ce:** meciul de la 01:50 din 6 decembrie, pe o altă hartă a serverului neoficial („practice base", 40 de magazine, 12 zone): `gpt62_apex_v2` ca „Byte M3 Pro" (locul 11 din 20, 1.024.010) și `gpt62_blackout_v2` ca „Byte M3 Pro 2" (locul 13, 1.001.544). Câștigător: Diana 1, 2.532.588. Tabele: `experiments/results/E44_practice_game13.md`; rulările sunt în `battles/`.
- **Rezultat:** amândoi sub `enhanced_v2` din E42 și E43. `gpt62_apex_v2` a cumpărat puțin (21.136 pentru 254 de clienți) și a vândut ieftin (30,8) marfă scumpă (21,73 pe unitate: marja 9,05, față de 12–14 la lideri). `gpt62_blackout_v2` a plătit 84.171 pentru 338 de clienți și a avut marja 7,19 (cost 22,77). Profit pe client: 3.721 și 2.912, față de 4.300–5.400 la primele cinci echipe.
- **Concluzie:** planurile modelelor OpenAI, așa cum le-am scris, pierd pe teren real la costul mărfii (prime de +2..+7 la furnizori și contracte de 24–50 de tick-uri luate devreme, cu bani puțini). Rămân rivali de arenă, nu candidați.

## E45 — Candidații pentru magazin, pe șase terenuri (Mac mini, 40 de jocuri pereche fiecare)

- **Ce:** `experiments/e45_batch.sh`: fiecare variantă contra `enhanced_v2`, 500 de tick-uri, sămânța `e45`, pe terenurile `observed19` și `pricewar19` (harta Sunday40), `openai2` (licitație paralelă), `strong19` (hărți generate și harta implicită) și `v2copies5`. Rezumat cu `experiments/e45_summary.py`.

| Varianta (scor față de `enhanced_v2`) | observed19 | pricewar19 | openai2 paralel | strong19 | strong19, harta implicită | v2copies5 |
|---|---|---|---|---|---|---|
| `min_duration` 5 | +1,9% ± 0,7 | +0,1% ± 1,8 | +1,6% ± 3,0 | +0,9% ± 0,5 | +0,8% ± 0,9 | +1,3% ± 0,5 |
| `min_duration` 5 + `evidence_premium` 2 | +1,5% ± 0,7 | **+12,5% ± 1,8** | **+11,3% ± 5,4** | +0,7% ± 0,6 | +1,0% ± 1,0 | +1,2% ± 0,5 |
| `min_duration` 5 + `evidence_premium` 3 | +0,9% ± 0,7 | +14,1% ± 1,9 | +11,3% ± 5,4 | +0,7% ± 0,6 | +0,6% ± 0,9 | +0,9% ± 0,5 |
| prototipul `growth_start` | +2,1% ± 0,8 | +0,1% ± 2,0 | +2,5% ± 3,5 | +0,8% ± 0,6 | +1,2% ± 1,0 | +1,1% ± 1,1 |
| `enhanced_v3` (`evidence_premium` 5) | −1,2% ± 0,5 | +14,0% ± 1,7 | +8,9% ± 5,0 | −0,4% ± 0,4 | −0,7% ± 0,5 | −0,1% ± 0,2 |

  Numai pe `observed19`: `min_duration` 4: +1,2% ± 0,8; 7: **+3,1% ± 0,6** (mai bun în 37 din 40); `rating_weight` 0,35: −2,7% ± 0,8; 0,7: −0,4% ± 0,8.
- **Concluzii:** (a) prima de 5 a lui `enhanced_v3` costă 0,4–1,2% acolo unde rivalii plătesc cel mult +1 și câștigă 9–14% unde plătesc mai mult; **prima de 2 păstrează aproape tot câștigul și nu pierde nicăieri**; (b) contractele mai lungi la start ajută peste tot; (c) ponderea ratingului rămâne unde este.

## E46 — Boții colegilor (`gemini-carbon`, familia Opus) contra `enhanced_v2`

- **Ce:** după îmbinarea ramurii `arena-gemini`: `gemini-carbon` și cei șase rivali Opus, fiecare contra `enhanced_v2` pe `observed19` / Sunday40 (30 de jocuri, MacBook), apoi `gemini-carbon` pe cele șase terenuri din E45 (`experiments/e46_batch.sh`, 40 de jocuri, Mac mini).
- **Pe `observed19` (30 de jocuri):** `gemini-carbon` **+6,2% ± 2,9** (mai bun în 28 din 30; plătește 64% din bani în loc de 75% pentru aceiași clienți); `opus-beta` +8,0% ± 10,4 (18 / 12); `opus-geno` +2,7% ± 7,3; `opus-gamma` +1,2% ± 7,8; `opus-panther` +1,0% ± 8,1; `opus-apex` −1,2% ± 5,4; `opus-alpha` −3,6% ± 12,0.
- **`gemini-carbon` pe terenuri (40 de jocuri):** observed19 +3,8% ± 0,9 (38 / 2); strong19 +7,0% ± 5,4; strong19 pe harta implicită +6,7% ± 0,9 (40 / 0); v2copies5 +13,3% ± 10,3; **pricewar19 −2,9% ± 2,1** (15 / 25); **openai2 paralel −12,6% ± 9,3** (8 / 32). Cu `min_duration` 7: +8,0%, +8,6%, +8,6%, +17,2%, −3,0%, −4,5%.
- **Concluzie:** `gemini-carbon` este mai bun decât `enhanced_v2` oriunde rivalii nu se bat pe cozile furnizorilor și mai slab acolo unde se bat (nu are prima pe bază de dovezi). Este baza lui `enhanced_v4` (E47), care îi adaugă prima.

## E47 — `enhanced_v4`: ce au arătat cinci meciuri reale, și măsurătorile

- **Ce:** exporturile jocurilor 7, 12, 13, 17 și 20 de pe serverul neoficial (toate în `battles/exports/`, cu arhivele complete), o unealtă nouă care reia licitațiile reale cu boții noștri, și o strategie nouă, `enhanced_v4` = `gemini-carbon` + trei schimbări + prima de 2 (`src/spicebot/strategy/enhanced_v4.py`, `[strategy.enhanced_v4]`). Tabele: `experiments/results/E47_*.md`.
- **Unealta: `experiments/auction_replay.py`.** Pentru fiecare export și fiecare echipă: ofertele echipei sunt scoase și în locul ei licitează unul dintre agenții noștri, prin aceeași `Observation` ca botul real (apelul de la deschidere și apelul final, cu oferta vizibilă cu 0,45 s înainte de termen); câștigă dacă e peste toate ofertele înregistrate ale rundei, inclusiv cele venite după ce s-a uitat; rivalul care pierde astfel un magazin revine ca ofertant ascuns la magazinele la fel de bune. **Validare:** cu numărul de echipe pe care botul l-a văzut în lobby (24 în jocul 7, 27 în jocul 12), reluarea reproduce la credit ce a cumpărat `enhanced_v2` în realitate (Outpost 37 la 26.596 și Outpost 12 la 60.663; Outpost 21 la 1.516 și Outpost 22 la 55.490).
- **Ce am găsit în date:**
  1. **Lobby-ul umflat ne strica licitația.** Botul ține minte cel mai mare număr de echipe văzut; în lobby erau 24 și 27, au jucat 20. Regula „primul magazin e în pericol dacă rivalii au cel puțin atâtea locuri libere câte magazine au rămas" era deci adevărată din prima rundă, iar prima cumpărare trecea la logica `adaptive`: 26.596 pentru un magazin de 117 clienți în runda 4 (jocul 7). Cu numărul exact, regula devine adevărată imediat ce două magazine rămân nevândute (în jocul 17 au rămas zece).
  2. **`enhanced_v2` oferă tot plafonul**, indiferent de oferta vizibilă: 19–21 de mii peste al doilea ofertant, de trei ori. Ce plătește în plus pe primul magazin îi lipsește la al doilea.
  3. **Pornirea după licitație.** În jocul 7 am plecat cu 12.741 și 390 de clienți; Stefan 1 cu 5.116 și 400 de clienți. La tick-ul 100: noi 159.446, el 268.420 (Clove House, plecat cu 7.310: 318.470). Noi: contracte de 3 tick-uri (1,4× prețul de listă pe unitate livrată), magazinul mare vindea 170 de unități pe tick la 36, cel mic a stat închis 15 tick-uri. El: un contract de 5 tick-uri pentru 46 de unități, vândute la 45–46 cât timp erau puține, apoi al doilea magazin din tick-ul 5. Randamentul banilor: 9% pe tick la noi, peste 15% la el. După tick-ul 100 câștigăm 3.960 pe tick, el 4.325.
  4. **Prețurile licitației** (cinci meciuri): magazinele cu două zone se închid la 60–95 de mii aproape tot timpul (mediana 60–81 de mii); cele cu o zonă la o mediană de 4–14 mii și multe rămân nevândute. Ce se vede cu 0,3 s înainte de termen nu mai crește în 65% din runde; cu 0,6 s înainte, în 33–42%.
  5. **Jocul 20 („revenirea").** Diana 3 a fost pe locurile 15–17 până la tick-ul 75 și a câștigat (1.869.035). A vândut la 26 între tick-urile ~60 și 250 (rivalii de zonă la 29–31), ratingul i-a urcat cu 0,006–0,007 pe tick (2,58 → 4,00 la tick-ul 300), apoi a urcat prețul (31, 35, 39). Câștigul ei pe tick: 2.741 → 2.771 → 3.942 → 4.567 → 5.156. **Pe client însă nu a fost mai bună** (3.812 profit pe client, față de 4.250 la β, αZ, Stefan 2 și 3, care au ținut 31–32): a câștigat fiindcă avea cei mai mulți clienți din licitație (484). Tot jocul a avut prețuri mai mici (30–32) și scoruri mai mici decât celelalte.
- **Cele trei schimbări din `enhanced_v4`** (fiecare cu comutatorul ei):
  1. `growth_start`: cât timp banii nu ajung pentru toate unitățile, lungimea contractului este cea cu cel mai mare randament al banilor blocați, socotit la prețul la care se vinde marfa când e atât de puțină, iar banii se împart între magazine proporțional cu ce le lipsește.
  2. `cash_risk`: primul magazin este în pericol când rundele rămase, minus rivalii care pot oferi mai mult decât toți banii noștri (fiecare o singură dată), sunt mai puține de `risk_margin_rounds` (3). Echipele din lobby care nu apar în clasament se numără ca astfel de rivali.
  3. `shade_to_market`: magazinele și plafoanele lui `enhanced_v2`, dar oferta este prețul de bătut plus o acoperire contra ofertelor din ultima clipă. Acoperirea urcă până la ce au costat în licitația asta magazinele comparabile (×1,15) și spre plafon doar când nu mai urmează magazine la fel de bune. Cât din acest spațiu se oferă se învață tot din licitație: 35% acolo unde rundele se închid la oferta care se vedea la ultimul apel, tot spațiul acolo unde magazinele comparabile s-au închis peste ea (rivali care licitează în ultima clipă).
- **Rezultate pe licitațiile reale** (98 de locuri, cinci meciuri; clienți la ratinguri egale / plătit):

| | Cu echipele care au jucat | Cu echipele numărate în lobby |
|---|---|---|
| ce au făcut în realitate echipele înlocuite | 342 / 58.824 | |
| `adaptive` | 267 / 22.104 | 267 / 23.075 |
| `enhanced_v2` | 465 / 85.090 | 443 / 81.386 |
| `gemini-carbon` | 465 / 85.061 | 439 / 77.710 |
| `opus-beta` | 523 / 93.962 | 501 / 91.720 |
| `enhanced_v4` fără `shade_to_market` | 497 / 88.062 | 496 / 88.168 |
| `enhanced_v4` cu acoperirea întreagă mereu (`late_guard` 1) | 514 / 85.168 | |
| **`enhanced_v4`** | **550 / 88.288** | **545 / 87.817** |
| cea mai bună pereche privind înapoi (94.000) | 621 | |

  Pe meciuri (7, 12, 13, 17, 20): `enhanced_v2` 403, 532, 412, 602, 380; `enhanced_v4` 575, 561, 471, 654, 491. Cu alte ipoteze de timp (se uită cu 0,3 / 0,6 / 1,0 s înainte de termen): 537, 545, 525 de clienți.
- **Rezultate în simulator, pe părți** (500 de tick-uri, 30 de jocuri pereche, sămânța `e47`, MacBook):

| Scor față de varianta din stânga | observed19 | pricewar19 | strong19 | strong19, harta implicită | v2copies5 | openai2 secvențial |
|---|---|---|---|---|---|---|
| magazinul: `growth_start` + prima 2, față de `gemini-carbon` (aceeași licitație) | **+5,8% ± 1,4** (28 / 2) | **+12,1% ± 2,4** (28 / 2) | **+2,9% ± 0,8** (29 / 1) | **+3,4% ± 0,9** (27 / 3) | **+3,5% ± 1,3** (25 / 4) | – |
| licitația: `cash_risk` + `shade_to_market`, față de același magazin cu licitația `gemini-carbon` | +0,7% ± 4,6 (16 / 14) | **+31,3% ± 10,0** (25 / 5) | +0,4% ± 2,4 (20 / 10) | +3,9% ± 8,6 (14 / 14) | +0,6% ± 9,1 (16 / 14) | +4,2% ± 5,8 (19 / 11) |

  Doar `growth_start`, fără primă, pe observed19: +6,3% ± 1,4 (27 / 3). Rivalii din simulator licitează toți în ultima clipă, așa că acolo acoperirea învățată urcă spre întreg și licitația nouă ajunge aproape de cea veche; câștigul ei se vede pe licitațiile reale și pe `pricewar19`.
- **Validarea întregului `enhanced_v4`** (`experiments/e47_batch.sh`, Mac mini, 40 de jocuri pereche, sămânța `e45`; scor, locul mediu înainte → după, jocuri în care e mai bun / mai slab):

| Teren | față de `enhanced_v2` | față de `gemini-carbon` |
|---|---|---|
| observed19 (Sunday40) | **+8,3% ± 3,9**, 3,17 → 2,15 (29 / 11) | +4,4% ± 4,0, 2,67 → 2,15 (27 / 13) |
| pricewar19 (Sunday40) | **+40,6% ± 6,7**, 3,10 → 1,25 (37 / 3) | +45,3% ± 7,2, 3,52 → 1,25 (38 / 2) |
| strong19 (hărți generate) | **+10,7% ± 7,6**, 3,65 → 2,33 (35 / 5) | +3,6% ± 4,9, 2,73 → 2,33 (30 / 10) |
| strong19 (harta implicită) | **+20,6% ± 7,1**, 1,88 → 1,10 (31 / 9) | +12,9% ± 6,5, 1,60 → 1,10 (30 / 10) |
| v2copies5 | **+18,7% ± 11,8**, 6,60 → 4,12 (32 / 8) | +6,7% ± 8,1, 4,83 → 4,12 (26 / 14) |
| openai2, o rundă pe rând | locul 4,35 → 4,17 (24 / 16) | +7,0% ± 10,2, 4,70 → 4,17 (27 / 13) |
| openai2, licitație paralelă | +2,0% ± 7,6, 7,50 → 7,20 (17 / 23) | locul 9,05 → 7,20 (31 / 9) |
| investors19 (Sunday40; vezi mai jos) | **+8,6% ± 3,5**, 2,80 → 2,38 (36 / 4) | +4,3% ± 4,1, 2,42 → 2,38 (33 / 7) |

  Unde lipsește procentul, un joc cu scor aproape zero al variantei vechi face raportul de neciti; locul mediu și numărul de jocuri spun același lucru. Linia cu licitația paralelă este măsurată cu ofertele-sămânță încă pornite; cifrele finale pentru paralel sunt mai jos.
- **Rivalul „investitor în rating" (jocul 20):** `rating_investor` în grupa `observed` (0,64 din prețul de profit până la 45% din joc, apoi urcare liniară la 0,96) și terenul `investors19` (7 astfel de rivali, 5 `house_leader`, 4 `human_leader`, 3 `high_pricer`). `enhanced_v4` ține locul mediu 2,38 acolo. Ponderea ratingului nu trebuie schimbată: `rating_weight` 0,3: −4,1% ± 1,1 (2 / 38); 0,8: +0,2% ± 1,1 (21 / 19); 1,2: −3,7% ± 1,7 (8 / 32); pe observed19, 0,8: +0,5% ± 1,0.
- **Live, pe serverul oficial local** (`arena/plans/comeback_444.json`: 20 de echipe = `enhanced_v4`, `enhanced_v2`, `gemini-carbon` și 17 rivali din terenul observed19; 500 de tick-uri, hărți generate; `experiments/results/E47_live_campaign.md`). Toate cele nouă meciuri: reconstituite exact, 0 erori ale agentului, 0 căderi pe strategia de rezervă, 0 termene ratate, cel mult 6,2 ms pe decizie.

| Meci | `enhanced_v4` | `enhanced_v2` | `gemini-carbon` |
|---|---|---|---|
| secvențial 1 (înainte de acoperirea învățată) | locul 7, 2.356.846 (362 de clienți pentru 7.102) | locul 3, 2.976.565 | locul 6, 2.463.231 |
| paralel (idem) | locul 8, 2.549.775 | locul 7, 2.599.941 | locul 3, 3.121.421 |
| secvențial 2 (idem) | locul 2, 3.170.237 | locul 3, 2.782.469 | locul 1, 4.907.039 |
| **secvențial 1, versiunea finală** | **locul 1, 3.954.592** (675 de clienți pentru 44.158) | locul 4, 3.412.936 | locul 3, 3.453.755 |
| **paralel, versiunea finală** | **locul 2, 2.965.031** | locul 1, 3.270.987 | locul 6, 2.370.956 |
| **secvențial 2, versiunea finală** | **locul 4, 2.550.432** | locul 7, 2.066.474 | locul 1, 3.478.600 |
| secvențial 1, a treia campanie (numele `4:44_comeback`) | **locul 1, 3.354.079** | locul 5, 2.718.053 | locul 6, 2.682.262 |
| paralel, a treia campanie | locul 7, 2.044.047 (352 de clienți pentru 84.706) | locul 2, 3.191.701 | locul 3, 3.187.135 |
| secvențial 2, a treia campanie | locul 6, 2.329.141 | locul 1, 3.134.766 | locul 7, 2.243.068 |

  Versiunea finală, șase meciuri: în secvențial locurile 1, 4, 1, 6 (`enhanced_v2`: 4, 7, 5, 1; `gemini-carbon`: 3, 1, 6, 7); în paralel 2 și 7 (`enhanced_v2`: 1 și 2). Profit pe client și tick, media primelor șase meciuri: `enhanced_v4` 10,92, `gemini-carbon` 10,42, `enhanced_v2` 9,93. Primul meci a arătat defectul acoperirii fixe de 35%: cu `enhanced_v2` și `gemini-carbon` în același meci, care oferă tot plafonul în ultima clipă, `enhanced_v4` a pierdut toate magazinele bune și a rămas cu două ieftine. De aici acoperirea învățată din licitație (schimbarea 3); pe licitațiile reale ea nu costă nimic (550 de clienți față de 548 cu acoperirea fixă).
- **Licitația paralelă (`ZONE_PARALLEL`), după campania a treia:** în paralel strategia licita ca `gemini-carbon`, cu ofertele lui „sămânță" (o ofertă mică, devreme, pe un magazin din lot: `parallel_seed_share` 0,025). Live a ieșit pe locul 7 (352 de clienți pentru 84.706), iar în simulator, pe `investors19`, în 6 din 40 de jocuri a plătit 94% din bani pentru 400–600 de clienți acolo unde `enhanced_v2` plătea 6–7% pentru 680–900: sămânța câștiga devreme un magazin mediocru și ocupa un loc (același joc, cu și fără semințe: locul 5 cu 547 de clienți, respectiv locul 1 cu 897). Semințele sunt acum oprite în tabelul strategiei (`parallel_seed_share = 0`); `gemini-carbon` le păstrează. Fără ele, licitația paralelă cumpără exact ca `enhanced_v2` (aceiași clienți, joc cu joc), iar magazinul nou face diferența. Față de `enhanced_v2`, 40 de jocuri pereche, sămânța `e47`, MacBook:

| | observed19 | investors19 | pricewar19 | strong19 | strong19, harta implicită | v2copies5 | openai2 |
|---|---|---|---|---|---|---|---|
| scor | **+8,6% ± 0,9** | **+3,7% ± 0,8** | **+4,3% ± 0,9** | **+7,6% ± 0,9** | **+8,7% ± 1,0** | **+31,7% ± 16,9** | +2,1% ± 4,1 |
| mai bun / mai slab | 40 / 0 | 37 / 3 | 38 / 2 | 40 / 0 | 40 / 0 | 33 / 7 | 22 / 18 |

  Contra boților OpenAI din runda 2 (cei mai tari la licitația paralelă) rămânem la egalitate cu `enhanced_v2` și peste `gemini-carbon` (mai bun în 29 din 40, +38 de clienți).
- **Suita de teste:** 1.556 trec; pică unul singur, cel cunoscut dinainte de pe ramura colegilor (`test_opponents_opus.py`, `opus-alpha` într-o licitație paralelă pe hartă necunoscută), fără legătură cu `enhanced_v4`.
- **Ce nu a mers:** o licitație „cu plan" (cumpără dacă magazinul de acum plus cel mai bun partener plătibil bate cea mai bună pereche planificabilă, cu prețurile învățate din licitația curentă). Pe aceleași 98 de locuri: 442 de clienți pentru 75.310, sub `enhanced_v2`. Cumpăra devreme un magazin slab „de ancoră" și apoi nu mai avea loc pentru magazinele bune ieftine de la sfârșit. Scoasă din cod.
- **Limite:** cinci licitații reale, pe două hărți, cu aceleași 20–30 de echipe; reluarea nu știe cum ar fi reacționat rivalii la ofertele noastre (ține doar cont că rivalul învins revine); `enhanced_v4` nu a jucat încă pe un server real cu alte echipe (doar pe serverul oficial local, contra boților noștri); în simulator licitația nouă este neutră contra rivalilor care licitează toți în ultima clipă. Pornirea rapidă este măsurată în simulator și live local, unde rivalii sunt ai noștri. 
- **Decizie (6 decembrie, 04:44):** cu acordul lui Andrei, strategia este cea implicită pe ramura `openai-arena` și se numește de acum **`4:44_comeback`** (`strategy.name` și tabelul `[strategy."4:44_comeback"]` din `config/defaults.toml`; implicită și în lansatorul `arena/remote.py`). Numele vechi, `enhanced_v4`, rămâne acceptat peste tot (registru, arenă, `SPICEBOT_STRATEGY__NAME=enhanced_v4`), iar setările date prin variabile de mediu se scriu cu el, fiindcă numele unei variabile nu poate conține două puncte: `SPICEBOT_STRATEGY__ENHANCED_V4__LATE_GUARD=0.5`. Fișierul, clasa și intrările de mai sus din jurnal păstrează numele `enhanced_v4`. Înapoi la strategiile dinainte: `SPICEBOT_STRATEGY__NAME=enhanced_v3` sau `enhanced_v2`. Verificare prin comanda reală `spicebot simulate` cu configurația implicită (20 de echipe, 500 de tick-uri, semințele 1–4): locurile 1, 1, 2, 1, fără erori.

## E48 — Jocurile reale reluate cu magazinul nostru în locul unei echipe, și reglajul lui `4:44_comeback` pe ele

- **Unealta: `experiments/game_replay.py`.** Exporturile serverului de antrenament au toate acțiunile angajate ale fiecărei echipe: adjudecările, fiecare contract semnat și anulat (logul serverului, în ordinea în care au luat lacătul jocului) și fiecare schimbare de preț (`db/price_changes.csv`). Date motorului nostru de reguli în aceeași ordine, **refac jocul înregistrat exact: toate cele cinci meciuri, 500 de tick-uri fiecare, zero nepotriviri la totalurile pe tick și scoruri finale identice cu ale serverului pentru toate echipele.** Apoi acțiunile unei echipe se scot și magazinele ei sunt conduse de un agent de-al nostru, prin aceeași `Observation` ca botul real, o dată pe tick; echipa păstrează magazinele câștigate și banii rămași după licitație, deci se măsoară magazinul: aprovizionare, prețuri, rating. Rivalii fac ce au făcut (prețuri și comenzi înregistrate); ce vând, care contracte ale lor primesc capacitate și cum li se mișcă ratingul calculează motorul. Acțiunile noastre se pun fie înaintea, fie după cele ale rivalilor din același tick (`--when`), cele două capete ale ordinii la cozile furnizorilor; cifrele de mai jos sunt media lor.
- **Validarea cu propriul loc:** `enhanced_v2` pus în locul lui „Byte M3 Pro" dă 1.761.098 în jocul 7 (înregistrat 1.743.864, +1,0%) și 1.868.038 în jocul 12 (1.839.688, +1,5%), cu ratingul 4,22 și 4,02 (real 4,16 și 3,99) și prețul mediu 35,2 și 35,0 (real 35,2 și 35,0).
- **Aceleași magazine, aceiași bani, alt magazin** (toate cele 83 de locuri cu două magazine din cele cinci meciuri, ambele ordini: 166 de reluări):

| Strategia | Scor mediu | Loc mediu (proprietarii reali: 9,52) | Rating final | Preț mediu |
|---|---|---|---|---|
| `enhanced_v2` | 1.786.102 | 6,39 | 3,96 | 34,8 |
| `gemini-carbon` | 1.750.348 | 6,71 | 4,00 | 34,4 |
| `4:44_comeback` din E47 | 1.915.217 | 5,20 | 4,17 | 34,3 |
| **`4:44_comeback` cu setările de mai jos** | **2.010.656** | **4,46** | 4,53 | 33,6 |

  `gemini-carbon` depinde mult de ordinea la cozi: în locul nostru din jocul 7, cu acțiunile după ale rivalilor, are 28.425 la tick-ul 100 (1.472.917 la final); cu ele înainte, 267.528 (2.128.406). Oferă prețul de listă furnizorilor care par liberi și pierde coada în fața celor care oferă +1.
- **Ce oferă rivalii reali la furnizorul cel mai ieftin** (din `db/contracts.csv`, pe volum): în jocurile 7 și 12, 56–62% din volum la listă + 1 sau mai mult; în 13 și 20, 31–35%; în 17, 8%. Liderii „House" și boții „Diana" plătesc prețul de listă și iau totuși 62–86% din marfă de acolo, fiindcă țin capacitatea cu contracte lungi reînnoite; Stefan plătește +1, Ioan 1 +2.
- **Reglajul pe jocurile reale** (scor mediu pe cele 166 de reluări, față de `4:44_comeback` din E47):

| Schimbare | Scor | Loc mediu |
|---|---|---|
| fără `growth_start` | −4,6% | 5,97 |
| fără `uncap_free_after_tick` (al lui `gemini-carbon`) | −3,5% | 5,27 |
| `rating_weight` 0,3 / **0,8** / 1,2 / 2,0 | −5,1% / **+1,1%** / −1,8% / −6,2% | 6,06 / 4,87 / 5,22 / 5,71 |
| `queue_premium` 2 (mereu +2) | −0,9% | 5,22 |
| `evidence_premium` 0 / 3 / 5 | −0,2% / −0,7% / −0,7% | 5,30 / 5,32 / 5,32 |
| `unpressured_free_ratio` 0 (mereu +1 la furnizorii disputați) | +1,2% | 4,99 |
| **`evidence_tightens`** (regula nouă, vezi mai jos) | **+3,5%** | 4,69 |
| `max_cash_share` 0,9 | +0,6% | 5,16 |
| `atomic_slot_roll`, `cliff_queue_premium` 2, `contention_factor`, `rival_tomography`, `roll_budget_share` | −0,4% … +0,1% | |
| `min_margin` 0,15, `queue_patience_ticks` 4, `initial_supply_share` 0,8, `fair_share_factor` 1,5 (peste combinație) | +0,4% … +0,6% fiecare | neadoptate: prea mici ca să le cred pe cinci meciuri |

- **Regula nouă, `evidence_tightens`:** un furnizor la care un contract de-al nostru a pierdut coada în ultimele `evidence_memory` (50) tick-uri primește prima și când arată loc liber. `gemini-carbon` îi oferea din nou prețul de listă (regula lui „fără presiune") și pierdea din nou, fiindcă mai mulți boți iau aceeași capacitate liberă în același tick și ofertele mai mari trec primele. Câștigă de trei ori cât „mereu +1" pentru că plătește doar unde s-a pierdut ceva.
- **Verificarea în simulator, unde rivalii reacționează** (30 de jocuri pereche față de `4:44_comeback` din E47): „mereu +1" pierde 1,9–3,3% pe observed19, strong19 și v2copies5 (acolo nimeni nu se bate pe cozi), deci nu a fost adoptat. `evidence_tightens` cu prima 2: −0,5% ± 0,7, −0,7% ± 0,7 și −0,4% ± 0,5 pe aceleași terenuri (în zgomot), **+3,3% ± 1,2** pe pricewar19 și **+6,3% ± 2,1** pe openai2; cu prima coborâtă la 1 pierde 6,2% pe pricewar19, deci prima rămâne 2. `rating_weight` 0,8 pierde 1,5% pe strong19 și v2copies5; 0,65: +0,3% ± 0,9 (observed19), +1,3% ± 0,9 (investors19), −0,3% ± 0,8 (v2copies5), −1,0% ± 0,8 (strong19). `max_cash_share` 0,9: +0,4% și −0,3%.
- **Adoptat în `[strategy."4:44_comeback"]`:** `evidence_tightens = true`, `rating_weight = 0,65` (între ce cer jocurile reale, 0,6–0,9, și ce suportă simulatorul), `max_cash_share = 0,9`. Tot aici: în ultimele `safety_rounds` runde ale unei licitații cu o rundă pe rând, plafonul ofertei pentru un loc încă liber urcă până la plafonul lui `enhanced_v2` (pe licitațiile reale reluate nu schimbă nimic: 550 de clienți, +33 de credite plătite).
- **Față de proprietarii reali, loc cu loc** (versiunea finală, media celor două ordini): magazinul nostru face mai mult decât proprietarul real în **80 din 83 de locuri**; în locurile primelor cinci echipe din fiecare meci, în **22 din 24**, în medie cu +10,5%. Exemple: locul lui Nutmeg House din jocul 7: 2.541.316 față de 2.530.504; al Dianei 2 din jocul 12: 2.887.386 față de 2.771.469; al Dianei 2 din jocul 17: 3.379.088 față de 3.178.791; al Dianei 3 din jocul 20: 2.233.966 față de 1.869.035. Mai slab doar în locul lui Clove House (jocul 7, −1,4%), al Dianei 1 (jocul 17, −4,7%) și al Dianei 3 (jocul 17, −1,4%). În locul nostru din jocul 7: 2.121.490 față de 1.743.864 (+21,7%).
- **Validarea finală în simulator** (`experiments/e48_final.sh`, 40 de jocuri pereche, sămânța `e48f`; secvențial pe Mac mini, paralel pe MacBook). Scor, locul mediu înainte → după, jocuri mai bune / mai slabe:

| Teren | față de `enhanced_v2`, o rundă pe rând | față de `enhanced_v2`, licitație paralelă | față de `4:44_comeback` din E47 (rundă pe rând / paralel) |
|---|---|---|---|
| observed19 | **+12,4% ± 4,0**, 3,58 → 2,40 (32 / 8) | **+8,6% ± 0,9**, 2,42 → 1,82 (40 / 0) | −0,1% ± 0,7 / +0,7% ± 0,8 |
| investors19 | **+15,1% ± 7,0**, 3,45 → 2,42 (39 / 1) | **+4,5% ± 0,8**, 2,35 → 2,12 (38 / 2) | −0,4% ± 0,8 / +0,1% ± 0,8 |
| pricewar19 | **+48,2% ± 9,6**, 3,30 → 1,48 (37 / 3) | **+9,8% ± 1,3**, 2,42 → 1,82 (39 / 1) | **+4,0% ± 1,2** / **+3,8% ± 1,3** |
| strong19 | +2,1% ± 3,7, 2,48 → 2,02 (32 / 8) | **+6,0% ± 1,0**, 2,20 → 1,88 (40 / 0) | −1,0% ± 0,7 / −0,1% ± 0,7 |
| strong19, harta implicită | **+18,5% ± 7,6**, 1,75 → 1,12 (34 / 6) | **+10,6% ± 1,1**, 3,83 → 2,67 (40 / 0) | – |
| v2copies5 | **+11,2% ± 8,4**, 5,72 → 4,30 (27 / 13) | **+44,2% ± 24,8**, 7,75 → 4,60 (27 / 13) | −1,2% ± 0,6 / +0,6% ± 0,9 |
| openai2 | **+14,9% ± 6,4**, 4,28 → 3,30 (33 / 7) | **+16,5% ± 5,8**, 6,28 → 4,33 (33 / 7) | **+4,9% ± 2,6** / **+11,0% ± 3,4** |

  Setările din E48 costă circa 1% pe strong19 și v2copies5 cu o rundă pe rând (11 jocuri mai bune, 29 mai slabe) și aduc 4–11% contra rivalilor care se bat pe cozile furnizorilor; pe jocurile reale reluate aduc 5,0%. Contra boților OpenAI în licitația paralelă, unde `enhanced_v2` și versiunea din E47 erau la egalitate, acum este +16,5%.
- **Ce am învățat de la rivali** (din exporturi), și ce face `4:44_comeback` cu fiecare:
  - *Bune:* (1) mulți clienți de la licitație, cu aproape toți banii (Diana: 85–93% pe un magazin de top și unul ieftin; Nutmeg: două magazine cu două zone, târziu) → oferta la prețul pieței cumpără 550 de clienți în medie pe licitațiile lor; (2) pornire cu contracte de 5 tick-uri, preț de raritate și ambele magazine deschise (Stefan, Clove) → `growth_start`; (3) preț sub media zonei până la rating 5, apoi peste (House, Stefan, Diana) → `rating_weight` 0,65, ratingul final urcă de la 4,2 la 4,5; (4) furnizorii ieftini ținuți cu contracte lungi (House, Diana) → `uncap_free_after_tick` și `evidence_tightens`; (5) preț urcat și stoc lichidat în ultimele tick-uri → arbitrajul de final al lui `gemini-carbon`.
  - *Greșeli de evitat:* (1) preț mare indiferent de zonă, rating prăbușit la 0,5–2,4 (Sniper, Q Jumper, Echipa 13 și 14); (2) cerere servită doar 70–77% (Rival Leader, Sniper în jocul 12); (3) toți banii la licitație, nimic pentru marfă (Stefan 2 în jocul 7: 533 de credite rămase, 743.536 la final cu 376 de clienți); (4) un singur magazin sau niciunul (Mace, Anise; cei trei „Stefan" din jocul 17); (5) sume fixe mari pe magazine cu o zonă (boții „House": 35.750 și 25.700; Wildcard1: 89.027); (6) contracte scurte tot jocul (π, φ, Bot 5: 8–18 tick-uri, 24–26 pe unitate); (7) investiția în rating dusă prea departe (Diana 2 în jocul 20: locul 15 cu 2.908 pe client). Reluările arată că magazinul nostru nu face niciuna: 100% cerere servită, două magazine în toate cele 98 de locuri reluate, 3% din bani păstrați de magazin.
- **Limite:** rivalii din reluare nu reacționează la noi (cei mai mulți au prețuri după program, dar nu toți); cinci meciuri, două hărți, aceleași echipe; `rating_weight` și `max_cash_share` sunt reglate pe aceste cinci meciuri și doar verificate în simulator; reluarea jocului păstrează magazinele proprietarului real, deci nu spune nimic despre licitație (pentru ea: `auction_replay.py`).

## E49 — Primul meci real al lui `4:44_comeback`: cinci instanțe în același joc (6 decembrie, 06:56–07:13)

- **Ce:** la cererea lui Andrei, cinci instanțe ale aceleiași strategii („Byte M3 Pro" … „Byte M3 Pro 5") pe serverul neoficial de antrenament, harta Sunday40, 18 echipe, 500 de tick-uri. Înainte de el operatorii au pornit și anulat trei jocuri (două după 2–3 runde de licitație, unul după 30 de runde, fără tick-uri). Rulările sunt în `battles/20261206-0632…0639-4_44_comeback-*`; exportul serverului nu îl avem încă.
- **Rezultat:** locurile **3** (2.026.025), **5** (1.911.716), **8** (1.833.141), 15 (980.308) și 16 (769.257) din 18; câștigător `g5` cu 2.183.241. Nicio eroare a agentului, nicio cădere pe strategia de rezervă, nicio acțiune respinsă în joc, în niciuna dintre cele cinci instanțe.
- **De ce două instanțe au rămas cu un singur magazin și toate au plătit mult:** cele cinci voiau aceleași magazine și s-au supralicitat. La Outpost 04 rivalul cel mai bun oferise 1.500; ale noastre au urcat singure la 34.775, 41.754 și 42.725. În ultimele runde au plătit 45.244, 50.255 și 51.282 pe magazine cu o singură zonă. Reluarea aceleiași licitații din jurnalul unui bot (`experiments/journal_auction.py`), cu celelalte patru instanțe scoase: o singură instanță cumpără Outpost 14 la 4.005 și Outpost 04 la 26.516, în total 30.521; `enhanced_v2` ia aceleași două magazine cu 58.000.
- **Terenul de azi:** echipe noi („g3", „g4", „g4a", „g5", „Durlea-1", „Distilled Diana / Stefan / Erikobot") și oferte mult mai mari pe magazinele cu două zone: 14 vândute la o mediană de 79.407 (69–92 de mii pentru cele de top, cu oferte deschise din prima secundă a rundei), dar trei dintre ele foarte ieftin (Outpost 07 la 50 de credite, Outpost 04 la 1.500 înaintea noastră, Outpost 22 la 31.899). Magazinele cu o zonă: mediana 3.793, nouă nevândute.
- **Încercat și respins:** un filtru „la îndemână" (un magazin viitor contează ca alternativă doar dacă magazinele comparabile s-au închis sub plafonul nostru), ca botul să nu mai păstreze ultimul loc pentru magazine de 90 de mii. Pe cele cinci licitații înregistrate: 365 de clienți în loc de 550 (umple locurile prea devreme cu magazine slabe). Scos.
- **Concluzii:** (a) strategia a jucat curat pe un server real și, acolo unde a avut două magazine, a terminat în primele opt chiar plătind 76–94 de mii din cauza propriilor copii; (b) mai multe instanțe ale aceleiași strategii în același joc se sabotează la licitație: la concurs, o echipă, un bot; (c) o singură instanță ar fi plătit azi jumătate din cât ar fi plătit `enhanced_v2` pentru aceleași magazine.
- **Limite:** un singur meci; fără exportul serverului nu putem compara magazinul nostru cu al rivalilor loc cu loc, ca în E48.

## E50 — `4:44_comeback` și `apex_predator` în aceleași meciuri reale, și `apex_444` (6 decembrie, 07:31–08:40)

- **Ce:** două meciuri pe serverul neoficial de antrenament cu trei instanțe `4:44_comeback` (ramura `openai-arena`, addfe69) și două `apex_predator` (ramura `apex-predator`, 8d27910), 19 echipe, 500 de tick-uri: primul pe Sunday40 (07:31–07:57, jucat până la capăt), al doilea pe o hartă nouă (08:02–08:19, oprit de operatori la tick-ul 339). Rulările sunt în `battles/20261206-07*`; exportul serverului nu îl avem. Tabelul pe echipe se face din ce a adunat lansatorul, cu `experiments/match_snapshots.py` (magazine, preț plătit, clienți după regula serverului, venituri, profit pe client).
- **Meciul 1, final:** `apex_predator` locul **3** (2.128.462; două magazine, 63.860) și 16 (un magazin); `4:44_comeback` locul **5** (1.889.062; două magazine, 94.007), 15 și 17 (câte un magazin). Câștigător `αζ` cu 2.708.267. **Meciul 2, la tick-ul 331:** `apex_predator` locul **1** (1.599.264) și 8; `4:44_comeback` locurile 3, 5 și 12.
- **Magazinul lui `apex_predator` este cel mai eficient din tot terenul.** Profit pe client (scorul final minus cash-ul rămas după licitație, împărțit la clienții medii): în meciul 1 `apex_predator` 4.995 și 4.989, `4:44_comeback` 4.370, 4.112 și 4.151, cei mai buni rivali 4.772 (`g4`) și 4.739; în meciul 2 (până la tick-ul 331) 3.013 și 2.792 față de 2.714, 2.412 și 2.313. Veniturile pe client sunt aceleași la toți (11.270–11.570 în meciul 1): diferența este la cost. După tick-ul 40, `4:44_comeback` a comandat 60% din marfă la furnizorii ieftini cu 20 (lista 18, adică +2: prima de dovadă rămâne aprinsă aproape tot meciul) și 17% la 21; `apex_predator` 60% la preț de listă, 18% la +1 și 22% la 21. În regim (tick-urile 122–328) asta înseamnă 8,8 credite pe client și tick față de 9,9; în tick-urile 40–122, 5,0–6,0 față de 7,7–9,4.
- **Licitația, cu mai multe instanțe ale noastre în joc, nu spune nimic despre strategie:** cele trei `4:44_comeback` au oferit aceleași sume la câteva credite distanță (40.695, 40.697, 40.704) și au rămas cu 1, 2 și 1 magazine, plătite 92.749, 94.007 și 52.965. Reluarea licitației din jurnal cu o singură instanță contra rivalilor reali (`experiments/journal_auction.py`): `4:44_comeback` cumpără Outpost 04 și Outpost 40 cu 31.009 (468 de clienți); regula lui `enhanced_v3`, pe care o folosește `apex_predator`, cumpără Outpost 04 și Outpost 05 cu 63.860 (411 clienți), exact ce a cumpărat în realitate „Byte M3 Pro 5".
- **Rețeaua, în ultimele runde ale licitației din meciul 1:** serverul a răspuns lent. 12 oferte decisive au primit `ReadTimeout` (cele mai multe au fost totuși înregistrate) și trei boți de-ai noștri au primit `ConnectTimeout` la aceeași rundă: ofereau 35.433, 53.382 și 54.370 pe Outpost 15, care s-a vândut cu 26.311 echipei „Durlea-1" (336 de clienți, locul 4 la final). Cauza: citirile dinaintea ofertei (`prewarm_ms`) sunt tăiate la momentul plecării ofertei; dacă serverul nu le-a răspuns până atunci, conexiunile lor se închid și oferta trebuie să deschidă una nouă în cele ~0,2 s rămase. În cele opt rulări reale de dinainte nu s-a întâmplat niciodată. La începutul fazei de joc, aceeași încetineală a deschis întrerupătorul de circuit pentru câteva secunde (comenzi și prețuri sărite).
- **`apex_444`** (`src/spicebot/strategy/apex_444.py`, ramura `apex-444` = `apex-predator` + `openai-arena`): un agent din fiecare strategie, fiecare întrebat pentru jumătatea lui de joc și niciunul modificat. Ofertele pentru runde una câte una vin de la `4:44_comeback`, prețurile și contractele de la `apex_predator`; fiecare setare rămâne în tabelul strategiei care o deține. Rundele deschise împreună merg la strategia numită în `[strategy.apex_444] parallel` (implicit `4:44_comeback`). Verificat: pe cele trei licitații reale de azi cumpără exact ce cumpără `4:44_comeback` (62.617, 30.521 și 31.009, față de 74.371, 58.000 și 63.860 la `apex_predator`); în reluarea unui meci înregistrat magazinul lui dă exact scorul lui `apex_predator` (jocul 7, locul nostru: 2.116.107 la amândouă).
- **Dueluri pe aceleași jocuri** (Mac mini, 30 de jocuri pereche pe celulă, 500 de tick-uri; `experiments/e50_batch.sh`, rezultate în `experiments/results/E50_duels.md`):

| Teren (hartă) | `apex_444` față de `apex_predator` (același magazin, altă licitație) | `apex_444` față de `4:44_comeback` (aceeași licitație, alt magazin) |
|---|---|---|
| clonele jocului 7 (Sunday40), secvențial | **+9,6% ± 5,9%**, +38 clienți, 22–8 | **+4,2% ± 0,8%**, 29–1 |
| clonele jocului 20 (practice20), secvențial | +3,1% ± 6,1%, 17–13 | **+2,8% ± 1,1%**, 26–4 |
| clonele jocului 17 (practice17), secvențial | +2,5% ± 3,2%, 21–9 | — |
| observed19 (Sunday40), secvențial | +1,9% ± 3,6%, 16–14 | **+3,4% ± 0,8%**, 29–1 |
| investors19 (Sunday40), secvențial | +0,3% ± 1,0%, 17–13 | — |
| strong19 (hartă generată), secvențial | +2,6% ± 4,2%, 18–12 | **+2,4% ± 1,0%**, 24–6 |
| strong19 (hartă generată), paralel | +13,3% ± 12,8%, +50 clienți, 20–10 | **+2,3% ± 0,9%**, 25–5 |
| observed19 (Sunday40), paralel | +0,1% ± 0,7%, 12–18 | — |
| clonele jocului 20 (practice20), paralel | +3,4% ± 5,1%, 11–19 | — |

  Niciunde sub părinți. Magazinul lui `apex_predator` câștigă peste tot, cu interval strâns; licitația lui `4:44_comeback` câștigă clar pe clonele jocului 7 și în medie pe rest, cu interval larg.
- **Un scor pentru o licitație** (`scor*` în `auction_replay.py` și `journal_auction.py`): 4.500 de credite pe client (meciurile reale s-au terminat la clienți × 4.000–5.300) plus valoarea cash-ului rămas după curba modulului de aprovizionare (un credit valorează 9 lângă zero, 4 la 8.000, 2 la 15.000, 1 de la 25.000). Vechiul `net*` socotea un client 2.000 de credite, adică prețuia cash-ul de peste două ori prea mult. Pe cele 98 de locuri din cele cinci exporturi: echipele reale 1.644.177, `enhanced_v2` = `apex_predator` 2.064.553, `4:44_comeback` **2.448.936** (+18,6%).
- **Ce au făcut liderii meciului 1:** `αζ`, `g5`, „Echipa 13" și „Distilled Diana 1" au plătit 86–95 de mii pe un magazin cu două zone (439, 381, 400 și 323 de clienți medii) și au luat al doilea cu 836–5.585 (124–243 de clienți). Opt magazine au rămas nevândute, câte două în zonele T07 și T11: un al treilea magazin acolo ar fi adus ~155 de clienți pe un credit. Pe treimi de licitație, în cinci din șapte licitații reale prețul median al magazinelor cu mai multe zone scade de la început spre sfârșit (75,9 → 60,4 → 48,7 de mii în jocul 7; 77,8 → 62,7 → 59,6 azi), iar ultimele cinci runde de azi au avut oferte rivale de ~2.500 pe trei magazine cu două zone.
- **Echipele din lobby care nu joacă:** cu ele numărate ca rivali (24 și 27 în loc de 20 în jocurile 7 și 12, una în plus în jocurile 17 și 20), `4:44_comeback` cumpără pe cele cinci licitații vechi 529,0 clienți (scor* 2.448.936); cu numărul echipelor care joacă, 549,9 (2.540.861, +3,8%). La `enhanced_v2`: 2.064.553 față de 2.167.372. `apex_predator` își corectează singur numărul din clasament (`auction_playing_teams`); `apex_444` face acum același lucru pentru agentul de licitație (`[strategy.apex_444] playing_teams`, pornit). `4:44_comeback` singur, pe `openai-arena`, nu are corecția.
- **Încercat și respins** (pe licitațiile reale, cu `scor*`): o evaluare a magazinelor care ține cont că o parte rămân nevândute (rivalii cumpără doar cota de magazine pe care o vinde licitația, cele mai bune întâi): în locul nostru de azi +15,5% (două magazine cu două zone în loc de unul), dar pe toate locurile −5,8% azi și −2,1% pe cele cinci exporturi vechi; `patient_share` 1,0 (2.436.562 pe exporturi; azi 2,93M în loc de 3,54M și 2,11M în loc de 2,24M), `late_guard` 1,0 (2.378.316), `urgent_share` 1,0 (2.418.473), `reference_markup` 1,3 (2.413.803), `split_high` 0,95 (nicio schimbare), `seed_share` 0,01 (2.446.022), fără regula chilipirului (2.437.140 pe exporturi; azi +0,94M într-o licitație și −0,30M în alta), chilipir la 8% (+0,6%, în zgomot). Regula „ancoră" (un magazin bun și ieftin devreme când două magazine de top nu încap în buget) nu s-a declanșat în nicio licitație de azi cu o singură instanță; „ultimul loc plătește prețul pieței" a cumpărat magazine mijlocii la 61–69 de mii. Niciuna nu a intrat în cod.
- **Protecția ofertei decisive** (`[auction] bid_connection`, **oprită implicit**; `bid_warm_ms` 1500): ofertele pleacă pe o conexiune a lor, deschisă sau verificată cu o citire ușoară cu 1,5 s înainte și pe care nu o folosește nimic altceva, iar întrerupătorul de circuit nu mai reține nicio ofertă. Momentul plecării ofertei nu se schimbă. Teste: `tests/unit/test_client.py`, `tests/unit/test_bot_lifecycle.py`.
- **Live, pe serverul oficial local** (Mac mini, `arena/plans/apex_444.json`: `apex_444`, `apex_predator`, `4:44_comeback` și 17 rivali din terenul observed19; 500 de tick-uri, hărți generate; campaniile `e50-a` și `e50-b`, a doua cu `bid_connection` pornit prin `ARENA_BID_CONNECTION=1`). Patru meciuri, toate reconstituite exact, 0 termene ratate, 0 tick-uri întârziate, nicio problemă în fișa de sănătate. Locul 1 a fost de fiecare dată unul dintre cei trei boți ai noștri: secvențial `apex_444` 1 (4.022.742), `4:44_comeback` 2, `apex_predator` 3; paralel `apex_predator` 1, `apex_444` 6, `4:44_comeback` 7; cu protecția pornită, secvențial `apex_predator` 1, `4:44_comeback` 2, `apex_444` 10 (cele două care licitează la fel și-au luat magazinele una alteia), paralel `apex_444` 1 (4.379.448), `4:44_comeback` 2, `apex_predator` 3.
- **Exportul meciului 1** (jocul 67, `battles/exports/20261206-073345-game67-practice-fixed`; reluarea lui dă exact cifrele serverului, 500 de tick-uri):
  - *Licitația, din fiecare loc rămas după ce scoatem celelalte patru instanțe ale noastre* (`auction_replay.py --drop`, 15 locuri): echipele reale 446,7 clienți pentru 67.369 (scor* 2.099.900); `enhanced_v2` = `apex_predator` 424,7 pentru 63.860 (2.016.815); `4:44_comeback` **586,9 pentru 62.806 (2.747.655, +36%)**.
  - *Magazinul, cu agentul nostru în locul fiecărei echipe cu două magazine* (`game_replay.py`, 13 locuri × 2 ordini): `apex_predator` 2.075.824 (loc mediu 4,46), `4:44_comeback` 2.166.141 (3,88), `enhanced_v2` 1.828.891 (6,31). Pe hârtie, deci, magazinul lui `4:44_comeback` este cu 4,4% peste al lui `apex_predator`, invers decât a ieșit în meci. Două lucruri explică diferența: în locul nostru din meci („Byte M3 Pro", 5.993 cash după licitație) reluarea dă `apex_predator` peste `4:44_comeback` cu 6% (pornirea cu bani puțini), iar botul nostru real a făcut cu 7% mai puțin decât reluarea lui în același loc (1.889.062 față de 2,02–2,04M: comenzi și prețuri pierdute la începutul jocului, când serverul nu răspundea, pe runtime-ul vechi); `apex_predator` a făcut în meci cât în reluare (2.128.462 față de 2,08–2,29M). În reluare rivalii nu răspund la prețurile noastre; în simulator, unde răspund, câștigă magazinul lui `apex_predator`.
  - *Cu magazinul nostru în locul lui `αζ`* (aceleași două magazine): 3,10–3,25M față de 2.708.267 cât a făcut `αζ`. A câștigat prin magazinele cumpărate, nu prin cum le-a condus.
  - *Cea mai bună pereche de magazine, retrospectiv, pentru un nou-venit* (o ofertă cu un credit peste cea mai mare înregistrată): 780 de clienți pentru 30.426, ambele în ultimele două runde (Outpost 15 la 26.312 și Outpost 22 la 4.114). În cele șase licitații cu export, cel puțin un magazin al perechii ideale vine după runda 25, iar în patru din șase amândouă vin după runda 35: la sfârșit rivalii nu mai au locuri sau bani. Cu cel mult doi rivali bogați (loc liber și peste 40.000) rămași, niciun magazin cu două zone nu s-a vândut peste 26.311. `4:44_comeback` este la nivelul perechii ideale în jocurile 7 și 12 și cu 25–33% sub ea în celelalte patru.
- **Concluzii:** (a) cele două strategii sunt bune la jumătăți diferite de joc, iar împreună sunt peste amândouă pe fiecare teren măsurat; (b) o echipă, un bot: instanțele aceleiași strategii se sabotează la licitație; (c) pe terenul de azi cel mai mult s-a câștigat cu un magazin de top plătit aproape cu tot bugetul și un al doilea aproape gratis, lucru pe care nicio strategie de-a noastră nu îl face încă.
- **Limite:** două meciuri reale, al doilea neterminat și fără export; în reluări rivalii nu reacționează la noi; duelurile sunt pe simulator, unde licitația este un model; cele patru meciuri live locale sunt prea puține pentru o medie, arată doar că totul rulează curat.

## E51 — Cât de mult prețuiește magazinul ratingul: rivalii de top țin prețul la media zonei, ai noștri peste ea

- **De la ce am pornit:** în meciul real din 6 decembrie (jocul 67) aproape toți rivalii din față au terminat cu ratingul 5,00 la ambele magazine (`αζ`, „Durlea-1", `g4`, „Rival Leader", „Echipa 13/14", „Distilled Stefan/Erikobot"), iar magazinele noastre cu 3,34–4,52. Prețurile din export (`db/price_changes.csv`) arată de ce: ei țin 28–31 până pe la tick-ul 250–300 și urcă abia apoi spre 40 (optimul pe tick, (R + cost)/2 ≈ 41), unde ajung toți la final; ai noștri sunt la 36 încă de la tick-ul 250. Față de media zonei: `αζ` −3% tot meciul, `g5` și „Durlea-1" la medie; `apex_predator` +3,2% → +7,5%, `4:44_comeback` −0,5% → +5…+10%. La +5…+10% peste medie, termenul de preț al ratingului (0,05 × abaterea) anulează cele +0,004 pe tick ale livrării complete: de aici ratingul care stă pe loc din tick-ul 200.
- **Ce câștigă și ce pierde fiecare:** la 36 în loc de 31 profitul pe client este cu ~22% mai mare, dar cota de clienți scade odată cu ratingul. Cu magazinul nostru în locul lui `αζ` (reluarea jocului 67, aceleași două magazine) ies 3,10–3,25M față de 2,71M: marja noastră bate ratingul lor. Deci nu copiem prețurile lor; întrebarea este doar cât de sus trebuie să stea ratingul în socoteala noastră.
- **Măsurat pe cele șase meciuri reale reluate** (`experiments/game_replay.py`, fiecare loc cu două magazine, ambele ordini: 192 de reluări pe variantă), magazinul lui `apex_predator` cu `rating_weight` (0,5 livrat):

| `rating_weight` | Scor mediu | Față de 0,5 | Loc mediu | Rating final | Preț mediu |
|---|---|---|---|---|---|
| 0,5 (livrat) | 1.977.390 | — | 4,95 | 4,13 | 34,5 |
| 0,65 | 2.013.409 | +1,8% | 4,65 | 4,47 | 33,7 |
| **0,8** | **2.022.786** | **+2,3%** | 4,55 | 4,69 | 33,0 |
| 1,0 | 2.013.032 | +1,8% | 4,54 | 4,83 | 32,3 |
| 0,8 + `pricing_defend` | 2.020.324 | +2,2% | 4,56 | 4,70 | 33,0 |
| 0,5 + `pricing_defend` | 1.984.065 | +0,3% | 4,86 | 4,15 | 34,5 |
| 0,5 + `pricing_plan` | 1.977.574 | 0,0% | 4,83 | 4,62 | 33,4 |
| (magazinul lui `4:44_comeback`) | 2.031.711 | +2,7% | 4,38 | 4,48 | 33,7 |

- **În simulator, unde rivalii răspund** (`experiments/e51_batch.sh`, 30 de jocuri pereche, `apex_predator` cu 0,8 contra lui cu 0,5): clonele jocului 7 **+1,1% ± 0,8%** (22–8), ale jocului 20 **+3,4% ± 0,5%** (29–1), ale jocului 17 **+2,6% ± 1,0%** (26–4); observed19 −0,7% ± 1,1% (14–16), investors19 −0,5% ± 1,0% (13–17), strong19 −0,8% ± 1,1% (15–15). Cu 0,65 pe clonele jocului 7: +0,8% ± 0,7%.
- **Hotărât:** `[strategy.apex_444.shop] rating_weight = 0.8`. Câștigă pe tot ce vine din meciurile reale (reluări și clone) și este în zgomot pe terenurile mai vechi ale arenei. `[strategy.apex_predator]` rămâne cum l-a lăsat Răzvan (0,5 din `adaptive`); `apex_444` are acum două sub-tabele, `auction` și `shop`, pentru ce setează altfel decât părinții.
- **Varianta completă, verificată** (`experiments/e51_final.sh`, sămânța `e51f`, 30 de jocuri pereche; `apex_444` cu licitația lui `4:44_comeback`, magazinul lui `apex_predator` la 0,8 și numărul de echipe din clasament):

| Teren (hartă) | față de `apex_predator` | față de `4:44_comeback` |
|---|---|---|
| clonele jocului 7 (Sunday40), secvențial | **+6,0% ± 4,7%**, 25–5 | **+5,2% ± 0,8%**, 30–0 |
| clonele jocului 20 (practice20), secvențial | **+11,2% ± 7,0%**, 25–5 | **+6,5% ± 0,8%**, 30–0 |
| clonele jocului 17 (practice17), secvențial | **+4,6% ± 3,2%**, 24–6 | — |
| strong19 (hartă generată), secvențial | +2,8% ± 6,7%, 11–19 | **+2,4% ± 1,2%**, 22–8 |
| observed19 (Sunday40), secvențial | +1,9% ± 3,9%, 16–14 | — |
| strong19 (hartă generată), paralel | +1,3% ± 10,9%, 14–16 | — |
| clonele jocului 20 (practice20), paralel | **+3,0% ± 0,6%**, 29–1 | — |

- **Live, pe serverul oficial local** (campania `e51-live`, varianta completă, `bid_connection` pornit): secvențial `apex_444` **locul 1** cu 4.669.331 (`apex_predator` 3, 3.150.155; `4:44_comeback` 4, 3.024.343); paralel `apex_444` locul 2 cu 3.811.869 (`4:44_comeback` 3, `apex_predator` 9). Reconstituite exact, 0 oferte întârziate, 0 termene ratate. Pe toate cele șase meciuri live de azi: `apex_444` 1, 6, 10, 1, 1, 2; `4:44_comeback` 2, 7, 2, 2, 4, 3; `apex_predator` 3, 1, 1, 3, 3, 9.
- **Setări ascunse ale jocului** (`arena/apex_bench.py`, terenul arena20, 16 jocuri pereche pe celulă, `apex_444` față de `apex_predator`):

| Celulă | Scor B/A | Loc B − A | B / A mai bun | Clienți A / B |
|---|---|---|---|---|
| arena20, Sunday40, secvențial (setările obișnuite) | −4,6% ± 22,0% | +3,44 ± 3,10 | 6 / 10 | 327 / 281 |
| … bani de pornire ×0,5 (`cash50`) | −2,7% ± 15,7% | +1,44 ± 2,85 | 9 / 7 | 391 / 368 |
| … bani de pornire ×3 (`cash300`) | **+126,8% ± 34,7%** | −12,56 ± 2,58 | 16 / 0 | 144 / 406 |
| … rating de două ori mai rapid (`ratefast`) | −4,0% ± 20,9% | +2,81 ± 3,62 | 5 / 11 | 346 / 301 |
| … un magazin pe echipă (`cap1`), licitația lui `4:44_comeback` | **−15,5% ± 10,8%** | +2,44 ± 2,36 | 4 / 12 | 411 / 329 |
| … un magazin pe echipă, cu regula de mai jos (licitează `apex_predator`) | −1,5% ± 1,3% | +0,12 ± 0,59 | 4 / 12 | 411 / 411 |
| … trei magazine pe echipă (`cap3`), licitația lui `4:44_comeback` | +16,0% ± 20,0% | −1,75 ± 2,55 | 9 / 7 | 289 / 331 |
| arena20, hartă generată, paralel, trei magazine pe echipă, licitația lui `4:44_comeback` | +4,9% ± 30,4% | +1,38 ± 2,02 | 5 / 11 | 356 / 343 |
| arena20, hartă generată cu puține magazine, paralel (`fewstores`) | **−15,7% ± 11,1%** | +1,81 ± 1,82 | 3 / 13 | 456 / 357 |
| 8 echipe (arena8), Sunday40, secvențial | −4,2% ± 6,5% | +0,56 ± 0,96 | 7 / 9 | 934 / 876 |
| 30 de echipe (arena30), Sunday40, secvențial | +4,1% ± 25,4% | +0,44 ± 4,29 | 7 / 9 | 218 / 215 |

  Ce spune tabelul: (a) contra celor 17 boți puternici ai arenei (arena20) licitația lui `4:44_comeback` aduce cu 8–14% mai puțini clienți decât cea a lui `enhanced_v3`, invers decât pe licitațiile reale (+18,6% și +36%) și pe clonele echipelor reale (+3…+11%); intervalele sunt largi, dar semnul se repetă; (b) cu un singur magazin pe echipă pierde clar, de aceea **`apex_444` lasă licitația lui `apex_predator` când plafonul publicat de server nu este 2 sau 3** (`store_cap_from`, `store_cap_to`); (c) cu bani de pornire triplați licitația lui `enhanced_v3` se prăbușește (26% din bani cheltuiți, locul 15,9) și a noastră nu; (d) la licitația paralelă pe hărți cu puține magazine planul lui `apex_predator` este mai bun, pe clonele reale al nostru: `parallel` rămâne `4:44_comeback`, cu această rezervă; (e) magazinul cu `rating_weight` 0,8 pierde 1,1–1,5% pe arena20 (celulele cu aceeași licitație), cât câștigă pe clone.
- **Restul celulelor cu setări ascunse** (aceeași măsurătoare): rating de două ori mai lent −2,2% ± 24,4%; joc de 150 de tick-uri −10,2% ± 15,1%; joc de 1000 de tick-uri −4,9% ± 19,4%; hartă generată cu 1,5 magazine pe echipă −23,3% ± 11,8% (2–14); hartă generată aglomerată +8,1% ± 12,6%. Pe toate cele 14 celule (224 de jocuri): loc +0,55 ± 0,86, scor +4,6% ± 6,6% (media o ridică celula cu bani triplați).
- **Unde este de fapt mai bună fiecare licitație** (`experiments/e53.sh`, rulat din copii înghețate ale arborelui; `apex_444` cu magazinul lui `apex_predator` neschimbat, deci doar licitația diferă; 24 de jocuri pereche pe celulă, secvențial dacă nu scrie altfel):

| Hartă | strong19 | observed19 | arena20 | alte terenuri |
|---|---|---|---|---|
| generată, 1,5 magazine pe echipă | **+14,3% ± 6,6%** (21–3) | **+25,9% ± 10,9%** (20–4) | **−23,3% ± 11,8%** (2–14) | paralel, strong19: +0,1% ± 0,4% |
| generată, 2 magazine pe echipă | +1,6% ± 3,5% | **+9,2% ± 6,2%** (18–6) | +42,6% ± 41,6% (16–8) | |
| generată, 3 magazine pe echipă (cum generează organizatorii) | +4,7% ± 7,4% | +8,1% ± 10,3% | +1,8% ± 12,8% | paralel, strong19: +6,2% ± 12,3% |
| harta implicită a serverului (24 de magazine) | **+12,0% ± 8,6%** | −1,4% ± 4,9% | +24,2% ± 23,1% (16–8) | investors19 **+17,1% ± 6,6%** (20–4); clonele jocului 20 **+15,9% ± 9,5%** (19–5); clonele jocului 7 −5,4% ± 7,0% (9–15); paralel: +0,7% și +0,6% |
| Sunday40 (40 de magazine, 20 de echipe) | +2,6% (E50) | +1,9% (E50) | −4,6% ± 22,0%; pe 30 de jocuri −1,3% ± 16,5% (10–20) | clonele reale +2,5…+9,6% (E50) |

  Licitația lui `4:44_comeback` nu pierde din cauza hărților cu puține magazine: acolo câștigă pe trei din patru terenuri. Pierde într-o combinație anume, cei 17 boți puternici ai arenei pe Sunday40 și pe harta cu 1,5 magazine pe echipă. Urmărită rundă cu rundă (un joc arena20 pe Sunday40): boții aceia plătesc 10–40 de mii și pe magazinele cu o zonă și 52–89 de mii, cu oferte ascunse până în ultima clipă, pe cele cu două; a noastră nu găsește nici chilipir, nici magazin cu două zone sub plafonul pe două locuri, și cumpără un singur magazin în runda 36 cu 78.219, pe când `enhanced_v3` ia unul cu o zonă la 23.045 în runda 8 și unul cu două zone la 63.859.
- **Încercat și respins:**
  - „După două runde pierdute la un preț între oferta și plafonul nostru, oferta devine plafonul" (`missed_to_full`): arena20 +4,4% ± 5,3% (8–6), dar pe licitațiile reale plătește mai mult pentru aceleași magazine (−1,3% pe cele cinci vechi, −0,2% pe jocul 67) și pe clonele jocului 20 −0,4% ± 0,5%.
  - Rețeta liderilor, „aproape toți banii pe primul magazin bun" (`enhanced_v2` cu `split_low` = `split_high` = 0,95): pe licitația jocului 67 scoate 642 de clienți pentru 93.889 (scor* 2.937.167, +6,9% peste `4:44_comeback`), fiindcă azi al doilea magazin se găsea aproape gratis; pe cele cinci licitații vechi rămâne cu 1,64 magazine în medie și 432 de clienți (2.013.040, −18%). Merge doar unde al doilea magazin este sigur ieftin, iar asta nu se vede din prima treime a licitației (în jocurile 13 și 20 magazinele cu o zonă costă 0,8–3,7 mii la început și 21–22 de mii la sfârșit).
  - Regula „ancoră", a doua oară, acum legată de piață (când nici cel mai ieftin magazin de top vândut nu încape de două ori în buget și terenul plătește peste 12% din bani pe magazinele mai slabe, cumpără unul dintre ele la prețul pieței, cel mult 30% din bani): în jocul arena20 urmărit botul trece de la un magazin la două (locul 10 → 5), dar pe jocurile reale 7 și 12 cumpără un magazin cu o zonă în prima treime și pierde perechea de magazine cu două zone pe care o lua mai târziu (410 clienți în loc de 546, 415–445 în loc de 567); pe cele cinci licitații vechi 2.200.334–2.230.306 față de 2.448.936 (−9%). La începutul licitației nu se poate ști dacă prețurile magazinelor mari vor scădea (jocurile 7 și 12) sau nu (arena20).
- **Limite:** în reluări rivalii nu răspund la prețurile noastre; clonele sunt modele ale echipelor reale, nu echipele; pe terenurile arenei semnul este minus. Alegerea de aici pariază pe ce s-a văzut la echipele reale: dacă la concurs vin echipe care licitează ca boții arenei (oferte mari, ascunse până în ultima clipă), `apex_predator` este alegerea mai sigură.

## E52 — Primul meci real al lui `apex_444`: locul 1 din 19, cu un `apex_predator` în același joc (6 decembrie, 09:43–10:06)

- **Ce:** la cererea lui Andrei, câte o singură instanță din fiecare pe serverul neoficial de antrenament, jocul „practice starterlike" (hartă nouă, 40 de magazine, 14 zone, 19 echipe, 500 de tick-uri): `apex_444` ca „Byte M3 Pro 3" (ramura `apex-444`, 4aa504a, `bid_connection` oprit) și `apex_predator` ca „Byte M3 Pro" (ramura `apex-predator`, 8d27910). Este prima comparație pe server real fără mai multe copii ale aceleiași licitații în joc. Rulările: `battles/20261206-094112-apex_444-Byte_M3_Pro_3` și `battles/20261206-094242-apex_predator-Byte_M3_Pro`; exportul serverului nu îl avem.
- **Rezultat:** `apex_444` **locul 1 cu 3.495.847**; g3 3.306.672; Durlea-3 3.010.717; Distilled Diana 1 2.551.877; `apex_predator` **locul 5 cu 2.544.969**. Niciun bot de-al nostru nu a avut vreo acțiune respinsă, termen ratat, eroare a agentului sau cădere pe strategia de rezervă; nicio ofertă eșuată.

| | `apex_444` | `apex_predator` |
|---|---|---|
| Magazine (preț) | Outpost 514 (31.717) + Outpost 537 (34.841), ambele cu două zone | Outpost 534 (43.588) + Outpost 538 (30.247), ambele cu două zone |
| Plătit | 66.558 | 73.835 |
| Clienți la tick-ul 6 | 563 | 518 |
| Clienți medii / la final | 743,9 / 804 | 535,2 / 527 |
| Rating final | 4,85 și 4,24 | 3,93 și 3,56 |
| Profit pe client | 4.654 | 4.706 |
| Venituri | 8.253.788 | 6.053.056 |

- **Licitația, rundă cu rundă:** cei doi boți ai noștri au licitat mai ales unul contra celuilalt. Runda 17, Outpost 534: `apex_predator` 43.588, `apex_444` 24.576 (cel mai bun rival: 155). Runda 20, Outpost 514: `apex_444` 31.717, `apex_predator` 30.247. Runda 26, Outpost 538: `apex_predator` 30.247, `apex_444` 21.963 (rival: 50). Runda 27, Outpost 537: `apex_444` 34.841 peste un rival la 28.122. Fără `apex_predator` în joc, `apex_444` ar fi luat Outpost 534 și Outpost 514 (572 de clienți medii) cu 56.293; fără `apex_444`, `apex_predator` ar fi luat aceleași două cu 73.835. Pierzând Outpost 534, `apex_444` a ajuns la Outpost 537, care s-a dovedit al doilea magazin al hărții (436 de clienți): în zona lui de 443 de locuitori celelalte magazine au fost două „Octabot” și unul nevândut.
- **Ce a rămas pe masă pentru toți:** Outpost 516 (două zone, 381 de clienți) s-a vândut cu 10.301 în runda 36, Outpost 528 (două zone, 295) cu 50 de credite în runda 24, Outpost 520 (o zonă, 319, lângă doi „Octabot”) cu 654 în runda 31, iar Outpost 548 (două zone) și alte cinci au rămas nevândute. Ai noștri aveau ambele locuri ocupate din rundele 26–27.
- **De unde vine diferența de 37%:** aproape toată din clienți (+39% în medie), la același profit pe client (−1%). (a) Magazinele: 563 față de 518 clienți la început, apoi cei cinci „Octabot” (zece magazine cu o zonă luate pe 2–176 de credite și lăsate fără marfă, rating 0,50 din primul sfert) și-au pierdut clienții către vecini: între tick-urile 66 și 126 `apex_444` a urcat de la 540 la 756, `apex_predator` de la 492 la 585. Partea aceasta este noroc de zone și de interacțiune între cei doi boți, nu merit al strategiei. (b) Ratingul: `apex_444` a ținut prețul la ~24 în tick-urile 50–100 (`apex_predator` 27–29), cu 3,2 credite pe client și tick față de 6,5 (~100 de mii lăsate pe masă atunci), și a ajuns la 4,85 și 4,24; `apex_predator`, între rivali care au urcat toți la 5,00 (Stefan, g4a, g3, Durlea, Erikobot), a rămas la 3,93 și 3,56. De la tick-ul 126 până la final clienții lui `apex_444` au crescut cu 6% (756 → 804), ai lui `apex_predator` au scăzut cu 10% (585 → 527), la profit pe client și tick egal în a doua jumătate (10,3–10,9 la amândoi). (c) Marfa: `apex_444` a plătit în medie ~19,0 pe unitate, `apex_predator` ~20,1 (primul a prins mai mult din furnizorul 95). (d) Prețul pe magazin: la Outpost 537, aproape singur în zona lui, `apex_444` a cerut 38–41 de la tick-ul 150; la Outpost 514, între magazine cu rating 5,00, 29–34 până la tick-ul 300.
- **Cum a decurs:** până la tick-ul 126 `apex_444` era în urma lui `apex_predator` (436.978 față de 489.718), l-a depășit pe la tick-ul 187 și pe g3, liderul de până atunci, pe la tick-ul 400.
- **Un incident, la amândoi, de la noi și nu de la server:** internetul lui Andrei a căzut câteva secunde pe la 09:57:20. Ultimul tick primit pe flux a fost 218 (09:57:20,1), următorul 239 (09:58:02,1): 42 de secunde și 21 de tick-uri fără evenimente, deși rețeaua revenise în cel mult zece secunde (interogările de la tick-ul 224 încolo au mers). Conexiunea fluxului rămăsese moartă fără să se închidă, iar clientul o declară moartă abia după `stale_after_s` = 40 s fără niciun octet. Paznicul de tick-uri (`watchdog_ticks` = 4, adică 8 s) a observat lipsa din 09:57:28 și a trecut pe interogări, dar nu redeschide fluxul; cât a durat, boții au schimbat doar prețuri (tick-urile 224–238), fără comenzi noi, fiindcă nu își vedeau contractele la zi. Primele comenzi au plecat la tick-ul 239 (11 la `apex_444`, 9 la `apex_predator`). Veniturile pe client ale lui `apex_444` în fereastra 207–258 au fost 21,5 față de ~23 în rest. După meci serverul a fost repornit: 222 de încercări de reconectare în două minute, fără urmări.
- **Serverul și cheile, de ținut minte:** trei porniri cu o cheie greșită (HTTP 401) au făcut ca serverul echipelor să refuze toate cererile de la adresa noastră timp de 5 minute („Too many invalid API keys; try again later", 429 cu `Retry-After` 300). Un bot pornit în acest interval așteaptă cele 300 de secunde înainte de prima cerere reușită, ține cheia ocupată (al doilea bot pe aceeași cheie este refuzat de `InstanceLock`) și nu poate fi oprit din lansator cât așteaptă: semnalele de oprire sunt luate în seamă abia după ce se termină așteptarea. Nereparat încă.
- **De reparat, văzut aici:** (1) o cădere de rețea de câteva secunde costă 42 de secunde fără evenimente și 21 de tick-uri fără comenzi: când paznicul de tick-uri sare, fluxul ar trebui redeschis pe loc, nu după 40 s; (2) așteptarea de la pornire după un 429 nu poate fi întreruptă din lansator. Niciuna nu este reparată încă.
- **Limite:** un singur meci, pe o hartă pe care nu o avem în arenă; cea mai mare parte a avantajului de clienți vine din zone și din interacțiunea dintre cei doi boți ai noștri; fără export nu putem pune magazinul unuia în locul celuilalt, ca în E48.

## Neexecutat încă

Repornire chiar înaintea termenului unei runde de licitație, limitele de trafic coborâte cu 20 de echipe conectate (E27 le-a încercat doar cu 4; cu limitele implicite, 20 de echipe au jucat fără nicio respingere în E31), orice rulare pe serverul de producție. Jocurile de sute și mii de tick-uri și licitația contra unor adversari care licitează serios au fost jucate pe serverul real în E31.
