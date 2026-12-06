# Battles: istoricul meciurilor de antrenament jucate pe serverul neoficial al echipelor

Serverul (`sap-hackathon-2026.durlea.com`) NU este al organizatorilor: este un server ținut de echipe între ele, ca să se compare înaintea concursului. Harta, setările și rivalii sunt cei aleși acolo, nu neapărat cei de la concurs. Fiecare folder este o rulare a botului pornită din `arena/remote.py`: raportul (`report.md`), jurnalul botului (`journal/*.jsonl`: fiecare eveniment, ofertă, acțiune și răspuns), logul (`bot.out`) și, unde lansatorul a colectat date, instantaneele jocului (`snapshots.jsonl`: clasament complet și starea tuturor magazinelor la 20 s). Indexul se reface cu `python experiments/battles_archive.py`. Analizele sunt în `docs/EXPERIMENTS.md` (E42 și următoarele).

| Rulare | Strategie | Echipa | Joc | Loc | Scor | Câștigător | Magazine (preț) | Echipe în lobby |
|---|---|---|---|---|---|---|---|---|
| [20261205-234047-enhanced_v2-Byte_M3_Pro](20261205-234047-enhanced_v2-Byte_M3_Pro/report.md) | enhanced_v2 | Byte M3 Pro | practice fixed | **5 / 20** | 1,743,864 | Nutmeg House 2,530,504 | Outpost 37 (26,596), Outpost 12 (60,663) | 24 |
| [20261206-002424-adaptive-Byte_M3_Pro](20261206-002424-adaptive-Byte_M3_Pro/report.md) | adaptive | Byte M3 Pro | practice fixed | **14 / 20** | 1,097,255 | Cumin House 2,098,131 | Outpost 27 (23,270), Outpost 05 (14,266) | 20 |
| [20261206-010018-adaptive-Byte_M3_Pro_2](20261206-010018-adaptive-Byte_M3_Pro_2/report.md) | adaptive | Byte M3 Pro 2 | practice fixed | **15 / 20** | 1,062,186 | Diana 2 2,771,469 | Outpost 37 (905), Outpost 30 (19,155) | 27 |
| [20261206-010025-enhanced_v2-Byte_M3_Pro](20261206-010025-enhanced_v2-Byte_M3_Pro/report.md) | enhanced_v2 | Byte M3 Pro | practice fixed | **7 / 20** | 1,839,688 | Diana 2 2,771,469 | Outpost 21 (1,516), Outpost 22 (55,490) | 27 |
| [20261206-013509-gpt62_apex_v2-Byte_M3_Pro](20261206-013509-gpt62_apex_v2-Byte_M3_Pro/report.md) | gpt62_apex_v2 | Byte M3 Pro | practice base | **11 / 20** | 1,024,010 | Diana 1 2,532,588 | Outpost 42 (14,310), Outpost 55 (6,826) | 20 |
| [20261206-014103-gpt62_blackout_v2-Byte_M3_Pro_2](20261206-014103-gpt62_blackout_v2-Byte_M3_Pro_2/report.md) | gpt62_blackout_v2 | Byte M3 Pro 2 | practice base | **13 / 20** | 1,001,544 | Diana 1 2,532,588 | Outpost 66 (14,434), Outpost 9 (69,737) | 20 |
