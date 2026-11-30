#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

if ! "$repo_dir/.venv/bin/python" -c 'import asyncua' >/dev/null 2>&1; then
    "$repo_dir/setup.sh"
fi

exec "$repo_dir/.venv/bin/python" -u "$repo_dir/sender.py" "$@"
