# Arhitectură

Stadiu: Faza 2 încheiată, strategia de bază și botul pentru serverul real implementate. Tabelul din secțiunea 2 arată ce există și ce este doar proiectat. Tot ce e marcat „planificat” nu are încă niciun rând de cod.

## 1. Principii

1. **O singură logică de decizie, două medii.** Strategia primește o observație și întoarce acțiuni. Mediul real (HTTP + SSE) și simulatorul implementează același port, deci același cod de decizie rulează în ambele.
2. **Regulile jocului sunt o bibliotecă pură.** Formulele validate față de server (cerere, alocare, rating, rambursare) stau într-un singur loc, folosit și de simulator, și de prognozele botului.
3. **Nicio valoare a jocului în cod.** Structura regulilor e fixă; parametrii vin din API, din estimări sau din configurare externă. Fiecare parametru își poartă proveniența.
4. **Serverul are întotdeauna dreptate.** Starea locală e o copie refăcută din instantanee; orice scriere e reconciliată.
5. **În dubiu, conservator.** Informație lipsă sau rezultat incert înseamnă nicio acțiune riscantă, nu o presupunere.

## 2. Componente

```
                         ┌──────────────────────────── spicebot ────────────────────────────┐
  config/*.toml ──▶ config ──▶ Settings ──┬──▶ api.client  ──HTTP──▶ ┐
  .env / SPICEBOT_*                       ├──▶ api.sse     ◀──SSE─── ┤  server de joc
                                          │        │                 ┘
                                          │        ▼
                                          │   stare + estimatori ──▶ strategie ──▶ executor ──▶ api.client
                                          │        ▲                    ▲
                                          │        │                    │ (aceeași interfață)
                                          └──▶ simulator ───────────────┘
                         └───────────────────────────────────────────────────────────────────┘
```

| Modul | Rol | Stadiu |
|---|---|---|
| `config.py` | Configurare stratificată și validată; profiluri de mediu; secrete doar din mediu | Implementat, testat |
| `logging_setup.py` | Jurnalizare structurată (JSON sau text), mascarea secretelor, jurnal JSONL | Implementat, testat |
| `api/contract.py` | Constantele contractului HTTP (căi, headere, coduri, limite de validare) | Implementat |
| `api/errors.py` | Taxonomia erorilor: ce se știe despre rezultat și dacă se poate repeta | Implementat, testat |
| `api/models.py` | Vederi tipizate ale răspunsurilor și evenimentelor; parsare tolerantă | Implementat, testat pe răspunsuri reale |
| `api/client.py` | Client REST: limitare, reîncercări, întrerupător, termene, deduplicare, statistici | Implementat, testat (unitar și pe serverul real) |
| `api/sse.py` | Parser SSE și flux care se reconectează în limita unui buget propriu | Implementat, testat (unitar și pe serverul real) |
| `util/ratelimit.py` | Găleată cu jetoane adaptivă; cooldown | Implementat, testat (și property-based) |
| `util/resilience.py` | Backoff cu jitter, întrerupător de circuit, percentile de latență | Implementat, testat |
| `util/clocksync.py` | Estimarea decalajului dintre ceasul local și cel al serverului | Implementat, testat (și property-based) |
| `util/timeutil.py` | Sursă de timp injectabilă (ceas real și ceas fals pentru teste) | Implementat |
| `util/procinfo.py` | Timp de procesor și vârf de memorie ale procesului, raportate la oprirea botului și în rezultatele turneelor | Implementat |
| `runtime/health.py`, `cli.py` | Verificare înainte de rundă (`smoke`), validarea configurării (`check-config`) | Implementat, rulat pe serverul local |
| `rules/formulas.py`, `rules/engine.py` | Regulile jocului: cerere, alocare, rating, contracte, rambursări, scor, tick-ul complet | Implementat; test „golden” pe un joc înregistrat de pe server |
| `core/model.py` | Portul comun: `Observation`, acțiuni, protocolul `Agent` | Implementat |
| `strategy/forecast.py` | Prognoza exactă a cererii și prețul optim pe un tick | Implementat, testat față de motor |
| `strategy/baseline.py` | Strategia de bază (licitație, preț, aprovizionare), configurată integral din `[strategy.baseline]`. Înghețată: este reperul și varianta de rezervă | Implementat, testat (inclusiv legalitate pe hărți aleatoare) |
| `strategy/adaptive.py` | Strategia folosită: cea de bază plus adăugiri comutabile din `[strategy.adaptive]` (învățarea cererii, protecția primului magazin, rularea contractelor, preț pentru rating cu gardă de stoc, licitație cu mai multe runde deschise, plafon de valoare și limită după soldul rivalilor la licitație, lungimea contractelor după numerar și marjă) | Implementat, testat, măsurat în turnee, jucat pe serverul local |
| `strategy/estimator.py` | Învață din vânzările proprii cererea per client și prețul de rezervare | Implementat, testat |
| `strategy/fallback.py` | Dacă strategia aleasă aruncă o excepție, apelul respectiv primește răspunsul strategiei de bază | Implementat, testat |
| `runtime/state.py` | Oglinda stării, reconstruită din răspunsuri și evenimente; credințe despre parametri. Ce magazine servește fiecare zonă vine din `GET /game/state` (`zones[].storeIds`, E28); pe un server care nu publică listele, din geometria hărții, din evenimentele de licitație și din statisticile pe zone | Implementat, testat |
| `runtime/bot.py` | Bucla principală pe faze, momentul ofertei, executor, resincronizare, oprire controlată, decizii fără stream | Implementat; teste unitare pe un server simulat, test de integrare și meciuri pe serverul real (inclusiv repornire și rețea degradată) |
| `runtime/instance_lock.py` | Un singur bot per server și cheie pe aceeași mașină | Implementat, testat |
| `sim/adapter.py` | Observația construită din motorul de reguli, aplicarea acțiunilor | Implementat |
| `sim/mapgen.py`, `sim/auction.py`, `sim/game.py` | Hărți, licitație pe ceas virtual, joc complet | Implementat, testat ([SIMULATION.md](SIMULATION.md)) |
| `sim/scenarios.py`, `sim/tournament.py` | Familii de scenarii (de dezvoltare în `config/scenarios.toml`, de evaluare în `config/holdout.toml`), turnee pereche în paralel, metrici | Implementat, testat |
| `sim/opponents/` | 22 de adversari de dezvoltare în trei grupe; o a patra grupă, `holdout`, scrisă separat, fără acces la strategia noastră, și folosită doar la evaluarea finală | Implementat, testat |
| `tools/local_organizer.py` | Rolul organizatorului pe serverul local (echipe, hărți, jocuri); nefolosit de bot | Implementat |
| `tools/literal_audit.py` | Auditul numerelor scrise în codul botului ([HARDCODING_AUDIT.md](HARDCODING_AUDIT.md)); nefolosit de bot | Implementat; rulat de teste |
| Estimarea parametrilor de rating și a penalizării de anulare | Acum sunt doar crezuți (valorile implicite) | Neimplementat |
| Memorie între runde | Lungimea jocului și parametrii aflați într-o rundă, folosiți ca punct de plecare în următoarea | Neimplementat |

## 3. Configurare

Straturi, de la cel mai slab la cel mai puternic: `config/defaults.toml` → `config/profiles/<profil>.toml` → mediu (`.env`, variabile `SPICEBOT_*`) → opțiuni din linia de comandă (`--set secțiune.cheie=valoare`).

- Codul nu conține nicio valoare reglabilă; toate implicitele sunt în `defaults.toml`. O cheie lipsă de acolo este eroare la pornire. Afirmația este verificată de un test care scanează toate numerele din codul botului ([HARDCODING_AUDIT.md](HARDCODING_AUDIT.md)).
- Profiluri: `development` (server local), `simulation` (fără rețea), `demo`, `production`. Schimbarea mediului înseamnă alegerea profilului și setarea `SPICEBOT_URL` și `SPICEBOT_API_KEY`.
- Cheia API este acceptată doar din mediu. Prezența ei într-un fișier de configurare oprește pornirea. Nu apare în `repr`, în `check-config` sau în loguri.
- Secțiunile și cheile necunoscute sunt erori, ca o greșeală de tastare să nu cadă în tăcere pe o valoare implicită.
- Parametrii de joc pe care API-ul nu îi expune au două locuri distincte: `[overrides]` (valori anunțate de organizatori, de încredere, goale implicit) și `[priors]` (valorile implicite documentate ale serverului, folosite ca punct de plecare și verificate față de observații).
- Secțiunea `[strategy]` este liberă și va fi validată de strategia care o consumă.

## 4. Comunicarea cu serverul

### Reîncercări după tipul cererii

| Tip | Exemple | Eroare de conectare | Fără răspuns / 5xx | 429 |
|---|---|---|---|---|
| Citire | `GET` | reîncercare | reîncercare | reîncercare după `Retry-After` |
| Scriere idempotentă | `PUT` preț, `DELETE` contract | reîncercare | reîncercare | reîncercare |
| Scriere nesigură | `POST /contracts` | reîncercare (sigur neexecutată) | **`UncertainOutcome`, fără reîncercare** | reîncercare (refuz explicit), cu excepția `CONTRACT_LIMIT` |
| Ofertă | `POST /auction/bid` | o singură încercare | o singură încercare | întoarce așteptarea exactă (`retryAfterMs`) |

Răspunsurile 4xx nu se reîncearcă niciodată. La `UncertainOutcome`, apelantul verifică soldul și următorul eveniment `contracts` înainte de orice altă decizie.

### Protecții

- **Limitare proprie:** două bugete (40 de cereri și 30 de scrieri pe secundă, față de 1.000 și 100 documentate de server). La un 429 bugetul vizat se oprește pe durata indicată, rata se înjumătățește și revine treptat. Bugetul de scrieri a fost 10 pe secundă până când rularea contractelor, cu tick-uri de 500 ms, l-a depășit (E15).
- **Întrerupător de circuit:** după un număr de eșecuri de infrastructură consecutive, apelurile eșuează imediat pentru câteva secunde, apoi se permite o singură cerere de probă. Respingerile de joc (4xx) nu contează ca eșecuri.
- **Termene:** fiecare apel poate primi un termen. Timeout-urile se scurtează la timpul rămas; un apel care nu mai are timp nu este trimis; o reîncercare care ar depăși termenul nu se face.
- **Deduplicare:** citirile identice simultane împart o singură cerere.
- **Cooldown de ofertare:** clientul ține evidența cooldown-ului pornit de fiecare încercare admisă de server.
- **Conexiuni:** conexiunile din pool sunt retrase după 20 s, sub pragul la care serverul le închide.

### Fluxul de evenimente

`EventStream` produce evenimente și semnale `CONNECTED` / `DISCONNECTED`. După fiecare `CONNECTED` consumatorul trebuie să se resincronizeze, pentru că evenimentele pierdute nu se retrimit. Reconectarea folosește un buget propriu (jumătate din cel al serverului), backoff cu jitter și o pauză fixă când serverul refuză deschiderea. O cheie respinsă (401/403) oprește fluxul definitiv, ca să nu consume bugetul de autentificări eșuate comun pe IP.

## 5. Concurență

Un singur fir cu `asyncio`. Fluxul SSE este o sarcină care alimentează bucla principală; apelurile REST pornesc în paralel, în limita pool-ului de conexiuni. Logica de decizie este sincronă și pură (fără I/O), deci nu are nevoie de lock-uri și poate fi rulată identic în simulator.

## 6. Portul comun pentru serverul real și simulator

```
Agent.auction_bid(obs, rundă, final)  ->  suma de oferit acum, sau nimic
Agent.actions(obs)                    ->  listă de acțiuni: preț, contract nou, anulare
```

- `obs` conține exact ce poate afla un jucător: date publice (clasament, ratinguri, proprietari, furnizori, prețurile la care s-au închis rundele) și date proprii (sold, stoc, contracte, prețuri). Câmpurile necunoscute sunt `None`, nu valori presupuse.
- Momentul ofertei nu este decis de strategie. `auction_bid` este apelat cu `final=False` la deschiderea rundei și la fiecare schimbare, și o singură dată cu `final=True` în ultimele momente. Botul real calculează acel moment din decalajul de ceas și din latența măsurată; simulatorul îl reprezintă ca ultima felie de polling a rundei. O ofertă timpurie este reținută de botul real dacă cooldown-ul ei s-ar suprapune cu oferta decisivă.
- Agenții sunt puri: fără rețea, fără ceas. Același obiect rulează în `runtime/bot.py` și, prin `sim/adapter.py`, în motorul de reguli.

Execuția unei decizii: comenzile sunt verificate pe rând față de sold (cele care nu mai încap sunt sărite), apoi anulările, prețurile și contractele pleacă **simultan**, astfel încât toată decizia costă un singur drum dus-întors (E15). Acțiunile unei decizii nu depind una de rezultatul alteia: strategia își dimensionează comenzile din numerarul existent, nu din rambursările anulărilor pe care le cere.

Degradare controlată:

| Situație | Ce face botul |
|---|---|
| Lista contractelor vii e veche (evenimente pierdute) | trimite doar prețuri; comenzile și anulările sunt reținute |
| Stream-ul tace în timpul jocului | citește starea și stocul per magazin prin polling și ajustează doar prețurile (`deciding_without_stream`) |
| Strategia aleasă aruncă o excepție | apelul primește răspunsul strategiei de bază; eroarea este jurnalizată și numărată (`strategy_fallbacks`) |
| Și strategia de bază eșuează | tick-ul rămâne fără acțiuni: prețurile persistă, contractele continuă să livreze |
| Procesul moare | repornit cu aceeași comandă, reface starea din server în orice fază (E10) |

## 7. Testare

| Nivel | Ce acoperă acum | Cum se rulează |
|---|---|---|
| Unitar | configurare, jurnalizare, limitare, backoff, întrerupător, ceas, parsare, client, flux, reguli, ambele strategii, estimatorul, oglinda stării, ciclul de viață al botului pe un server simulat, simulatorul, turneele, adversarii (de dezvoltare și de evaluare), auditul numerelor din cod | `make test` (1.193 de teste la 4 decembrie, fără rețea, circa 45 s) |
| Property-based | găleata cu jetoane, backoff, intervalul de ceas, alocarea stocului, rambursări, conservarea banilor și a capacității, legalitatea acțiunilor ambelor strategii pe hărți aleatoare (și cu credințe greșite), căutarea prețului în fereastră față de căutarea exhaustivă | incluse în `make test` |
| Integrare | clientul pe un joc complet (lobby, licitație, contracte, anulare, final) și botul întreg jucând nesupravegheat | `make test-integration` (2 teste, necesită serverul local) |
| Regresie pe date reale | parsarea răspunsurilor capturate de la server, inclusiv una de după modificarea organizatorilor din 4 decembrie; reluarea unui joc de 40 de tick-uri înregistrat de pe server prin motorul nostru | incluse în `make test` |
| Experimente pe serverul local | meci complet, repornire în licitație și în joc, rețea cu latență și conexiuni tăiate | `experiments/local_match.py` (E8, E10, E14, E17) |
| Turnee în simulator | comparații pereche între strategii și variante, pe familii de scenarii | `make benchmark`, `spicebot benchmark ...` ([SIMULATION.md](SIMULATION.md)) |

Testele de integrare joacă și rolul organizatorului prin `spicebot/tools/local_organizer.py` (creează echipe, hărți și jocuri). Botul nu folosește niciodată endpoint-uri de administrare.

## 8. Structura directoarelor

```
spicebot/
  config/            defaults.toml, profiles/*.toml, scenarios.toml
  docs/              documentația echipei
  experiments/       scripturi și rezultate ale experimentelor
  scripts/           setup.sh
  src/spicebot/      api/, core/, rules/, strategy/, runtime/, sim/, tools/, util/, config.py, logging_setup.py, cli.py
  tests/             unit/, integration/, fixtures/
  Makefile, pyproject.toml, uv.lock, .env.example
```

## 9. Decizii și alternative

| Decizie | Motiv | Alternativă respinsă |
|---|---|---|
| Python 3.12 + `uv` cu fișier de blocare | Echipa modifică rapid între runde; mediu reproductibil dintr-o comandă | Go (botul de referință): mai rapid, dar inutil la sub 20 de cereri pe secundă |
| `httpx` ca singură dependență de rulare | Timeout-uri pe faze, pool, streaming, transport simulabil în teste | Doar biblioteca standard: fără dependențe, dar mai mult cod propriu de rețea de întreținut |
| `asyncio`, un singur fir | Termene și anulări curate, fără lock-uri | Fire de execuție cu `http.client` |
| `dataclasses` + validare proprie | Fără dependențe; mesaje de eroare exacte | `pydantic` |
| TOML pentru configurare | Parser în biblioteca standard | YAML |
