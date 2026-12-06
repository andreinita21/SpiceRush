# E47: licitațiile reale reluate cu boții noștri (`experiments/auction_replay.py`)

Cinci exporturi (jocurile 7, 12, 13, 17, 20), fiecare echipă înlocuită pe rând: 98 de locuri. „net*” = clienți minus plătit / 2.000. Ultimele coloane: clienți / plătit pe fiecare meci, în ordinea 7, 12, 13, 17, 20. Botul se uită cu 0,45 s înainte de termen și oferta lui ajunge cu 0,12 s înainte.

## Cu echipele care au jucat (numărul exact)
```
varianta                                     locuri  magazine  fara magazin  platit   clienti   clienti/1000cr   erori   net*   pe meci (clienti/platit)
(ce a facut in realitate echipa inlocuita)      98     1.82           3   58,824    341.9
adaptive                                        98     2.00           0   22,104    267.3         12.1      0    256.3    257/43k   248/35k   188/25k   355/ 1k   294/ 4k
enhanced_v2                                     98     2.00           0   85,090    465.2          5.5      0    422.6    403/80k   532/92k   412/83k   602/91k   380/80k
gemini-carbon                                   98     2.00           0   85,061    465.2          5.5      0    422.7    403/80k   532/92k   412/83k   602/91k   380/80k
enhanced_v4 fara oferta la piata shade_to_ma    98     2.00           0   88,062    497.0          5.6      0    453.0    575/94k   540/92k   375/81k   588/89k   407/84k
enhanced_v4 acoperire intreaga late_guard=1.    98     2.00           0   85,168    514.0          6.0      0    471.4    575/94k   540/92k   446/77k   601/88k   407/74k
enhanced_v4                                     98     2.00           0   88,288    549.9          6.2      0    505.8    575/94k   561/91k   471/82k   654/88k   491/86k
opus-beta                                       98     2.00           0   93,962    523.1          5.6      0    476.1    472/94k   544/96k   480/93k   659/95k   465/92k
```

## Cu echipele numărate de bot în lobby (24, 27, 20, 20, 19), cum a jucat de fapt în jocurile 7 și 12
```
varianta                                     locuri  magazine  fara magazin  platit   clienti   clienti/1000cr   erori   net*   pe meci (clienti/platit)
(ce a facut in realitate echipa inlocuita)      98     1.82           3   58,824    341.9
adaptive                                        98     2.00           0   23,075    267.3         11.6      0    255.8    257/45k   248/38k   188/25k   355/ 1k   294/ 4k
enhanced_v2                                     98     2.00           0   81,386    442.9          5.4      0    402.2    412/84k   365/73k   412/83k   654/87k   380/80k
gemini-carbon                                   98     2.00           0   77,710    439.2          5.7      0    400.4    399/82k   360/57k   412/83k   654/87k   380/80k
enhanced_v4 fara oferta la piata shade_to_ma    98     2.00           0   88,168    496.4          5.6      0    452.3    546/94k   546/92k   375/81k   609/89k   407/84k
enhanced_v4                                     98     2.00           0   87,817    545.2          6.2      0    501.3    546/94k   567/91k   471/82k   654/86k   491/86k
opus-beta                                       98     2.00           0   91,720    500.5          5.5      0    454.6    525/95k   379/86k   480/93k   660/93k   465/92k
```

## `enhanced_v4` cu alte ipoteze de timp

| Se uită cu ... înainte de termen | oferta ajunge cu ... înainte | clienți | plătit |
|---|---|---|---|
| 0,30 s | 0,10 s | 536,7 | 86.615 |
| 0,45 s | 0,12 s | 549,9 | 88.288 |
| 0,60 s | 0,20 s | 545,0 | 86.418 |
| 1,00 s | 0,30 s | 525,4 | 82.867 |

## Cât de sus se putea, privind înapoi (cea mai bună pereche la un credit peste oferta maximă înregistrată)
```
== game7-practice-fixed
  buget 30,000:   399 clienti pentru 29,374  (runda 10 1z 2,926 + runda 38 2z 26,448)
  buget 60,000:   475 clienti pentru 48,054  (runda 10 1z 2,926 + runda 34 2z 45,128)
  buget 94,000:   549 clienti pentru 93,810  (runda 27 2z 48,682 + runda 34 2z 45,128)
     doar rundele 1-13:   452 clienti pentru 79,312
     doar rundele 14-26:   426 clienti pentru 93,750
     doar rundele 27-40:   549 clienti pentru 93,810
== game12-practice-fixed
  buget 30,000:   483 clienti pentru 15,517  (runda 37 2z 15,516 + runda 40 2z 1)
  buget 60,000:   541 clienti pentru 35,623  (runda 26 2z 20,107 + runda 37 2z 15,516)
  buget 94,000:   573 clienti pentru 80,297  (runda 9 2z 64,781 + runda 37 2z 15,516)
     doar rundele 1-13:   436 clienti pentru 86,381
     doar rundele 14-26:   521 clienti pentru 65,959
     doar rundele 27-40:   483 clienti pentru 15,517
== game13-practice-base
  buget 30,000:   502 clienti pentru 25,296  (runda 21 1z 3,753 + runda 40 2z 21,543)
  buget 60,000:   512 clienti pentru 43,086  (runda 39 1z 21,543 + runda 40 2z 21,543)
  buget 94,000:   594 clienti pentru 86,544  (runda 36 2z 65,001 + runda 40 2z 21,543)
     doar rundele 1-13:   477 clienti pentru 88,246
     doar rundele 14-26:   516 clienti pentru 91,842
     doar rundele 27-40:   594 clienti pentru 86,544
== game17-practice-base
  buget 30,000:   585 clienti pentru 20,454  (runda 14 1z 9,314 + runda 21 2z 11,140)
  buget 60,000:   637 clienti pentru 30,367  (runda 14 1z 9,314 + runda 36 2z 21,053)
  buget 94,000:   862 clienti pentru 77,813  (runda 14 1z 9,314 + runda 25 2z 68,499)
     doar rundele 1-13:   623 clienti pentru 83,714
     doar rundele 14-26:   862 clienti pentru 77,813
     doar rundele 27-40:   590 clienti pentru 88,696
== game20-practice-base
  buget 30,000:   431 clienti pentru 28,211  (runda 23 1z 4,332 + runda 36 2z 23,879)
  buget 60,000:   445 clienti pentru 56,058  (runda 23 1z 4,332 + runda 37 2z 51,726)
  buget 94,000:   526 clienti pentru 93,880  (runda 22 2z 70,001 + runda 36 2z 23,879)
     doar rundele 1-13:   489 clienti pentru 89,568
     doar rundele 14-26:   484 clienti pentru 74,333
     doar rundele 27-40:   513 clienti pentru 91,600
```
