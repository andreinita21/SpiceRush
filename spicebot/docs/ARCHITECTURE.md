# Arhitectură

Stadiu: Faza 2 încheiată. Tabelul din secțiunea 2 arată ce există și ce este doar proiectat. Tot ce e marcat „planificat” nu are încă niciun rând de cod.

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
| `runtime/health.py`, `cli.py` | Verificare înainte de rundă (`smoke`), validarea configurării (`check-config`) | Implementat, rulat pe serverul local |
| `rules/` | Motorul de reguli: tick, cerere, rating, contracte, scor | Planificat (Faza 3); există portarea de referință validată în `experiments/phase1/engine_ref.py` |
| `sim/` | Simulator complet (licitație cu timp virtual + tick-uri), generator de hărți, 20 de adversari, rulare în lot | Planificat (Faza 3) |
| `state/` | Oglinda stării jocului, descoperirea mediului, estimatori de parametri, modelarea adversarilor | Planificat (Fazele 3–4) |
| `strategy/` | Licitație, preț, aprovizionare, finanțe, risc; baseline și strategie principală | Planificat (Faza 4) |
| `exec/` | Executor de acțiuni: validare, ordine, termene, reconcilierea scrierilor incerte | Planificat (Faza 4) |
| `runtime/bot.py` | Bucla principală pe faze, resincronizare, oprire controlată | Planificat (Faza 4) |

## 3. Configurare

Straturi, de la cel mai slab la cel mai puternic: `config/defaults.toml` → `config/profiles/<profil>.toml` → mediu (`.env`, variabile `SPICEBOT_*`) → opțiuni din linia de comandă (`--set secțiune.cheie=valoare`).

- Codul nu conține nicio valoare reglabilă; toate implicitele sunt în `defaults.toml`. O cheie lipsă de acolo este eroare la pornire.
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

- **Limitare proprie:** două bugete (cereri, scrieri), mult sub cele ale serverului. La un 429 bugetul vizat se oprește pe durata indicată, rata se înjumătățește și revine treptat.
- **Întrerupător de circuit:** după un număr de eșecuri de infrastructură consecutive, apelurile eșuează imediat pentru câteva secunde, apoi se permite o singură cerere de probă. Respingerile de joc (4xx) nu contează ca eșecuri.
- **Termene:** fiecare apel poate primi un termen. Timeout-urile se scurtează la timpul rămas; un apel care nu mai are timp nu este trimis; o reîncercare care ar depăși termenul nu se face.
- **Deduplicare:** citirile identice simultane împart o singură cerere.
- **Cooldown de ofertare:** clientul ține evidența cooldown-ului pornit de fiecare încercare admisă de server.
- **Conexiuni:** conexiunile din pool sunt retrase după 20 s, sub pragul la care serverul le închide.

### Fluxul de evenimente

`EventStream` produce evenimente și semnale `CONNECTED` / `DISCONNECTED`. După fiecare `CONNECTED` consumatorul trebuie să se resincronizeze, pentru că evenimentele pierdute nu se retrimit. Reconectarea folosește un buget propriu (jumătate din cel al serverului), backoff cu jitter și o pauză fixă când serverul refuză deschiderea. O cheie respinsă (401/403) oprește fluxul definitiv, ca să nu consume bugetul de autentificări eșuate comun pe IP.

## 5. Concurență

Un singur fir cu `asyncio`. Fluxul SSE este o sarcină care alimentează bucla principală; apelurile REST pornesc în paralel, în limita pool-ului de conexiuni. Logica de decizie este sincronă și pură (fără I/O), deci nu are nevoie de lock-uri și poate fi rulată identic în simulator.

## 6. Portul comun pentru serverul real și simulator (planificat, Faza 3)

```
Agent.on_game_start(info)            informații descoperite în LOBBY
Agent.auction_plan(view)       ->    pentru fiecare rundă deschisă: prețul maxim acceptat și stilul (devreme / în ultima fereastră)
Agent.playing_actions(obs)     ->    listă de acțiuni: preț, contract nou, anulare
Agent.on_game_end(final)
```

- `obs` conține exact ce poate afla un jucător: date publice (clasament, ratinguri, proprietari, furnizori) și date proprii (sold, stoc, contracte, prețuri). Adversarii simulați primesc aceleași restricții.
- Momentul exact al ofertei nu este decis de strategie. Strategia spune cât și în ce stil; mediul real îl transformă în cereri temporizate, iar simulatorul în comportament pe un ceas virtual cu pasul intervalului de polling.

## 7. Testare

| Nivel | Ce acoperă acum | Cum se rulează |
|---|---|---|
| Unitar | configurare, jurnalizare, limitare, backoff, întrerupător, ceas, parsare, client, flux | `make test` (124 de teste, fără rețea) |
| Property-based | invarianți ai găleții cu jetoane, limitele backoff-ului, intervalul de ceas conține decalajul real | incluse în `make test` |
| Integrare | joc complet pe serverul organizatorilor: lobby, licitație, contracte, anulare, final | `make test-integration` (necesită serverul local) |
| Regresie pe date reale | parsarea răspunsurilor capturate de la server (`tests/fixtures/`) | incluse în `make test` |

Testele de integrare joacă și rolul organizatorului prin `tests/integration/harness.py` (creează echipe, hărți și jocuri). Botul nu folosește niciodată endpoint-uri de administrare.

## 8. Structura directoarelor

```
spicebot/
  config/            defaults.toml, profiles/*.toml
  docs/              documentația echipei
  experiments/       scripturi și rezultate ale experimentelor
  scripts/           setup.sh
  src/spicebot/      codul botului (api/, util/, runtime/, config.py, logging_setup.py, cli.py)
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
