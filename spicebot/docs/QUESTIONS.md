# Întrebări și clarificări

Ordonate după impactul asupra strategiei și arhitecturii. Coloana „Până primim răspuns” arată cum procedăm fără el, ca să nu fim blocați.

## A. Pentru organizatori

### Prioritate 0 — schimbă strategia

| # | Întrebare | De ce contează | Până primim răspuns |
|---|---|---|---|
| O1 | Câte tick-uri are o rundă de concurs (`playingTicks`) și care este intervalul de tick? | Într-un joc de 50 de tick-uri ratingul abia se mișcă și prețul optim e cel miop (~43 pe harta Default). La 1.800 de tick-uri ratingul domină și prețul de echilibru coboară spre cost. Valoarea nu este expusă prin API. | O estimăm din limita de durată a contractelor (×10, presupunând fracția 0,1) și măsurăm intervalul din evenimentele `tick`. |
| O2 | Ce hartă se folosește: câte magazine și zone, raportat la numărul de echipe? Este aceeași în toate cele trei runde? | Cu 3 magazine per echipă și plafon 2 sunt destule pentru toți; cu harta Default (24 de magazine) și 20 de echipe, unele echipe rămân fără magazin și primesc DNQ. | Calculăm raritatea la conectare din numărul de magazine, echipe și plafon și alegem agresivitatea la licitație în funcție de ea. |
| O3 | Confirmați că un DNQ într-o singură rundă plasează echipa sub toate echipele neclasificate în clasamentul combinat? Ce se întâmplă dacă nu sunt suficiente magazine pentru toate echipele? | Decide cât de mult merită plătit pentru primul magazin. | Tratăm obținerea a cel puțin unui magazin ca obligatorie. |
| O4 | Parametrii economici de concurs diferă de cei impliciți? (cerere per client, k de elasticitate, scările de rating, penalizarea de anulare, fracția maximă de durată, soldul inițial) Sunt aceiași în toate rundele? | Prețul de rezervă, prețul optim și costul contractelor depind direct de ei și nu sunt expuși prin API. | Pornim de la valorile implicite și le corectăm din propriile vânzări și ratinguri în primele tick-uri. |
| O5 | Licitația de concurs este `SEQUENTIAL` sau `ZONE_PARALLEL`? Ce durată are o rundă de licitație? | Logica de ofertare diferă (o rundă pe rând față de portofoliu pe lot). Strategia nu apare în `auctionSettings`. | O detectăm din numărul de runde deschise simultan; durata o citim din `auctionSettings`. |

### Prioritate 1 — schimbă riscul operațional

| # | Întrebare | De ce contează | Până primim răspuns |
|---|---|---|---|
| O6 | Serverul de producție rulează exact codul din repository? Vor exista actualizări până duminică sau între runde? | Am validat regulile pe commit-ul `b5efca4`. | Test de fum automat la conectare; urmărim repository-ul upstream. Pe 4 decembrie au publicat deja o modificare a răspunsului `GET /game/state` (E28), deci actualizări există. |
| O7 | Ce înseamnă „fără intervenție în rundă”? Putem reporni botul dacă se blochează? Putem schimba configurația în timpul rundei? | Decide cât de mult trebuie să se bazeze botul pe auto-recuperare. | Proiectăm pentru zero intervenții; repornirea reface starea din server. |
| O8 | Ce comportamente sunt considerate încălcări (DSQ)? Există limite de trafic în afara celor din `application.yml`? | Vrem să rămânem clar în reguli. | Rămânem mult sub bugetele documentate și folosim doar endpoint-urile pentru jucători. |
| O9 | Va exista un server găzduit de test sau o rundă de probă înainte de rundele punctate? Când se deschide lobby-ul și cât durează pauza dintre runde? | Calibrarea latenței și a ceasului se poate face doar pe serverul real. | Calibrare în LOBBY și în primele runde de licitație. |
| O10 | Serverul de producție va întoarce geometria hărții în `/game/map` (zonele fiecărui magazin)? **Răspuns prin cod, 4 decembrie:** nu mai contează; organizatorii publică magazinele fiecărei zone în `GET /game/state` (`zones[].storeIds`), cu sau fără geometrie. | Cu apartenența completă evaluăm toate magazinele înainte de prima rundă de licitație. | Botul citește listele din primul răspuns (E28). Pe un server care nu le publică, învață apartenența din evenimentele `auction`, pe măsură ce apar. |
| O11 | Sunt activate opțiunile de vizibilitate (`publicStoreVisibility`, `exposeQueuedDemand`, asocierile furnizor–echipă)? | Schimbă cât de bine putem observa rivalii. | Detectăm din răspunsuri; altfel deducem din clasament și ratinguri. |
| O12 | Toate echipele joacă în același joc în fiecare rundă sau sunt împărțite pe grupe? | Schimbă concurența pe zonă și la furnizori. | Citim lista echipelor din `lobbyTeams`. |
| O13 | Cum se accesează serverul: HTTPS, doar din rețeaua evenimentului, printr-un proxy? | Latența și bugetul de autentificări eșuate per IP sunt comune dacă toți ieșim prin același IP. | Măsurăm; validăm cheia cu o singură cerere. |

### Prioritate 2 — detalii

| # | Întrebare | Până primim răspuns |
|---|---|---|
| O14 | Cum se departajează echipele cu același scor total? | Presupunem că nu contează în practică. |
| O15 | Câmpul `restricted` din evenimentele de licitație este folosit? | Îl tratăm ca informativ și îl înregistrăm. |
| O16 | O rundă poate depăși 30 de minute (durata de viață a unui stream SSE)? | Reconectarea planificată face oricum parte din client. |
| O17 | Grila exactă de punctare a pitch-ului. | Păstrăm jurnalul experimentelor și al deciziilor, util pentru pitch. |

### Întrebări apărute după simulări (4 decembrie)

Cele mai multe dintre întrebările de mai sus au acum un răspuns în cod: botul descoperă sau învață singur ce nu i se spune. Rămân utile mai ales răspunsurile care îi dau informație *înainte* de licitație, singurul moment în care nu poate învăța nimic din joc.

| # | Întrebare | Ce schimbă răspunsul | Ce facem fără răspuns |
|---|---|---|---|
| O18 | Setările (lungimea jocului, intervalul de tick, parametrii economici, harta) sunt aceleași în toate cele trei runde? | Dacă da, ce aflăm în runda 1 poate fi folosit din start în rundele 2 și 3 (de exemplu lungimea exactă a jocului, pe care API-ul nu o dă). | Fiecare rundă este tratată ca necunoscută; după runda 1 putem seta manual `SPICEBOT_OVERRIDES__PLAYING_TICKS` dacă organizatorii confirmă. |
| O19 | Limitele de contracte per echipă (5.000 pe joc, 256 simultan) sunt cele din `application.yml`? | Rularea contractelor consumă mai multe contracte decât strategia simplă. | Rularea se oprește singură după 60% din bugetul documentat (`contract_budget`). |
| O20 | Penalizarea de anulare este 20%? | La peste ~40%, înlocuirea contractelor înainte de expirare pierde bani. | Folosim 20%; dacă se anunță altă valoare, se pune în `[overrides]` sau se oprește rularea (`roll_contracts = false`). |
| O21 | Hărțile de concurs au prețuri, populație și buget de același ordin de mărime ca harta Default? | Dacă un magazin aduce mai puțin decât bugetul, contează cât plătim pe el, nu doar ce magazin luăm (E22). | Botul citește totul din API și plafonează oferta la un sfert din profitul estimat al magazinului; singurul lucru pe care îl presupune este lungimea jocului. |
| O22 | Câte magazine vor fi față de numărul de echipe? Harta Default are 24 de magazine, gândite pentru 8 echipe. | Cu 20 de echipe pe o asemenea hartă nu ajung magazine pentru toți: licitația devine „cine plătește mai mult”, iar o rundă fără magazin înseamnă DNQ (E24, E25). | Botul numără magazinele rămase și echipele fără magazin și, când e nevoie, plătește până la tot bugetul pentru primul magazin. |

Răspunsul la O1 (lungimea jocului) a devenit mai puțin critic, dar rămâne cel mai valoros: fără lungimea jocului, valoarea în credite a unui magazin se calculează la licitație cu o lungime asumată (150 de tick-uri, E22). O10 (geometria hărții) s-a rezolvat fără răspuns: de la modificarea organizatorilor din 4 decembrie, harta completă vine în `GET /game/state` (E28).

## B. Pentru tine

Stadiu la 4 decembrie: ai confirmat continuarea în Python, cu ordinea de priorități propusă și commit-uri pe branch-ul `spicebot` (U1, U5, U6). U2, U3, U4 și U7 rămân deschise. Până la un răspuns la U4 am mers pe recomandarea de acolo: întâi nicio rundă fără magazin, apoi profit. În simulator configurația implicită are 0 DNQ; o escaladare și mai prudentă există ca comutator, dar costă profit fără să mai prevină ceva măsurabil (E13, E20). Tot după recomandarea de la U4 a fost aleasă și cota plafonului de valoare de la licitație (E22): 0,25, care duce cele mai multe serii în primii 7, nu 0,5, care câștigă mai des jocurile lungi într-o economie mică. Dacă ținta ta este locul 1, aceasta este prima setare de revăzut (`value_bid_share`). A doua decizie luată în același spirit: când magazinele nu ajung pentru toți și prețurile o cer, botul plătește până la tot bugetul pentru primul magazin (E25). Runda aceea aduce atunci un scor mic, dar echipa rămâne clasificată. Dacă preferi să păstreze mereu o rezervă, cu riscul unui DNQ, comutatorul este `first_store_all_in`.


| # | Întrebare | De ce contează | Recomandarea mea |
|---|---|---|---|
| U1 | În ce limbaj vrei botul și simulatorul? | Echipa îl va modifica între runde, sub presiune de timp. | Python 3.12+ cu dependențe minime: logica de decizie e aritmetică simplă, iar traficul necesar e sub 20 de cereri pe secundă. Portarea Python a tick-ului este deja validată față de server. |
| U2 | Ai primit deja de la organizatori setări, program sau acces la un server de test („demo”-ul din mesajul tău este doar serverul local?) | Tot ce e confirmat scoate o ipoteză din listă. | — |
| U3 | Pe ce mașină și în ce rețea va rula botul duminică? | Latența și stabilitatea decid marjele de siguranță la licitație. | Cablu sau Wi-Fi stabil, laptop alimentat, un singur proces per cheie. |
| U4 | Ce țintă de risc preferi: loc sigur în primele 7 (pitch) sau maximizarea șansei de locul 1? | Schimbă agresivitatea la licitație și la războiul de prețuri. | Robustețe întâi: nicio rundă cu DNQ, apoi profit. |
| U5 | Planul complet (simulator, 20 de adversari, optimizare, teste de stres) depășește probabil timpul până duminică dimineață. Ești de acord cu o ordine de priorități? | Kickoff-ul este astăzi, 4 decembrie; rundele sunt duminică, 6 decembrie. | 1) client robust + licitație + aprovizionare + preț de bază; 2) simulator rapid cu adversari; 3) optimizare și modelarea adversarilor; 4) restul. |
| U6 | Pot face commit și push în repository-ul privat pe măsură ce lucrez? | Regula mea implicită este să fac commit doar la cerere. | Da, pe un branch de lucru, cu commit-uri mici. |
| U7 | Instalarea Maven prin Homebrew a actualizat OpenJDK-ul Homebrew (26 → 27) și a dezinstalat automat `mlx` și `mlx-c`, pe care Homebrew le considera dependențe orfane. Le vrei înapoi? | Efect secundar pe care nu l-ai cerut. | `brew install mlx mlx-c` le readuce. |
