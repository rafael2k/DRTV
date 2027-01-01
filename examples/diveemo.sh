#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Exercise the candidate transport on a local waveform. No SDR or audio devices.
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
dream=$(realpath "$(command -v "${DREAM:-dream}")")
# The optional argument is the 40-frame Mode A output of the WSCS live test.
case $# in
    0) source_mdi="$root/vectors/diveemo-lab.mdi"; seconds=18 ;;
    1) source_mdi=$(realpath "$1"); seconds=15 ;;
    *) echo "Usage: $0 [live-test.mdi]" >&2; exit 2 ;;
esac
bytes=$((seconds * 48000 * 4))
work=$(mktemp -d)
echo "Test files in $work"
cd "$work"
export QT_QPA_PLATFORM=offscreen JACK_NO_START_SERVER=1
cat > Dream.ini <<'INI'
[Transmitter]
iffreq=7000
ifformat=OF_REAL_VAL
sampleratesig=48000

[Receiver]
datafilesdirectory=.
INI
cp "$source_mdi" lab.mdi
python3 -B "$root/tools/diveemo.py" demux lab.mdi input.h264 input.aac
# A finite MDI file can leave Dream waiting for the next logical frame.
# Retain idle fields before and after the programme.
timeout -k 2 32 "$dream" -n -t --mdiin lab.mdi -O - 2>tx.log |
    head -c "$bytes" > signal.pcm
test "$(wc -c <signal.pcm)" -eq "$bytes"
timeout -k 2 15 "$dream" -n -I - -O - -c 0 -E 7000 -S 1200 \
    --rsirecordprofile M --rsirecordtype raw <signal.pcm >/dev/null 2>rx.log || test $? = 124
python3 -B "$root/tools/diveemo.py" demux --guarded ./*.rsM received.h264 received.aac
cmp input.h264 received.h264
cmp input.aac received.aac
ffmpeg -v error -xerror -f h264 -r 8 -i received.h264 -i received.aac \
    -map 0:v -map 1:a -f null -
echo 'Decoded both streams and matched all AVC and AAC bytes.'
