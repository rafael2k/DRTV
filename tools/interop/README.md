# DRTV 001 V1.0.0 interoperability tests

The WSCS vectors contain synthetic video and a 997 Hz tone. Both start
at the first logical frame of the encoder run. The audio configuration
is mono xHE-AAC at 48 kHz with 4,096 samples per access unit (AU).
The HEVC source cadence is 10 frames/s. The original recordings retain the laboratory
identifier `0xffff`. The [Mode E RT](../../vectors/rt-e.mdi) and
[Mode B RT](../../vectors/rt-b.mdi) copies use the tentative identifier
`0x5254`. Only the type 5 identifier and the SDC and AF checksums change.
The test compares every tag of the two versions, including both MSC streams.

| MDI vector | Audio per logical frame | Video per logical frame | Complete video intervals | Decoded pictures | Lag range in samples |
|---|---:|---:|---:|---:|---:|
| [Mode E](../../vectors/xhe-e.mdi) | 140 | 1390 | 8 | 160 | 13184–16768 |
| [Mode B, 10 kHz](../../vectors/xhe-b.mdi) | 411 | 637 | 6 | 120 | 13568–18176 |

Run `python3 -B tools/check_xhe.py` from the DRTV repository with
FFmpeg's ffprobe installed. The script checks the MDI frame CRCs, counts
AU starts independently of the transmitter, verifies the repeated sample
reference and the initial headers of the Annex H.9 vectors, reassembles
and checks the video payloads and counts decoded HEVC pictures.
It uses neither Dream nor libdrtv. The two vectors cover
14 timing references. They do not measure display or loudspeaker delay.

## Independent Mode E audio framing

The test uses the xHE-AAC processor and FDK wrapper of Jan van Katwijk's
[drmplus revision 147699f](https://github.com/JvanKatwijk/drmplus/tree/147699fdb479dcb5b376dcc6c0f21562a8172f40).
A headless driver supplies the audio description from SDC type 9 and the
bits of stream 0. It counts decoder results and writes native signed
16-bit stereo PCM before output conversion. The receiver and Dream use
the same FDK decoder. The test isolates superframe handling. It excludes
independent RF demodulation, service selection and the graphical interface.

On Debian, install the Qt 5 development tools, libsamplerate development
files, g++, pkg-config and patch. Supply a DRM-capable FDK installation
with `include/fdk-aac` and `lib/libfdk-aac.a`. The script compiles in a
temporary directory and leaves the input repositories unchanged.

```sh
tools/interop/run.sh /path/to/drmplus /path/to/fdk-prefix > decoded.pcm
ORIGINAL=1 tools/interop/run.sh /path/to/drmplus /path/to/fdk-prefix > original.pcm
```

The second command reproduces the failure and exits nonzero. The original
processor discards a superframe when the first boundary offset is zero or
one. Offset zero closes the buffered AU immediately. If acquisition starts
partway through an AU, the receiver can discard its tail and retain the
following AUs. The [local patch](zero-border.patch) implements this rule.
It leaves deferred borders and other parser behaviour unchanged.

The supplied vector yielded 12 successful AU decodes and 78 failures with
the original processor. The patched copy yielded 306 successful decodes and
zero failures across 132 superframes. A separate replay of 126 complete
superframes from a previously recorded Mode E dummy-load RF trial yielded
12 successes and 74 failures before the patch. The remaining units were
skipped. The patched processor decoded all 292 AUs without error.
Dividing its PCM values by two and truncating towards zero reproduced
Dream's 4,784,128 PCM bytes exactly on amd64.

To repeat the latter comparison with a matching local capture, append
`--msc received.bin` to the command. The recording must contain 1,530
octets per logical frame starting at the first half of a superframe,
with the same audio configuration as the Mode E vector. Any trailing
unpaired half is excluded. The original RF capture is separate from the
two synthetic MDI vectors.
