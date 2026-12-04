# The Spice Rush — reguli, formule și mecanici confirmate

Document de referință pentru Faza 1. Fiecare regulă are sursa și statutul ei:

| Etichetă | Înseamnă |
|---|---|
| **[DOC]** | scris explicit în documentația organizatorilor (manual / README / slide-uri) |
| **[COD]** | citit în codul sursă al serverului (`game-server/`, commit upstream `b5efca4`) |
| **[EXP]** | verificat pe serverul local în experimentele E1–E4 (vezi [EXPERIMENTS.md](EXPERIMENTS.md)) |

Prescurtări pentru surse: `MAN` = `docs/GAME_MANUAL.md`, `README` = `README.md` din rădăcină, `SL-n` = slide-ul n din `docs/slides-competitors.html`, iar căile `service/…`, `config/…`, `api/…` sunt relative la `game-server/src/main/java/com/hackathon/retail/`.

Valorile numerice de mai jos sunt **valorile implicite ale serverului**. Organizatorii le pot schimba per joc; vezi secțiunea 11 pentru ce se poate descoperi la rulare.

---

## 1. Formatul competiției

| Regulă | Sursă |
|---|---|
| Aproximativ 20 de echipe („case”), fiecare cu un bot autonom care rulează pe laptopul echipei. | [DOC] README:5, SL-1, SL-24 |
| Trei runde punctate; clasamentul însumează averea netă din cele trei runde. | [DOC] SL-1, SL-14, SL-25 |
| Între runde botul poate fi modificat, testat și reconectat. În timpul rundei botul joacă fără intervenție. | [DOC] SL-6, SL-25 |
| URL-ul serverului de producție și cheia API se primesc duminică dimineața. | [DOC] SL-24 |
| Primele 7 echipe prezintă un pitch. Scor final = 0,70 × puncte concurs + 0,30 × puncte pitch, pe scara 100/90/80/70/60/50/40. La egalitate câștigă clasarea mai bună la concurs. | [DOC] SL-26 |
| **Clasamentul combinat sortează întâi după cea mai proastă clasificare din toate rundele** (neclasificat → DNQ → DNS → DSQ) și abia apoi după scorul total. | [DOC] MAN:131, [COD] `service/GameService.java:1013-1038` |

Consecință directă a ultimei reguli: o singură rundă în care nu câștigăm niciun magazin (DNQ) ne plasează sub toate echipele care au avut magazin în toate rundele, indiferent de scor.

## 2. Obiectiv și scor

```
avere netă = sold cash
           + stoc × (cel mai mic preț de listă dintre furnizorii hărții)
           + Σ valoarea de anulare a contractelor QUEUED/ACTIVE
```

| Regulă | Sursă |
|---|---|
| Formula de mai sus; contractele EXPIRED/CANCELLED valorează 0. | [DOC] MAN:49-57, [COD] `service/ScoringService.java:55-80`, [EXP] E2 |
| Stocul este evaluat la **minimul** prețurilor de listă, nu la prețul plătit. | [COD] `ScoringService.java:156-163`, [EXP] E2 |
| Prețul plătit la licitație nu se recuperează; magazinul nu are valoare reziduală. | [DOC] MAN:57, SL-14 |
| Scorul se recalculează la fiecare tick; clasamentul final îngheață la terminare. | [DOC] MAN:57, [COD] `ScoringService.java:82-135` |
| O echipă fără magazin rămâne cu soldul inițial (100.000) ca scor, dar primește DNQ. | [EXP] E2 (Zeta, Eta: 100.000 + DNQ) |

## 3. Faze

`LOBBY → AUCTION → PLAYING → FINISHED` — [DOC] MAN:63-71.

| Regulă | Sursă |
|---|---|
| Soldul inițial se atribuie la pornirea licitației (în LOBBY soldul este 0). | [DOC] MAN:69, [COD] `GameService.java:468-474`, [EXP] E1/E2 |
| PLAYING pornește automat când toate rundele de licitație s-au închis, în același pas de polling care închide ultima rundă. | [COD] `service/SimulationEngine.java:201-207`, [EXP] E2 (≈260 ms după ultimul deadline) |
| Nu există eveniment SSE dedicat schimbării de fază AUCTION → PLAYING. Semnalele sunt: evenimentul `CLOSED` al ultimei runde, `GET /game/state` și primul `tick`. | [DOC] MAN:71, [COD] `SimulationEngine.java` |
| Primul tick vine la următorul slot al ceasului de tick, deci între 0 și `tickIntervalMs` după începutul PLAYING. | [COD] `SimulationEngine.java:244-258`, [EXP] E2 (772 ms la tick de 1000 ms) |
| Jocul se termină după `playingTicks` tick-uri; ultimul eveniment `tick` are faza `FINISHED`. | [DOC] MAN:112-113, [EXP] E2 |
| Anularea de către organizator trimite un `tick` cu faza `FINISHED`. | [DOC] MAN:69, [EXP] E3 |

Clasificări (calculate la arhivarea jocului): **DNS** = nici identificare, nici ofertă acceptată, nici magazin; **DNQ** = identificat sau cu ofertă acceptată, dar fără magazin; **DSQ** = setat de organizator. — [DOC] MAN:123-131, [COD] `GameService.java:1040-1065`, [EXP] E2.

## 4. Licitația

| Regulă | Valoare implicită | Sursă |
|---|---|---|
| Fiecare magazin se licitează o singură dată; magazinele fără câștigător rămân fără proprietar. | — | [DOC] MAN:84-90 |
| Strategii: `SEQUENTIAL` (câte un magazin) sau `ZONE_PARALLEL` (loturi pe zone). | SEQUENTIAL | [DOC] MAN:84, [COD] `GameService.java:494-516` |
| Ordinea rundelor nu urmează ordinea hărții (iterare pe un `HashSet`). | — | [DOC] MAN:80, [COD] `GameService.java:508` |
| Durata rundei | 10 s | [DOC], `auctionSettings.roundDurationSeconds` |
| Plafon de magazine pe echipă | 2 | `auctionSettings.maxStoresPerTeam` |
| Cooldown între încercări de ofertă | 500 ms | `auctionSettings.bidCooldownMs` |
| Limite ofertă | 1 – 1.000.000 | `auctionSettings.minBid/maxBid` |
| Interval de polling al serverului | 250 ms | `auctionSettings.pollIntervalMs` |

Reguli de ofertare ([COD] `service/AuctionService.java:150-207`, toate [EXP] E2):

- Oferta trebuie să fie un întreg JSON, strict peste oferta maximă curentă, în limite și ≤ soldul curent. Ofertele egale sunt respinse.
- Liderul curent **nu își poate mări sau retrage** oferta (`409 ALREADY_LEADING`).
- Oferta trebuie acceptată înainte de `endsAtEpochMs`; termenul nu se prelungește niciodată. La 30 ms după termen: `409 ROUND_EXPIRED`.
- **Orice încercare admisă consumă cooldown-ul**, inclusiv cele respinse (`BID_TOO_LOW`) și cele malformate (zecimale). Verificarea cooldown-ului rulează înainte de parsarea corpului — [COD] `config/AuctionBidFilter.java`, `config/AuctionBidLimiter.java`.
- O echipă la plafon primește `409 STORE_LIMIT_REACHED`.
- Licitație de tip **primul preț**: câștigătorul plătește propria ofertă, o singură dată; ceilalți nu plătesc nimic.
- La închidere se parcurg ofertele descrescător (la egalitate, cea mai veche) până la prima echipă eligibilă care poate plăti — [COD] `AuctionService.java:104-148`.
- Starea rundei se difuzează doar la pasul de polling și doar dacă s-a schimbat. O ofertă plasată după ultimul polling dinaintea termenului nu mai poate fi văzută de ceilalți înainte de închidere — [COD] `SimulationEngine.java:209-231`.

`ZONE_PARALLEL` ([COD] `AuctionService.java:57-89`, `GameService.java:902-939`, [EXP] E3):

- Un lot = magazinele unei zone (fiecare magazin intră în lotul zonei sale cu id minim; loturile de un singur magazin se unesc cu vecinul). Toate rundele unui lot au același termen.
- Ofertele din runde paralele nu rezervă nici bani, nici locuri; fiecare e verificată doar față de soldul curent.
- Lotul se închide în ordinea descrescătoare a ofertei maxime (la egalitate, oferta cea mai veche). Dacă liderul nu mai are bani sau a atins plafonul, câștigă următoarea ofertă (`winOutcome: FALLBACK`); `currentLeader` rămâne însă cel cu oferta maximă.
- Valorile `winOutcome`: `HIGH_BIDDER`, `FALLBACK`, `NO_BIDS`, `NO_WINNER`.

## 5. Tick-ul de simulare

Ordinea exactă într-un tick ([DOC] MAN:104-115, [COD] `SimulationEngine.java:123-154`, [EXP] E2 — reproducere exactă pe 40 de tick-uri):

1. Incrementează contorul de tick.
2. **Livrări** din contractele care erau ACTIVE la începutul tick-ului, plafonate de spațiul liber pe raft. Surplusul se pierde fără rambursare.
3. **Coada furnizorilor**: expiră contractele QUEUED cu `tick ≥ endTick`, apoi activează restul, pe furnizor, în ordinea descrescătoare a `offeredPrice`.
4. **Expirarea** contractelor ACTIVE cu `tick ≥ endTick` (doar cele active la începutul tick-ului); capacitatea se eliberează abia acum.
5. **Cumpărături** (secțiunea 7).
6. **Ratinguri** (secțiunea 8).
7. Scor; dacă `tick ≥ playingTicks`, jocul se încheie.
8. Difuzare `tick`, `zone-stats`, `market`, `contracts`.

Toate scrierile jucătorilor și tick-ul însuși trec printr-un singur lock global, echitabil (FIFO) — [COD] `config/GameLifecycle.java`, `config/GameMutationConfiguration.java`. O acțiune contează pentru tick-ul T+1 doar dacă a obținut lock-ul înaintea firului de tick.

## 6. Contracte cu furnizorii

Cerere: `POST /contracts {supplierId, storeId, quantityPerTick, offeredPrice, durationTicks}`, doar în PLAYING.

| Regulă | Sursă |
|---|---|
| Costul integral `offeredPrice × quantityPerTick × durationTicks` se plătește imediat. | [DOC] MAN:186, [COD] `service/ContractService.java:90-111`, [EXP] E2 |
| `offeredPrice ≥ pricePerUnit` al furnizorului și ≤ 1.000.000. | [DOC] MAN:182, [EXP] E2 |
| `quantityPerTick ≤ capacityPerTick` total al furnizorului. | [DOC] MAN:183, [EXP] E2 |
| `durationTicks ≤ max(1, min(playingTicks, floor(playingTicks × maxContractDurationFraction)))`, fracția implicită 0,1. Mesajul de eroare numește limita. | [DOC] MAN:184, [COD] `ContractService.java:80-89`, [EXP] E2 („limit of 4 ticks” la 40 de tick-uri) |
| `endTick = tick-ul curent la semnare + durationTicks` și nu se mai schimbă. | [COD] `ContractService.java:123`, [EXP] E2 |
| Activarea cere ca întreaga cantitate să încapă în capacitatea rămasă; un contract mai mic și mai ieftin poate trece înaintea unuia mare care nu încape. | [DOC] MAN:192, SL-17, [COD] `SimulationEngine.java:309-327` |
| La preț egal, prioritate are contractul cu id mai mic (semnat mai devreme). | [COD] sortare stabilă peste `order by c.id` (`repository/SupplierContractRepository.java`), [EXP] E2 |
| Ofertele mai mari nu dislocă un contract deja ACTIVE. | [DOC] MAN:192, [COD] |
| Prima livrare are loc la `startTick + 1`, ultima la `endTick`. Un contract semnat la tick-ul T cu durata D livrează cel mult **D − 1** ori (T+2 … T+D). | [DOC] MAN:193, 205, [EXP] E2 |
| `durationTicks = 1` expiră în coadă fără livrare și fără rambursare. | [DOC] MAN:205, [EXP] E2 (contractul 5) |
| Un contract QUEUED ajuns la `endTick` expiră **fără nicio rambursare**. | [DOC] MAN:192, [COD] `SimulationEngine.java:302-308` |
| Limite: 256 contracte QUEUED+ACTIVE și 5.000 în total pe echipă → `429 CONTRACT_LIMIT`. | [DOC] MAN:213, [COD] `ContractService.java:98-108` |
| Răspunsul la `POST /contracts` reușit este `200` fără corp: **id-ul contractului nu este returnat**, apare doar în evenimentul SSE `contracts`. | [COD] `api/ContractController.java:29-35`, [EXP] E2 |

Anulare: `DELETE /contracts/{id}`, doar în PLAYING, doar pentru contractele proprii. Formula ([DOC] MAN:195-207, [COD] `service/ContractRefundCalculator.java:9-25`, [EXP] E2 — 3 anulări verificate la unitate):

```
remainingTicks = durationTicks                                     (QUEUED, înainte de endTick)
               = 0                                                 (neactivat, la/după endTick)
               = max(0, durationTicks − (tickCurent − startTick))  (ACTIVE)
remainingCost  = offeredPrice × quantityPerTick × remainingTicks
refund         = clamp(remainingCost − floor(remainingCost × penalizare%/100), 0, costInițial)
```

Penalizarea implicită este 20%. Ceasul rambursării pornește de la **activare** (`startTick`), pe când ceasul livrărilor este fixat de `endTick` (semnare) — [DOC] SL-30. Capacitatea unui contract ACTIVE anulat se eliberează imediat; stocul livrat rămâne.

## 7. Cumpărături (cererea)

Formule ([DOC] MAN:234-250, [COD] `SimulationEngine.java:348-481`, [EXP] E2). `round` este `Math.round` din Java (la jumătate, în sus).

```
clienți(magazin, zonă) = round(populațieZonă × rating / Σ ratingurilor magazinelor cu proprietar din zonă)
bazin                  = round(clienți × demandPerCustomer)                 (implicit 1,5)
prețRezervă            = demandElasticityK × media prețurilor de listă ale furnizorilor   (implicit k = 3)
cerereDispusă          = round(bazin × max(0, 1 − preț / prețRezervă))
vândut                 = min(cerereDispusă, stocul alocat zonei)
venit                  = preț × vândut
```

- Doar magazinele **cu proprietar** primesc clienți; cele nevândute la licitație nu intră în împărțire.
- Preț nesetat = preț 0: toată cererea e dispusă să cumpere, iar marfa se dă gratis — [DOC] MAN:226, [COD] `SimulationEngine.java:427, 450`.
- Preț ≥ prețul de rezervă → cerere dispusă 0, deci nu se vinde nimic.
- Un magazin cu mai multe zone are un singur stoc, împărțit proporțional cu cererea dispusă a fiecărei zone (unități întregi, resturile la fracțiile cele mai mari, egalitățile la zona cu id mai mic) — [COD] `SimulationEngine.java:484-506`, [EXP] E2 (Malachite Salt Shop, două zone).
- Cererea se calculează și pentru un magazin care nu a primit încă nicio livrare — [DOC] MAN:250, [EXP] E2 (tick 1).
- Livrările tick-ului curent sunt deja pe raft când încep cumpărăturile (pasul 2 precede pasul 5).

Pe harta Default: media prețurilor de listă = 153/7 ≈ 21,86, deci prețul de rezervă ≈ 65,57.

## 8. Ratinguri

Fiecare magazin are un singur rating (inițial 3,0; limitat la [0,5 ; 5,0]) — [DOC] MAN:254-294, [COD] `SimulationEngine.java:508-560`, [EXP] E2 (potrivire la 1e-9).

```
gap                   = vândut / cerereDispusă − 0,8
ajustareOnorare       = gap × (gap ≥ 0 ? 0,02 : 0,05)        (0 dacă cerereDispusă = 0)
deltaPrețZonă         = (medieZonă − prețulMeu) / medieZonă × 0,05
ajustarePreț          = Σ_zone (vândutÎnZonă × deltaPrețZonă) / vândutTotal
ratingNou             = clamp(rating + ajustareOnorare + ajustarePreț, 0,5, 5,0)
```

- `medieZonă` este media prețurilor ponderată cu **unitățile efectiv vândute** în zonă în acel tick.
- Componenta de preț este 0 dacă în zonă au vândut mai puțin de două magazine sau dacă magazinul nu a vândut nimic.
- Extreme la onorare: 100% → +0,004/tick; 80% → 0; 0% → −0,04/tick.
- Un magazin fără cerere dispusă (preț ≥ rezervă) nu este penalizat, chiar cu raftul gol — [EXP] E2 (Sunstone a rămas la 3,0 la tick-ul 1, restul au coborât la 2,96).

## 9. Prețuri

`PUT /stores/{id}/pricing {productCategory: "PRODUCE", qualityTier: "STANDARD", price}` — întreg 1…1.000.000, permis în AUCTION și PLAYING, doar pe magazinele proprii. Prețul este o setare persistentă, citită în momentul cumpărăturilor fiecărui tick — [DOC] MAN:217-230, [COD] `service/PricingService.java:45-99`, [EXP] E2.

## 10. Harta

| Regulă | Sursă |
|---|---|
| Zone (populație, magazine membre), magazine (capacitate raft), furnizori (preț de listă, capacitate/tick). Un singur produs: `PRODUCE/STANDARD`. | [DOC] MAN:298-300, README:464 |
| Poziția pe hartă nu are efect economic (fără transport sau distanțe). | [DOC] SL-8 |
| Harta de concurs poate diferi de Default și nu este cunoscută dinainte. | [DOC] MAN:27, SL-9 |
| Harta Default: 8 zone, 24 de magazine, 7 furnizori (prețuri 18–24, capacitate totală 5.027/tick). | [DOC] MAN:165, 300; `game-server/src/main/resources/config/*.yaml` |
| Harta Default provine dintr-un generator cu `players: 8`, `storesPerPlayer: 3`, `populationPerPlayer: 335`, `targetStoresPerZone: 4`, 79% magazine cu o zonă și 21% cu două, `supplierCount: 7`, `supplierCapacityMultiplier: 1.13`. | [COD] `game-server/src/main/resources/config/generation.json` |

## 11. Ce poate afla botul la rulare

| Informație | De unde | Statut |
|---|---|---|
| Setările de licitație (sold inițial, durată rundă, polling, cooldown, plafon, limite ofertă) | `GET /game/state → auctionSettings` | [EXP] E1 |
| Zone și populații, magazine (id, nume, rating, proprietar) | `GET /game/state` | [EXP] E1 |
| Capacitatea raftului | `GET /stores/{id}`, evenimentele `auction` și `market` | [EXP] E1/E2 |
| Apartenența magazin → zone | `GET /game/state → zones[].storeIds`, pe orice hartă, de la modificarea organizatorilor din 4 decembrie (commit `82f6e7e`). Pe un server mai vechi: `GET /game/map → data.stores[].zones` **doar dacă harta are geometrie** (Default-ul local întoarce `data: null`); altfel din `zoneNames` al evenimentului `auction` și din `zone-stats` în PLAYING | [COD] `api/GameController.java:122`, [EXP] E1, E3, E28 |
| Furnizori: preț de listă, capacitate, capacitate folosită | `GET /suppliers` | [EXP] E1/E2 |
| Lista echipelor din joc și cine e conectat | `GET /game/state → lobbyTeams` (LOBBY), clasamentul din `tick` | [EXP] E2 |
| Pentru fiecare echipă: scor, sold, venit total — la fiecare tick | evenimentul `tick`, `GET /leaderboard` | [EXP] E2 |
| Pentru fiecare magazin: rating și proprietar — la fiecare tick | evenimentul `zone-stats` | [EXP] E2 |
| Limita de durată a contractelor (deci `playingTicks`, cu aproximare) | mesajul de eroare al unui contract cu durată prea mare | [EXP] E2 |
| Prețurile și stocurile rivalilor | ascunse implicit (`publicStoreVisibility = false`) | [COD], [EXP] E2 |

Nu sunt expuse jucătorilor prin API: `playingTicks`, `tickIntervalMs`, `demandPerCustomer`, `demandElasticityK`, parametrii de rating, penalizarea de anulare, `maxContractDurationFraction`. Manualul spune că acestea se obțin de la organizatori (MAN:25). Vezi [ASSUMPTIONS.md](ASSUMPTIONS.md) pentru cum pot fi estimate.

## 12. Parametri configurabili per joc

Toți din `dto/GameInitRequest.java` și `config/GameProperties.java` ([COD]):

| Parametru | Implicit | Interval permis |
|---|---|---|
| `startingBalance` | 100.000 | 1 – 10.000.000 |
| `tickIntervalMs` | 2.000 | 500 – 60.000 |
| `playingTicks` | 50 (preset local) | 1 – 100.000 |
| `auctionRoundDurationSeconds` | 10 | 1 – 600 |
| `auctionStrategy` | SEQUENTIAL | SEQUENTIAL / ZONE_PARALLEL |
| `auctionMaxStoresPerTeam` | 2 | ≥ 1 |
| `auctionBidCooldownMs` / `auctionPollIntervalMs` | 500 / 250 | ≥ 1 |
| `auctionMinBid` / `auctionMaxBid` | 1 / 1.000.000 | ≥ 1 |
| `contractCancelPenaltyPercent` | 20 | 0 – 100 |
| `maxContractDurationFraction` | 0,1 | (0, 1] |
| `initialRating` / `minRating` / `maxRating` | 3,0 / 0,5 / 5,0 | 0 < min ≤ inițial ≤ max |
| `demandPerCustomer` | 1,5 | ≥ 0 |
| `demandElasticityK` | 3 | > 0 |
| `fulfillmentTarget` | 0,8 | 0 – 1 |
| `fulfillmentRewardScale` / `stockoutPenaltyScale` | 0,02 / 0,05 | ≥ 0 |
| `ratingDeltaScale` | 0,05 | ≥ 0 |
| `publicStoreVisibility`, `exposeQueuedDemand`, `playerStoreRevenueVisibility`, `playerStoreRevenueSummaryVisibility`, `playerSupplierAssociationsVisibility` | false | bool |
