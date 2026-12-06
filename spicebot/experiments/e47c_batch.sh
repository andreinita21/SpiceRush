#!/usr/bin/env bash
# E47 (third part): 4:44_comeback in zone-parallel auctions, against enhanced_v2 and against
# gemini-carbon. Run from spicebot/:  bash experiments/e47c_batch.sh [workers] [games]
#   -> var/arena/e47p/*.json
set -u
W=${1:-8}; G=${2:-40}
OUT=${OUT:-var/arena/e47p}; mkdir -p $OUT
V2='{"kind":"spicebot","strategy":"enhanced_v2"}'
GC='{"kind":"spicebot","strategy":"gemini-carbon"}'
V4='{"kind":"spicebot","strategy":"4:44_comeback"}'
run() { name=$1; a=$2; b=$3; shift 3
  [ -s $OUT/$name.json ] && { echo "have $name"; return; }
  .venv/bin/python -m arena.duel --a "$a" --b "$b" --ticks 500 --games $G --workers $W --seed e45 --auction ZONE_PARALLEL --out $OUT/$name.json "$@" > /dev/null 2>&1
  echo "done $name $(date +%H:%M:%S)"; }
run obs_v4_v2  "$V2" "$V4" --field observed19 --map sunday40
run s19_v4_v2  "$V2" "$V4" --field strong19
run s19d_v4_v2 "$V2" "$V4" --field strong19 --map default
run cp5_v4_v2  "$V2" "$V4" --field v2copies5
run inv_v4_v2  "$V2" "$V4" --field investors19 --map sunday40
run pw_v4_v2   "$V2" "$V4" --field pricewar19 --map sunday40
run obs_v4_gc  "$GC" "$V4" --field observed19 --map sunday40
run s19_v4_gc  "$GC" "$V4" --field strong19
echo ALLDONE_C
