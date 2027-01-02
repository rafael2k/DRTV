#!/usr/bin/env bash
# Recalculate tables 7 and 8 and figure 3 without changing the report sources.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
args=()
if [[ $# -eq 1 ]]; then
    src="$1/src"
    "${CXX:-c++}" -std=c++17 -O1 -DNO_QT -I"$src" "$here/dream_compare.cpp" \
        "$src/datadecoding/DABMOT.cpp" "$src/util/CRC.cpp" "$src/util/Utilities.cpp" \
        "$src/matlib/MatlibStdToolbox.cpp" "$src/matlib/MatlibSigProToolbox.cpp" \
        -lfftw3 -o "$tmp/dream_compare"
    args=(--dream "$tmp/dream_compare")
elif [[ $# -gt 1 ]]; then
    echo "Usage: $0 [Dream source directory]" >&2
    exit 2
fi
python3 -B "$here/acquisition.py" "$tmp" "${args[@]}"
cmp "$tmp/acquisition.csv" "$here/acquisition.csv"
cmp "$tmp/guide.csv" "$here/guide.csv"
