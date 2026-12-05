# Radiografia campaniei `concurs-c-mini`

Intrarea analizată: **SpiceBot 60/60**. Meciuri: 14; jocuri verificate și folosite: **14**; jocuri lăsate deoparte: 0.

Un joc este folosit doar dacă reconstituirea lui din jurnalul serverului oficial dă, tick cu tick și la final, exact cifrele serverului și dacă toți boții au jucat fără termene ratate.

În jocurile folosite: 0 termene ratate de boți (toate ale adversarilor, altfel jocul ar fi fost lăsat deoparte); 0 din 2686 tick-uri întârziate cu peste jumătate de interval (cel mai lung: 643 ms); 0 jocuri cu astfel de avertismente.

## Toate scenariile

Jocuri: 14, echipe per joc: 14.9.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 36% | 71% | 93% | 0% | 3.29 ± 1.65 | 83% | 1.012 ± 0.159 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -44 656 ± 130 840 | -5 453 ± 15 840 | -74 282 ± 146 339 | 35 079 ± 23 941 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 744 414 | 789 070 | 712 068 | 499 602 |
| Plătit la licitație | 58 624 | 53 171 | 45 996 | 42 065 |
| Profit din operare | 703 038 | 742 241 | 658 064 | 441 666 |
| Magazine | 1.79 | 2.00 | 1.95 | 1.55 |
| Clienți la primul tick | 394 | 412 | 380 | 264 |
| Clienți la ultimul tick | 385 | 408 | 378 | 264 |
| Clienți × tick-uri | 67 336 | 74 781 | 66 184 | 45 286 |
| Profit per client și tick | 9.97 | 9.15 | 9.22 | 8.95 |
| ... față de maximul teoretic | 77% | 71% | 71% | 69% |
| Preț mediu de vânzare | 42.6 | 41.8 | 41.6 | 40.8 |
| Cost net per unitate primită | 23.22 | 24.14 | 23.99 | 23.88 |
| Cerere servită | 99% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.1% | 0.3% | 0.4% | 0.5% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 1% | 2% | 2% | 3% |
| Tick-uri sub ținta de servire | 1% | 1% | 1% | 0% |
| Tick-uri cu raftul golit | 1% | 1% | 1% | 1% |
| Primul tick cu vânzări | 2.0 | 2.2 | 2.2 | 2.7 |
| Profit realizat / profit optim pe tick | 96% | 93% | 93% | 91% |
| Pierdere din preț față de optimul pe tick | 18 826 | 45 891 | 43 108 | 35 205 |
| Pierdere din lipsă de stoc | 2 037 | 663 | 608 | 581 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 146 877 | 181 382 | 156 334 | 110 068 |
| Stoc rămas la final (valoare) | 6 422 | 2 845 | 2 494 | 2 516 |
| Contracte rămase la final (valoare) | 16 535 | 15 606 | 17 693 | 11 668 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.55 | 3.62 | 3.61 | 3.63 |
| Unități vândute / cerere la preț zero | 35% | 35% | 35% | 36% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 705 | 689 | 691 | 681 |
| Retrospectiv: cât ar fi costat acea pereche | 68 680 | 66 518 | 66 476 | 71 633 |
| Clienți obținuți / clienți posibili retrospectiv | 57% | 60% | 55% | 39% |

Cine a terminat peste SpiceBot: `kelly_bidder` (7), `shark` (4), `monopolist` (3), `zone_diversifier` (3), `minimax_regret` (2), `Copie SpiceBot` (2), `zone_average_follower` (2), `claude_plan` (2), `price_warrior` (2), `scoreboard_gambler` (1), `supply_ladder` (1), `supply_baron` (1).

## Scenariul `copii-spicebot-300`

Jocuri: 4, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 25% | 50% | 75% | 0% | 5.25 ± 5.21 | 78% | 0.886 ± 0.220 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -201 766 ± 397 094 | 2 212 ± 32 810 | -245 564 ± 466 720 | 41 586 ± 65 719 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 519 350 | 1 721 116 | 1 516 553 | 1 062 436 |
| Plătit la licitație | 54 908 | 57 120 | 44 863 | 36 607 |
| Profit din operare | 1 474 258 | 1 678 236 | 1 461 416 | 999 043 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.84 |
| Clienți la primul tick | 466 | 530 | 451 | 319 |
| Clienți la ultimul tick | 446 | 538 | 472 | 320 |
| Clienți × tick-uri | 136 960 | 160 981 | 139 558 | 95 821 |
| Profit per client și tick | 10.79 | 10.40 | 10.49 | 10.48 |
| ... față de maximul teoretic | 84% | 81% | 81% | 81% |
| Preț mediu de vânzare | 42.1 | 40.6 | 40.4 | 40.3 |
| Cost net per unitate primită | 22.33 | 22.42 | 22.18 | 22.16 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.1% | 1.1% | 1.6% | 0.9% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 0% | 0% | 0% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 1% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.0 | 2.1 |
| Profit realizat / profit optim pe tick | 99% | 97% | 97% | 96% |
| Pierdere din preț față de optimul pe tick | 22 075 | 64 811 | 60 870 | 45 636 |
| Pierdere din lipsă de stoc | 3 054 | 765 | 191 | 568 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 265 409 | 341 822 | 284 040 | 196 313 |
| Stoc rămas la final (valoare) | 10 622 | 5 498 | 4 854 | 5 282 |
| Contracte rămase la final (valoare) | 20 118 | 32 097 | 41 500 | 20 824 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.95 | 4.24 | 4.28 | 4.05 |
| Unități vândute / cerere la preț zero | 36% | 38% | 39% | 39% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 821 | 796 | 853 | 781 |
| Retrospectiv: cât ar fi costat acea pereche | 63 626 | 72 371 | 69 919 | 77 746 |
| Clienți obținuți / clienți posibili retrospectiv | 56% | 66% | 54% | 41% |

Cine a terminat peste SpiceBot: `kelly_bidder` (2), `minimax_regret` (2), `Copie SpiceBot` (2), `monopolist` (2), `scoreboard_gambler` (1), `supply_ladder` (1), `supply_baron` (1), `tit_for_tat` (1), `zone_diversifier` (1), `shark` (1), `zone_average_follower` (1), `gemini_plan` (1).

## Scenariul `harta-default-20-echipe-300`

Jocuri: 4, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 25% | 75% | 100% | 0% | 2.75 ± 1.67 | 91% | 1.045 ± 0.319 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| 29 077 ± 213 675 | 16 496 ± 5 114 | -31 644 ± 181 184 | 44 225 ± 60 160 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 703 445 | 674 368 | 609 421 | 419 850 |
| Plătit la licitație | 71 839 | 88 335 | 75 480 | 57 572 |
| Profit din operare | 675 284 | 662 703 | 584 901 | 377 421 |
| Magazine | 1.25 | 2.00 | 1.81 | 1.20 |
| Clienți la primul tick | 212 | 234 | 200 | 130 |
| Clienți la ultimul tick | 203 | 224 | 187 | 130 |
| Clienți × tick-uri | 63 761 | 67 106 | 58 440 | 38 961 |
| Profit per client și tick | 10.58 | 9.92 | 10.06 | 9.85 |
| ... față de maximul teoretic | 82% | 77% | 78% | 76% |
| Preț mediu de vânzare | 39.5 | 38.9 | 38.4 | 38.1 |
| Cost net per unitate primită | 21.55 | 21.91 | 21.62 | 21.73 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.1% | 0.0% | 0.0% | 0.5% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 0% | 0% | 0% | 1% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 0% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.1 | 2.7 |
| Profit realizat / profit optim pe tick | 98% | 95% | 95% | 94% |
| Pierdere din preț față de optimul pe tick | 19 496 | 46 772 | 40 974 | 34 212 |
| Pierdere din lipsă de stoc | 817 | 0 | 382 | 221 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 133 636 | 164 040 | 134 155 | 94 939 |
| Stoc rămas la final (valoare) | 5 972 | 2 272 | 1 689 | 1 607 |
| Contracte rămase la final (valoare) | 9 046 | 9 980 | 7 880 | 7 102 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.78 | 3.78 | 3.71 | 3.91 |
| Unități vândute / cerere la preț zero | 39% | 40% | 41% | 41% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 358 | 431 | 383 | 366 |
| Retrospectiv: cât ar fi costat acea pereche | 72 421 | 73 811 | 76 116 | 75 618 |
| Clienți obținuți / clienți posibili retrospectiv | 59% | 56% | 53% | 36% |

Cine a terminat peste SpiceBot: `shark` (2), `zone_diversifier` (2), `kelly_bidder` (2), `claude_plan` (1).

## Scenariul `local-8-echipe-50`

Jocuri: 6, echipe per joc: 8.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 50% | 83% | 100% | 0% | 2.33 ± 1.31 | 81% | 1.073 ± 0.287 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| 10 928 ± 68 683 | -25 195 ± 22 469 | 11 480 ± 89 707 | 24 644 ± 12 396 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 255 104 | 244 175 | 244 175 | 177 547 |
| Plătit la licitație | 52 291 | 27 095 | 27 095 | 35 365 |
| Profit din operare | 207 394 | 171 271 | 171 271 | 112 912 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.60 |
| Clienți la primul tick | 467 | 452 | 452 | 316 |
| Clienți la ultimul tick | 465 | 444 | 444 | 316 |
| Clienți × tick-uri | 23 303 | 22 430 | 22 430 | 15 814 |
| Profit per client și tick | 9.02 | 7.80 | 7.80 | 7.31 |
| ... față de maximul teoretic | 70% | 60% | 60% | 57% |
| Preț mediu de vânzare | 44.9 | 44.6 | 44.6 | 42.8 |
| Cost net per unitate primită | 24.92 | 26.77 | 26.77 | 26.47 |
| Cerere servită | 99% | 99% | 99% | 99% |
| Marfă pierdută la livrare | 0.0% | 0.0% | 0.0% | 0.2% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 2% | 4% | 4% | 7% |
| Tick-uri sub ținta de servire | 2% | 1% | 1% | 1% |
| Tick-uri cu raftul golit | 3% | 2% | 2% | 1% |
| Primul tick cu vânzări | 2.0 | 2.5 | 2.5 | 3.2 |
| Profit realizat / profit optim pe tick | 94% | 90% | 90% | 86% |
| Pierdere din preț față de optimul pe tick | 16 213 | 32 690 | 32 690 | 28 913 |
| Pierdere din lipsă de stoc | 2 173 | 1 036 | 1 036 | 829 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 76 684 | 85 983 | 85 983 | 62 658 |
| Stoc rămas la final (valoare) | 3 921 | 1 458 | 1 458 | 1 278 |
| Contracte rămase la final (valoare) | 19 138 | 8 363 | 8 363 | 8 608 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.13 | 3.10 | 3.10 | 3.15 |
| Unități vândute / cerere la preț zero | 30% | 29% | 29% | 31% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 859 | 789 | 789 | 823 |
| Retrospectiv: cât ar fi costat acea pereche | 69 556 | 57 753 | 57 753 | 64 900 |
| Clienți obținuți / clienți posibili retrospectiv | 55% | 58% | 58% | 40% |

Cine a terminat peste SpiceBot: `kelly_bidder` (3), `claude_plan` (1), `price_warrior` (1), `zone_average_follower` (1), `monopolist` (1), `shark` (1).
