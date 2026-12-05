# Battles: istoricul meciurilor jucate pe serverul organizatorilor

Fiecare folder este o rulare a botului pornită din `arena/remote.py`: raportul (`report.md`), jurnalul botului (`journal/*.jsonl`: fiecare eveniment, ofertă, acțiune și răspuns), logul (`bot.out`) și, unde lansatorul a colectat date, instantaneele jocului (`snapshots.jsonl`: clasament complet și starea tuturor magazinelor la 20 s). Indexul se reface cu `python experiments/battles_archive.py`. Analizele sunt în `docs/EXPERIMENTS.md` (E42 și următoarele).

| Rulare | Strategie | Echipa | Joc | Loc | Scor | Câștigător | Magazine (preț) | Echipe în lobby |
|---|---|---|---|---|---|---|---|---|
| [20261205-234047-enhanced_v2-Byte_M3_Pro](20261205-234047-enhanced_v2-Byte_M3_Pro/report.md) | enhanced_v2 | Byte M3 Pro | practice fixed | **5 / 20** | 1,743,864 | Nutmeg House 2,530,504 | Outpost 37 (26,596), Outpost 12 (60,663) | 24 |
| [20261206-002424-adaptive-Byte_M3_Pro](20261206-002424-adaptive-Byte_M3_Pro/report.md) | adaptive | Byte M3 Pro | practice fixed | **14 / 20** | 1,097,255 | Cumin House 2,098,131 | Outpost 27 (23,270), Outpost 05 (14,266) | 20 |
