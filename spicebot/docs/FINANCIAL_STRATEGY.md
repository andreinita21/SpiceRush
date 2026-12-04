# Mecanica financiară — constatări din Faza 1

**Statut:** mecanica banilor este confirmată din cod și experimente (vezi [GAME_RULES.md](GAME_RULES.md)). Regulile de alocare a bugetului se proiectează în Faza 4 și vor fi calculate la rulare, nu fixate. Cifrele de aici sunt exemple cu parametrii impliciți.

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

## 6. Verificări financiare prevăzute

De implementat în Fazele 2–4, toate calculate din starea serverului:

1. Nicio cerere de contract sau ofertă care depășește soldul confirmat minus rezerva de lucru.
2. Reconcilierea soldului local cu `GET /teams/me` și cu clasamentul după fiecare tick; la diferență, serverul are dreptate.
3. Limită de expunere în contracte QUEUED și anulare automată înainte de `endTick`.
4. Simularea tick-ului următor cu modelul exact înainte de a trimite comenzile.
5. Urmărirea profitului pe magazin și pe tick, ca să detectăm rapid un magazin care pierde bani.
