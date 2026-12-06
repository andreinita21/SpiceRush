# apex_predator: măsurători de referință (6 decembrie 2026)

Rezultatele brute ale rulărilor făcute înainte de integrarea modulelor, ca să existe cu ce compara.
Toate sunt din simulator (`arena/fastsim.py`), 500 de tick-uri dacă nu scrie altfel.

| Fișier | Ce este | Comanda |
|---|---|---|
| `baseline_league.md` | Clasamentul întreg al terenurilor `arena`, `openai` și `strong` cu `enhanced_v3` și `enhanced_v2` în același meci, pe Sunday40 secvențial, hartă generată paralel și Default secvențial; 30 de jocuri pe celulă, sămânța `league-base`. | `python -m arena.apex_league --field arena --field openai --field strong --format sunday40-seq --format generated-par --format default-seq --games 30 --ours enhanced_v3,enhanced_v2 --seed league-base` |
| `stale_evidence_series.txt` | Serii de trei runde cu același obiect-agent (brațul B) față de un agent nou la fiecare rundă (brațul A), ambele `enhanced_v3`, pe codul dinaintea reparației `6d0da73`: dovada pierderii unei cozi la furnizor trecea dintr-o rundă în următoarea. 9 serii pe celulă, sămânța `stale-v3`. După reparație toate jocurile sunt identice între brațe. | `python -m arena.apex_series --a '{"kind":"spicebot","strategy":"enhanced_v3"}' --b '{"kind":"spicebot","strategy":"enhanced_v3"}' --keep b --cells arena20:sunday40:seq,openai2:sunday40:seq,pricewar19:sunday40:seq,arena20:generated:seq --series 9 --seed stale-v3` |
| `baseline_robust_partial.txt` | `enhanced_v2` (A) față de `enhanced_v3` (B) în scenarii cu setări ascunse diferite; doar primele 8 celule din 43 (rularea a fost întreruptă), 6 jocuri pe celulă, sămânța `robust-base`. Rulate înainte de `474dcb3`: în aceste jocuri boții vedeau setările adevărate în timpul licitației, deci celulele `@dpc*` și `@k*` trebuie refăcute. | `python -m arena.apex_bench --a '{"kind":"spicebot","strategy":"enhanced_v2"}' --b '{"kind":"spicebot","strategy":"enhanced_v3"}' --cells robust,sizes --games 6 --seed robust-base` |
