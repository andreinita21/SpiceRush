# Radiografia campaniei `v2-c`

Intrarea analizată: **Enhanced v2**. Meciuri: 6; jocuri verificate și folosite: **6**; jocuri lăsate deoparte: 0.

Un joc este folosit doar dacă reconstituirea lui din jurnalul serverului oficial dă, tick cu tick și la final, exact cifrele serverului și dacă toți boții au jucat fără termene ratate.

În jocurile folosite: 0 termene ratate de boți (toate ale adversarilor, altfel jocul ar fi fost lăsat deoparte); 0 din 1794 tick-uri întârziate cu peste jumătate de interval (cel mai lung: 632 ms); 0 jocuri cu astfel de avertismente.

## Toate scenariile

Jocuri: 6, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 17% | 67% | 100% | 0% | 2.67 ± 1.20 | 91% | 0.945 ± 0.123 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -97 788 ± 215 485 | -21 512 ± 12 909 | -65 585 ± 276 520 | -10 691 ± 122 655 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 503 179 | 1 600 966 | 1 441 148 | 1 028 726 |
| Plătit la licitație | 80 759 | 59 247 | 63 104 | 51 699 |
| Profit din operare | 1 483 938 | 1 560 214 | 1 404 252 | 980 425 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.90 |
| Clienți la primul tick | 504 | 499 | 459 | 323 |
| Clienți la ultimul tick | 473 | 516 | 463 | 325 |
| Clienți x tick-uri | 144 556 | 153 032 | 138 653 | 97 337 |
| Profit per client și tick | 10.28 | 10.24 | 10.14 | 10.10 |
| ... față de maximul teoretic | 84% | 83% | 83% | 82% |
| Preț mediu de vânzare | 40.1 | 39.2 | 39.1 | 38.3 |
| Cost net per unitate primită | 21.48 | 21.30 | 21.43 | 21.18 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.1% | 1.0% | 0.6% | 0.7% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 1% | 0% | 0% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 1% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.0 | 2.1 |
| Profit realizat / profit optim pe tick | 97% | 97% | 96% | 95% |
| Pierdere din preț față de optimul pe tick | 52 602 | 60 849 | 62 364 | 56 075 |
| Pierdere din lipsă de stoc | 1 554 | 0 | 399 | 395 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 242 462 | 255 174 | 240 947 | 162 764 |
| Stoc rămas la final (valoare) | 9 991 | 5 517 | 6 013 | 4 244 |
| Contracte rămase la final (valoare) | 20 150 | 50 220 | 26 904 | 18 064 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.81 | 4.11 | 4.06 | 4.06 |
| Unități vândute / cerere la preț zero | 37% | 39% | 39% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 834 | 827 | 806 | 721 |
| Retrospectiv: cât ar fi costat acea pereche | 77 826 | 89 096 | 78 552 | 78 502 |
| Clienți obținuți / clienți posibili retrospectiv | 62% | 63% | 58% | 45% |

Cine a terminat peste SpiceBot: `market_controller` (2), `minimax_regret` (2), `price_warrior` (1), `pid_controller` (1), `bandit_pricer` (1), `zone_diversifier` (1), `gemini_plan` (1), `kelly_bidder` (1).

## Scenariul `licitatie-paralela-300`

Jocuri: 4, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 25% | 50% | 100% | 0% | 3.00 ± 1.79 | 89% | 0.943 ± 0.195 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -112 803 ± 339 034 | -24 930 ± 18 373 | -34 964 ± 432 333 | -52 909 ± 168 764 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 602 284 | 1 715 087 | 1 542 868 | 1 051 260 |
| Plătit la licitație | 84 308 | 59 378 | 61 139 | 55 070 |
| Profit din operare | 1 586 592 | 1 674 464 | 1 504 007 | 1 006 330 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.89 |
| Clienți la primul tick | 542 | 527 | 483 | 328 |
| Clienți la ultimul tick | 500 | 531 | 493 | 330 |
| Clienți x tick-uri | 153 483 | 159 626 | 147 082 | 98 894 |
| Profit per client și tick | 10.34 | 10.59 | 10.24 | 10.21 |
| ... față de maximul teoretic | 83% | 85% | 82% | 82% |
| Preț mediu de vânzare | 40.6 | 41.0 | 39.6 | 38.9 |
| Cost net per unitate primită | 21.85 | 21.65 | 21.79 | 21.50 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.2% | 0.6% | 0.6% | 0.7% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 2% | 0% | 0% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 1% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.1 | 2.1 |
| Profit realizat / profit optim pe tick | 97% | 98% | 96% | 95% |
| Pierdere din preț față de optimul pe tick | 62 961 | 39 735 | 66 924 | 58 319 |
| Pierdere din lipsă de stoc | 1 168 | 0 | 280 | 396 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 267 918 | 267 679 | 264 695 | 170 251 |
| Stoc rămas la final (valoare) | 10 761 | 5 391 | 5 737 | 4 259 |
| Contracte rămase la final (valoare) | 21 428 | 41 170 | 26 957 | 18 811 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 3.70 | 3.94 | 4.10 | 4.04 |
| Unități vândute / cerere la preț zero | 37% | 37% | 39% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 935 | 951 | 892 | 771 |
| Retrospectiv: cât ar fi costat acea pereche | 79 798 | 93 276 | 78 196 | 80 111 |
| Clienți obținuți / clienți posibili retrospectiv | 58% | 56% | 55% | 42% |

Cine a terminat peste SpiceBot: `market_controller` (2), `minimax_regret` (2), `pid_controller` (1), `bandit_pricer` (1), `gemini_plan` (1), `kelly_bidder` (1).

## Scenariul `concurs-300`

Jocuri: 2, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 0% | 100% | 100% | 0% | 2.00 ± 0.00 | 95% | 0.950 ± 0.033 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -67 756 ± 40 526 | -14 675 ± 14 316 | -126 828 ± 62 170 | 73 747 ± 117 011 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 304 968 | 1 372 724 | 1 237 708 | 983 657 |
| Plătit la licitație | 73 662 | 58 987 | 67 034 | 44 957 |
| Profit din operare | 1 278 630 | 1 331 712 | 1 204 743 | 928 614 |
| Magazine | 2.00 | 2.00 | 2.00 | 1.92 |
| Clienți la primul tick | 429 | 442 | 412 | 314 |
| Clienți la ultimul tick | 419 | 488 | 403 | 314 |
| Clienți x tick-uri | 126 704 | 139 844 | 121 796 | 94 223 |
| Profit per client și tick | 10.16 | 9.54 | 9.94 | 9.86 |
| ... față de maximul teoretic | 85% | 80% | 84% | 83% |
| Preț mediu de vânzare | 39.2 | 35.7 | 38.0 | 37.2 |
| Cost net per unitate primită | 20.75 | 20.60 | 20.71 | 20.53 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.0% | 1.6% | 0.4% | 0.7% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 1% | 0% | 0% | 0% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 1% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.0 | 2.0 | 2.2 |
| Profit realizat / profit optim pe tick | 98% | 94% | 96% | 95% |
| Pierdere din preț față de optimul pe tick | 31 885 | 103 076 | 53 244 | 51 588 |
| Pierdere din lipsă de stoc | 2 328 | 0 | 638 | 393 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 191 552 | 230 164 | 193 450 | 147 789 |
| Stoc rămas la final (valoare) | 8 451 | 5 769 | 6 566 | 4 216 |
| Contracte rămase la final (valoare) | 17 595 | 68 322 | 26 797 | 16 568 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 4.01 | 4.45 | 3.98 | 4.10 |
| Unități vândute / cerere la preț zero | 37% | 42% | 39% | 40% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 631 | 578 | 634 | 619 |
| Retrospectiv: cât ar fi costat acea pereche | 73 884 | 80 736 | 79 265 | 75 282 |
| Clienți obținuți / clienți posibili retrospectiv | 68% | 77% | 66% | 51% |

Cine a terminat peste SpiceBot: `price_warrior` (1), `zone_diversifier` (1).
