#!/bin/bash
# snap.sh NAME : copy the worktree's spicebot/ to a private snapshot so that a long run is not disturbed by edits
S=${S:-/tmp/claude-1000/s/884759033213/scratchpad/supply}
rm -rf "$S/snap_$1"
rsync -a --exclude .venv --exclude var --exclude __pycache__ --exclude .pytest_cache --exclude .ruff_cache /home/razvan/SpiceRush-wt/apex-supply/spicebot/ "$S/snap_$1/"
echo "$S/snap_$1"
