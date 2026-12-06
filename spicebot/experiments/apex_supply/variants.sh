#!/bin/bash
# variants.sh SNAP OUTPREFIX GAMES SEED CELLS... -- then variants are read from $S/variants.list (one JSON "set" per line, {} = defaults)
S=${S:-/tmp/claude-1000/s/884759033213/scratchpad/supply}
PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python
snap=$1; out=$2; games=$3; seed=$4; shift 4
cd $S/snap_$snap || exit 1
specs=()
while IFS= read -r line; do
  [ -z "$line" ] && continue
  specs+=(--spec "{\"kind\":\"spicebot\",\"strategy\":\"apex_predator\",\"set\":$line}")
done < $S/variants.list
for cell in "$@"; do
  f=${cell%%:*}; rest=${cell#*:}; m=${rest%%:*}; a=${rest##*:}
  PYTHONPATH=src $PY -m arena.supply_probe "${specs[@]}" --field $f --map $m --auction $a --games $games --seed $seed --workers 4 --out $S/${out}_${f}_${m}_${a}.json > $S/${out}_${f}_${m}_${a}.txt 2>&1
done
echo done
