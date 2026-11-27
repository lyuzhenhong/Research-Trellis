#!/usr/bin/env bash
set -euo pipefail

entry=${BASH_SOURCE[0]}
while [[ -L "$entry" ]]; do
  dir=$(cd -- "$(dirname -- "$entry")" && pwd -P)
  entry=$(readlink "$entry")
  [[ $entry == /* ]] || entry="$dir/$entry"
done
dir=$(cd -- "$(dirname -- "$entry")" && pwd -P)
exec python3 -B "$dir/research_setup.py" "$@"
