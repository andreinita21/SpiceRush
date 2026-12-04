# Strategie

**Statut:** strategia folosită este `adaptive` (secțiunea 6): strategia de bază plus adăugiri măsurate una câte una în simulator, pe aceleași jocuri. Strategia de bază (secțiunea 5) rămâne înghețată, ca reper și ca variantă de rezervă dacă cea nouă eșuează. Secțiunile 1–4 sunt analiza din Faza 1, pe care se sprijină restul.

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

`strategy/adaptive.py` moștenește strategia de bază și îi schimbă comportamentul doar prin adăugirile de mai jos. Fiecare are un comutator în `[strategy.adaptive]`; cu toate oprite, botul joacă identic cu cel de bază (există un test pentru asta). Cifrele complete, pe familii de scenarii, sunt în [BENCHMARKS.md](BENCHMARKS.md).

| Adăugire | Ce face | De ce | Comutator | Dovadă |
|---|---|---|---|---|
| Învățarea cererii | Prețurile de început sunt prudente și diferite între magazine; din vânzările proprii se măsoară cererea per client și prețul de rezervare, care înlocuiesc valorile crezute | Parametrii nu sunt expuși de API și pot diferi de cei impliciți; cu valori greșite botul de bază vinde zero | `learn_demand` | E12: 94–99% din profitul unui bot care știe adevărul; costă 0,2% când valorile implicite sunt corecte |
| Niciodată fără magazin | Plafonul pentru primul magazin urcă odată cu penuria; oferta urcă doar când ofertele noastre pierd; tot bugetul (minus o rezervă de ultimă instanță) când rămân mai puține magazine decât echipe fără magazin | DNQ într-o rundă ne pune sub toate echipele clasificate | `first_store_cover`, `loss_escalation`, `max_reserve_share`, `last_resort_reserve_share` | E13: 21% → 0% DNQ în scenariul cel mai greu; 0 din 240 de jocuri |
| Rularea contractelor | Înlocuiește fiecare contract cu două tick-uri înainte de sfârșit și îl anulează cu un tick înainte, după ce înlocuitorul livrează | Rambursarea pentru două tick-uri valorează mai mult decât ultima livrare | `roll_contracts`, `min_roll_duration` | +15% profit pe aceeași hartă la 50 de tick-uri; câștigul scade cu lungimea jocului |
| Lungimea contractului după numerar | Contracte mai scurte pentru toată cantitatea, când banii nu ajung pentru cele lungi | Rafturi pline din primele tick-uri | `cash_aware_duration` | efect mic și nesemnificativ statistic în turnee; păstrat pentru că ajută când numerarul e puțin (după o licitație scumpă) |
| Preț pentru rating | Alege prețul care maximizează profitul tick-ului plus valoarea estimată a schimbării de rating până la sfârșitul jocului; prețul rivalilor se deduce din mișcarea propriului rating | Un preț sub media zonei crește ratingul, deci cota de clienți pentru tot restul jocului | `rating_weight`, `rival_price_memory`, `min_margin`, `assumed_ticks` | +6% avere netă în medie, +10% la 600 de tick-uri; rezultatul e aproape același pentru ponderi între 0,25 și 1 |
| Magazine nevăzute încă | Fără geometria hărții, estimează câți vecini mai urmează să apară în fiecare zonă și îi pune la socoteală | Altfel, la începutul licitației orice magazin pare un monopol | `estimate_unseen_stores`, `unseen_store_threshold` | E18: portofoliu 0,88 → 1,30, primii 7 de la 38% la 92% |
| Mai multe runde deschise deodată | Oferta decisivă merge la cel mai bun magazin al lotului; un vecin cu ofertant vizibil contează drept concurent; o ofertă timpurie pentru al doilea magazin | În `ZONE_PARALLEL` încape o singură ofertă în ultima clipă | `parallel_select` | familiile `organizers-parallel` și `scarce-parallel` |

### Cum decide, pe scurt

**Licitație.** Pentru fiecare magazin scos la licitație calculează *atractivitatea*: populația zonelor lui împărțită la numărul de magazine care vor avea proprietar acolo (cele deja vândute, plus cele încă nelicitate, ponderate cu șansa de a fi cumpărate). Licitează doar pe magazinele apropiate de cel mai bun încă disponibil (`min_quality`) și doar în ultima fereastră de polling a rundei, când oferta nu mai poate fi contracarată. Excepția este primul magazin în condiții de penurie (tabelul de mai sus).

**Preț.** Vânzările tick-ului următor sunt determinate de ratingurile deja publicate, de prețul nostru și de stoc, deci prețul se alege printr-o căutare exactă pe prețuri întregi. Cu raft plin: prețul care maximizează profitul plus valoarea ratingului. Cu marfă puțină: prețul la care cererea egalează stocul. Cu raft gol: un preț peste cel de rezervare, la care nimeni nu vrea să cumpere, deci nu există cerere neservită și ratingul nu este penalizat.

**Aprovizionare.** Livrările se țin la nivelul vânzărilor planificate, cu un mic tampon doar cât raftul e sub țintă. Comenzile se împart pe furnizorii care au loc acum; contractele se rulează; surplusul și contractele blocate în coadă se anulează.

### Ce citește despre rivali

- **Prețul lor efectiv**, pentru fiecare magazin al nostru care are concurenți: prețul care explică cel mai bine cum s-a mișcat ratingul nostru la ultimul tick (termenul de preț din formula ratingului depinde de media ponderată a zonei). Estimarea se netezește în timp.
- **Concurența la licitație**: fiecare ofertă decisivă pierdută este dovada că și alții licitează în ultima clipă; contează doar când magazinele sunt puține.
- **Cererea totală la furnizori**: calculată din date publice (cine deține ce, cu ce rating), ca să nu ne înghesuim la furnizorul pe care îl va umple toată piața.

Nu modelează individual fiecare echipă și nu prezice ofertele lor.

## 7. Ce rămâne de evaluat

| Idee | De ce ar conta | De ce nu e făcută |
|---|---|---|
| Plafon de licitație în credite (valoarea magazinului × lungimea jocului) | Soldul necheltuit valorează puțin la final, iar magazinele mai bune mult | Lungimea jocului nu este cunoscută în timpul licitației; calibrarea cotelor și a pragului de calitate dă deja cea mai mare parte din câștig |
| Memorie între runde (lungimea jocului, parametrii măsurați) | Runda 1 ne spune ce nu spune API-ul | Organizatorii pot schimba setările între runde; trebuie făcută ca punct de plecare verificat, nu ca certitudine |
| Măsurarea penalizării de anulare și a parametrilor de rating | Rularea contractelor și valoarea ratingului depind de ele | Efect mic în intervalul ±40% testat |
| Reacție la războaie de preț | Dacă mai multe echipe coboară prețul pentru rating, marjele scad pentru toți | În familiile `mirror` și `selfplay` nu am măsurat pierderi față de strategia de bază |
| Sfârșitul jocului cu lungime doar estimată | Ultimele contracte pot depăși finalul (pierdere de 20% din ce rămâne) | Câteva mii de credite la un scor de sute de mii |

Nu propunem învățare prin întărire sau rețele neuronale: regulile sunt cunoscute exact, timpul e scurt, iar un model analitic verificabil e mai ușor de apărat și la pitch.
