#!/usr/bin/env bash
set -euo pipefail
script="$(/usr/bin/readlink -f "${BASH_SOURCE[0]}")"
root="$(/usr/bin/dirname "$script")"
exec "$root/cosmikase" install "$@"
