#!/bin/sh
# Red team, resumed session: auction-only search for DNQ and one-store outcomes (dev seeds).
# Run from spicebot/ of the worktree. One run at a time, 2 workers. Outputs in docs/apex/redteam_runs/.
PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python
export PYTHONPATH=src:.
OUT=docs/apex/redteam_runs
J=var/arena/redteam
run() {
  name=$1; shift
  echo "== $name $(date +%H:%M:%S)"
  $PY -m arena.hostile_probe --auction-only --workers 2 --out $J/$name.json "$@" > $OUT/$name.txt 2>&1
  tail -n +1 $OUT/$name.txt | grep -v "^detalii"
}
# A. The second slot on Sunday40 sequential: the closer coalition of 1, 2, 3.
run dev4_closer_sunday_seq --base arena20 --hostile hostile_closer19,hostile_closer2_19,hostile_closer3_19 \
    --map sunday40 --auction seq --ticks 300 --games 20 --seed redteam-dev4
# B. Default map, ZONE_PARALLEL: walls, coalitions.
run dev4_default_par --base arena20 --hostile hostile_flood19,hostile_flood2_19,hostile_flood4_19,hostile_coalition19,hostile_closer2_19 \
    --map default --auction par --ticks 300 --games 16 --seed redteam-dev4
# C. Default map, sequential: coalitions, closer, shill, sniper.
run dev4_default_seq --base arena20 --hostile hostile_coalition2_19,hostile_coalition19,hostile_closer2_19,hostile_shill19,hostile_auction19 \
    --map default --auction seq --ticks 300 --games 16 --seed redteam-dev4
# D. Sunday40, ZONE_PARALLEL.
run dev4_sunday_par --base arena20 --hostile hostile_flood19,hostile_flood4_19,hostile_closer2_19,hostile_zone19 \
    --map sunday40 --auction par --ticks 300 --games 16 --seed redteam-dev4
echo "== done $(date +%H:%M:%S)"
