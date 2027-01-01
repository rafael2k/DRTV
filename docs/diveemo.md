# Diveemo transport and interoperability

## Assessment

The Fraunhofer publication [WO 2011/029797 A1](https://patentimages.storage.googleapis.com/15/dd/52/d62b1c390153a6/WO2011029797A1.pdf)
of 17 March 2011 describes a particular Diveemo multiplex in figures 5
and 6, the DRM signalling section and the receiver procedures in figure 7.
[EP 2476254 B1](https://patents.google.com/patent/EP2476254B1/en) belongs
to the same patent family. These are two sources for the same design.
The [IBC 2010 demonstration report](https://www.nab.org/xert/scitech/pdfs/rd101810.pdf)
gives operating examples.

The description supports construction of a candidate transmitter and an
independent test parser. Compatibility with the demonstration receiver
remains unverified. The publication offers several alternatives and
provides no known-good multiplex against which to test the choices below.
This study imposes no requirements on DRTV 001.

## Reference material

[Annex J](report.pdf#page=34) compares the signalling, failure behaviour
and framing costs of the illustrated scheme and DRTV 001. The
[DRM Consortium at NAB](https://www.drm.org/top-drm-highlights-at-the-nab-show/)
identified the preview receiver as a modified NewStar/UniWave unit.

The [IBC 2025 demonstration](https://www.drm.org/drm-your-connected-future-at-ibc-key-announcements/)
used VVC and xHE-AAC. In the [public playlist](https://vvcdemo.starwaves.com/bitstreams.json)
the [Mode E MP4](https://vvcdemo.starwaves.com/vvc_aac.mp4) contains
6,458 VVC pictures at 320 × 180 and approximately 24 frames/s (109.9 kbit/s)
plus AAC-LC stereo at 48 kHz (190.8 kbit/s). These values are from the
MP4 sample tables. The web copy cannot establish MSC framing or on-air
audio bitrate. An independent I/Q, MDI or complete RSCI recording is
still required.

## Recording search

The search uses SDC type 5 in synchronous stream mode, application domain
zero and identifier `0x5456`. Service labels and the number of configuration
octets may vary. [ETSI ES 201 980, clause 6.4.3.6](https://www.etsi.org/deliver/etsi_es/201900_201999/201980/04.03.01_60/es_201980v040301p.pdf)
defines the descriptor. FAC application 27 provides an additional indication
for a data service. Neither indicator establishes the contents of the MSC.

The archived samples examined included the [DRM test recordings](https://github.com/Drm-tools/drm-test-recordings)
and local I/Q, IF, MDI and RSCI files. Across three RFmondial I/Q recordings
from May 2011, all 863 decoded SDC blocks carried a synchronous application
with identifier `0x8001` and service label `PRBS (sync)`. The Qt DRM+
sample identified Radio Maria. The St Petersburg I/Q recording included
packet applications Slideshow and Journaline. The EBC sample identified
TDF DRM with Slideshow. No independent Diveemo multiplex was identified
in the valid signalling examined. Some recordings yielded no valid SDC
and some long recordings were sampled only in part.

Use the [signalling scanner](../tools/find_diveemo.py) with Python 3.9
or later on a demodulated recording. The bundled lab vector is a positive
control. The two Mode B DRTV vectors use `0x5254` and the earlier `0xffff`.

```sh
python3 -B tools/find_diveemo.py vectors/diveemo-lab.mdi vectors/rt-b.mdi vectors/xhe-b.mdi
```

The scanner checks the AF and SDC CRCs and accepts variable-length
configuration data following the identifier. It counts FAC 27 separately
for nine-octet FAC blocks. It scans contiguous CRC-protected AF 1.0 tag
packets up to 1 MiB, including packets embedded in a capture. It does
not demodulate I/Q, reassemble fragments or decode the media. A candidate
requires further inspection. An inconclusive result means no valid SDC
was found.

## Live transmission

[libdrtv 0.4.2](libdrtv.md#build-and-install) implements a candidate
Diveemo profile in [`<drtv/diveemo.hpp>`](../include/drtv/diveemo.hpp).
Build with `-DDRTV_DIVEEMO=ON` and a libavcodec installation providing
`libx264` and `aac`. Check `drtv::diveemo::available()` at runtime.
The transport and reader also build with the encoders disabled.

Use one synchronous data service with FAC value 27, DRM domain 0 and
the application bytes returned by `application_data()`. The two elementary
streams share one allocation. An audio-only DRM receiver needs a Diveemo
decoder to play this service. The [WSCS example](https://github.com/Drm-tools/wscs/blob/drtv-sync-video/examples/services-diveemo-live.xml)
uses Mode A at 20 kHz. From the WSCS root, after building `make drtv`,
run the following pipeline in a working directory where `dump.mdi` can
be written.

```sh
DRTV_PROFILE=diveemo examples/drtv-capture camera /dev/video0 default |
    mdigen/mdigen-drtv examples/diveemo.conf
```

### Library interface

The following names are in `drtv::diveemo`. Select `Profile{}` for five
2,749-byte fields per two seconds or `Profile{621, true}` for twenty
621-byte fields in Mode E. Match the field size to the SDC type 0
allocation. These are local test configurations.

* Construct `Live(profile, reserve_seconds)` with an even reserve from 0
  through 60 seconds. Use one capture thread and a common time origin.
  Call `picture(index, data, size)` with one contiguous 176 × 144 I420
  picture at 8 pictures/s and sample aspect ratio 12:11. Call
  `audio(index, data, count)` with up to 24,000 signed 16-bit mono PCM
  samples at 24 kHz. Indices count pictures and samples respectively.
  Retry the same input later if either call returns false.
* On the multiplex thread call `next()` once per logical frame, every
  400 ms in modes A–D or 100 ms in mode E. The first four seconds plus
  the reserve carry idle fields. A worker encodes each two-second interval.
  Missing input produces silence and repeated pictures or black. A missed
  deadline produces idle fields. Call `finish()` once at end of input and
  continue ticking to drain the last padded interval. Inspect `stats()`
  for missing input, omitted pictures and late intervals.
* For synchronous block processing, supply `Encoder::encode` with 16
  consecutive pictures and the exact PCM count returned by `samples()`
  before each call. Consume the PCM consecutively, including initial
  lookahead. The AAC encoder runs continuously at a target of 16 kbit/s
  and discards its priming packet once. Each interval carries 46 or 47
  audio units. Timestamps follow the sample count across intervals.
* Each closed AVC GOP starts with an IDR and repeated parameter sets.
  The encoder increases the quantizer and checks actual packed size,
  including the directory and field boundaries. At QP 51 it removes
  complete pictures from the end of the GOP until the audio and remaining
  video fit. The next interval starts independently.
* For compressed input, call `pack(units, field_bytes)` with complete
  Annex B pictures and raw AAC units in increasing presentation time
  (ties allowed). Supply full milliseconds. The wire carries the low 16
  bits. Feed each field to `Reader::feed`, using an empty field for an
  erasure. It returns complete CRC-checked units with wrapped timestamps.
  Call `Reader::finish()` before checking `errors()` at end of input.

The WSCS test `tests/diveemo-live.py` generates a moving pattern and tone.
In four seconds it recovers 32 pictures and 94 audio units in both modes.
Its optional Dream waveform loop checks the Mode A payload byte for byte
with the independent Python reader. This establishes local interoperability.
Compatibility with historical receivers remains unverified.

## Offline prototype

[tools/diveemo.py](../tools/diveemo.py) implements a tentative interpretation
of the published multiplex. It runs separately from libdrtv. The
[synthetic MDI vector](../vectors/diveemo-lab.mdi) contains eight seconds
of test pattern and a 997 Hz tone. It was generated locally. Historical
receiver compatibility remains unverified.

### Reproduce the test

From the repository root, use Python 3.9 or later and FFmpeg. Write the
outputs to a new directory.

```sh
mkdir -p build/diveemo
python3 -B tools/diveemo.py demux vectors/diveemo-lab.mdi build/diveemo/video.h264 build/diveemo/audio.aac
python3 -B tools/diveemo.py mux build/diveemo/remux.mdi build/diveemo/video.h264 build/diveemo/audio.aac
cmp vectors/diveemo-lab.mdi build/diveemo/remux.mdi
python3 -B tests/diveemo.py
```

For playback of the recovered elementary streams at the signalled cadence,
run the following commands. The MP4 remux uses the constant cadence and
the audio sample count. It does not measure loudspeaker or screen timing.

```sh
ffmpeg -r 8 -i build/diveemo/video.h264 -i build/diveemo/audio.aac -c copy -bsf:a aac_adtstoasc build/diveemo/demo.mp4
ffplay build/diveemo/demo.mp4
```

To run the [waveform test](../examples/diveemo.sh) on Linux, provide a
Dream binary supporting MDI input and raw profile M recording.

```sh
DREAM=/path/to/dream examples/diveemo.sh
```

Dream modulates the file as mode A, 20 kHz, with a 7 kHz real IF at
48 ksample/s. A separate Dream invocation demodulates the waveform.
The Python receiver extracts the media from the resulting raw RSCI
recording. Dream needs no Diveemo decoder for this test. No RF output
is selected. The script retains inputs, captures and logs in the printed
temporary directory.

The loop recovered all 64 AVC pictures and 189 AAC AUs. Both elementary
streams compared byte for byte and decoded with FFmpeg. The finite MDI
source may produce underrun messages once all 51 frames have been read.
The fixture has leading and trailing guard fields. The optional
`--guarded` switch bounds the check by the first and last runs of at
least three exact idle fields to exclude acquisition and end-of-file
artifacts. An interior erasure remains an error. Always compare against
the full source to detect missing endpoints. Without that switch the
parser reports errors across the configured capture.

### Wire assumptions

* A single data service occupies stream 0 with 2,749 octets per logical
  frame. The raw MDI file carries AF packets with a local service ID,
  FAC 27, SDC types 0, 1 and 5, and no transmitter clock. The application
  identifier is `0x5456` (ASCII `TV`) in DRM domain 0. The application
  uses version 0.0 without enhancement or additional FEC. Configuration
  sizes include the two block prefix octets. The type 5 entity is
  `1C 50 00 54 56 00 00 30 00 05 80 90 20 19 20 0C`.
* The input contract is AVC Annex B, one AUD per picture, first IDR with
  SPS and PPS, no reordering, 176 × 144, 4:3 at 8 frames/s, and 24 kHz
  mono AAC-LC with 1,024 samples per AU in single-block ADTS. The caller
  supplies this geometry and cadence. The mux does not parse the SPS to
  infer them. Stream 0 inside the application carries AVC and stream 1
  carries AAC without ADTS headers. Decoding restores ADTS.
* The synthetic AVC source uses x264 Constrained Baseline, three references
  and constrained intra prediction. Its POC type is 2 and its VUI is
  present. The test vector uses AAC-LC without SBR or PS.
* Timestamps start at zero on both tracks and wrap at 65,536 ms.
  The mux orders AUs by timestamp and admits two seconds at a time
  into five fields. This is a local scheduling rule for the test file.
  A block exceeding its allocation is rejected. Encoder priming is
  retained in the offline fixture. The live encoder applies the admission
  procedure above.
* Assume the CRC conventions of ES 201 980 Annex D, with polynomials
  `0x1D` and `0x1021`, MSB first, all-ones initial register and final
  complement. Stream 7 denotes zero padding. Residual space too small
  for an entry and one octet is zero-filled. Integrity checks on the
  header, entries and payload are independent.
* The receiver checks the exact lab configuration. It recovers subsequent
  valid entries by absolute offset after a damaged entry or payload.
  A gap in logical frame indices invalidates the pending AU. Recovery of
  a valid AU does not ensure the decoder still has the required references.

### Generate new test content

```sh
ffmpeg -f lavfi -i testsrc2=size=176x144:rate=8 -t 8 -pix_fmt yuv420p \
  -profile:v baseline -c:v libx264 -refs 3 -b:v 20k -maxrate 24k -bufsize 28k \
  -g 16 -bf 0 -x264-params 'aud=1:repeat-headers=1:constrained-intra=1:scenecut=0' -f h264 source.h264
ffmpeg -f lavfi -i sine=frequency=997:sample_rate=24000 -t 8 -ac 1 -c:a aac -b:a 12k -f adts source.aac
python3 -B tools/diveemo.py mux local.mdi source.h264 source.aac
```

## Local error recovery

The [regression test](../tests/diveemo.py) separately inverts a bit
in the first octet of each media directory entry and in the first
octet of the corresponding payload. For all 506 trials on the test
multiplex, the reader discarded exactly the affected AU and returned
the other 252 AUs byte for byte. The absolute start offset allows the
reader to resume despite an invalid preceding entry.

Erasing each of the 14 non-idle fields in turn removed 69 video and
193 audio AUs in aggregate. A spanning AU can be lost in more than
one trial. Thirteen erasures affected video. If presentation stops
at the first lost picture and resumes only at the next IDR, 140 of
the 208 picture positions in the affected two-second groups are
unavailable. The additional 71 positions illustrate the difference
between transport integrity and availability of reference pictures.
This is a conservative presentation rule. The test makes no claim
about concealment or the behaviour of historical receivers.

## Candidate multiplex

* Use one synchronous data stream. The signalling example suggests FAC
  application value 27 (decimal) and SDC entity type 5 with packet mode
  clear, application domain zero and application identifier `0x5456`.
  These values describe a historical proposal. Consult the
  [DRM data applications directory](https://www.etsi.org/deliver/etsi_ts/101900_101999/101968/01.04.01_60/ts_101968v010401p.pdf)
  for assignments. Keep this signalling confined to test vectors.
* Begin the application data with major and minor versions (2 and 3 bits),
  FEC and superframe indicators (1 bit each) and a 9-bit row count.
  Use version 0.0, both flags clear and zero rows for the first test.
  Follow with configuration blocks. Each starts with a 5-bit length,
  3-bit stream identifier, 3-bit content type and 5-bit codec number.
  Codec zero denotes AVC for type 0 and HE-AAC v2 for type 1. The AVC
  configuration specifies aspect ratio, width, height and quarter-frame/s
  cadence. Audio configuration indicates SBR, mode, rate and surround.
* Use 400 ms logical frames in DRM30 and 100 ms in DRM+. An early sentence
  reverses these durations. The later numerical examples agree with
  [ETSI ES 201 980](https://www.etsi.org/deliver/etsi_es/201900_201999/201980/04.03.01_60/es_201980v040301p.pdf).
  The first octet gives an enhancement flag and a seven-bit count of
  access units (AUs) beginning in this frame. The next octet checks the
  first. With enhancement and FEC disabled, the AU data follow immediately.
* Read the directory backwards from the frame end. The final nine octets
  describe the first AU starting in the frame. An AU spanning a frame
  boundary continues in the next data region without another start entry.
  In the figure 7 procedures, CAU denotes a **carry-on AU**. Several
  virtual streams can share the data region.

| Entry bits in transmission order | Meaning |
| --- | --- |
| 3 + 1 + 12 | Stream number, video intra-picture flag and AU start offset in octets from frame start |
| 16 + 16 | AU length in octets and timestamp |
| 16 + 8 | CRC over the complete AU and CRC over the preceding eight entry octets |

The suggested millisecond clock wraps every 65.536 s. Figure 6 describes
optional Reed–Solomon protection and virtual interleaving over one logical
frame or a transmission superframe of three or four logical frames.

## Evidence needed for interoperability

Obtain an original MDI recording or the complete FAC, SDC and decoded MSC
from a known Diveemo transmission. Retain at least 70 s to include a
timestamp wrap and record the receiver software version. Confirm the
actual version, identifiers, configuration length convention, padding,
CRC polynomials, initial register values, reflection and final masks.
Determine AVC NAL framing, parameter-set repetition, audio AU framing,
timestamp origin and how clock recovery starts at a late join. Check
where a protected service signals the row count. The text mentions both
SDC type 14 and the application data of type 5.

First reproduce the reference frame bytes with FEC disabled. Exercise
continuations, a lost directory entry, timestamp wrap and late acquisition.
Then check both directions with independent equipment, decoding a legacy
multiplex and presenting a newly generated multiplex to the legacy player.
A local encoder and decoder may agree on an interpretation absent from
deployed receivers.

## Implications for DRTV

For 20 video pictures over five active DRM30 frames, the illustrated
Diveemo syntax would use 190 octets for frame headers and video entries
alone. DRTV uses 80 octets of headers and 40 of picture lengths. This
comparison excludes audio, fill, FEC and extensions. The two designs
also protect different units. Loss of one active DRTV field suppresses
the whole two-second sequence, as measured in Annex H.4.

The [recovery study](recovery.md) compares AU checks, field checks and
repair fields using the original DRTV picture and audio allocations.
The test sources, codecs and cadences differ from the Diveemo prototype.
A direct comparison of reception quality would require matched conditions.
