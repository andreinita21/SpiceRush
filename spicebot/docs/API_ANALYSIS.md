# Analiza API-ului — contract, limite și comportament operațional

Etichete de statut ca în [GAME_RULES.md](GAME_RULES.md): **[DOC]**, **[COD]**, **[EXP]**. Căile de cod sunt relative la `game-server/src/main/java/com/hackathon/retail/`.

## 1. Autentificare

- Header `X-Api-Key` pe fiecare cerere, inclusiv pe SSE. Cheia în URL (`?apiKey=`) este respinsă cu `400` — [DOC] MAN:35-41, [EXP] E1.
- Cheie lipsă sau greșită: `401 {"error":"Invalid or missing API key"}` — [EXP] E1.
- Format acceptat al cheii: `[A-Za-z0-9_-]{1,64}` — [COD] `config/InputSanitizer.java`.
- **30 de autentificări eșuate pe minut per IP**, apoi `429` cu `X-Limit-Budget: failed_authentication`. Bugetul e per adresă IP, iar toate echipele pot ieși printr-un singur IP — [COD] `config/ApiKeyFilter.java:79-88`, `application.yml`.

## 2. Endpoint-uri pentru jucători

### Citiri (orice fază)

| Endpoint | Răspuns observat | Note |
|---|---|---|
| `GET /teams/me` | `{teamName, displayName, balance}` | Marchează echipa „identificată”. Ia lock-ul global al jocului. |
| `GET /game/state` | `{phase, gameName, mapId, auctionSettings{startingBalance, roundDurationSeconds, pollIntervalMs, bidCooldownMs, maxStoresPerTeam, minBid, maxBid}, teamDisplayNames, lobbyTeams (doar LOBBY), tick, storeRevenueVisible, storeRevenueSummaryVisible, supplierAssociationsVisible, stores[{id, name, rating, owner, pricing, financials}], zones[{id, name, population, storeIds}]}` | `zones[].storeIds` listează magazinele fiecărei zone, cu id-urile din `stores[].id`; un magazin care servește mai multe zone apare în fiecare. Câmpul a fost adăugat de organizatori pe 4 decembrie (commit `82f6e7e`); înainte, `zones` nu conținea magazinele membre (E28). `pricing` este `null` pentru magazinele altora. |
| `GET /stores/{id}` | `{id, name, rating, shelfCapacity, owner, financials}` plus `inventory` și `pricing` doar pentru magazinele proprii | `404` dacă magazinul nu e în hartă. |
| `GET /suppliers` | `[{id, name, productCategory, qualityTier, pricePerUnit, capacityPerTick, usedCapacity, activeTeams}]` | `usedCapacity` numără doar contractele ACTIVE. `activeTeams` e `null` implicit. `queuedQuantity` apare doar dacă organizatorii activează `exposeQueuedDemand`. |
| `GET /leaderboard` | `[{teamName, score, balance, totalRevenue, classificationStatus?, dsqReason?}]` | Sortat după scor. |
| `GET /game/map` | `{mapId, data}`; `data = {outline, stores[{name, shelfCapacity, lng, lat, zones[]}], zones[{name, population, center, radiusMeters}]}` sau `null` | Pe Default-ul local `data` este `null`; pe o hartă încărcată cu geometrie conține apartenența la zone pentru toate magazinele — [EXP] E1, E3. |
| `GET /stream` | flux SSE | Vezi secțiunea 4. |
| `GET /admin/supplier-links` | `403` pentru jucători, implicit | Vizibil doar dacă organizatorii activează `playerSupplierAssociationsVisibility`. |

### Scrieri

| Endpoint | Fază | Succes | Erori observate |
|---|---|---|---|
| `PUT /teams/me {displayName}` | LOBBY | `200 {teamName, displayName, balance}` | `409 DISPLAY_NAME_TAKEN`; în altă fază `409` fără cod |
| `POST /auction/bid {roundId, amount}` | AUCTION | `200` fără corp | vezi tabelul de mai jos |
| `PUT /stores/{id}/pricing {productCategory, qualityTier, price}` | AUCTION, PLAYING | `200` fără corp | `400` (nu ești proprietar, preț < 1, zecimal, categorie necunoscută), `409 WRONG_PHASE` |
| `POST /contracts {supplierId, storeId, quantityPerTick, offeredPrice, durationTicks}` | PLAYING | `200` fără corp (**fără id**) | vezi tabelul de mai jos |
| `DELETE /contracts/{id}` | PLAYING | `200` fără corp | `400` (nu e al tău, inexistent), `409` (deja anulat/expirat) |

Erori la ofertare ([EXP] E2, ordinea verificărilor din [COD] `config/AuctionBidFilter.java` și `service/AuctionService.java:150-207`):

| Situație | Răspuns |
|---|---|
| În cooldown | `429 {"code":"BID_RATE_LIMITED","retryAfterMs":…}`, headere `Retry-After: 1`, `X-Limit-Budget: auction_bid` |
| Altă fază | `409 WRONG_PHASE` |
| Echipă neparticipantă / Spectator | `403 NOT_PARTICIPANT` |
| Joc resetat între timp | `409 GAME_RESET` |
| Sumă în afara limitelor | `400 BID_OUT_OF_RANGE` |
| Rundă inexistentă sau închisă | `409 NO_OPEN_ROUND` / `WRONG_ROUND` / `ROUND_CLOSED` |
| După termen | `409 ROUND_EXPIRED` |
| Plafon de magazine atins | `409 STORE_LIMIT_REACHED` |
| Sumă ≤ oferta maximă | `400 BID_TOO_LOW` |
| Ești deja lider | `409 ALREADY_LEADING` |
| Sumă > sold | `400 INSUFFICIENT_FUNDS` |
| Sumă zecimală, șir, lipsă | `400 {"error":"amount must be an integer JSON number"}` |
| Sumă 0 | `400 {"errors":{"amount":"bid amount must be at least 1"}}` |

Erori la contracte ([EXP] E2, ordinea din [COD] `service/ContractService.java:56-111`):

| Situație | Răspuns |
|---|---|
| Altă fază | `409 WRONG_PHASE` |
| Furnizor sau magazin în afara hărții | `409 OUTSIDE_GAME_MAP` |
| Magazinul nu e al echipei | `400 "Team does not own store N"` |
| Preț sub cel de listă | `400 "offeredPrice must be at least the supplier's listed price of N"` |
| Cantitate peste capacitate | `400 "Quantity per tick must not exceed supplier capacity of N"` |
| Durată peste limită | `400 "Contract duration must not exceed the limit of N ticks"` |
| Buget de contracte epuizat | `429 CONTRACT_LIMIT` |
| Fonduri insuficiente | `400 "Insufficient balance: need N"` |
| Câmp lipsă / zecimal | `400 "<câmp> must be an integer JSON number"` |

Forme de eroare: `{"code","error"}` pentru regulile de joc, `{"error"}` pentru argumente invalide, `{"errors":{câmp:mesaj}}` pentru validarea câmpurilor — [DOC] README:466, [COD] `config/GlobalExceptionHandler.java`.

## 3. Limite de trafic

Toate sunt găleți cu jetoane care pornesc pline și se reumplu continuu — [COD] `config/RequestRateLimiter.java`, `config/AuthenticatedRequestLimitFilter.java`, `application.yml:47-89`.

| Buget | Valoare implicită | La depășire |
|---|---|---|
| Cereri per echipă | 1.000/s, rafală 2.000 | `429 REQUEST_LIMIT`, `Retry-After: 1`, `X-Limit-Budget: requests` |
| Scrieri per echipă (tot ce nu e GET/HEAD/OPTIONS) | 100/s, rafală 200; consumă și din bugetul de cereri | `429`, `X-Limit-Budget: mutations` |
| Oferte la licitație | o încercare la `bidCooldownMs` (500 ms) per echipă | `429 BID_RATE_LIMITED` cu `retryAfterMs` |
| Deschideri de stream SSE | 12/minut, rafală 12 (un jeton la 5 s) | `429 STREAM_RECONNECT_LIMIT` sau `500` (vezi 4) |
| Identități SSE simultane (global) | 64 | `503 STREAM_CAPACITY` |
| Verificări de credențiale per IP | 4.000/s | `429`, `X-Limit-Budget: authentication` |
| Autentificări eșuate per IP | 30/minut | `429`, `X-Limit-Budget: failed_authentication` |
| Corp JSON | 64 KiB | `413` |
| Contracte vii / totale per echipă | 256 / 5.000 | `429 CONTRACT_LIMIT` |

Cererile respinse de regulile jocului consumă totuși jetoane. Evenimentele SSE nu consumă nimic. Valorile se pot schimba prin variabile de mediu pe serverul de producție.

Nu am testat limitele de trafic prin încărcare; valorile vin din cod și configurație. Am verificat doar cooldown-ul de ofertare și bugetul de reconectări SSE.

## 4. Fluxul SSE

| Aspect | Comportament | Sursă |
|---|---|---|
| Evenimente | `tick`, `market`, `contracts`, `auction`, `zone-stats`, `heartbeat` | [DOC] MAN:144-153, [EXP] E2 |
| Instantaneu la conectare | `tick` (fază, tick, clasament), rundele `auction` deschise, `market` și `contracts` proprii | [COD] `service/SnapshotService.java`, [EXP] E2 |
| `tick` | `{tick, phase, leaderboard[{teamName, score, balance, totalRevenue, classificationStatus, dsqReason}]}` | [EXP] E2 |
| `market` | `{stores[{storeId, storeName, rating, shelfCapacity, usedShelfSpace, inventory[{productCategory, qualityTier, quantity}]}]}` | [EXP] E2 |
| `contracts` | `{contracts[{contractId, supplierId, supplierName, storeId, quantityPerTick, offeredPrice, durationTicks, startTick, endTick, status}], expired?[], cancelled?[]}` | [EXP] E2 |
| `auction` | `{roundId, storeName, shelfCapacity, currentHighBid, currentLeader, endsAtEpochMs, restricted, status, zoneNames[], winOutcome}` | [EXP] E2 |
| `zone-stats` | `{zones[{zoneId, zoneName, population, stores[{storeId, storeName, rating, ownerTeam}]}]}` | [EXP] E2 |
| Când sosesc | `tick`/`zone-stats`/`market`/`contracts` după fiecare tick din PLAYING; `contracts` și după o anulare; `auction` la deschidere, la schimbarea ofertei maxime (cu granularitatea de polling) și la închidere | [COD] `service/SimulationEngine.java:562-613` |
| Id-urile `expired`/`cancelled` | trimise o singură dată per conexiune; la reconectare se retrimite tot istoricul | [DOC] MAN:209, [COD] `service/SseService.java:188-223` |
| Un stream per cheie | o a doua conexiune cu aceeași cheie o închide pe prima | [DOC] MAN:155, [EXP] E3 |
| Durată de viață | 30 de minute, apoi serverul închide streamul | [DOC], [COD] `application.yml` |
| Heartbeat | la 15 s | [DOC] |
| Client lent | coadă de 32 de evenimente; la depășire sau la o scriere mai lungă de 2 s streamul este închis | [COD] `SseService.java:262-323` |
| Limita de reconectări cu `Accept: text/event-stream` | răspunsul este **`500` fără corp** (headerele `Retry-After` și `X-Limit-Budget: stream_reconnects` sunt prezente). Cu `Accept: text/event-stream, application/json` vine `429` cu JSON. | [EXP] E3 |

Evenimentul `auction` al primei runde sosește cu până la un interval de polling întârziere (≈ 260 ms în E2), pentru că prima rundă e deschisă de cererea organizatorului, nu de bucla de polling. Rundele următoare sunt anunțate la 2–5 ms după deschidere.

## 5. Concurență, ordine și sincronizare

- **Un singur lock global, echitabil**, serializează: tick-ul, bucla de licitație, ofertele, contractele, anulările, prețurile, `GET /teams/me`, `PUT /teams/me` și deschiderea streamului — [COD] `config/GameLifecycle.java`. Citirile (`/game/state`, `/suppliers`, `/stores`, `/leaderboard`) nu iau lock-ul.
- Cât durează un tick, toate scrierile așteaptă. Serverul însuși loghează tick-urile de peste 500 ms ca lente. Pe H2 local o scriere a durat 2–20 ms; producția folosește o bază de date externă (driverele PostgreSQL și SAP HANA sunt în `pom.xml`), deci latențele pot fi mult mai mari.
- Tick-urile sunt planificate la rată fixă față de execuția planificată anterioară; local intervalul a fost 1000 ± 10 ms — [EXP] E2. Manualul cere sincronizarea după evenimentele `tick`, nu după un ceas propriu.
- `endsAtEpochMs` este timpul absolut al serverului. Decalajul de ceas față de laptop trebuie estimat (de exemplu din ora de sosire a evenimentelor `auction` de deschidere).
- Orice cerere surprinde „generația” jocului la intrare; dacă jocul e resetat până la execuție, răspunsul este `409 GAME_RESET` — [COD] `config/GameRequestContextFilter.java`, `GameMutationConfiguration.java`.

## 6. Idempotență și cereri cu rezultat incert

Serverul nu oferă chei de idempotență.

| Operație | Dacă cererea e retrimisă | Cum se verifică rezultatul |
|---|---|---|
| `PUT /stores/{id}/pricing` | idempotentă | `GET /stores/{id}` |
| `DELETE /contracts/{id}` | a doua oară `409 "Contract already CANCELLED"` | evenimentul `contracts` (`cancelled`), soldul |
| `POST /auction/bid` | `409 ALREADY_LEADING` sau `400 BID_TOO_LOW`; consumă cooldown | evenimentul `auction` (`currentLeader`) |
| `POST /contracts` | **creează un al doilea contract și taxează din nou** | soldul din `GET /teams/me` (scade exact cu costul) și următorul eveniment `contracts` |

## 7. Constatări operaționale din experimente

1. **Conexiunile keep-alive inactive sunt închise de server** după aproximativ un minut. O cerere pe o conexiune veche eșuează la nivel de transport — [EXP] E2 (sonda a pierdut o conexiune inactivă ~78 s).
2. **Nu deschide niciodată un al doilea client cu cheia echipei în timpul rundei** (inclusiv Player Console): fură streamul botului, iar o luptă de reconectări epuizează bugetul de 12/minut — [EXP] E3.
3. Snipe-ul trimis cu 23 ms înainte de termen a fost acceptat local (procesare 12–14 ms) — [EXP] E2. Valoarea nu se transferă în producție; latența reală trebuie măsurată acolo.
4. Clientul botului de referință trimite doar `Accept: text/event-stream`, deci vede `500` în loc de `429` la limita de reconectări.
5. Serverul rulează corect și pe JDK 27 (Homebrew), deși proiectul țintește Java 25 — [EXP].
6. După `FINISHED`, `/game/state` nu mai descrie jocul încheiat: `gameName` este `null`, iar `auctionSettings` revine la valorile implicite ale serverului — [EXP] E6. Setările unui joc se citesc în LOBBY, AUCTION sau PLAYING.
