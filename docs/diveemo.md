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

The Fraunhofer IIS ContentServer distributions 6.5.4.30155 (2017) and
7.4.1.33713 (2019) contain identical Diveemo help pages and identical
\`drm_video\` application definitions. Both specify stream mode, domain DRM,
FAC application 27 and application type 21590 (\`0x5456\`). Their historical
\`drtv\` utility is unrelated to this repository. The respective manuals
(pp. 342–345 and 373–376) describe single-track AVC Baseline video plus
one AAC track in MP4. They recommend QCIF at up to 8 frames/s with a
20 kbit/s video target and 12 kbit/s audio. Import requirements include
constrained intra prediction, three reference frames, picture order count
type 0 and no VUI. These properties describe the ContentServer input.

The [IBC 2025 demonstration](https://www.drm.org/drm-your-connected-future-at-ibc-key-announcements/)
used VVC and xHE-AAC. In the [public playlist](https://vvcdemo.starwaves.com/bitstreams.json)
the [Mode E MP4](https://vvcdemo.starwaves.com/vvc_aac.mp4) contains
6,458 VVC pictures at 320 × 180 and approximately 24 frames/s (109.9 kbit/s)
plus AAC-LC stereo at 48 kHz (190.8 kbit/s). These values are from the
MP4 sample tables. The web copy cannot establish MSC framing or on-air
audio bitrate. An independent I/Q, MDI or complete RSCI recording is
still required.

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

A useful follow-up would compare per-AU checks and extra protection of
the directory and random access picture under burst loss. Measure
decodable presentation time, signalling cost and acquisition delay at
equal allocation. Retain native DRM audio so that an audio receiver
can reproduce the programme independently.
