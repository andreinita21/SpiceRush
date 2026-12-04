# Situații-limită și modul de gestionare

Coloana „Statut” folosește etichetele din [GAME_RULES.md](GAME_RULES.md). Coloana „Gestionare” descrie comportamentul dorit. Rândurile care încep cu „Implementat” sunt deja în cod și acoperite de teste; celelalte sunt planificate.

## Licitație

| # | Situație | Ce face serverul | Statut | Gestionare planificată |
|---|---|---|---|---|
| A1 | Nu câștigăm niciun magazin într-o rundă | Scor = sold inițial, clasificare DNQ; în clasamentul combinat suntem sub toate echipele neclasificate | [DOC] [COD] [EXP] | Regulă de siguranță cu prioritate maximă: pe măsură ce rundele rămase scad, pragul de ofertă urcă până la tot bugetul disponibil minus capitalul minim de lucru. |
| A2 | Suntem lideri și cineva ne depășește în ultimele milisecunde | Liderul nu își poate mări oferta; după depășire trebuie o ofertă nouă, limitată de cooldown | [COD] [EXP] | Nu licităm devreme decât dacă vrem să descurajăm. Oferta decisivă se plasează în ultima fereastră de polling, la valoarea maximă pe care o acceptăm. |
| A3 | Oferta ajunge după termen | `409 ROUND_EXPIRED`; magazinul merge la liderul de atunci | [EXP] | Marjă de siguranță calculată din latența măsurată și din decalajul de ceas; marja se recalibrează după fiecare rundă. |
| A4 | Ofertă respinsă (prea mică, malformată) | Consumă totuși cooldown-ul de 500 ms | [EXP] | O singură ofertă „bună” la final; validare locală completă înainte de trimitere. |
| A5 | `ZONE_PARALLEL`: conducem mai multe runde decât putem plăti sau deține | Închidere în ordinea descrescătoare a ofertei; rundele pe care nu le mai putem lua trec la următorul ofertant | [EXP] | Tratăm ofertele paralele ca pe un portofoliu ordonat: cea mai dorită primește oferta cea mai mare. Proprietarul real se confirmă din `/game/state`, nu din `currentLeader`. |
| A6 | Doi ofertanți cu aceeași sumă | A doua ofertă e respinsă (`BID_TOO_LOW`); la închidere contează ordinea cronologică | [COD] [EXP] | Sume ne-rotunde, ca să evităm coliziunile cu ofertele „rotunde” ale altor boți. |
| A7 | Ne conectăm după începerea licitației | Ne putem identifica și licita în rundele rămase; rundele închise nu se redeschid | [DOC] | La pornire citim faza; dacă e AUCTION, intrăm direct în logica de licitație cu instantaneul SSE. |
| A8 | Magazin fără nicio ofertă | Rămâne fără proprietar și nu primește clienți | [DOC] [EXP] | Intră în evaluare: mai puține magazine cu proprietar într-o zonă înseamnă mai mulți clienți pentru cele rămase. |
| A9 | Eveniment `auction` cu `restricted: true` | În codul actual câmpul este mereu `false`; botul de referință are o ramură care îl tratează | [COD] | Tratăm valoarea necunoscută conservator: înregistrăm în log, continuăm să licităm normal și semnalăm. Întrebare deschisă pentru organizatori. |
| A10 | Harta nu are geometrie (`/game/map → data: null`) | Serverul actual publică oricum magazinele fiecărei zone în `GET /game/state` (`zones[].storeIds`). Pe unul mai vechi, apartenența la zone apare doar pe măsură ce se deschid rundele | [COD] [EXP] E28 | Implementat: apartenența completă se citește din primul răspuns. Fără liste: evaluare cu informație incompletă, cu estimarea concurenței din numărul de magazine și zone, actualizată la fiecare rundă. |
| A11 | Soldul este 0 până la pornirea licitației | Serverul atribuie soldul inițial abia la `start-auction`; `GET /teams/me` din LOBBY întoarce 0 | [EXP] E1, E9 | Implementat: soldul se recitește la primul eveniment de licitație și înaintea fiecărei oferte decisive. |
| A12 | Ultima șansă la un magazin, fără semne de concurență | — | [EXP] E9 | Implementat: plafonul urcă la tot bugetul disponibil, dar suma oferită urmează prețurile de închidere văzute până atunci. |

## Începutul fazei PLAYING

| # | Situație | Ce face serverul | Statut | Gestionare planificată |
|---|---|---|---|---|
| P1 | Tick-ul 1: niciun magazin nu poate avea stoc | Orice magazin cu preț sub cel de rezervă sau fără preț pierde 0,04 rating | [EXP] | Imediat după câștigarea magazinului setăm un preț peste cel de rezervă („magazin închis”), apoi trecem la prețul de vânzare înainte de tick-ul 2. |
| P2 | Fereastra dintre începutul PLAYING și tick-ul 1 este scurtă și variabilă | Contractele semnate în ea se activează la tick-ul 1 și livrează la tick-ul 2; cele semnate mai târziu pierd un tick | [COD] [EXP] | Contractele inițiale sunt pregătite din timpul licitației și trimise imediat ce faza devine PLAYING. |
| P3 | Preț nesetat când sosește prima livrare | Marfa se vinde la preț 0 | [DOC] [COD] | Prețul există întotdeauna înaintea oricărei livrări; verificare la fiecare tick. |
| P4 | Mulți boți semnează simultan la furnizorul cel mai ieftin | Prioritate după `offeredPrice`, apoi după ordinea sosirii; restul rămân QUEUED | [EXP] | Împărțim comanda în contracte mici, pe mai mulți furnizori, cu prime de preț calculate față de alternativa următoare. |
| P5 | Joc atât de scurt încât limita de durată a contractelor este 1 | Niciun contract nu poate livra (expiră în coadă) | [COD], test unitar | Implementat: botul nu comandă nimic; păstrează banii. |
| P6 | Toți comandă simultan la furnizorul cel mai ieftin | Contractele care nu încap rămân QUEUED; anularea lor costă 20% | [EXP] E7 | Implementat: cotă proporțională pe furnizor și primă mică de preț; anulare după un număr configurabil de tick-uri în coadă. |

## Contracte și stoc

| # | Situație | Ce face serverul | Statut | Gestionare planificată |
|---|---|---|---|---|
| C1 | Contract QUEUED care nu se mai activează | La `endTick` expiră fără rambursare | [DOC] [COD] | Anulăm orice contract QUEUED înainte de `endTick − 1` (recuperăm 80%) sau mai devreme dacă nu mai are timp util de livrare. |
| C2 | Contract ACTIVE lăsat să expire | Ultima livrare la `endTick`; valoarea de rambursare rămasă se pierde | [COD] | Comparăm la fiecare tick valoarea ultimei livrări cu rambursarea; anulăm când rambursarea e mai mare. |
| C3 | `durationTicks = 1` | Expiră înainte de activare, banii se pierd integral | [EXP] | Durata minimă trimisă este 2; preferăm durate cât mai lungi permise de buget. |
| C4 | Livrare peste spațiul liber de pe raft | Surplusul se pierde, plătit | [DOC] [COD] | Cantitatea pe tick se dimensionează față de vânzările prognozate și de spațiul liber; anulăm excesul când cererea scade. |
| C5 | `POST /contracts` cu timeout | Posibil executat și taxat; id-ul nu vine în răspuns | [COD] | Nu retrimitem orbește. Verificăm soldul prin `GET /teams/me` și așteptăm următorul eveniment `contracts`. |
| C6 | Durată peste limită | `400` cu limita în mesaj, fără taxare | [EXP] | Citim limita din primul refuz și o păstrăm; nu presupunem `playingTicks`. |
| C7 | Furnizor plin | Contractul stă în coadă, cu banii blocați | [DOC] | Urmărim `usedCapacity`; trecem la alt furnizor când costul așteptării depășește diferența de preț. |
| C8 | Reînnoirea unui contract la același furnizor plin | Capacitatea se eliberează abia după procesarea cozii din tick-ul expirării, deci apare un tick fără livrare | [COD] | Stoc-tampon de aproximativ un tick de vânzări sau reînnoire decalată pe alt furnizor. |
| C9 | 256 de contracte vii | `429 CONTRACT_LIMIT` | [DOC] [COD] | Plafon intern mult sub limită. |
| C10 | Contracte care depășesc sfârșitul jocului | Contează în scor la valoarea de anulare (80% din rest) | [DOC] [EXP] | Ultimele contracte se dimensionează ca să se termine imediat după ultimul tick. |
| C11 | Stoc rămas la final | Evaluat la cel mai mic preț de listă | [COD] [EXP] | Stocul final nu e o pierdere totală; evităm doar cumpărarea lui la prețuri mult peste minim. |

## Prețuri și rating

| # | Situație | Ce face serverul | Statut | Gestionare planificată |
|---|---|---|---|---|
| R1 | Stoc mai mic decât cererea dispusă | Penalizare de rating proporțională cu lipsa (până la −0,04/tick) | [DOC] [EXP] | Ridicăm prețul până când cererea dispusă coboară la nivelul stocului. |
| R2 | Preț ≥ prețul de rezervă | Cerere 0, fără vânzări, fără penalizare | [EXP] | Folosit deliberat când raftul e gol. |
| R3 | Suntem singurul magazin cu proprietar din zonă | Primim toată populația; componenta de preț a ratingului este 0 | [COD] | Preț la optimul de monopol. |
| R4 | Un rival vinde foarte ieftin în zona noastră | Media zonei scade, ratingul nostru scade | [COD] | Detectăm din scăderea neexplicată a ratingului nostru; răspunsul depinde de orizontul rămas. |
| R5 | Rivalul nu vinde nimic (fără stoc) | Fără componentă de preț; ratingul lui scade singur | [COD] | Preț la optimul de monopol cât timp durează. |
| R6 | Rating la limita de jos sau de sus | Plafonat la 0,5 / 5,0 | [DOC] | Modelul de cerere folosește valorile plafonate. |
| R7 | Rotunjiri | Clienții, bazinul și cererea se rotunjesc independent; suma clienților poate diferi de populație | [DOC] [EXP] | Folosim exact aceleași rotunjiri ca serverul (validate în E2). |

## Rețea, flux de evenimente și reziliență

| # | Situație | Ce face serverul | Statut | Gestionare planificată |
|---|---|---|---|---|
| N1 | Streamul SSE cade | Evenimentele pierdute nu se retrimit; la reconectare vine un instantaneu | [DOC] | Reconectare cu backoff și jitter, apoi resincronizare completă din `/game/state`, `/teams/me`, `/suppliers`. |
| N2 | Prea multe reconectări | `429` sau `500` (după headerul `Accept`); reumplere cu un jeton la 5 s | [EXP] | Buget propriu de reconectări; în lipsa streamului trecem pe polling REST. |
| N3 | Un al doilea client cu aceeași cheie | Primul stream e închis | [EXP] | Regulă operațională: un singur proces per cheie; detectăm înlocuirea și alertăm. |
| N4 | Conexiune keep-alive inactivă | Serverul o închide după circa un minut | [EXP] | Menținem conexiunea caldă și tratăm eroarea de transport pe conexiuni vechi. |
| N5 | Tick lent sau server aglomerat | Scrierile așteaptă la lock; răspunsurile întârzie | [COD] | Timeout-uri pe cerere, decizii legate de numărul tick-ului, nu de ceas; strategie de rezervă dacă decizia nu e gata la timp. |
| N6 | Botul repornește în timpul jocului | Starea serverului rămâne; instantaneul SSE reface contractele și stocul | [COD] | Pornire fără stare locală obligatorie: reconstruim totul din server; persistența locală e doar pentru istoric și calibrări. |
| N7 | Joc resetat sau anulat | `409 GAME_RESET` la scrieri; `tick` cu `FINISHED` | [COD] [EXP] | Golim starea locală și revenim la descoperire. |
| N8 | Evenimente dublate sau în altă ordine după reconectare | Id-urile terminale sunt retrimise | [DOC] | Aplicare idempotentă, cu deduplicare pe id și pe numărul tick-ului. |
| N9 | Câmpuri necunoscute sau lipsă în JSON | — | — | Parsare tolerantă; valorile critice lipsă duc la comportament conservator, nu la valori inventate. |
| N10 | Cheie greșită în configurare | `401`, iar după 30 de eșecuri pe minut per IP, `429` | [COD] | Validare la pornire cu o singură cerere; oprire controlată la `401`. |
| N11 | Organizatorii schimbă setările unui joc după ce a pornit | Nu se poate: `PUT /admin/game/{id}` acceptă doar jocuri în stadiul de ciornă (`Only DRAFT games can be edited`) | [COD] `service/GameService.java:633-638` | Setările se citesc o dată pe joc. Între jocuri se pot schimba: botul nu păstrează nimic învățat de la un joc la altul. |

## Sfârșitul jocului

| # | Situație | Ce face serverul | Statut | Gestionare planificată |
|---|---|---|---|---|
| F1 | Ultimul tick | Livrări, vânzări și ratinguri rulează normal, apoi scorul îngheață | [DOC] [EXP] | Prețul ultimelor tick-uri ignoră efectul asupra ratingului. |
| F2 | Contract care expiră exact la ultimul tick | Valorează 0 în scor | [COD] | Evităm; preferăm `endTick = ultimulTick + 1`. |
| F3 | Acțiuni după `FINISHED` | `409 WRONG_PHASE` | [EXP] | Oprim acțiunile și ne deconectăm curat. |
| F4 | Nu știm `playingTicks` exact | Nu este expus prin API | [COD] | Estimare din limita de durată; marjă de siguranță la logica de final; valoare furnizată de organizatori prin configurare, dacă există. |

## Situații găsite prin simulare și prin meciuri pe serverul local

Toate rândurile de mai jos sunt implementate și au teste; coloana „Dovadă” trimite la experimentul din [EXPERIMENTS.md](EXPERIMENTS.md).

| # | Situație | Ce se întâmpla | Gestionare implementată | Dovadă |
|---|---|---|---|---|
| S1 | Parametrii ascunși ai cererii diferă de cei impliciți | Prețul cerut era peste ce plătește oricine (vânzări zero) sau comenzile erau duble față de cerere | Cererea se învață din vânzările proprii; prețuri de început prudente; prima comandă redusă | E12 |
| S2 | Tot atâtea magazine câte echipe, mai multe echipe care licitează la fel ca noi | Fără magazin (DNQ) în 21% din jocuri, cu logica de licitație de atunci | Pragul de calitate dispare când magazinele abia ajung, oferta țintește peste prețurile din ultima clipă ale rivalilor, plafonul urcă odată cu penuria; escaladarea până la tot bugetul a rămas un comutator oprit | E13, E19, E20 |
| S3 | Marfă foarte scumpă față de buget | Rezerva de capital de lucru depășea soldul, nicio ofertă nu trecea de prețul vizibil | Rezerva este plafonată ca parte din numerar | E13 |
| S4 | Harta fără geometrie (ca harta Default) | La începutul licitației orice magazin pare singur în zonă; botul cumpăra primele magazine apărute | Vecinii nevăzuți încă sunt estimați din ce s-a aflat până atunci. De la modificarea organizatorilor din 4 decembrie, situația apare doar pe un server care nu publică `zones[].storeIds` | E18, E28 |
| S5 | Botul este repornit în timpul licitației sau al jocului | O schimbare de fază aflată la resincronizare nu pornea jocul; sfârșitul nu era înregistrat | Un singur loc tratează tranzițiile de fază; watchdog armat de la începutul jocului | E10 |
| S6 | Două instanțe ale botului cu aceeași cheie | Își închid stream-ul una alteia; fiecare vede doar o parte din tick-uri | Blocaj de instanță unică pe mașină; eroarea `stream_contested` pentru altă mașină | E10 |
| S7 | Stream-ul tace în timpul jocului | Botul nu mai decidea nimic | Citește starea prin polling și ajustează doar prețurile; comenzile și anulările sunt reținute cât timp contractele nu sunt la zi | E10 |
| S8 | Contracte foarte scurte, tick-uri rapide | Câte 8–10 scrieri pe tick depășeau limita proprie de trafic; acțiuni peste termen | Acțiunile unei decizii pleacă simultan; limită proprie de 30 de scrieri pe secundă | E15 |
| S9 | Mai multe runde deschise deodată, ofertă timpurie aproape de termen | Cooldown-ul ofertei timpurii ar fi blocat oferta decisivă | Oferta timpurie este reținută dacă s-ar suprapune | testul `test_no_early_bid_when_its_cooldown_would_block_the_decisive_one` |
| S10 | Latență variabilă de sute de milisecunde | Oferta „din ultima clipă” ajunge uneori destul de devreme ca un rival să răspundă, sau prea târziu | Trimitere după latența măsurată (p95) plus marjă; acceptăm că unele runde se pierd | E17 |
| S11 | Strategia aruncă o excepție | Tick fără nicio acțiune | Apelul este preluat de strategia de bază și numărat | testul `test_a_failing_strategy_is_answered_by_the_baseline_and_gets_the_next_call_again` |
| S12 | O cheie de configurare scrisă greșit sau pusă în alt loc | Era ignorată fără niciun mesaj | Eroare la pornire | testul `test_a_strategy_setting_that_would_be_ignored_is_an_error` |
| S14 | Joc foarte lung cu limită de durată foarte mică | Rularea contractelor ar putea epuiza cele 5.000 de contracte permise unei echipe pe joc, după care nu mai există aprovizionare | Rularea se oprește după 60% din buget (`contract_budget`, `roll_budget_share`); restul rămâne pentru aprovizionare simplă | testul `test_rolling_stops_before_the_contract_budget_of_the_game_runs_out` |
| S13 | Joc prea scurt pentru orice livrare (limita de durată 1) | Nimeni nu poate vinde nimic; magazinul cumpărat este pierdere curată | Nu se semnează contracte; nu putem ști asta în timpul licitației | familia `randomized`, jocurile de 10 tick-uri |
| S15 | Economie mică față de buget: marfă ieftină, piață mică sau joc scurt | Botul plătea pe magazine mai mult decât aduc; în cel mai slab joc termina sub bugetul de pornire | Plafon de valoare: oferta nu depășește un sfert din profitul estimat al magazinului. Nu se aplică primului magazin când magazinele nu ajung | E22 |
| S16 | Mai puține magazine decât echipe, iar rivalii plătesc aproape tot bugetul pe un magazin | Plafonul nostru (numerar minus rezerva de lucru, 70–77%) era sub ce plăteau ei (95%): pierdeam fiecare rundă și rămâneam fără magazin | Când rundele rămase, minus echipele care rămân sigur pe dinafară, sunt puține și toate magazinele recente s-au vândut peste tot ce voiam să plătim, răbdarea se termină: oferta merge până la numerar minus 10%, iar în ultimele runde rezervele cad (tot numerarul minus 2%, trimis la deschiderea rundei; tot, dacă și atât a fost bătut) | E24, E25 |
| S17 | Aceeași piață aglomerată, dar cu rivali care plătesc moderat | O protecție care pornea devreme plătea circa 80% din buget unde circa 60% ajungea: după ce rivalii puternici își iau magazinul, prețurile scad | Protecția de la S16 pornește devreme doar dacă prețurile recente sunt toate peste limita noastră; altfel rămâne logica răbdătoare până în ultimele trei runde | E25 |
| S18 | Mai multe runde deschise deodată, niciun magazin și o singură ofertă decisivă | Oferta era bătută și nu mai exista alta, deși rămâneau magazine fără cumpărător | O ofertă mică, timpurie, și pe a doua alegere: până la închidere nimic nu e rezervat, iar o ofertă de care nu mai avem nevoie trece la următorul ofertant | E24, E25 |
| S19 | Preț coborât pentru rating când raftul nu poate servi cererea | Raft golit în fiecare tick, clienți neserviți, rating în scădere; cu puțin numerar și un joc lung, faliment | Prețul coborât pentru rating nu trece sub cel la care cererea ar depăși marfa de pe raft | E24, E25 |
| S20 | Prețul maxim acceptat de clienți e doar puțin peste prețul furnizorilor | Contractele scurte, alese când banii nu ajung, costau pe unitate mai mult decât se poate încasa | Lungimea contractului se alege după ce rămâne după costul mărfii, nu doar după câte unități încap în numerar | E24, E25 |
| S21 | Spre sfârșitul licitației rivalii au rămas cu puțin numerar | Botul oferea cât costaseră magazinele mai devreme (88–98% din buget), deși nimeni nu mai putea plăti nici jumătate | Nicio ofertă nu trece de soldul celui mai bogat rival care mai are loc de un magazin, plus un credit. Soldurile vin din clasament, citit înaintea fiecărei oferte decisive; limita se aplică doar dacă lista e completă și arată corect soldul nostru | E25 |
| S22 | Latența rețelei este aproape cât fereastra de decizie (tick-uri de 500 ms, 150–250 ms dus-întors) | Cele mai multe scrieri nu primesc răspuns până la termen; întrerupătorul de circuit se deschide | Nicio plată nu este retrimisă; botul continuă cu ce reușește să trimită. Nu există o reparație: la asemenea tick-uri e nevoie de o rețea mai bună | E26 |
| S23 | Limite de trafic mult sub cele documentate (serverul local pornit cu 10 cereri și 2 scrieri pe secundă, în loc de 1.000 și 100) | Scrierile peste buget primesc `429` | La `429` bugetul vizat se oprește pe durata cerută de server și rata proprie scade; plățile nu se retrimit orbește; acțiunile care nu mai încap în tick sunt abandonate. Botul rămâne funcțional, dar trimite doar o parte din acțiuni și nu le ordonează după valoare | E27 |
| S24 | Organizatorii schimbă forma unui răspuns între kickoff și concurs (4 decembrie: câmp nou în `GET /game/state`) | Parserul ignoră câmpurile necunoscute, deci nu se strică nimic; informația nouă rămânea însă nefolosită | Câmpul nou este citit și folosit; înaintea fiecărei runde se verifică `git fetch upstream` | E28 |

Rămân neacoperite: o penalizare de anulare mult peste 20% (rularea ar pierde bani până este oprită din configurare), reguli de rating diferite de cele implicite, pierderea a aproximativ 8% din marfă într-o piață în care un magazin vinde doar câteva unități pe tick (E22), un joc mult mai lung decât cele 150 de tick-uri asumate la licitație într-o economie mică (plafonul de valoare devine prea prudent până se află lungimea), un rival care oferă tot bugetul chiar la deschiderea rundei înaintea noastră (într-o piață aglomerată, prima ofertă de acest fel câștigă), o piață cu prea puține magazine și licitație paralelă contra unor rivali care plătesc aproape tot (în E25 rămânem acolo cu magazin, dar plătit cu 82% din buget).
