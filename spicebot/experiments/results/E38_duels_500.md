# E38: `enhanced_v2` față de `adaptive` la 500 de tick-uri, dueluri pereche în simulator (5 decembrie 2026)

A = `enhanced_v2` (`strategy.name`), B = `adaptive` (strategia folosită). Aceleași jocuri pentru ambele brațe; `±` este un interval de 95%. Rândul „B față de A” arată cât pierde sau câștigă `adaptive`.

### S1_seq_gen

Licitație secvențială, hartă generată (60 de magazine)

```
500 tick-uri, câmp strong19, hartă generated, licitație SEQUENTIAL: 60 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     22%   68%   88%   0%   3.52    2420900   0.895    72.8%      451
  B     28%   57%   88%   0%   3.88    2449505   0.910    59.4%      449
  B față de A, pe aceleași jocuri: loc +0.37 ± 1.04; scor +3.3% ± 6.4%; clienți -2 ± 30; B mai bun în 27, A în 33
```

### S2_par_gen

Licitație paralelă, hartă generată

```
500 tick-uri, câmp strong19, hartă generated, licitație ZONE_PARALLEL: 60 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     40%   77%   95%   0%   2.63    3018613   0.984    89.9%      596
  B     23%   45%   83%   0%   4.78    2529132   0.844    63.8%      459
  B față de A, pe aceleași jocuri: loc +2.15 ± 1.11; scor -13.2% ± 6.8%; clienți -137 ± 40; B mai bun în 18, A în 42
```

### S3_seq_def20

Licitație secvențială, harta Default cu 20 de echipe (24 de magazine)

```
500 tick-uri, câmp strong19, hartă default, licitație SEQUENTIAL: 60 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     70%   90%   98%   0%   1.78    1318484   1.090    85.9%      256
  B     25%   68%   92%   0%   3.35    1118418   0.915    68.3%      200
  B față de A, pe aceleași jocuri: loc +1.57 ± 0.61; scor -13.8% ± 4.6%; clienți -56 ± 14; B mai bun în 8, A în 39
```

### S4_par_def20

Licitație paralelă, harta Default cu 20 de echipe

```
500 tick-uri, câmp strong19, hartă default, licitație ZONE_PARALLEL: 60 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     25%   48%  100%   0%   3.38    1154433   0.884    82.8%      224
  B      8%   33%   95%   0%   4.35    1052341   0.765    74.5%      199
  B față de A, pe aceleași jocuri: loc +0.97 ± 0.64; scor -6.9% ± 3.8%; clienți -25 ± 12; B mai bun în 7, A în 26
```

### S5_seq_copies

Licitație secvențială, cinci copii SpiceBot în teren

```
500 tick-uri, câmp copies5, hartă generated, licitație SEQUENTIAL: 40 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     20%   45%   85%   0%   4.25    2439315   0.882    74.5%      467
  B      2%    8%   50%   0%   9.07    1927472   0.684    53.2%      349
  B față de A, pe aceleași jocuri: loc +4.83 ± 1.71; scor -19.3% ± 6.3%; clienți -118 ± 37; B mai bun în 7, A în 33
```

### S6_par_copies

Licitație paralelă, cinci copii SpiceBot în teren

```
500 tick-uri, câmp copies5, hartă generated, licitație ZONE_PARALLEL: 40 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     30%   78%   95%   0%   3.08    2832112   0.915    89.4%      543
  B      0%    2%   40%   0%  10.40    1700055   0.523    54.4%      311
  B față de A, pe aceleași jocuri: loc +7.33 ± 1.80; scor -35.2% ± 8.5%; clienți -232 ± 52; B mai bun în 2, A în 38
```

### C1_seq_v2copies

Licitație secvențială, cinci alți `enhanced_v2` în teren (E39)

```
500 tick-uri, câmp v2copies5, hartă generated, licitație SEQUENTIAL: 40 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     20%   38%   72%   0%   5.50    2397966   0.814    79.0%      451
  B      5%   22%   52%   0%   6.72    2249797   0.748    60.0%      413
  B față de A, pe aceleași jocuri: loc +1.23 ± 1.58; scor -3.4% ± 7.2%; clienți -38 ± 33; B mai bun în 16, A în 24
```

### C2_par_v2copies

Licitație paralelă, cinci alți `enhanced_v2` în teren (E39)

```
500 tick-uri, câmp v2copies5, hartă generated, licitație ZONE_PARALLEL: 40 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     12%   22%   60%   0%   7.00    2158281   0.693    74.9%      416
  B      2%   22%   55%   0%   7.67    2072873   0.648    61.2%      388
  B față de A, pe aceleași jocuri: loc +0.68 ± 2.02; scor +6.7% ± 14.7%; clienți -28 ± 51; B mai bun în 23, A în 17
```

### G1_seq_frugal

Licitație secvențială, teren care plătește puțin la licitație (`frugal19`) (E39)

```
500 tick-uri, câmp frugal19, hartă generated, licitație SEQUENTIAL: 60 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     35%   70%   97%   0%   2.80    3160773   0.953    75.3%      638
  B     35%   73%   93%   0%   2.73    3157253   0.943    54.7%      613
  B față de A, pe aceleași jocuri: loc -0.07 ± 0.75; scor +4.0% ± 7.2%; clienți -26 ± 47; B mai bun în 34, A în 26
```

### G2_par_frugal

Licitație paralelă, teren care plătește puțin (E39)

```
500 tick-uri, câmp frugal19, hartă generated, licitație ZONE_PARALLEL: 60 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     77%   97%  100%   0%   1.45    3719121   1.237    79.8%      738
  B     60%   80%   98%   0%   2.07    3541190   1.118    60.0%      677
  B față de A, pe aceleași jocuri: loc +0.62 ± 0.54; scor -2.6% ± 6.8%; clienți -60 ± 50; B mai bun în 29, A în 31
```

### G3_seq_frugal_def

Licitație secvențială, teren care plătește puțin, harta Default cu 20 de echipe (E39)

```
500 tick-uri, câmp frugal19, hartă default, licitație SEQUENTIAL: 60 jocuri pereche
       loc1  top3  top7  DNQ    loc       scor  /rival   plătit  clienți
  A     92%  100%  100%   0%   1.10    1487971   1.206    88.2%      301
  B     33%   88%   98%   0%   2.30    1192863   0.934    56.5%      206
  B față de A, pe aceleași jocuri: loc +1.20 ± 0.39; scor -19.2% ± 3.1%; clienți -95 ± 8; B mai bun în 2, A în 57
```
