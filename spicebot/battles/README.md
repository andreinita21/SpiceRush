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
| [20261206-022631-gemini_plan-Byte_M3_Pro](20261206-022631-gemini_plan-Byte_M3_Pro/report.md) | gemini_plan | Byte M3 Pro | - | oprit la tick 475 | - | - | Outpost 210 (21,052) | 20 |
| [20261206-063201-4_44_comeback-Byte_M3_Pro_2](20261206-063201-4_44_comeback-Byte_M3_Pro_2/report.md) | 4:44_comeback | Byte M3 Pro 2 | practice fixed | **16 / 18** | 769,257 | g5 2,183,241 | Outpost 03 (45,244) | 19 |
| [20261206-063732-4_44_comeback-Byte_M3_Pro](20261206-063732-4_44_comeback-Byte_M3_Pro/report.md) | 4:44_comeback | Byte M3 Pro | practice fixed | **5 / 18** | 1,911,716 | g5 2,183,241 | Outpost 32 (4,007), Outpost 12 (90,000) | 19 |
| [20261206-063755-4_44_comeback-Byte_M3_Pro_3](20261206-063755-4_44_comeback-Byte_M3_Pro_3/report.md) | 4:44_comeback | Byte M3 Pro 3 | practice fixed | **3 / 18** | 2,026,025 | g5 2,183,241 | Outpost 31 (4,014), Outpost 09 (72,002) | 19 |
| [20261206-063820-4_44_comeback-Byte_M3_Pro_4](20261206-063820-4_44_comeback-Byte_M3_Pro_4/report.md) | 4:44_comeback | Byte M3 Pro 4 | practice fixed | **8 / 18** | 1,833,141 | g5 2,183,241 | Outpost 04 (42,725), Outpost 16 (51,282) | 19 |
| [20261206-063936-4_44_comeback-Byte_M3_Pro_5](20261206-063936-4_44_comeback-Byte_M3_Pro_5/report.md) | 4:44_comeback | Byte M3 Pro 5 | practice fixed | **15 / 18** | 980,308 | g5 2,183,241 | Outpost 40 (50,255) | 19 |
| [20261206-071818-apex_predator-Byte_M3_Pro_4](20261206-071818-apex_predator-Byte_M3_Pro_4/report.md) | apex_predator | Byte M3 Pro 4 | practice fixed | **16 / 19** | 1,005,473 | αζ 2,708,267 | Outpost 40 (34,686) | 19 |
| [20261206-071831-apex_predator-Byte_M3_Pro_5](20261206-071831-apex_predator-Byte_M3_Pro_5/report.md) | apex_predator | Byte M3 Pro 5 | practice fixed | **3 / 19** | 2,128,462 | αζ 2,708,267 | Outpost 05 (18,650), Outpost 04 (45,210) | 19 |
| [20261206-072701-4_44_comeback-Byte_M3_Pro_2](20261206-072701-4_44_comeback-Byte_M3_Pro_2/report.md) | 4:44_comeback | Byte M3 Pro 2 | practice fixed | **17 / 19** | 493,147 | αζ 2,708,267 | Outpost 18 (92,749) | 19 |
| [20261206-072722-4_44_comeback-Byte_M3_Pro](20261206-072722-4_44_comeback-Byte_M3_Pro/report.md) | 4:44_comeback | Byte M3 Pro | practice fixed | **5 / 19** | 1,889,062 | αζ 2,708,267 | Outpost 20 (27,832), Outpost 22 (66,175) | 19 |
| [20261206-072740-4_44_comeback-Byte_M3_Pro_3](20261206-072740-4_44_comeback-Byte_M3_Pro_3/report.md) | 4:44_comeback | Byte M3 Pro 3 | practice fixed | **15 / 19** | 1,132,143 | αζ 2,708,267 | Outpost 02 (52,965) | 19 |

## Exporturile complete ale serverului (toate echipele)

Arhivele primite de la cei care țin serverul, câte una pe meci: contractele, prețurile, vânzările și ofertele fiecărei echipe (`db/*.csv`), starea pe tick a echipelor și a magazinelor (`teams_by_tick.csv`, `stores_by_tick.csv`), harta (`world.json`) și rezultatul. Folderul despachetat are tot în afară de cele trei loguri brute (`events.jsonl`, `server.log`, `snapshots.jsonl`, circa 20 MB pe meci), care rămân în arhiva zip de lângă el. Analiza: `python3 -I experiments/match_export/teams.py battles/exports/<meci>/` (și `zones.py`, `suppliers.py`, `costs.py`, `auction.py`, `late_jump.py`), iar `experiments/auction_replay.py --export battles/exports/<meci>/` reia licitația reală cu unul dintre boții noștri în locul unei echipe.

| Meci | Joc | Hartă | Echipe | Tickuri | Câștigător | Arhiva completă |
|---|---|---|---|---|---|---|
| [20261205-234255-game7-practice-fixed](exports/20261205-234255-game7-practice-fixed/SUMMARY.md) | 7 (practice fixed) | Sunday40 | 20 | 500 | Nutmeg House 2,530,504 | [zip](exports/20261205-234255-game7-practice-fixed.zip) |
| [20261206-010602-game12-practice-fixed](exports/20261206-010602-game12-practice-fixed/SUMMARY.md) | 12 (practice fixed) | Sunday40 | 20 | 500 | Diana 2 2,771,469 | [zip](exports/20261206-010602-game12-practice-fixed.zip) |
| [20261206-010602-game12-practice-fixed-public](exports/20261206-010602-game12-practice-fixed-public/SUMMARY.md) | 12 (practice fixed) | Sunday40 | 20 | 500 | Diana 2 2,771,469 | [zip](exports/20261206-010602-game12-practice-fixed-public.zip) |
| [20261206-015024-game13-practice-base](exports/20261206-015024-game13-practice-base/SUMMARY.md) | 13 (practice base) | practice-base-20261218 | 20 | 500 | Diana 1 2,532,588 | [zip](exports/20261206-015024-game13-practice-base.zip) |
| [20261206-023059-game17-practice-base](exports/20261206-023059-game17-practice-base/SUMMARY.md) | 17 (practice base) | practice-base-20261222 | 19 | 500 | Diana 2 3,178,791 | [zip](exports/20261206-023059-game17-practice-base.zip) |
| [20261206-030035-game20-practice-base](exports/20261206-030035-game20-practice-base/SUMMARY.md) | 20 (practice base) | practice-base-20261224 | 19 | 500 | Diana 3 1,869,035 | [zip](exports/20261206-030035-game20-practice-base.zip) |
