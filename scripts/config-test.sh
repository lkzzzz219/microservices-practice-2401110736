#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
for python_cmd in python python3; do
  if command -v "$python_cmd" >/dev/null 2>&1 && "$python_cmd" -c 'import yaml' >/dev/null 2>&1; then
    exec "$python_cmd" scripts/config-test.py "$@"
  fi
done
echo 'FAIL: Python 3 / PyYAML required; python -m pip install -r scripts/requirements-config.txt' >&2
exit 1
