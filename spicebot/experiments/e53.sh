#!/bin/bash
# E53: where the comeback auction is the better one. apex_444 with apex_predator's own shop (so that only the
# auction differs) against apex_predator, by how many stores the map has for each team.
# Run from spicebot/:  bash experiments/e53.sh WORKERS GAMES CELL...   (cell = field:map[:storesPerPlayer][:par]) -> var/arena/e53/
# e.g. bash experiments/e53.sh 10 24 strong19:generated:1.5 arena20:default strong19:default:-:par
# Do not edit code or config in this tree while it runs (each game reads them again): use a frozen copy.
PY=${PY:-.venv/bin/python}
W=$1; G=$2; shift 2
OUT=var/arena/e53; mkdir -p $OUT
APEX='{"kind":"spicebot","strategy":"apex_predator"}'
B='{"kind":"spicebot","strategy":"apex_444","set":{"shop":{}}}'
for cell in "$@"; do
  IFS=: read -r field map spp mode <<< "$cell"
  args=(--field "$field" --map "$map")
  [ -n "$spp" ] && [ "$spp" != "-" ] && args+=(--param "storesPerPlayer=$spp")
  [ "$mode" = "par" ] && args+=(--auction ZONE_PARALLEL)
  name=$(echo "$cell" | tr ':' '_')
  $PY -m arena.duel --a "$APEX" --b "$B" --ticks 500 --games $G --workers $W --seed e53 --out $OUT/$name.json "${args[@]}" > $OUT/$name.log 2>&1
  echo "done $cell $(date +%H:%M:%S): $(grep 'B față de A' $OUT/$name.log | cut -c1-150)" >> $OUT/batch.log
done
echo ALLDONE >> $OUT/batch.log
