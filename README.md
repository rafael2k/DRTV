# DRTV · Packet-mode video associated with a DRM audio service

DRTV carries video alongside an independently decodable DRM audio service.
[DRTV 001 V0.5.0](docs/report.pdf) specifies H.265 Main as the default
and H.266 as an option. Annex H defines the [compact transport](docs/compact.md).
Annex I compares the encoders on a common source and reports the
[interval measurements](results/compact-codecs.csv). The original
per-picture H.266 syntax remains available for earlier receivers.

![Oficina DRM in Dream with the H.265 video viewer and xHE-AAC service](docs/images/drtv-4.png)

*WSCS and Dream transmitting and receiving a Mode E signal through a local
I/Q pipe. The viewer shows 320 × 180 HEVC video at 10 fps. The audio
allocation of 11.20 kbit/s includes framing and padding. The xHE-AAC
demonstration uses a local video timer.*

![Dream receiving the DRTV Sync service in DRM+ Mode E alongside the H.266 video viewer showing the A/V timing chart](docs/images/drtv-1.png)

*Dream receiving the [A/V synchronization test](docs/experiments.md#synchronized-beep-and-picture-test) with an Airspy HF+. The video runs at 854 × 480 and 15 fps. The white flash at frame zero on the scale should coincide with the 1 kHz beep.*

[Technical specification (PDF)](docs/report.pdf) · [Presentation (PDF)](docs/presentation.pdf) · [libdrtv guide](docs/libdrtv.md)

## Getting started

- [Build libdrtv and run the encoder](docs/libdrtv.md#build-and-install) with the Hermes Debian packages or [pinned VVC codecs](scripts/build-vvc.sh).
- [Transmit live audio and video](docs/libdrtv.md#live-audio-and-video-in-wscs) from a camera, file or Icecast stream through [WSCS](https://github.com/Drm-tools/wscs/tree/drtv-live#live-drtv-audio-and-video).
- [Replay a capture](docs/experiments.md#replay-the-included-mode-e-receiver-capture) or [check A/V synchronization](docs/experiments.md#synchronized-beep-and-picture-test) without radio hardware.
- [Reproduce the codec and transport experiments](docs/experiments.md) from the technical report.

DRTV 001 is an independent draft. The application marker `0xffff` is reserved for laboratory use and has no production assignment.

## Full-rate SD

DRTV 001 V0.4.0 adds progressive **576p25** and **480p30**, with 4:3 and
16:9 display support. The [SD measurements](results/sd.csv) cover the packet
demand and encoding time of moving patterns. The reference PC could deliver
the full-rate clips from files. Live operation requires enough processing
capacity to sustain the selected rate.

[libdrtv 0.2.0](docs/libdrtv.md#full-rate-sd) adds an adjustable transmitter
buffer for WSCS. Rebuild downstream C++ applications against this version.
The [loopback instructions](https://github.com/Drm-tools/wscs/tree/drtv-live#live-drtv-audio-and-video)
include a capture stall test.

## Integrated Dream receiver

The [Qt receiver](https://github.com/Drm-tools/dream/blob/drm-video-rx/docs/VIDEO.md) links to VVdeC and decodes the H.266 stream in Dream. New Qt builds detect the VVdeC 3 CMake package automatically. Build with AAC support and an audio output. For the Linux demonstration, use ALSA and the recording generated under [Audio and video timing](docs/experiments.md#audio-and-video-timing).

```sh
"$DREAM" --mode-e -f /absolute/path/to/bearer.iq192 -O default
```

Once the service displays **+ Video**, open **Multimedia** with **Alt+U**. The video window indicates **Audio clock** when Dream can read the queue position of the associated AAC output. The [offline tools](docs/experiments.md) provide independent verification of the transport.

### Remember the playback device on Linux

With Dream's ALSA backend and the ALSA PulseAudio plugin installed, use the [dream-drtv launcher](scripts/dream-drtv) for both recorded and live Mode E reception. Set `DREAM` to the Qt executable with VVdeC support, or leave it unset to use `dream` on PATH.

```sh
DREAM=/absolute/path/to/dream ./scripts/dream-drtv -f /absolute/path/to/bearer.iq192
```

Select the desired output for Dream in the desktop volume mixer while audio is playing. The launcher gives DRTV a stable PulseAudio playback identity so `module-stream-restore` can restore that choice when the stream reopens. It leaves the desktop default unchanged. Leave `PULSE_SINK` unset for automatic restoration. For SDR reception, replace `-f` and the recording path with your usual receiver input and tuning arguments.

## Repository layout

| Directory | Contents |
| --- | --- |
| [include/drtv/](include/drtv/) and [src/](src/) | Public C++ API, implementation and command-line encoder |
| [cmake/](cmake/) and [tests/](tests/) | CMake package configuration, unit tests and interoperability checks |
| [docs/](docs/) | [Report source](docs/report.tex), slides, library guide and experiment instructions |
| [examples/](examples/) | Offline DRM30 and DRM+ demos with [WSCS configurations](examples/wscs/) |
| [scripts/](scripts/) | Codec build script and Dream playback launcher |
| [tools/](tools/) | Reference packetizer, receiver, analysis scripts and C++ probes |
| [vectors/](vectors/) and [results/](results/) | Test captures, reference media and archived measurements |
