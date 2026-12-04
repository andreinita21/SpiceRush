# Benchmark-uri

Toate cifrele de aici vin din turnee rulate în simulatorul local ([SIMULATION.md](SIMULATION.md)), cu comenzile indicate. Sunt comparații între variante ale strategiei noastre pe **aceleași jocuri**, împotriva celor 22 de adversari scriși de noi. Nu sunt o predicție pentru concurs.

## Cum se citesc tabelele

| Coloană | Înseamnă |
|---|---|
| `win`, `top 3`, `finalist` | în câte jocuri botul a terminat pe locul 1, în primii 3, în primii 7 (câți merg la pitch) |
| `DNQ` | în câte jocuri a rămas fără magazin |
| `rank mean`, `median` | locul mediu și median, din 21 de echipe (în `randomized`: 3–30) |
| `percentile` | locul adus la scara 0–1 (1 = primul), comparabil între jocuri cu număr diferit de echipe |
| `net worth / budget` | scorul final împărțit la bugetul inițial; `±` este intervalul de 95% al mediei; `worst` este cel mai slab joc |
| `portfolio` | clienții obținuți la licitație față de o împărțire egală (1,0 = partea echitabilă) |
| `profit / customer-tick` | profitul din operare pe client și pe tick (fără plata magazinelor) |
| `paid` | cât din buget s-a dus pe magazine |
| `rejected`, `errors` | acțiuni refuzate de reguli și excepții ale strategiei, însumate pe toate jocurile |
| `p95 ms`, `max ms` | timpul unei decizii |

„Serie” înseamnă trei jocuri la rând cu aceleași echipe, clasate ca în concurs: întâi echipele clasificate în toate rundele, apoi după scorul total.

Comparațiile pereche („Paired comparison”) spun în câte jocuri o variantă a ieșit mai bine sau mai rău decât referința **în exact același joc** și cu cât, în medie.

<!-- RESULTS -->
