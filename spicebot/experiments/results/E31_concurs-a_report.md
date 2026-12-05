# Radiografia campaniei `concurs-a`

Intrarea analizată: **SpiceBot**. Meciuri: 34; jocuri verificate și folosite: **33**; jocuri lăsate deoparte: 1.

Un joc este folosit doar dacă reconstituirea lui din jurnalul serverului oficial dă, tick cu tick și la final, exact cifrele serverului și dacă toți boții au jucat fără termene ratate.

În jocurile folosite: 1 termene ratate de boți (toate ale adversarilor, altfel jocul ar fi fost lăsat deoparte); 51 din 21867 tick-uri întârziate cu peste jumătate de interval (cel mai lung: 1 233 ms); 9 jocuri cu astfel de avertismente.

## Toate scenariile

Jocuri: 33, echipe per joc: 17.8.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 15% | 39% | 58% | 0% | 6.58 ± 1.78 | 66% | 0.761 ± 0.073 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -887 170 ± 420 224 | 20 969 ± 7 847 | -835 756 ± 396 356 | -72 383 ± 145 733 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 2 643 805 | 3 530 975 | 3 057 783 | 2 035 432 |
| Plătit la licitație | 35 351 | 56 320 | 52 384 | 45 978 |
| Profit din operare | 2 579 156 | 3 487 295 | 3 010 168 | 1 981 409 |
| Magazine | 1.88 | 1.97 | 1.95 | 1.81 |
| Clienți la primul tick | 330 | 460 | 413 | 310 |
| Clienți la ultimul tick | 329 | 477 | 423 | 310 |
| Clienți × tick-uri | 263 374 | 347 504 | 299 057 | 215 190 |
| Profit per client și tick | 10.07 | 9.91 | 9.86 | 9.30 |
| ... față de maximul teoretic | 79% | 78% | 78% | 73% |
| Preț mediu de vânzare | 40.0 | 40.0 | 39.6 | 39.6 |
| Cost net per unitate primită | 22.19 | 22.23 | 22.22 | 23.01 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.2% | 0.6% | 0.8% | 0.9% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 1% | 1% | 1% | 2% |
| Tick-uri sub ținta de servire | 0% | 1% | 1% | 0% |
| Tick-uri cu raftul golit | 1% | 1% | 1% | 0% |
| Primul tick cu vânzări | 2.1 | 2.3 | 2.3 | 2.4 |
| Profit realizat / profit optim pe tick | 96% | 94% | 94% | 92% |
| Pierdere din preț față de optimul pe tick | 213 712 | 216 025 | 181 304 | 166 469 |
| Pierdere din lipsă de stoc | 1 231 | 733 | 820 | 564 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 544 990 | 684 740 | 595 478 | 575 231 |
| Stoc rămas la final (valoare) | 7 944 | 3 494 | 3 947 | 3 532 |
| Contracte rămase la final (valoare) | 13 091 | 35 524 | 26 546 | 25 329 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.98 | 4.11 | 4.09 | 3.96 |
| Unități vândute / cerere la preț zero | 38% | 38% | 38% | 38% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 717 | 727 | 729 | 692 |
| Retrospectiv: cât ar fi costat acea pereche | 70 998 | 71 130 | 68 303 | 70 200 |
| Clienți obținuți / clienți posibili retrospectiv | 46% | 64% | 57% | 45% |

Cine a terminat peste SpiceBot: `kelly_bidder` (16), `zone_diversifier` (15), `scoreboard_gambler` (13), `zone_average_follower` (13), `minimax_regret` (12), `claude_plan` (11), `monopolist` (11), `gemini_plan` (11), `tit_for_tat` (10), `bandit_pricer` (9), `Copie SpiceBot` (9), `shark` (8).

## Scenariul `concurs-1800`

Jocuri: 5, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 0% | 40% | 60% | 0% | 6.00 ± 3.45 | 74% | 0.784 ± 0.101 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -2 169 824 ± 1 025 336 | 17 886 ± 27 231 | -1 581 158 ± 1 053 433 | -606 551 ± 745 826 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 7 736 340 | 9 906 164 | 8 629 272 | 5 631 847 |
| Plătit la licitație | 39 580 | 57 465 | 55 812 | 49 502 |
| Profit din operare | 7 675 920 | 9 863 629 | 8 585 084 | 5 581 349 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.94 |
| Clienți la primul tick | 385 | 476 | 427 | 342 |
| Clienți la ultimul tick | 424 | 514 | 455 | 340 |
| Clienți × tick-uri | 798 374 | 948 095 | 834 728 | 610 174 |
| Profit per client și tick | 9.72 | 10.44 | 10.32 | 9.32 |
| ... față de maximul teoretic | 77% | 82% | 81% | 73% |
| Preț mediu de vânzare | 37.8 | 40.2 | 39.5 | 39.1 |
| Cost net per unitate primită | 22.05 | 21.93 | 21.83 | 23.10 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.4% | 0.9% | 0.9% | 1.9% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 0% | 0% | 0% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 0% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.0 | 2.1 |
| Profit realizat / profit optim pe tick | 94% | 97% | 96% | 95% |
| Pierdere din preț față de optimul pe tick | 689 731 | 331 661 | 398 727 | 417 156 |
| Pierdere din lipsă de stoc | 1 748 | 0 | 0 | 655 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 1 818 686 | 1 855 494 | 1 642 107 | 1 757 922 |
| Stoc rămas la final (valoare) | 9 093 | 5 448 | 5 339 | 5 573 |
| Contracte rămase la final (valoare) | 19 170 | 108 567 | 83 104 | 94 266 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 5.00 | 5.00 | 4.95 | 4.55 |
| Unități vândute / cerere la preț zero | 41% | 38% | 39% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 698 | 737 | 740 | 721 |
| Retrospectiv: cât ar fi costat acea pereche | 86 684 | 71 956 | 74 781 | 77 908 |
| Clienți obținuți / clienți posibili retrospectiv | 55% | 65% | 58% | 48% |

Cine a terminat peste SpiceBot: `market_controller` (3), `kelly_bidder` (3), `bandit_pricer` (2), `minimax_regret` (2), `scoreboard_gambler` (2), `zone_average_follower` (2), `gemini_plan` (2), `zone_diversifier` (2), `supply_baron` (1), `pid_controller` (1), `claude_plan` (1), `price_warrior` (1).

## Scenariul `concurs-1800-lungime-anuntata`

Jocuri: 4, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 0% | 25% | 75% | 0% | 5.75 ± 3.78 | 75% | 0.738 ± 0.172 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -2 617 478 ± 1 847 934 | 35 404 ± 12 433 | -2 764 583 ± 1 691 460 | 111 700 ± 616 662 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 7 029 574 | 9 647 053 | 8 258 856 | 5 357 644 |
| Plătit la licitație | 30 327 | 65 731 | 54 497 | 52 531 |
| Profit din operare | 6 959 901 | 9 612 784 | 8 213 353 | 5 310 175 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.91 |
| Clienți la primul tick | 331 | 482 | 440 | 338 |
| Clienți la ultimul tick | 367 | 573 | 476 | 336 |
| Clienți × tick-uri | 727 672 | 1 020 152 | 844 383 | 601 948 |
| Profit per client și tick | 9.57 | 9.45 | 9.78 | 9.17 |
| ... față de maximul teoretic | 76% | 75% | 78% | 73% |
| Preț mediu de vânzare | 36.0 | 37.0 | 38.2 | 38.2 |
| Cost net per unitate primită | 21.21 | 21.73 | 21.66 | 22.60 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.2% | 2.0% | 3.1% | 1.7% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 0% | 0% | 0% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 0% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.1 | 2.1 |
| Profit realizat / profit optim pe tick | 91% | 92% | 94% | 94% |
| Pierdere din preț față de optimul pe tick | 770 258 | 1 002 278 | 637 966 | 525 970 |
| Pierdere din lipsă de stoc | 1 532 | 14 | 3 | 508 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 1 390 530 | 2 173 134 | 1 787 972 | 1 734 195 |
| Stoc rămas la final (valoare) | 11 354 | 4 723 | 6 802 | 5 274 |
| Contracte rămase la final (valoare) | 6 247 | 11 482 | 9 115 | 5 931 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 4.99 | 5.00 | 4.76 | 4.40 |
| Unități vândute / cerere la preț zero | 43% | 42% | 40% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 759 | 775 | 750 | 717 |
| Retrospectiv: cât ar fi costat acea pereche | 55 504 | 71 712 | 65 533 | 67 785 |
| Clienți obținuți / clienți posibili retrospectiv | 45% | 62% | 59% | 48% |

Cine a terminat peste SpiceBot: `tit_for_tat` (3), `bandit_pricer` (2), `scoreboard_gambler` (2), `zone_average_follower` (2), `monopolist` (2), `zone_diversifier` (1), `pid_controller` (1), `leader_hunter` (1), `claude_plan` (1), `kelly_bidder` (1), `price_warrior` (1), `supply_ladder` (1).

## Scenariul `concurs-300`

Jocuri: 6, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 17% | 67% | 67% | 0% | 5.83 ± 5.67 | 75% | 0.828 ± 0.150 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -278 097 ± 234 953 | 23 040 ± 12 763 | -301 505 ± 251 169 | 367 ± 54 954 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 323 720 | 1 601 818 | 1 407 184 | 1 063 458 |
| Plătit la licitație | 38 262 | 61 303 | 61 919 | 48 496 |
| Profit din operare | 1 261 983 | 1 563 120 | 1 369 103 | 1 011 954 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.92 |
| Clienți la primul tick | 396 | 513 | 439 | 330 |
| Clienți la ultimul tick | 378 | 468 | 432 | 330 |
| Clienți × tick-uri | 116 281 | 144 115 | 130 596 | 98 958 |
| Profit per client și tick | 10.87 | 10.91 | 10.50 | 10.25 |
| ... față de maximul teoretic | 84% | 85% | 81% | 79% |
| Preț mediu de vânzare | 40.8 | 41.8 | 40.5 | 39.9 |
| Cost net per unitate primită | 21.96 | 21.70 | 22.16 | 22.32 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.1% | 0.1% | 0.3% | 0.9% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 0% | 1% | 1% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 0% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.2 | 2.1 | 2.1 |
| Profit realizat / profit optim pe tick | 98% | 97% | 96% | 95% |
| Pierdere din preț față de optimul pe tick | 29 842 | 65 290 | 67 522 | 60 973 |
| Pierdere din lipsă de stoc | 1 086 | 0 | 227 | 408 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 216 632 | 235 713 | 254 408 | 208 844 |
| Stoc rămas la final (valoare) | 9 725 | 2 913 | 3 855 | 3 648 |
| Contracte rămase la final (valoare) | 17 262 | 52 737 | 27 554 | 20 072 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.82 | 3.55 | 3.93 | 4.04 |
| Unități vândute / cerere la preț zero | 38% | 36% | 39% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 694 | 741 | 759 | 695 |
| Retrospectiv: cât ar fi costat acea pereche | 67 862 | 79 014 | 68 170 | 75 790 |
| Clienți obținuți / clienți posibili retrospectiv | 57% | 71% | 59% | 48% |

Cine a terminat peste SpiceBot: `gemini_plan` (3), `tit_for_tat` (2), `pid_controller` (2), `kelly_bidder` (2), `zone_average_follower` (2), `claude_plan` (2), `zone_diversifier` (2), `monopolist` (2), `shark` (2), `rating_builder` (1), `price_warrior` (1), `lookahead_optimizer` (1).

## Scenariul `copii-spicebot-300`

Jocuri: 4, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 50% | 50% | 50% | 0% | 8.00 ± 8.54 | 63% | 0.819 ± 0.385 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -343 204 ± 704 035 | 19 488 ± 26 727 | -363 676 ± 758 737 | 984 ± 41 724 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 279 967 | 1 623 171 | 1 477 567 | 1 063 259 |
| Plătit la licitație | 32 782 | 52 270 | 47 398 | 37 853 |
| Profit din operare | 1 212 749 | 1 575 441 | 1 424 965 | 1 001 112 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.87 |
| Clienți la primul tick | 405 | 497 | 457 | 325 |
| Clienți la ultimul tick | 374 | 521 | 451 | 327 |
| Clienți × tick-uri | 115 829 | 154 811 | 135 902 | 97 837 |
| Profit per client și tick | 10.35 | 10.25 | 10.57 | 10.28 |
| ... față de maximul teoretic | 85% | 84% | 86% | 84% |
| Preț mediu de vânzare | 39.3 | 38.5 | 39.5 | 38.4 |
| Cost net per unitate primită | 21.17 | 20.96 | 20.65 | 20.74 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.3% | 0.1% | 0.2% | 0.7% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 0% | 0% | 1% | 1% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 0% | 0% | 1% | 0% |
| Primul tick cu vânzări | 2.5 | 2.5 | 2.5 | 2.6 |
| Profit realizat / profit optim pe tick | 98% | 96% | 97% | 96% |
| Pierdere din preț față de optimul pe tick | 26 487 | 73 323 | 47 948 | 50 633 |
| Pierdere din lipsă de stoc | 1 302 | 637 | 1 018 | 646 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 206 136 | 241 009 | 185 206 | 145 373 |
| Stoc rămas la final (valoare) | 8 962 | 6 275 | 5 781 | 4 617 |
| Contracte rămase la final (valoare) | 16 390 | 14 264 | 17 920 | 16 374 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.78 | 4.32 | 4.02 | 4.10 |
| Unități vândute / cerere la preț zero | 38% | 39% | 38% | 39% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 766 | 821 | 819 | 726 |
| Retrospectiv: cât ar fi costat acea pereche | 63 518 | 63 340 | 64 327 | 63 961 |
| Clienți obținuți / clienți posibili retrospectiv | 54% | 61% | 56% | 45% |

Cine a terminat peste SpiceBot: `Copie SpiceBot` (9), `scoreboard_gambler` (2), `zone_diversifier` (2), `kelly_bidder` (2), `minimax_regret` (2), `gemini_plan` (2), `claude_plan` (2), `monopolist` (1), `zone_average_follower` (1), `lookahead_optimizer` (1), `price_warrior` (1), `supply_ladder` (1).

## Scenariul `licitatie-paralela-300`

Jocuri: 4, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 0% | 25% | 25% | 0% | 9.00 ± 5.25 | 58% | 0.583 ± 0.198 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -881 560 ± 561 130 | 31 098 ± 26 029 | -920 478 ± 592 867 | 7 820 ± 39 161 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 097 410 | 1 978 970 | 1 570 624 | 1 035 546 |
| Plătit la licitație | 38 672 | 69 770 | 63 820 | 48 051 |
| Profit din operare | 1 036 082 | 1 948 740 | 1 534 444 | 983 597 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.92 |
| Clienți la primul tick | 342 | 621 | 500 | 327 |
| Clienți la ultimul tick | 316 | 625 | 517 | 329 |
| Clienți × tick-uri | 98 672 | 187 215 | 153 737 | 98 425 |
| Profit per client și tick | 10.52 | 10.42 | 9.97 | 10.05 |
| ... față de maximul teoretic | 85% | 84% | 81% | 81% |
| Preț mediu de vânzare | 39.2 | 41.1 | 37.8 | 38.4 |
| Cost net per unitate primită | 21.34 | 21.52 | 21.39 | 21.41 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.3% | 0.3% | 0.3% | 0.6% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 0% | 0% | 0% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 0% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.0 | 2.1 |
| Profit realizat / profit optim pe tick | 97% | 96% | 93% | 94% |
| Pierdere din preț față de optimul pe tick | 36 386 | 98 826 | 124 599 | 79 443 |
| Pierdere din lipsă de stoc | 1 626 | 0 | 0 | 234 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 150 406 | 277 290 | 251 743 | 161 341 |
| Stoc rămas la final (valoare) | 11 040 | 3 058 | 3 840 | 3 428 |
| Contracte rămase la final (valoare) | 13 275 | 30 765 | 19 523 | 17 862 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.68 | 3.97 | 4.25 | 3.96 |
| Unități vândute / cerere la preț zero | 39% | 36% | 41% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 883 | 887 | 889 | 843 |
| Retrospectiv: cât ar fi costat acea pereche | 82 579 | 83 211 | 77 991 | 76 648 |
| Clienți obținuți / clienți posibili retrospectiv | 39% | 71% | 57% | 40% |

Cine a terminat peste SpiceBot: `kelly_bidder` (4), `zone_diversifier` (4), `minimax_regret` (3), `leader_hunter` (2), `zone_average_follower` (2), `supply_ladder` (2), `shark` (2), `bandit_pricer` (2), `scoreboard_gambler` (2), `market_controller` (2), `tit_for_tat` (1), `claude_plan` (1).

## Scenariul `harta-default-20-echipe-300`

Jocuri: 4, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 0% | 0% | 25% | 0% | 9.75 ± 3.24 | 54% | 0.590 ± 0.146 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -302 664 ± 117 105 | 35 548 ± 11 741 | -360 075 ± 129 723 | 21 864 ± 6 509 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 430 311 | 732 975 | 659 355 | 429 239 |
| Plătit la licitație | 46 267 | 81 814 | 72 544 | 60 209 |
| Profit din operare | 376 578 | 714 789 | 631 900 | 389 448 |
| Magazine | 1.00 | 2.00 | 1.81 | 1.21 |
| Clienți la primul tick | 122 | 228 | 212 | 135 |
| Clienți la ultimul tick | 115 | 253 | 210 | 135 |
| Clienți × tick-uri | 35 948 | 72 932 | 63 386 | 40 427 |
| Profit per client și tick | 10.46 | 9.82 | 10.02 | 9.81 |
| ... față de maximul teoretic | 81% | 76% | 77% | 76% |
| Preț mediu de vânzare | 39.7 | 37.7 | 38.5 | 37.9 |
| Cost net per unitate primită | 21.79 | 21.94 | 21.75 | 21.74 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.0% | 0.0% | 0.2% | 0.6% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 0% | 0% | 0% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 0% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.4 | 2.4 |
| Profit realizat / profit optim pe tick | 98% | 94% | 95% | 93% |
| Pierdere din preț față de optimul pe tick | 10 094 | 53 833 | 44 116 | 39 044 |
| Pierdere din lipsă de stoc | 16 | 0 | 0 | 54 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 80 753 | 179 838 | 148 626 | 97 416 |
| Stoc rămas la final (valoare) | 4 540 | 1 962 | 2 051 | 1 614 |
| Contracte rămase la final (valoare) | 5 066 | 4 847 | 10 334 | 6 524 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.71 | 4.30 | 3.88 | 3.79 |
| Unități vândute / cerere la preț zero | 39% | 41% | 40% | 41% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 367 | 368 | 375 | 365 |
| Retrospectiv: cât ar fi costat acea pereche | 76 923 | 83 330 | 83 154 | 81 611 |
| Clienți obținuți / clienți posibili retrospectiv | 34% | 63% | 57% | 37% |

Cine a terminat peste SpiceBot: `zone_diversifier` (4), `scoreboard_gambler` (4), `minimax_regret` (4), `monopolist` (3), `leader_hunter` (3), `gemini_plan` (3), `tit_for_tat` (2), `bandit_pricer` (2), `shark` (2), `kelly_bidder` (2), `zone_average_follower` (1), `supply_baron` (1).

## Scenariul `local-8-echipe-50`

Jocuri: 6, echipe per joc: 8.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 33% | 50% | 83% | 0% | 3.67 ± 2.13 | 62% | 0.885 ± 0.120 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -29 880 ± 31 401 | -3 640 ± 9 623 | -38 315 ± 44 064 | 12 075 ± 9 448 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 212 084 | 241 964 | 241 964 | 181 084 |
| Plătit la licitație | 24 486 | 20 846 | 20 846 | 30 702 |
| Profit din operare | 136 569 | 162 809 | 162 809 | 111 785 |
| Magazine | 2.00 | 1.83 | 1.83 | 1.83 |
| Clienți la primul tick | 296 | 404 | 404 | 341 |
| Clienți la ultimul tick | 299 | 410 | 410 | 340 |
| Clienți × tick-uri | 14 884 | 20 338 | 20 338 | 17 016 |
| Profit per client și tick | 9.16 | 8.25 | 8.25 | 6.94 |
| ... față de maximul teoretic | 71% | 64% | 64% | 54% |
| Preț mediu de vânzare | 44.7 | 41.8 | 41.8 | 43.1 |
| Cost net per unitate primită | 24.70 | 24.89 | 24.89 | 27.31 |
| Cerere servită | 99% | 98% | 98% | 99% |
| Marfă pierdută la livrare | 0.0% | 0.7% | 0.7% | 0.1% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 2% | 5% | 5% | 9% |
| Tick-uri sub ținta de servire | 1% | 3% | 3% | 1% |
| Tick-uri cu raftul golit | 2% | 5% | 5% | 2% |
| Primul tick cu vânzări | 2.0 | 3.0 | 3.0 | 3.2 |
| Profit realizat / profit optim pe tick | 95% | 89% | 89% | 82% |
| Pierdere din preț față de optimul pe tick | 8 647 | 27 625 | 27 625 | 43 583 |
| Pierdere din lipsă de stoc | 1 243 | 3 600 | 3 600 | 1 187 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 46 694 | 69 930 | 69 930 | 64 441 |
| Stoc rămas la final (valoare) | 2 457 | 1 086 | 1 086 | 1 177 |
| Contracte rămase la final (valoare) | 11 444 | 11 267 | 11 267 | 9 557 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.13 | 3.18 | 3.18 | 3.12 |
| Unități vândute / cerere la preț zero | 31% | 32% | 32% | 29% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 816 | 746 | 746 | 745 |
| Retrospectiv: cât ar fi costat acea pereche | 64 710 | 51 178 | 51 178 | 52 052 |
| Clienți obținuți / clienți posibili retrospectiv | 36% | 54% | 54% | 46% |

Cine a terminat peste SpiceBot: `claude_plan` (4), `supply_baron` (3), `zone_average_follower` (3), `monopolist` (2), `kelly_bidder` (2), `price_warrior` (1), `shark` (1).

## Jocuri lăsate deoparte

- `concurs-a-m016` (concurs-1800-lungime-anuntata): SpiceBot: uncertain_writes=4
