#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Generate the four local DRM30 receiver recordings for DRTV 001 Annex H.
set -euo pipefail
if [ "$#" != 3 ]; then
    echo "Usage: $0 DREAM_EXECUTABLE REFERENCE_NUT NEW_CAPTURE_DIRECTORY" >&2
    exit 2
fi
d=$(realpath -e "$1")
source=$(realpath -e "$2")
export QT_QPA_PLATFORM=offscreen JACK_NO_START_SERVER=1 OPENBLAS_NUM_THREADS=1
mkdir "$3"
cd "$3"
for dir in A20 B20 B10 B10q44; do
    mkdir "$dir"
    (
        cd "$dir"
        s=5
        qp=36
        if [[ $dir == B10* ]]; then s=3; fi
        if [[ $dir == B10q44 ]]; then qp=44; fi
        cat >Dream.ini <<INI
[Transmitter]
iffreq=7000
ifformat=OF_REAL_VAL
sampleratesig=48000
robustness=RM_ROBUSTNESS_MODE_${dir:0:1}
spectocc=SO_$s
protlevel=1
msc=CS_3_SM
sdc=CS_2_SM
interleaver=SI_SHORT
[Transmitter Service 1]
label=DRTV $dir
[Receiver]
datafilesdirectory=.
INI
        timeout 120 "$d" -n -t --video "$source" \
            --video-size 320x180 --video-dar 16:9 --video-fps 10 --video-codec hevc --video-qp "$qp" --video-buffer 0 -O - > signal.pcm 2>tx.log
        # The receiver can remain active at EOF. The analyser checks the complete timeline.
        timeout 30 "$d" -n -I - -O - -c 0 -E 7000 -S 1200 \
            --rsirecordprofile M --rsirecordtype raw <signal.pcm >rx.pcm 2>rx.log || test $? = 124
        ls -l *.rsM
    )
done
