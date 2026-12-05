# Radiografia campaniei `v2-a`

Intrarea analizată: **Enhanced v2**. Meciuri: 14; jocuri verificate și folosite: **14**; jocuri lăsate deoparte: 0.

Un joc este folosit doar dacă reconstituirea lui din jurnalul serverului oficial dă, tick cu tick și la final, exact cifrele serverului și dacă toți boții au jucat fără termene ratate.

În jocurile folosite: 0 termene ratate de boți (toate ale adversarilor, altfel jocul ar fi fost lăsat deoparte); 0 din 4186 tick-uri întârziate cu peste jumătate de interval (cel mai lung: 660 ms); 0 jocuri cu astfel de avertismente.

## Toate scenariile

Jocuri: 14, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 21% | 71% | 93% | 0% | 3.64 ± 1.45 | 86% | 0.881 ± 0.087 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -200 132 ± 135 674 | -12 878 ± 13 436 | -204 573 ± 137 353 | 17 319 ± 34 967 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 429 292 | 1 629 424 | 1 452 966 | 1 044 572 |
| Plătit la licitație | 87 191 | 74 313 | 68 653 | 53 049 |
| Profit din operare | 1 416 483 | 1 603 736 | 1 421 619 | 997 621 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.91 |
| Clienți la primul tick | 470 | 506 | 449 | 320 |
| Clienți la ultimul tick | 440 | 516 | 453 | 321 |
| Clienți x tick-uri | 134 843 | 154 514 | 136 215 | 96 245 |
| Profit per client și tick | 10.52 | 10.42 | 10.47 | 10.43 |
| ... față de maximul teoretic | 81% | 80% | 81% | 80% |
| Preț mediu de vânzare | 41.9 | 40.5 | 40.3 | 39.8 |
| Cost net per unitate primită | 22.57 | 22.31 | 22.18 | 22.07 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.3% | 0.5% | 0.4% | 0.8% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 1% | 1% | 1% | 1% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 1% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.1 | 2.1 |
| Profit realizat / profit optim pe tick | 97% | 96% | 96% | 95% |
| Pierdere din preț față de optimul pe tick | 52 486 | 86 672 | 75 943 | 59 434 |
| Pierdere din lipsă de stoc | 2 580 | 551 | 481 | 478 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 280 089 | 318 016 | 275 054 | 196 651 |
| Stoc rămas la final (valoare) | 8 778 | 5 671 | 5 058 | 4 074 |
| Contracte rămase la final (valoare) | 19 682 | 18 818 | 19 890 | 16 036 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.71 | 4.18 | 4.10 | 4.04 |
| Unități vândute / cerere la preț zero | 36% | 38% | 39% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 709 | 735 | 746 | 694 |
| Retrospectiv: cât ar fi costat acea pereche | 71 346 | 65 994 | 72 715 | 77 928 |
| Clienți obținuți / clienți posibili retrospectiv | 67% | 70% | 61% | 46% |

Cine a terminat peste SpiceBot: `minimax_regret` (5), `Enhanced v1` (5), `SpiceBot` (5), `kelly_bidder` (4), `tit_for_tat` (3), `price_warrior` (3), `zone_diversifier` (3), `monopolist` (2), `bandit_pricer` (2), `scoreboard_gambler` (2), `pid_controller` (2), `supply_ladder` (1).

## Scenariul `licitatie-paralela-300`

Jocuri: 8, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 38% | 75% | 88% | 0% | 3.50 ± 2.28 | 87% | 0.930 ± 0.131 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -121 347 ± 201 822 | -24 046 ± 17 011 | -117 975 ± 196 154 | 20 675 ± 45 622 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 470 306 | 1 591 653 | 1 431 165 | 1 008 894 |
| Plătit la licitație | 91 748 | 67 702 | 66 905 | 53 113 |
| Profit din operare | 1 462 054 | 1 559 355 | 1 398 070 | 962 007 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.93 |
| Clienți la primul tick | 486 | 485 | 439 | 309 |
| Clienți la ultimul tick | 462 | 514 | 456 | 310 |
| Clienți x tick-uri | 140 951 | 151 990 | 135 570 | 92 941 |
| Profit per client și tick | 10.41 | 10.32 | 10.36 | 10.42 |
| ... față de maximul teoretic | 80% | 80% | 80% | 80% |
| Preț mediu de vânzare | 42.6 | 40.2 | 40.1 | 40.1 |
| Cost net per unitate primită | 22.99 | 22.48 | 22.38 | 22.29 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.4% | 0.7% | 0.6% | 0.7% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 2% | 1% | 1% | 1% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 1% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.1 | 2.1 |
| Profit realizat / profit optim pe tick | 97% | 95% | 95% | 95% |
| Pierdere din preț față de optimul pe tick | 59 308 | 102 347 | 91 108 | 58 540 |
| Pierdere din lipsă de stoc | 2 667 | 142 | 166 | 461 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 300 532 | 314 566 | 275 527 | 191 092 |
| Stoc rămas la final (valoare) | 9 160 | 4 927 | 4 665 | 4 130 |
| Contracte rămase la final (valoare) | 20 614 | 21 542 | 21 411 | 15 786 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.73 | 4.38 | 4.24 | 4.02 |
| Unități vândute / cerere la preț zero | 35% | 39% | 39% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 741 | 755 | 765 | 708 |
| Retrospectiv: cât ar fi costat acea pereche | 76 391 | 65 678 | 71 627 | 77 493 |
| Clienți obținuți / clienți posibili retrospectiv | 66% | 65% | 58% | 44% |

Cine a terminat peste SpiceBot: `price_warrior` (3), `kelly_bidder` (2), `minimax_regret` (2), `bandit_pricer` (2), `tit_for_tat` (2), `SpiceBot` (2), `zone_diversifier` (2), `supply_ladder` (1), `Enhanced v1` (1), `scoreboard_gambler` (1), `monopolist` (1), `pid_controller` (1).

## Scenariul `concurs-300`

Jocuri: 6, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 0% | 67% | 100% | 0% | 3.83 ± 1.71 | 85% | 0.817 ± 0.088 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -305 179 ± 144 229 | 2 012 ± 16 026 | -320 036 ± 157 178 | 12 845 ± 59 207 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 374 606 | 1 679 784 | 1 482 033 | 1 092 144 |
| Plătit la licitație | 81 115 | 83 127 | 70 983 | 52 963 |
| Profit din operare | 1 355 720 | 1 662 912 | 1 453 017 | 1 045 107 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.88 |
| Clienți la primul tick | 448 | 533 | 462 | 334 |
| Clienți la ultimul tick | 411 | 520 | 449 | 336 |
| Clienți x tick-uri | 126 698 | 157 879 | 137 076 | 100 650 |
| Profit per client și tick | 10.66 | 10.55 | 10.62 | 10.44 |
| ... față de maximul teoretic | 82% | 81% | 82% | 81% |
| Preț mediu de vânzare | 41.0 | 40.9 | 40.4 | 39.4 |
| Cost net per unitate primită | 22.02 | 22.08 | 21.91 | 21.78 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.2% | 0.3% | 0.2% | 0.9% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 1% | 1% | 1% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 1% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.0 | 2.2 |
| Profit realizat / profit optim pe tick | 97% | 97% | 97% | 95% |
| Pierdere din preț față de optimul pe tick | 43 391 | 65 771 | 55 724 | 60 626 |
| Pierdere din lipsă de stoc | 2 464 | 1 096 | 900 | 501 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 252 832 | 322 617 | 274 422 | 204 062 |
| Stoc rămas la final (valoare) | 8 270 | 6 662 | 5 583 | 3 999 |
| Contracte rămase la final (valoare) | 18 439 | 15 188 | 17 861 | 16 371 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.70 | 3.92 | 3.92 | 4.07 |
| Unități vândute / cerere la preț zero | 38% | 38% | 39% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 666 | 710 | 721 | 674 |
| Retrospectiv: cât ar fi costat acea pereche | 64 620 | 66 416 | 74 166 | 78 507 |
| Clienți obținuți / clienți posibili retrospectiv | 68% | 77% | 65% | 50% |

Cine a terminat peste SpiceBot: `Enhanced v1` (4), `minimax_regret` (3), `SpiceBot` (3), `kelly_bidder` (2), `tit_for_tat` (1), `monopolist` (1), `zone_diversifier` (1), `pid_controller` (1), `scoreboard_gambler` (1).
