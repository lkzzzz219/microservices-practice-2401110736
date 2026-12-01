#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

for python_cmd in python3 python; do
  if command -v "$python_cmd" >/dev/null 2>&1 && "$python_cmd" -c 'import sys; sys.exit(sys.version_info.major != 3)' >/dev/null 2>&1; then
    exec "$python_cmd" -u scripts/message-test.py "$@"
  fi
done

echo 'FAIL message-test: Python 3 is required.' >&2
exit 1
