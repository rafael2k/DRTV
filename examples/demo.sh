#!/bin/bash
# File loop only. No SDR device and no network output.
set -euo pipefail
: "${DREAM:?Set DREAM to the absolute Dream executable path}"
: "${DREAM_SRC:?Set DREAM_SRC to the Dream src directory}"
: "${MDIGEN:?Set MDIGEN to the WSCS mdigen executable}"
root=$(cd "$(dirname "$0")/.." && pwd)
source_file=$(realpath "${1:?Usage: demo.sh input.mp4 [start_seconds]}")
scratch=$(mktemp -d "$PWD/drm-video.XXXXXXXX")
cd "$scratch"
echo "Writing demo to $scratch"
export PYTHONDONTWRITEBYTECODE=1
python3 "$root/tools/send.py" "$source_file" "${2:-0}"
cp "$root/examples/wscs/wide.xml" mux.xml
sed 's/<max_frames>119/<max_frames>99/' "$root/examples/wscs/mdigen.conf" >mdigen.conf
ffmpeg -loglevel error -f lavfi -i 'anullsrc=r=48000:cl=mono' -t 10 audio.wav
"$MDIGEN" mdigen.conf >mux.log 2>&1
QT_QPA_PLATFORM=offscreen "$DREAM" -n -t --mode-e --mdiin dump.mdi --iq-out bearer.iq192
g++ -std=c++17 -O2 -I"$DREAM_SRC" "$root/tools/extract.cpp" "$DREAM_SRC"/modee/{Channel,Receiver}.cpp -lfftw3 -o extract
./extract wide
python3 "$root/tools/receive.py" received.pkt 4
for i in 0 1 2 3; do cmp "$i.266" "rx-$i.266"; done
echo "All four coded sequences matched. Play $scratch/receiver.mkv"
