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
- **Runde per meci:** serie ca la concurs; clasamentul combinat îl calculează serverul.
- **Rezultat:** pentru fiecare variantă SpiceBot, pe toate meciurile și pe fiecare setup: locul 1, top 3, locul mediu, percentila, scorul față de cel mai bun rival, DNQ, termene ratate, acțiuni respinse. Plus cine a terminat peste SpiceBot și de câte ori.

**Resurse (măsurat pe un laptop cu 20 de nuclee și 16 GB):** 5 meciuri a câte 7–8 echipe înseamnă ~2,4 GB pentru serverele Java (limitate la 384 MB heap fiecare) și ~1,6 GB pentru boți, plus un vârf scurt de procesor la pornirea simultană a serverelor. Cu 50 de tick-uri a câte 1 s, cele 5 meciuri au durat 2 min 18 s, fără niciun termen ratat. Cu memorie liberă puțină, coboară numărul de meciuri în paralel; cu câmpuri de 20 de echipe, folosește tick-uri de 1–2 s.

## Echipele

- **SpiceBot (variantă)**: botul nostru, cu orice comutator din `[strategy.adaptive]` schimbat (butonul *setări*). Poți pune mai multe variante în același meci, de exemplu SpiceBot implicit contra SpiceBot fără rularea contractelor.
- **Strategia de bază**: varianta de rezervă a botului.
- **Adversari** (36), pe grupe:
  - *Provocatori noi* (`src/spicebot/sim/opponents/challengers.py`, scriși pentru arenă): `claude_plan`, `gemini_plan` (planurile din ghid, jucate exact ca în text), `shark`, `monopolist`, `price_warrior`, `supply_baron`.
  - *Adversari de evaluare* (8), scriși separat de strategie.
  - *Adversari de dezvoltare* (22), cu care a fost calibrată strategia.
- **Presetări**: SpiceBot vs planuri, câmp puternic de 20, piață aglomerată, variante SpiceBot, oglindă.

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
