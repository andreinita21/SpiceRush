# Radiografia campaniei `openai2-live`

Intrarea analizată: **SpiceBot enhanced_v2**. Meciuri: 8; jocuri verificate și folosite: **8**; jocuri lăsate deoparte: 0.

Un joc este folosit doar dacă reconstituirea lui din jurnalul serverului oficial dă, tick cu tick și la final, exact cifrele serverului și dacă toți boții au jucat fără termene ratate.

În jocurile folosite: 0 termene ratate de boți (toate ale adversarilor, altfel jocul ar fi fost lăsat deoparte); 1 din 3992 tick-uri întârziate cu peste jumătate de interval (cel mai lung: 751 ms); 1 jocuri cu astfel de avertismente.

## Toate scenariile

Jocuri: 8, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 12% | 50% | 62% | 0% | 5.88 ± 3.30 | 74% | 0.752 ± 0.165 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -589 236 ± 349 429 | -8 879 ± 18 216 | -348 719 ± 282 350 | -231 638 ± 157 385 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 524 473 | 2 113 709 | 1 789 920 | 1 038 929 |
| Plătit la licitație | 80 480 | 71 601 | 76 999 | 69 726 |
| Profit din operare | 1 504 953 | 2 085 310 | 1 766 919 | 1 008 655 |
| Magazine | 1.88 | 1.88 | 1.97 | 1.76 |
| Clienți la primul tick | 336 | 392 | 354 | 277 |
| Clienți la ultimul tick | 380 | 443 | 387 | 274 |
| Clienți x tick-uri | 185 262 | 221 263 | 190 111 | 137 290 |
| Profit per client și tick | 8.21 | 9.48 | 9.39 | 7.36 |
| ... față de maximul teoretic | 63% | 73% | 72% | 56% |
| Preț mediu de vânzare | 41.2 | 41.6 | 42.5 | 43.2 |
| Cost net per unitate primită | 26.32 | 24.12 | 24.47 | 28.84 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.0% | 0.3% | 0.9% | 0.6% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 1% | 1% | 1% | 7% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 2% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.5 | 2.7 | 7.0 |
| Profit realizat / profit optim pe tick | 96% | 96% | 96% | 87% |
| Pierdere din preț față de optimul pe tick | 85 536 | 119 329 | 113 821 | 237 037 |
| Pierdere din lipsă de stoc | 2 226 | 744 | 264 | 101 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 825 609 | 702 295 | 606 823 | 554 077 |
| Stoc rămas la final (valoare) | 3 946 | 3 436 | 2 222 | 1 607 |
| Contracte rămase la final (valoare) | 18 864 | 8 575 | 2 781 | 1 121 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 4.83 | 4.94 | 4.69 | 4.17 |
| Unități vândute / cerere la preț zero | 37% | 36% | 35% | 32% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 554 | 612 | 613 | 581 |
| Retrospectiv: cât ar fi costat acea pereche | 70 829 | 72 800 | 72 411 | 72 211 |
| Clienți obținuți / clienți posibili retrospectiv | 61% | 65% | 59% | 47% |

Cine a terminat peste SpiceBot: `SpiceBot adaptive` (5), `gpt62_sovereign_v2` (4), `sol_compounder_v2` (4), `gpt6_fortress_v2` (4), `kelly_bidder` (3), `gpt62_blackout_v2` (3), `sol_zone_pincer_v2` (3), `gpt6_atlas_v2` (3), `gpt62_apex_v2` (3), `gpt6_hydra` (2), `sol_capacity_fortress_v2` (2), `gpt6_vampire_v2` (2).

## Scenariul `openai2-seq500`

Jocuri: 3, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 0% | 33% | 67% | 0% | 5.67 ± 4.28 | 75% | 0.757 ± 0.173 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -589 252 ± 430 863 | 15 692 ± 10 200 | -313 184 ± 551 984 | -291 760 ± 341 363 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 779 976 | 2 369 228 | 2 026 672 | 1 189 477 |
| Plătit la licitație | 65 640 | 81 333 | 82 376 | 73 006 |
| Profit din operare | 1 745 616 | 2 350 561 | 2 009 048 | 1 162 483 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.95 |
| Clienți la primul tick | 381 | 462 | 399 | 338 |
| Clienți la ultimul tick | 444 | 512 | 443 | 335 |
| Clienți x tick-uri | 218 166 | 250 520 | 214 018 | 167 640 |
| Profit per client și tick | 8.05 | 9.39 | 9.53 | 6.77 |
| ... față de maximul teoretic | 62% | 73% | 74% | 52% |
| Preț mediu de vânzare | 41.5 | 42.6 | 42.9 | 43.4 |
| Cost net per unitate primită | 26.72 | 24.24 | 24.12 | 30.10 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.0% | 0.3% | 0.6% | 0.6% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 0% | 2% | 2% | 11% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 3% | 1% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 3.3 | 2.3 | 13.1 |
| Profit realizat / profit optim pe tick | 97% | 96% | 96% | 82% |
| Pierdere din preț față de optimul pe tick | 66 601 | 118 950 | 118 825 | 380 743 |
| Pierdere din lipsă de stoc | 2 092 | 1 498 | 374 | 139 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 996 072 | 787 885 | 634 480 | 617 375 |
| Stoc rămas la final (valoare) | 4 603 | 2 758 | 2 561 | 1 946 |
| Contracte rămase la final (valoare) | 21 386 | 9 028 | 2 257 | 1 304 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 4.88 | 4.98 | 4.70 | 4.04 |
| Unități vândute / cerere la preț zero | 36% | 34% | 34% | 29% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 669 | 758 | 736 | 699 |
| Retrospectiv: cât ar fi costat acea pereche | 77 018 | 84 415 | 82 781 | 81 296 |
| Clienți obținuți / clienți posibili retrospectiv | 57% | 61% | 55% | 49% |

Cine a terminat peste SpiceBot: `gpt62_sovereign_v2` (2), `SpiceBot adaptive` (2), `gpt6_fortress_v2` (2), `gpt6_hydra` (1), `gpt6_atlas_v2` (1), `gpt6_vampire_v2` (1), `sol_zone_pincer_v2` (1), `gpt62_blackout_v2` (1), `gpt62_apex_v2` (1), `kelly_bidder` (1), `sol_compounder_v2` (1).

## Scenariul `openai2-par500`

Jocuri: 3, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 0% | 33% | 33% | 0% | 8.67 ± 6.91 | 60% | 0.628 ± 0.236 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -882 380 ± 587 993 | -32 934 ± 26 509 | -547 642 ± 341 923 | -301 804 ± 220 235 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 477 511 | 2 359 891 | 2 035 958 | 1 184 607 |
| Plătit la licitație | 92 637 | 59 703 | 74 479 | 61 642 |
| Profit din operare | 1 470 148 | 2 319 594 | 2 010 437 | 1 146 249 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.96 |
| Clienți la primul tick | 367 | 419 | 398 | 313 |
| Clienți la ultimul tick | 399 | 492 | 443 | 311 |
| Clienți x tick-uri | 190 782 | 247 127 | 219 621 | 155 922 |
| Profit per client și tick | 7.63 | 9.44 | 9.22 | 6.95 |
| ... față de maximul teoretic | 58% | 71% | 69% | 52% |
| Preț mediu de vânzare | 42.0 | 41.8 | 43.0 | 44.6 |
| Cost net per unitate primită | 27.77 | 24.63 | 25.27 | 30.45 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.0% | 0.6% | 0.6% | 0.6% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 2% | 1% | 2% | 7% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 3% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.8 | 2.9 |
| Profit realizat / profit optim pe tick | 95% | 95% | 95% | 86% |
| Pierdere din preț față de optimul pe tick | 130 569 | 166 376 | 154 314 | 228 624 |
| Pierdere din lipsă de stoc | 3 590 | 0 | 207 | 105 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 928 200 | 808 113 | 753 408 | 710 454 |
| Stoc rămas la final (valoare) | 2 939 | 1 954 | 1 147 | 1 494 |
| Contracte rămase la final (valoare) | 20 425 | 5 730 | 3 133 | 1 195 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 4.68 | 4.87 | 4.82 | 4.13 |
| Unități vândute / cerere la preț zero | 36% | 37% | 35% | 30% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 584 | 647 | 667 | 622 |
| Retrospectiv: cât ar fi costat acea pereche | 82 525 | 76 692 | 77 291 | 78 242 |
| Clienți obținuți / clienți posibili retrospectiv | 62% | 66% | 60% | 50% |

Cine a terminat peste SpiceBot: `kelly_bidder` (2), `gpt62_blackout_v2` (2), `gpt62_sovereign_v2` (2), `SpiceBot adaptive` (2), `sol_zone_pincer_v2` (2), `gpt6_atlas_v2` (2), `gpt62_apex_v2` (2), `sol_compounder_v2` (2), `gpt6_fortress_v2` (2), `sol_capacity_fortress_v2` (2), `gpt6_hydra` (1), `gpt6_vampire_v2` (1).

## Scenariul `openai2-default500`

Jocuri: 2, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 50% | 100% | 100% | 0% | 2.00 ± 1.96 | 95% | 0.930 ± 0.543 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -149 494 ± 765 924 | -9 652 ± 7 439 | -103 639 ± 708 073 | -36 204 ± 50 411 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 211 664 | 1 361 158 | 1 065 733 | 594 590 |
| Plătit la licitație | 84 502 | 74 850 | 72 712 | 76 930 |
| Profit din operare | 1 196 165 | 1 336 008 | 1 038 446 | 571 521 |
| Magazine | 1.50 | 1.50 | 1.88 | 1.18 |
| Clienți la primul tick | 224 | 245 | 223 | 130 |
| Clienți la ultimul tick | 257 | 266 | 220 | 128 |
| Clienți x tick-uri | 127 624 | 138 584 | 109 984 | 63 815 |
| Profit per client și tick | 9.33 | 9.65 | 9.43 | 8.87 |
| ... față de maximul teoretic | 72% | 75% | 73% | 69% |
| Preț mediu de vânzare | 39.4 | 39.9 | 41.1 | 40.7 |
| Cost net per unitate primită | 23.57 | 23.16 | 23.80 | 24.53 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.0% | 0.0% | 1.8% | 0.7% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 0% | 0% | 1% | 1% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 0% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.9 | 4.0 |
| Profit realizat / profit optim pe tick | 97% | 97% | 97% | 96% |
| Pierdere din preț față de optimul pe tick | 46 390 | 49 326 | 45 574 | 34 098 |
| Pierdere din lipsă de stoc | 380 | 730 | 182 | 38 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 416 026 | 415 182 | 345 460 | 224 562 |
| Stoc rămas la final (valoare) | 4 473 | 6 678 | 3 326 | 1 267 |
| Contracte rămase la final (valoare) | 12 738 | 12 164 | 3 041 | 734 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 5.00 | 5.00 | 4.50 | 4.43 |
| Unități vândute / cerere la preț zero | 39% | 39% | 36% | 37% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 333 | 342 | 348 | 344 |
| Retrospectiv: cât ar fi costat acea pereche | 44 002 | 49 538 | 49 538 | 49 538 |
| Clienți obținuți / clienți posibili retrospectiv | 68% | 71% | 64% | 38% |

Cine a terminat peste SpiceBot: `SpiceBot adaptive` (1), `sol_compounder_v2` (1).
