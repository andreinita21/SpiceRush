#!/bin/sh
# Red team, resumed session: whole games. Confirm the zone attack (seed redteam-confirm1, 300 and 500
# ticks, with the plain control in the same seat), and the mirror control of raid3 (dev seed).
# Run from spicebot/ of the worktree. One run at a time, 2 workers. Outputs in docs/apex/redteam_runs/.
PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python
export PYTHONPATH=src:.
OUT=docs/apex/redteam_runs
J=var/arena/redteam
run() {
  name=$1; shift
  echo "== $name $(date +%H:%M:%S)"
  $PY -m arena.hostile_probe --workers 2 --out $J/$name.json "$@" > $OUT/$name.txt 2>&1
  grep -v "^detalii" $OUT/$name.txt
}
FOCUS=${FOCUS:-'{"kind": "spicebot", "strategy": "enhanced_v3"}'}
TAG=${TAG:-v3}
run confirm1_zone_sunday_seq_300_$TAG --focus "$FOCUS" --base arena20 \
    --hostile hostile_plain19,hostile_zone19,hostile_zone2_19,hostile_predator19 \
    --map sunday40 --auction seq --ticks 300 --games 8 --seed redteam-confirm1
run confirm1_zone_sunday_seq_500_$TAG --focus "$FOCUS" --base arena20 \
    --hostile hostile_plain19,hostile_zone19,hostile_zone2_19,hostile_predator19 \
    --map sunday40 --auction seq --ticks 500 --games 8 --seed redteam-confirm1
run dev5_mirror_raid3_sunday_seq_300_$TAG --focus "$FOCUS" --base arena20 \
    --hostile hostile_copy3_19,hostile_raid3_19 \
    --map sunday40 --auction seq --ticks 300 --games 8 --seed redteam-dev5
echo "== done $(date +%H:%M:%S)"
