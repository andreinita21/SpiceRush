# Audit de hardcoding

Întrebarea la care răspunde acest document: dacă serverul de concurs are alte setări decât cel local (alt buget, altă hartă, alte prețuri, altă durată, alți timpi), există în cod vreo valoare care ne-ar strica jocul fără să schimbăm sursa?

Pe scurt (audit din 4 decembrie):

- **O valoare luată din mediul demo era scrisă în codul botului**: 250 ms, intervalul dintre sondajele licitației, folosit ca rezervă când setările licitației lipseau. A fost eliminată.
- **13 numere de reglaj erau în cod, nu în configurare** (timpi ai buclei de rulare, toleranțe, praguri ale strategiei). Au fost mutate în `config/defaults.toml`, cu aceleași valori.
- **Comportamentul nu s-a schimbat**: benchmarkul B1, reluat pe codul refăcut, dă aceleași rezultate ca înainte, cifră cu cifră (4.608 valori comparate, 720 de jocuri; detalii în E23).
- **Auditul a găsit și o dependență care nu era un număr**: licitația pe cote din numerar presupunea, fără să o spună, că un magazin aduce de multe ori bugetul. Unde nu e așa, botul plătea prea mult. A fost corectată și măsurată (E22 în [EXPERIMENTS.md](EXPERIMENTS.md)).
- **Evaluarea pe jocuri nefolosite la dezvoltare a găsit alte patru presupuneri de același fel** (E24): că rivalii nu plătesc aproape tot bugetul pe un magazin, că o singură ofertă decisivă ajunge la licitația paralelă, că un preț mic crește întotdeauna ratingul și că marfa se vinde mult peste cost. Niciuna nu era un număr în cod; toate au fost reparate (E25).
- **Un test păstrează rezultatul**: un număr nou în codul botului, fără nume, fără setare și fără justificare, pică testele.

## 1. Ce s-a verificat și cum

Aria este codul pe care îl rulează botul în concurs: `api/`, `core/`, `rules/`, `runtime/`, `strategy/`, `util/`, `config.py`, `logging_setup.py`, `cli.py`. În afara ei sunt `sim/` (simulatorul și adversarii, vezi secțiunea 7) și `tools/` (auditul însuși și ajutorul care pornește jocuri pe serverul local).

1. **Scanare a tuturor numerelor.** `spicebot/tools/literal_audit.py` citește arborele sintactic al fiecărui fișier și clasifică fiecare număr diferit de 0 și 1.
2. **Citire manuală** a fiecărui număr pe care regulile scanării nu îl explică.
3. **Căutare de adrese și chei** în șirurile de caractere din cod.
4. **Citirea configurării** după parametri exprimați în unități absolute (credite, unități, tick-uri), care nu se scalează singuri cu mediul.
5. **Reluarea benchmarkului B1** după modificări, comparată cu rezultatul publicat.

Raportul scanării se reproduce cu:

```bash
uv run python -m spicebot.tools.literal_audit
```

## 2. Rezultatul scanării

155 de numere diferite de 0 și 1, în 32 de fișiere (la commit-ul `f05b1dc`):

| Fel | Câte | Exemple |
|---|---|---|
| conversie de unități | 31 | `/ 1000.0` (ms în secunde), `/ 100` (procente), `/ 60.0` (pe minut) |
| constantă cu nume și comentariu | 31 | `MAX_RETAIL_PRICE`, `FIRST_DELIVERY_AFTER_TICKS`, `_EXHAUSTIVE_PRICES` |
| justificat individual | 30 | coduri de ieșire ale procesului, `0.5` din rotunjirea Java, percentilele afișate în log |
| index sau tăiere de text | 20 | `plan[2]`, primele 200 de caractere ale unui mesaj de eroare |
| cod de stare HTTP, în client | 16 | `429`, `status >= 500` |
| precizia unui număr din log | 15 | `round(x, 2)` |
| intervalul acceptat al unei setări | 8 | `setting(ge=2)` |
| ridicare la pătrat | 4 | `** 2` |
| **neexplicat** | **0** | |

Adrese de server scrise în cod: 0. Cheia API se acceptă doar din mediu; o cheie scrisă într-un fișier de configurare oprește botul la pornire.

## 3. Ce s-a găsit și ce s-a schimbat

| Ce era în cod | Unde | Ce s-a făcut |
|---|---|---|
| `250` ms ca interval de sondaj al licitației, când `auctionSettings` lipsește. Este valoarea serverului local. | `runtime/bot.py`, așteptarea fazei PLAYING | Eliminat. Fără setări publicate, botul nu mai presupune niciun interval; rămâne doar partea fixă a așteptării, din configurare. |
| Cât așteaptă PLAYING după ultima rundă: 4 intervale de sondaj + 2 s, verificând la 20 ms | `runtime/bot.py` | `auction.playing_wait_polls`, `playing_wait_extra_s`, `playing_wait_step_ms` |
| Percentila 95 a latenței măsurate și minimum 3 măsurători, în trei locuri | `runtime/bot.py`, momentul ofertei decisive | `auction.latency_percentile`, `latency_min_samples`; o singură funcție |
| Ponderea 0,3 a ultimului interval în estimarea duratei unui tick | `runtime/bot.py` | `playing.tick_interval_smoothing` |
| 150 ms de așteptare a listei de furnizori înaintea deciziei | `runtime/bot.py` | `playing.supplier_wait_ms` |
| 0,25 s între două verificări ale cronometrelor când nu se întâmplă nimic | `runtime/bot.py` | `lifecycle.housekeeping_s` |
| 60 s pentru refacerea bugetului propriu de reconectări | `api/sse.py` | `stream.recovery_s` |
| „Cel puțin jumătate din ce livrează s-ar arunca” | `strategy/baseline.py` | `trim_waste_share` |
| Toleranța de 3% sau 2 unități la citirea prețului rivalilor | `strategy/adaptive.py` | `rival_reading_tolerance`, `rival_reading_units` |
| 800 de observații păstrate pentru curba cererii, ca valoare implicită a unei clase | `strategy/estimator.py` | `demand_memory`; clasa nu mai are valoare implicită |
| Cifra 2 din regulile contractelor, scrisă direct în șapte locuri | `strategy/baseline.py`, `strategy/adaptive.py` | `FIRST_DELIVERY_AFTER_TICKS` și `SHORTEST_DELIVERING_DURATION` în `rules/formulas.py`, cu trimitere la regulă; rularea contractelor are propriile constante derivate din ele |
| `100_000` (limita de validare a `playingTicks`) scris de două ori | `rules/formulas.py`, `api/contract.py` | O singură constantă, `MAX_PLAYING_TICKS` |
| Etichetele rutelor (`"POST /auction/bid"`) scrise și unde se măsoară latența, și unde se citește | `api/client.py`, `runtime/bot.py`, `runtime/health.py` | `ROUTE_BID`, `ROUTE_STATE` în `api/contract.py`: o greșeală de tipar nu mai poate opri în tăcere folosirea latenței măsurate |
| Factori și toleranțe numerice fără nume (`1.01`, `1.25`, `1.02`, `50.0`, `1e-9`, `64`) | `strategy/estimator.py`, `strategy/forecast.py`, `strategy/adaptive.py`, `rules/formulas.py` | Constante cu nume și cu explicația de ce nu depind de mediu (sunt rapoarte sau limite de calcul) |

Două adăugiri făcute cu aceeași ocazie, fără legătură cu numerele: botul pornește și pe un sistem fără handlere de semnal în bucla de evenimente (Windows), iar modulul de măsurare a resurselor nu presupune existența modulului `resource`. Niciuna nu a fost încercată pe Windows.

## 4. Ce rămâne scris în cod, și de ce

- **Contractul API** (`api/contract.py`): căi, nume de headere, nume de faze și de evenimente, coduri de respingere, limitele de validare ale cererilor. Sunt fapte publicate ale API-ului, nu parametri ai jocului. Dacă organizatorii schimbă contractul, se schimbă un singur fișier; testul „golden” și testele de integrare semnalează nepotrivirea.
- **Constante care decurg din reguli**: un contract semnat la tick-ul T livrează de la T + 2 și de cel mult D − 1 ori; rambursarea se calculează în procente întregi; `Math.round` din Java rotunjește jumătățile în sus. Sunt reguli confirmate ([GAME_RULES.md](GAME_RULES.md)), implementate o singură dată în `rules/`.
- **Limite de calcul**: câte prețuri se încearcă exhaustiv, cât de lată e fereastra de căutare, câte treceri face estimatorul. Țin de timpul de decizie, nu de joc; căutarea pe fereastră este verificată față de cea exhaustivă pe cazuri aleatoare.
- **Justificări individuale**: cele 30 din tabel sunt listate, cu motiv, de comanda de mai sus.

## 5. Parametri în unități absolute

Aproape toți parametrii strategiei sunt rapoarte (cote din numerar, fracții din cerere, multipli de preț). Cei exprimați în credite, unități sau tick-uri nu se scalează singuri, deci au fost verificați separat:

| Parametru | Unitate | De ce e absolut | Verificare |
|---|---|---|---|
| `demand_min_spread = 2.0` | credite | Prețurile sunt întregi: sub câteva trepte de preț, panta măsurată e zgomot de rotunjire | E22: cu marfă de 10 ori mai scumpă, o valoare de 10 ori mai mare nu ajută (−1,29 ± 2,04 bugete, mai slabă în 14 din 30 de jocuri). Cu marfă de 4 ori mai ieftină, o valoare de 4 ori mai mică aduce +0,01 ± 0,01 bugete (sub 1% din scor) și o treime de loc. Nu a fost schimbată: efectul e mic și ar cere recalibrare pe scenariile obișnuite |
| `min_order_qty = 3` | unități pe tick | Fiecare contract consumă din limita de 5.000 pe joc | E22: într-o piață de 20 de ori mai mică, valoarea 1 nu schimbă rezultatul (+0,01 ± 0,01 bugete, rang 0,0 ± 0,3) |
| `queue_premium = 1` | credite | Cel mai mic pas peste prețul de listă; ordinea în coadă depinde de cine oferă mai mult, nu cu cât | Din reguli |
| `rival_reading_units = 2.0` | unități | Marjă pentru rotunjirea pe zone | Din reguli |
| `assumed_ticks = 150` | tick-uri | Lungimea jocului nu este publicată înainte de sfârșitul primei runde (O1). Până e aflată, intră în valoarea ratingului și în plafonul de valoare al licitației | Nu poate fi descoperită mai devreme. După runda 1 se poate seta `SPICEBOT_OVERRIDES__PLAYING_TICKS`, dacă organizatorii confirmă că rămâne aceeași |
| `[rate_limit]` | cereri pe secundă | Bugete proprii, mult sub cele documentate ale serverului (1.000 și 100 pe secundă) | Scad singure după un `429` și revin treptat; limitele reale nu sunt expuse de API (O13) |
| `[auction]`, `[playing]`, `[lifecycle]`, `[stream]`, `[http]` | ms, s | Timpi ai buclei și ai rețelei | Latența și durata tick-ului se măsoară la rulare; valorile „assumed” se folosesc doar până la prima măsurătoare |

O dependență de scară rămasă, cunoscută și nerezolvată: într-o piață în care un magazin vinde câteva unități pe tick, rotunjirea în sus a comenzilor (marja de aprovizionare de 5% devine o unitate întreagă) face ca aproximativ 8% din marfă să se piardă la raft, față de sub 1% la cei mai buni adversari (E22). Apare doar în piețe de zeci de ori mai mici decât cea a organizatorilor.

## 6. Ce face botul când o informație lipsește

Brieful cere să nu folosim valori implicite inventate pentru parametri critici. Situația, pe fiecare informație:

| Informație | Dacă lipsește |
|---|---|
| Setările licitației (`auctionSettings`) | Nu licitează |
| Bugetul, magazinele, zonele, furnizorii, prețurile | Vin doar din API; nu există valori de rezervă în cod sau în configurare |
| Limita de durată a contractelor | O află din mesajul de eroare al serverului la o cerere care nu poate fi acceptată (durată peste limita de validare), înainte de a plăti ceva |
| Durata unui tick | `playing.assumed_tick_ms` până la al doilea tick, apoi valoarea măsurată |
| Lungimea jocului | `assumed_ticks` pentru planificare; pentru contracte, limita inferioară dedusă din limita de durată |
| Cererea per client și elasticitatea | Valorile documentate, ca punct de plecare; înlocuite de cele măsurate din vânzările proprii |
| Parametrii de rating, penalizarea de anulare, fracția de durată | Valorile documentate din `[priors]`. **Nu sunt măsurate la rulare** (în intervalul ±40% efectul a fost mic; peste, vezi comutatoarele din [PRODUCTION_CHECKLIST.md](PRODUCTION_CHECKLIST.md)) |
| Ce magazine servește fiecare zonă (lista din `GET /game/state` sau geometria hărții) | Estimează vecinii nevăzuți din ce s-a aflat până atunci (E18); cu lista publicată de server, o folosește din primul răspuns (E28) |
| Soldurile rivalilor în timpul licitației (din clasament) | Dacă lista lipsește, e incompletă sau nu arată corect soldul nostru, nu se folosește: ofertele rămân cele calculate fără ea |
| Numărul de echipe | Vine doar din API: lista de echipe din lobby și clasamentul. După o repornire în mijlocul jocului se recitește clasamentul (E10) |

Valorile din `[priors]` și `[simulation]` sunt cele documentate de organizatori (`GameProperties.java`, `application.yml`), nu observate pe demo; `[overrides]` este gol și se completează doar cu ce anunță organizatorii.

## 7. Simulatorul și adversarii

Numerele din `sim/` descriu condițiile de test și strategiile altor echipe, nu comportamentul botului nostru: intervalele din care se trag hărțile „randomized”, parametrii fiecărui adversar (atribute ale clasei lui). Setările generatorului de hărți al organizatorilor nu sunt copiate: se citesc la rulare din fișierul lor, `game-server/src/main/resources/config/generation.json`. Valorile implicite ale regulilor de licitație din simulator sunt în `[simulation]`, iar familiile de scenarii le variază ([SIMULATION.md](SIMULATION.md)).

## 8. Cum rămâne adevărat

`tests/unit/test_hardcoding_audit.py`, rulat de `make test`:

- orice număr din aria de mai sus trebuie să fie setare, constantă cu nume și comentariu, de un fel recunoscut sau justificat individual; o justificare rămasă fără cod pică și ea;
- testul se verifică pe sine cu un fișier în care e strecurat un număr;
- nicio clasă de setări sau de parametri ai strategiei nu are valori implicite în cod: o cheie lipsă din configurare oprește botul la pornire;
- nicio adresă de server în cod.

Ce nu poate prinde un test: o presupunere care nu e un număr. Dependența găsită în E22 a ieșit din rularea botului în economii la altă scară, iar cele din E24 din jocuri contra unor adversari scriși separat, nu din scanare. De aceea evaluarea pe scenarii și adversari nefolosiți la dezvoltare (B3 în [BENCHMARKS.md](BENCHMARKS.md)) face parte din același audit, și tot de aceea un al treilea set de adversari ar mai putea găsi altele.
