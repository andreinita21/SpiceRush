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
# The closer in whole games: does a member finish above us, and what does the second slot cost in score?
run confirm2_closer_sunday_seq_300_v3 --focus "$V3" --base arena20 --hostile hostile_closer19,hostile_closer3_19 \
    --map sunday40 --auction seq --ticks 300 --games 8 --seed redteam-confirm2
# Does the sniper (an exploiter) finish above us where stores are scarce? Whole games.
run dev10_default_seq_300_v3 --focus "$V3" --base arena20 --hostile hostile_auction19,hostile_coalition2_19 \
    --map default --auction seq --ticks 300 --games 8 --seed redteam-dev10
# enhanced_v4's thin start-up (growth_start) against the supply trap: one and four blinkers.
V4='{"kind": "spicebot", "strategy": "enhanced_v4"}'
run dev11_v4_supply_sunday_seq_300 --focus "$V4" --base arena20 --hostile hostile_plain19,hostile_supply19,hostile_supply4_19 \
    --map sunday40 --auction seq --ticks 300 --games 8 --seed redteam-dev11
echo "== done $(date +%H:%M:%S)"
