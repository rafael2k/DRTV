# libdrtv

This C++17 library encodes a live video component for the DRTV profile. It
links to VVenC, zlib and optionally libavcodec with 8-bit x265. A producer supplies YUV pictures, and the multiplex
clock consumes one logical frame at a time. Dream and WSCS consume one
[synchronous video field](synchronous.md) per logical frame. The host supplies service
signalling and a separately timed audio component.

## Build and install

On Debian 13 (trixie) with the [Hermes repository](https://debian.hermes.radio/hermes/)
configured, install the following build and test dependencies. Dream playback uses libavcodec for HEVC and
`libvvdec-dev` for VVC. The `vvenc` and `vvdec` packages provide the command-line tools
used in the experiments.

```sh
sudo apt install build-essential cmake zlib1g-dev libvvenc-dev pkg-config libavcodec-dev libavutil-dev python3-numpy
```

On other systems use CMake 3.18 or newer, a C++17 compiler, zlib development
files, VVenC 1.x, libavcodec 59 or later and libavutil. Use
`-DDRTV_HEVC=OFF -DDRTV_DIVEEMO=OFF` for VVC-only builds. On first
configuration, `DRTV_DIVEEMO` defaults to the value of `DRTV_HEVC` and
can be enabled independently. Run from the repository root.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$PWD/build/local"
cmake --build build --parallel 4
ctest --test-dir build --output-on-failure
cmake --install build
```

The C++ test covers boundary sizes, admission, continuity and recovery. On
Unix with Python 3 and NumPy, CTest also compares all four allocations against
the Python packetizer and runs a paced overload test. The latter requires
enough CPU time to encode a low-complexity 192 × 144 sequence in two seconds.

### Pinned source builds

For reproducible upstream snapshots, run
`bash scripts/build-vvc.sh "$PWD/vvc-local"` first. Use a fresh build directory
and add `-DCMAKE_PREFIX_PATH="$PWD/vvc-local"` and
`-DCMAKE_INSTALL_RPATH="$PWD/vvc-local/lib"` to the CMake configure command.
The script installs both codecs under the chosen prefix.

The default build creates a static library. With `-DBUILD_SHARED_LIBS=ON`
and a private Linux installation prefix, add its library directory to
`LD_LIBRARY_PATH` before running the installed executable.

## Selecting the transport and codec

Version 0.4.2 adds [combined AVC and AAC-LC transmission](diveemo.md#live-transmission)
under `drtv::diveemo` in `<drtv/diveemo.hpp>`. This profile uses a single
synchronous data service with its own signalling and clock. The following
sections describe the radio-compatible DRTV profile.

Version 0.4.1 adds `drtv::XheTiming` in `<drtv/xhe.hpp>`. For 48 kHz USAC,
use one instance per encoder run. Call `stamp` once per logical frame from
frame zero, including idle fields. Pass the video field, frame number,
Mode E flag, first octet of the audio component and samples per channel
per AU reported by the encoder. The second Mode E half is ignored when
counting borders. See the [timing rule](synchronous.md#sample-reference-for-48-khz-xhe-aac).

Version 0.4.0 adds `Profile::sync_bytes`. Rebuild consumers for `libdrtv.so.3`.
Use `drtv::Profile{9000, 0, 2, drtv::Format::hevc, 1399}` for a 1,399-byte
synchronous Mode E field. Set the slot count to zero. The budget and
reported cost then count directory and video bytes. A raw field is returned
in `LogicalFrame::packets` for direct insertion into the MSC.

The standalone packet encoder and historical examples below remain useful
for reproducing the report with the archived receiver.
The original profiles and the command-line tool retain the legacy VVC
default for compatibility. Dream selects compact HEVC where
`drtv::hevc_available()` reports an 8-bit libx265 encoder.

```sh
drtv-encode --codec hevc --file a 320 180 10 36 < input.yuv > video.pkt
```

Use `--codec vvc` for compact VVC and `--codec vvc-legacy` for version 1.
For the [compact syntax](compact.md), select `drtv::Format::hevc` or
`drtv::Format::vvc` as the fourth member of the profile. For example,
`drtv::Profile{36000,16,0,drtv::Format::hevc}` uses all five Mode A
logical frames. HEVC accepts initial QP 0 through 51 and VVC 0 through 63.
The HEVC encoder uses 8-bit I420, zero lookahead and no B pictures.
It uses the medium preset below 480 lines and veryfast at larger heights.

## Full-rate SD

Version 0.2.0 added 25 and 30 progressive pictures per second. The C++ layout
of `Video` and `Mux` changed and that release used SONAME
`libdrtv.so.1`. Rebuild applications using earlier headers. The original packet header
remains available as version 1. Receivers limited to 15 fps need an update for the new rates.

| Format | Pictures per two seconds | SAR for 4:3 | SAR for 16:9 | Ticks per picture |
|---|---:|---:|---:|---:|
| 720×576 at 25 fps | 50 | 16:15 | 64:45 | 3600 |
| 720×480 at 30 fps | 60 | 8:9 | 32:27 | 3000 |

For 25 or 30 fps inputs with at least 480 lines, libdrtv uses the VVenC
faster preset with 10-bit internal precision, adaptive loop filtering (ALF
and CCALF) disabled, a motion search range of 32 and a minimum search
window of 16. The input remains 8-bit I420. These settings follow the
source format through temporary cadence reductions. Lower input rates and
smaller rasters retain the original encoder settings.

The final optional CLI argument is the sample aspect ratio (SAR). The default
is 1:1. Set `Video::sar` in the C++ API. For example, encode two seconds of
a 16:9 source at 480p30 with a 32:27 sample aspect ratio.

```sh
ffmpeg -v error -i vectors/sync.mkv -an -vf 'fps=30,scale=720:480' \
  -frames:v 60 -pix_fmt yuv420p -f rawvideo - |
  build/drtv-encode --file e 720 480 30 46 32:27 > build/sd.pkt
```

This example converts the timing chart to the output cadence. For native
motion use a progressive source at the target rate or higher. The
[SD measurements in the report](../results/sd.csv) used the original
settings at commit `aeff7ae`. Run `tools/sd.sh` in a scratch directory with
the absolute path to the static build directory to measure the current
encoder on the target machine.

## Try a paced source

```sh
ffmpeg -v error -re -stream_loop 2 -i vectors/sync.mkv -an \
  -vf 'fps=15,scale=854:480:flags=lanczos' -pix_fmt yuv420p -f rawvideo - |
  build/drtv-encode --live e 854 480 15 38 > build/video.pkt
```

Diagnostics go to standard error. The input arguments are profile, width,
height, frames per second and initial QP. Supply contiguous 8-bit planar
YUV 4:2:0 at 8, 10, 12.5, 15, 25 or 30 frames/s. Width and height must be even,
at least 64 and at most 960 and 576 respectively.

For a camera, replace the FFmpeg input with `-f v4l2 -i /dev/video0`.
For a compatible network video stream, use `-i "$STREAM_URL"`. Omit
`-re` and `-stream_loop` for live inputs. Choose an aspect-preserving
scale or pad filter for the source. These examples select video only.
The raw pipe carries no capture timestamps or audio. A production A/V
adapter must align both components to one source timeline before encoding.

| Profile | Mode | Logical frame | Packets per frame | Admitted slots per 2 s | Total slots per 2 s |
|---|---|---:|---:|---:|---:|
| e | E, 16-QAM | 100 ms | 10 | 180 | 200 |
| e4 | E, 4-QAM | 100 ms | 4 | 72 | 80 |
| a | A, 20 kHz | 400 ms | 16 | 64 | 80 |
| b | B, 20 kHz | 400 ms | 12 | 48 | 60 |

These allocations correspond to the test multiplexes in Annex C.1.
Use the actual dedicated packet allocation in an embedding application.

In `--live` mode, the CLI starts its output clock four seconds after
the first input byte. It allows two seconds for capture and two seconds
for encoding. The presentation lead is a further two seconds. The nominal
source-to-programme delay is therefore six seconds before channel and
receiver delays. An incomplete final interval is discarded. The output
consumer must drain the pipe in real time.

In `--file` mode, the CLI keeps the specified rate and QP across intervals
and fails on budget overflow or a short input block. For WSCS PacketFile
use a completed file. The current PacketFile reader repeats a validated
snapshot. It cannot consume a growing file as a live feed.

## Embedding in a multiplexer

Add the libdrtv install prefix and any local VVenC prefix to `CMAKE_PREFIX_PATH`. Use
`find_package(drtv 0.3 CONFIG REQUIRED)` and
`target_link_libraries(my_target PRIVATE drtv::drtv)`.
The public header is [drtv/drtv.hpp](../include/drtv/drtv.hpp).

```cpp
#include <drtv/drtv.hpp>

drtv::Profile allocation = drtv::mode_e;
drtv::Video input{854, 480, 30, 40, 4}; // 30 input pictures per two seconds
drtv::Encoder encoder(allocation, input);
drtv::Mux mux(allocation);

// Run on one encoding worker. Index zero is the first source interval.
void produce(std::uint64_t index, const drtv::Bytes& yuv)
{
    auto result = encoder.encode(yuv.data(), yuv.size());
    if (result.units.empty()) return; // Cannot fit this sequence
    auto status = mux.submit(index, result.units);
    // Inspect status for late, duplicate or excessively early submissions.
    (void)status;
}

// Run on the multiplex clock once per logical frame.
drtv::LogicalFrame consume()
{
    return mux.next();
}
```

The host starts consumption after prebuffering. Keep the original interval
index across omissions. Submit each sequence before its first logical frame.
The default queue accepts the next two unstarted intervals. The optional
second argument to `Mux` selects a depth of 2 to 32 intervals. A missing sequence
produces a full interval of idle data units, with continuity advancing.
Presentation timestamps remain anchored to the first packet of each access
unit in version 1 or of each closed sequence in version 2. The next complete interval begins with a fresh IDR and decoding epoch.
Do not move packets to later frames without recomputing the offsets.

Use the same clock to schedule audio. At the multiplex input, audio for the
first source picture belongs two seconds after the first video packet,
allowing for encoder priming. The four seconds of CLI prebuffering are
separate from that offset. A native WSCS adapter should use its own
logical-frame clock and call `next()` directly.

## Controller policy

In version 1 each picture occupies at least one packet. The live encoder caps its initial
and recovered cadence at the highest supported rate that meets this minimum.
For example, the 48-slot B allocation can carry at most 15 fps from the
available rates, even with arbitrarily small pictures.

The legacy encoder starts a new VVenC instance per interval with picture reordering,
look-ahead, temporal filtering and perceptual QPA disabled. It counts the
slots used by each encoded picture, including fragmentation and padding.
If even one slot per remaining picture would exceed the allocation, encoding
stops early. For a rejected sequence the slot count is a lower bound.

Version 2 calculates admission once per complete sequence, including the
directory, fragment headers and final packet padding. On HEVC overflow,
the encoder keeps the longest complete prefix that fits the budget and
65,535-byte length field. Empty trailing entries indicate held picture
positions. `Result::pictures` gives the nominal count, `codedPictures()`
counts retained pictures and `slots` gives the transmitted packet count
when admitted. Live statistics count retained pictures and classify an
interval as overflow only if no picture fits. The controller still uses
the original demand. File mode continues to require every picture.

Both formats apply the following control policy to the next sequence.

* Above 92% of the admitted budget or 1.8 s of processing, increase QP by one.
  On overflow increase it by three, or by five for a measured excess above 25%.
* If encoding takes over 1.8 s, or overflow occurs at QP 46 or higher, lower
  the cadence one step. Select source pictures by nearest timestamp within
  each interval. The output raster stays fixed.
* After three consecutive intervals below 78% of budget and 1.5 s of
  processing, restore one cadence step up to the input rate, then improve
  quality by lowering QP one step on subsequent qualifying runs.

These thresholds are implementation choices. Packet limits and media
timestamps are independent of them. A slow worker can lose a complete
interval, never part of a prediction chain. Monitor the reported QP, picture
count, slots, elapsed time and idle intervals when selecting a live format.

## Live audio and video in WSCS

Version 0.1.1 introduced [drtv::Live](../include/drtv/live.hpp). The
[WSCS DRTV adapter](https://github.com/Drm-tools/wscs/tree/drtv-sync-video)
uses this API directly. It accepts a single FFmpeg NUT stream carrying
timestamped I420 and signed 16-bit PCM, and sends MDI to Dream over UDP.
The adapter and capture commands are in the WSCS README. The standalone
`drtv-encode` command remains video-only.

One producer calls `picture()` and `audio()` with absolute indices relative
to a common origin, after capture clock correction. Index zero is the
first source instant for both streams. At 12.5 fps, picture 25 and sample
frame 96000 both represent two seconds. Retry a packet when the call
returns false. The producer may run up to half a second ahead of the mux.
The input raster, nominal picture cadence and channel count remain fixed
for the session. Use one or two channels of interleaved PCM at 48 kHz,
in packets of at most one second.

The mux calls `next()` at each logical frame, including startup. Route
`video.packets` unchanged to the synchronous video stream. When `pcm` is nonempty,
feed the entire block to the audio encoder. In Mode E that block spans
two logical frames. The second call delivers video and the host emits
the second half of the same encoded audio superframe. Pass the configured
FDK encoder's `nDelayCore` in samples per channel to the constructor.
The optional fifth argument to `Live` selects extra transmitter buffering
in even seconds from 0 to 60. The library default is zero. WSCS sets ten seconds for VVC and zero for HEVC. For example, with 10 seconds of reserve the first
14 seconds carry zero fill and the first picture is due at 16 seconds.
PCM starts the encoder delay in samples before that instant. The on-air
lead remains two seconds. Device and interleaver delays are additional.

The encoder runs independently of the mux. With a reserve of B seconds,
the transmitter holds up to 1 + B/2 raw intervals awaiting encoding and
2 + B/2 packetized intervals awaiting transmission. The PCM ring holds
8 + B seconds. The raw queue allocates storage on demand. A full two-second
720×480/30 or 720×576/25 I420 input occupies 31,104,000 bytes. At B = 10
the six pending inputs can occupy about 178 MiB, plus the input being
collected, the active encoder and its working memory.

A full input queue discards the oldest waiting job. An incomplete interval
is omitted. Neither case shifts later timestamps. Missing PCM becomes
silence and obsolete PCM is discarded. Monitor `missing_samples`,
`video.missing` and `stats()` after the initial fill. Sustained encoding
must average at most two seconds per interval. Stop the capture producer
before destroying the session.
