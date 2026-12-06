#!/usr/bin/env bash
# E48: settings of 4:44_comeback that the replay of the real games (experiments/game_replay.py)
# favours, checked in the simulator, where rivals react. Each against the shipped 4:44_comeback.
# Run from spicebot/:  bash experiments/e48_batch.sh [workers] [games]   -> var/arena/e48/*.json
set -u
W=${1:-8}; G=${2:-30}
OUT=${OUT:-var/arena/e48}; mkdir -p $OUT
A='{"kind":"spicebot","strategy":"4:44_comeback"}'
v() { echo "{\"kind\":\"spicebot\",\"strategy\":\"4:44_comeback\",\"set\":{$1}}"; }
run() { name=$1; b=$2; shift 2
  [ -s $OUT/$name.json ] && { echo "have $name"; return; }
  .venv/bin/python -m arena.duel --a "$A" --b "$b" --ticks 500 --games $G --workers $W --seed e48 --out $OUT/$name.json "$@" > /dev/null 2>&1
  echo "done $name $(date +%H:%M:%S)"; }
OBS="--field observed19 --map sunday40"; PW="--field pricewar19 --map sunday40"
T1='"evidence_tightens":true,"evidence_premium":1'; T2='"evidence_tightens":true,"evidence_premium":2'
run obs_t1 "$(v "$T1")" $OBS
run s19_t1 "$(v "$T1")" --field strong19
run cp5_t1 "$(v "$T1")" --field v2copies5
run pw_t1  "$(v "$T1")" $PW
run o2_t1  "$(v "$T1")" --field openai2
run obs_t2 "$(v "$T2")" $OBS
run s19_t2 "$(v "$T2")" --field strong19
run cp5_t2 "$(v "$T2")" --field v2copies5
run pw_t2  "$(v "$T2")" $PW
run o2_t2  "$(v "$T2")" --field openai2
run obs_rw065 "$(v '"rating_weight":0.65')" $OBS
run s19_rw065 "$(v '"rating_weight":0.65')" --field strong19
run cp5_rw065 "$(v '"rating_weight":0.65')" --field v2copies5
run inv_rw065 "$(v '"rating_weight":0.65')" --field investors19 --map sunday40
echo ALLDONE_E48
