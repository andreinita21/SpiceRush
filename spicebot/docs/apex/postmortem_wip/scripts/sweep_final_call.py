"""Final calls lost to early bids: 100 contested rounds (tests/unit/test_runtime_hardening.py),
rival raising every 0.05-0.77 s, 20-100 ms each way. Run from spicebot/ with PYTHONPATH=src:
    python docs/apex/postmortem_wip/scripts/sweep_final_call.py NEW
For the old runtime, put the bot.py of fd736db^ in place first."""
import sys, collections
sys.path[:0] = ["tests/unit", "tests"]
import logging; logging.disable(logging.CRITICAL)
import test_runtime_hardening as t
res = collections.Counter(); n = 0; detail = []
for one_way in (0.02, 0.04, 0.075, 0.1):
    for every in [0.05 + 0.03 * i for i in range(25)]:
        server, bot = t.play_contested_round(every, one_way_s=one_way)
        final = [b for b in server.bids if b["amount"] >= 5_000]
        n += 1
        code = final[0]["code"] if final else "NOT_SENT"
        res[code] += 1
        res["429s"] += sum(b["code"] == "BID_RATE_LIMITED" for b in server.bids)
        res["too_low"] += sum(b["code"] == "BID_TOO_LOW" for b in server.bids)
        res["bids"] += len(server.bids)
        if code != "OK": detail.append((one_way, round(every, 2), code))
print(sys.argv[1], "rounds", n, dict(res)); print("lost finals:", detail[:20])
