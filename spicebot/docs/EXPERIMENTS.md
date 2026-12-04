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

## Neexecutat încă

Jocuri cu 21 de participanți, hărți generate pentru alte dimensiuni, latență și erori de rețea injectate, repornirea botului în timpul jocului, limitele de trafic sub încărcare, ratinguri la limite, jocuri de sute sau mii de tick-uri pe serverul real.
