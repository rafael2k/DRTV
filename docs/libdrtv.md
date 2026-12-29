# libdrtv

This C++17 library encodes a live video component for the DRTV profile. It
links to VVenC and zlib. A producer supplies YUV pictures, and the multiplex
clock consumes one logical frame at a time. The output is a stream of
124-byte DRM packets with packet identifier zero. The host supplies service
signalling and a separately timed audio component.

## Build and install

On Debian 13 (trixie) with the [Hermes repository](https://debian.hermes.radio/hermes/)
configured, install the following build and test dependencies. Only the encoder
is required for libdrtv. For Dream reception install `libvvdec-dev` on the
receiver. The `vvenc` and `vvdec` packages provide the command-line tools
used in the experiments.

```sh
sudo apt install build-essential cmake zlib1g-dev libvvenc-dev python3-numpy
```

On other systems use CMake 3.18 or newer, a C++17 compiler, zlib development
files and the VVenC 1.x CMake package. Run from the repository root.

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

## Try a paced source

```sh
ffmpeg -v error -re -stream_loop 2 -i vectors/sync.mkv -an \
  -vf 'fps=15,scale=854:480:flags=lanczos' -pix_fmt yuv420p -f rawvideo - |
  build/drtv-encode --live e 854 480 15 38 > build/video.pkt
```

Diagnostics go to standard error. The input arguments are profile, width,
height, frames per second and initial QP. Supply contiguous 8-bit planar
YUV 4:2:0 at 8, 10, 12.5 or 15 frames/s. Width and height must be even,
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

In `--file` mode, the CLI processes complete intervals without pacing
and fails on budget overflow or a short input block. For WSCS PacketFile
use a completed file. The current PacketFile reader repeats a validated
snapshot. It cannot consume a growing file as a live feed.

## Embedding in a multiplexer

Add the libdrtv install prefix and any local VVenC prefix to `CMAKE_PREFIX_PATH`. Use
`find_package(drtv 0.1 CONFIG REQUIRED)` and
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
The queue accepts the next two unstarted intervals. A missing sequence
produces a full interval of idle data units, with continuity advancing.
Presentation timestamps remain anchored to the first packet of each access
unit. The next complete interval begins with a fresh IDR and decoding epoch.
Do not move packets to later frames without recomputing the offsets.

Use the same clock to schedule audio. At the multiplex input, audio for the
first source picture belongs two seconds after the first video packet,
allowing for encoder priming. The four seconds of CLI prebuffering are
separate from that offset. A native WSCS adapter should use its own
logical-frame clock and call `next()` directly.

## Controller policy

The encoder starts a new VVenC instance per interval with picture reordering,
look-ahead, temporal filtering and perceptual QPA disabled. It counts the
slots used by each encoded picture, including fragmentation and padding.
If even one slot per remaining picture would exceed the allocation, encoding
stops early. For a rejected sequence the slot count is a lower bound.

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

Version 0.1.1 adds [drtv::Live](../include/drtv/live.hpp). The
[WSCS DRTV adapter](https://github.com/Drm-tools/wscs/tree/drtv-live)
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
`video.packets` to the dedicated packet stream. When `pcm` is nonempty,
feed the entire block to the audio encoder. In Mode E that block spans
two logical frames. The second call delivers video and the host emits
the second half of the same encoded audio superframe. Pass the configured
FDK encoder's `nDelayCore` in samples per channel to the constructor.
The first four seconds carry idle video packets. The first picture is
scheduled at six seconds, and PCM starts that many encoder-delay samples
before six seconds. Source, radio, interleaver and output device buffering
can add further latency.

The encoder runs independently of the mux. A newer complete interval may
replace one still waiting for the worker. A missing picture invalidates
the affected sequence. Missing PCM becomes silence, and obsolete PCM is
discarded. An eight-second ring bounds audio storage. Monitor
`missing_samples`, `video.missing` and `stats()` for underflow or overload.
Stop the capture producer before destroying the session.
