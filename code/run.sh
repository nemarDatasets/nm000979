#!/bin/bash
# Run one of the scripts of this folder in the pod: run.sh <script.py> [args...]
# Python runs isolated (-I) so nothing from the data folders can be imported;
# extra packages (edfio, bids-validator-deno, openpyxl) live in $DATA/pydeps.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
export NEMAR_SIX_DATA=/voyager/ceph/groups/sdp190/bpinto/bd-dev/wt/nemar-six-data
exec python -I -c '
import runpy, sys
sys.path.insert(0, sys.argv[2])  # this folder
sys.path.append(sys.argv[1])  # pydeps, after the env so its numpy copy is never used
script = sys.argv[3]
sys.argv = [script, *sys.argv[4:]]
runpy.run_path(script, run_name="__main__")
' "$NEMAR_SIX_DATA/pydeps" "$HERE" "$HERE/$1" "${@:2}"
