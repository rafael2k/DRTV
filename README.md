# Brazilian contributions to the SBRD

A station can broadcast a programme guide that listeners consult at their
own pace, or show a Brazilian Sign Language (Libras) interpreter during a
live interview. This repository brings together two proposals for the
[*Sistema Brasileiro de Rádio Digital* (SBRD)](https://informacoes.anatel.gov.br/legislacao/normas-do-mc/1407-portaria-290)
using Digital Radio Mondiale (DRM). Listeners with an ordinary DRM radio
can follow the same programme through its audio service.

**[Brazilian Contributions to Digital Radio Mondiale: Ginga and Digital Radio TV](article/main.pdf)**<br>
Rafael Diniz · January 2027 · Six-page draft for review · [Source and reproducible results](article/README.md)

## Two contributions

| Feature | Ginga over DRM | Digital Radio TV (DRTV) |
| --- | --- | --- |
| What the listener receives | An interactive programme guide, school notice or event agenda, available offline | Moving pictures synchronised with the radio programme, including Brazilian Sign Language (Libras) |
| How it travels | NCL and HTML5 applications in a repeating Multimedia Object Transfer (MOT) carousel | H.265 or H.266 video in a synchronous stream associated with the audio service |
| Technical report | [Transport of Ginga applications over DRM (PDF)](docs/ginga/main.pdf) | [DRTV 001 V1.0.0 (PDF)](docs/report.pdf) |
| Implementation and examples | [Applications and four recorded multiplexes](docs/ginga/README.md#examples) | [Video implementation and measurements](docs/drtv.md) |
| Draft registration request | [Ginga, `0x4749` (GI)](docs/ginga-application-request.md) | [DRTV, `0x5254` (RT)](docs/application-request.md) |

Both application identifiers are provisional and intended for coordinated tests.
The [optional sign language indication](docs/synchronous.md#optional-sign-language-indication)
allows a receiver to identify Libras (`bzs`) in the service list while keeping
the audio language separate.

For comparison, the [live Diveemo encoder](docs/diveemo.md#live-transmission)
uses `0x5456` (ASCII `TV`) in SDC type 5 and FAC application value 27.
It carries audio and video in one synchronous data stream. This identifier
comes from the historical signalling example and is outside both requests.

## Reception examples

| Ginga | DRTV |
| --- | --- |
| [![Rádio Cultura event agenda in GingaF](article/figures/agenda.png)](article/figures/agenda.png) | [![Dream receiving the DRM workshop video](docs/images/drtv-4.png)](docs/images/drtv-4.png) |
| GingaF displaying an [HTML5 agenda](docs/ginga/vectors/ginga-html/index.html) recovered from a DRM broadcast multiplex. | Dream playing a recording of the 2013 ESC2 workshop at PUC-Rio. This [earlier packet-mode demonstration](docs/drtv.md#comparative-work-and-archived-demonstrations) used a local I/Q connection. |

A station could also offer a live picture with Ginga graphics and access to
Journaline pages. [Clauses 7 and 8 of the Ginga proposal](docs/ginga/main.pdf)
describe the presentation. [DRTV Annex K](docs/report.pdf#page=37) calculates
how much video capacity remains after reserving space for the applications.
The two services have been tested separately. The combined presentation
awaits receiver testing.

## Reproduce the results

Run these checks from the repository root with Python 3.9 or later.
They use recorded multiplexes and require no radio hardware.

| Command | What it checks |
| --- | --- |
| `python3 -B docs/ginga/verify.py` | Recovers the four Ginga applications and compares their files with the originals. |
| `python3 -B article/join_times.py` | Reproduces the application acquisition times in Table 1 of the article. |
| `python3 -B tools/check_xhe.py` | Checks xHE-AAC timing and counts the HEVC pictures in the [Mode B and Mode E recordings](tools/interop/README.md). Requires FFmpeg’s `ffprobe`. |
| `python3 -B tools/check_coexistence.py` | Verifies the example service descriptors and recalculates the Annex K capacity limits. |

## Build a broadcast chain

The **BBC World Service Content Server (WSCS)** creates the DRM multiplex.
**Dream** modulates the multiplex and receives the signal. The video encoder
uses [libdrtv](docs/libdrtv.md#build-and-install), the C++17 library in this repository.

- **Ginga** — [WSCS service configurations](https://github.com/Drm-tools/wscs/tree/ginga-mot/examples) · [Dream reception and player setup](https://github.com/Drm-tools/dream/blob/drtv-sync-video/docs/GINGA.md)
- **DRTV** — [Live audio and video in WSCS](https://github.com/Drm-tools/wscs/tree/drtv-sync-video#live-drtv-audio-and-video) · [Dream transmitter and receiver](https://github.com/Drm-tools/dream/blob/drtv-sync-video/docs/VIDEO.md) · [Synchronous waveform tests](docs/synchronous.md#reproducing-annex-h)

## Research and source material

- [Earlier Ginga transport paper](https://arxiv.org/abs/1811.04193) · [Revised proposal source](docs/ginga/main.tex)
- [DRTV preprint](arxiv/DRTV-preprint.pdf) · [Submission package](arxiv/README.md) · [Specification source](docs/report.tex)
- [RF measurements](results/synchronous-rf.csv) · [Picture quality](results/synchronous-quality.csv) · [Error recovery](docs/recovery.md) · [Diveemo comparison](docs/diveemo.md)
- [Public API](include/drtv/) · [Implementation](src/) · [Tests](tests/) · [Analysis tools](tools/) · [Recordings](vectors/) · [Licence](LICENSE)
