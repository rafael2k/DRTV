#!/bin/bash
# DRTV Mode E two-raster file experiment. The same 4 s excerpt is encoded twice.
# Usage: bash av.sh input.mp4 start_seconds encoder_core_delay_in_samples
set -euo pipefail
: "${MDIGEN:?Set MDIGEN to a WSCS mdigen executable}"
: "${DREAM:?Set DREAM to a Dream executable with Mode E support}"
root=$(cd "$(dirname "$0")/.." && pwd)
source_file=$(realpath "${1:?Input video with an audio track required}")
start=${2:?Start time in seconds}
delay=${3:?Supply the measured encoder core delay at 48000 Hz}
[[ $delay =~ ^[0-9]+$ ]] && (( 10#$delay < 96000 )) || exit 2
lead=$((96000-10#$delay))
scratch=$(mktemp -d "$PWD/drtv-av.XXXXXXXX")
cd "$scratch"
echo "Working directory $scratch"
export PYTHONDONTWRITEBYTECODE=1
python3 "$root/tools/send.py" "$source_file" "$start" e
cp "$root/examples/wscs/wide.xml" mux.xml
sed 's/>119</>159</' "$root/examples/wscs/mdigen.conf" >mdigen.conf
ffmpeg -loglevel error -ss "$start" -i "$source_file" -map 0:a:0 -vn -ac 1 -ar 48000 \
    -af 'aresample=48000,atrim=end_sample=192000,asetpts=N/SR/TB' part.wav
python3 - "$lead" <<'PY'
import wave, sys
with wave.open('part.wav') as f:
    if (f.getframerate(),f.getsampwidth(),f.getnchannels(),f.getnframes())!=(48000,2,1,192000):
        raise SystemExit('Four seconds of programme audio are required')
    source=f.readframes(192000)
with wave.open('audio.wav','wb') as out:
    out.setparams((1,2,48000,0,'NONE',''))
    out.writeframes(bytes(2*int(sys.argv[1]))+source*4)
PY
"$MDIGEN" mdigen.conf >mux.log 2>&1
grep 'PacketFile: loaded video.pkt' mux.log
python3 "$root/tools/checkmux.py" "$scratch"
QT_QPA_PLATFORM=offscreen "$DREAM" -n -t --mode-e --mdiin dump.mdi --iq-out bearer.iq192
QT_QPA_PLATFORM=offscreen "$DREAM" -n --mode-e -f "$scratch/bearer.iq192" -O - >decoded.pcm
echo "Recording $scratch/bearer.iq192"
