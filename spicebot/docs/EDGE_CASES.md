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
| A10 | Harta nu are geometrie (`/game/map → data: null`) | Apartenența la zone apare doar pe măsură ce se deschid rundele | [EXP] | Evaluare cu informație incompletă: estimăm concurența din numărul de magazine și zone, actualizăm la fiecare rundă. |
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

## Sfârșitul jocului

| # | Situație | Ce face serverul | Statut | Gestionare planificată |
|---|---|---|---|---|
| F1 | Ultimul tick | Livrări, vânzări și ratinguri rulează normal, apoi scorul îngheață | [DOC] [EXP] | Prețul ultimelor tick-uri ignoră efectul asupra ratingului. |
| F2 | Contract care expiră exact la ultimul tick | Valorează 0 în scor | [COD] | Evităm; preferăm `endTick = ultimulTick + 1`. |
| F3 | Acțiuni după `FINISHED` | `409 WRONG_PHASE` | [EXP] | Oprim acțiunile și ne deconectăm curat. |
| F4 | Nu știm `playingTicks` exact | Nu este expus prin API | [COD] | Estimare din limita de durată; marjă de siguranță la logica de final; valoare furnizată de organizatori prin configurare, dacă există. |
