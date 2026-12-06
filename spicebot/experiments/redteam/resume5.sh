#!/bin/sh
# Red team, resumed session, third queue (after resume4.sh): confirm the DNQ path on the Default map
# (sequential: deniers take the rounds we would win, copies of our bot tie our at-risk bid at the end).
PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python
export PYTHONPATH=src:.
OUT=docs/apex/redteam_runs
J=var/arena/redteam
run() {
  name=$1; shift
  echo "== $name $(date +%H:%M:%S)"
  $PY -m arena.hostile_probe --workers 2 --out $J/$name.json "$@" > $OUT/$name.txt 2>&1
  grep -v "^detalii" $OUT/$name.txt | head -14
}
V3='{"kind": "spicebot", "strategy": "enhanced_v3"}'
run confirm3_default_seq_v3 --auction-only --focus "$V3" --base arena20 \
    --hostile hostile_coalition2_19,hostile_coalition19,hostile_closer2_19 \
    --map default --auction seq --ticks 300 --games 32 --seed redteam-confirm3
# Does the sniper (an exploiter) finish above us where stores are scarce? Whole games.
run dev10_default_seq_300_v3 --focus "$V3" --base arena20 --hostile hostile_auction19,hostile_coalition2_19 \
    --map default --auction seq --ticks 300 --games 8 --seed redteam-dev10
echo "== done $(date +%H:%M:%S)"
