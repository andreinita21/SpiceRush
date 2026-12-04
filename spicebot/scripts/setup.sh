#!/usr/bin/env bash
# One-step setup on a fresh machine: pinned dependencies, local .env, configuration check.
set -euo pipefail
cd "$(dirname "$0")/.."

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is required (https://docs.astral.sh/uv/). Install it, then re-run this script." >&2
  exit 1
fi

uv sync --frozen

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Installed. Created .env from .env.example: set SPICEBOT_URL and SPICEBOT_API_KEY in it,"
  echo "then run 'make check-config'. 'make test' and the simulator need neither."
  exit 0
fi

if uv run spicebot check-config >/dev/null; then
  echo "Configuration OK. Next: 'make test', then 'make smoke' with the server reachable."
else
  echo "Fix the configuration error above (usually a missing URL or key in .env), then run 'make check-config'." >&2
  exit 2
fi
