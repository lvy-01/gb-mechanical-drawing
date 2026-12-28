#!/bin/sh
set -eu
base=$(CDPATH= cd -P "$(dirname "$0")" && pwd)
exec python3 -B "$base/install.py" "$@"
