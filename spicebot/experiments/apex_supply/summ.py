# ruff: noqa  (one-off analysis script of the apex supply work; see docs/apex/supply.md)
"""summ.py file.json ... : one line per spec with the headline mechanism numbers."""
import json, sys
def m(sheets, key): return sum(float(s[key]) for s in sheets) / len(sheets)
for path in sys.argv[1:]:
    rep = json.load(open(path))
    print(f"== {rep['cell']} seed {rep['seed']} ({path.split('/')[-1]})")
    base = None
    for raw, games in rep["specs"].items():
        sheets = [next(s for s in g["sheets"] if s["team"].startswith("Focus")) for g in games]
        score = m(sheets, "final_score")
        if base is None: base = score
        st = json.loads(raw).get("set", {})
        label = ",".join(f"{k.replace('supply_','')}={v}" for k, v in st.items()) or "defaults"
        print(f"  {label[:70]:70s} n={len(sheets)} score {score:10,.0f} ({100*(score/base-1):+5.1f}%) rank {m(sheets,'rank'):.2f} net/unit {m(sheets,'net_per_unit'):.2f} offer {m(sheets,'offer_per_unit'):.2f} "
              f"cheap {100*m(sheets,'cheap_share'):.0f}% ovh {100*m(sheets,'overhead'):.1f}% never {m(sheets,'never_activated'):.1f} late {m(sheets,'activated_late'):.1f} qloss {m(sheets,'queue_cancel_loss')/1000:.0f}k "
              f"prem {m(sheets,'premium_credits')/1000:.0f}k n {m(sheets,'contracts'):.0f} t100 {sum(s['score'].get('100',0) for s in sheets)/len(sheets)/1000:.0f}k err {sum(s.get('module_errors',0) for s in sheets)+sum(s['errors'] for s in sheets)+sum(s['rejected'] for s in sheets)}")
