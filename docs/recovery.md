# Error detection and recovery in synchronous video transmission

## Scope

The study compares the number of pictures available for presentation after
a loss in a two-second interval. DRTV 001 V1.0.0 checks the CRC of the
complete interval and rejects an incomplete interval. In the 300 Dream
receiver trials of Annex H.4, each of the 252 erasures of an active field
suppressed all 20 pictures. The remaining 48 erasures affected idle fields.

The following alternatives were evaluated offline. They require a separate
profile indication since the interpretation of the CRC and the contents of
idle fields change. The [current specification](synchronous.md), Dream and
WSCS remain unchanged.

## Procedure

Each test uses the original coded pictures, the same video stream allocation
and the same native DRM audio allocation. A field is the part of one logical
frame assigned to video. The receiver knows the logical frame position in
the interval. An erasure removes the entire video field including its header.
A lost logical frame counter, acquisition failure and corruption of the audio
stream are outside the model.

The [input recordings](../results/synchronous-quality.csv) of Annex H.3
contain the same 40 s interview in three HEVC configurations. Each has 20
intervals of 20 pictures at 10 frames/s. The receiver validates the original
interval CRC, lengths and padding before each test series. A trial removes
one field or two adjacent fields within an interval. Each starting position
is tested once. Tables include only trials touching at least one original
data field. Each such trial contributes 20 possible pictures.

The receiver releases consecutive complete access units (AUs) from the
initial random access picture to the first gap. It never counts a held
picture or assumes that a subsequent predicted picture has all its
references. It checks every released AU against the original bytes. For
each distinct prefix length, FFmpeg decodes the prefix followed by the
next intact interval, wrapping to the first at the end of the recording.
The SHA-256 values of the decoded pictures are compared with the uninterrupted
decode. All 64,260 comparisons across the nine data sets agreed. These
include repeated reference pictures.

## Protection arrangements

* **Field** replaces the repeated interval checksum by a CRC-32 over the
  first 12 header octets and the complete padded field body. The header
  remains 16 octets. A failed check is treated as an erasure. The picture
  length directory remains at the start of the first data field.
* **Parity** adds the bytewise exclusive OR (XOR) of all padded data
  bodies immediately after the last data field if a free field exists.
  The repair field repeats the metadata and has its own field CRC. The
  remaining fields determine the position and length of a lost fragment.
  One erasure can be repaired, including loss of the directory.
* **Striped parity** uses two free fields when available. Repair field
  position j protects all data positions of the same parity as j. An
  adjacent pair then removes at most one member of each set. With one
  free field the receiver uses single parity. With none it uses Field.
* **Tail** uses single parity when possible. In a fully occupied five-field
  interval with w unused octets in the last body, it puts the XOR of the
  first w octets of all earlier bodies there. It can recover the beginning
  of one missing earlier body. It cannot repair the last body itself.

All schemes retain two guard positions in the Mode E cases. The simulation
uses offsets 0xffff and 0xfffe for repair records. No wire values are
assigned. Repair can delay release until the repair field arrives.
The study does not measure receiver buffering or presentation latency.

## Single-field erasure

| Annex H.3 case | Trials | Possible pictures | Field | Parity | Tail |
|---|---:|---:|---:|---:|---:|
| A, 20 kHz | 77 | 1,540 | 232 | 1,226 | 1,261 |
| B, 20 kHz | 87 | 1,740 | 264 | 1,179 | 1,228 |
| B, 10 kHz | 88 | 1,760 | 242 | 1,124 | 1,193 |
| Total | 252 | 5,040 | 738 | 3,529 | 3,682 |
| Fraction of possible pictures | | | 14.6% | 70.0% | 73.1% |

A full repair field fitted in 41 of the 60 intervals. Single parity
restored all 20 pictures in 157 trials. The 3,529 pictures include these
3,140 pictures and 389 pictures from partially recovered intervals.
Striped parity gave the same result for a single erasure. Tail recovered
153 further pictures without restoring any additional complete interval.

## Adjacent erasures

| Case | Trials | Possible pictures | Field | Parity | Striped parity |
|---|---:|---:|---:|---:|---:|
| A, 20 kHz | 73 | 1,460 | 170 | 170 | 559 |
| B, 20 kHz | 80 | 1,600 | 160 | 160 | 160 |
| B, 10 kHz | 80 | 1,600 | 116 | 116 | 116 |
| Total | 233 | 4,660 | 446 | 446 | 835 |

Only seven Mode A intervals had two free positions. They account for
all 21 complete repairs. In Mode B the second repair field never fitted.
The later of two adjacent erasures may remove the only repair field.

## Mode E

For the Mode E [demodulated recordings of Annex H.8](../results/synchronous-rf.csv),
the HEVC and VVC cases each comprise eight intervals. After retaining
both guard positions, every interval had room for two repair fields.

| Codec | Trials per loss pattern | Possible pictures per pattern | Single loss, parity | Adjacent pair, parity | Adjacent pair, striped parity |
|---|---:|---:|---:|---:|---:|
| HEVC | 104 | 2,080 | 2,080 | 840 | 2,080 |
| VVC | 48 | 960 | 960 | 348 | 960 |

Losses were injected after demodulation. These counts describe the spare
capacity of these recordings. They do not estimate the probability of
successful reception over an RF channel. Two fields span 200 ms in Mode E
and 800 ms in modes A and B. The timing fixtures and RF recordings that
use the same source are reported separately in the data files.

## Isolated errors within pictures

A separate series inverts one bit in the middle octet of each AU in turn.
For comparison a CRC-16 is appended to each AU, assuming intact timing and
directory information. At 10 frames/s this costs 40 octets per interval
(0.16 kbit/s). Three Mode B 10 kHz intervals require a fifth active field
as a result. The corrupted bit belongs to the same coded picture in all
schemes, even when the location in the field changes.

| Annex H.3, 1,200 trials | Pictures available out of 24,000 | Fraction |
|---|---:|---:|
| Field | 5,310 | 22.1% |
| AU CRC-16 | 11,400 | 47.5% |
| Parity | 18,535 | 77.2% |
| Tail | 20,027 | 83.4% |

The AU result follows directly from testing positions 0 through 19 once
each and stopping before the affected picture. The average prefix contains
9.5 pictures. This series excludes damage to the directory and gives no
measure of correction for a missing field.

## Design implications

A candidate profile should retain independently checked fields and use
one free position for parity, or two alternating sets when two positions
are available. A receiver can continue to use an intact prefix when
repair fails. The small additional gain from partial parity requires a
separate padding rule. Timing at late acquisition, bursts crossing interval
boundaries and the trade-off between target picture quality and space
reserved for repair require further evaluation. The [Diveemo test](diveemo.md#local-error-recovery)
uses a different multiplex and source.

## Reproduction

[Field erasures](../results/recovery.csv) include all 870 single and
768 adjacent trials, including losses in idle positions. The columns from
`v1` onwards count available pictures. Filter on `v1 == 0` for the
affected trials above. [Bit errors](../results/recovery.bits.csv) include
2,040 trials. Indices start at zero. The field index in that file refers
to the original AU layout.

Use Python 3.9 or later and FFmpeg with HEVC decoding for the two included
MDI fixtures. The script creates two new files and checks decoded hashes.

```sh
mkdir -p build
python3 -B tools/recovery.py build/recheck.csv
grep -E '^case,|^MDI-' results/recovery.csv | cmp - build/recheck.csv
grep -E '^case,|^MDI-' results/recovery.bits.csv | cmp - build/recheck.bits.csv
python3 -B tests/test_recovery.py
```

The full run requires the original measurement recordings and an FFmpeg
VVC decoder. These recordings are not distributed with the results.
Pass `--captures DIR` with one profile M file (`*.rsM`) in each of
`A20`, `B20` and `B10q44`. Pass `--rf DIR` with demodulated `fields.bin`
in `A20/rf`, `B10x/rf`, `hevc` and `vvc`. The two options are independent.
