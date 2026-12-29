#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Run in a scratch directory with a Release static build of libdrtv.
set -euo pipefail
root=$(realpath "$(dirname "$0")/..")
g++ -std=c++17 -O3 -I"$root/include" "$root/tools/sd.cpp" "${1:-$root/build}/libdrtv.a" -lvvenc -lz -pthread -o sd
echo 'width,height,fps,sar,qp,wall_s,vvc_kbps,slots' >sd.csv
for config in 720:576:25:16:15 720:480:30:32:27 720:576:30:64:45 960:576:30:1:1; do
    IFS=: read -r w h fps x y <<<"$config"
    for qp in 38 46; do
        ffmpeg -loglevel error -f lavfi -i "testsrc2=size=${w}x${h}:rate=$fps" \
            -frames:v "$((fps*2))" -pix_fmt yuv420p -f rawvideo - |
            ./sd "$w" "$h" "$((fps*2))" "$qp" "$x" "$y" >"${w}x${h}-$fps-$qp.pkt" 2>>sd.csv
    done
done
cat sd.csv
