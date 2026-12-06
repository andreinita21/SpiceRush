#!/usr/bin/env bash
# E51: the rating weight of apex_predator's shop (rating_weight of [strategy.adaptive], 0.5 as shipped),
# against the shop as it is, on the clones of the real matches and on the arena fields. Same auction in both arms.
# Run from spicebot/:  bash experiments/e51_batch.sh [workers] [games]
set -u
W=${1:-8}; G=${2:-30}
PY=${PY:-.venv/bin/python}
OUT=${OUT:-var/arena/e51}; mkdir -p $OUT
APEX='{"kind":"spicebot","strategy":"apex_predator"}'
run() { name=$1; b=$2; shift 2
  [ -s $OUT/$name.json ] && { echo "have $name"; return; }
  $PY -m arena.duel --a "$APEX" --b "$b" --ticks 500 --games $G --workers $W --seed e51 --out $OUT/$name.json "$@" > $OUT/$name.log 2>&1
  echo "done $name $(date +%H:%M:%S): $(grep 'B față de A' $OUT/$name.log | cut -c1-160)"; }
for RW in ${WEIGHTS:-0.8 0.65}; do
  B="{\"kind\":\"spicebot\",\"strategy\":\"apex_predator\",\"set\":{\"rating_weight\":$RW}}"
  run rw${RW}_g7    "$B" --field real20b --map sunday40
  run rw${RW}_g20   "$B" --field realg20 --map practice20
  run rw${RW}_obs   "$B" --field observed19 --map sunday40
  run rw${RW}_inv   "$B" --field investors19 --map sunday40
  run rw${RW}_s19   "$B" --field strong19
  run rw${RW}_g17   "$B" --field real17 --map practice17
done
echo ALLDONE_E51
