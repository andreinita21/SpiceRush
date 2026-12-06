# E50: `apex_444` contra părinților lui, pe aceleași jocuri

Mac mini, 6 decembrie 2026, `experiments/e50_batch.sh 10 30 all`: 30 de jocuri pereche pe celulă, 500 de tick-uri, sămânța `e50`.
A = părintele, B = `apex_444`. „B față de A": diferența medie pe aceleași jocuri, cu intervalul de 95%.

| Celulă | A | Teren | Hartă | Licitație | Loc | Scor | Clienți | B mai bun / A mai bun |
|---|---|---|---|---|---|---|---|---|
| seq_g7_apex | apex_predator | real20b (clonele jocului 7) | sunday40 | secvențial | -0,97 ± 0,65 | +9,6% ± 5,9% | +38 ± 23 | 22 / 8 |
| seq_g20_apex | apex_predator | realg20 (clonele jocului 20) | practice20 | secvențial | +0,17 ± 1,24 | +3,1% ± 6,1% | +7 ± 26 | 17 / 13 |
| seq_obs_apex | apex_predator | observed19 | sunday40 | secvențial | -0,27 ± 0,50 | +1,9% ± 3,6% | +2 ± 23 | 16 / 14 |
| seq_s19_apex | apex_predator | strong19 | generată | secvențial | -0,33 ± 0,85 | +2,6% ± 4,2% | +12 ± 15 | 18 / 12 |
| seq_inv_apex | apex_predator | investors19 | sunday40 | secvențial | +0,00 ± 0,19 | +0,3% ± 1,0% | -4 ± 12 | 17 / 13 |
| seq_g17_apex | apex_predator | real17 (clonele jocului 17) | practice17 | secvențial | -0,10 ± 0,39 | +2,5% ± 3,2% | +13 ± 20 | 21 / 9 |
| seq_g7_444 | 4:44_comeback | real20b | sunday40 | secvențial | -0,40 ± 0,28 | +4,2% ± 0,8% | 0 | 29 / 1 |
| seq_g20_444 | 4:44_comeback | realg20 | practice20 | secvențial | -0,30 ± 0,46 | +2,8% ± 1,1% | 0 | 26 / 4 |
| seq_obs_444 | 4:44_comeback | observed19 | sunday40 | secvențial | -0,23 ± 0,15 | +3,4% ± 0,8% | 0 | 29 / 1 |
| seq_s19_444 | 4:44_comeback | strong19 | generată | secvențial | -0,03 ± 0,22 | +2,4% ± 1,0% | 0 | 24 / 6 |
| par_s19_apex | apex_predator | strong19 | generată | paralel | -0,33 ± 1,22 | +13,3% ± 12,8% | +50 ± 57 | 20 / 10 |
| par_obs_apex | apex_predator | observed19 | sunday40 | paralel | -0,03 ± 0,11 | +0,1% ± 0,7% | 0 | 12 / 18 |
| par_g20_apex | apex_predator | realg20 | practice20 | paralel | -0,47 ± 0,71 | +3,4% ± 5,1% | +12 ± 16 | 11 / 19 |
| par_s19_444 | 4:44_comeback | strong19 | generată | paralel | -0,10 ± 0,11 | +2,3% ± 0,9% | 0 | 25 / 5 |

Față de `apex_predator` se schimbă doar licitația (magazinul este același); față de `4:44_comeback` doar magazinul (licitația este aceeași, de aceea clienții nu diferă).
