# Radiografia campaniei `concurs-c`

Intrarea analizată: **SpiceBot 60/60**. Meciuri: 15; jocuri verificate și folosite: **15**; jocuri lăsate deoparte: 0.

Un joc este folosit doar dacă reconstituirea lui din jurnalul serverului oficial dă, tick cu tick și la final, exact cifrele serverului și dacă toți boții au jucat fără termene ratate.

În jocurile folosite: 0 termene ratate de boți (toate ale adversarilor, altfel jocul ar fi fost lăsat deoparte); 2 din 11985 tick-uri întârziate cu peste jumătate de interval (cel mai lung: 802 ms); 2 jocuri cu astfel de avertismente.

## Toate scenariile

Jocuri: 15, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 27% | 47% | 87% | 0% | 4.93 ± 2.39 | 79% | 0.819 ± 0.130 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -724 928 ± 685 961 | 665 ± 11 951 | -93 100 ± 738 538 | -632 493 ± 593 780 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 3 700 808 | 4 425 736 | 3 764 870 | 2 430 986 |
| Plătit la licitație | 61 955 | 62 621 | 54 677 | 46 484 |
| Profit din operare | 3 662 764 | 4 388 357 | 3 719 548 | 2 377 470 |
| Magazine | 2.00 | 2.00 | 1.98 | 1.90 |
| Clienți la primul tick | 425 | 521 | 457 | 329 |
| Clienți la ultimul tick | 428 | 535 | 469 | 329 |
| Clienți × tick-uri | 407 343 | 418 104 | 356 214 | 252 125 |
| Profit per client și tick | 10.00 | 10.29 | 10.34 | 9.75 |
| ... față de maximul teoretic | 79% | 81% | 82% | 77% |
| Preț mediu de vânzare | 39.3 | 39.7 | 39.6 | 39.1 |
| Cost net per unitate primită | 22.38 | 21.91 | 21.83 | 22.53 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.2% | 0.3% | 0.8% | 1.2% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 0% | 0% | 0% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 0% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.1 | 2.2 | 2.2 |
| Profit realizat / profit optim pe tick | 96% | 95% | 95% | 94% |
| Pierdere din preț față de optimul pe tick | 392 661 | 203 128 | 212 331 | 183 431 |
| Pierdere din lipsă de stoc | 2 116 | 0 | 0 | 504 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 1 299 173 | 838 700 | 706 581 | 731 103 |
| Stoc rămas la final (valoare) | 10 018 | 3 963 | 4 399 | 4 114 |
| Contracte rămase la final (valoare) | 19 015 | 16 484 | 57 487 | 41 764 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 4.18 | 4.31 | 4.34 | 4.21 |
| Unități vândute / cerere la preț zero | 40% | 39% | 39% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 769 | 776 | 768 | 736 |
| Retrospectiv: cât ar fi costat acea pereche | 63 153 | 69 587 | 69 325 | 72 684 |
| Clienți obținuți / clienți posibili retrospectiv | 57% | 68% | 60% | 45% |

Cine a terminat peste SpiceBot: `kelly_bidder` (9), `minimax_regret` (5), `gemini_plan` (5), `bandit_pricer` (5), `tit_for_tat` (4), `scoreboard_gambler` (4), `monopolist` (4), `shark` (3), `pid_controller` (3), `zone_diversifier` (3), `supply_ladder` (3), `price_warrior` (2).

## Scenariul `concurs-1800`

Jocuri: 5, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 40% | 80% | 100% | 0% | 2.20 ± 1.14 | 94% | 0.883 ± 0.171 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -1 377 556 ± 1 955 227 | 6 662 ± 9 849 | 648 343 ± 2 103 132 | -2 032 561 ± 930 217 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 8 472 650 | 9 850 206 | 8 197 593 | 5 175 174 |
| Plătit la licitație | 69 145 | 75 806 | 54 775 | 47 104 |
| Profit din operare | 8 441 795 | 9 826 013 | 8 152 368 | 5 122 278 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.88 |
| Clienți la primul tick | 468 | 457 | 395 | 312 |
| Clienți la ultimul tick | 513 | 500 | 420 | 309 |
| Clienți × tick-uri | 985 038 | 922 015 | 772 986 | 553 197 |
| Profit per client și tick | 8.68 | 10.67 | 10.56 | 9.40 |
| ... față de maximul teoretic | 66% | 81% | 80% | 71% |
| Preț mediu de vânzare | 37.1 | 40.7 | 39.6 | 39.6 |
| Cost net per unitate primită | 23.55 | 21.92 | 21.74 | 23.44 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.4% | 0.5% | 1.2% | 1.9% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 0% | 0% | 0% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 0% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.3 | 2.2 |
| Profit realizat / profit optim pe tick | 92% | 97% | 96% | 95% |
| Pierdere din preț față de optimul pe tick | 1 121 981 | 389 597 | 460 211 | 394 623 |
| Pierdere din lipsă de stoc | 2 422 | 0 | 0 | 975 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 3 494 029 | 1 933 390 | 1 624 950 | 1 825 906 |
| Stoc rămas la final (valoare) | 8 710 | 5 032 | 5 418 | 4 850 |
| Contracte rămase la final (valoare) | 23 309 | 8 671 | 123 143 | 86 441 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 4.97 | 4.96 | 4.94 | 4.65 |
| Unități vândute / cerere la preț zero | 43% | 38% | 40% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 670 | 699 | 707 | 677 |
| Retrospectiv: cât ar fi costat acea pereche | 57 428 | 63 132 | 63 464 | 71 602 |
| Clienți obținuți / clienți posibili retrospectiv | 70% | 66% | 56% | 46% |

Cine a terminat peste SpiceBot: `kelly_bidder` (2), `minimax_regret` (1), `scoreboard_gambler` (1), `gemini_plan` (1), `bandit_pricer` (1).

## Scenariul `concurs-300`

Jocuri: 6, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 33% | 50% | 100% | 0% | 3.33 ± 1.80 | 88% | 0.944 ± 0.167 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -90 180 ± 262 449 | -14 769 ± 14 630 | -142 960 ± 260 594 | 67 550 ± 69 613 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 504 686 | 1 594 865 | 1 421 853 | 1 037 806 |
| Plătit la licitație | 62 691 | 47 922 | 49 373 | 45 803 |
| Profit din operare | 1 467 377 | 1 542 787 | 1 371 227 | 983 610 |
| Magazine | 2.00 | 2.00 | 1.96 | 1.89 |
| Clienți la primul tick | 469 | 504 | 445 | 332 |
| Clienți la ultimul tick | 442 | 503 | 450 | 333 |
| Clienți × tick-uri | 137 102 | 151 868 | 134 811 | 99 731 |
| Profit per client și tick | 10.68 | 10.20 | 10.24 | 9.90 |
| ... față de maximul teoretic | 85% | 81% | 81% | 79% |
| Preț mediu de vânzare | 41.2 | 39.8 | 40.4 | 39.5 |
| Cost net per unitate primită | 22.35 | 22.34 | 22.47 | 22.61 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.1% | 0.1% | 0.6% | 0.9% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 0% | 0% | 0% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 0% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.2 | 2.2 | 2.1 |
| Profit realizat / profit optim pe tick | 98% | 95% | 96% | 94% |
| Pierdere din preț față de optimul pe tick | 31 423 | 95 955 | 78 663 | 78 029 |
| Pierdere din lipsă de stoc | 2 615 | 0 | 0 | 394 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 252 352 | 296 896 | 263 703 | 203 264 |
| Stoc rămas la final (valoare) | 10 372 | 3 159 | 3 796 | 3 593 |
| Contracte rămase la final (valoare) | 19 647 | 25 863 | 26 896 | 20 613 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.66 | 3.86 | 3.99 | 4.02 |
| Unități vândute / cerere la preț zero | 38% | 40% | 39% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 742 | 807 | 758 | 705 |
| Retrospectiv: cât ar fi costat acea pereche | 57 781 | 66 700 | 69 106 | 68 484 |
| Clienți obținuți / clienți posibili retrospectiv | 63% | 63% | 59% | 47% |

Cine a terminat peste SpiceBot: `gemini_plan` (3), `kelly_bidder` (3), `monopolist` (2), `tit_for_tat` (1), `zone_diversifier` (1), `supply_baron` (1), `bandit_pricer` (1), `price_warrior` (1), `supply_ladder` (1).

## Scenariul `licitatie-paralela-300`

Jocuri: 4, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 0% | 0% | 50% | 0% | 10.75 ± 5.45 | 49% | 0.552 ± 0.222 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -861 266 ± 459 693 | 16 322 ± 31 201 | -945 113 ± 434 935 | 67 525 ± 96 726 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 030 190 | 1 891 456 | 1 738 492 | 1 090 519 |
| Plătit la licitație | 51 865 | 68 187 | 62 511 | 46 732 |
| Profit din operare | 982 055 | 1 859 643 | 1 701 003 | 1 037 251 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.93 |
| Clienți la primul tick | 304 | 626 | 551 | 348 |
| Clienți la ultimul tick | 299 | 625 | 560 | 348 |
| Clienți × tick-uri | 90 586 | 187 568 | 167 353 | 104 375 |
| Profit per client și tick | 10.62 | 9.96 | 10.24 | 9.95 |
| ... față de maximul teoretic | 87% | 82% | 84% | 82% |
| Preț mediu de vânzare | 39.4 | 38.2 | 38.4 | 38.1 |
| Cost net per unitate primită | 20.97 | 21.27 | 20.99 | 21.27 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.1% | 0.5% | 0.3% | 0.7% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 0% | 0% | 0% | 1% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 0% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.0 | 2.2 |
| Profit realizat / profit optim pe tick | 97% | 94% | 95% | 94% |
| Pierdere din preț față de optimul pe tick | 22 870 | 130 801 | 102 984 | 77 544 |
| Pierdere din lipsă de stoc | 987 | 0 | 0 | 80 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 125 834 | 283 045 | 222 937 | 154 357 |
| Stoc rămas la final (valoare) | 11 120 | 3 833 | 4 031 | 3 976 |
| Contracte rămase la final (valoare) | 12 701 | 12 184 | 21 304 | 17 646 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.97 | 4.16 | 4.13 | 3.96 |
| Unități vândute / cerere la preț zero | 39% | 39% | 39% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 933 | 827 | 859 | 858 |
| Retrospectiv: cât ar fi costat acea pereche | 78 368 | 81 984 | 76 979 | 80 337 |
| Clienți obținuți / clienți posibili retrospectiv | 34% | 76% | 65% | 41% |

Cine a terminat peste SpiceBot: `kelly_bidder` (4), `minimax_regret` (4), `shark` (3), `pid_controller` (3), `bandit_pricer` (3), `scoreboard_gambler` (3), `tit_for_tat` (3), `zone_diversifier` (2), `lookahead_optimizer` (2), `market_controller` (2), `supply_ladder` (2), `rating_builder` (2).
