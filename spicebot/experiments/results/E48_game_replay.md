# E48: jocurile reale reluate cu magazinul nostru (`experiments/game_replay.py`)

Cinci exporturi (jocurile 7, 12, 13, 17, 20). Fiecare linie: toate cele 83 de locuri cu două magazine, cu acțiunile noastre o dată înaintea și o dată după cele ale rivalilor din același tick (166 de reluări). „loc mediu (înregistrat)” = locul nostru în clasamentul reluat, lângă locul proprietarului real. Procentul „față de înregistrat” este media rapoartelor pe loc și este umflat de locurile echipelor care s-au prăbușit; de comparat sunt scorul mediu și locul mediu.

## Verificarea: înregistrarea reluată așa cum este
```
game7-practice-fixed: 500 tick-uri verificate, 0 nepotriviri, cea mai mare diferență de scor final 0 -> EXACT
game12-practice-fixed: 500 tick-uri verificate, 0 nepotriviri, cea mai mare diferență de scor final 0 -> EXACT
game13-practice-base: 500 tick-uri verificate, 0 nepotriviri, cea mai mare diferență de scor final 0 -> EXACT
game17-practice-base: 500 tick-uri verificate, 0 nepotriviri, cea mai mare diferență de scor final 0 -> EXACT
game20-practice-base: 500 tick-uri verificate, 0 nepotriviri, cea mai mare diferență de scor final 0 -> EXACT
```

## Propriul nostru loc (jocurile 7 și 12), cu strategia care a jucat și cu cele noi
```

varianta                               reluări scor mediu   față de înregistrat   loc mediu (înregistrat)  rating  preț   erori  respinse
enhanced_v2                                4   1,836,805              +2.5%        5.50 (6.00)          4.12   35.1      0        0
     game7- first Byte M3 Pro            scor  1,825,744 (înregistrat  1,743,864)  loc  5 ( 5)  rating 4.18  preț 35.1  clienți 392->404  la tick 100: 200,238
     game7- last  Byte M3 Pro            scor  1,761,098 (înregistrat  1,743,864)  loc  5 ( 5)  rating 4.22  preț 35.2  clienți 392->403  la tick 100: 177,203
     game12 first Byte M3 Pro            scor  1,892,340 (înregistrat  1,839,688)  loc  6 ( 7)  rating 4.05  preț 34.9  clienți 371->422  la tick 100: 279,395
     game12 last  Byte M3 Pro            scor  1,868,038 (înregistrat  1,839,688)  loc  6 ( 7)  rating 4.02  preț 35.0  clienți 371->424  la tick 100: 267,959
gemini-carbon                              4   1,840,724              +2.7%        5.50 (6.00)          4.19   34.7      0        0
     game7- first Byte M3 Pro            scor  2,128,406 (înregistrat  1,743,864)  loc  4 ( 5)  rating 4.38  preț 34.9  clienți 392->436  la tick 100: 267,528
     game7- last  Byte M3 Pro            scor  1,472,917 (înregistrat  1,743,864)  loc  8 ( 5)  rating 4.05  preț 34.8  clienți 392->401  la tick 100: 28,425
     game12 first Byte M3 Pro            scor  2,041,492 (înregistrat  1,839,688)  loc  4 ( 7)  rating 4.24  preț 34.6  clienți 371->438  la tick 100: 273,385
     game12 last  Byte M3 Pro            scor  1,720,081 (înregistrat  1,839,688)  loc  6 ( 7)  rating 4.10  preț 34.4  clienți 371->434  la tick 100: 125,474
4:44_comeback                              4   2,067,977             +15.6%        3.75 (6.00)          4.69   33.9      0        0
     game7- first Byte M3 Pro            scor  2,181,484 (înregistrat  1,743,864)  loc  3 ( 5)  rating 4.88  preț 33.8  clienți 392->462  la tick 100: 235,322
     game7- last  Byte M3 Pro            scor  2,061,495 (înregistrat  1,743,864)  loc  3 ( 5)  rating 4.76  preț 34.1  clienți 392->450  la tick 100: 219,176
     game12 first Byte M3 Pro            scor  2,055,758 (înregistrat  1,839,688)  loc  4 ( 7)  rating 4.58  preț 33.8  clienți 370->465  la tick 100: 229,539
     game12 last  Byte M3 Pro            scor  1,973,170 (înregistrat  1,839,688)  loc  5 ( 7)  rating 4.52  preț 33.9  clienți 370->460  la tick 100: 207,102
```

## Strategiile, pe toate locurile (4:44_comeback aici este cel din E47, înaintea setărilor din E48)
```
varianta                               reluări scor mediu   față de înregistrat   loc mediu (înregistrat)  rating  preț   erori  respinse
enhanced_v2                              166   1,786,102            +226.0%        6.39 (9.52)          3.96   34.8      0        0
gemini-carbon                            166   1,750,348            +212.9%        6.71 (9.52)          4.00   34.4      0        0
4:44_comeback                            166   1,915,217            +243.7%        5.20 (9.52)          4.17   34.3      0        0
```

## Reglajul (fiecare față de „baza” = 4:44_comeback din E47)
```

varianta                               reluări scor mediu   față de înregistrat   loc mediu (înregistrat)  rating  preț   erori  respinse
baza                                     166   1,915,217            +243.7%        5.20 (9.52)          4.17   34.3      0        0
rating_weight 0.3                        166   1,818,111            +219.8%        6.06 (9.52)          3.47   35.7      0        0
rating_weight 0.8                        166   1,936,933            +242.2%        4.87 (9.52)          4.72   32.8      0        0
rating_weight 1.2                        166   1,881,575            +233.6%        5.22 (9.52)          4.92   31.7      0        0
rating_weight 2.0                        166   1,796,829            +218.0%        5.71 (9.52)          4.99   30.9      0        0
fara growth_start                        166   1,827,845            +219.5%        5.97 (9.52)          4.08   34.4      0        0
max_cash_share 0.9                       166   1,927,535            +239.1%        5.16 (9.52)          4.17   34.3      0        0
min_duration 5                           166   1,917,328            +238.7%        5.25 (9.52)          4.18   34.3      0        0
supply_margin 0.10                       166   1,906,054            +239.9%        5.23 (9.52)          4.18   34.3      0        0
buffer_ticks 1.5                         166   1,898,325            +240.6%        5.31 (9.52)          4.17   34.3      0        0

varianta                               reluări scor mediu   față de înregistrat   loc mediu (înregistrat)  rating  preț   erori  respinse
baza                                     166   1,915,217            +243.7%        5.20 (9.52)          4.17   34.3      0        0
queue_premium 2                          166   1,897,595            +240.7%        5.22 (9.52)          4.14   34.4      0        0
evidence 0                               166   1,912,249            +236.2%        5.30 (9.52)          4.17   34.2      0        0
evidence 3                               166   1,902,432            +241.4%        5.32 (9.52)          4.14   34.3      0        0
evidence 5                               166   1,902,432            +241.4%        5.32 (9.52)          4.14   34.3      0        0
unpressured 0                            166   1,937,901            +255.9%        4.99 (9.52)          4.09   34.6      0        0
unpressured 0 + qp 2                     166   1,879,393            +237.6%        5.32 (9.52)          4.00   34.8      0        0
atomic roll                              166   1,907,798            +246.0%        5.13 (9.52)          4.14   34.3      0        0
cliff premium 2                          166   1,912,603            +233.5%        5.20 (9.52)          4.15   34.3      0        0
evidence memory 500                      166   1,901,334            +240.2%        5.31 (9.52)          4.14   34.3      0        0

varianta                               reluări scor mediu   față de înregistrat   loc mediu (înregistrat)  rating  preț   erori  respinse
unp0 rw0.6                               166   1,958,909            +263.8%        4.85 (9.52)          4.35   34.0      0        0
unp0 rw0.7                               166   1,968,677            +261.3%        4.70 (9.52)          4.55   33.5      0        0
unp0 rw0.8                               166   1,961,005            +256.4%        4.66 (9.52)          4.69   33.1      0        0
unp0 rw0.9                               166   1,955,237            +260.6%        4.63 (9.52)          4.79   32.7      0        0
unp0 rw1.0                               166   1,947,660            +258.5%        4.67 (9.52)          4.84   32.4      0        0
unp0 rw0.8 mcs0.9                        166   1,972,246            +256.1%        4.58 (9.52)          4.69   33.1      0        0
unp0 rw0.8 mcs1.0                        166   1,975,767            +268.6%        4.60 (9.52)          4.69   33.1      0        0
unp0 rw0.7 mcs0.9                        166   1,970,429            +265.9%        4.66 (9.52)          4.55   33.5      0        0

varianta                               reluări scor mediu   față de înregistrat   loc mediu (înregistrat)  rating  preț   erori  respinse
combo                                    166   1,961,005            +256.4%        4.66 (9.52)          4.69   33.1      0        0
combo contention 1.0                     166   1,962,037            +256.5%        4.66 (9.52)          4.69   33.1      0        0
combo contention 3.0                     166   1,960,356            +256.4%        4.67 (9.52)          4.69   33.1      0        0
combo patience 1                         166   1,953,281            +251.9%        4.75 (9.52)          4.69   33.1      0        0
combo patience 4                         166   1,971,154            +261.3%        4.60 (9.52)          4.69   33.1      0        0
combo reorder 0.04                       166   1,966,643            +266.1%        4.60 (9.52)          4.70   33.1      0        0
combo min_margin 0.15                    166   1,980,049            +277.8%        4.63 (9.52)          4.69   33.1      0        0
combo rival memory 0.5                   166   1,964,039            +259.8%        4.60 (9.52)          4.70   33.0      0        0
combo fara tomography                    166   1,961,435            +256.5%        4.66 (9.52)          4.69   33.1      0        0
combo fara drain                         166   1,961,005            +256.4%        4.66 (9.52)          4.69   33.1      0        0
combo fara uncap                         166   1,892,307            +248.4%        5.27 (9.52)          4.65   33.2      0        0
combo roll budget 0.9                    166   1,961,005            +256.4%        4.66 (9.52)          4.69   33.1      0        0

varianta                               reluări scor mediu   față de înregistrat   loc mediu (înregistrat)  rating  preț   erori  respinse
trio                                     166   1,972,246            +256.1%        4.58 (9.52)          4.69   33.1      0        0
trio + min_margin 0.15                   166   1,981,170            +262.3%        4.57 (9.52)          4.69   33.1      0        0
trio + min_margin 0.10                   166   1,972,672            +264.5%        4.68 (9.52)          4.70   33.1      0        0
trio + min_margin 0.25                   166   1,985,940            +265.2%        4.53 (9.52)          4.68   33.2      0        0
trio + patience 4                        166   1,980,042            +265.0%        4.57 (9.52)          4.69   33.1      0        0
trio + patience 6                        166   1,984,912            +262.5%        4.57 (9.52)          4.69   33.1      0        0
trio + mm0.15 + pat4                     166   1,989,391            +265.3%        4.56 (9.52)          4.69   33.1      0        0
trio + mm0.15 + pat4 + reorder           166   1,989,033            +276.7%        4.55 (9.52)          4.70   33.1      0        0
trio + initial_markup 0.8                166   1,974,134            +255.5%        4.60 (9.52)          4.69   33.1      0        0
trio + initial_supply 0.8                166   1,983,864            +264.5%        4.53 (9.52)          4.69   33.1      0        0
trio + sold_out_step 0.15                166   1,978,015            +259.6%        4.59 (9.52)          4.69   33.1      0        0
trio + fair_share 1.5                    166   1,981,730            +261.9%        4.57 (9.52)          4.69   33.1      0        0

varianta                               reluări scor mediu   față de înregistrat   loc mediu (înregistrat)  rating  preț   erori  respinse
baza                                     166   1,915,217            +243.7%        5.20 (9.52)          4.17   34.3      0        0
tightens ev2                             166   1,982,429            +258.2%        4.69 (9.52)          4.17   34.4      0        0
tightens ev1                             166   1,986,686            +257.7%        4.70 (9.52)          4.20   34.4      0        0
tightens ev1 mem150                      166   1,976,339            +256.2%        4.76 (9.52)          4.17   34.4      0        0
tightens ev1 rw0.7 mcs0.9                166   2,013,529            +262.5%        4.36 (9.52)          4.63   33.3      0        0
tightens ev2 rw0.7 mcs0.9                166   2,016,219            +272.9%        4.42 (9.52)          4.61   33.4      0        0
rw0.7 mcs0.9                             166   1,954,471            +243.5%        4.81 (9.52)          4.61   33.2      0        0
rw0.65                                   166   1,927,944            +245.7%        5.04 (9.52)          4.51   33.4      0        0
```
(unp0 = unpressured_free_ratio 0; rw = rating_weight; mcs = max_cash_share; combo = unp0 + rw 0.8; trio = combo + mcs 0.9; tightens = evidence_tightens; ev = evidence_premium)

## Versiunea finală
```

varianta                               reluări scor mediu   față de înregistrat   loc mediu (înregistrat)  rating  preț   erori  respinse
4:44_comeback final                      166   2,010,656            +265.0%        4.46 (9.52)          4.53   33.6      0        0
```

## Versiunea finală față de proprietarii reali, loc cu loc (primele șase echipe din fiecare meci)
```
== game7-practice-fixed
    1 Nutmeg House         inregistrat  2,530,504  noi    2,541,316 (  +0.4%)  loc  1.0  rating 4.86
    2 Clove House          inregistrat  2,201,259  noi    2,170,874 (  -1.4%)  loc  2.0  rating 4.93
    3 Ioan 1               inregistrat  2,169,679  noi    2,595,090 ( +19.6%)  loc  1.0  rating 4.77
    4 Stefan 1             inregistrat  1,997,842  noi    2,017,852 (  +1.0%)  loc  3.0  rating 4.99
    5 Byte M3 Pro          inregistrat  1,743,864  noi    2,121,490 ( +21.7%)  loc  3.0  rating 4.82
    6 Sumac House          inregistrat  1,707,251  noi    2,273,228 ( +33.2%)  loc  2.0  rating 4.86
== game12-practice-fixed
    1 Diana 2              inregistrat  2,771,469  noi    2,887,386 (  +4.2%)  loc  1.0  rating 4.67
    2 Andrei 70%           inregistrat  2,347,888  noi    2,445,780 (  +4.2%)  loc  1.5  rating 4.98
    3 Ioan 1               inregistrat  2,236,690  noi    2,772,245 ( +23.9%)  loc  1.0  rating 4.71
    4 Andrei 30%           inregistrat  2,161,774  noi    2,285,572 (  +5.7%)  loc  2.5  rating 4.74
    5 Andrei 5%            inregistrat  2,019,823  noi    2,371,940 ( +17.4%)  loc  2.0  rating 4.78
    6 Stefan 1             inregistrat  1,950,846  noi    1,969,484 (  +1.0%)  loc  5.5  rating 4.71
== game13-practice-base
    1 Diana 1              inregistrat  2,532,588  noi    2,808,860 ( +10.9%)  loc  1.0  rating 3.52
    2 Diana 2              inregistrat  2,322,022  noi    2,705,824 ( +16.5%)  loc  1.0  rating 3.81
    3 Andrei               inregistrat  1,967,968  noi    2,359,364 ( +19.9%)  loc  1.0  rating 4.43
    4 Diana 3              inregistrat  1,942,699  noi    2,207,298 ( +13.6%)  loc  2.0  rating 4.14
    6 Bot 2                inregistrat  1,401,414  noi    1,706,182 ( +21.7%)  loc  5.0  rating 4.64
    8 Erikobot-2           inregistrat  1,358,551  noi    2,144,748 ( +57.9%)  loc  2.0  rating 4.12
== game17-practice-base
    1 Diana 2              inregistrat  3,178,791  noi    3,379,088 (  +6.3%)  loc  1.0  rating 4.28
    2 α                    inregistrat  2,518,464  noi    2,850,293 ( +13.2%)  loc  2.0  rating 4.27
    3 Diana 1              inregistrat  2,345,771  noi    2,236,120 (  -4.7%)  loc  4.0  rating 4.77
    4 Echipa 13            inregistrat  2,283,991  noi    2,437,902 (  +6.7%)  loc  3.0  rating 4.59
    5 ω                    inregistrat  2,176,650  noi    2,706,624 ( +24.3%)  loc  2.0  rating 4.99
    6 Diana 3              inregistrat  2,153,224  noi    2,123,970 (  -1.4%)  loc  5.0  rating 4.57
== game20-practice-base
    1 Diana 3              inregistrat  1,869,035  noi    2,233,966 ( +19.5%)  loc  1.0  rating 4.09
    2 αZ                   inregistrat  1,784,134  noi    1,817,220 (  +1.9%)  loc  1.5  rating 4.36
    3 Diana 1              inregistrat  1,725,183  noi    1,904,148 ( +10.4%)  loc  1.0  rating 4.42
    4 Stefan 1             inregistrat  1,714,802  noi    1,895,700 ( +10.5%)  loc  1.5  rating 4.04
    5 β                    inregistrat  1,704,884  noi    1,788,652 (  +4.9%)  loc  2.0  rating 4.34
    6 π                    inregistrat  1,693,121  noi    2,197,621 ( +29.8%)  loc  1.0  rating 4.17

mai mult decat proprietarul real in 80 din 83 locuri; in locurile primelor 5 echipe: 22 din 24, raport mediu 1.105
```
