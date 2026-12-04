#!/usr/bin/env bash
# B3: the held-out evaluation of docs/BENCHMARKS.md. Run it ONCE, after the strategy and its
# configuration are frozen and committed. It plays games that were never used while developing:
# a seed of its own, the scenario families of config/holdout.toml, and the opponents of
# sim/opponents/holdout.py, which were written separately, without knowledge of the strategy, and
# were never played against it before this run.
#
# If the strategy is changed because of what these results show, they stop being an evaluation:
# say so in docs/EXPERIMENTS.md and build a new held-out set before claiming anything from them.
# About 20 minutes on 12 cores.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=experiments/results
SEED=20261206   # never used during development, which ran on single-digit seeds (1 by default)
DEV="--opponents bidders --opponents traders --opponents strategists"
NEW="--opponents holdout"
BASE=(--games 30 --seed "$SEED" --variant "baseline:name=baseline" --no-games)

# Known scenarios and known opponents, new games: how much of B1 was luck with the seed.
uv run spicebot benchmark "${BASE[@]}" $DEV --out "$OUT/B3_new_games.json"
# Scenario families never used in development, known opponents.
uv run spicebot benchmark "${BASE[@]}" $DEV --scenarios holdout.toml --out "$OUT/B3_new_scenarios.json"
# Known scenario families, only opponents the strategy has never played.
uv run spicebot benchmark "${BASE[@]}" $NEW --out "$OUT/B3_new_opponents.json"
# Both new.
uv run spicebot benchmark "${BASE[@]}" $NEW --scenarios holdout.toml --out "$OUT/B3_new_scenarios_and_opponents.json"
