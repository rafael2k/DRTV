# DRTV reference experiments

These packet-mode experiments use the archived Dream receiver at
`archive/drtv-packet-20261230`. For DRTV 001 V0.6.1 see the
[synchronous profile and validation procedure](synchronous.md).

Run these commands from the repository root unless a step specifies a scratch directory. Set `study="$PWD"` at the repository root before using the examples. For the live transmitter, see the [libdrtv guide](libdrtv.md#live-audio-and-video-in-wscs).

The original reference scripts run offline. The reserved application marker FFFF was confined to files and an isolated dummy-load test. It has no production assignment. No radio is needed to replay the included captures. The [Mode E demo](../examples/demo.sh) uses native silence. The [timing experiment](../examples/av.sh) uses the audio track from the supplied video. The [DRM30 demo](../examples/demo30.sh) uses a test tone. The silent previews validate packet timing and picture recovery. Measuring lip sync requires an audio playback clock.

## DRM30 picture quality at 20 kHz

Clause E.7 compares the same 40 seconds in robustness modes A and B. The
[per-interval results](../results/drm30-quality.csv) contain no programme material.
For each mode, divide the sum of `vvc_bytes` by 5,000 for the mean kbit/s.
Calculate luma PSNR as `10 log10(255² / mean(luma_mse))` and the lowest
one-second value using `max(worst_second_mse)` in the denominator. The mean
of `ssim_y` is the overall luma SSIM because each row represents 20 pictures.

To repeat the measurement with local material, prepare a 40 s reference at
320×180, 10 fps, square samples, 8-bit 4:2:0 and 48 kHz mono PCM. Use a
fresh directory for each mode and the same reference file. With Dream
`ff7e96cb`, use a real IF at 7 kHz and 48 ksample/s, occupancy 5, short
interleaving, 64-QAM MSC protection level 1 and 4-QAM SDC. Set the
robustness mode in Dream.ini before each run. These commands produce and
receive a file locally. Allow the demodulator to finish processing before
stopping it if it waits for further input at EOF.

```sh
dream -n -t --video "$reference" --video-size 320x180 --video-dar 16:9 \
  --video-fps 10 --video-qp 36 --video-buffer 4 -O - > signal.pcm
dream -n -I - -O - -c 0 -E 7000 -S 1200 --rsirecordprofile M \
  --rsirecordtype raw < signal.pcm > decoded.pcm
```

With NumPy, FFmpeg and vvdecapp installed, pass the two raw profile M
recordings in A, B order. The script checks the allocation, continuity,
CRC and presentation times before decoding. It expects epoch 5 at the
start of the programme and a complete 400-picture run at 10 fps. A more
demanding source can trigger a cadence change or a dropped sequence.

```sh
python3 "$study/tools/drm30_quality.py" "$reference" a/*.rsM b/*.rsM measured.csv
```

## Progressive SD measurements

Use a Release static build of libdrtv 0.2.0 and run from the DRTV root.
The script generates moving FFmpeg test patterns and measures complete
two-second encodes at QP 38 and 46. Run it in an empty scratch directory.

```bash
study="$PWD"
mkdir -p build/sd
(cd build/sd && bash "$study/tools/sd.sh" "$study/build")
```

Compare `build/sd/sd.csv` with [the archived observations](../results/sd.csv).
The archived results and test vectors use commit `aeff7ae`, before the
[full-rate SD tuning](libdrtv.md#full-rate-sd). Use that revision to
reproduce the original bitstreams. Timing is host dependent. Each row measures initialization, coding and
drain using a large counting allocation. The second stage submits the
complete sequence to the standard 180-slot Mode E multiplexer. Rejected
sequences leave empty packet files. The two QP 46 outputs for 576p25 and
480p30 are [the SD test vectors](../vectors/) for Dream's `video_sd` test.
The native viewer checks SAR from H.266 VUI. The Python preview uses the
sample raster and does not apply anamorphic display correction.

### Buffering trials

Run `python3 tests/drtv-live.py "$DREAM" --sd` from the WSCS tree for the
capture interruption in clause C.6. For the separate encoder interruption
trial, the temporary test build slept for three seconds immediately before
the first call to `compress` in `Encoder::encode`, after starting its timer.
The capture process ran continuously. The test recorded WSCS counters at
two-second intervals and checked the four transmitted sequence starts
and decoded PCM onset. The pause is absent from the distributed library.

## DRM30 at 20 kHz

See annexes C and E for the multiplexes and RF spectrum and clause B.4 for the relation to the proposed Ginga application clock. These profiles use H.266 and 336×188 at 10 fps in DRM robustness modes A and B. The application payload and 90 kHz clock are shared with DRM+. The DRM30 receiver derives timestamps using the 400 ms multiplex frame and accepts the first intact four-second cycle. It expects two 20-picture sequences and the exact lab SDC template.

Replay the synthetic Mode A Airspy capture or the Mode B file test from the repository root. Each playback run uses a separate directory. No source footage or encoder is needed. The test vectors start at the output of the Dream demodulator.

```bash
study="$PWD"
python3 tools/check30.py
mkdir -p playback-a playback-b
(cd playback-a && python3 "$study/tools/drm30.py" a "$study/vectors/airspy-a.rsM" && python3 "$study/tools/receive.py" received.pkt 2 a)
(cd playback-b && python3 "$study/tools/drm30.py" b "$study/vectors/file-b.rsM" && python3 "$study/tools/receive.py" received.pkt 2 b)
mpv playback-a/receiver.mkv playback-b/receiver.mkv
```

For the full file loop set DREAM and MDIGEN as described below. The DRM30 path uses the Dream CLI directly, including raw RSCI profile M output. It does not need the C++ extractor or DREAM_SRC. Use GNU timeout. Each invocation gets its own directory. A TX or RX process that continues after input ends is stopped by the script. Only verified packet and access unit matches count as success.

```bash
bash "$study/examples/demo30.sh" /absolute/path/to/video.mp4 0 a
bash "$study/examples/demo30.sh" /absolute/path/to/video.mp4 0 b
```

The measured RF test used a synthetic input from the FFmpeg command below, a 16-second TX limit and a 20-second Airspy capture. The receiver recording may have a partial last AF packet, which is ignored. The raw MDI checks require AF CRCs, mode, occupancy, service signalling and contiguous logical frame counters. A new complete two-sequence cycle is required after a damaged cycle. This is a fixed demonstration, without automatic scan or general-purpose broadcast service selection.

For offline analysis of an existing 192 ksample/s little-endian complex float Airspy recording, run `python3 "$study/tools/airspy_if.py" capture.cf32 --spectrum-start 8` with SciPy and NumPy in a scratch directory. The capture must be centred on the occupied band. The script creates the real stereo 48 ksample/s IF file and the relative spectrum CSV used in clause E.3. The steady part of this capture spans seconds 8 to 16. The script applies a Hann window to 19,200 samples at a time with 50% overlap and averages the two-sided Welch power estimates in 100 Hz bands. The CSV preserves the full ±18 kHz analysis span, including narrow components outside the ±11 kHz view of the channel and its edges. The raw wideband capture stays local. The archive contains only the demodulated synthetic multiplex, expected video bytes and measurements.

## Replay the included Mode E receiver capture

Use Linux with Python 3 and NumPy, FFmpeg and ffprobe with VVC parsing, libx264 and drawtext, VVdeC and optionally mpv. Run from this directory. Keep assertions enabled. Use separate scratch directories because the tools reuse output names.

```bash
study="$PWD"
mkdir -p playback
cd playback
python3 "$study/tools/receive.py" "$study/vectors/formats.pkt" 12
mpv receiver.mkv
```

This decodes 12 two-second synthetic sequences from the actual recovered stream 1. The input begins with idle packets. Only packet ID 0 is consumed. The player infers cadence from the transmitted offset and logical frame, checks every PTS against that cadence, removes the initial lead and retains the time between pictures. It centres the decoded sample arrays on a 960×640 labelled canvas. It expects clean two-second VVC sequences with D at each boundary and a ten-slot allocation. Loss concealment, general format negotiation, anamorphic scaling and a live audio clock are outside this demo.

## Run the offline Mode E chain

Use absolute paths to Dream 2.4.0pre22 (dcbcce75) and WSCS mdigen (12e98389 with PacketFile and FDK support). The test machine's WSCS checkout also contained unrelated MOT edits. Supply g++, FFTW3 development headers, VVenC 1.15.0-dev, VVdeC 3.2.0-dev and the playback dependencies. The source must have at least four seconds of 16:9 video at the selected offset. Use trusted local files. The script makes a new work directory under the current directory and prints its path.

```bash
export DREAM=/absolute/path/to/dream-executable
export DREAM_SRC=/absolute/path/to/dream/src
export MDIGEN=/absolute/path/to/wscs/mdigen/mdigen
bash "$study/examples/demo.sh" /absolute/path/to/video.mp4 0
```

For a fully synthetic input, first run the following command and use "$PWD/hd.mp4" with offset 0. Exact slot counts vary with source content and codec build.

```bash
ffmpeg -f lavfi -i testsrc2=size=1920x1080:rate=30:duration=5 -c:v libx264 -preset ultrafast hd.mp4
```

The sender extracts the same four seconds twice, scales with Lanczos, sets square pixels and encodes at 15 fps. Each new pair of sequences starts at QP 37 and retries a two-second segment in steps of two up to 51 until it fits 180 slots. A failure is an admission rejection. The second segment keeps the first accepted QP as its starting value.

| Stage | Source | Inspect |
|---|---|---|
| Encode and packetize | send.py, transport.py | 0.266 through 3.266 and video.pkt |
| Create MDI | wide.xml, mdigen.conf, demo.sh | mux.log and dump.mdi |
| Modulate | Dream CLI in demo.sh | bearer.iq192 |
| Demodulate and parse SDC | extract.cpp linked with Dream | received.pkt |
| Reassemble and display | receive.py | rx-0.266 through rx-3.266 and receiver.mkv |

Receiver input contains no source video or encoder metadata. Only after independent decoding does demo.sh compare each recovered bitstream with its source. Use mpv on receiver.mkv. The presentation file uses lossless H.264 after conversion to 8-bit and annotation. VVC is the payload in the DRM packets.

## Check the smaller paired vectors and the loss model

```bash
mkdir -p "$study/check"
cd "$study/check"
cp "$study"/vectors/*.266 "$study"/vectors/av2160.ivf .
python3 "$study/tools/transport.py" "$study/vectors/received.pkt"
cmp video.pkt "$study/vectors/video.pkt"
python3 "$study/tools/metrics.py" < "$study/results/codecs.jsonl"
python3 "$study/tools/cadence.py" "$study/vectors/formats.pkt"
```

The paired-vector check uses known reference bytes for alignment and deliberately damages one packet to exercise the CRC. It also restores IVF headers for avmdec. The separate receive.py path needs no reference. The cadence check overwrites video.pkt with a 16-QAM vector after the 4-QAM check.

To rebuild the 4-QAM signal, rerun transport.py, copy mux.xml and mdigen.conf from `$study/examples/wscs/` here, generate 12 s of 48 kHz mono PCM using FFmpeg's sine source at 870 Hz, then use the mdigen, Dream and g++ lines in demo.sh. Run ./extract without the wide argument. To inspect the normal Dream audio decode run the following command.

```bash
QT_QPA_PLATFORM=offscreen "$DREAM" -n --mode-e -f bearer.iq192 -w rx.wav
```

## Repeat the codec and delay probes

The included results record one run per setting. Timing depends on CPU load. AVM revision 966a7d7 used the Release examples avmenc and avmdec with TensorFlow Lite, ML partition splitting and DIP extended pruning disabled. SVT-AV2 v0.1 revision 3864e44 used the static Release build. Put their binaries on PATH. The VVC-only tests work independently. Run the following in a fresh directory.

```bash
python3 "$study/tools/bench.py" vvc 36
python3 "$study/tools/bench.py" av2 160
python3 "$study/tools/bench.py" svt 162
python3 "$study/tools/matrix.py" vvc 336 188 15 1 38
python3 "$study/tools/matrix.py" minimal 336 188 15 1 38
python3 "$study/tools/matrix.py" wide 720 576 15 1 41
g++ -std=c++17 -O2 "$study/tools/delay.cpp" -lvvenc -o delay
./delay 15 4 336-188-15.yuv
./delay 15 0 336-188-15.yuv 4 8 minimal
g++ -std=c++17 -O2 "$study/tools/aspect.cpp" -lvvdec -o aspect
./aspect wide-720-576-15-41.266
```

matrix.py takes encoder, width, height, cadence numerator, denominator and control. The no-argument historical sweep includes 15000/1001. The proposed choices are 10/1, 25/2 and 15/1. To repeat all recorded settings run the following command from a scratch directory with study set as above.

```bash
python3 - "$study" <<'PY'
import json, pathlib, subprocess, sys
d=pathlib.Path(sys.argv[1])
for line in (d/'results/formats.jsonl').read_text().splitlines():
    r=json.loads(line)
    subprocess.run([sys.executable,d/'tools/matrix.py',r['codec'],str(r['width']),str(r['height']),
                    *r['fps'].split('/'),str(r['q'])],check=True)
PY
```

## Synchronized beep and picture test

[Download the lossless reference](../vectors/sync.mkv) or run `python3 "$study/tools/sync.py"` in a scratch directory with FFmpeg, Pillow, NumPy and DejaVu Sans Bold installed. The four-second source contains a 1 kHz beep and a bright centre panel lasting exactly one frame each second. At 15 frames/s and 48 kHz, the events start at frames 7, 22, 37 and 52, corresponding to samples 22400, 70400, 118400 and 166400. The sweep reaches zero at each transition.

Use WSCS with the [PacketFile startup correction](https://github.com/Drm-tools/wscs/commit/c601ac0823d1754444833d9e4c616cf975c66240) for synchronized audio and video. With the environment described below, start in this repository.

```sh
study="$PWD"
work=$(mktemp -d)
cd "$work"
bash "$study/examples/av.sh" "$study/vectors/sync.mkv" 0 3004
"$DREAM" --mode-e -f "$work"/drtv-av.*/bearer.iq192 -O default
```

Open **Multimedia** with **Alt+U**. The first beep should coincide with the start of the bright panel. Compare the direct reference and decoded service with the same playback hardware. The test uses no SDR output.

`checkmux.py` compares the dedicated Mode E video component of each MDI logical frame against the source carousel, beginning at frame zero. The test stops on leading empty packets or missing data. Clause E.6 documents the virtual output test. The [control](../results/sync-control.csv) and [corrected](../results/sync-corrected.csv) records give signed picture delay in milliseconds. A positive value means the sound occurred first. Physical timing requires a separate display and audio measurement.

## Audio and video timing

The [Dream receiver](https://github.com/Drm-tools/dream/tree/drm-video-rx) uses ALSA playback timing for paired AAC audio and video. Clause E.5 distinguishes PCM displacement from the physical timing of the screen and loudspeaker.

To repeat the experiment, set `DREAM` and `MDIGEN` to absolute executable paths and put FFmpeg and vvencapp on PATH. Use a Dream build with Mode E, a WSCS build with PacketFile and FDK, and Python with NumPy and SciPy. Start in this repository. Supply a four-second excerpt with speech and substitute its start time in seconds. Each invocation prints a separate working directory.

```sh
study="$PWD"
work=$(mktemp -d)
cd "$work"
bash "$study/examples/av.sh" /absolute/path/to/input.mp4 499 0
bash "$study/examples/av.sh" /absolute/path/to/input.mp4 499 3004
for run in "$work"/drtv-av.*; do
    python3 "$study/tools/alignment.py" "$run"
done
```

The third argument advances the audio by the specified number of 48 kHz samples. The second run uses the FDK `nDelayCore` value measured for DRM SBR (AOT 144), 48 kHz mono input and 22,600 bit/s. Check this value for the encoder configuration before use. The advance applies only to the initial silence in this file experiment. The [logged results](../results/alignment.log) compare the first decoded channel with the original samples in three windows. The raw recordings remain local.

## Reproducing the analysis and document

Run `python3 tools/analysis.py` from the repository to recompute the capacity, slot and loss calculations from archived data. Run `python3 "$study/tools/interval.py" > /tmp/interval.jsonl` with FFmpeg, vvencapp and vvdecapp on PATH to repeat the paired 12-second study in Annex D.

From `docs/`, build [the specification](report.tex) with three passes of `pdflatex -halt-on-error report.tex`. The document uses TeX Gyre Termes, TeX Gyre Heros, zi4, TikZ, titlesec, enumitem and the packages listed in the preamble. The archive excludes third-party executables and the local interview recordings.

Build the [presentation](presentation.tex) in the same directory with two passes of `pdflatex -halt-on-error presentation.tex`.

## VVC snapshots

The historical measurements in the PDF name the tool versions used for those runs. For the Hermes Debian packages, see the [build guide](libdrtv.md#build-and-install). To reproduce specific upstream revisions, [build-vvc.sh](../scripts/build-vvc.sh) pins the [VVenC](https://github.com/fraunhoferhhi/vvenc/commit/529cef5f31baf6cf3cdd602c701e6314548164e7) and [VVdeC](https://github.com/fraunhoferhhi/vvdec/commit/87e001ab2f0620798143982fb32032834e5c8cd4) upstream heads checked on 29 December 2026. Run it with Bash on Linux and put the printed bin directory first on PATH. Pass the same prefix as CMAKE_PREFIX_PATH when configuring a fresh Dream build with ENABLE_VVC_VIDEO=ON. CMake caches previously selected libraries. Check the actual paths with ldd before comparing builds.
