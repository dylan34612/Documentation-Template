#!/usr/bin/env bash
# One-command setup for this notebook on macOS / Linux.
#   ./tools/setup.sh
#   ./tools/setup.sh --profile personal --all
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

python_bin=""
for candidate in python3 python; do
  if command -v "$candidate" >/dev/null 2>&1; then python_bin="$candidate"; break; fi
done
if [ -z "$python_bin" ]; then
  echo "Python 3 not found on PATH. Install it and re-run." >&2
  exit 1
fi

exec "$python_bin" "$root/tools/setup.py" "$@"
