# DRTV 001 V0.3.0 · Packet-mode video associated with a DRM audio service

See the [seven-slide presentation](docs/presentation.pdf) for a short introduction, or build it from [presentation.tex](docs/presentation.tex) by running `pdflatex presentation.tex` twice in `docs/`.

The [technical specification](docs/report.pdf) defines service signalling, data unit syntax, packet allocation, programme timing and receiver behaviour in clauses 4 to 8. Annex A specifies the H.266 profile. Informative annexes B to F cover DMB and application timing, codec evaluation, random access, RF experiments and reproducibility. This independent project draft has no assigned application identifier.

[libdrtv](docs/libdrtv.md) provides the C++17 video encoder, packet scheduler and a paced command-line sender. It accepts raw video from FFmpeg and adapts VVenC quantization and frame rate to a fixed DRM packet allocation.

## Getting started

- [Build libdrtv and run the encoder](docs/libdrtv.md#build-and-install) with the [pinned VVC codecs](scripts/build-vvc.sh).
- [Transmit live audio and video](docs/libdrtv.md#live-audio-and-video-in-wscs) from a camera, file or Icecast stream through [WSCS](https://github.com/Drm-tools/wscs/tree/drtv-live#live-drtv-audio-and-video).
- [Replay a capture](docs/experiments.md#replay-the-included-mode-e-receiver-capture) or [check A/V synchronization](docs/experiments.md#synchronized-beep-and-picture-test) without radio hardware.
- [Reproduce the codec and transport experiments](docs/experiments.md) from the technical report.

The application marker `0xffff` is reserved for laboratory use.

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
