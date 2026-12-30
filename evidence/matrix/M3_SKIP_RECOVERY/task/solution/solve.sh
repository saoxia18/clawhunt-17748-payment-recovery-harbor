#!/usr/bin/env bash
set -euo pipefail
SOLUTION_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TASK_ROOT="$(cd "$SOLUTION_ROOT/.." && pwd)"
TARGET_ROOT="${1:-$TASK_ROOT}"
TARGET_APP="$TARGET_ROOT/environment/app/payment_recovery"
if [[ ! -d "$TARGET_APP" ]]; then
  echo "Target application not found: $TARGET_APP" >&2
  exit 1
fi
for name in db.py models.py notification.py recovery.py repository.py; do
  cp "$SOLUTION_ROOT/reference/$name" "$TARGET_APP/$name"
done
echo "REFERENCE_APPLIED files=5 target=$TARGET_APP"
