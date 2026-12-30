# Radio-compatible synchronous video profile

## Service signalling

The FAC shall identify an audio service. SDC type 0 shall describe two
streams with equal error protection. Type 9 shall describe native DRM
audio on stream 0. Type 5 shall associate stream 1 with the same Short ID.
Its packet mode indicator, reserved bits, enhancement flag and application
domain shall be zero. The two application octets are `FF FF` for laboratory
interoperability pending assignment. With Short ID zero and version zero,
the complete type 5 entity is `06 51 00 FF FF`. The two streams shall have
distinct stream IDs. Audio decoding shall be independent of video reception.

See [ETSI ES 201 980 §6.4.3.6 and Annex M](https://www.etsi.org/deliver/etsi_es/201900_201999/201980/04.03.01_60/es_201980v040301p.pdf)
and [ETSI TS 101 968 §5.1.1](https://www.etsi.org/deliver/etsi_ts/101900_101999/101968/01.04.01_60/ts_101968v010401p.pdf).

## Video stream

The stream field occupies a fixed number B of octets per logical frame.
Each two-second transmission interval comprises five logical frames in
modes A and B or twenty in mode E. The first active field starts at the
beginning of the interval. Each active field shall contain the following
header in network byte order, immediately followed by up to B − 16 octets
of the interval payload. A field without data shall contain only zeroes.

| Offset | Octets | Meaning |
|---:|---:|---|
| 0 | 1 | `2B` for HEVC or `23` for VVC |
| 1 | 1 | Presentation interval number modulo 256 |
| 2 | 2 | Nominal picture count N, one of 16, 20, 25, 30, 50, 60 |
| 4 | 4 | Presentation delay from the start of the first field, 180000 ticks at 90 kHz |
| 8 | 2 | Total interval payload length L, including the directory |
| 10 | 2 | Offset of this fragment in the payload, starting at zero |
| 12 | 4 | CRC-32/ISO-HDLC over exactly L payload octets |

The fragment offset increases by B − 16 in consecutive active fields.
The final fragment shall be followed by zeroes to the field boundary.
The interval payload starts with N unsigned 16-bit big-endian picture
lengths, followed by the corresponding access units in display order.
Their total length shall equal L − 2N. The first unit is independently
decodable. Only HEVC permits a suffix of zero lengths, extending the last
coded picture to the end of the interval. Picture i has presentation offset
180000 + i × 180000/N ticks from the first logical frame, starting at i = 0.

A receiver shall discard incomplete or inconsistent intervals, including
those failing the length, padding, directory or CRC checks. It shall be
able to restart at a subsequent offset-zero field without interrupting
the associated audio.

## Implemented allocations

Dream reserves the last two fields of each Mode E interval as a scheduling
margin. Modes A and B use all five fields. Capacities include the directory
and exclude the repeated header. These examples use level 1 protection,
64-QAM for DRM30 and 16-QAM for DRM+.

| Mode | MSC bytes/frame | Audio bytes/frame | B | Bytes per two seconds |
|---|---:|---:|---:|---:|
| A, 20 kHz | 2749 | 657 | 2092 | 10380 |
| B, 20 kHz | 2145 | 657 | 1488 | 7360 |
| B, 10 kHz | 1048 | 411 | 637 | 3105 |
| E, 100 kHz | 1530 | 131 | 1399 | 24894 |
| E, 100 kHz, xHE-AAC | 1530 | 140 | 1390 | 24732 |

## Local verification

Dream encoded a four-second 160 × 120, 8 fps HEVC test pattern with a
997 Hz audio tone. The Mode E test used 16-QAM and protection level 1.
The Debian amd64 Dream 2.4.0pre23 receiver and the synchronous receiver
decoded identical PCM byte streams from each I/Q recording. Both reported
zero audio errors. The new receiver also recovered two 16-picture intervals.

| Mode E codec | PCM rate | Decoded PCM bytes per receiver |
|---|---:|---:|
| AAC-LC | 24 kHz | 1,036,800 |
| xHE-AAC | 48 kHz | 2,015,232 |

For DRM30, the same source was modulated at 7 kHz IF and sampled at
48 kHz in modes A and B at 20 kHz with HE-AAC. In each mode the two
receivers produced identical PCM. The receiver's RSCI profile M output
contained two complete video intervals with correct CRCs. Independent
HEVC decoding yielded 32 pictures per mode. FDK reported AAC CRC errors
during acquisition in logical frames 9 and 10. For each mode, all 270
audio units in logical frames 11 through 37 passed before the file ended.
These tests used local files and no RF channel.
