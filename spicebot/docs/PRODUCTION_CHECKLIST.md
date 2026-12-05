# Lista de verificare pentru ziua concursului

Tot ce e bifabil aici a fost exersat pe serverul **local** al organizatorilor. Nimic nu a fost rulat pe serverul de producție; primele minute de acolo sunt și primul test real.

## Cu o zi înainte

- [ ] `git pull` pe branch-ul `spicebot`; `./scripts/setup.sh` rulează fără erori pe laptopul de concurs.
- [ ] `make test` trece. Cu serverul local pornit, trece și `make test-integration`.
- [ ] Un meci local complet cu `experiments/local_match.py` se termină cu `deadlines_missed: 0`, `actions_rejected: 0`, `strategy_fallbacks: 0`.
- [ ] `git fetch upstream`, apoi `git log --oneline spicebot..upstream/main` nu arată commit-uri noi ale organizatorilor. Dacă arată (s-a întâmplat pe 4 decembrie, E28): citite diferențele, `git merge upstream/main`, serverul local repornit, apoi reluate testul „golden” (`tests/unit/test_rules_golden.py`) și testele de integrare pe serverul nou.
- [ ] Laptopul rămâne alimentat și nu intră în repaus (setări de energie). Rețea prin cablu dacă se poate.

## Dimineața, după ce primim URL-ul și cheia

- [ ] În `.env`: `SPICEBOT_PROFILE=production`, `SPICEBOT_URL=<url>`, `SPICEBOT_API_KEY=<cheie>`. Cheia nu se scrie în niciun alt fișier și nu se trimite pe chat.
- [ ] Valorile **anunțate explicit** de organizatori merg în `[overrides]`, de exemplu `SPICEBOT_OVERRIDES__PLAYING_TICKS=…`. Ce nu a fost anunțat rămâne nesetat: botul descoperă sau învață singur (limita de durată a contractelor, intervalul de tick, cererea).
- [ ] `make check-config` afișează configurarea așteptată, cu cheia mascată și `strategy.name = adaptive`.
- [ ] `make smoke` raportează `"ok": true`. De notat din raport: faza, numărul de magazine și de echipe, `stores_per_team_slot`, `zone_stores_published`, latența p95 și incertitudinea ceasului.
- [ ] `zone_stores_published` este `true`: serverul listează magazinele fiecărei zone și botul vede toată harta înainte de licitație. Dacă este `false`, serverul rulează o versiune mai veche: botul merge și așa, dar află zonele unui magazin abia când îi vine rândul la licitație (E18, E28).
- [ ] Dacă `stores_per_team_slot` este sub 1: nu ajung magazine pentru toate locurile. Botul tratează singur situația (nu mai e pretențios și plătește mai mult pentru primul magazin). Dacă numărul de magazine este chiar sub numărul de echipe și vrem siguranță maximă cu prețul profitului, escaladarea suplimentară se pornește cu `SPICEBOT_STRATEGY__ADAPTIVE__FIRST_STORE_COVER=2.0` (E13, E20).

## Înaintea fiecărei runde

- [ ] Un singur proces folosește cheia echipei, pe o singură mașină. Nicio consolă de jucător deschisă cu aceeași cheie și niciun `make smoke` cât timp botul rulează: un al doilea stream îl închide pe al botului (E10). Pe aceeași mașină, a doua pornire este refuzată (cod de ieșire 3); de pe altă mașină apare în log `stream_contested`.
- [ ] `uv run spicebot run` pornit **în LOBBY**, înainte de licitație. În log trebuie să apară `identified`, `world_discovered`, `stream_connected`, `clock_calibrated`.
- [ ] Jurnalul și logul rundei se scriu în `var/` (`var/journal/`, `var/logs/`).

## În timpul rundei

- Nu se intervine. Botul se resincronizează singur după o deconectare.
- De urmărit în log, în ordine: `store_won` (cel puțin unul), `playing_started`, `game_length_inferred`.
- Semnale de problemă și ce înseamnă:

| În log | Înseamnă | De făcut |
|---|---|---|
| `no_store_owned` | am rămas fără magazin (DNQ în această rundă) | nimic în rundă; de analizat jurnalul licitației după |
| `store_won` cu un preț de 90–100% din buget | magazinele sunt mai puține decât echipele și rivalii plătesc aproape tot; botul a ales magazinul în locul unui DNQ | nimic; scorul rundei va fi mic, dar echipa rămâne clasificată |
| `stream_contested` | altcineva folosește cheia noastră | oprit celălalt client |
| `tick_watchdog`, `deciding_without_stream` | stream-ul tace; botul ajustează doar prețurile din ce citește prin polling | verificată rețeaua; comenzile se reiau singure când revine stream-ul |
| `order_uncertain` | o comandă a plecat și răspunsul s-a pierdut; **nu** a fost retrimisă | nimic; următorul eveniment `contracts` arată dacă există |
| `strategy_failed_using_fallback` | strategia `adaptive` a aruncat o excepție; apelul a fost preluat de strategia de bază | dacă se repetă la fiecare tick, vezi „Comutatoare” mai jos, după rundă |
| `order_rejected` repetat | serverul refuză contractele (reguli diferite de cele știute?) | de citit mesajul de eroare; după rundă |

- Dacă procesul moare: se repornește cu aceeași comandă (`uv run spicebot run`). Starea se reface din server, în orice fază. Exersat pe serverul local, în licitație și în joc (E10).
- Dacă repornirea este refuzată cu „another bot is already running”: procesul vechi încă trăiește. Se oprește acela, apoi se repornește:

```bash
pkill -f "spicebot run"
```

  `--no-instance-lock` doar dacă e sigur că nu mai rulează nimic.

## După rundă

- [ ] De salvat scorul și rezultatul din `game_finished` și fișierele din `var/`.
- [ ] De verificat contoarele de la `bot_stopped`: `deadlines_missed`, `actions_rejected`, `uncertain_writes`, `agent_errors`, `strategy_fallbacks`. Toate ar trebui să fie 0 sau aproape. În același eveniment: `api.counts` (cereri pe cod HTTP; un singur `http_400` per joc este normal, e cererea prin care botul află limita de durată), `api.latency` pe rută și `process` (procesor și memorie; local, în jur de 1 s și 50 MB pentru un meci).
- [ ] De notat tick-ul final și limita de durată din `game_length_inferred`: raportul lor spune dacă fracția de durată este cea implicită (0,1). Dacă lungimea rundei a fost aflată și organizatorii confirmă că rămâne aceeași, se setează `SPICEBOT_OVERRIDES__PLAYING_TICKS`. Contează la licitație: până atunci botul evaluează magazinele ca pentru un joc de 150 de tick-uri (`assumed_ticks`), ceea ce îl face prea prudent într-un joc mult mai lung, dacă magazinele aduc puțin față de buget (E22).
- [ ] Orice schimbare de cod sau de configurare între runde trece prin `make test` și `make check-config` înainte de repornire.
- [ ] Botul lăsat pornit așteaptă singur lobby-ul următor (`lifecycle.forever = true`). După o schimbare de cod sau de configurare trebuie repornit.

## Comutatoare, fără editat fișiere

O variabilă de mediu în `.env` sau un `--set` la pornire. O cheie scrisă greșit oprește botul la pornire cu un mesaj de eroare, nu este ignorată.

| Vreau să… | Setare |
|---|---|
| joc cu strategia de bază | `SPICEBOT_STRATEGY__NAME=baseline` |
| revin la strategia dinainte de 5 decembrie (`adaptive`, plafoane 60%). De folosit dacă rundele se dovedesc scurte (în jur de 50 de tick-uri: `enhanced_v2` cheltuiește acolo prea mult la licitație) sau dacă `enhanced_v2` se poartă neașteptat; se poate schimba între runde ([BOT_MODELS.md](BOT_MODELS.md), E38, E39) | `SPICEBOT_STRATEGY__NAME=adaptive` |
| opresc rularea contractelor (de exemplu dacă penalizarea de anulare e mult peste 20%) | `SPICEBOT_STRATEGY__ADAPTIVE__ROLL_CONTRACTS=false` |
| opresc prețul orientat spre rating | `SPICEBOT_STRATEGY__ADAPTIVE__RATING_WEIGHT=0` |
| opresc învățarea cererii | `SPICEBOT_STRATEGY__ADAPTIVE__LEARN_DEMAND=false` |
| botul să nu ofere niciodată tot bugetul pe un magazin (păstrează 2% chiar dacă riscă să rămână fără) | `SPICEBOT_STRATEGY__ADAPTIVE__FIRST_STORE_ALL_IN=false` |
| opresc cu totul protecția primului magazin (revine la plafonul vechi, 70–77% din numerar) | `SPICEBOT_STRATEGY__ADAPTIVE__FIRST_STORE_PROTECTION=false` |
| botul să nu-și limiteze ofertele după soldurile rivalilor din clasament | `SPICEBOT_STRATEGY__ADAPTIVE__CAP_AT_RIVAL_CASH=false` |
| opresc plafonul de valoare de la licitație (de exemplu dacă pierdem magazine pe oferte mici într-un joc despre care știm că e lung) | `SPICEBOT_STRATEGY__ADAPTIVE__VALUE_BID_SHARE=0` |
| revin la plafoanele de ofertă dinainte de 5 decembrie (35% și 25% din numerar; de exemplu dacă rundele se dovedesc de 50 de tick-uri și vrem să păstrăm bani) | `SPICEBOT_STRATEGY__ADAPTIVE__SHARE_FIRST=0.35` și `SPICEBOT_STRATEGY__ADAPTIVE__SHARE_NEXT=0.25` |
| văd mai mult în log | `SPICEBOT_RUNTIME__LOG_LEVEL=DEBUG` |

Efectul oricărei schimbări se poate măsura înainte, în simulator, pe aceleași jocuri:

```bash
uv run spicebot benchmark --family organizers --games 30 --variant "proba:roll_contracts=false"
```

## Ce nu acoperă această listă

- Serverul de producție nu a fost atins. Latența reală, eventualele proxy-uri și limitele de trafic de acolo sunt necunoscute (O13); botul le măsoară și se adaptează, dar asta nu a fost văzut decât local, inclusiv printr-un proxy care adaugă latență și taie conexiuni (E17).
- Dacă regulile serverului de producție diferă de cele din repository (O6), testul „golden” nu ne mai protejează. Primul semn ar fi `order_rejected` sau vânzări diferite de cele prezise; învățarea cererii acoperă doar parametrii de cerere.
- Parametrii de licitație au fost calibrați împotriva adversarilor din simulator, scriși de noi. Evaluarea pe adversari și scenarii nefolosite la calibrare este în [BENCHMARKS.md](BENCHMARKS.md), B3.
- Dacă tick-ul e de 500 ms și rețeaua adaugă 150–250 ms dus-întors, cele mai multe scrieri nu primesc răspuns până la termen (E26). Cu tick-uri de 2 s, aceeași rețea nu pierde nimic. De verificat la `make smoke`: latența p95 față de intervalul de tick.
- Limita după soldurile rivalilor presupune că `GET /leaderboard` întoarce în timpul licitației soldul curent al fiecărei echipe. Dacă lista lipsește, e incompletă sau nu arată corect soldul nostru, botul o ignoră (și licitează ca fără ea); nu am verificat pe serverul de concurs că apare.
- Pe Windows botul nu a fost pornit niciodată (codul nu mai presupune handlere de semnal sau modulul `resource`, dar asta nu e un test).
