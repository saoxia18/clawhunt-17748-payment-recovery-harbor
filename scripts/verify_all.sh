#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
if [[ -x "$ROOT/.venv/bin/python" ]]; then
  export PYTHON="$ROOT/.venv/bin/python"
else
  export PYTHON="${PYTHON:-python3.11}"
fi
"$PYTHON" scripts/run_matrix.py
bash scripts/verify_licenses.sh
"$PYTHON" scripts/build_trajectory.py
"$PYTHON" scripts/audit_delivery.py
