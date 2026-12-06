# ruff: noqa  (probe kept from the analysis session; run with python3 -I, see docs/apex/realfield.md)
import csv, sys, collections
D, team, until = sys.argv[1], sys.argv[2], int(sys.argv[3])
teams={r["ID"]:r["NAME"] for r in csv.DictReader(open(D+"/db/teams.csv"))}
sup={r["ID"]:int(r["PRICE_PER_UNIT"]) for r in csv.DictReader(open(D+"/db/suppliers.csv"))}
cs=[c for c in csv.DictReader(open(D+"/db/contracts.csv")) if teams[c["TEAM_ID"]]==team]
by=collections.defaultdict(list)
for r in csv.DictReader(open(D+"/stores_by_tick.csv")):
    if r["owner"]==team: by[int(r["tick"])].append(r)
tb={int(r["tick"]):r for r in csv.DictReader(open(D+"/teams_by_tick.csv")) if r["team"]==team}
sub=collections.defaultdict(list); can=collections.defaultdict(list)
for c in cs:
    sub[int(c["SUBMITTED_TICK"])].append(c)
    if c["CANCELLED_TICK"]: can[int(c["CANCELLED_TICK"])].append(c)
for t in range(0, until):
    rows=by.get(t,[])
    shop=" | ".join(f"s{r['store_id']} p{r['price']} st{r['stock_after_tick']} {r['sold'] or '-'}/{r['demanded'] or '-'} r{float(r['rating'] or 0):.2f}" for r in rows)
    new=" ".join(f"+{c['QUANTITY_PER_TICK']}x{c['DURATION_TICKS']}@{c['OFFERED_PRICE']}(s{sup[c['SUPPLIER_ID']]}){'' if c['START_TICK'] else '!'}{'w'+str(int(c['START_TICK'])-t) if c['START_TICK'] and int(c['START_TICK'])-t>1 else ''}" for c in sub.get(t,[]))
    gone=" ".join(f"-{c['QUANTITY_PER_TICK']}x{c['DURATION_TICKS']}(end{c['END_TICK']}{'' if c['START_TICK'] else ',never'})" for c in can.get(t,[]))
    print(f"t{t:3d} cash {tb.get(t,{}).get('balance','-'):>7} score {tb.get(t,{}).get('score','-'):>7} | {shop} | {new} | {gone}")
