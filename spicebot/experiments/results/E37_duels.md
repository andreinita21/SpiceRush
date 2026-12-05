# E37: dueluri pereche pentru `enhanced_v2` (simulator, 5 decembrie 2026)

Fiecare duel joacă aceleași jocuri (aceeași hartă, aceiași rivali, același seed) cu brațul A și apoi cu brațul B în locul lui. Câmpul `strong19`: 8 adversari de evaluare, 6 provocatori, 5 de dezvoltare. `±` este un interval de 95%.

## Forma finală a lui v2

### F1_final_v2_vs_ad_par300

A = `enhanced_v2`, B = `adaptive` (botul livrat)

```
300 tick-uri, câmp strong19, hartă generated, licitație ZONE_PARALLEL: 60 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     35%   78%   92%   0%   2.90    1749711   0.958    87.5%      575
  B     10%   32%   65%   0%   6.85    1321053   0.699    62.7%      404
  B față de A, pe aceleași jocuri: loc +3.95 ± 1.37; scor -18.5% ± 8.8%; clienți -171 ± 53; B mai bun în 14, A în 46
```

### F3_final_v2_vs_ad_par50

A = `enhanced_v2`, B = `adaptive`; harta Default, 8 echipe

```
50 tick-uri, câmp best7, hartă default, licitație ZONE_PARALLEL: 80 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A    100%  100%  100%   0%   1.00     312413   1.410    77.2%      694
  B      0%   39%  100%   0%   3.84     194177   0.604    75.5%      376
  B față de A, pe aceleași jocuri: loc +2.84 ± 0.28; scor -37.4% ± 1.7%; clienți -318 ± 8; B mai bun în 0, A în 80
```

### F2_final_v2_vs_v1_seq300

A = `enhanced_v2`, B = `prize_auction` (`enhanced` v1): identice, cum trebuie

```
300 tick-uri, câmp strong19, hartă generated, licitație SEQUENTIAL: 40 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     42%   82%   90%   0%   2.58    1531670   0.950    78.9%      503
  B     42%   82%   90%   0%   2.58    1531670   0.950    78.9%      503
  B față de A, pe aceleași jocuri: loc +0.00 ± 0.00; scor +0.0% ± 0.0%; clienți +0 ± 0; B mai bun în 0, A în 0
```

### P1_parity_seq

Paritate: A = strategia din `src` (`strategy.name = "enhanced_v2"`), B = prototipul din arenă

```
300 tick-uri, câmp strong19, hartă generated, licitație SEQUENTIAL: 40 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     35%   57%  100%   0%   2.90    1478861   0.935    75.6%      476
  B     35%   57%  100%   0%   2.90    1478861   0.935    75.6%      476
  B față de A, pe aceleași jocuri: loc +0.00 ± 0.00; scor +0.0% ± 0.0%; clienți +0 ± 0; B mai bun în 0, A în 0
```

### P2_parity_par

Paritate, licitație paralelă: un joc din 40 diferă

```
300 tick-uri, câmp strong19, hartă generated, licitație ZONE_PARALLEL: 40 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     55%   80%   92%   0%   2.48    1875196   1.040    86.9%      625
  B     55%   80%   95%   0%   2.35    1882579   1.044    86.1%      626
  B față de A, pe aceleași jocuri: loc -0.12 ± 0.24; scor +0.6% ± 1.3%; clienți +1 ± 3; B mai bun în 1, A în 0
```

### P3_parity_def20

Paritate, harta Default cu 20 de echipe

```
300 tick-uri, câmp strong19, hartă default, licitație SEQUENTIAL: 40 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     57%   90%   95%   0%   2.00     778497   1.089    85.9%      264
  B     57%   90%   95%   0%   2.00     778497   1.089    85.9%      264
  B față de A, pe aceleași jocuri: loc +0.00 ± 0.00; scor +0.0% ± 0.0%; clienți +0 ± 0; B mai bun în 0, A în 0
```

## Prima formă a lui v2 (înainte de campania live `v2-a`)

În licitația secvențială oferta era coborâtă spre „cât costă magazinele în licitația aceasta” (1,1 × cel mai scump dintre ultimele 5 vândute), iar în cea paralelă un rival care conducea mai multe runde era numărat în toate. Partea secvențială a fost scoasă: nicio diferență mai jos, iar live a pierdut în fața lui v1 în aceleași meciuri (E37).

### L1_v2_vs_v1_seq300

A = v2 (prima formă), B = `prize_auction`

```
300 tick-uri, câmp strong19, hartă generated, licitație SEQUENTIAL: 60 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     42%   82%   95%   0%   2.50    1544968   0.961    75.8%      505
  B     40%   82%   93%   0%   2.53    1534315   0.951    78.2%      504
  B față de A, pe aceleași jocuri: loc +0.03 ± 0.12; scor -0.7% ± 0.8%; clienți -0 ± 3; B mai bun în 9, A în 20
```

### L4_v2_vs_v1_def20

A = v2 (prima formă), B = `prize_auction`; harta Default, 20 de echipe

```
300 tick-uri, câmp strong19, hartă default, licitație SEQUENTIAL: 60 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     53%   83%  100%   0%   2.03     751936   1.053    84.3%      249
  B     53%   83%  100%   0%   2.03     752027   1.054    84.4%      249
  B față de A, pe aceleași jocuri: loc +0.00 ± 0.00; scor +0.0% ± 0.1%; clienți +0 ± 0; B mai bun în 1, A în 2
```

### M1_v2_vs_v1_copies300

A = v2 (prima formă), B = `prize_auction`; cinci copii SpiceBot în teren

```
300 tick-uri, câmp copies5, hartă generated, licitație SEQUENTIAL: 60 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     22%   63%   87%   0%   4.07    1494349   0.876    74.7%      473
  B     27%   63%   88%   0%   3.80    1519682   0.900    77.0%      483
  B față de A, pe aceleași jocuri: loc -0.27 ± 0.42; scor +2.0% ± 2.6%; clienți +9 ± 13; B mai bun în 8, A în 17
```

### M2_v2_vs_v1_50local

A = v2 (prima formă), B = `prize_auction`; 50 de tick-uri, 8 echipe

```
50 tick-uri, câmp best7, hartă default, licitație SEQUENTIAL: 80 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     38%   81%  100%   0%   2.26     236192   0.971    85.5%      564
  B     31%   81%  100%   0%   2.31     233714   0.952    89.0%      582
  B față de A, pe aceleași jocuri: loc +0.05 ± 0.25; scor -0.4% ± 2.5%; clienți +18 ± 19; B mai bun în 25, A în 38
```

### M3_v2_vs_v1_seq1800

A = v2 (prima formă), B = `prize_auction`; 1.800 de tick-uri

```
1800 tick-uri, câmp strong19, hartă generated, licitație SEQUENTIAL: 30 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     40%   67%   87%   0%   3.27    8469990   0.933    73.3%      464
  B     40%   63%   87%   0%   3.27    8466232   0.933    75.8%      465
  B față de A, pe aceleași jocuri: loc +0.00 ± 0.25; scor +0.2% ± 1.4%; clienți +0 ± 0; B mai bun în 7, A în 6
```

### L3_v2_vs_ad_seq300

A = v2 (prima formă), B = `adaptive`; secvențial

```
300 tick-uri, câmp strong19, hartă generated, licitație SEQUENTIAL: 60 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     42%   82%   95%   0%   2.50    1544968   0.961    75.8%      505
  B     33%   58%   85%   0%   4.18    1450393   0.883    61.3%      455
  B față de A, pe aceleași jocuri: loc +1.68 ± 1.17; scor -4.7% ± 5.6%; clienți -50 ± 30; B mai bun în 26, A în 34
```

### L2_v2_vs_ad_par300

A = v2 (prima formă), B = `adaptive`; paralel

```
300 tick-uri, câmp strong19, hartă generated, licitație ZONE_PARALLEL: 60 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     38%   80%   93%   0%   2.70    1820525   0.994    87.4%      596
  B     10%   32%   65%   0%   6.85    1321053   0.699    62.7%      404
  B față de A, pe aceleași jocuri: loc +4.15 ± 1.44; scor -21.7% ± 8.2%; clienți -191 ± 52; B mai bun în 14, A în 46
```

### M4_v2_vs_ad_par1800

A = v2 (prima formă), B = `adaptive`; paralel, 1.800 de tick-uri

```
1800 tick-uri, câmp strong19, hartă generated, licitație ZONE_PARALLEL: 20 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     45%   75%   95%   0%   3.05   10413855   0.972    84.8%      581
  B     10%   50%   90%   0%   4.15    8754526   0.764    65.7%      457
  B față de A, pe aceleași jocuri: loc +1.10 ± 1.92; scor -8.2% ± 16.1%; clienți -124 ± 87; B mai bun în 7, A în 13
```
