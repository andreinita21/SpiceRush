# Radiografia campaniei `concurs-b`

Intrarea analizată: **Prototip**. Meciuri: 20; jocuri verificate și folosite: **20**; jocuri lăsate deoparte: 0.

Un joc este folosit doar dacă reconstituirea lui din jurnalul serverului oficial dă, tick cu tick și la final, exact cifrele serverului și dacă toți boții au jucat fără termene ratate.

În jocurile folosite: 0 termene ratate de boți (toate ale adversarilor, altfel jocul ar fi fost lăsat deoparte); 2 din 10980 tick-uri întârziate cu peste jumătate de interval (cel mai lung: 776 ms); 2 jocuri cu astfel de avertismente.

## Toate scenariile

Jocuri: 20, echipe per joc: 17.6.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 25% | 45% | 60% | 0% | 7.25 ± 3.04 | 61% | 0.765 ± 0.148 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -568 227 ± 585 297 | -24 803 ± 16 198 | 38 828 ± 536 907 | -582 252 ± 543 774 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 2 265 766 | 2 833 993 | 2 527 010 | 1 664 337 |
| Plătit la licitație | 78 313 | 53 510 | 54 310 | 46 739 |
| Profit din operare | 2 244 080 | 2 787 503 | 2 481 320 | 1 611 076 |
| Magazine | 1.80 | 2.00 | 1.96 | 1.79 |
| Clienți la primul tick | 396 | 457 | 410 | 295 |
| Clienți la ultimul tick | 392 | 451 | 411 | 295 |
| Clienți × tick-uri | 256 964 | 254 295 | 232 504 | 170 633 |
| Profit per client și tick | 9.51 | 10.35 | 10.16 | 9.70 |
| ... față de maximul teoretic | 75% | 81% | 80% | 76% |
| Preț mediu de vânzare | 41.0 | 41.6 | 40.8 | 40.1 |
| Cost net per unitate primită | 23.41 | 22.14 | 22.27 | 22.86 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.3% | 0.6% | 0.4% | 0.8% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 2% | 1% | 1% | 1% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 1% | 1% | 1% | 1% |
| Primul tick cu vânzări | 2.0 | 2.2 | 2.2 | 2.2 |
| Profit realizat / profit optim pe tick | 94% | 95% | 95% | 94% |
| Pierdere din preț față de optimul pe tick | 232 079 | 101 389 | 120 556 | 121 973 |
| Pierdere din lipsă de stoc | 2 287 | 7 582 | 2 315 | 926 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 783 341 | 342 388 | 361 284 | 439 611 |
| Stoc rămas la final (valoare) | 7 264 | 3 576 | 4 190 | 3 707 |
| Contracte rămase la final (valoare) | 16 993 | 31 019 | 27 387 | 22 225 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.85 | 3.99 | 4.00 | 3.99 |
| Unități vândute / cerere la preț zero | 37% | 36% | 37% | 38% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 655 | 695 | 705 | 679 |
| Retrospectiv: cât ar fi costat acea pereche | 61 061 | 70 125 | 70 536 | 71 798 |
| Clienți obținuți / clienți posibili retrospectiv | 60% | 68% | 60% | 44% |

Cine a terminat peste SpiceBot: `kelly_bidder` (11), `bandit_pricer` (9), `SpiceBot` (8), `monopolist` (8), `minimax_regret` (8), `price_warrior` (7), `zone_average_follower` (7), `zone_diversifier` (7), `claude_plan` (7), `lookahead_optimizer` (6), `gemini_plan` (6), `shark` (6).

## Scenariul `concurs-300`

Jocuri: 6, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 50% | 83% | 83% | 0% | 3.17 ± 3.48 | 89% | 1.035 ± 0.220 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| 22 470 ± 324 860 | -33 380 ± 18 943 | 122 593 ± 336 049 | -66 744 ± 47 230 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 570 624 | 1 548 155 | 1 402 738 | 1 028 156 |
| Plătit la licitație | 83 334 | 49 954 | 54 904 | 47 837 |
| Profit din operare | 1 553 958 | 1 498 109 | 1 357 642 | 975 994 |
| Magazine | 2.00 | 2.00 | 1.96 | 1.89 |
| Clienți la primul tick | 516 | 474 | 433 | 317 |
| Clienți la ultimul tick | 485 | 451 | 435 | 318 |
| Clienți × tick-uri | 148 461 | 136 496 | 130 565 | 95 368 |
| Profit per client și tick | 10.52 | 11.01 | 10.43 | 10.28 |
| ... față de maximul teoretic | 84% | 88% | 83% | 82% |
| Preț mediu de vânzare | 40.8 | 41.1 | 39.2 | 38.6 |
| Cost net per unitate primită | 21.65 | 20.62 | 21.17 | 21.27 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.2% | 0.5% | 0.5% | 0.8% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 1% | 0% | 0% | 0% |
| Tick-uri sub ținta de servire | 0% | 1% | 0% | 0% |
| Tick-uri cu raftul golit | 1% | 1% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.0 | 2.1 |
| Profit realizat / profit optim pe tick | 97% | 97% | 96% | 95% |
| Pierdere din preț față de optimul pe tick | 46 362 | 47 643 | 71 778 | 59 916 |
| Pierdere din lipsă de stoc | 2 767 | 8 240 | 2 505 | 794 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 261 587 | 163 722 | 211 278 | 163 923 |
| Stoc rămas la final (valoare) | 8 893 | 3 066 | 5 016 | 4 059 |
| Contracte rămase la final (valoare) | 21 088 | 21 076 | 24 713 | 16 476 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.75 | 3.92 | 4.08 | 4.06 |
| Unități vândute / cerere la preț zero | 37% | 36% | 39% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 685 | 721 | 730 | 702 |
| Retrospectiv: cât ar fi costat acea pereche | 75 018 | 74 752 | 74 150 | 79 461 |
| Clienți obținuți / clienți posibili retrospectiv | 75% | 66% | 60% | 46% |

Cine a terminat peste SpiceBot: `pid_controller` (1), `shark` (1), `supply_ladder` (1), `kelly_bidder` (1), `SpiceBot 60/60` (1), `lookahead_optimizer` (1), `minimax_regret` (1), `zone_diversifier` (1), `bandit_pricer` (1), `zone_average_follower` (1), `monopolist` (1), `price_warrior` (1).

## Scenariul `concurs-1800`

Jocuri: 4, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 25% | 50% | 75% | 0% | 4.00 ± 3.49 | 84% | 0.865 ± 0.290 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -1 464 228 ± 2 797 258 | -41 075 ± 27 684 | 1 386 223 ± 2 038 740 | -2 809 376 ± 1 188 196 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 8 001 046 | 9 465 274 | 8 546 989 | 5 403 688 |
| Plătit la licitație | 83 096 | 42 021 | 52 804 | 49 088 |
| Profit din operare | 7 984 142 | 9 407 295 | 8 499 793 | 5 352 776 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.82 |
| Clienți la primul tick | 468 | 451 | 418 | 330 |
| Clienți la ultimul tick | 518 | 472 | 432 | 327 |
| Clienți × tick-uri | 970 171 | 843 245 | 785 004 | 586 945 |
| Profit per client și tick | 8.14 | 11.17 | 10.80 | 9.24 |
| ... față de maximul teoretic | 65% | 88% | 85% | 73% |
| Preț mediu de vânzare | 38.1 | 40.8 | 40.5 | 39.6 |
| Cost net per unitate primită | 24.79 | 21.18 | 21.70 | 23.82 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 1.1% | 1.5% | 0.8% | 2.0% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 1% | 0% | 0% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 0% | 5% | 1% | 0% |
| Primul tick cu vânzări | 2.0 | 2.5 | 2.1 | 2.1 |
| Profit realizat / profit optim pe tick | 91% | 97% | 96% | 94% |
| Pierdere din preț față de optimul pe tick | 1 030 826 | 316 432 | 387 408 | 435 582 |
| Pierdere din lipsă de stoc | 4 898 | 25 047 | 6 262 | 1 836 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 3 306 384 | 995 894 | 1 132 454 | 1 692 481 |
| Stoc rămas la final (valoare) | 8 294 | 3 879 | 4 957 | 5 359 |
| Contracte rămase la final (valoare) | 23 559 | 96 632 | 65 596 | 61 704 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 5.00 | 5.00 | 4.87 | 4.64 |
| Unități vândute / cerere la preț zero | 41% | 38% | 38% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 687 | 729 | 739 | 713 |
| Retrospectiv: cât ar fi costat acea pereche | 44 537 | 58 770 | 58 934 | 53 122 |
| Clienți obținuți / clienți posibili retrospectiv | 68% | 64% | 58% | 47% |

Cine a terminat peste SpiceBot: `minimax_regret` (2), `bandit_pricer` (2), `gemini_plan` (1), `kelly_bidder` (1), `lookahead_optimizer` (1), `pid_controller` (1), `claude_plan` (1), `SpiceBot` (1), `monopolist` (1), `price_warrior` (1).

## Scenariul `licitatie-paralela-300`

Jocuri: 3, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 0% | 0% | 0% | 0% | 18.33 ± 1.31 | 9% | 0.304 ± 0.113 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -1 384 848 ± 190 247 | 40 161 ± 18 343 | -1 434 500 ± 201 270 | 9 491 ± 7 859 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 608 805 | 1 993 653 | 1 628 119 | 1 119 773 |
| Plătit la licitație | 29 818 | 69 979 | 62 062 | 51 388 |
| Profit din operare | 538 622 | 1 963 631 | 1 590 181 | 1 071 161 |
| Magazine | 1.67 | 2.00 | 2.00 | 1.93 |
| Clienți la primul tick | 174 | 646 | 511 | 344 |
| Clienți la ultimul tick | 160 | 607 | 486 | 344 |
| Clienți × tick-uri | 49 735 | 186 782 | 148 968 | 103 224 |
| Profit per client și tick | 10.78 | 10.52 | 10.70 | 10.34 |
| ... față de maximul teoretic | 85% | 83% | 84% | 81% |
| Preț mediu de vânzare | 40.6 | 43.0 | 42.3 | 40.3 |
| Cost net per unitate primită | 22.36 | 23.15 | 22.59 | 22.65 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.0% | 0.3% | 0.2% | 0.9% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 0% | 0% | 0% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 0% | 0% | 0% | 1% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.1 | 2.1 |
| Profit realizat / profit optim pe tick | 97% | 97% | 96% | 95% |
| Pierdere din preț față de optimul pe tick | 18 251 | 75 126 | 67 016 | 65 066 |
| Pierdere din lipsă de stoc | 635 | 0 | 246 | 612 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 75 611 | 346 262 | 245 712 | 182 375 |
| Stoc rămas la final (valoare) | 8 303 | 5 918 | 5 308 | 4 688 |
| Contracte rămase la final (valoare) | 7 314 | 14 974 | 21 605 | 16 414 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.70 | 3.62 | 3.79 | 4.06 |
| Unități vândute / cerere la preț zero | 40% | 35% | 37% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 808 | 834 | 867 | 845 |
| Retrospectiv: cât ar fi costat acea pereche | 74 381 | 67 882 | 70 348 | 73 049 |
| Clienți obținuți / clienți posibili retrospectiv | 22% | 78% | 60% | 41% |

Cine a terminat peste SpiceBot: `lookahead_optimizer` (3), `scoreboard_gambler` (3), `SpiceBot` (3), `gemini_plan` (3), `kelly_bidder` (3), `monopolist` (3), `bandit_pricer` (3), `shark` (3), `pid_controller` (3), `tit_for_tat` (3), `supply_ladder` (3), `price_warrior` (3).

## Scenariul `harta-default-20-echipe-300`

Jocuri: 3, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 0% | 0% | 33% | 0% | 12.67 ± 8.49 | 39% | 0.506 ± 0.285 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -428 603 ± 281 307 | -9 375 ± 5 167 | -433 758 ± 247 887 | 14 531 ± 33 258 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 410 127 | 838 730 | 672 921 | 446 726 |
| Plătit la licitație | 97 000 | 87 625 | 76 594 | 62 589 |
| Profit din operare | 407 127 | 826 355 | 649 515 | 409 316 |
| Magazine | 1.00 | 2.00 | 1.83 | 1.21 |
| Clienți la primul tick | 136 | 262 | 214 | 134 |
| Clienți la ultimul tick | 128 | 273 | 211 | 134 |
| Clienți × tick-uri | 39 514 | 81 624 | 63 680 | 40 241 |
| Profit per client și tick | 10.33 | 10.10 | 10.27 | 10.29 |
| ... față de maximul teoretic | 80% | 78% | 79% | 80% |
| Preț mediu de vânzare | 39.7 | 38.3 | 38.5 | 38.7 |
| Cost net per unitate primită | 21.93 | 21.74 | 21.38 | 21.47 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.0% | 0.0% | 0.0% | 0.4% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 0% | 0% | 0% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 1% | 0% | 2% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.0 | 2.3 |
| Profit realizat / profit optim pe tick | 97% | 95% | 95% | 96% |
| Pierdere din preț față de optimul pe tick | 14 568 | 47 922 | 40 904 | 24 634 |
| Pierdere din lipsă de stoc | 254 | 0 | 1 152 | 299 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 92 581 | 187 199 | 136 531 | 89 214 |
| Stoc rămas la final (valoare) | 4 500 | 2 298 | 1 665 | 1 818 |
| Contracte rămase la final (valoare) | 5 598 | 4 260 | 7 525 | 5 565 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.70 | 4.18 | 3.95 | 4.00 |
| Unități vândute / cerere la preț zero | 39% | 41% | 40% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 332 | 329 | 334 | 336 |
| Retrospectiv: cât ar fi costat acea pereche | 80 638 | 77 983 | 79 242 | 80 096 |
| Clienți obținuți / clienți posibili retrospectiv | 41% | 80% | 64% | 40% |

Cine a terminat peste SpiceBot: `zone_diversifier` (3), `kelly_bidder` (3), `bandit_pricer` (3), `minimax_regret` (2), `shark` (2), `scoreboard_gambler` (2), `SpiceBot` (2), `supply_ladder` (2), `market_controller` (2), `SpiceBot 60/60` (2), `tit_for_tat` (2), `gemini_plan` (2).

## Scenariul `local-8-echipe-50`

Jocuri: 4, echipe per joc: 8.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 25% | 50% | 75% | 0% | 4.25 ± 3.24 | 54% | 0.804 ± 0.145 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -50 522 ± 36 580 | -55 958 ± 21 403 | 25 221 ± 32 169 | -19 784 ± 9 866 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 207 650 | 258 172 | 258 172 | 200 889 |
| Plătit la licitație | 88 356 | 32 398 | 32 398 | 27 366 |
| Profit din operare | 196 006 | 190 570 | 190 570 | 128 255 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.93 |
| Clienți la primul tick | 506 | 442 | 442 | 311 |
| Clienți la ultimul tick | 498 | 445 | 445 | 312 |
| Clienți × tick-uri | 25 020 | 22 182 | 22 182 | 15 568 |
| Profit per client și tick | 7.80 | 8.61 | 8.61 | 8.38 |
| ... față de maximul teoretic | 60% | 66% | 66% | 65% |
| Preț mediu de vânzare | 45.4 | 44.3 | 44.3 | 43.7 |
| Cost net per unitate primită | 26.57 | 24.91 | 24.91 | 25.51 |
| Cerere servită | 99% | 100% | 100% | 99% |
| Marfă pierdută la livrare | 0.1% | 0.4% | 0.4% | 0.1% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 6% | 4% | 4% | 4% |
| Tick-uri sub ținta de servire | 1% | 0% | 0% | 1% |
| Tick-uri cu raftul golit | 4% | 0% | 0% | 2% |
| Primul tick cu vânzări | 2.0 | 2.8 | 2.8 | 2.4 |
| Profit realizat / profit optim pe tick | 88% | 91% | 91% | 92% |
| Pierdere din preț față de optimul pe tick | 35 412 | 26 766 | 26 766 | 17 132 |
| Pierdere din lipsă de stoc | 1 722 | 504 | 504 | 919 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 91 797 | 70 366 | 70 366 | 55 997 |
| Stoc rămas la final (valoare) | 5 085 | 3 240 | 3 240 | 2 208 |
| Contracte rămase la final (valoare) | 20 090 | 12 422 | 12 422 | 8 222 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.10 | 3.19 | 3.19 | 3.17 |
| Unități vândute / cerere la preț zero | 28% | 30% | 30% | 31% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 707 | 790 | 790 | 744 |
| Retrospectiv: cât ar fi costat acea pereche | 31 976 | 70 331 | 70 331 | 71 818 |
| Clienți obținuți / clienți posibili retrospectiv | 73% | 58% | 58% | 42% |

Cine a terminat peste SpiceBot: `kelly_bidder` (3), `monopolist` (2), `claude_plan` (2), `zone_average_follower` (2), `SpiceBot` (2), `supply_baron` (1), `SpiceBot 60/60` (1).
