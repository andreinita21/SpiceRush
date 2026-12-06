# Catalogul modelelor de boți

**Statut:** 5 decembrie 2026, seara. **Strategia folosită este `enhanced_v2`** (`strategy.name` în `config/defaults.toml`), aleasă după ce organizatorii au anunțat meciuri de circa 500 de tick-uri (E38, E39). Până atunci a fost `adaptive` cu plafoane de ofertă de 60% (`ae27444`), la care se revine cu `SPICEBOT_STRATEGY__NAME=adaptive`. `enhanced` v1 există doar pe mașina lui Răzvan.

Catalogul spune, pentru fiecare model, în ce se specializează, unde câștigă și unde pierde. Are două părți: modelele noastre (ce putem porni la concurs) și modelele rivale din arenă (împotriva cărora am măsurat). Cifrele „live" vin din cele 85 de meciuri verificate pe serverul oficial din `var/arena/lab/` (E29–E35), iar cele pentru `enhanced_v2` din alte 30 (E37): doar jocurile cu `ok = true` și radiografie `verified = true`. Fiecare cifră are lângă ea numărul de jocuri pe care se sprijină.

Formatele folosite în tabele:

| Prescurtare | Format |
|---|---|
| **secvențial** | licitație `SEQUENTIAL`, hartă generată de 60 de magazine și 18 zone, 20 de echipe, 300 sau 1.800 de tick-uri |
| **Default-20** | licitație `SEQUENTIAL`, harta Default (24 de magazine, 8 zone), 20 de echipe, 300 de tick-uri |
| **paralel** | licitație `ZONE_PARALLEL`, hartă generată de 60 de magazine, 20 de echipe, 300 de tick-uri |
| **8 echipe / 50** | licitație `SEQUENTIAL`, harta Default, 8 echipe, 50 de tick-uri |

## 1. Modelele noastre

Locul mediu live (mai mic = mai bine), cu numărul de jocuri în paranteză:

| Model | secvențial | Default-20 | paralel | 8 echipe / 50 |
|---|---|---|---|---|
| `adaptive` cu plafoane 35/25 (până la `ae27444`) | 8,2 (29) | 10,7 (7) | 9,9 (7) | 3,8 (10) |
| `adaptive` cu plafoane 60/60 (livrat până pe 5 decembrie) | 4,8 (28) | 5,0 (7) | **12,0 (7)** | 4,0 (10) |
| prototipul `prize_auction` (licitația din `enhanced` v1) | 3,5 (10) | 12,7 (3) | 18,3 (3) | 4,2 (4) |
| `enhanced_v2`, în campaniile E37 (alături de v1 și de `adaptive` în același meci) | 3,6 (10) | – | **4,0 (20)** | – |
| în aceleași 30 de meciuri: `prize_auction` (v1) / `adaptive` 60/60 | 3,0 / 4,5 (10) | – | 9,2 / 9,7 (20) | – |
| **la 500 de tick-uri** (E38), singur în meci: `enhanced_v2` | 4,3 (6) | 3,0 (2) secvențial; 3,5 (2) paralel | **4,2 (6)** | – |
| **la 500 de tick-uri** (E38), singur în meci: `adaptive` 60/60 | 4,0 (6) | 4,0 (2) secvențial; 10,0 (2) paralel | 9,2 (6) | – |

Cifrele prototipului vin din `concurs-b` (E33), unde trei boți ai noștri au jucat în același meci și unde prototipul a fost schimbat în timpul campaniei: 16 jocuri cu versiunea 2 și ultimele 4 cu versiunea 3. Nu spun ce ar face versiunea 3 singură.

### 1.1 `baseline`: varianta de rezervă

- **Specializare:** să nu greșească. Este strategia înghețată din Faza 4, păstrată ca reper și ca plasă de siguranță: `FallbackAgent` îi dă controlul când strategia aleasă aruncă o eroare.
- **Licitație:** ofertă doar la ultimul apel, cu un pas peste oferta vizibilă. Plafon de 35% din cash-ul disponibil pentru primul magazin și 25% pentru următoarele, înmulțit cu calitatea magazinului; sare peste magazinele sub 60% din cel mai bun (`min_quality = 0.6`). Fără magazin în ultimele 3 runde, licitează ca să câștige.
- **Magazin:** preț din curba de cerere crezută, aprovizionare cu 5% peste vânzările așteptate, contracte de cel puțin 3 tick-uri, fără reînnoire prin anulare și fără preț orientat spre rating.
- **Avantaje:** simplă, previzibilă, fără stare care se poate strica.
- **Dezavantaje:** plafoanele mici pierd magazinele mari, iar magazinul lasă bani pe masă față de `adaptive` (fără rulare a contractelor, fără investiție în rating).
- **Măsurat live:** nu a jucat singură în campaniile din 5 decembrie. Reperul ei sunt tabelele B1–B5 din [BENCHMARKS.md](BENCHMARKS.md).

### 1.2 `adaptive`: botul livrat până pe 5 decembrie (acum varianta la care se poate reveni)

- **Specializare:** magazin foarte bine operat și licitație prudentă, fără DNQ.
- **Licitație:**
  - ofertă doar la ultimul apel; ținta este un pas peste oferta vizibilă sau de 1,2 ori prețurile la care rivalii au câștigat recent în ultimul moment (`snipe_markup`), plafonată;
  - plafon de 60% din cash-ul disponibil, atât pentru primul magazin, cât și pentru al doilea (din ce a rămas), înmulțit cu calitatea; doar magazine la cel puțin 85% din cel mai bun încă disponibil (`min_quality = 0.85`);
  - niciodată peste ce mai poate plăti cel mai bogat rival cu loc liber (`cap_at_rival_cash`) și, unde magazinele câștigă puțin, niciodată peste 25% din profitul așteptat (`value_bid_share`);
  - protecția primului magazin (`first_store_protection`): când un DNQ devine posibil, plafonul urcă spre tot cash-ul.
- **Magazin:** preț care cântărește și ratingul viitor (`rating_weight = 0.5`), curbă de cerere învățată din vânzările proprii, contracte rulate (înlocuite cu două tick-uri înainte de sfârșit, anulate cu unul înainte); un preț coborât pentru rating nu trece sub cel la care raftul s-ar goli (`rating_within_stock`).
- **Avantaje:**
  - nu pierde clienți: termină jocurile de 1.800 de tick-uri la rating 4,98 și cu 1,11 × clienții de la început (9 jocuri); la 300 de tick-uri, 0,94 × (19 jocuri);
  - niciun joc fără magazin în cele 85 de meciuri (165 de participări ale boților noștri, copiile incluse);
  - în secvențial este înaintea lui `monopolist` în 20 din 28 de jocuri și a lui `shark` în 24 din 28; în top 7 în 79% din ele, pe locul 1 în 21%.
- **Dezavantaje:**
  - **al doilea magazin este slab.** Primul magazin: în medie 49.700 pentru 254 de clienți. Al doilea: 13.700 pentru 178 de clienți (28 de jocuri). Câștigătorii acelorași meciuri: 43.600 pentru 286 și 18.200 pentru 229;
  - **plătește primul magazin la plafon:** în medie cu 13.100 peste a doua ofertă (mediana 11.900); `monopolist` plătește cu 3.900 peste (mediana 1.300). Banii aceia lipsesc apoi la al doilea loc;
  - licitează în doar 2,6 runde pe joc (câștigă 56 din 73 de oferte) și nu a licitat în niciuna dintre cele 22 de runde în care `monopolist` a cumpărat (în medie 245 de clienți la 33.200) cât timp noi aveam un loc liber;
  - **licitația paralelă:** locul 12,0 (7 jocuri), în urma lui `monopolist` în 5 din 7 și a lui `shark` în 6 din 7. În 4 din cele 7 jocuri a rămas doar cu magazine de 87–167 de clienți, plătite cu 14.000–28.000 fiecare; o dată le-a luat pe amândouă în aceeași zonă (`concurs-c-m012`);
  - față de cea mai bună pereche de magazine pe care prețurile de închidere o permiteau, ia 61% din clienți (câștigătorii: 69%).
- **Cu plafoanele vechi, 35/25:** plătea în total 33.100 pentru 352 de clienți (29 de jocuri secvențiale) și lua 50% din cea mai bună pereche. Aceasta este varianta măsurată în E31.

### 1.3 `enhanced` v1 (Răzvan)

**Sursa descrierii:** codul (`src/spicebot/strategy/enhanced.py`, `[strategy.enhanced]`) este pe branch-ul local `spicebot-enhanced` și nu a ajuns pe remote. Ce urmează vine din `docs/VISION.md` de pe `origin/spicebot-vision` și din `PrizeAuction` (`arena/prototypes.py`), despre care VISION spune că ia aceleași decizii până la credit (40 din 40 de jocuri pereche identice).

- **Specializare:** licitația secvențială. Magazinul este cel din `adaptive`, neschimbat.
- **Licitație:**
  - un magazin valorează cât **adaugă** la clienții portofoliului nostru după ce rivalii își umplu locurile libere (model lacom: fiecare loc liber al rivalilor ia magazinul cu cei mai mulți clienți rămas); un client împărțit cu rivali contează 0,8;
  - cu două locuri libere, magazinul primește între 40% și 70% din ce se poate cheltui, după cât de bun este față de partenerul lui cel mai probabil;
  - la ultimul loc, tot ce a rămas în afară de banii de pornire (3% din buget pe magazin); doar 60% cât timp mai vin cel puțin 4 magazine la fel de bune;
  - un magazin clar peste medie care se închide aproape fără oferte este luat cu cel mult 4% din cash;
  - ofertă doar la ultimul apel, plafonată la cash-ul rivalilor;
  - în rundele paralele, pe hărți fără zone publicate și când primul magazin este în pericol, decide logica din `adaptive` cu plafoane 60/60.
- **Avantaje:**
  - repară exact punctul slab al lui `adaptive`: al doilea magazin. Live (10 jocuri secvențiale): primul magazin 45.200 pentru 243 de clienți, al doilea 38.000 pentru 254; în total 497 de clienți la început, față de 433;
  - ia 72% din cea mai bună pereche posibilă (10 jocuri), cel mai mult dintre variantele noastre;
  - locul 3,2 la 300 de tick-uri (6 jocuri) și 4,0 la 1.800 (4 jocuri); înaintea lui `monopolist` în 5 din 6, respectiv 3 din 4;
  - în simulator, față de `adaptive` 60/60 (VISION, secțiunea 10): niciodată mai slab la loc mediu în 8 condiții, fără DNQ; +20% scor pe harta Default cu 20 de echipe și +39% cu cinci copii SpiceBot în teren; +3% până la +6% în terenuri obișnuite, în marja de zgomot.
- **Dezavantaje:**
  - cheltuiește mult: 83.000 din 100.000 live, 73–88% în simulator. În jocuri scurte banii aceia cântăresc: 8 echipe / 50 de tick-uri, locul 4,2 (4 jocuri), fără câștig față de `adaptive`;
  - **în paralel nu aduce nimic:** versiunea 3 deleagă la `adaptive` (rezultate identice în simulator); versiunea 2 a prototipului a fost pe locul 18,3 (3 jocuri);
  - pe harta Default cu 20 de echipe, live: locul 12,7 (3 jocuri, cu versiunea 2, care a plătit o dată 97.000 pentru un singur magazin). Versiunea 3 a reparat cazul, dar **nu a jucat live**;
  - toate cifrele live vin din meciuri cu trei boți ai noștri în teren.

### 1.4 `enhanced` v2

**Unde este:** `src/spicebot/strategy/enhanced_v2.py`, setările în `[strategy.enhanced_v2]` din `config/defaults.toml`. Este strategia implicită a botului din 5 decembrie. În arenă și în `arena.duel` se cere cu `{"kind": "spicebot", "strategy": "enhanced_v2"}`; un spec fără `"strategy"` joacă acolo tot `adaptive`. A fost măsurată întâi ca prototip (`arena/prototypes.py`, `enhanced_v2`); strategia ia aceleași decizii (119 din 120 de jocuri pereche identice, E37).

- **Specializare:** licitația paralelă (`ZONE_PARALLEL`), formatul în care `adaptive` și v1 sunt cele mai slabe. În licitația secvențială este v1, la credit.
- **Licitație, o rundă pe rând:** exact v1 (secțiunea 1.3): valoarea = clienții adăugați portofoliului, bugetul împărțit pe cele două locuri, tot restul pentru ultimul. De aici vine al doilea magazin: live, 235–253 de clienți pentru 41.000–46.000, față de 177 de clienți pentru 13.600 la `adaptive` (10 jocuri).
- **Licitație, runde deschise împreună:** o singură ofertă pe lot, la ultimul apel, pentru magazinul care adaugă cei mai mulți clienți, unde:
  - un vecin de zonă pe care nu a licitat nimeni până la ultimul apel este socotit nevândut; cât de des se vinde totuși se învață în timpul licitației (pornește de la 35%);
  - un rival care conduce mai multe runde decât are locuri libere nu este numărat în toate;
  - magazinele „cam la fel de bune” (85%) sunt același magazin: se ia cel mai ieftin de câștigat;
  - locul se păstrează pentru un lot viitor dacă magazinul nu adaugă cel puțin 90% din cât promite cel mai bun care urmează (al doilea cel mai bun, cât timp ambele locuri sunt libere);
  - plafonul este cel din v1; oferta urcă de la „cât au costat magazinele în licitația aceasta” spre plafon, cu cât magazinul este mai greu de înlocuit;
  - primul magazin în pericol (DNQ posibil) rămâne la logica din `adaptive`;
  - la fel, orice licitație pe o hartă care nu publică dinainte zonele magazinelor (E39).
- **Magazin:** cel din `adaptive`, neschimbat.
- **Avantaje (live, 20 de meciuri paralele, 300 de tick-uri, 20 de echipe):**
  - locul mediu 4,0, în primii 7 în 18 din 20, locul 1 de 5 ori; `adaptive`: 9,7 și 8 din 20; v1: 9,2 și 9 din 20;
  - înaintea lui `adaptive` în 16 din 20, a lui v1 în 17, a lui `monopolist` în 17 și a lui `shark` în 19; scor de 1,31 ori cel al lui `adaptive` din aceleași meciuri;
  - 494 de clienți la început, față de 352 (`adaptive`) și 344 (v1): primul magazin 262 de clienți, al doilea 232; `adaptive`: 191 și 161;
  - niciun joc fără magazin, nicio acțiune respinsă, niciun termen ratat, nicio cădere pe strategia de rezervă în cele 30 de meciuri; toate reconstituite exact;
  - în simulator, față de `adaptive`: locul 2,9 față de 6,9 și +18,5% ± 8,8% scor la 300 de tick-uri (60 de jocuri pereche); la 50 de tick-uri cu 8 echipe, locul 1 în 80 din 80.
- **La 500 de tick-uri, lungimea anunțată de organizatori (E38), singur în meci:** locul mediu 4,0 în 16 meciuri live și în primii 7 în 15; `adaptive`, în alte 16 meciuri contra acelorași rivali: 6,7 și 11. Diferența vine din paralel (4,2 față de 9,2) și de pe harta Default; în secvențial pe harta generată sunt la egalitate (4,3 față de 4,0). În simulator, cu cinci copii SpiceBot în teren, locul 4,3 față de 9,1 în secvențial și 3,1 față de 10,4 în paralel.
- **Controlul pe cele 24 de familii de scenarii (E39, simulator, 720 de jocuri pe variantă):** 0 erori, DNQ ca la `adaptive` (0% și 1%). Contra adversarilor de evaluare: locul 5,5 față de 6,9, mai bun la toate lungimile (la 450 de tick-uri: 3,4 față de 4,5). Contra adversarilor de dezvoltare, care plătesc puțin: 4,9 față de 4,5, mai slab în secvențial pe harta organizatorilor (3,6 față de 1,5) și la egalitate la 600 de tick-uri.
- **Dezavantaje și ce nu știm:**
  - **cheltuiește aproape tot:** 89.700 din 100.000 în paralel (primul magazin 50.200, al doilea 39.500), cu 10.000–13.000 peste a doua ofertă. Într-un joc lung nu contează (la 500 de tick-uri, cei 20.000 în plus sunt circa 1% din scor); într-unul scurt, da, și nu a jucat live la 50 de tick-uri. Pe harta Default cu 20 de echipe a dat de trei ori circa 80.000 pe un singur magazin;
  - **plătește la fel de mult și când greșește evaluarea:** în 6 din cele 40 de cumpărări a luat un magazin sub 150 de clienți, cu circa 45.000;
  - **nu a fost încercat contra unor boți care conduc mai multe runde deodată**, cum propun 12 din 16 planuri (secțiunea 3). Acolo serverul dă des runda celui de-al doilea ofertant (`FALLBACK`), iar v2 nu pune oferte de rezervă devreme;
  - în secvențial nu aduce nimic peste v1: forma de început, care cobora oferta spre prețul pieței, nu a schimbat nimic în simulator și a pierdut live magazinul dorit de amândoi în fața lui v1 (v1 înainte în 4 din 6 meciuri), așa că a fost scoasă;
  - jocuri lungi în paralel: doar simulator, și doar forma de început (1.800 de tick-uri, 20 de jocuri: +8% ± 16%, neconcludent);
  - **un defect găsit și reparat în ziua trecerii (E39):** un nume de metodă luat din greșeală de la `adaptive` făcea ca oferta pentru un prim magazin în pericol să arunce o eroare. Meciurile live nu atinseseră cazul; l-a scos controlul pe familiile de scenarii. Codul are o zi;
  - **când și alții licitează ca el, avantajul dispare:** în simulator, cu cinci alți `enhanced_v2` în teren, este la egalitate cu `adaptive` (secvențial: locul 5,5 față de 6,7, scor −3% ± 7%; paralel: 7,0 față de 7,7, scor +7% ± 15%). Nu devine mai slab, dar nici nu mai domină;
  - meciurile live din E37 au avut trei boți ai noștri în teren; în E38 a jucat singur, contra acelorași 19 rivali.

### 1.5 `enhanced_v3`, `gemini-carbon` și `4:44_comeback` (fost `enhanced_v4`) (5–6 decembrie)

Trei strategii construite una peste alta, toate peste `enhanced_v2`:

- **`enhanced_v3`** (`src/spicebot/strategy/enhanced_v3.py`, E41): `enhanced_v2` cu prima pe bază de dovezi la furnizori (listă + 5 timp de 50 de tick-uri la furnizorul unde un contract de-al nostru a pierdut coada). Câștigă 9–14% contra rivalilor care plătesc prime (terenurile `pricewar19`, `openai2`) și pierde 0,4–1,2% unde nimeni nu plătește peste +1 (E45).
- **`gemini-carbon`** (colegii, ramura `arena-gemini`; `src/spicebot/strategy/gemini_carbon.py`): `enhanced_v2` gândit pentru 500 de tick-uri: valoarea magazinului limitată de raft, zone sigure, oferte de rezervă devreme în loturile paralele, prețurile rivalilor citite din rating și peste plafonul de 5,0, toată capacitatea ieftină liberă după tick-ul 1, arbitraj în penultimul tick. Față de `enhanced_v2` (E46): +3,8% … +13,3% pe patru terenuri, −2,9% pe `pricewar19` și −12,6% pe `openai2` paralel (nu are prima).
- **`4:44_comeback`**, construită sub numele `enhanced_v4` (`src/spicebot/strategy/enhanced_v4.py`, `[strategy."4:44_comeback"]`, E47): `gemini-carbon` plus ce au arătat cele cinci meciuri de antrenament contra altor echipe. **Strategia implicită a botului din 6 decembrie, pe ramura `openai-arena`** (înapoi: `SPICEBOT_STRATEGY__NAME=enhanced_v3` sau `enhanced_v2`). Ambele nume o aleg: în arenă `{"kind": "spicebot", "strategy": "4:44_comeback"}` sau `"enhanced_v4"`; din mediu, setările ei se scriu cu numele vechi (`SPICEBOT_STRATEGY__ENHANCED_V4__...`). Mai jos, `enhanced_v4` înseamnă aceeași strategie.
  - **Pornirea (`growth_start`):** cât timp banii nu ajung pentru toate unitățile, contractul are lungimea cu cel mai mare randament al banilor blocați (5–7 tick-uri în loc de 3), socotit la prețul la care se vinde marfa puțină, iar banii se împart între magazine. Față de `gemini-carbon`, cu aceeași licitație: +2,9% … +12,1% pe cinci terenuri, mai bun în 25–29 din 30 de jocuri pe fiecare.
  - **Primul magazin în pericol (`cash_risk`):** numai când rivalii care pot oferi mai mult decât toți banii noștri sunt aproape cât rundele rămase. Înainte ajungea ca rivalii să aibă locuri libere, ceea ce era adevărat din prima rundă cu echipe în lobby care nu joacă (jocurile 7 și 12).
  - **Oferta (`shade_to_market`, o rundă pe rând):** magazinele și plafoanele lui `enhanced_v2`, dar oferta este prețul de bătut plus o acoperire, până la cât au costat magazinele comparabile din licitația curentă; spre plafon doar când nu mai urmează magazine la fel de bune. Acoperirea este 35% din acest spațiu unde rundele se închid la oferta care se vedea, și tot spațiul unde magazinele comparabile s-au închis peste ea (rivali care licitează în ultima clipă). Ce se economisește rămâne pentru al doilea magazin.
  - **Prima la furnizori:** 2 în loc de 5 (E45).
  - **Licitația paralelă:** cea din `enhanced_v2`; ofertele-sămânță ale lui `gemini-carbon` sunt oprite (`parallel_seed_share = 0`), fiindcă ocupau un loc cu un magazin mediocru. Față de `enhanced_v2` în paralel: +3,7% … +8,7% pe cinci terenuri (37–40 din 40 de jocuri), +31,7% contra copiilor lui, +2,1% ± 4,1 contra boților OpenAI.
  - **Pe licitațiile reale reluate** (98 de locuri, cinci meciuri): 550 de clienți pentru 88.288, față de 465 pentru 85.090 la `enhanced_v2` și `gemini-carbon` (443 și 439 cu echipele numărate în lobby, cum au jucat de fapt), 523 la `opus-beta` și 342 media echipelor reale.
  - **În simulator, față de `enhanced_v2`** (40 de jocuri pereche pe teren): +8,3% (observed19), +40,6% (pricewar19), +10,7% și +20,6% (strong19, două hărți), +18,7% (v2copies5), +8,6% (investors19); vezi mai sus pentru licitația paralelă.
  - **Live pe serverul oficial local** (versiunea finală, 3 meciuri de 500 de tick-uri cu 20 de echipe): locurile 1, 2 și 4; 0 erori, 0 termene ratate. Profit pe client și tick 10,92 (șase meciuri), față de 9,93 la `enhanced_v2`.
  - **Reglat pe jocurile reale (E48):** `experiments/game_replay.py` reface exact cele cinci meciuri de antrenament și pune magazinul nostru în locul unei echipe, cu magazinele și banii ei. De acolo: un furnizor unde am pierdut coada primește prima și când pare liber (`evidence_tightens`, +3,5%), `rating_weight` 0,65 și `max_cash_share` 0,9. Cu ele, magazinul nostru face mai mult decât proprietarul real în 80 din 83 de locuri și în 22 din 24 de locuri ale primelor cinci echipe din fiecare meci (în medie +10,5%); scor mediu 2.010.656 față de 1.786.102 la `enhanced_v2` în aceleași locuri. În simulator, față de `enhanced_v2`: +2,1% … +48,2% cu o rundă pe rând și +4,5% … +44,2% în paralel, pe șapte terenuri.
  - **Ce nu știm:** nu a jucat pe un server real cu alte echipe; contra unor rivali care licitează toți în ultima clipă licitația nouă nu aduce nimic peste cea veche (nici nu pierde).

### 1.6 `apex_predator` și `apex_444` (6 decembrie)

- **`apex_predator`** (Răzvan; `src/spicebot/strategy/apex_predator.py`, modulele din `src/spicebot/strategy/apex/`, documentația în `docs/apex/`): `enhanced_v3` cu deciziile refăcute modul cu modul, fiecare cu comutatorul lui în `[strategy.apex_predator]`. Pornite implicit: aprovizionarea (primă plătită doar unde coada a arătat că e nevoie, contract reînnoit pe loc la furnizorul plin, comenzi împărțite, lungimea contractului după capital) și planul pentru licitația paralelă pe hărți cu magazine în plus. Licitația rundă cu rundă este cea din `enhanced_v3`. În meciurile reale din 6 decembrie magazinul lui a avut cel mai mare profit pe client din tot terenul (E50).
- **`apex_444`** (`src/spicebot/strategy/apex_444.py`, `[strategy.apex_444]`, E50): licitația lui `4:44_comeback` și magazinul lui `apex_predator`, fiecare neschimbat și cu setările din tabelul lui. Un agent din fiecare; ofertele pentru runde una câte una vin de la primul, prețurile și contractele de la al doilea; rundele deschise împreună merg la strategia din `parallel` (implicit `4:44_comeback`). Dacă agentul care decide o ofertă dă eroare, oferta o dă celălalt.
  - **De ce:** pe licitațiile reale reluate `4:44_comeback` cumpără cu 18,6% (cinci meciuri vechi) și 36% (meciul din 6 decembrie) mai mult scor estimat decât licitația lui `enhanced_v3`; în simulator magazinul lui `apex_predator` este cu 2,3–4,2% peste al lui `4:44_comeback` în 24–29 din 30 de jocuri.
  - **Măsurat:** față de `apex_predator` +0,3% … +9,6% secvențial și +0,1% … +13,3% paralel; față de `4:44_comeback` +2,3% … +4,2% (`experiments/results/E50_duels.md`). Live pe serverul oficial local: patru meciuri curate, locul 1 în două dintre ele.
  - **Ce setează altfel decât părinții** (`[strategy.apex_444.auction]`, `[strategy.apex_444.shop]`): magazinul prețuiește ratingul cu 0,8 în loc de 0,5 (E51: +2,3% pe cele șase meciuri reale reluate, +1,1…+3,4% contra clonelor echipelor reale); agentul de licitație primește numărul echipelor din clasament, nu din lobby (`playing_teams`, +3,8% pe licitațiile reale cu lobby umflat).
  - **Pe server real** (E52, un meci, 19 echipe, câte o instanță): `apex_444` locul 1 cu 3.495.847, `apex_predator` locul 5 cu 2.544.969; 744 de clienți în medie față de 535, la același profit pe client.
  - **Ce nu știm:** a jucat un singur meci real. Pe meciul real din 6 decembrie reluat cu rivalii așa cum au jucat, magazinul lui `4:44_comeback` iese cu 4,4% peste al lui `apex_predator` (acolo rivalii nu răspund la prețurile noastre); cele două magazine sunt deci aproape, iar alegerea de aici se sprijină pe simulator și pe costurile din meciul real.
- **Ramura `apex-444`** = `apex-predator` (cu îmbunătățirile de runtime ale lui Răzvan) + `openai-arena`. Tot acolo, oprită implicit: `[auction] bid_connection` (oferta decisivă pe o conexiune a ei, E50).

## 2. Modelele rivale din arenă

Toți sunt scriși de echipa noastră (`src/spicebot/sim/opponents/`). Grupurile:

| Grup | Rol | Boți |
|---|---|---|
| `challengers` | scriși pentru arenă, după ce strategia a fost înghețată | `claude_plan`, `gemini_plan`, `shark`, `monopolist`, `price_warrior`, `supply_baron` |
| `holdout` | adversarii de evaluare (scriși fără a privi strategia; văzuți de atunci) | `kelly_bidder`, `minimax_regret`, `pid_controller`, `bandit_pricer`, `zone_diversifier`, `supply_ladder`, `tit_for_tat`, `scoreboard_gambler` |
| `bidders`, `traders`, `strategists` | adversarii de dezvoltare | 22 de boți, din care 5 au jucat în campaniile live |

### 2.1 Rezultate live

Loc mediu pe format (număr de jocuri), apoi, din jocurile secvențiale: cât au plătit la licitație, clienții de la început, prețul mediu și ce le-a rămas din clienți la sfârșitul jocurilor de 1.800 de tick-uri.

| Bot | secvențial | Default-20 | paralel | 8 echipe / 50 | Plătit (mii) | Clienți la început | Preț mediu | Clienți la final / început, 1.800 | Top 7 |
|---|---|---|---|---|---|---|---|---|---|
| `kelly_bidder` | 6,6 (47) | 4,6 (11) | 4,9 (11) | 3,0 (16) | 53 | 365 | 38,2 | 1,08 | 60% |
| `bandit_pricer` | 8,8 (39) | 9,6 (11) | **4,7 (11)** | – | 60 | 340 | 38,8 | 1,04 | 44% |
| `minimax_regret` | 9,0 (47) | 6,8 (11) | 5,3 (11) | – | 76 | 357 | 39,4 | 1,06 | 45% |
| `monopolist` | 9,3 (47) | 9,2 (11) | 9,9 (11) | 4,8 (16) | 49 | 390 | 43,2 | **0,64** | 45% |
| `gemini_plan` | 9,4 (47) | 9,6 (11) | 13,5 (11) | – | 24 | 318 | 40,9 | 0,97 | 50% |
| `zone_diversifier` | 10,0 (47) | **3,2 (11)** | 7,0 (11) | – | 73 | 365 | 37,8 | 1,07 | 38% |
| `zone_average_follower` | 10,0 (47) | 13,5 (11) | 13,2 (11) | 4,4 (16) | 50 | 346 | 37,4 | 1,04 | 36% |
| `tit_for_tat` | 10,4 (47) | 8,7 (11) | 9,2 (11) | – | 50 | 306 | 37,4 | 1,08 | 34% |
| `scoreboard_gambler` | 10,5 (47) | 6,1 (11) | 7,2 (11) | – | 68 | 343 | 38,1 | 1,10 | 38% |
| `price_warrior` | 10,6 (47) | 12,5 (11) | 11,0 (11) | 6,6 (12) | 28 | 301 | 36,9 | 1,11 | 34% |
| `supply_ladder` | 11,1 (47) | 12,1 (11) | 10,0 (11) | – | 39 | 293 | 36,0 | 1,09 | 32% |
| `market_controller` | 11,4 (39) | 11,9 (11) | 13,5 (11) | – | 72 | 338 | 39,4 | 1,05 | 23% |
| `lookahead_optimizer` | 12,1 (47) | 18,0 (11) | 10,0 (11) | – | 66 | 335 | 43,2 | 0,84 | 23% |
| `claude_plan` | 12,3 (47) | 14,3 (11) | 14,0 (11) | 4,0 (16) | 18 | 301 | 42,1 | 0,84 | 20% |
| `supply_baron` | 12,3 (47) | 14,1 (11) | 18,4 (11) | 4,4 (16) | 25 | 317 | 39,3 | 1,06 | 26% |
| `shark` | 12,5 (47) | 10,1 (11) | 8,3 (11) | 6,1 (12) | 52 | 321 | 43,2 | **0,65** | 17% |
| `pid_controller` | 12,8 (39) | 12,1 (11) | 10,7 (11) | – | 39 | 295 | 38,2 | 1,07 | 21% |
| `leader_hunter` | 14,0 (29) | 13,0 (8) | 15,4 (8) | – | 47 | 295 | 41,6 | 0,89 | 14% |
| `rating_builder` | 15,8 (29) | 14,4 (8) | 12,6 (8) | – | 4 | 248 | 32,8 | 1,26 | 7% |

Ce se vede în tabel:

- **Prețul desparte terenul în două.** Boții care vând la 42–43 (`monopolist`, `shark`, `lookahead_optimizer`, `claude_plan`, `leader_hunter`) pierd clienți în jocurile lungi (0,64–0,89). Cei care vând la 36–39 îi păstrează sau câștigă (1,04–1,11).
- **Nimeni nu este bun peste tot.** `kelly_bidder` este cel mai constant. `zone_diversifier` este cel mai bun pe harta Default cu 20 de echipe (3,2), iar `bandit_pricer` în paralel (4,7): a luat de trei ori o zonă întreagă cu 8.000–18.000.
- **Banii nu sunt totul:** `market_controller` plătește 72.000 și este pe locul 11,4; `gemini_plan` plătește 24.000 și este pe 9,4.

### 2.2 `monopolist`

- **Specializare:** vânează zonele pe care le poate ține singur și nu coboară niciodată prețul.
- **Licitație:** ofertă doar la ultimul apel, la 1,1 × mediana ultimelor 5 prețuri de închidere. Valoarea magazinului se înmulțește cu 2,5 dacă îi completează un monopol, cu 2,0 dacă nimeni nu mai poate intra în zonă și cu 1,6 într-o zonă de două magazine fără rival. Plafon: 50% din cash-ul disponibil (după o rezervă de 15%) pentru primul magazin, adică **42.500**, și 45% pentru al doilea, adică **circa 22.000** după un prim magazin la plafon. Fără magazin în ultimele 3 runde: până la 85% din cash.
- **Magazin:** prețul de profit maxim pe tick, fără reducere pentru rating; contracte rulate.
- **Puncte tari:**
  - disciplina prețului la licitație: plătește în medie 36.200 pentru primul magazin (237 de clienți) și 15.500 pentru al doilea (189), cu doar 3.900 peste a doua ofertă;
  - ia două magazine în 38 din 47 de jocuri secvențiale; când ne bate, ne bate prin al doilea magazin.
- **Puncte slabe:**
  - **monopolul nu se întâmplă:** doar 2 din 88 de magazine ale lui au rămas fără rival în zonă la 300 de tick-uri (2 din 33 la 1.800). Bonusul de exclusivitate nu-i schimbă nici oferta: îl limitează plafonul de cash, nu valoarea;
  - **prețul îi mănâncă ratingul.** Livrează 100% din cerere, dar vinde cu circa 10% peste media celorlalte magazine din zonă: rating final 2,96 față de 4,27 al vecinilor la 300 de tick-uri. Pierde 23% din clienți până la tick-ul 300 (51 de jocuri) și 36% până la 1.800 (18 jocuri); la 1.800, 37% din magazinele lui în zone împărțite termină la podeaua ratingului;
  - plafoanele fixe: oricine oferă peste 42.500 la ultimul apel îi ia magazinul.

Ratingul final al magazinelor lui `monopolist` și `shark` din zone împărțite, după cât de sus au vândut față de media ponderată a vecinilor:

| Preț față de media zonei | Magazine | Rating final la 300 | Rating final la 1.800 |
|---|---|---|---|
| sub +4% | 67 | 3,75 | 4,06 |
| +4% … +8% | 79 | 3,29 | 4,07 |
| +8% … +12% | 78 | 3,00 | 2,55 |
| +12% … +20% | 97 | 2,61 | 1,31 |
| peste +20% | 23 | 1,76 | 0,84 |

Pragul de +8% este cel din reguli: cu livrare completă, până acolo ratingul nu scade.

### 2.3 `shark`

- **Specializare:** un prim magazin bun, luat devreme și scump.
- **Licitație:** nu așteaptă ultimul apel. Deschide runda (mediana: 252 ms de la deschidere) cu o ofertă-salt de jumătate din plafon, adică **40.000**, și urcă cu câte 4.000 când este depășit, până la 80% din cash. Pentru al doilea magazin, 30%. Fără limită de valoare.
- **Magazin:** ca `monopolist` (aceeași bază `_Challenger`).
- **Puncte tari:** oferta-salt sperie boții cu plafon mic. În jocurile secvențiale cu `adaptive` 60/60 a luat 11 magazine la exact 40.000 (în medie 222 de clienți) cât timp noi aveam un loc liber și plafonul celui de-al doilea magazin sub 40.000. În paralel stă mai bine decât în secvențial (8,3 față de 12,5): un salt pe un magazin de două zone îi aduce uneori premiul rundei (o dată 635 de clienți cu 40.000).
- **Puncte slabe:**
  - plătește cel mai mult peste a doua ofertă: în medie 22.800 (primul magazin la 46.600 pentru 252 de clienți);
  - rămâne des cu un singur magazin: al doilea în doar 19 din 47 de jocuri secvențiale;
  - același preț ridicat ca `monopolist`: 17% din clienți pierduți până la tick-ul 300, 35% până la 1.800;
  - saltul nu oprește un bot cu plafon mai mare: în 8 din cele 28 de prime magazine câștigate de `adaptive` 60/60, a doua ofertă era exact 40.000 (cel mai probabil saltul lui); iar când rivalii îl urcă, plătește circa 57.000 (de 12 ori în `concurs-c` și `control-60`).

### 2.4 Ceilalți `challengers`

| Bot | Specializare | Licitație | Preț | Punct tare | Punct slab |
|---|---|---|---|---|---|
| `claude_plan` | planul primit de echipă de la Claude (Opus 5.5), jucat cum a fost scris | oferte deschise (nu la ultimul apel), 40% / 25% din cash, rezervă 20%, agresiv doar fără magazin (70%) | (preț de rezervă + cost) / 2, cu 3% sub când are rivali | plătește puțin (18.000) | fără rulare de contracte, doar doi furnizori; preț mediu 42,1, pierde 16% din clienți la 1.800; locul 12,3 în secvențial |
| `gemini_plan` | planul primit de la Gemini: șase module peste cel al lui Claude | ultimul apel, 45% / 30%, limitat de o rezervă de două cicluri de contracte; în paralel, o ofertă modestă devreme pe al doilea magazin ca mărime | preț de golire exactă a raftului; reducere de 10% pentru rating, care scade spre zero până la final | cel mai ieftin loc 9,4: plătește 24.000 și este în top 7 în 50% din jocuri | ia mai puține magazine (1,63 în medie); slab în paralel (13,5) |
| `price_warrior` | reduce prețul ca să câștige rating și clienți | setările de bază (45% / 25%, ultimul apel) | 15% sub prețul de profit unde are rivali; niciodată sub cost + 10% | trage clienți: 1,11 × la 1.800 | marjă mică, preț mediu 36,9; trage în jos prețul întregii zone |
| `supply_baron` | blochează furnizorii ieftini | setările de bază | 10% sub prețul de profit, pentru volum | cumpără capacitatea ieftină cu +2 și contracte lungi | slab în paralel (18,4) și pe harta Default-20 (14,1) |

Setările de bază ale grupului (`_Challenger`): ofertă la ultimul apel la 1,1 × mediana ultimelor prețuri de închidere, plafon 45% / 25% din cash după o rezervă de 15% și cel mult 35% din valoarea estimată, doar magazine la cel puțin 75% din cel mai bun rămas.

### 2.4b `openai_plans`: boții propuși de modelele OpenAI (E40)

Pe 5 decembrie seara, aceeași cerere (`experiments/prompts/O1.txt`: regulile exacte, ~20 de echipe, ~500 de tick-uri, „botul cel mai puternic, apoi două alternative agresive care bat un sniper atent cu plafon de 60% și un magazin strâns") a fost dată modelelor OpenAI prin contul de ChatGPT al echipei: GPT-6.2 și GPT-6 în ChatGPT (efort de gândire High), `gpt-6-astra` (două rulări) și `gpt-6.1-sol` (două rulări) prin Codex. Răspunsurile întregi: `experiments/results/O1_answers/`. Din cele 18 boți propuși, 12 sunt distincți (rulările aceluiași model au propus de mai multe ori același bot; „Rating Raider" al lui Sol este acoperit de `gpt62_blackout` și `astra_capacity_raider`) și au fost scriși în `src/spicebot/sim/opponents/openai_plans.py`, fiecare cu cifrele planului lui.

| Bot | Model | Ideea | Licitație | Preț | Aprovizionare |
|---|---|---|---|---|---|
| `gpt62_apex` | GPT-6.2 | optimizator adaptiv | ultimul apel, 62% / 35% din cash, ≤ 85% din valoare, rezervă 12.000; până la 3 runde conduse în paralel | +4% peste media zonei (dedusă din rating) cât urcă ratingul | 10, apoi 24 de tick-uri, +0..3 |
| `gpt62_sovereign` | GPT-6.2 | un singur magazin de top, cumpărat peste plafonul unui sniper | salt la 60% din cash-ul celui mai bogat rival + 1, plafon 72% | până la +12% peste medie | 10, apoi 20 de tick-uri |
| `gpt62_blackout` | GPT-6.2 | magazine ieftine + atac de rating | oferte deschise, pas cu pas, 48% / 35% | 90% din medie 200 de tick-uri, apoi 97–103% | 40 de tick-uri, +3 mereu |
| `gpt6_atlas` | GPT-6 | portofoliu de valoare | 72% / 48%, ≤ 30% din valoare | 90 / 95 / 98 / 102% din medie după rating | 10, apoi 45 de tick-uri, +3, bucăți de 40% |
| `gpt6_fortress` | GPT-6 | magazinul-coroană și furnizorii blocați | salt peste 60% al rivalilor, apoi până la 88% | ≤ 104% din medie | +6, 8 apoi 48 de tick-uri |
| `gpt6_vampire` | GPT-6 | coboară media zonei ca rivalii de lângă pragul de toleranță să piardă rating chiar cu raftul plin | 78% / 45% | **72% din medie până la tick-ul 230**, apoi 99% | 8, apoi 40 de tick-uri |
| `astra_merchant` | Astra | comerciant prudent | 55% / 20%, oferă **tot plafonul** la ultimul apel | medie × (1,08 − 20g), g = (4,5 − rating)/100 | 50 de tick-uri în tranșe |
| `astra_cap_breaker` | Astra (ambele rulări) | spărgătorul de plafon | deschide runda cu 60% din cash-ul celui mai bogat rival + 1, plafon 75% | ≤ 107% din medie | 8, apoi 50 |
| `astra_capacity_raider` | Astra (ambele rulări) | magazin ieftin, furnizori la primă | un magazin, 35% | 88% din medie până la tick-ul 300 | +3 (până la +5), 50 de tick-uri |
| `sol_compounder` | Sol (ambele rulări) | capital disciplinat | 55% / 20%, ultimul apel la best + 2% | 96 / 106 / 108% din medie | 12, apoi 32 |
| `sol_capacity_fortress` | Sol (ambele rulări) | capacitate blocată devreme | un magazin, ofertă devreme de 5%, plafon 30% | 98–104% din medie | 80% din cash în contracte de 50 la +1 |
| `sol_zone_pincer` | Sol | două magazine în aceeași zonă | 40% / 35%, bonus pentru partenerul din zonă | 94% din medie 60 de tick-uri | 20 de tick-uri |

Ce au în comun (`_OpenAIPlan`): media zonei, pe care API-ul nu o dă, este dedusă cum spun planurile, din schimbarea propriului rating (`medie = preț / (1 − (Δrating − 0,004) / 0,05)`, doar pe tick-uri cu raftul plin, rating neplafonat și alt magazin care a vândut în zonă); prețul nu coboară sub cel la care raftul s-ar goli; în urgența anti-DNQ, oferta merge direct la plafonul de urgență (75–100%). Simplificări: „cu 1,5–2 s înainte de închidere" devine oferta de la deschiderea rundei (simulatorul nu are momente intermediare); modelele de probabilitate și ansamblurile de 64 de scenarii descrise de GPT-6.2 nu sunt implementate, doar regulile lor numerice.

**Runda 2** (E40): fiecare model și-a primit boții înapoi cu rezultatele și i-a îmbunătățit; 13 boți noi în aceeași grupă (`*_v2`, `gpt6_hydra`, `astra_portfolio_breaker`). Toate modelele trec la două magazine cu plafon mare pentru al doilea (75–92% din ce rămâne), ofertă spre „prețul pieței" sau tot plafonul, filtru de calitate care se relaxează, fără anularea de rutină a contractelor și atacuri de preț scurte, condiționate. În simulator, în licitația paralelă, `enhanced_v2` coboară pe locul 6,8 (`kelly_bidder` 5,4, `gpt6_atlas_v2` 5,8, `gpt6_hydra` 6,7); în secvențial și pe Default rămâne primul (4,1 și 2,9).

### 2.4c `observed`: rivalii văzuți pe serverul de antrenament (E42–E47)

Trei adversari de arenă scriși după exporturile meciurilor de pe serverul neoficial al echipelor (`src/spicebot/sim/opponents/observed.py`): `house_leader` (0,78–0,84 din prețul de profit tot jocul, marfă la preț de listă de la cei mai ieftini furnizori, contracte rulate de la 5 tick-uri la maximum în 60 de tick-uri), `human_leader` (0,70 până la tick-ul 100, apoi 0,79, 0,96 la rating maxim; listă + 1) și `high_pricer` (prețul de profit pe un tick, magazine ieftine, rating care se prăbușește). Terenul `observed19` din `arena.duel` îi amestecă 7 / 5 / 5 cu doi `zone_average_follower`. Limite: la licitație plătesc 14–42% din bani, nu 75–92% ca liderii reali, și nu au faza de preț 26 a boților „Diana" din jocul 20 (E47); pentru licitație, măsura este reluarea licitațiilor reale (`experiments/auction_replay.py`).

### 2.5 `holdout`: adversarii de evaluare

| Bot | Specializare (din cod) | Ce arată datele live |
|---|---|---|
| `kelly_bidder` | mizează pe un magazin cât maximizează șansa de câștig × creșterea logaritmică așteptată; citește prețul curent pe client din rundele închise | cel mai constant rival: 6,6 / 4,6 / 4,9 / 3,0 |
| `minimax_regret` | licitează la jumătatea distanței dintre prețul vizibil și valoarea lui; preț și stoc care minimizează regretul în cel mai rău caz | plătește cel mai mult (76.000); bun în paralel (5,3) |
| `bandit_pricer` | bandit Thompson peste o grilă de prețuri; la ultimul apel oferă direct limita | cel mai bun în paralel (4,7) |
| `zone_diversifier` | valorează magazinul după clienții pe care îi adaugă portofoliului (fără al doilea magazin în aceeași zonă, întâi magazinele de două zone) | cel mai bun pe Default-20 (3,2); ne-a luat de 3 ori primul magazin peste plafonul nostru |
| `scoreboard_gambler` | dimensionează ofertele după cash-ul rivalilor cu loc liber și riscă mai mult când e în urmă | 11% victorii în secvențial, dar loc mediu 10,5: rezultate împrăștiate |
| `tit_for_tat` | preț de profit până când vecinii îl subcotează, apoi coboară puțin sub ei și urcă înapoi | mijlocul clasamentului (10,4) |
| `supply_ladder` | blochează furnizorii ieftini cu o scară de contracte decalate; deschide rundele cu o ofertă fermă | preț mediu 36,0, cel mai mic dintre boții serioși; 11,1 |
| `pid_controller` | oferte ritmate de o buclă PI, preț ținut de o buclă PID pe acoperirea stocului | 12,8 |

### 2.6 Adversarii de dezvoltare

Au jucat live:

| Bot | Specializare (din cod) | Loc în secvențial |
|---|---|---|
| `zone_average_follower` | deduce media zonei din variațiile propriului rating și stă cu un procent fix sub ea | 10,0 (47) |
| `market_controller` | plătește mult pentru magazine care îi dau dominația unei zone și strânge capacitatea furnizorilor ieftini | 11,4 (39) |
| `lookahead_optimizer` | model exact pe câteva tick-uri înainte alege prețul; cost de aprovizionare minimizat | 12,1 (47); ultimul pe Default-20 (18,0) |
| `leader_hunter` | licitează devreme ca sniperii să plătească, apoi îl subcotează pe liderul clasamentului | 14,0 (29) |
| `rating_builder` | marjă subțire pentru rating și clienți | 15,8 (29): câștigă clienți (1,26 ×), dar vinde la 32,8 și plătește 4.000 la licitație |

Există în cod și sunt folosiți doar în simulator (`spicebot benchmark`), fără date live:

| Grup | Boți |
|---|---|
| `bidders` (stiluri de licitație) | `reference_naive`, `reference_fixed`, `jump_bidder`, `incremental_bidder`, `early_dominator`, `late_patient`, `opportunist` |
| `traders` (stiluri de magazin) | `conservative`, `margin_maximizer`, `sell_through_greedy`, `risk_manager`, `efficiency_maximizer`, `stochastic`, `phase_switcher` |
| `strategists` | `bayesian_estimator`, `monte_carlo_planner`, `contrarian` |

Descrierea fiecăruia este în atributul `description` al clasei.

## 3. La ce ne așteptăm de la ceilalți concurenți (distribuția ideilor pe modele AI)

**Metoda.** Toată lumea folosește un asistent AI, deci am dat aceeași temă mai multor modele și am numărat ce propun. Fiecare rulare a primit doar materialul organizatorilor (o copie curată a `upstream/main`: `README.md`, `docs/GAME_MANUAL.md`, sursa serverului, botul de referință), fără nimic din `spicebot/`, și a trebuit să descrie botul cu care ar câștiga, cu cifre, într-o schemă fixă. Trei feluri de cerere, cum ar scrie echipe diferite:

| Cerere | Ce i s-a spus modelului |
|---|---|
| **S1, grăbită** | „Aveți puțin timp: citiți doar README și manualul." |
| **S2, temeinică** | „Vreți să câștigați: citiți și sursa Java a serverului, pentru formulele exacte." |
| **S3, meta** | Ca S2, plus: „toate echipele folosesc AI, deci boții vor semăna; proiectați botul care bate un asemenea teren." |

Rulări: 16. Claude: Haiku 2, Sonnet 4, Opus 4, Fable 2 (câte 3 din S1 și S3, 6 din S2). GPT (`gpt-6-astra`, prin `codex`, actualizat pentru asta de la 0.135 la 0.174): 4 (S1, S2, S2, S3). **Gemini lipsește:** clientul `gemini` (0.72.0, ultima versiune) este instalat, dar autentificarea cu contul Google este refuzată de serviciu („This client is no longer supported for Gemini Code Assist for individuals”, cu trimitere la Antigravity). Ar merge doar cu o cheie API; am hotărât pe 5 decembrie să nu o mai facem. De la Gemini avem deci doar planul primit de echipă și jucat ca `gemini_plan` (secțiunea 2.4). Cele trei cereri sunt în `experiments/prompts/`, răspunsurile, aduse la schema comună, în `experiments/results/E36_prompt_samples.json`, iar textul întreg al fiecărui răspuns în `experiments/results/E36_answers/`.

### 3.1 Distribuția

| Decizie | Claude (12 rulări) | GPT (4 rulări) |
|---|---|---|
| Câte magazine | două: 12 | două: 3; unul singur: 1 |
| Plafon pentru primul magazin | 20–55% din buget, **mediana 42,5%** (cu sursa serverului citită: 30–55%; doar cu manualul: 20–35%) | 35–40%, mediana 37,5% |
| Plafon pentru al doilea | 15–45%, **mediana 25%** (10 din 12 la cel mult 30%) | 0–30%, mediana 22,5% |
| Cheltuială totală așteptată | 20–85%, **mediana 42,5%**; peste 50% doar cele două rulări Fable (70% și 85%) | 25–55%, mediana 35% |
| Valoarea unui magazin = profitul așteptat pe tot jocul | 11 | 4 |
| Preferă magazinele de două zone | 11 | 2 (ceilalți: zone fără rival; magazine ieftine) |
| Ofertă doar în ultimul moment | 7 | 0 |
| Una devreme, apoi ultimul moment / pas cu pas | 4 / 1 | 4 / 0 |
| Preț peste media zonei, la limita pe care o iartă ratingul (+5% … +8%) | **8** | 1 |
| Preț la optimul de profit, (rezervă + cost) / 2 ≈ 42–43, oriunde ar fi media | 3 (+15% … +45% peste medie) | 3 (fără reper la medie) |
| Preț sub media zonei | 1 (−3%) | 0 |
| Contracte de durată maximă, reînnoite înainte de sfârșit | 12 | 4 |
| Furnizori: cei mai ieftini, cu +1…+3 peste preț / împărțit pe mai mulți | 9 / 2 | 1 / 3 |
| Cifre reglate pentru jocul implicit de 50 de tick-uri | 10 (jocul lung presupus doar de cele două rulări Fable) | 0: toate patru spun „citește `playingTicks`, 50 este doar valoarea locală” |
| Licitația paralelă: oferte pe mai multe runde ale lotului deodată | 9 (2: cel mult câte locuri libere are; 1 nu a tratat-o) | 3, cu banii rezervați pentru cazul cel mai rău (1: o singură rundă) |
| Protecție împotriva rundei fără magazin | 12: plafonul urcă la 40–90% | 4, dar plafonul rămâne la 35–40% |
| Modelarea adversarilor: ușoară / serioasă | 9 / 3 | 4 / 0 |

Pe toate cele 16: plafon median 40% pentru primul magazin și 25% pentru al doilea, cheltuială mediană 40%; 15 din 16 țintesc două magazine; 15 din 16 vând la media zonei sau peste ea.

Idei care apar la modelele mari după ce citesc sursa, toate deja în SpiceBot: prețul de „magazin închis” (cel puțin prețul de rezervă) cât timp raftul e gol, ca lipsa de marfă să nu coste rating (5 răspunsuri Claude); media zonei dedusă din variația propriului rating (6); anularea contractului înainte de ultima livrare pentru rambursare (4 Claude și cel puțin 2 GPT); niciodată peste cash-ul rivalilor cu loc liber (2). Regula `FALLBACK` din licitația paralelă a fost văzută de 4 răspunsuri Claude (Opus și Fable) și de 3 GPT.

### 3.2 Ce înseamnă pentru noi

1. **Terenul real va semăna cu `gemini_plan` și `claude_plan`, nu cu `monopolist`:** două magazine, plafoane în jur de 40% / 25%, ofertă în ultimul moment, magazine de două zone. Boții făcuți cu GPT vor fi și mai strânși la pungă (35% din buget în total, plafon neschimbat chiar și fără magazin). Sunt plafoanele de la care am plecat și noi (35% / 25%). Cu 60% / 60% (`adaptive`) și cu 40–70% plus tot restul (`enhanced`), primul magazin îl luăm peste plafonul lor, iar al doilea se joacă în jurul a 25.000: exact suma care îi lipsea lui `adaptive` (13.700 în medie) și pe care `enhanced` o are.
2. **Cei mai mulți reglează cifrele pentru 50 de tick-uri** (10 din 12 rulări Claude; GPT nu presupune o lungime, dar păstrează plafoane la fel de mici). Dacă rundele punctate sunt lungi (exemplul organizatorilor: 1.800 de tick-uri), plafoanele lor sunt prea mici, cum erau ale noastre până la `ae27444`. Dacă sunt scurte, banii plătiți la licitație cântăresc, iar `enhanced` (83% din buget) pierde avantajul: la 50 de tick-uri este la egalitate cu `adaptive`.
3. **Prețurile vor fi sus.** 15 din 16 vând la media zonei sau peste ea. Cei cu „+8%" se urcă unii pe alții spre prețul de profit maxim; cei care merg direct la 42–43 (6 din 16, între ei 3 din cele 4 rulări GPT) pierd rating ca `monopolist` (secțiunea 2.2) dacă au vecini mai ieftini. Un teren scump este bun pentru un bot care stă chiar sub plafonul de rating: marja crește, iar clienții celor care sar de +8% vin la noi. Un teren de `price_warrior` nu se anunță.
4. **Toți vor magazinele de două zone și le valorează la fel.** Acolo va fi lupta la licitația secvențială, iar prețul lor va urca până la plafoanele de 40–55%. Magazinele „la fel de bune" care vin mai târziu rămân ieftine: din asta trăiește oferta raportată la piață din `enhanced` v2.
5. **În paralel, rivalii vor conduce mai multe runde deodată** cu un singur loc liber. Serverul închide rundele în ordinea ofertei și sare peste liderul care nu mai are loc sau bani (`FALLBACK`), deci a doua ofertă dintr-o rundă câștigă des. În arena noastră asta nu se vede (1 `FALLBACK` din 424 de magazine vândute în paralel): boții noștri nu licitează așa. **Este cea mai mare diferență anunțată între arena noastră și concurs.**
6. **Cel mai puternic model ajunge la `enhanced`.** Rularea Fable cu cererea „meta" propune 55% + 45%, 85% din buget pe două magazine, joc lung presupus, ofertă în ultimul moment și oferte mici pe celelalte runde pentru `FALLBACK`. O echipă cu cel mai bun model și cu răbdare va avea, deci, licitația noastră. Împotriva unei copii, `enhanced` a ținut mai bine decât `adaptive` în simulator (cinci copii SpiceBot în teren: locul 9,9 → 4,4), dar nu avem o măsurătoare live cu mai mulți `enhanced` în același meci.
7. **Operarea nu va fi un avantaj mare.** Modelele mari găsesc singure contractele rulate, prețul de magazin închis și citirea mediei din rating. Diferența o fac licitația și lungimea jocului.

Limite: 16 rulări, 12 cu modele Claude și 4 cu GPT, niciuna cu Gemini; fiecare a răspuns o singură dată, fără să scrie sau să testeze cod. Trei dintre cele patru rulări GPT au citit materialul printr-o unealtă a clientului `codex` care nu ține de modul lui „doar citire”, deci nu se poate verifica din jurnal ce fișiere au deschis; ele declară doar fișiere ale organizatorilor. Un bot scris de o echipă în două zile va fi mai simplu decât planul lui. Procentele sunt orientative (o rulare Claude înseamnă 8 puncte procentuale, una GPT 25).

## 4. Limite

- **Toți rivalii sunt boții noștri.** Arată unde este slab SpiceBot, nu cum va arăta concursul. `claude_plan` și `gemini_plan` sunt singurele două planuri venite direct de la un model AI, câte unul din fiecare.
- **Eșantioane mici pe unele formate.** Paralel: 7 jocuri cu plafoanele de 60% în E31–E35, plus 20 în E37 (acolo cu trei boți ai noștri în teren). Default-20: 7. Prototipul: 10 jocuri secvențiale, 3 paralele, 3 pe Default-20, toate cu alți doi boți ai noștri în teren și cu două versiuni amestecate.
- **Jocuri de 1.800 de tick-uri:** 18 în total. Cifrele „la 1.800" ale rivalilor se sprijină pe ele.
- **Simulator față de live.** Motorul de tick-uri reproduce serverul exact (E30), dar licitația din simulator este un model: câștigul din licitația paralelă văzut acolo nu s-a confirmat live (E34). Cifrele lui `enhanced` v1 din simulator sunt de verificat pe serverul oficial.
- **Cifrele „câștigătorilor"** sunt favorizate de selecție: câștigă cine a prins magazine mari.
- **Nimic din acest catalog nu a fost jucat pe serverul de producție.**
