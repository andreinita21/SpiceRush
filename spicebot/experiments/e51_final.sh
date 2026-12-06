#!/usr/bin/env bash
# E51, final check: apex_444 as shipped (the auction of 4:44_comeback with the team count of the
# standings, the shop of apex_predator with rating_weight 0.8) against apex_predator and against
# 4:44_comeback. Run from spicebot/:  bash experiments/e51_final.sh [workers] [games]
set -u
W=${1:-8}; G=${2:-30}
PY=${PY:-.venv/bin/python}
OUT=${OUT:-var/arena/e51f}; mkdir -p $OUT
APEX='{"kind":"spicebot","strategy":"apex_predator"}'
C444='{"kind":"spicebot","strategy":"4:44_comeback"}'
NEW='{"kind":"spicebot","strategy":"apex_444"}'
run() { name=$1; a=$2; shift 2
  [ -s $OUT/$name.json ] && { echo "have $name"; return; }
  $PY -m arena.duel --a "$a" --b "$NEW" --ticks 500 --games $G --workers $W --seed e51f --out $OUT/$name.json "$@" > $OUT/$name.log 2>&1
  echo "done $name $(date +%H:%M:%S): $(grep 'B față de A' $OUT/$name.log | cut -c1-160)"; }
run g7_apex   "$APEX" --field real20b --map sunday40
run g20_apex  "$APEX" --field realg20 --map practice20
run g17_apex  "$APEX" --field real17 --map practice17
run s19_apex  "$APEX" --field strong19
run obs_apex  "$APEX" --field observed19 --map sunday40
run g7_444    "$C444" --field real20b --map sunday40
run g20_444   "$C444" --field realg20 --map practice20
run s19_444   "$C444" --field strong19
run par_s19_apex "$APEX" --field strong19 --auction ZONE_PARALLEL
run par_g20_apex "$APEX" --field realg20 --map practice20 --auction ZONE_PARALLEL
echo ALLDONE_E51F
