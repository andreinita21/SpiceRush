# Mecanica financiară și regulile de alocare a bugetului

**Statut:** mecanica banilor este confirmată din cod și experimente (vezi [GAME_RULES.md](GAME_RULES.md)). Secțiunile 1–5 descriu mecanica; secțiunea 6 descrie ce face efectiv strategia `adaptive` cu banii și ce a fost măsurat. Cifrele sunt exemple cu parametrii impliciți; botul le recalculează la rulare din ce observă.

## 1. Fluxul de numerar

| Moment | Mișcare de numerar | Efect în scor |
|---|---|---|
| Pornirea licitației | + sold inițial | scor = sold |
| Câștigarea unui magazin | − oferta proprie, o singură dată | pierdere definitivă (magazinul nu are valoare în scor) |
| Semnarea unui contract | − preț × cantitate × durată, integral | scade imediat cu penalizarea (20%) din valoarea contractului |
| Fiecare tick al unui contract ACTIVE | — | valoarea contractului scade cu 80% din costul unui tick; stocul livrat intră la cel mai mic preț de listă |
| Vânzare | + preț × unități | crește cu (preț − valoarea stocului) |
| Anulare | + rambursarea | neutră în acel moment |
| Expirarea unui contract QUEUED | — | pierdere a întregii valori rămase |
| Marfă peste capacitatea raftului | — | pierdere a unităților respective |

Nu există împrumuturi, dobânzi sau taxe. Soldul nu poate deveni negativ: orice plată se face doar dacă soldul o acoperă (`TeamRepository.debitIfAffordable`).

## 2. Costul real al aprovizionării

Un contract semnat la tick-ul T, cu durata D, plătește D tick-uri și livrează cel mult D − 1. Cu `c` = costul unui tick (preț × cantitate):

| Durată D | Lăsat să expire: cost pe livrare | Anulat cu un tick înainte: cost pe livrare |
|---|---|---|
| 2 | 2,00 c | — |
| 3 | 1,50 c | 1,40 c |
| 5 | 1,25 c | 1,13 c |
| 10 | 1,11 c | 1,05 c |
| 30 | 1,03 c | 1,01 c |
| 180 | 1,006 c | 1,002 c |

Formule: `D/(D−1)` și `(D−1,6)/(D−2)` la penalizarea de 20% (E5, tabelul 6). Concluzii:

- Durata lungă e ieftină pe unitate, dar blochează numerar și flexibilitate; schimbarea de plan costă 20% din ce a rămas.
- Limita de durată este 10% din joc: 5 tick-uri într-un joc de 50, 180 într-unul de 1.800. În jocurile scurte suprataxa de 13–25% este inevitabilă și intră în prețul optim.
- Diferența dintre furnizori (18 față de 24 pe harta Default) este mai mare decât suprataxa de durată, deci accesul la furnizorul ieftin contează mai mult.

## 3. Marja pe unitate și prețul optim (parametri impliciți)

- Preț de rezervă: 3 × 21,86 ≈ 65,6. Cerere dispusă = bazin × (1 − preț/65,6).
- Preț care maximizează profitul unui tick, la cost efectiv 20,4: (65,6 + 20,4)/2 ≈ 43. Preț care maximizează venitul: ≈ 32,8.
- Profit pe client și pe tick la prețul optim: ≈ 11,7.

Profitul cumulat al unui magazin într-un duopol (zonă de 400 de locuitori, rival fix la 43), în mii de credite, după prețul nostru și durata jocului (E5, tabelul 2):

| Preț | 50 tick-uri | 150 | 300 | 600 | 1.800 |
|---|---|---|---|---|---|
| 30 | 84 | 289 | 695 | 1.547 | 4.957 |
| 33 | 99 | 327 | 742 | 1.755 | 5.852 |
| 36 | 109 | 349 | **755** | 1.668 | **6.204** |
| 39 | 115 | **358** | 746 | 1.547 | 4.492 |
| 41 | **117** | 357 | 728 | 1.479 | 4.256 |
| 43 | 116 | 349 | 698 | 1.397 | 4.190 |

Analiza presupune prețuri fixe pe tot jocul și un rival care nu reacționează; arată direcția, nu valoarea finală.

## 4. Capital de lucru

Un magazin care vinde `q` unități pe tick are nevoie, pentru primul contract, de `q × preț furnizor × D`. Exemplu: q = 100, preț 20, D = 5 → 10.000. Veniturile încep la tick-ul 2 și depășesc costul pe tick (100 × 43 față de 100 × 20), deci numerarul crește după primul ciclu.

Consecințe pentru licitație:

- Rezerva minimă după licitație este de ordinul unui ciclu scurt de contracte pentru fiecare magazin, nu o fracție fixă din buget. Se calculează din cererea prognozată a magazinelor câștigate.
- În jocurile lungi, durata maximă a contractelor nu poate fi cumpărată din prima; se pornește cu durate scurte și se prelungesc pe măsură ce intră încasări.

## 5. Evaluarea la final

- Stoc rămas: evaluat la cel mai mic preț de listă al hărții. Cumpărat de la furnizorul cel mai ieftin, la preț de listă, pierde doar suprataxa de durată.
- Contract viu la final: 80% din valoarea rămasă. Un contract care se termină la un tick după final lasă 1,6 c în scor; unul care expiră exact la ultimul tick lasă 0.
- Banii blocați în contracte QUEUED la final contează la 80%, cât timp nu au ajuns la `endTick`.

## 6. Regulile de alocare implementate (strategia `adaptive`)

Niciun procent de mai jos nu este în cod: toate sunt chei în `[strategy.baseline]` și `[strategy.adaptive]` din `config/defaults.toml`, iar sumele se calculează la rulare din sold, din harta primită și din vânzările observate.

### 6.1 Cât se cheltuie la licitație

| Situație | Plafon | Suma licitată efectiv |
|---|---|---|
| Magazine destule pentru toți | o cotă din numerarul rămas după rezervă (`share_first` 35%, `share_next` 25%), înmulțită cu calitatea magazinului | în ultima clipă a rundei: un pas peste oferta vizibilă sau, dacă rivalii au câștigat recent runde în ultima clipă, 1,2 × prețul acelor runde (`snipe_markup`), fără a depăși plafonul |
| Magazinele rămase nu ajung pentru toate locurile libere și nu avem încă niciun magazin | cota urcă spre tot numerarul rămas după rezervă, pe măsură ce rundele se împuținează (regula strategiei de bază) | la fel ca mai sus; în ultimele runde, cel puțin 1,5 × cel mai mare preț de închidere de până atunci (`urgent_markup`) |
| Opțional (`first_store_cover` > 1, oprit implicit) | tot numerarul minus rezerva de ultimă instanță, când rămân mai puține magazine decât echipe fără magazin | plafonul întreg, după prima ofertă pierdută |
| Oricând, mai puțin pentru un prim magazin în condiții de penurie | cel mult `value_bid_share` (25%) din profitul estimat al magazinului pe tot jocul, dacă asta e sub plafonul de mai sus | la fel; un magazin a cărui ofertă vizibilă a trecut deja de această valoare este lăsat altora |

- **Rezerva de lucru** este costul a `reserve_ticks` tick-uri de marfă pentru magazinele vizate, dar cel mult `max_reserve_share` (30%) din numerar. Fără plafon, într-o lume cu marfă scumpă rezerva depășea tot bugetul și botul nu mai putea licita deloc (E13).
- **Rezerva de ultimă instanță** (`last_resort_reserve_share`, 10% din numerar) contează doar cu escaladarea opțională pornită: se păstrează chiar și când licităm „tot”, pentru că un magazin fără niciun ban de marfă ne clasifică, dar nu produce nimic (măsurat în E13: 4,92 × buget față de 0,93 fără această rezervă). Escaladarea este oprită implicit: după calibrare nu mai prevenea niciun DNQ și costa în medie un buget pe joc acolo unde magazinele sunt puține (E20).
- **Cât se cheltuie de fapt:** în benchmark-ul final, 31–38% din buget pe două magazine în scenariile obișnuite și 45–57%, de regulă pe unul singur, când magazinele sunt puține ([BENCHMARKS.md](BENCHMARKS.md), coloana `paid`). Plata mai mare decât înainte de calibrare (7–15%) este neutră în jocurile de 50 de tick-uri și aduce 6–8% în cele de 300–600 (E19).
- De ce contează mai mult *ce* magazine luăm decât *cât* plătim: în simulator, portofoliul (clienți obținuți față de o împărțire egală) explică cea mai mare parte din diferențele de rezultat (E11), iar soldul rămas necheltuit valorează la final cel mult un buget, față de 15–40 de bugete câștigate din vânzări într-un joc lung.
- **Când raționamentul de mai sus nu mai ține.** El presupune că magazinele aduc de multe ori bugetul. Cu marfă ieftină, o piață mică sau un joc scurt, un magazin poate aduce mai puțin decât numerarul pe care îl avem, iar o cotă din numerar devine prea mult. Plafonul de valoare leagă oferta de ce poate aduce magazinul: clienți așteptați × profit maxim per client și tick × lungimea jocului. Într-o piață de 20 de ori mai mică, botul plătea 30% din buget și termina, în cel mai slab joc, sub bugetul de pornire; cu plafonul plătește 9% și cel mai slab joc este peste buget (E22).
- **Ce nu știe plafonul:** lungimea jocului, cât timp nu e anunțată sau aflată (folosește `assumed_ticks`), și parametrii reali ai cererii (folosește valorile crezute). O lungime reală mai mare decât cea asumată îl face prea prudent.

### 6.2 Contracte: lungime, rulare, cozi

- **Rulare.** Fiecare contract este înlocuit cu două tick-uri înainte de sfârșit și anulat cu un tick înainte, dar numai după ce înlocuitorul chiar livrează. Costul pe livrare scade de la `D/(D−1)` la `(D−1,6)/(D−2)` (tabelul din secțiunea 2). Rularea se face doar dacă rambursarea pentru două tick-uri depășește costul livrării înlocuitoare, adică la o penalizare sub aproximativ 40%; penalizarea folosită este cea crezută (20%), nu una măsurată.
- **Efect măsurat** (aceeași hartă, 50 de tick-uri, un singur bot): scor 280.402 cu rulare față de 257.283 fără, adică +15% profit; în turnee, +12% avere netă în jocurile de 50 de tick-uri și +2% la 300 (E11–E12, [BENCHMARKS.md](BENCHMARKS.md)).
- **Ceasul rambursării pornește la activare, nu la semnare.** Un contract care a stat `w` tick-uri în coadă livrează mai puțin, dar anulat cu un tick înainte de `endTick` primește înapoi 80% din `w + 2` tick-uri. Lăsat să expire pierde tot ce nu a livrat. De aceea rularea se aplică tuturor contractelor active, inclusiv celor activate târziu.
- **Lungime adaptată la numerar.** Când banii nu ajung pentru cel mai lung contract la cantitatea necesară, se semnează contracte mai scurte pentru toată cantitatea, nu contracte lungi pentru o parte din ea. Rafturile sunt pline din primele tick-uri, iar durata crește singură pe măsură ce intră încasări.
- **Cel mult `max_cash_share` (70%) din numerar** intră în contractele noi ale unui tick.
- **Coada la furnizor.** Comandăm doar cât încape acum la fiecare furnizor și cel mult cota noastră proporțională cu cererea; la furnizorii pe care piața îi va umple oferim un credit în plus, fără să depășim prețul următorului furnizor. Un contract rămas în coadă este anulat după `queue_patience_ticks` și oricum înainte de `endTick`, când ar pierde toată valoarea.

### 6.3 Prima comandă și învățarea cererii

Până la prima vânzare nu știm dacă cererea crezută este cea reală. Prima comandă este `initial_supply_share` (60%) din cererea crezută: dacă cererea reală e mai mică, pierderea e limitată; dacă e cea crezută, raftul se golește la un preț ceva mai mare și profitul scade cu sub 1% pentru două tick-uri. De la primele vânzări cantitățile se calculează din curba măsurată (E12).

### 6.4 Verificări care rulează la fiecare decizie

1. Comenzile unei decizii sunt verificate pe rând față de sold înainte de trimitere; cele care nu mai încap sunt sărite și numărate (`actions_skipped`).
2. Soldul local se reconciliază cu `GET /teams/me` la reconectare, înaintea fiecărei oferte decisive și după orice scriere cu rezultat incert; la diferență, serverul are dreptate.
3. O comandă cu rezultat incert (cerere trimisă, răspuns pierdut) **nu se retrimite**: ar putea crea un al doilea contract plătit. Următorul eveniment `contracts` arată dacă există.
4. Cât timp imaginea contractelor este veche (stream întrerupt) nu se trimit nici comenzi, nici anulări; doar prețuri.

### 6.5 Ce nu este implementat

- Penalizarea de anulare nu este măsurată din rambursările primite; dacă organizatorii o ridică peste ~40%, rularea ar pierde bani până o oprim din configurare (`roll_contracts = false`).
- Lungimea contractelor nu ține cont de riscul de coadă: un contract lung prins în coadă costă 20% din toată valoarea lui la anulare.
- Valoarea în credite a unui magazin nu intră în plafonul de licitație; plafonul este o cotă din numerar. Lungimea jocului, necunoscută în timpul licitației, ar fi necesară pentru o evaluare în credite.
5. Urmărirea profitului pe magazin și pe tick, ca să detectăm rapid un magazin care pierde bani.
