# Radiografia campaniei `v2-b`

Intrarea analizată: **Enhanced v2**. Meciuri: 10; jocuri verificate și folosite: **10**; jocuri lăsate deoparte: 0.

Un joc este folosit doar dacă reconstituirea lui din jurnalul serverului oficial dă, tick cu tick și la final, exact cifrele serverului și dacă toți boții au jucat fără termene ratate.

În jocurile folosite: 0 termene ratate de boți (toate ale adversarilor, altfel jocul ar fi fost lăsat deoparte); 0 din 2990 tick-uri întârziate cu peste jumătate de interval (cel mai lung: 632 ms); 0 jocuri cu astfel de avertismente.

## Toate scenariile

Jocuri: 10, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 20% | 50% | 80% | 0% | 5.00 ± 3.09 | 79% | 0.784 ± 0.161 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -427 621 ± 319 724 | -18 650 ± 12 030 | -381 038 ± 362 563 | -27 934 ± 67 392 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 409 393 | 1 837 013 | 1 544 529 | 1 051 292 |
| Plătit la licitație | 86 929 | 68 280 | 66 155 | 51 645 |
| Profit din operare | 1 396 322 | 1 805 293 | 1 510 684 | 1 002 937 |
| Magazine | 2.00 | 2.00 | 1.98 | 1.91 |
| Clienți la primul tick | 476 | 582 | 485 | 326 |
| Clienți la ultimul tick | 441 | 583 | 486 | 327 |
| Clienți x tick-uri | 136 054 | 174 490 | 146 155 | 97 997 |
| Profit per client și tick | 10.25 | 10.36 | 10.36 | 10.27 |
| ... față de maximul teoretic | 81% | 82% | 82% | 82% |
| Preț mediu de vânzare | 40.7 | 39.8 | 39.4 | 38.9 |
| Cost net per unitate primită | 22.02 | 21.55 | 21.53 | 21.47 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.4% | 0.6% | 0.3% | 0.8% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 2% | 0% | 0% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 1% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.0 | 2.1 |
| Profit realizat / profit optim pe tick | 96% | 96% | 96% | 95% |
| Pierdere din preț față de optimul pe tick | 54 922 | 89 852 | 72 975 | 58 152 |
| Pierdere din lipsă de stoc | 2 126 | 783 | 609 | 546 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 273 922 | 317 580 | 266 636 | 177 953 |
| Stoc rămas la final (valoare) | 8 745 | 5 564 | 4 947 | 4 123 |
| Contracte rămase la final (valoare) | 19 446 | 31 350 | 18 022 | 16 317 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.72 | 4.06 | 4.10 | 4.06 |
| Unități vândute / cerere la preț zero | 37% | 38% | 39% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 784 | 808 | 820 | 777 |
| Retrospectiv: cât ar fi costat acea pereche | 78 917 | 70 729 | 76 677 | 79 435 |
| Clienți obținuți / clienți posibili retrospectiv | 61% | 73% | 60% | 42% |

Cine a terminat peste SpiceBot: `zone_diversifier` (5), `scoreboard_gambler` (4), `pid_controller` (4), `Enhanced v1` (3), `bandit_pricer` (3), `monopolist` (3), `SpiceBot` (3), `price_warrior` (2), `minimax_regret` (2), `supply_ladder` (2), `zone_average_follower` (2), `kelly_bidder` (2).

## Scenariul `licitatie-paralela-300`

Jocuri: 8, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 12% | 50% | 88% | 0% | 5.12 ± 3.69 | 78% | 0.766 ± 0.191 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -478 378 ± 382 762 | -22 956 ± 8 789 | -425 734 ± 434 803 | -29 688 ± 83 947 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 395 802 | 1 874 180 | 1 541 698 | 1 040 700 |
| Plătit la licitație | 90 285 | 67 330 | 65 607 | 52 235 |
| Profit din operare | 1 386 087 | 1 841 510 | 1 507 305 | 992 935 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.93 |
| Clienți la primul tick | 478 | 590 | 486 | 323 |
| Clienți la ultimul tick | 442 | 603 | 488 | 325 |
| Clienți x tick-uri | 136 502 | 179 278 | 146 778 | 97 282 |
| Profit per client și tick | 10.16 | 10.28 | 10.30 | 10.25 |
| ... față de maximul teoretic | 81% | 82% | 82% | 82% |
| Preț mediu de vânzare | 40.8 | 39.7 | 39.4 | 39.0 |
| Cost net per unitate primită | 22.20 | 21.64 | 21.65 | 21.57 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.3% | 0.7% | 0.3% | 0.8% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 2% | 0% | 0% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 1% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.0 | 2.1 |
| Profit realizat / profit optim pe tick | 96% | 95% | 96% | 95% |
| Pierdere din preț față de optimul pe tick | 59 351 | 103 546 | 78 566 | 59 130 |
| Pierdere din lipsă de stoc | 2 055 | 304 | 504 | 554 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 276 508 | 326 161 | 269 539 | 175 014 |
| Stoc rămas la final (valoare) | 8 895 | 4 365 | 4 749 | 4 146 |
| Contracte rămase la final (valoare) | 19 354 | 33 638 | 16 979 | 16 297 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.68 | 4.13 | 4.10 | 4.06 |
| Unități vândute / cerere la preț zero | 36% | 38% | 39% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 804 | 810 | 820 | 784 |
| Retrospectiv: cât ar fi costat acea pereche | 80 645 | 70 770 | 75 287 | 78 388 |
| Clienți obținuți / clienți posibili retrospectiv | 60% | 74% | 60% | 41% |

Cine a terminat peste SpiceBot: `pid_controller` (4), `zone_diversifier` (4), `scoreboard_gambler` (3), `price_warrior` (2), `minimax_regret` (2), `supply_ladder` (2), `monopolist` (2), `bandit_pricer` (2), `kelly_bidder` (2), `SpiceBot` (2), `Enhanced v1` (2), `tit_for_tat` (1).

## Scenariul `concurs-300`

Jocuri: 2, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 50% | 50% | 50% | 0% | 4.50 ± 6.86 | 82% | 0.855 ± 0.344 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -224 591 ± 547 665 | -1 426 ± 54 087 | -202 251 ± 684 344 | -20 915 ± 82 592 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 463 757 | 1 688 348 | 1 555 854 | 1 093 661 |
| Plătit la licitație | 73 504 | 72 079 | 68 346 | 49 287 |
| Profit din operare | 1 437 262 | 1 660 427 | 1 524 201 | 1 042 948 |
| Magazine | 2.00 | 2.00 | 1.88 | 1.79 |
| Clienți la primul tick | 466 | 546 | 479 | 335 |
| Clienți la ultimul tick | 438 | 506 | 477 | 337 |
| Clienți x tick-uri | 134 262 | 155 338 | 143 664 | 100 858 |
| Profit per client și tick | 10.61 | 10.69 | 10.62 | 10.36 |
| ... față de maximul teoretic | 84% | 84% | 83% | 82% |
| Preț mediu de vânzare | 40.1 | 39.9 | 39.4 | 38.5 |
| Cost net per unitate primită | 21.28 | 21.18 | 21.05 | 21.04 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.4% | 0.1% | 0.2% | 0.8% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 1% | 0% | 0% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 1% | 1% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.0 | 2.3 |
| Profit realizat / profit optim pe tick | 98% | 98% | 97% | 96% |
| Pierdere din preț față de optimul pe tick | 37 208 | 35 077 | 50 611 | 54 242 |
| Pierdere din lipsă de stoc | 2 410 | 2 700 | 1 028 | 516 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 263 581 | 283 257 | 255 023 | 189 705 |
| Stoc rămas la final (valoare) | 8 145 | 10 359 | 5 738 | 4 030 |
| Contracte rămase la final (valoare) | 19 812 | 22 196 | 22 192 | 16 396 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.90 | 3.77 | 4.10 | 4.08 |
| Unități vândute / cerere la preț zero | 38% | 38% | 39% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 700 | 802 | 819 | 748 |
| Retrospectiv: cât ar fi costat acea pereche | 72 005 | 70 563 | 82 238 | 83 623 |
| Clienți obținuți / clienți posibili retrospectiv | 66% | 69% | 59% | 45% |

Cine a terminat peste SpiceBot: `Enhanced v1` (1), `scoreboard_gambler` (1), `zone_diversifier` (1), `bandit_pricer` (1), `zone_average_follower` (1), `monopolist` (1), `SpiceBot` (1).
