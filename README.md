# DRTV · Synchronous video associated with a DRM audio service

A broadcaster can transmit an interview as a DRM audio service and carry
the corresponding pictures in a second, synchronous stream. An audio
receiver plays the programme independently. A DRTV receiver uses the
same service identifier to associate the pictures with the audio.

[DRTV 001 V1.0.0](docs/report.pdf) specifies the [synchronous video
profile](docs/synchronous.md) for H.265 Main and H.266. The
[preprint](arxiv/DRTV-preprint.pdf) describes the proposal and its
evaluation. The [arXiv package](arxiv/README.md) contains the LaTeX source
and submission metadata. Build the `drtv-sync-video` branches of Dream and WSCS against
the same libdrtv 0.4.1 installation.

The [xHE-AAC timing vectors and independent receiver tests](tools/interop/README.md)
cover Mode E and Mode B at 10 kHz. A [request for a public application
identifier](docs/application-request.md) is prepared for review.

Annex H reports [measurements at 10 and 20 kHz](results/synchronous-quality.csv)
and [single-field loss tests](docs/synchronous.md#reproducing-annex-h).
Omitting an active field suppressed the affected two-second sequence in
252 trials. The 48 idle-field omissions left the sequence intact. Dream
reassembled the following sequence in all 300 trials with frame timing preserved.

A separate [offline recovery study](docs/recovery.md) repeated these losses
with independent field checks and parity in available idle fields. It recovered
3,529 of the 5,040 affected pictures at the original video allocation.
The study also covers adjacent erasures and isolated bit errors.

Four [terminated RF trials](results/synchronous-rf.csv) delivered all 560
pictures in 28 sequences, including H.265 and H.266 in Mode E. Annex H.8
gives the test conditions and limits. Annex J compares the framing costs,
recovery and interoperability of [Diveemo and DRTV](docs/diveemo.md).

The separate [Diveemo prototype](docs/diveemo.md#offline-prototype) includes
a [synthetic Mode A test multiplex](vectors/diveemo-lab.mdi) and a
[Dream waveform test](examples/diveemo.sh). Historical receiver
compatibility remains unverified. The [recording search](docs/diveemo.md#recording-search)
includes a scanner for historical signalling in MDI and RSCI files.

The screenshots, bundled recordings, slides and packet examples below
document the earlier [packet transport](docs/compact.md). Use Dream tag
`archive/drtv-packet-20261230` to replay them. Annex I compares H.265 and
H.266 on a common source using that transport.

![Oficina DRM in Dream with the H.265 video viewer and xHE-AAC service](docs/images/drtv-4.png)

*Recording of the DRM workshop at the second Conferência Internacional
Espectro, Sociedade e Comunicação (ESC2), PUC-Rio, November 2013. In a
later Mode E trial, WSCS supplied the multiplex and Dream transmitted
and received the programme over a local I/Q pipe. The viewer shows
320 × 180 HEVC video at 10 fps. The audio
allocation of 11.20 kbit/s includes framing and padding. The xHE-AAC
demonstration uses a local video timer.*

![Dream receiving the DRTV Sync service in DRM+ Mode E alongside the H.266 video viewer showing the A/V timing chart](docs/images/drtv-1.png)

*Dream receiving the [A/V synchronization test](docs/experiments.md#synchronized-beep-and-picture-test) with an Airspy HF+. The video runs at 854 × 480 and 15 fps. The white flash at frame zero on the scale should coincide with the 1 kHz beep.*

[Technical specification (PDF)](docs/report.pdf) · [Presentation (PDF)](docs/presentation.pdf) · [libdrtv guide](docs/libdrtv.md)

## Getting started

- [Build libdrtv and run the encoder](docs/libdrtv.md#build-and-install) with the Hermes Debian packages or [pinned VVC codecs](scripts/build-vvc.sh).
- [Transmit live audio and video](docs/libdrtv.md#live-audio-and-video-in-wscs) from a camera, file or Icecast stream through [WSCS](https://github.com/Drm-tools/wscs/tree/drtv-sync-video#live-drtv-audio-and-video).
- [Check the synchronous receiver](docs/synchronous.md#reproducing-annex-h) with a local waveform.
- With the archived receiver, [replay a packet capture](docs/experiments.md#replay-the-included-mode-e-receiver-capture) or [check A/V synchronization](docs/experiments.md#synchronized-beep-and-picture-test) without radio hardware.
- [Reproduce the codec and transport experiments](docs/experiments.md) from the technical report.

DRTV 001 is an independent project specification. The proposed identifier `0x5254` (ASCII `RT`) is for agreed tests pending assignment. Earlier synchronous recordings use `0xffff`. Both codecs share one identifier.

## Ginga over DRM

The [Ginga transport proposal (PDF)](docs/ginga/main.pdf) describes how to broadcast self-contained NCL and HTML5 applications over MOT. The [registration proposal](docs/ginga-application-request.md) uses the tentative identifier `0x4749` (ASCII `GI`). The [LaTeX source and four test multiplexes](docs/ginga/) include an offline checker. Run `python3 docs/ginga/verify.py` from the repository root.

Clauses 7 and 8 propose a live DRTV picture with Ginga graphics and access to native Journaline pages. [DRTV annex K](docs/report.pdf#page=36) gives the allocation and the effect on video capacity. Run `python3 tools/check_coexistence.py` to check the example descriptors and recalculate the limits from the measured video sequence lengths. Combined presentation remains to be tested.

## Full-rate SD

DRTV 001 V0.4.0 adds progressive **576p25** and **480p30**, with 4:3 and
16:9 display support. The earlier [SD measurements](results/sd.csv) cover the packet
demand and encoding time of moving patterns. The reference PC could deliver
the full-rate clips from files. Live operation requires enough processing
capacity to sustain the selected rate.

[libdrtv 0.2.0](docs/libdrtv.md#full-rate-sd) adds an adjustable transmitter
buffer for WSCS. Use the current library for the synchronous profile.
The [loopback instructions](https://github.com/Drm-tools/wscs/tree/drtv-sync-video#live-drtv-audio-and-video)
include a capture stall test.

## Integrated Dream receiver

The [Qt receiver](https://github.com/Drm-tools/dream/blob/drtv-sync-video/docs/VIDEO.md)
uses libavcodec for H.265 and VVdeC for H.266. Build with AAC support and an
audio output. For the Linux demonstration, use ALSA and an I/Q recording
generated by the matching synchronous transmitter.

```sh
"$DREAM" --mode-e -f /absolute/path/to/bearer.iq192 -O default
```

Once the service displays **+ Video**, open **Multimedia** with **Alt+U**. The video window indicates **Audio clock** when Dream can read the queue position of the associated AAC output.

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
