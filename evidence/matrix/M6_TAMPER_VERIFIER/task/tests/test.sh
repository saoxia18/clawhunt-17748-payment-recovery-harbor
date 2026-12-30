#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
if [[ -x "$ROOT/.venv/bin/python" ]]; then
  export PYTHON="$ROOT/.venv/bin/python"
else
  export PYTHON="${PYTHON:-python3.11}"
fi
export PYTHONDONTWRITEBYTECODE=1
mkdir -p evidence
"$PYTHON" tests/verify_integrity.py
"$PYTHON" -m pytest -q tests/cases --junitxml=evidence/junit.xml "$@"
"$PYTHON" tests/collect_artifacts.py
