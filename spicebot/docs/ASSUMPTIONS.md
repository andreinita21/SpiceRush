# Ce știm, ce am dedus și ce presupunem

Separare strictă între fapte și presupuneri. Regulile confirmate sunt detaliate, cu surse, în [GAME_RULES.md](GAME_RULES.md) și [API_ANALYSIS.md](API_ANALYSIS.md); aici sunt doar rezumate și clasificate.

## 1. Confirmate explicit în documentație

| # | Regulă | Sursă |
|---|---|---|
| D1 | Scorul unei runde este averea netă: cash + stoc la cel mai mic preț de listă + valoarea de anulare a contractelor vii. | MAN:49-57, SL-14 |
| D2 | Trei runde, scoruri însumate; primele 7 echipe merg la pitch (70% concurs / 30% pitch). | SL-25, SL-26 |
| D3 | Clasamentul combinat ține cont de cea mai proastă clasificare (neclasificat → DNQ → DNS → DSQ). | MAN:131 |
| D4 | Fiecare magazin se licitează o dată; liderul nu își poate mări oferta; termenul nu se prelungește. | MAN:84-90 |
| D5 | Contractele se plătesc integral în avans, livrează de la tick-ul de după activare și pot fi anulate cu penalizare. | MAN:163-213 |
| D6 | Cererea scade liniar cu prețul până la prețul de rezervă; ratingul combină onorarea cererii cu prețul relativ. | MAN:234-294 |
| D7 | Harta și setările de concurs sunt alese de organizatori și pot diferi de cele locale. | MAN:25-27, SL-9 |
| D8 | Serverul din repository rulează aceleași reguli ca în concurs. | MAN:13, SL-5 |

## 2. Confirmate experimental (server local)

| # | Constatare | Experiment |
|---|---|---|
| X1 | Portarea noastră a tick-ului reproduce exact serverul: 0 diferențe la rating (toleranță 1e-9), stoc, sold, venit și scor, pentru 8 echipe și 10 magazine, pe 40 de tick-uri. | E2 |
| X2 | Un magazin cu preț peste cel de rezervă și raft gol nu pierde rating; toate celelalte pierd 0,04 la tick-ul 1. | E2 |
| X3 | Rambursări la anulare: QUEUED = 80% din tot; ACTIVE = 80% din restul calculat de la activare. | E2 |
| X4 | Prioritate în coada furnizorului: preț oferit mai mare, apoi ordinea semnării; un contract care nu încape rămâne QUEUED. | E2 |
| X5 | Un contract cu durata 1 expiră fără livrare; cu durata 2 livrează o singură dată. | E2 |
| X6 | Mesajul de eroare la durată prea mare dezvăluie limita (4 la 40 de tick-uri). | E2 |
| X7 | Toate codurile de eroare la ofertare din [API_ANALYSIS.md](API_ANALYSIS.md); încercările respinse și cele malformate consumă cooldown-ul. | E2 |
| X8 | `ZONE_PARALLEL`: închidere descrescătoare după ofertă; `FALLBACK` când liderul nu mai poate plăti; `currentLeader` nu indică neapărat proprietarul. | E3 |
| X9 | `/game/map` întoarce `data: null` pe Default-ul local și apartenența completă la zone pe o hartă încărcată cu geometrie. De la commit-ul `82f6e7e` al organizatorilor (4 decembrie), apartenența completă vine și în `GET /game/state` (`zones[].storeIds`), pe orice hartă. | E1, E3, E28 |
| X10 | Un al doilea stream cu aceeași cheie îl închide pe primul; a 13-a deschidere într-un minut este refuzată. | E3 |
| X11 | DNQ pentru echipa identificată fără magazin și pentru cea cu ofertă acceptată fără magazin; DNS pentru cea absentă. | E2 |
| X12 | Botul de referință nemodificat, în jocul local de 50 de tick-uri: licitează 1 credit, ia un singur magazin, toate contractele îi sunt respinse (durată 20 > limita 5), venit 0, scor 99.999. | E4 |
| X13 | Conexiunile HTTP inactive de aproximativ un minut sunt închise de server. | E2 |

## 3. Deduse logic din reguli confirmate

| # | Concluzie | Se sprijină pe |
|---|---|---|
| L1 | Un contract de durată D livrează cel mult D − 1 tick-uri, deci costul efectiv pe unitate este cel puțin `preț × D/(D−1)`. | reguli contracte, X5 |
| L2 | Anularea cu un tick înainte de expirare, cu înlocuitor deja activ, coboară costul la `preț × (D−1,6)/(D−2)` la penalizarea de 20%. | formula de rambursare, X3 |
| L3 | Vânzările noastre din tick-ul următor sunt complet previzibile: depind doar de ratingurile deja publicate, de prețul și de stocul nostru. Prețurile rivalilor influențează doar ratingul viitor. | formulele de cerere, X1 |
| L4 | O ofertă plasată după ultimul polling dinaintea termenului nu poate fi văzută, deci nici contracarată, de boții care reacționează la evenimente. | bucla de licitație |
| L5 | Dacă suntem singurul magazin cu proprietar dintr-o zonă, primim toată populația și nu avem componentă de preț în rating. | formulele de cerere și rating |
| L6 | Împărțirea unei comenzi în mai multe contracte mici nu costă nimic în plus și crește șansa de activare la un furnizor aproape plin. | regula „trebuie să încapă integral” |
| L7 | Scorul, soldul și venitul fiecărei echipe sunt publice la fiecare tick, deci cheltuielile și încasările rivalilor se pot reconstitui din diferențe. | evenimentul `tick` |
| L8 | Id-urile contractelor sunt globale și crescătoare, deci arată câte contracte au creat toate echipele. | E2 (id-uri 1–60) |
| L9 | Un DNQ într-o singură rundă ne scoate practic din primele locuri, cât timp alte echipe rămân neclasificate. | D3 |
| L10 | Valoarea unui magazin crește cu durata jocului, pe când soldul inițial rămâne fix; în jocurile lungi bugetul, nu valoarea, limitează oferta rațională. | E5 |

## 4. Ipoteze de validat

| # | Ipoteză | Impact dacă e falsă | Cum o validăm |
|---|---|---|---|
| I1 | Serverul de producție rulează exact codul din repository (commit `b5efca4` la kickoff; pe 4 decembrie organizatorii au publicat o modificare, până la `1144c9b`, deci codul se mai poate schimba). | Mare: orice regulă se poate schimba. | Întrebare către organizatori; test de fum la conectare (forme de payload, coduri de eroare). |
| I2 | Parametrii economici de concurs sunt cei impliciți (cerere 1,5; k = 3; scări de rating; penalizare 20%; fracție 0,1). | Mare: prețul optim și costul contractelor se schimbă. | Estimare online din propriile vânzări și ratinguri; valori furnizate de organizatori prin configurare. |
| I3 | Harta de concurs e generată cu același generator, scalată la numărul de echipe (3 magazine per echipă), deci sunt mai multe magazine decât locuri (plafon 2). | Critic: cu puține magazine apare riscul de DNQ și prețuri mari la licitație. | La conectare numărăm magazinele, echipele și plafonul; strategia se alege din raportul lor. |
| I4 | Durata rundei este de ordinul sutelor sau miilor de tick-uri. | Mare: decide între preț miop și investiție în rating. | Limita de durată a contractelor, în primul moment din PLAYING; valoare de la organizatori. |
| I5 | `maxContractDurationFraction` este 0,1, deci `playingTicks ≈ 10 × limita`. | Mediu: logica de final poate fi decalată. | Valoare de la organizatori; altfel, marjă de siguranță. |
| I6 | `/game/map` va conține geometria (zone per magazin) în producție. | Mediu: fără ea evaluăm magazinele cu informație parțială. | Verificare la conectare. |
| I7 | Licitația de concurs este `SEQUENTIAL`. | Mediu: `ZONE_PARALLEL` cere altă logică de portofoliu. | Detectare la rulare (mai multe runde deschise simultan). Strategia nu e expusă în `auctionSettings`. |
| I8 | Prețurile și stocurile rivalilor sunt ascunse (`publicStoreVisibility = false`). | Mic: dacă sunt publice, modelarea adversarilor devine mai simplă. | `pricing` nenul la magazinele altora în `/game/state`. |
| I9 | Latența până la serverul de producție permite oferte în ultima fereastră de polling (250 ms). | Mare pentru licitație. | Măsurare la conectare și în primele runde. |
| I10 | Tick-ul de producție rămâne mult sub intervalul de tick cu ~20 de echipe. | Mediu: altfel acțiunile noastre pot rata tick-ul. | Măsurare a intervalelor dintre evenimentele `tick` și a latenței scrierilor. |
| I11 | Majoritatea adversarilor pornesc de la botul de referință și rămân slabi la licitație și aprovizionare; câteva echipe vor fi puternice. | Mediu: dictează agresivitatea la licitație și la preț. | Observare în runda 1; modelare din clasament și `zone-stats`. |
| I12 | Parametrii ascunși se pot estima din propriile vânzări (două prețuri diferite sunt suficiente pentru `demandPerCustomer` și prețul de rezervă). | Mediu. | Test în simulator cu parametri aleatori. |
| I13 | Prețul unui rival dintr-o zonă comună se poate deduce din variația ratingului nostru și din venitul lui public. | Mic–mediu. | Test în simulator. |
| I14 | Aceeași hartă și aceleași setări în toate cele trei runde. | Mediu: decide cât învățăm de la o rundă la alta. | Întrebare către organizatori; comparăm `mapId` și setările la fiecare rundă. |
| I15 | Soldul nu se reportează între runde (fiecare joc pornește de la `startingBalance`). | Mic; rezultă din cod (`GameService.java:468-474`). | Confirmare de la organizatori. |

### Ce s-a întâmplat cu ipotezele după simulări (4 decembrie)

| Ipoteză | Stare | Ce face botul acum |
|---|---|---|
| I2 (parametrii economici impliciți) | Nu mai depindem de ea pentru cerere: botul învață cererea per client și prețul de rezervare din vânzările proprii (E12). Parametrii de rating și penalizarea rămân crezuți. | Prețuri de început prudente, apoi curba măsurată. |
| I3 (mai multe magazine decât locuri) | Nu mai depindem de ea contra adversarilor de dezvoltare: 0 DNQ în 1.680 de jocuri-bot din familiile cu penurie (E13, E20). Contra unor licitatori mai agresivi protecția de atunci ceda (E24); cea de acum este descrisă la I15. | Pragul de calitate și plafonul urmăresc raportul dintre magazinele care mai urmează și locurile libere. |
| I6 (geometria hărții în `/game/map`) | **Infirmată pe harta Default** (serverul local întoarce `data: null`), apoi **depășită pe 4 decembrie**: organizatorii publică acum magazinele fiecărei zone în `GET /game/state`, cu sau fără geometrie (E28). | Citește apartenența completă din primul răspuns. Pe un server care nu o publică, estimează vecinii încă nevăzuți (E18). |
| I7 (licitație `SEQUENTIAL`) | Nu mai depindem de ea: calea cu mai multe runde deschise deodată este implementată, măsurată în simulator și rulată o dată pe serverul local (E14). | Detectează modul după numărul de runde deschise. |
| I9 (latența permite oferte în ultima fereastră) | Testată doar local și printr-un proxy cu latență: cu 150–400 ms și variație mare, o parte din oferte ajung prea devreme sau deloc (E17). | Trimite după latența măsurată; rundele pierdute se recuperează în rundele următoare. |
| I11 (adversari slabi, câțiva puternici) | Neschimbată; nu poate fi testată înainte de concurs. Simulatorul acoperă și cazul în care jumătate sau toate echipele joacă la fel ca noi. | — |
| I12 (parametrii se pot estima din vânzări) | **Confirmată în simulator**: două prețuri diferite cu marfă rămasă pe raft ajung; estimările sunt la 1–3% de valorile reale până la tick-ul 5 (E12). | — |
| I13 (prețul rivalului din variația ratingului) | **Confirmată în simulator** pentru un rival cu preț constant: estimare la ±2 credite după 15 tick-uri (`test_rivals_price_is_read_from_how_our_rating_moves`). Cu mai mulți rivali rezultă un preț „efectiv” comun. | Folosit la prețul orientat spre rating. |
| I14 (nouă: un magazin aduce de multe ori bugetul) | Era o presupunere nescrisă a licitației pe cote din numerar, găsită la auditul de hardcoding. Adevărată cu setările documentate (10–40 de bugete pe joc), falsă cu marfă ieftină, piață mică sau joc scurt (E22). **Nu mai depindem de ea.** | Oferta este plafonată și de valoarea estimată a magazinului. Estimarea folosește o lungime de joc asumată (150 de tick-uri) până când cea reală e cunoscută: aceasta este acum ipoteza rămasă. |
| I15 (nouă: adversarii nu plătesc aproape tot bugetul pe un magazin) | Presupunere nescrisă a protecției la DNQ, adevărată pentru adversarii de dezvoltare și falsă pentru cei de evaluare, care merg până la 95% când magazinele nu ajung (E24). **Nu mai depindem de ea** în simulator; pe serverul real, contra unor echipe reale, nu a fost văzută. | Protecția primului magazin urmează prețurile recente și, la nevoie, renunță la orice rezervă (E25). |
| I16 (nouă: clasamentul arată soldul fiecărei echipe și în timpul licitației) | Adevărată pe serverul local: `GET /leaderboard` răspunde în orice fază, cu `balance` pentru fiecare echipă (E2, E26). Neverificată pe serverul de concurs. | Limita după soldul rivalilor se aplică doar dacă lista e completă și arată corect soldul nostru; altfel botul licitează fără ea. |

## 5. Contradicții și nepotriviri găsite

| # | Ce spune o sursă | Ce spune alta / ce face serverul | Ce considerăm adevărat |
|---|---|---|---|
| K1 | SL-16 (note): un contract în coadă „poate aștepta până apare capacitate sau îl anulezi”. | Manualul și codul: la `endTick` contractul QUEUED expiră fără rambursare. | Codul (`SimulationEngine.java:302-308`). |
| K2 | SL-30: în QUEUED rambursarea este 80% „indiferent de timpul de așteptare”. | Adevărat doar până la `endTick`; după, valoarea este 0 (`ContractRefundCalculator.java:11`). | Codul. |
| K3 | README și SL-5: botul de referință „joacă un meci complet” (licitează, contractează, setează prețuri). | Cu opțiunile implicite, în presetul local de 50 de tick-uri nu obține niciun contract și licitează 1 credit (E4). | Experimentul. Botul funcționează doar în jocuri de cel puțin 200 de tick-uri sau cu `--contract-dur` redus. |
| K4 | Comentarii din cod: fracția maximă de durată „implicit 1.0”. | Valoarea implicită reală este 0,1 (`GameProperties.java:83`, confirmat în E2). | 0,1. |
| K5 | Generatorul hărții Default folosește `demandPerCustomer: 1.66`. | Jocul folosește implicit 1,5. | Nu presupunem niciuna; se estimează la rulare. |
| K6 | Slide-urile spun doar că scorurile celor trei runde se adună. | Manualul și codul adaugă ordonarea după clasificare. | Manualul și codul. |
| K7 | Headerul `Retry-After` la cooldown-ul de ofertare este `1` (secunde). | Așteptarea reală este în corp, `retryAfterMs` (sub 500 ms). | `retryAfterMs`. |
| K8 | Manualul: depășirea limitei de reconectări SSE întoarce 429. | Cu `Accept: text/event-stream` serverul răspunde `500` fără corp (E3). | Tratăm ambele coduri ca limită de reconectare. |
| K9 | `Retry-After: 1` la limita de reconectări SSE. | Reumplerea reală este un jeton la 5 secunde. | 5 secunde. |
| K10 | Evenimentul `auction` are câmpul `restricted`, iar botul de referință îl tratează special. | Serverul îl setează mereu pe `false`. | Funcție nefolosită în versiunea curentă; întrebare deschisă. |
