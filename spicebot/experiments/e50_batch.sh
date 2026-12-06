#!/usr/bin/env bash
# E50: apex_444 (the auction of 4:44_comeback, the shop of apex_predator) against each of its two
# parents, on the clones of the real matches and on the arena fields.
# Run from spicebot/:  bash experiments/e50_batch.sh [workers] [games] [which: seq|par|all]
# PY is the interpreter (a virtual environment of another checkout works with PYTHONPATH=src).
set -u
W=${1:-8}; G=${2:-30}; WHICH=${3:-all}
PY=${PY:-.venv/bin/python}
OUT=${OUT:-var/arena/e50}; mkdir -p $OUT
APEX='{"kind":"spicebot","strategy":"apex_predator"}'
C444='{"kind":"spicebot","strategy":"4:44_comeback"}'
NEW='{"kind":"spicebot","strategy":"apex_444"}'
run() { name=$1; a=$2; b=$3; shift 3
  [ -s $OUT/$name.json ] && { echo "have $name"; return; }
  $PY -m arena.duel --a "$a" --b "$b" --ticks 500 --games $G --workers $W --seed e50 --out $OUT/$name.json "$@" > $OUT/$name.log 2>&1
  echo "done $name $(date +%H:%M:%S): $(grep 'B față de A' $OUT/$name.log | cut -c1-160)"; }
if [ "$WHICH" != par ]; then
  # the same shop, the auction differs
  run seq_g7_apex    "$APEX" "$NEW" --field real20b --map sunday40
  run seq_g20_apex   "$APEX" "$NEW" --field realg20 --map practice20
  run seq_obs_apex   "$APEX" "$NEW" --field observed19 --map sunday40
  run seq_s19_apex   "$APEX" "$NEW" --field strong19
  # the same auction, the shop differs
  run seq_g7_444     "$C444" "$NEW" --field real20b --map sunday40
  run seq_g20_444    "$C444" "$NEW" --field realg20 --map practice20
  run seq_obs_444    "$C444" "$NEW" --field observed19 --map sunday40
  run seq_s19_444    "$C444" "$NEW" --field strong19
  run seq_inv_apex   "$APEX" "$NEW" --field investors19 --map sunday40
  run seq_g17_apex   "$APEX" "$NEW" --field real17 --map practice17
fi
if [ "$WHICH" != seq ]; then
  # rounds open together: apex_444 bids as 4:44_comeback there; apex_predator has its own plan
  run par_s19_apex   "$APEX" "$NEW" --field strong19 --auction ZONE_PARALLEL
  run par_obs_apex   "$APEX" "$NEW" --field observed19 --map sunday40 --auction ZONE_PARALLEL
  run par_g20_apex   "$APEX" "$NEW" --field realg20 --map practice20 --auction ZONE_PARALLEL
  run par_s19_444    "$C444" "$NEW" --field strong19 --auction ZONE_PARALLEL
fi
echo ALLDONE_E50
