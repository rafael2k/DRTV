# DRTV compact transport, version 2

These packet-mode experiments use the archived Dream receiver at
`archive/drtv-packet-20261230`. For DRTV 001 V1.0.0 see the
[synchronous profile and validation procedure](synchronous.md).

## Scope

This extension specifies the encapsulation of a two-second closed video
sequence in a dedicated DRM packet stream. The stream shall use packet
identifier zero and a data field of 121 octets. The existing audio
association, 90 kHz clock, packet continuity and idle data unit apply.
The application identifier 0xffff remains reserved for laboratory use.

## Sequence syntax

A sequence shall comprise N picture positions in display order. N shall be 16,
20, 25, 30, 50 or 60. The first access unit shall include the required
parameter sets and an IDR picture. All access units shall use Annex B
byte stream syntax. Picture reordering and prediction across sequence
boundaries are prohibited. The HEVC binding uses Main profile, 8-bit
4:2:0. The VVC binding uses 8-bit or 10-bit 4:2:0. The maximum display
raster is 960 × 576 samples.

The sequence payload shall begin with N unsigned 16-bit lengths in network
byte order, followed by the coded access units in the same order. Each
positive length shall count all octets of one complete access unit.
For HEVC only, a contiguous suffix of zero lengths shall indicate omitted
pictures. The first length shall be positive. No access unit shall follow
a zero length. All VVC lengths shall be positive. The
payload length L shall equal 2N plus the sum of the lengths and shall
not exceed 65 535 octets.

## Fragment header

Each data unit shall comprise the following header followed by 1 to 952
consecutive payload octets. Multioctet fields use network byte order.

| Octet | Length | Field | Value |
|---:|---:|---|---|
| 0 | 1 | Version, coding, random access, discontinuity | 0x2B for HEVC or 0x23 for VVC |
| 1 | 1 | Epoch | Interval index plus one, modulo 256 |
| 2 | 2 | N | Number of picture positions |
| 4 | 4 | Presentation offset | 180 000 ticks |
| 8 | 2 | L | Sequence payload length |
| 10 | 2 | Fragment offset | Zero-based octet offset in the payload |
| 12 | 4 | CRC | CRC-32/ISO-HDLC over the entire payload including the directory |

The high nibble of octet 0 identifies version 2. Bits 3 and 2 identify
VVC (00), the reserved AV2 binding (01), HEVC (10) or a reserved value
(11). Bits 1 and 0 shall both be set. A receiver shall discard unsupported
bindings. A version 1 VVC receiver requires the per-picture format.

Fragments shall be contiguous in ascending order. All fragments except
the final fragment shall convey 952 payload octets. Header fields other
than the offset shall remain constant. The receiver shall verify the
header, directory, length and CRC before releasing any picture. Loss of
a fragment invalidates the entire two-second sequence. Reception may
resume at the next complete sequence.

## Timing and capacity

Let T be the programme time of the logical frame carrying the first
packet of fragment zero. The presentation time of picture i, starting at
zero, shall be T + 180000 + i × (180000 / N) ticks. Audio shall follow
the same timeline. The extra transmitter reserve does not change this
offset.

A fragment containing D payload octets requires ceil((16 + D) / 121)
packets. The transmitter shall admit a sequence only if the sum of the
fragment packet counts fits the assigned interval. For 16 packets in each
of five DRM30 frames, the maximum payload is 9 520 octets. At 10 pictures
per second the directory occupies 40 octets, leaving 9 480 video octets
or 37.92 kbit/s. Mode E in Dream retains two guard frames. Unused slots
carry idle data units.

## HEVC capacity overrun

If the complete sequence exceeds the packet budget or the payload length
limit, the transmitter may retain the longest prefix of complete access
units that fits both limits. It shall retain N directory entries, set the
omitted lengths to zero and recalculate L and the CRC over the resulting
directory and retained data. It shall not send a partial access unit.
If the initial IDR and directory cannot fit, it shall send idle data units
for this interval.

The receiver shall retain the picture period 180000 / N and display the
last coded picture until the next interval. Omitted positions shall not
advance the next random access point or alter audio timing. The receiver
shall reject a missing first picture or an interior gap. Existing receivers
that require positive lengths throughout discard the shortened interval
and resume at the next complete sequence.
