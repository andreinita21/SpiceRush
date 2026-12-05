# Strategie

**Statut:** din seara de 5 decembrie strategia folosită este `enhanced_v2`: magazinul descris aici (cel din `adaptive`, neschimbat) cu altă licitație, descrisă în [BOT_MODELS.md](BOT_MODELS.md), secțiunile 1.3 și 1.4 (E37–E39). Tot ce urmează despre licitație descrie `adaptive` (secțiunea 6), la care se revine cu `SPICEBOT_STRATEGY__NAME=adaptive` și care rămâne în uz pentru primul magazin în pericol și pentru hărțile fără zone publicate: strategia de bază plus adăugiri măsurate una câte una în simulator, pe aceleași jocuri. Strategia de bază (secțiunea 5) rămâne înghețată, ca reper și ca variantă de rezervă dacă cea nouă eșuează. Secțiunile 1–4 sunt analiza din Faza 1, pe care se sprijină restul.

Cifrele folosesc parametrii impliciți și harta Default: preț de rezervă ≈ 65,6; cost efectiv de aprovizionare ≈ 20,4 pe unitate. Sursa lor este studiul numeric E5 ([EXPERIMENTS.md](EXPERIMENTS.md)), care folosește formulele validate în E2. Cu alți parametri cifrele se schimbă, dar relațiile rămân.

## 1. Din ce se compune scorul

```
scor rundă = sold inițial − plătit la licitație + Σ_tick vânzări × (preț − cost efectiv) − pierderi (surplus, penalizări, contracte expirate)
```

Trei constatări fixează cadrul:

1. **Un magazin valorează mult mai mult decât pare.** Într-o zonă de 335 de locuitori fără concurent, profitul la prețul optim este de circa 3.900 pe tick; cu patru magazine egale în zonă, circa 1.000 pe tick fiecare. Chiar și într-un joc de 50 de tick-uri un magazin produce 50–100 de mii, față de un sold inițial de 100 de mii.
2. **A nu avea magazin este cel mai prost rezultat posibil**, din cauza regulii DNQ din clasamentul combinat.
3. **Punctul de plecare al adversarilor este jos.** Botul de referință nemodificat termină cu 99.999 (E4). Orice echipă care doar îl repară parțial rămâne aproape de 100.000 pe rundă.

## 2. Regimuri pe care botul trebuie să le recunoască la rulare

| Dimensiune | Cum se detectează | Ce schimbă |
|---|---|---|
| Durata jocului | limita de durată a contractelor, la începutul PLAYING | Preț miop în jocuri scurte; investiție în rating în jocuri lungi. |
| Raritatea magazinelor | magazine rămase față de locurile libere ale celorlalte echipe | Licitație răbdătoare când sunt destule; ofertă agresivă când nu sunt. |
| Concurența pe zonă | proprietarii din `/game/state` și `zone-stats` | Monopol, duopol sau zonă aglomerată au prețuri optime diferite. |
| Tipul licitației | numărul de runde deschise simultan | Secvențial: valoare de opțiune; paralel: portofoliu ordonat. |
| Calitatea rivalilor | ratingul și venitul lor, tick cu tick | Rival fără stoc: preț de monopol; rival agresiv: apărarea ratingului. |
| Parametrii ascunși | propriile vânzări și variații de rating | Prețul de rezervă și cererea per client intră în toate calculele. |

## 3. Oportunități identificate

| # | Oportunitate | Bază | Efect estimat | Ce mai trebuie validat |
|---|---|---|---|---|
| S1 | **Magazin „închis” când raftul e gol**: preț peste cel de rezervă, ca să nu existe cerere neonorată. Obligatoriu la tick-ul 1, când nimeni nu poate avea stoc. | [EXP] E2 | Evită −0,04 rating pe tick fără stoc; +0,04 față de toți rivalii încă din primul tick. | Momentul comutării la prețul de vânzare înainte de tick-ul 2. |
| S2 | **Preț care golește exact stocul**: când stocul e sub cererea dispusă, urcăm prețul până când cererea egalează stocul. | [COD] formulele de cerere și onorare | Venit mai mare pe unitate și onorare 100% în loc de penalizare. | Interacțiunea cu componenta de preț a ratingului. |
| S3 | **Planificare exactă cu un tick înainte**: vânzările noastre sunt deterministe odată publicate ratingurile. | [EXP] E2 (model exact) | Comandăm exact cât vindem; fără surplus, fără rupturi de stoc. | — |
| S4 | **Monopol prin proprietate**: zone în care rămânem singurul magazin cu proprietar, inclusiv cumpărând ambele magazine dintr-o zonă cu doar două. | [COD] doar magazinele cu proprietar primesc clienți | De 2–4 ori profitul unui magazin dintr-o zonă disputată, fără război de prețuri. | Cât de des apar astfel de zone pe hărțile generate; riscul ca un rival să cumpere ulterior magazinul vecin. |
| S5 | **Ofertă în ultima fereastră de polling**: nu poate fi văzută înainte de închidere. | [COD], [EXP] local | Câștigăm la prețul nostru, nu după o escaladare. | Latența și ceasul în producție; comportamentul altor „lunetiști”. |
| S6 | **Evaluarea corectă a magazinelor**: populație accesibilă împărțită la concurența așteptată, înmulțită cu profitul pe client și cu tick-urile rămase. | [DED], E5 | Știm cât merită plătit; boții naivi oferă câțiva credite. | Modelul de concurență așteptată în licitația secvențială. |
| S7 | **Aprovizionare eficientă**: durata maximă pe care o permite bugetul, anulare cu un tick înainte de expirare, comenzi împărțite, primă mică de preț pentru prioritate la furnizorul ieftin, trimitere în prima clipă din PLAYING. | [COD], [EXP] E2 | Cost pe unitate cu 9–12% mai mic la durate scurte (D = 5: 1,13 față de 1,25); acces la furnizorul de 18 în loc de 24. | Golul de un tick la reînnoire și stocul-tampon necesar. |
| S8 | **Preț în funcție de orizont**: în jocuri lungi merită un preț mai mic la început (ratingul crește și aduce clienți), cu revenire spre prețul miop la final. | E5, tabelele 2 și 3 | În duopol cu rival la 43: preț optim 41 la 50 de tick-uri, 36 la 300, 33 la 600. | Traiectoria dinamică optimă; reacția rivalilor. |
| S9 | **Rival fără stoc**: nu există comparație de preț, iar ratingul lui cade singur. | E5, tabelul 4 | Preț de monopol în zonă; în 300 de tick-uri rivalul ajunge la rating 0,5. | Detectarea sigură din date publice. |
| S10 | **Citirea rivalilor din date publice**: sold, venit și scor per echipă, rating per magazin, capacitate folosită per furnizor. | [EXP] E2 | Estimăm prețurile și volumele rivalilor fără să le vedem. | Identificabilitatea când rivalul are mai multe magazine. |
| S11 | **Final de joc**: ultimele contracte se termină la un tick după final; prețul ultimelor tick-uri ignoră ratingul; stocul rămas e evaluat aproape de cost. | [COD], [EXP] E2 | Evită pierderea a 20% din contractele rămase și vinde stocul la preț plin. | Depinde de cunoașterea exactă a `playingTicks`. |
| S12 | **Învățare între runde**: prețurile de închidere la licitație, comportamentul fiecărei echipe, parametrii estimați. | [DOC] SL-25 | Runda 2 și 3 pornesc calibrate. | Dacă harta și setările rămân aceleași. |

## 4. Riscuri

| # | Risc | Gravitate | Atenuare prevăzută |
|---|---|---|---|
| K1 | Rundă fără magazin (DNQ) | Critică | Regulă de siguranță care depășește orice calcul de valoare când rundele rămase scad. |
| K2 | Oferta decisivă ajunge după termen | Mare | Marjă din latența măsurată; ofertă de rezervă mai devreme când magazinul e „obligatoriu”. |
| K3 | Parametri de concurs diferiți de cei locali | Mare | Fără constante în cod; estimare online; configurare externă. |
| K4 | Război de prețuri în jocuri lungi: la 4 magazine pe zonă și 1.800 de tick-uri prețul de echilibru coboară spre 25, aproape de cost (E5, tabelul 3) | Mare | Preferăm zonele cu puțină concurență; răspuns proporțional, nu escaladare; cost de aprovizionare minim ca avantaj structural. |
| K5 | Server lent sau lock aglomerat | Medie | Decizii legate de tick, timeout-uri, puține cereri, strategie de rezervă. |
| K6 | Supracomandă și marfă pierdută la livrare | Medie | Comenzi mici și dese, dimensionate pe vânzările prognozate. |
| K7 | Bani blocați în contracte care nu se activează | Medie | Anulare automată înainte de `endTick`; limită de expunere în coadă. |
| K8 | Pierderea streamului SSE sau un al doilea client cu aceeași cheie | Medie | Reconectare cu buget, trecere pe polling, regulă operațională. |
| K9 | Optimizare excesivă pe adversarii simulați | Medie | Randomizarea parametrilor și a adversarilor; scenarii de evaluare separate. |
| K10 | Timp insuficient până duminică | Mare | Ordine de priorități: robustețe, apoi licitație și aprovizionare, apoi optimizare. |

## 5. Strategia de bază (reper și rezervă)

`strategy/baseline.py` este reperul față de care se măsoară orice îmbunătățire și varianta de rezervă. Toți parametrii ei sunt în `[strategy.baseline]` din `config/defaults.toml`. Nu se mai modifică: orice schimbare de comportament se face în `adaptive`, ca reperul să rămână același.

| Decizie | Ce face | Ce nu face încă |
|---|---|---|
| Licitație | Licitează doar în ultima fereastră a rundei; plafon ca fracție din banii disponibili după rezerva de lucru; ocolește magazinele mult sub cel mai bun rămas; ridică plafonul când riscă să rămână fără magazin | Nu estimează valoarea în credite a unui magazin; nu folosește durata jocului; fără hartă cu geometrie, cumpără primele magazine acceptabile care apar |
| Preț | La fiecare tick, prețul care maximizează profitul tick-ului pentru stocul care va fi pe raft; raft gol înseamnă preț peste cel de rezervă | Nu investește în rating; nu reacționează la prețurile rivalilor |
| Aprovizionare | Ține livrările la nivelul vânzărilor așteptate, recomandă cu două tick-uri înainte de expirare, împarte comanda pe furnizori în cota proporțională, anulează ce stă în coadă sau depășește clar cererea | Nu anulează cu un tick înainte de expirare; nu planifică reînnoirea la același furnizor plin; nu estimează parametrii ascunși |

Rezultate măsurate: fără acțiuni respinse și fără termene ratate pe serverul local (E7, E8); în simulator, împotriva celor 22 de adversari, câștigă mai ales prin alegerea magazinelor la licitație (E11). Slăbiciunile găsite: vinde zero sau comandă dublu când parametrii ascunși diferă de cei crezuți (E12), rămâne fără magazin în o cincime din jocurile cu penurie și adversari care joacă la fel (E13), nu poate licita când marfa e scumpă față de buget (E13).

## 6. Strategia folosită: `adaptive`

`strategy/adaptive.py` moștenește strategia de bază și îi schimbă comportamentul doar prin adăugirile de mai jos. Fiecare are un comutator în `[strategy.adaptive]`; cu toate oprite, botul joacă identic cu cel de bază (există un test pentru asta). Cifrele complete, pe familii de scenarii, sunt în [BENCHMARKS.md](BENCHMARKS.md): B1 compară strategia cu cea de bază (mai bună în 279 din 360 de jocuri, în medie cu 4,6 bugete și 3 locuri), B2 oprește pe rând fiecare adăugire, B4 o încearcă la altă scară a economiei, iar B3 o evaluează pe jocuri, scenarii și adversari nefolosiți la dezvoltare.

| Adăugire | Ce face | De ce | Comutator | Dovadă |
|---|---|---|---|---|
| Învățarea cererii | Prețurile de început sunt prudente și diferite între magazine; din vânzările proprii se măsoară cererea per client și prețul de rezervare, care înlocuiesc valorile crezute | Parametrii nu sunt expuși de API și pot diferi de cei impliciți; cu valori greșite botul de bază vinde zero | `learn_demand` | E12: 94–99% din profitul unui bot care știe adevărul. B2: fără ea −0,91 ± 0,66 bugete; în `misbelief`, primii 7 scade de la 100% la 58% |
| Magazine nevăzute încă | Când serverul nu spune ce magazine servește fiecare zonă, estimează câți vecini mai urmează să apară în fiecare zonă și îi pune la socoteală. Pe serverul actual nu mai e nevoie: harta completă vine în `GET /game/state` (E28) | Altfel, la începutul licitației orice magazin pare un monopol | `estimate_unseen_stores`, `unseen_store_threshold` | E18. B2: fără ea, în `blind`, primii 7 scade de la 92% la 21% |
| Alegerea și prețul magazinelor | Licitează doar pe magazine apropiate de cel mai bun încă disponibil (prag 0,85), cât timp urmează destule magazine față de locurile libere ale tuturor; țintește peste prețurile la care rivalii au câștigat recent runde în ultima clipă | Portofoliul explică cea mai mare parte din rezultat (E11); cu o ofertă de câteva sute de credite pierdeam magazinele bune | `min_quality`, `quality_slack_full`, `snipe_markup`, `snipe_memory` | E19. B2: cu pragul vechi −2,31 ± 0,92 bugete; fără prețurile învățate −1,05 ± 0,94 |
| Preț pentru rating | Alege prețul care maximizează profitul tick-ului plus valoarea estimată a schimbării de rating până la sfârșitul jocului; prețul rivalilor se deduce din mișcarea propriului rating | Un preț sub media zonei crește ratingul, deci cota de clienți pentru tot restul jocului | `rating_weight`, `rival_price_memory`, `min_margin`, `assumed_ticks` | E16: aproape tot câștigul e în jocurile lungi; rezultat plat pentru ponderi între 0,25 și 1. B2: fără el −0,67 ± 0,33 |
| Rularea contractelor | Înlocuiește fiecare contract cu două tick-uri înainte de sfârșit și îl anulează cu un tick înainte, după ce înlocuitorul livrează | Rambursarea pentru două tick-uri valorează mai mult decât ultima livrare | `roll_contracts`, `min_roll_duration`, `contract_budget`, `roll_budget_share` | E16: +12,6% la 50 de tick-uri. B2: fără ea −0,54 ± 0,30, mai slab în 108 din 120 de jocuri |
| Lungimea contractului după numerar | Contracte mai scurte pentru toată cantitatea, când banii nu ajung pentru cele lungi | Rafturi pline din primele tick-uri | `cash_aware_duration` | B2: fără ea −0,43 ± 0,21 (efectul a apărut după ce licitația a început să coste mai mult; în E16 nu se distingea de zgomot) |
| Plafoane de ofertă de 60% | Plafonul unei oferte este 60% din numerarul rămas după rezerva de lucru, atât pentru primul magazin, cât și pentru următoarele (strategia de bază: 35% și 25%), înmulțit cu calitatea magazinului. Suma oferită se calculează la fel: un pas peste ce plătesc rivalii | Un client aduce circa 10 credite pe tick, deci într-un joc de sute de tick-uri tot bugetul valorează cât câțiva clienți, iar banii rămași după licitație nu mai cumpără nimic. Cu plafoanele vechi botul pierdea magazinele mari la diferențe mici: pe serverul real, 94% din diferența față de cel mai bun rival venea din numărul de clienți, nu din operare (E31) | `share_first`, `share_next` (repetate în `[strategy.adaptive]`) | E32 (dueluri pe aceleași jocuri): neutru la 50 de tick-uri (+3% ± 4%), +11% ± 6% la 150, +20% ± 6% la 300, loc mediu 6,8 → 3,5 la 1.800. E34 (serverul real, 29 de jocuri față de 29): primii 7 în 90% din jocuri față de 55%. La licitația paralelă câștigul din simulator nu s-a văzut pe serverul real |
| Plafon de valoare la licitație | Nu oferă pentru un magazin mai mult de un sfert din profitul pe care îl estimează că îl aduce până la sfârșitul jocului (clienți așteptați × profit maxim per client și tick × lungimea jocului, asumată cât timp nu e cunoscută). Nu se aplică primului magazin când magazinele nu ajung pentru toți | Cotele din numerar presupun că un magazin aduce de multe ori bugetul. Unde marfa e ieftină, piața mică sau jocul scurt, nu e așa, iar botul plătea mai mult decât recupera | `value_bid_share`, `assumed_ticks` | E22, B4: în trei familii la altă scară, primii 7 urcă de la 70% la 86% din jocuri și de la 73% la 100% din serii; în piața mică, rangul mediu de la 9,2 la 4,6. Pe familiile obișnuite nu se atinge (B2: 119 din 120 de jocuri identice) |
| Niciodată fără magazin | Rezerva de capital de lucru este plafonată, ca să nu blocheze ofertele; pragul de calitate dispare când magazinele abia ajung; plafonul urcă odată cu penuria (regula strategiei de bază). În ultimele runde, sau mai devreme dacă magazinele se vând toate peste limita noastră și rundele rămase sunt puține față de echipele care rămân pe dinafară, oferta urmează prețurile la care s-au vândut ultimele magazine și, la nevoie, trece de orice rezervă, până la tot numerarul. Nicio ofertă nu depășește ce poate plăti cel mai bogat rival care mai are loc de un magazin. La licitația paralelă, o ofertă mică de siguranță pe a doua alegere | DNQ într-o rundă ne pune sub toate echipele clasificate în toate rundele, oricare ar fi scorurile | `max_reserve_share`, `quality_slack_full`, `first_store_protection`, `first_store_confidence`, `last_resort_reserve_share`, `bootstrap_reserve_share`, `first_store_all_in`, `parallel_safety_bids`, `cap_at_rival_cash`; opțional `first_store_cover`, `loss_escalation` | E13, E20: 0 DNQ pe adversarii de dezvoltare. E24: contra unor licitatori mai agresivi, vechea protecție ceda (fără magazin în 29 din 30 de jocuri într-o piață aglomerată). E25, B5 (jocuri noi): contra adversarilor de evaluare, fără magazin în 3 din 720 de jocuri, față de 40 din 720; în piața aglomerată 0 din 30, față de 26 din 30. Fără limita după soldul rivalilor, cu 0,60 ± 0,25 locuri mai jos (în `scarce`: rang 13,1 în loc de 6,4). **Costuri măsurate:** la penurie cu licitație paralelă plătește 90% din buget și e în primii 7 în 30% din jocuri, față de 60% (dar fără 7 jocuri din 30 fără magazin); în piața aglomerată contra adversarilor de dezvoltare, rang 3,6 față de 2,9; un joc din 720 terminat cu scor zero după ce a dat tot numerarul |
| Garda de stoc la prețul pentru rating | Un preț coborât pentru rating nu trece sub cel la care cererea ar depăși marfa de pe raft | Sub acel preț vindem aceeași marfă mai ieftin și lăsăm clienți neserviți, ceea ce scade ratingul pe care voiam să-l creștem; cât de mult depinde de setări nepublicate | `rating_within_stock` | E24: un joc terminat cu 207 credite; același joc, cu garda: locul 1 (date de dezvoltare). B5 (jocuri noi): **fără efect măsurabil**; fără ea botul iese mai bine în 118 jocuri și mai slab în 102 din 1.440. Situația pentru care a fost făcută nu a apărut în acele jocuri |
| Lungimea contractului după marjă | Dintre lungimile pe care le permite numerarul, o alege pe cea la care unitățile plătibile × ce rămâne din prețul maxim după costul lor este cel mai mare | Un contract scurt cumpără mai multe unități, dar fiecare costă mai mult; unde clienții plătesc doar puțin peste prețul furnizorului, contractele de 3 tick-uri pierd bani | `margin_aware_duration`, `cash_aware_duration` | E24, E25. B5 (jocuri noi): efect mic, în aceeași direcție în toate cele patru combinații; fără ea botul iese mai slab în 226 de jocuri și mai bine în 151 din 1.440, cu diferență de rang sub 0,05 locuri |
| Mai multe runde deschise deodată | Oferta decisivă merge la cel mai bun magazin al lotului; un vecin cu ofertant vizibil contează drept concurent; o ofertă timpurie pentru al doilea magazin | În `ZONE_PARALLEL` încape o singură ofertă în ultima clipă | `parallel_select` | **Fără efect măsurabil în simulator** (B2: +0,06 ± 0,38). Rămâne pornită pentru că este calea rulată pe serverul real (E14) și alege runda determinist, nu după ordinea sosirii evenimentelor |

### Cum decide, pe scurt

**Licitație.** Pentru fiecare magazin scos la licitație calculează *atractivitatea*: populația zonelor lui împărțită la numărul de magazine care vor avea proprietar acolo (cele deja vândute, plus cele încă nelicitate sau încă nevăzute, ponderate cu șansa de a fi cumpărate). Licitează doar în ultima fereastră de polling a rundei, când oferta nu mai poate fi contracarată, și doar pe magazinele apropiate de cel mai bun încă disponibil. Cât de pretențios este depinde de ce se vede: cât timp urmează mai multe magazine decât locuri libere (ale noastre și ale rivalilor), așteaptă; când raportul se apropie de unu, ia ce apare, pentru că un loc gol nu produce nimic.

Suma licitată pornește de la un pas peste oferta vizibilă. Dacă rundele recente s-au închis peste ce se vedea la apelul final (adică altcineva a câștigat în ultima clipă), țintește peste acele prețuri, fără să depășească plafonul. Plafonul este cel mai mic dintre două: o cotă din numerarul rămas după rezerva de lucru, înmulțită cu calitatea magazinului, și un sfert din profitul estimat al magazinului pe tot jocul. Al doilea contează doar unde magazinele aduc puțin față de buget.

Excepția la amândouă este primul magazin când un DNQ este posibil. Până aproape de sfârșit botul rămâne răbdător: rivalii care plătesc mai mult decât el iau câte un magazin și nu mai licitează, iar dacă după ei prețurile scad, așteptarea e calea ieftină. Răbdarea se termină în ultimele trei runde ale licitației, sau mai devreme dacă rundele care mai urmează, minus echipele care rămân sigur fără magazin, sunt mai puține de trei și toate magazinele vândute de curând au costat peste tot ce era dispus să plătească. Din acel moment oferă prețul care, judecat după ultimele vânzări, îi lasă cel mult 1% șansă să nu câștige niciuna din rundele pe care mai poate conta, până la tot numerarul minus 10%. Dacă magazinele se vând peste atât, în ultimele runde rezervele cad: tot numerarul minus 2%, cu oferta trimisă la deschiderea rundei, pentru că la sume egale câștigă prima sosită și nu mai e nimic de ascuns. Dacă și atât a fost bătut, oferă tot.

Peste toate acestea stă o limită care nu depinde de nicio estimare: nicio ofertă nu trece de soldul celui mai bogat rival care mai are loc de un magazin, plus un credit. Soldurile sunt publice în clasament, iar o asemenea ofertă nu poate fi bătută.

De ce așteptarea dă rezultate: spre sfârșitul licitației rivalii și-au umplut locurile, prețurile scad și se știe deja ce vecini au rămas nevânduți, deci care magazine au zona doar pentru ele.

**Preț.** Vânzările tick-ului următor sunt determinate de ratingurile deja publicate, de prețul nostru și de stoc, deci prețul se alege printr-o căutare exactă pe prețuri întregi. Cu raft plin: prețul care maximizează profitul plus valoarea ratingului. Cu marfă puțină: prețul la care cererea egalează stocul. Cu raft gol: un preț peste cel de rezervare, la care nimeni nu vrea să cumpere, deci nu există cerere neservită și ratingul nu este penalizat.

**Aprovizionare.** Livrările se țin la nivelul vânzărilor planificate, cu un mic tampon doar cât raftul e sub țintă. Comenzile se împart pe furnizorii care au loc acum; contractele se rulează; surplusul și contractele blocate în coadă se anulează.

### Ce citește despre rivali

- **Prețul lor efectiv**, pentru fiecare magazin al nostru care are concurenți: prețul care explică cel mai bine cum s-a mișcat ratingul nostru la ultimul tick (termenul de preț din formula ratingului depinde de media ponderată a zonei). Estimarea se netezește în timp.
- **Concurența la licitație**: fiecare ofertă decisivă pierdută este dovada că și alții licitează în ultima clipă. Prețurile la care s-au închis ultimele runde spun cât plătesc rivalii acum, iar numărul de echipe fără magazin față de magazinele rămase spune câte vor rămâne sigur pe dinafară.
- **Cât mai pot plăti**: soldul fiecărei echipe, din clasament, citit înaintea fiecărei oferte decisive. Folosit doar dacă lista e completă și arată corect soldul nostru.
- **Cererea totală la furnizori**: calculată din date publice (cine deține ce, cu ce rating), ca să nu ne înghesuim la furnizorul pe care îl va umple toată piața.

Nu modelează individual fiecare echipă și nu prezice ofertele lor.

## 7. Ce rămâne de evaluat

| Idee | De ce ar conta | De ce nu e făcută |
|---|---|---|
| Licitație care evaluează fiecare magazin după clienții pe care îi adaugă, după ce rivalii își umplu locurile (`arena/prototypes.py`, `prize_auction`) | Peste plafoanele de 60%: +11% ± 7% la 300 de tick-uri, +12% ± 5% pe harta cu magazine puține, +15% ± 6% cu copii ale botului în câmp; nimic în plus la 1.800 (E32, E33) | Este o schimbare de cod în licitație, măsurată o singură zi; pe serverul real a jucat doar alături de alte două variante ale noastre. Rămâne prototip până la o decizie. Din 5 decembrie este și licitația secvențială a strategiei `enhanced_v2` (E37; [BOT_MODELS.md](BOT_MODELS.md)) |
| Licitația paralelă (`ZONE_PARALLEL`) | Este formatul în care botul rămâne la mijlocul clasamentului pe serverul real (locuri 8, 9, 16, 3 și, cu plafoanele de 60%, 7, 5, 15, 16) | În `adaptive` nu a fost reproiectată; modelul ei din simulator a arătat un câștig care nu s-a confirmat pe server (E34). Strategia `enhanced_v2` are logică proprie pentru ea: pe serverul real, locul 4,0 în 20 de meciuri, față de 9,7 pentru `adaptive` din aceleași meciuri (E37). Din seara de 5 decembrie este strategia folosită (E39); nu a fost încercată contra unor rivali care conduc mai multe runde ale unui lot (E36) |
| Lungimea jocului în valoarea magazinului | Plafonul de valoare folosește o lungime asumată (150 de tick-uri) cât timp cea reală nu e cunoscută; în jocurile de 300 de tick-uri la scară mică, asta costă victorii (E22) | Lungimea nu este publicată în timpul licitației (O1); după prima rundă se poate seta de mână |
| Pierderea de marfă în piețe foarte mici | În `tiny-market` se pierde la raft aproximativ 8% din marfă, față de sub 1% la cei mai buni adversari (E22) | Apare doar când un magazin vinde câteva unități pe tick; repararea ar schimba și strategia de bază, care e reperul |
| Memorie între runde (lungimea jocului, parametrii măsurați) | Runda 1 ne spune ce nu spune API-ul | Organizatorii pot schimba setările între runde; trebuie făcută ca punct de plecare verificat, nu ca certitudine |
| Măsurarea penalizării de anulare și a parametrilor de rating | Rularea contractelor și valoarea ratingului depind de ele | Efect mic în intervalul ±40% testat |
| Reacție la războaie de preț | Dacă mai multe echipe coboară prețul pentru rating, marjele scad pentru toți | În familiile `mirror` și `selfplay` nu am măsurat pierderi față de strategia de bază |
| Sfârșitul jocului cu lungime doar estimată | Ultimele contracte pot depăși finalul (pierdere de 20% din ce rămâne) | Câteva mii de credite la un scor de sute de mii |

## 8. Abordări luate în calcul

Brieful cere evaluarea mai multor familii de metode. Ce s-a folosit, ce a fost măsurat ca adversar și ce a fost respins fără măsurare:

| Abordare | Stare | Unde sau de ce |
|---|---|---|
| Reguli și euristici | Folosită | Alegerea magazinelor, aprovizionarea, protecția la DNQ. Fiecare regulă are comutator și măsurătoare (B2) |
| Optimizare exactă | Folosită | Prețul fiecărui tick: căutare exhaustivă pe prețuri întregi, cu modelul exact al serverului (`strategy/forecast.py`) |
| Model analitic | Folosit | Curba liniară a cererii dă în formă închisă profitul maxim per client, valoarea unui magazin și rezerva de lucru |
| Estimare statistică din date proprii | Folosită | Curba cererii din vânzări (regresie ponderată, cu observații cenzurate când raftul se golește); prețul rivalilor din mișcarea ratingului |
| Teoria jocurilor | Folosită ca raționament | Licitație cu primul preț: oferta care nu mai poate fi contracarată; obiectiv lexicografic (întâi fără DNQ, apoi scor); împărțirea zonei cu proprietarii așteptați |
| Modelarea adversarilor | Folosită, la nivel agregat | Prețul efectiv al rivalilor per magazin, prețurile câștigătoare din ultima clipă, cererea totală la furnizori. Fără model per echipă |
| Greedy | Folosit | Împărțirea comenzii pe furnizori, de la cel mai ieftin, cu plafon pe cota proprie |
| Monte Carlo | Măsurat ca adversar și ca metodă de evaluare | `monte_carlo_planner` licitează din scenarii simulate; în B1 termină sub strategia noastră. Turneele sunt ele însele eșantionare Monte Carlo a condițiilor de joc |
| Optimizare cu orizont de câteva tick-uri | Măsurată ca adversar | `lookahead_optimizer`: în B1 este cel mai bun dintre adversari, sub strategia noastră; în piața mică din E22 ne depășește |
| Estimare bayesiană | Măsurată ca adversar | `bayesian_estimator`; estimatorul nostru folosește cele mai mici pătrate cu margini active, mai ușor de verificat |
| Programare liniară sau întreagă | Nefolosită | Împărțirea pe furnizori este o problemă mică, rezolvată greedy; nu justifică un solver ca dependență |
| Programare dinamică | Nefolosită | Deciziile unui tick depind de starea publicată, nu de un plan pe multe tick-uri; contractele se rulează după o regulă cu formă închisă |
| MCTS | Nefolosit | Mutări simultane, douăzeci de adversari, informație ascunsă; arborele nu are o formă utilă |
| Învățare automată, învățare prin întărire | Nefolosite | Regulile sunt cunoscute exact, nu există date despre adversarii reali, iar un model analitic verificabil e mai ușor de apărat la pitch |
| Algoritmi evolutivi pentru parametri | Nefolosiți | Parametrii s-au calibrat prin comparații pereche pe aceleași jocuri (E16, E19, E22), câte unul, ca fiecare valoare să aibă o explicație; o căutare automată peste toți s-ar fi potrivit pe adversarii scriși de noi |
| Hibrid | Folosit | Strategia de bază plus adăugiri, cu strategia de bază ca rezervă la orice excepție |
