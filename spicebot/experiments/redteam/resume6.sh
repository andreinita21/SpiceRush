#!/bin/sh
# Red team, resumed session: the queue that replaced the rest of resume4.sh and resume5.sh at 05:20,
# with smaller arms so that it ends before the 07:00 checkpoint. Priority order. One run at a time,
# 2 workers. Run from spicebot/ of the worktree.
PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python
export PYTHONPATH=src:.
OUT=docs/apex/redteam_runs
J=var/arena/redteam
run() {
  name=$1; shift
  echo "== $name $(date +%H:%M:%S)"
  $PY -m arena.hostile_probe --workers 2 --out $J/$name.json "$@" > $OUT/$name.txt 2>&1
  grep -v "^detalii" $OUT/$name.txt | head -16
}
V3='{"kind": "spicebot", "strategy": "enhanced_v3"}'
V4='{"kind": "spicebot", "strategy": "enhanced_v4"}'
APEX='{"kind": "spicebot", "strategy": "apex_predator"}'

# 1. The zone attack at 500 ticks (confirm seed; 300 ticks ran in resume4.sh).
run confirm1_zone_sunday_seq_500_v3 --focus "$V3" --base arena20 \
    --hostile hostile_plain19,hostile_zone2_19,hostile_predator19 \
    --map sunday40 --auction seq --ticks 500 --games 8 --seed redteam-confirm1
# 2. The DNQ path on the Default map, sequential (confirm seed).
run confirm3_default_seq_v3 --auction-only --focus "$V3" --base arena20 \
    --hostile hostile_coalition2_19,hostile_coalition19 \
    --map default --auction seq --ticks 300 --games 32 --seed redteam-confirm3
# 3. Default map, ZONE_PARALLEL (lost to a merge in resume1): walls and coalitions.
run dev4b_default_par_v3 --auction-only --focus "$V3" --base arena20 \
    --hostile hostile_flood19,hostile_flood4_19,hostile_coalition19,hostile_closer2_19 \
    --map default --auction par --ticks 300 --games 12 --seed redteam-dev4
# 4. The mirror control of raid3.
run dev5_mirror_raid3_sunday_seq_300_v3 --focus "$V3" --base arena20 --hostile hostile_copy3_19,hostile_raid3_19 \
    --map sunday40 --auction seq --ticks 300 --games 8 --seed redteam-dev5
# 5. The closer in whole games: score, rank, and whether a member finishes above us.
run confirm2_closer_sunday_seq_300_v3 --focus "$V3" --base arena20 --hostile hostile_closer19,hostile_closer3_19 \
    --map sunday40 --auction seq --ticks 300 --games 8 --seed redteam-confirm2
# 6. enhanced_v4 (shaded bids, thin start): the attackers' model is v4.
export REDTEAM_SHADOW=enhanced_v4
run dev7_v4_sunday_seq_300 --focus "$V4" --base arena20 \
    --hostile hostile_auction19,hostile_raid19,hostile_zone2_19,hostile_closer3_19 \
    --map sunday40 --auction seq --ticks 300 --games 6 --seed redteam-dev7
# 7. apex_predator with its merged defaults.
export REDTEAM_SHADOW=apex_predator
run dev8_apex_zone_sunday_seq_300 --focus "$APEX" --base arena20 \
    --hostile hostile_plain19,hostile_zone2_19,hostile_predator19,hostile_closer3_19 \
    --map sunday40 --auction seq --ticks 300 --games 6 --seed redteam-dev8
run dev8_apex_flood_default_par --auction-only --focus "$APEX" --base arena20 \
    --hostile hostile_flood19,hostile_flood4_19 --map default --auction par --ticks 300 --games 10 --seed redteam-dev8
unset REDTEAM_SHADOW
# 8. A field of legitimate strong rivals (practice game 20, investors19) as background.
run dev9_investors_sunday_seq_300_v3 --focus "$V3" --base investors19 \
    --hostile hostile_plain_investors,hostile_zone2_investors,hostile_predator_investors,hostile_closer3_investors \
    --map sunday40 --auction seq --ticks 300 --games 6 --seed redteam-dev9
# 9. If time remains.
run dev10_default_seq_300_v3 --focus "$V3" --base arena20 --hostile hostile_auction19,hostile_coalition2_19 \
    --map default --auction seq --ticks 300 --games 6 --seed redteam-dev10
run dev11_v4_supply_sunday_seq_300 --focus "$V4" --base arena20 --hostile hostile_plain19,hostile_supply19,hostile_supply4_19 \
    --map sunday40 --auction seq --ticks 300 --games 6 --seed redteam-dev11
echo "== done $(date +%H:%M:%S)"
