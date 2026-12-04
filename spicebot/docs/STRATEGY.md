# Strategie — observații din Faza 1

**Statut:** strategia principală nu este aleasă. Există o strategie de bază (secțiunea 5). Sunt oportunitățile și riscurile identificate din reguli, cu ce le susține și ce mai trebuie validat. Strategia principală se alege în Faza 4, după comparații în simulator față de un baseline.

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

## 5. Strategia de bază (implementată)

`strategy/baseline.py` este reperul față de care se măsoară orice îmbunătățire și varianta de rezervă. Toți parametrii ei sunt în `[strategy.baseline]` din `config/defaults.toml`; valorile de acolo sunt puncte de plecare necalibrate.

| Decizie | Ce face | Ce nu face încă |
|---|---|---|
| Licitație | Licitează doar în ultima fereastră a rundei; plafon ca fracție din banii disponibili după rezerva de lucru; ocolește magazinele mult sub cel mai bun rămas; ridică plafonul când riscă să rămână fără magazin | Nu estimează valoarea în credite a unui magazin; nu folosește durata jocului; fără hartă cu geometrie, cumpără primele magazine acceptabile care apar |
| Preț | La fiecare tick, prețul care maximizează profitul tick-ului pentru stocul care va fi pe raft; raft gol înseamnă preț peste cel de rezervă | Nu investește în rating; nu reacționează la prețurile rivalilor |
| Aprovizionare | Ține livrările la nivelul vânzărilor așteptate, recomandă cu două tick-uri înainte de expirare, împarte comanda pe furnizori în cota proporțională, anulează ce stă în coadă sau depășește clar cererea | Nu anulează cu un tick înainte de expirare; nu planifică reînnoirea la același furnizor plin; nu estimează parametrii ascunși |

Rezultate măsurate până acum (E7, E8): fără acțiuni respinse, fără termene ratate, risipă sub 0,2%, profit de 90–140 de mii pe echipă în 50 de tick-uri împotriva propriilor copii și scoruri de 344–448 de mii împotriva boților de referință. Nu există încă nicio măsurătoare împotriva unor adversari competenți.

## 6. Abordări de evaluat în Faza 4

| Componentă | Candidat principal | De ce | Alternativă de comparat |
|---|---|---|---|
| Preț și aprovizionare pe tick | Optimizare directă pe modelul exact al tick-ului | Vânzările sunt deterministe; căutarea pe o grilă de prețuri întregi e ieftină. | Reguli fixe (baseline). |
| Traiectoria prețului pe orizont | Căutare pe orizont cu modelul de rating și cu ipoteze despre rivali | Ratingul este o stare care se acumulează. | Preț miop (baseline). |
| Licitație | Evaluare a magazinului prin model + valoare de opțiune asupra rundelor rămase | Avem mai multe șanse la un bun cu cerere de două unități. | Fracție fixă din buget (baseline). |
| Modelarea adversarilor | Estimatori simpli, actualizați la fiecare tick, din date publice | Datele sunt puține și structura e cunoscută. | Fără modelare (baseline). |
| Reglarea parametrilor strategiei | Căutare aleatoare sau evolutivă în simulator | Simulatorul e exact și rapid. | Valori alese manual. |

Nu propunem învățare prin întărire sau rețele neuronale: regulile sunt cunoscute exact, timpul e scurt, iar un model analitic verificabil e mai ușor de apărat și la pitch.
