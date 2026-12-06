import sys, json, statistics as st
teams = json.load(open("/tmp/claude-1000/s/884759033213/scratchpad/agentA/curves.json"))
WIN = ["1-10", "11-30", "31-60", "61-150", "151-300", "301-500"]
def line(t):
    w = t["win"]
    return (f"{t['match']:3s} {t['team'][:14]:14s} r{t['rank']:<2d} c0={t['cash0']:6,d} cl0={t['cl0']:4.0f} fs={t['first_sale']} | dW " + " ".join(f"{w[k]['dW']:5.1f}" for k in WIN)
            + " | ds " + " ".join(f"{w[k]['ds']:5.1f}" for k in WIN) + " | u " + " ".join(f"{w[k]['units']:4.2f}" for k in WIN) + " | p " + " ".join(f"{w[k]['price']:4.1f}" for k in WIN))
print("POOR (<12k)")
for t in sorted([t for t in teams if t["cash0"] < 12000], key=lambda t: (t["match"], t["rank"])): print(line(t))
print("RICH (60-95k)")
for t in sorted([t for t in teams if 60000 <= t["cash0"] <= 95000], key=lambda t: (t["match"], t["rank"])): print(line(t))
print(">95k")
for t in sorted([t for t in teams if t["cash0"] > 95000], key=lambda t: (t["match"], t["rank"])): print(line(t))
print("TOP-4 per match")
for t in sorted([t for t in teams if t["rank"] <= 4], key=lambda t: (t["match"], t["rank"])): print(line(t))
