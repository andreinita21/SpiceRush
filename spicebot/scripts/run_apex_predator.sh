#!/usr/bin/env bash
# Starts apex_predator exactly as it played on 6 December 2026, 09:43-10:06, in the same match as
# apex_444: 5th of 19 with 2,544,969 (run: battles/20261206-094242-apex_predator-Byte_M3_Pro).
#
#   spicebot/scripts/run_apex_predator.sh                  launcher page on port 8794 (or the next free one)
#   spicebot/scripts/run_apex_predator.sh --port 8796      another port
#   spicebot/scripts/run_apex_predator.sh --no-browser     do not open the page by itself
#
# The API key is pasted in the page that opens; it is never given on the command line.

NAME="apex_predator"
STRATEGY="apex_predator"
REF_LABEL="ramura apex-predator"
COMMIT="8d27910125beb18463b4aa6da9e66b281a54157b"
PORT="8794"
RESULT="locul 5 din 19, 2.544.969, 6 decembrie 09:43"

. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/played_bot.sh"
