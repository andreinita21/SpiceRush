#!/usr/bin/env bash
# E48, final check: the shipped 4:44_comeback against enhanced_v2 and against the 4:44_comeback of
# E47 (before the settings of E48), one round at a time and zone-parallel.
# Run from spicebot/:  bash experiments/e48_final.sh [workers] [games] [fields: seq|par|all]
set -u
W=${1:-8}; G=${2:-40}; WHICH=${3:-all}
OUT=${OUT:-var/arena/e48f}; mkdir -p $OUT
V2='{"kind":"spicebot","strategy":"enhanced_v2"}'
NEW='{"kind":"spicebot","strategy":"4:44_comeback"}'
OLD='{"kind":"spicebot","strategy":"4:44_comeback","set":{"evidence_tightens":false,"rating_weight":0.5,"max_cash_share":0.7}}'
run() { name=$1; a=$2; shift 2
  [ -s $OUT/$name.json ] && { echo "have $name"; return; }
  .venv/bin/python -m arena.duel --a "$a" --b "$NEW" --ticks 500 --games $G --workers $W --seed e48f --out $OUT/$name.json "$@" > /dev/null 2>&1
  echo "done $name $(date +%H:%M:%S)"; }
fields() { tag=$1; shift
  run ${tag}obs_v2   "$V2"  --field observed19 --map sunday40 "$@"
  run ${tag}inv_v2   "$V2"  --field investors19 --map sunday40 "$@"
  run ${tag}pw_v2    "$V2"  --field pricewar19 --map sunday40 "$@"
  run ${tag}s19_v2   "$V2"  --field strong19 "$@"
  run ${tag}s19d_v2  "$V2"  --field strong19 --map default "$@"
  run ${tag}cp5_v2   "$V2"  --field v2copies5 "$@"
  run ${tag}o2_v2    "$V2"  --field openai2 "$@"
  run ${tag}obs_old  "$OLD" --field observed19 --map sunday40 "$@"
  run ${tag}inv_old  "$OLD" --field investors19 --map sunday40 "$@"
  run ${tag}pw_old   "$OLD" --field pricewar19 --map sunday40 "$@"
  run ${tag}s19_old  "$OLD" --field strong19 "$@"
  run ${tag}cp5_old  "$OLD" --field v2copies5 "$@"
  run ${tag}o2_old   "$OLD" --field openai2 "$@"
}
[ "$WHICH" = par ] || fields seq_
[ "$WHICH" = seq ] || fields par_ --auction ZONE_PARALLEL
echo ALLDONE_F
