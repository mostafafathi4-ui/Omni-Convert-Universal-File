#!/usr/bin/env bash
# Thin wrapper around the local lane orchestrator (H02-T02/H18-T02).
set -euo pipefail
cd "$(dirname "$0")/.."
exec "${PYTHON:-.venv/bin/python}" scripts/run_lanes.py --all "$@"
