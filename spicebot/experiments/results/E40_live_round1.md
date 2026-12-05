# Radiografia campaniei `openai-live`

Intrarea analizată: **SpiceBot enhanced_v2**. Meciuri: 8; jocuri verificate și folosite: **8**; jocuri lăsate deoparte: 0.

Un joc este folosit doar dacă reconstituirea lui din jurnalul serverului oficial dă, tick cu tick și la final, exact cifrele serverului și dacă toți boții au jucat fără termene ratate.

În jocurile folosite: 0 termene ratate de boți (toate ale adversarilor, altfel jocul ar fi fost lăsat deoparte); 0 din 3992 tick-uri întârziate cu peste jumătate de interval (cel mai lung: 651 ms); 0 jocuri cu astfel de avertismente.

## Toate scenariile

Jocuri: 8, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 38% | 62% | 100% | 0% | 2.62 ± 1.11 | 91% | 0.883 ± 0.191 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -624 782 ± 785 612 | -30 422 ± 16 687 | -628 602 ± 754 033 | 34 243 ± 115 493 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 2 342 049 | 2 966 830 | 2 288 889 | 1 246 849 |
| Plătit la licitație | 82 961 | 52 539 | 52 514 | 54 352 |
| Profit din operare | 2 325 009 | 2 919 369 | 2 241 403 | 1 201 201 |
| Magazine | 2.00 | 1.88 | 1.72 | 1.34 |
| Clienți la primul tick | 438 | 541 | 420 | 258 |
| Clienți la ultimul tick | 453 | 578 | 443 | 257 |
| Clienți x tick-uri | 224 123 | 283 188 | 217 820 | 128 700 |
| Profit per client și tick | 10.33 | 10.10 | 10.23 | 9.55 |
| ... față de maximul teoretic | 82% | 81% | 82% | 76% |
| Preț mediu de vânzare | 40.6 | 38.4 | 38.6 | 39.2 |
| Cost net per unitate primită | 21.89 | 21.12 | 21.02 | 22.19 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.5% | 0.9% | 0.5% | 1.0% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 0% | 1% | 0% | 6% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 1% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.9 | 2.9 | 8.7 |
| Profit realizat / profit optim pe tick | 97% | 93% | 93% | 88% |
| Pierdere din preț față de optimul pe tick | 71 242 | 214 270 | 173 538 | 222 404 |
| Pierdere din lipsă de stoc | 2 151 | 3 570 | 1 286 | 575 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 400 274 | 417 329 | 310 842 | 187 979 |
| Stoc rămas la final (valoare) | 6 412 | 3 172 | 2 727 | 1 856 |
| Contracte rămase la final (valoare) | 20 255 | 4 146 | 7 112 | 6 437 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 4.72 | 4.87 | 4.70 | 4.31 |
| Unități vândute / cerere la preț zero | 37% | 40% | 40% | 37% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 812 | 844 | 816 | 803 |
| Retrospectiv: cât ar fi costat acea pereche | 77 626 | 74 251 | 74 759 | 74 264 |
| Clienți obținuți / clienți posibili retrospectiv | 59% | 64% | 53% | 34% |

Cine a terminat peste SpiceBot: `astra_merchant` (3), `gpt6_atlas` (2), `gpt62_apex` (2), `sol_zone_pincer` (1), `SpiceBot adaptive` (1), `zone_average_follower` (1), `claude_plan` (1), `gpt62_blackout` (1), `kelly_bidder` (1).

## Scenariul `openai-seq500`

Jocuri: 3, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 33% | 67% | 100% | 0% | 2.67 ± 1.73 | 91% | 0.982 ± 0.129 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -55 238 ± 416 410 | -26 134 ± 39 596 | -88 859 ± 674 392 | 59 754 ± 254 612 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 3 101 108 | 3 156 346 | 2 767 782 | 1 532 068 |
| Plătit la licitație | 78 607 | 52 474 | 45 515 | 47 278 |
| Profit din operare | 3 079 715 | 3 108 820 | 2 713 297 | 1 479 345 |
| Magazine | 2.00 | 2.00 | 1.83 | 1.39 |
| Clienți la primul tick | 570 | 588 | 507 | 311 |
| Clienți la ultimul tick | 597 | 616 | 524 | 310 |
| Clienți x tick-uri | 296 939 | 307 346 | 260 636 | 154 901 |
| Profit per client și tick | 10.37 | 10.16 | 10.44 | 9.52 |
| ... față de maximul teoretic | 85% | 84% | 86% | 78% |
| Preț mediu de vânzare | 41.4 | 38.9 | 40.0 | 39.4 |
| Cost net per unitate primită | 21.89 | 21.14 | 21.12 | 21.64 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.7% | 1.2% | 0.7% | 1.2% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 1% | 0% | 0% | 5% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 1% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.3 | 2.7 | 18.5 |
| Profit realizat / profit optim pe tick | 98% | 94% | 96% | 89% |
| Pierdere din preț față de optimul pe tick | 70 184 | 259 299 | 147 862 | 205 564 |
| Pierdere din lipsă de stoc | 2 415 | 0 | 206 | 544 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 453 178 | 388 584 | 313 008 | 202 069 |
| Stoc rămas la final (valoare) | 4 486 | 4 151 | 3 617 | 2 212 |
| Contracte rămase la final (valoare) | 26 706 | 3 413 | 12 680 | 9 833 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 4.91 | 5.00 | 4.88 | 4.47 |
| Unități vândute / cerere la preț zero | 36% | 38% | 37% | 37% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 869 | 906 | 875 | 862 |
| Retrospectiv: cât ar fi costat acea pereche | 73 017 | 78 569 | 76 328 | 79 222 |
| Clienți obținuți / clienți posibili retrospectiv | 65% | 67% | 58% | 36% |

Cine a terminat peste SpiceBot: `astra_merchant` (2), `SpiceBot adaptive` (1), `gpt6_atlas` (1), `gpt62_apex` (1).

## Scenariul `openai-par500`

Jocuri: 3, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 0% | 33% | 100% | 0% | 3.67 ± 1.73 | 86% | 0.611 ± 0.253 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| -1 714 541 ± 1 374 421 | -40 397 ± 25 271 | -1 617 013 ± 1 322 767 | -57 131 ± 48 048 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 2 270 902 | 3 985 443 | 2 682 117 | 1 366 983 |
| Plătit la licitație | 81 964 | 41 567 | 48 603 | 50 091 |
| Profit din operare | 2 252 866 | 3 927 010 | 2 630 720 | 1 317 074 |
| Magazine | 2.00 | 2.00 | 1.67 | 1.42 |
| Clienți la primul tick | 430 | 730 | 490 | 292 |
| Clienți la ultimul tick | 432 | 721 | 517 | 291 |
| Clienți x tick-uri | 213 147 | 360 985 | 252 997 | 145 888 |
| Profit per client și tick | 10.58 | 10.84 | 10.38 | 9.46 |
| ... față de maximul teoretic | 83% | 85% | 82% | 74% |
| Preț mediu de vânzare | 41.1 | 40.4 | 37.9 | 39.2 |
| Cost net per unitate primită | 21.68 | 20.87 | 20.60 | 23.12 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.5% | 0.8% | 0.6% | 1.2% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 0% | 1% | 0% | 9% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 0% | 0% | 0% | 0% |
| Primul tick cu vânzări | 2.0 | 2.3 | 2.7 | 2.4 |
| Profit realizat / profit optim pe tick | 97% | 96% | 92% | 85% |
| Pierdere din preț față de optimul pe tick | 68 211 | 144 964 | 227 659 | 337 953 |
| Pierdere din lipsă de stoc | 2 437 | 9 317 | 2 329 | 744 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 393 806 | 512 796 | 363 186 | 204 064 |
| Stoc rămas la final (valoare) | 8 406 | 959 | 1 601 | 1 874 |
| Contracte rămase la final (valoare) | 19 225 | 4 424 | 2 309 | 4 851 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 4.41 | 4.65 | 4.81 | 4.27 |
| Unități vândute / cerere la preț zero | 36% | 37% | 41% | 36% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 1 080 | 1 118 | 1 085 | 1 063 |
| Retrospectiv: cât ar fi costat acea pereche | 72 170 | 58 285 | 64 494 | 64 009 |
| Clienți obținuți / clienți posibili retrospectiv | 41% | 65% | 46% | 27% |

Cine a terminat peste SpiceBot: `sol_zone_pincer` (1), `zone_average_follower` (1), `gpt62_apex` (1), `gpt6_atlas` (1), `claude_plan` (1), `gpt62_blackout` (1), `astra_merchant` (1), `kelly_bidder` (1).

## Scenariul `openai-default500`

Jocuri: 2, echipe per joc: 20.0.

| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |
|---|---|---|---|---|---|---|
| 100% | 100% | 100% | 0% | 1.00 ± 0.00 | 100% | 1.142 ± 0.198 |

De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):

| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |
|---|---|---|---|
| 155 542 ± 205 515 | -21 892 ± 14 793 | 44 399 ± 507 916 | 133 036 ± 287 608 |

| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |
|---|---|---|---|---|
| Scor (avere netă) | 1 310 180 | 1 154 637 | 980 709 | 638 820 |
| Plătit la licitație | 90 986 | 69 094 | 68 878 | 71 353 |
| Profit din operare | 1 301 166 | 1 123 730 | 949 587 | 610 173 |
| Magazine | 2.00 | 1.50 | 1.62 | 1.16 |
| Clienți la primul tick | 250 | 187 | 184 | 128 |
| Clienți la ultimul tick | 268 | 304 | 210 | 127 |
| Clienți x tick-uri | 131 363 | 130 256 | 100 829 | 63 618 |
| Profit per client și tick | 9.90 | 8.88 | 9.67 | 9.72 |
| ... față de maximul teoretic | 77% | 69% | 75% | 75% |
| Preț mediu de vânzare | 38.8 | 34.7 | 37.8 | 38.8 |
| Cost net per unitate primită | 22.20 | 21.46 | 21.51 | 21.64 |
| Cerere servită | 100% | 100% | 100% | 100% |
| Marfă pierdută la livrare | 0.1% | 0.4% | 0.2% | 0.7% |
| Tick-uri cu magazinul închis (preț peste rezervă) | 1% | 1% | 1% | 3% |
| Tick-uri sub ținta de servire | 0% | 0% | 0% | 0% |
| Tick-uri cu raftul golit | 0% | 0% | 1% | 0% |
| Primul tick cu vânzări | 2.0 | 4.5 | 3.5 | 3.4 |
| Profit realizat / profit optim pe tick | 95% | 87% | 91% | 91% |
| Pierdere din preț față de optimul pe tick | 77 374 | 250 686 | 130 872 | 74 339 |
| Pierdere din lipsă de stoc | 1 324 | 304 | 1 342 | 366 |
| Cost de aprovizionare peste cel mai ieftin furnizor | 330 620 | 317 247 | 229 076 | 142 718 |
| Stoc rămas la final (valoare) | 6 309 | 5 022 | 3 082 | 1 295 |
| Contracte rămase la final (valoare) | 12 124 | 4 828 | 5 963 | 3 721 |
| Bani pierduți în cozi la furnizori | 0 | 0 | 0 | 0 |
| Rating la final | 4.89 | 5.00 | 4.26 | 4.11 |
| Unități vândute / cerere la preț zero | 40% | 46% | 41% | 39% |
| Retrospectiv: clienți cu cea mai bună pereche de magazine | 323 | 340 | 324 | 325 |
| Retrospectiv: cât ar fi costat acea pereche | 92 724 | 91 724 | 87 806 | 82 208 |
| Clienți obținuți / clienți posibili retrospectiv | 77% | 56% | 57% | 40% |
