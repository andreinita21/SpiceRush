# ruff: noqa  (one-off analysis script of the post-mortem; see docs/apex/postmortem.md)
"""Supply of chosen teams in a real match, by phase of submission (db/contracts.csv).

usage: python -I supply_account.py EXPORT_DIR "Team A;Team B" [phases 1-10,11-30,...]
"""
from __future__ import annotations

import collections
import csv
import sys
from pathlib import Path

E = Path(sys.argv[1])
TEAMS = sys.argv[2].split(";")
PH = [tuple(int(x) for x in p.split("-")) for p in (sys.argv[3] if len(sys.argv) > 3 else "0-10,11-30,31-60,61-150,151-300,301-450,451-500").split(",")]
T = 500


def rows(name):
    with (E / name).open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


teams = {r["ID"]: r["NAME"] for r in rows("db/teams.csv")}
sup = {r["ID"]: (r["NAME"], int(r["PRICE_PER_UNIT"]), int(r["CAPACITY_PER_TICK"])) for r in rows("db/suppliers.csv")}
by_team = collections.defaultdict(list)
for c in rows("db/contracts.csv"):
    by_team[teams[c["TEAM_ID"]]].append(c)
for team in TEAMS:
    cs = by_team[team]
    print(f"\n== {team}: {len(cs)} contracts")
    print(f"  {'submitted':>9} {'n':>4} {'units/t':>7} {'dur':>5} {'offer':>6} {'list':>5} {'prem':>5} {'18':>5} {'19':>5} {'22+':>5} {'wait':>5} {'q.canc':>6} {'a.canc':>6} {'rolled':>6} {'lost':>7} {'cost/unit':>9}")
    tot_paid = tot_units = tot_lost = 0.0
    for a, b in PH:
        sel = [c for c in cs if a <= int(c["SUBMITTED_TICK"]) <= b]
        if not sel:
            continue
        ran = [c for c in sel if c["START_TICK"] != ""]
        q = lambda c: int(c["QUANTITY_PER_TICK"])  # noqa: E731
        units = sum(q(c) for c in sel)
        w = lambda f, cc=sel: sum(f(c) * q(c) for c in cc) / max(1, sum(q(c) for c in cc))  # noqa: E731
        share = lambda lo, hi: sum(q(c) for c in sel if lo <= sup[c["SUPPLIER_ID"]][1] <= hi) / max(1, units)  # noqa: E731
        qc = [c for c in sel if c["STATUS"] == "CANCELLED" and c["START_TICK"] == ""]
        ac = [c for c in sel if c["STATUS"] == "CANCELLED" and c["START_TICK"] != ""]
        lost = sum(0.2 * q(c) * int(c["OFFERED_PRICE"]) * int(c["DURATION_TICKS"]) for c in qc)
        paid = delivered = 0.0
        rolled = 0
        for c in ran:
            end = min(int(c["END_TICK"]), T)
            n = end - int(c["START_TICK"])
            full = q(c) * int(c["OFFERED_PRICE"]) * int(c["DURATION_TICKS"])
            if c["STATUS"] == "CANCELLED" and c["CANCELLED_TICK"] != "":
                ct = int(c["CANCELLED_TICK"])
                n = max(0, min(ct, end) - int(c["START_TICK"]))
                # ContractRefundCalculator: the refund clock starts at activation, so one tick more than
                # the deliveries still due is refunded (less the penalty)
                remaining = max(0, int(c["DURATION_TICKS"]) - (ct - int(c["START_TICK"])))
                full -= 0.8 * q(c) * int(c["OFFERED_PRICE"]) * remaining
                rolled += 1 if int(c["END_TICK"]) - ct == 1 else 0
            paid += full
            delivered += q(c) * max(0, n)
        tot_paid += paid + lost
        tot_units += delivered
        tot_lost += lost
        wait = sum((int(c["START_TICK"]) - int(c["SUBMITTED_TICK"]) - 1) * q(c) for c in ran) / max(1, sum(q(c) for c in ran))
        print(f"  {a:4d}-{b:<4d} {len(sel):4d} {units:7d} {w(lambda c: int(c['DURATION_TICKS'])):5.1f} {w(lambda c: int(c['OFFERED_PRICE'])):6.2f} "
              f"{w(lambda c: sup[c['SUPPLIER_ID']][1]):5.2f} {w(lambda c: int(c['OFFERED_PRICE']) - sup[c['SUPPLIER_ID']][1]):5.2f} {share(18, 18):5.2f} {share(19, 19):5.2f} "
              f"{share(22, 99):5.2f} {wait:5.2f} {len(qc):6d} {len(ac):6d} {rolled:6d} {lost:7.0f} {(paid + lost) / delivered if delivered else 0:9.2f}")
    print(f"  whole game: paid net {tot_paid:,.0f} for {tot_units:,.0f} units delivered = {tot_paid / max(1, tot_units):.2f} per unit; lost on queued cancellations {tot_lost:,.0f}")
