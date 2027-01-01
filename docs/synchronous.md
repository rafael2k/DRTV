# Radio-compatible synchronous video profile

## Service signalling

The FAC shall identify an audio service. SDC type 0 shall describe two
streams with equal error protection. Type 9 shall describe native DRM
audio on stream 0. Type 5 shall associate stream 1 with the same Short ID.
Its packet mode indicator, reserved bits, enhancement flag and application
domain shall be zero. For agreed tests, use the tentative identifier
`52 54` (ASCII `RT`) for both codecs. For Short ID 0, stream ID 1 and
version 0 the complete type 5 entity is `06 51 00 52 54`. ETSI TS 101 968
V1.4.1, clause 4.3.2.1 and table 3, place this value in the reserved
range for openly specified applications. No assignment has been granted.
Earlier synchronous recordings use `FF FF` in the proprietary range.
Receivers may accept this value for replay in the same stream mode and
domain. The two streams shall have
distinct stream IDs. Audio decoding shall be independent of video reception.

See [ETSI ES 201 980 §6.4.3.6 and Annex M](https://www.etsi.org/deliver/etsi_es/201900_201999/201980/04.03.01_60/es_201980v040301p.pdf)
and [ETSI TS 101 968 §5.1.1](https://www.etsi.org/deliver/etsi_ts/101900_101999/101968/01.04.01_60/ts_101968v010401p.pdf).

## Optional sign language indication

Clause 4.4 of [DRTV 001](report.pdf#page=5) defines both forms of the descriptor.

The indication identifies a video component containing sign language,
including a programme presented in sign language or an interpretation
of the associated audio. It applies to the picture as a whole, including
an interpreter shown in a window. The audio service language is independent.

For unlabelled video the application data shall consist of the two identifier
octets alone. Absence of the indication leaves the content unspecified.
To signal sign language, the sender shall append four octets to the identifier
in the same type 5 entity, as permitted by ETSI TS 101 968, clause 4.3.2.1.

| Application data offset (octets) | Size (octets) | Value |
|---|---:|---|
| 0 | 2 | DRTV identifier, most significant octet first |
| 2 | 1 | Content role `01` for sign language |
| 3 | 3 | ISO 639-3 identifier of the sign language in lowercase ASCII |

The length field is 7. The sender shall use a code for the language
shown in the picture. For Brazilian Sign Language
([Libras, `bzs`](https://glottolog.org/resource/languoid/id/braz1236)),
the complete entity for Short ID 0, stream ID 1 and version 0 is
`0E 51 00 52 54 01 62 7A 73`. The additional four octets occupy SDC
capacity only. The video field, codec, timing and MSC allocation are unchanged.

A receiver shall accept both forms and may display the language upon
acquisition of the SDC. It shall clear any previous indication on descriptor
replacement. It shall ignore a descriptor with an unsupported length, a role
other than `01` or a malformed language code. Audio reception shall continue
independently. The legacy replay identifier `FF FF` has no extended form.

In a build of Dream with this extension, enter `bzs` under **Sign language** or specify
`--video-sign-language bzs`. In a corresponding build of WSCS, set
`<application_data>525401627A73</application_data>` for the video component.
Earlier Dream builds require the five-octet entity for video reception.

## Video stream

The stream field occupies a fixed number B of octets per logical frame.
Each two-second transmission interval comprises five logical frames in
modes A and B or twenty in mode E. The first active field starts at the
beginning of the interval. Each active field shall contain the following
header in network byte order, immediately followed by up to B − 16 octets
of the interval payload. A field without data shall contain only zeroes.

| Offset | Octets | Meaning |
|---:|---:|---|
| 0 | 1 | `2B` or `6B` for HEVC, `23` or `63` for VVC |
| 1 | 1 | Transmission interval index plus one modulo 256 |
| 2 | 2 | Nominal picture count C, one of 16, 20, 25, 30, 50, 60 |
| 4 | 4 | 180000 ticks for `2B` and `23`, or sample lag D for `6B` and `63` |
| 8 | 2 | Total interval payload length S, including the directory |
| 10 | 2 | Offset of this fragment in the payload, starting at zero |
| 12 | 4 | CRC-32/ISO-HDLC over exactly S payload octets |

Before collecting the payload, check that C is a supported picture count
and that `2C < S <= min(65535, N * (B - 16))`. The two-second interval
contains N = 5 fields in modes A and B and N = 20 in mode E. Transmitter
guards are optional and unsignalled. For example, 5,229 octets require
three fields at B = 2,092 and four at B = 1,488. At B = 637 they require
nine fields, exceeding the five available in mode B.

The fragment offset increases by B − 16 in consecutive active fields.
The final fragment shall be followed by zeroes to the field boundary.
The interval payload starts with C unsigned 16-bit big-endian picture
lengths, followed by the corresponding access units in display order.
Their total length shall equal S − 2C. The first unit is independently
decodable. Only HEVC permits a suffix of zero lengths, extending the last
coded picture to the end of the interval. Picture i has presentation offset
180000 + i × 180000/C ticks from the first logical frame, starting at i = 0.

A receiver shall discard incomplete or inconsistent intervals, including
those failing the length, padding, directory or CRC checks. It shall be
able to restart at a subsequent offset-zero field without interrupting
the associated audio.

## Sample reference for 48 kHz xHE-AAC

With formats `6B` and `63`, the first field starts an audio superframe.
The timing field gives the lag in samples per channel from the nominal
end of this superframe to the end of the last AU closed by its directory.
The inclusive range is 0 to 96000. The value repeats across the interval.
The video presentation delay remains 180000 ticks. These formats require
a video receiver supporting V0.7.0 or later. Earlier audio receivers use
the unchanged stream 0.

A transmitter counting AU starts from initialisation counts a deferred
border when its directory is sent. For K starts and fixed AU duration U in samples,
K − 1 AUs have closed and their end is (K − 1) × U samples. A receiver
subtracts D from the local nominal end, advances by actual decoded
samples in subsequent superframes and accounts for decoder and output
buffering. After loss it waits for a new reference. See the [two test
vectors](../tools/interop/README.md) for measured values.

## Implemented allocations

Dream reserves the last two fields of each Mode E interval as a scheduling
margin. Modes A and B use all five fields. Capacities include the directory
and exclude the repeated header. These examples use level 1 protection,
64-QAM for DRM30 and 16-QAM for DRM+.

| Mode | MSC bytes/frame | Audio bytes/frame | B | Bytes per two seconds |
|---|---:|---:|---:|---:|
| A, 20 kHz | 2749 | 657 | 2092 | 10380 |
| B, 20 kHz | 2145 | 657 | 1488 | 7360 |
| B, 10 kHz | 1048 | 411 | 637 | 3105 |
| E, 100 kHz | 1530 | 131 | 1399 | 24894 |
| E, 100 kHz, xHE-AAC | 1530 | 140 | 1390 | 24732 |

## Local verification

Dream encoded a four-second 160 × 120, 8 fps HEVC test pattern with a
997 Hz audio tone. The Mode E test used 16-QAM and protection level 1.
The Debian amd64 Dream 2.4.0pre23 receiver and the synchronous receiver
decoded identical PCM byte streams from each I/Q recording. Both reported
zero audio errors. The new receiver also recovered two 16-picture intervals.

| Mode E codec | PCM rate | Decoded PCM bytes per receiver |
|---|---:|---:|
| AAC-LC | 24 kHz | 1,036,800 |
| xHE-AAC | 48 kHz | 2,015,232 |

For DRM30, the same source was modulated at 7 kHz IF and sampled at
48 kHz in modes A and B at 20 kHz with HE-AAC. In each mode the two
receivers produced identical PCM. The receiver's RSCI profile M output
contained two complete video intervals with correct CRCs. Independent
HEVC decoding yielded 32 pictures per mode. FDK reported AAC CRC errors
during acquisition in logical frames 9 and 10. For each mode, all 270
audio units in logical frames 11 through 37 passed before the file ended.
These tests used local files and no RF channel.

## Reproducing Annex H

[DRTV 001 V1.0.0](report.pdf) specifies the byte layout in clause 5,
the admission limit in clause 6 and the timing model in clause 7.
The test records a local 7 kHz IF waveform at 48 ksample/s and feeds
it to Dream in receiver mode. No SDR or audio device is required.
The four capture directories contain a 40 s programme plus startup
and drain time. They use 64-QAM MSC, level 1, short interleaving and
16-QAM SDC.

| Directory | Mode | Width | Initial QP | Pictures decoded | Mean HEVC rate | Luma PSNR |
|---|---|---|---:|---:|---:|---:|
| A20 | A | 20 kHz | 36 | 400 | 28.09 kbit/s | 35.11 dB |
| B20 | B | 20 kHz | 36 | 400 | 22.97 kbit/s | 33.95 dB |
| B10 | B | 10 kHz | 36 | 379 | 9.49 kbit/s | Incomplete |
| B10q44 | B | 10 kHz | 44 | 400 | 9.84 kbit/s | 28.22 dB |

Use Dream `08821111` with libdrtv `1b3acce`, x265 and FDK AAC.
The input is a NUT file with 400 frames of raw 320 × 180 YUV420P at
10 fps and a 997 Hz mono 48 kHz PCM tone. The private interview is
excluded. The SHA-256 of the raw video track is
`7ab8536217010dcb4c075940266e7b6f8929b7e2935aec1b63cd595a21d6c73b`.
The capture script accepts other material with the same format.
The analyser checks this specific test sequence including the missing
first interval at QP 36 in B10. Different material may require different
startup expectations in `CASES`. Python 3, NumPy, FFmpeg, a C++17
compiler, zlib headers and GNU coreutils are required.

From the DRTV repository root, set `DREAM` to the Dream executable,
`DREAM_SRC` to its source tree and `REFERENCE` to the input file.
Use a new captures directory and a new CSV filename.

```sh
tools/synchronous_capture.sh "$DREAM" "$REFERENCE" captures
c++ -std=c++17 -I"$DREAM_SRC/src" tools/erase_field.cpp \
  "$DREAM_SRC/src/datadecoding/VideoStream.cpp" -lz -o erase_field
python3 tools/synchronous_quality.py "$REFERENCE" captures measured.csv \
  --erasure ./erase_field
cmp measured.csv results/synchronous-quality.csv
```

The [recorded results](../results/synchronous-quality.csv) contain one
row per two seconds. Divide the sum of HEVC bytes by 5,000 to obtain the
mean kbit/s over 40 seconds. For complete runs compute luma PSNR as
`10 log10(255² / mean(luma_mse))`. The held position repeats the preceding
picture. A missing interval has no MSE. The erasure test removes one of
the 100 recovered video fields in each trial and checks the access units
released by Dream. It preserves frame numbers and repeats the first
sequence after the last interval. It tests reassembly with an intact
time base. It does not simulate fading, loss of synchronisation or loss
of the audio stream.

## Checking the receiver limit

Dream [b51a61a3](https://github.com/Drm-tools/dream/commit/b51a61a3)
adds mode-specific checks in the `video_transport` test. With a field
of 968 octets, the payload limits are 4,760 octets in modes A and B
and 19,040 octets in mode E. The test rejects the first fragment of a
sequence exceeding either limit by one octet, then accepts a sequence
at the exact limit. The limit includes the directory. These tests use
synthetic transport data and do not require a video decoder to interpret
the synthetic access units.

## Comparing the two budgets

Clause H.7 holds the encoder, initial QP, source, frame rate, audio
allocation and scheduling margin fixed within each pair. The packet
case is an encoder and multiplexer test. It needs no packet receiver.
The synchronous case must reproduce the HEVC bytes from the corresponding
captured waveform. The probe rejects runs affected by the controller's CPU
time thresholds. With the development packages for the codecs installed,
run the following from the same directory as the previous commands.

```sh
c++ -O2 -std=c++17 -Iinclude -DDRTV_HEVC tools/compare_budget.cpp \
  src/transport.cpp src/encoder.cpp src/hevc.cpp \
  $(pkg-config --libs libvvenc libavcodec libavutil) -lz -pthread -o compare_budget
python3 tools/compare_budget.py ./compare_budget "$REFERENCE" captures paired.csv
cmp paired.csv results/paired-budget.csv
```

The [paired measurements](../results/paired-budget.csv) cover the three
runs with a complete reference timeline. Each row represents two seconds.
Each controller starts fresh and updates the next interval's QP from the
actual use of its own budget. In 18 of 60 paired intervals the synchronous
run used a QP one step lower. In the rest the luma errors were equal.

## RF and timing records

Each row in [the RF record](../results/synchronous-rf.csv) describes one
reassembled sequence from clause H.8. The MDI frame index starts at zero.
The octet count and SHA-256 digest cover the concatenated video AUs in
directory order, excluding the directory, field headers and zero fill.
Within each run, multiply the mean octet count by 0.004 to obtain kbit/s.
The original RF captures remain local.

The four 145.300 MHz bench trials predate the optional sample reference.
The two [MDI tests](../tools/interop/README.md) in clause H.9 exercise that
reference separately. With an anchor superframe of Q samples per channel,
the first picture is due 96000 − Q + D samples after the last closed AU.
The mode B example gives 96000 − 19200 + 14592 = 91392 samples.
