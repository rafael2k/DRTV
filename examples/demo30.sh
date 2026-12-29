#!/bin/bash
# DRM30 file-only loop. Every invocation gets a new directory and local Dream.ini.
set -euo pipefail
: "${DREAM:?Set DREAM to the absolute Dream executable path}"
: "${MDIGEN:?Set MDIGEN to the WSCS mdigen executable}"
root=$(cd "$(dirname "$0")/.." && pwd)
source_file=$(realpath "${1:?Usage: demo30.sh input.mp4 [start_seconds] [a|b]}")
mode=${3:-a}
case "$mode" in a|b) ;; *) echo 'Choose mode a or b' >&2; exit 2;; esac
scratch=$(mktemp -d "$PWD/drm30-$mode.XXXXXXXX")
cd "$scratch"
echo "Writing demo to $scratch"
export PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen JACK_NO_START_SERVER=1
python3 "$root/tools/send.py" "$source_file" "${2:-0}" "$mode"
cp "$root/examples/wscs/drm30-$mode.xml" mux.xml
sed 's/<max_frames>119/<max_frames>47/' "$root/examples/wscs/mdigen.conf" >mdigen.conf
ffmpeg -loglevel error -f lavfi -i 'sine=frequency=870:sample_rate=48000:duration=20' -c:a pcm_s16le audio.wav
"$MDIGEN" mdigen.conf >mux.log 2>&1
cat >Dream.ini <<'INI'
[Transmitter]
iffreq=7000
ifformat=OF_REAL_VAL
sampleratesig=48000
[Receiver]
datafilesdirectory=.
INI
# This Dream build continues running after the final MDI frame or PCM input.
# Bound both invocations, then verify the payload independently of the exit status.
timeout -k 2 19 "$DREAM" -n -t --mdiin dump.mdi -O - > signal.pcm 2>tx.log || test $? = 124
test -s signal.pcm
timeout -k 2 10 "$DREAM" -n -I - -O - -c 0 -E 7000 -S 1200 \
    --rsirecordprofile M --rsirecordtype raw <signal.pcm >rx.pcm 2>rx.log || test $? = 124
python3 "$root/tools/drm30.py" "$mode" ./*.rsM
python3 "$root/tools/receive.py" received.pkt 2 "$mode"
cmp video.pkt received.pkt
for i in 0 1; do cmp "$i.266" "rx-$i.266"; done
echo "Both coded sequences matched. Play $scratch/receiver.mkv"
