# Spice Arena — SpiceBot contra oricui, pe serverul real sau în simulator

O aplicație web locală care pune botul nostru în meci cu orice combinație de adversari și de setări de joc.

## Pornire

Windows (dublu-click sau din terminal):

```
arena\start_arena.cmd
```

Sau direct, din `spicebot/`:

```bash
uv sync
.venv/Scripts/python.exe -m arena.server        # Windows
.venv/bin/python -m arena.server                # macOS / Linux
```

Se deschide singur browserul la `http://127.0.0.1:8777`; dacă portul e ocupat, alege următorul port liber și îl afișează. Arena ascultă doar pe `127.0.0.1`.

Butonul **📖 Ghid** din bara de sus deschide ghidul interactiv de strategie (`static/ghid.html`, la `/ghid`): regulile jocului, planurile Claude și Gemini cu verdicte, analiza SpiceBot și planul echipei.

Pentru **meciurile reale** e nevoie de serverul organizatorilor, construit o singură dată (Java 25, Maven 3.9+):

```bash
cd ../game-server
mvn -q -DskipTests package
```

Butonul **Pornește** din bara de sus îl lansează (`java -jar … --spring.profiles.active=local`). Dacă pe `127.0.0.1:8080` rulează deja un server, arena îl folosește pe acela.

## Două moduri

| | Turneu rapid | Meci real 1:1 |
|---|---|---|
| Motor | simulatorul SpiceBot (`src/spicebot/rules/engine.py`), validat față de server: 0 diferențe în 40 de tick-uri (E2) | serverul oficial al organizatorilor, același cod ca la concurs |
| Boți | în același proces, prin interfața `Agent` | fiecare bot e **un proces separat**, cu runtime-ul real al `spicebot run` (HTTP + SSE, ceas, reîncercări, limite de trafic) |
| Viteză | sute de jocuri în câteva secunde | cât un meci real (licitație + `playingTicks × tick`) |
| Ce simplifică | latența, limitele de trafic; licitația e tăiată în ferestre de polling | nimic din joc; rețeaua e locală (fără latență reală) |
| Bun pentru | statistică: medii, intervale, serii de 3 runde | verificarea pe lanțul real, comportamentul în timp real |

Ambele moduri primesc aceeași listă de echipe și aceleași setări.

## Campanie paralelă (mai multe meciuri reale deodată)

Un server rulează un singur joc odată, deci campania pornește **mai multe instanțe ale serverului oficial**, pe porturile 8091, 8092, … Fiecare are baza ei de date în memorie, deci lumi separate. Le dă câte un meci dintr-o coadă:

- **Setup-uri de adversari:** fiecare setup devine un meci separat. În fiecare meci joacă echipele SpiceBot / bază din lista „Echipe” plus adversarii setup-ului. Există 8 setup-uri gata făcute (planurile, toți provocatorii, monopoliști, licitatori agresivi, războiul prețurilor, adversarii de evaluare, câmp de concurs de 20, piață aglomerată). Adversarii din „Echipe” se pot salva ca setup nou.
- **Repetări:** fiecare setup se joacă de N ori. Un singur meci e zgomotos, pentru că depinde mult de ordinea magazinelor la licitație.
- **Runde per meci:** serie ca la concurs; clasamentul combinat îl calculează serverul. Arena așteaptă fiecare rundă până la `FINISHED`, oricât de încet ar merge. Renunță la un joc, și îl anulează, doar dacă nu mai avansează deloc. Serverul oficial încetinește de la runda 2 (măsurat: ~800 ms pe tick în loc de 500, chiar cu un singur meci), iar jurnalul fiecărui meci arată tick-ul real.
- **Rezultat:** pentru fiecare variantă SpiceBot, pe toate meciurile și pe fiecare setup: locul 1, top 3, locul mediu, percentila, scorul față de cel mai bun rival, DNQ, termene ratate, acțiuni respinse. Plus cine a terminat peste SpiceBot și de câte ori.

**Resurse (măsurat pe un laptop cu 20 de nuclee și 16 GB):** 5 meciuri a câte 7–8 echipe înseamnă ~2,4 GB pentru serverele Java (limitate la 384 MB heap fiecare) și ~1,6 GB pentru boți, plus un vârf scurt de procesor la pornirea simultană a serverelor. Cu 50 de tick-uri a câte 1 s, cele 5 meciuri au durat 2 min 18 s, fără niciun termen ratat. Cu memorie liberă puțină, coboară numărul de meciuri în paralel; cu câmpuri de 20 de echipe, folosește tick-uri de 1–2 s.

## Laborator: campanie verificată, radiografie, duel, prototipuri

Patru module adăugate peste arenă. Niciunul nu schimbă botul: SpiceBot rulează exact cum îl pornește arena.

| Modul | Ce face | Comandă |
|---|---|---|
| `arena/lab.py` | Campanie de meciuri reale în paralel, după un plan de scenarii; fiecare joc este verificat și radiografiat. | `.venv/bin/python -m arena.lab run --plan arena/plans/competition.json --parallel 6` |
| `arena/xray.py` | Radiografia unui joc: îl reconstituie din jurnalul serverului oficial și îl rejoacă prin motorul nostru de reguli. | folosit de `lab`; `python -m arena.lab report <director> --rexray` reface radiografiile unei campanii jucate |
| `arena/duel.py` | Două variante ale botului pe exact aceleași jocuri simulate (aceeași hartă, aceiași adversari, aceleași numere aleatoare). | `.venv/bin/python -m arena.duel --b '{"kind":"prototype","name":"prize_auction"}' --ticks 300 --games 60` |
| `arena/prototypes.py` | Schimbări candidate ale botului, ținute în afara lui până sunt măsurate și aprobate (`kind: "prototype"` în orice listă de echipe). | — |

### Radiografia

Serverul organizatorilor scrie în jurnal fiecare acțiune acceptată (oferte, adjudecări, contracte, anulări, totalurile fiecărui tick), în ordinea în care au luat lock-ul jocului; cu `--logging.level...PricingService=DEBUG` scrie și fiecare schimbare de preț. Este tot ce intră în joc. `xray.py` citește felia de jurnal a unui joc și o rejoacă prin `spicebot.rules.engine`, de unde rezultă, pentru fiecare magazin al fiecărei echipe și fiecare tick: preț, stoc, livrări, marfă pierdută, clienți, cerere, vânzări, rating; iar pentru fiecare echipă fluxurile de bani.

Nimic nu este estimat, și totul este verificat de două ori față de server: totalurile fiecărui tick și clasamentul final (scor, sold, venit, valoarea stocului și a contractelor, pentru fiecare echipă). Un joc a cărui reconstituire diferă de server cu o singură unitate nu intră în medii.

Din reconstituire se calculează, pentru fiecare echipă:

- **descompunerea scorului**: scor = buget − plătit la licitație + profit din operare, iar profitul din operare = clienți × tick-uri × profit per client și tick. Diferența față de cel mai bun rival se împarte deci exact în trei: licitație, portofoliu, eficiență;
- **pierderi**: față de prețul optim al fiecărui tick, din lipsă de stoc, din costul aprovizionării peste cel mai ieftin furnizor, marfă pierdută la livrare, bani rămași în contracte și în cozi;
- **licitația retrospectivă** (`hindsight_portfolio`): după joc se știe la ce preț s-a închis fiecare rundă, deci cât ar fi costat fiecare magazin. Se caută perechea de magazine, plătibilă din buget, care ar fi adus cei mai mulți clienți, și se pune lângă ce a cumpărat echipa. Este o limită superioară, nu un plan (un rival depășit ar fi cumpărat altceva), dar arată cât de departe a rămas licitația de ce permiteau prețurile acelui joc.

### De ce o campanie separată de cea din `campaign.py`

Campania arenei pornește meciurile și le însumează. Măsurat pe un MacBook cu 12 nuclee (campania `concurs-a`, 6 meciuri deodată, 20 de echipe fiecare):

- de fiecare dată când pornea un meci (20 de procese de bot lansate în aceeași clipă), tick-urile jocurilor aflate în desfășurare pe celelalte servere veneau cu 250–650 ms întârziere, iar cererile care cădeau în acel moment expirau (`uncertain_writes` la boți). Campania arenei nu vede asta și raportează jocul ca normal;
- un bot oprit înainte să-și scrie raportul este numărat cu zero termene ratate;
- fișierul campaniei este scris din mai multe fire deodată; un fir de lucru care moare nu lasă nicio urmă;
- serverele pornesc cu `java` din PATH (pe acest Mac este JDK 24, iar jar-ul cere 25) și cu JIT-ul și colectorul schimbate față de un server obișnuit.

`lab.py` folosește meciul real al arenei neschimbat (`live.py`) și adaugă: alegerea unui Java care poate rula jar-ul; porniri eșalonate, cu boții sub prioritatea serverelor; o fișă de sănătate per joc (toți boții conectați înainte de licitație, raport de la fiecare bot, termene ratate, tick-uri întârziate, oferte ale botului nostru ajunse după termen); verificarea radiografiei. Ce invalidează un joc îl scoate din medii și apare în raport cu motivul; ce doar îl tulbură (câteva tick-uri întârziate, o cerere expirată la un adversar) rămâne ca avertisment.

Rezultatele ajung în `var/arena/lab/<campanie>/`: `report.md`, `summary.json`, câte un fișier per meci în `matches/` (cu radiografia completă și harta jocului) și jurnalele serverelor. În aplicația arenei, butonul **◉ Radiografie** din bara de sus (`/radiografie`) arată raportul oricărei campanii: rezultatele pe scenarii, descompunerea diferenței față de cel mai bun rival, profilul botului lângă cel al rivalilor și jocurile lăsate deoparte.

Planurile de scenarii sunt în `arena/plans/`: `competition.json` (SpiceBot în formatul din exemplul organizatorilor și în variații ale lui), `config60.json` (aceleași scenarii, cu plafoanele de ofertă la 60%) `prototype.json` (prototipul, varianta 60/60 și SpiceBot în același meci) și `enhanced_v2.json` (`enhanced_v2`, `prize_auction` și SpiceBot în același meci, în licitație paralelă și secvențială; E37).

În arenă, un spec `{"kind": "spicebot"}` fără `"strategy"` joacă `adaptive`, oricare ar fi strategia din `config/defaults.toml`; strategia folosită din 5 decembrie se cere cu `{"kind": "spicebot", "strategy": "enhanced_v2"}`. Planurile o spun explicit, iar `ticks500.json` pune cele două strategii față în față la 500 de tick-uri (E38). Prototipul cu același nume din `arena/prototypes.py` este forma în care a fost măsurată întâi și ia aceleași decizii.

### Duelul

Un meci real nu se poate repeta identic (ordinea magazinelor la licitație o alege serverul). Pentru a compara două variante ale botului este nevoie de aceleași jocuri: `duel.py` joacă fiecare joc de două ori în simulator, o dată cu fiecare variantă pe același loc, și raportează diferența per joc. Tick-ul simulatorului este cel verificat de radiografie față de server; licitația lui este un model ([docs/SIMULATION.md](../docs/SIMULATION.md)), deci un rezultat care contează se confirmă apoi în meciuri reale.

## Echipele

- **SpiceBot (variantă)**: botul nostru, cu orice comutator din `[strategy.adaptive]` schimbat (butonul *setări*). Poți pune mai multe variante în același meci, de exemplu SpiceBot implicit contra SpiceBot fără rularea contractelor.
- **SpiceBot enhanced**: aceeași aplicație a botului, cu strategia `enhanced` (`src/spicebot/strategy/enhanced.py`): magazinul (prețuri, contracte, rating) e cel al SpiceBot, licitația este `prize_auction` (adusă din prototip în bot), plus zone sigure și departajarea ofertelor egale, fiecare cu cheia ei în `[strategy.enhanced]`. În specificații: `{"kind": "spicebot", "strategy": "enhanced"}`; rezultatele apar ca la orice variantă SpiceBot. Botul livrat rămâne `adaptive`; un bot pornește cu enhanced doar cu `SPICEBOT_STRATEGY__NAME=enhanced`.
- **SpiceBot enhanced v2**: strategia `enhanced_v2` a lui Fable (`src/spicebot/strategy/enhanced_v2.py`): aceeași licitație `prize_auction`, plus logica ei pentru licitația paralelă pe zone. Butonul *+ SpiceBot enhanced v2*, cheile din `[strategy.enhanced_v2]`; în specificații `{"kind": "spicebot", "strategy": "enhanced_v2"}`.
- **SpiceBot enhanced v3**: `enhanced_v2` plus prima la furnizori care urcă după ce un contract al nostru a pierdut o coadă (`src/spicebot/strategy/enhanced_v3.py`, E41). Butonul *+ SpiceBot enhanced v3*; în specificații `{"kind": "spicebot", "strategy": "enhanced_v3"}`.
- **SpiceBot apex predator**: strategia `apex_predator` (`src/spicebot/strategy/apex_predator.py`, modulele din `src/spicebot/strategy/apex/`, [docs/APEX_PREDATOR.md](../docs/APEX_PREDATOR.md)): `enhanced_v3` cu patru module proprii (licitația secvențială, licitația paralelă, aprovizionarea, prețul), fiecare cu comutatoarele lui în `[strategy.apex_predator]` (prefixele `auction_`, `parallel_`, `supply_`, `pricing_`); cu toate comutatoarele oprite joacă exact ca `enhanced_v3`. Butonul *+ SpiceBot apex predator* și presetarea *Apex predator vs arenă (20)*; în specificații `{"kind": "spicebot", "strategy": "apex_predator"}`; pe un server real, `SPICEBOT_STRATEGY__NAME=apex_predator` sau lista de strategii din `python -m arena.remote`. Măsurători: `python -m arena.apex_bench` (dueluri pereche pe o matrice de terenuri, hărți, licitații și scenarii), `python -m arena.apex_league` (clasamentul întreg al unui teren), `python -m arena.apex_series` (serii de trei runde cu același obiect-agent, ca în concurs), `python -m arena.apex_timing` (timpul fiecărei decizii).
- **Strategia de bază**: varianta de rezervă a botului.
- **Adversari** (71), pe grupe:
  - *Provocatori noi* (`src/spicebot/sim/opponents/challengers.py`, scriși pentru arenă): `gemini-carbon`, `claude_plan`, `gemini_plan` (planurile din ghid, jucate exact ca în text), `shark`, `monopolist`, `price_warrior`, `supply_baron`.
  - *Opus (Claude)* (`src/spicebot/sim/opponents/opus/`, [docs/OPUS_BOTS.md](../docs/OPUS_BOTS.md)): `opus-apex`, `opus-panther`, `opus-geno`, `opus-alpha` (planificatorul), `opus-beta` (bayesianul) și `opus-gamma` (teoreticianul jocurilor), scriși fără strategiile SpiceBot, ca rivali de forța lor. Câmpuri doar de adversari și variante pereche: `python -m arena.opus_lab`.
  - *Planuri OpenAI* (25: 12 din runda 1 și 13 din runda 2, `src/spicebot/sim/opponents/openai_plans.py`): boții propuși de GPT-6.2, GPT-6, `gpt-6-astra` și `gpt-6.1-sol` pentru concurs, jucați cu cifrele lor ([BOT_MODELS.md](../docs/BOT_MODELS.md), secțiunea 2.4b; E40). Presetările *SpiceBot vs OpenAI* și *SpiceBot vs OpenAI runda 2* (20 de echipe), setup-urile de campanie *Planurile OpenAI (12)* și *OpenAI: spărgătorii de plafon*, planul live `plans/openai.json` și turneul din simulator `python -m arena.openai_tournament [--field hostile]`.
  - *Observați* (3: `house_leader`, `human_leader`, `high_pricer`; `src/spicebot/sim/opponents/observed.py`): ce au făcut boții rivali reali pe serverul de antrenament al echipelor (E42, E43).
  - *Adversari de evaluare* (8), scriși separat de strategie.
  - *Adversari de dezvoltare* (22), cu care a fost calibrată strategia.
- **Presetări**: SpiceBot vs planuri, câmp puternic de 20, piață aglomerată, variante SpiceBot, SpiceBot vs enhanced (câmp de 20), SpiceBot vs enhanced vs v2 (câmp de 20), SpiceBot vs Opus (cele trei strategii SpiceBot și cei șase boți Opus, câmp de 20), oglindă.

## Setările jocului

Toate câmpurile din `POST /admin/game/init`: hartă (Default sau generată la numărul de echipe), tick-uri, tipul licitației, magazine per echipă, cash inițial, durata rundei, interval de tick (doar în meciul real), lungime anunțată sau nu.

Sub *Parametri economici ascunși* sunt valorile pe care serverul nu le publică (cerere per client, k, penalizare, scările de rating). Botii **cred** în continuare valorile implicite, ca în concurs. Așa se testează, de exemplu, ce se întâmplă dacă organizatorii schimbă elasticitatea.

## Rezultate

- **Turneu**: rang mediu, loc 1 / top 3 / top 7, DNQ, avere netă / buget (cu interval de 95%), cel mai slab joc, magazine, cât s-a plătit la licitație, risipă, acțiuni respinse. Plus **serii de N jocuri clasate ca la concurs** (întâi fără DNQ, apoi după total). O serie joacă aceeași hartă.
- **Meci real**: clasament live, averea netă pe tick, jurnalul meciului. La finalul fiecărei runde: rezultatul arhivat de server, cu acțiunile respinse și termenele ratate de fiecare bot. Peste runde: clasamentul combinat **calculat de server** (eticheta de competiție).
- **Istoric**: totul se salvează în `spicebot/var/arena/` (`sim/*.json`, `live/<id>/report.json`, plus jurnalele fiecărui bot în `live/<id>/round<N>/<echipă>/`).

## De știut

- Rezultatele sunt contra adversarilor scriși de noi, nu o predicție pentru concurs.
- Un meci real cu 20 de procese pe același laptop încarcă procesorul. Sub 1.000 ms pe tick, boții pot rata ferestre de decizie din cauza laptopului, nu a strategiei.
- Fiecare meci real creează echipe noi pe server; baza de date e în memorie și se golește la repornirea serverului.
- Arena nu modifică strategia sau configurarea botului: variantele se aplică doar proceselor pornite de ea.
