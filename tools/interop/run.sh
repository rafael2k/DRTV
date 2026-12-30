#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Read the supplied Mode E vector. Optionally replace str0 with recovered
# 1530-byte MSC frames, aligned to the first half of a superframe.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
d=$(realpath "${1:?pass the drmplus source directory and FDK prefix}")
p=$(realpath "${2:?pass the FDK prefix}")
a="$d/decoders/drm-decoder"
b="$a/msc-processor/audio-handling"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python3 -B "$here/../check_xhe.py" --audio "${@:3}" >"$work/input"
cd "$work"
cp "$here"/{audio.cpp,drm-decoder.h} .
cp "$b/xheaac-processor.cpp" .
if [[ ${ORIGINAL:-0} != 1 ]]; then
    patch -s xheaac-processor.cpp <"$here/zero-border.patch"
fi
for h in drm-decoder.h "$b"/{xheaac-processor,decoder-base,fdk-aac}.h; do
    /usr/lib/qt5/bin/moc -D__WITH_FDK_AAC__ "$h" -o "moc_$(basename "$h").cpp"
done
g++ -std=gnu++17 -O1 -fPIC -D__WITH_FDK_AAC__ -I. -I"$b" -I"$a" -I"$a/utilities" \
    -I"$d/various" -I"$d" -I"$p/include/fdk-aac" audio.cpp moc_*.cpp xheaac-processor.cpp \
    "$b"/{decoder-base,fdk-aac}.cpp "$a/utilities/checkcrc.cpp" "$d/various/rate-converter.cpp" \
    "$p/lib/libfdk-aac.a" $(pkg-config --cflags --libs Qt5Core Qt5Widgets samplerate) -o peer
./peer <input
