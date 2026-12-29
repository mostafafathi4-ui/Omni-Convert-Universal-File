#!/usr/bin/env bash
# Linux lanes: base suite and SIMULATED_WINDOWS contracts.
set -euo pipefail
cd "$(dirname "$0")/.."
exec "${PYTHON:-.venv/bin/python}" scripts/run_lanes.py \
  --lane linux-base --lane simulated-windows "$@"
