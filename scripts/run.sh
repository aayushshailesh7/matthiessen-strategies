#!/bin/bash
# Entry point for launchd and the Makefile: load .env, then run the daily runner.
#   scripts/run.sh                 loop forever (launchd)
#   scripts/run.sh --once          one refresh + paper pass now
#   scripts/run.sh status          health check (exit 0 = healthy)
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -f .env ]; then set -a; . ./.env; set +a; fi
export MTCX_HOME="$PWD"
exec .venv/bin/python -m mtcx.daemon "$@"
