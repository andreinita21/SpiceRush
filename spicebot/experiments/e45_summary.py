"""Table of the duels of experiments/e45_batch.sh:  python experiments/e45_summary.py [dir]"""

from __future__ import annotations

import glob
import json
import os
import sys

d = sys.argv[1] if len(sys.argv) > 1 else "var/arena/e45"
print("duel              jocuri  loc A -> B     loc B-A        scor B/A       B>A / A>B")
for f in sorted(glob.glob(f"{d}/*.json")):
    r = json.load(open(f))["results"]["500"]["summary"]
    if not r.get("games"):
        continue
    p = r["paired"]
    print(f"{os.path.basename(f)[:-5]:16s} {r['games']:5d}   {r['a']['rank']:.2f} -> {r['b']['rank']:.2f}  "
          f"{p['rank'][0]:+.2f} ± {p['rank'][1]:.2f}  {100 * p['score_ratio'][0]:+5.1f}% ± {100 * p['score_ratio'][1]:.1f}%   "
          f"{p['b_better']} / {p['a_better']}")
