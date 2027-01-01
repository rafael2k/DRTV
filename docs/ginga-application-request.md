# Ginga over Digital Radio Mondiale

Proposed openly specified data application by Rafael Diniz. Draft for review.

## Request for the DRM Project Office

Please register Ginga in DRM application domain 0 under ETSI TS 101 968,
clause 4.1 and table 3. I propose the 16-bit identifier `0x4749` (ASCII
`GI`) for Ginga-NCL and Ginga-HTML5 over MOT. This value is tentative
pending allocation. Please check the register and pending requests and
assign another value in the openly specified range if required.

A station can deliver an offline interactive programme guide, a local notice or an educational application with its audio, or offer it as a stand-alone data service. A receiver can identify the application before acquiring files, join a running broadcast and offer the application to a compatible player. No return channel is required.

## Proposed signalling

Use SDC data entity type 5 in ETSI ES 201 980. The following fields specify the proposed baseline.

| Field | Value or rule |
| --- | --- |
| Short ID | Short ID of the associated audio or stand-alone data service |
| Stream ID | MSC packet stream carrying the application |
| Packet mode and data unit indicators | Both set to 1 |
| Packet ID | Two-bit ID assigned within that stream |
| Enhancement flag | 0 for this baseline |
| Application domain | 0 (DRM) |
| Packet length | Eight-bit payload length selected by the multiplex, excluding header and CRC |
| User application identifier | 16 bits, most significant byte first, proposed `0x4749` |
| Additional application data | Zero bytes |
| Reserved fields | Zero |

Use FAC data application value 0 for a stand-alone data service, leaving identification to SDC. In normal operation retain the programme type for an associated application. Warning signalling takes precedence under ES 201 980, clause 6.3.4. No new FAC value or broadcast service identifier is requested. The broadcaster assigns its ordinary 24-bit service identifier independently.

Two example type 5 entities, including their two-byte headers and using short ID 0, packet ID 0 and version 0, are shown below.

| Use | Stream | Payload | Hexadecimal bytes |
| --- | --- | --- | --- |
| Stand-alone station card | 0 | 128 | `08 50 C0 80 47 49` |
| Programme guide alongside audio | 1 | 65 | `08 51 C0 41 47 49` |

## Transport and presentation

Please confirm adoption of the MOT mapping in TS 101 968 clause 5.2 for this DRM-domain application. Clause 6.2.4 addresses MOT applications in the DAB domain. This proposal requests a DRM-domain entry with an explicit reference to that transport mapping.

1. Carry one complete MOT MSC data group per asynchronous DRM data unit. Use the standard packet framing and CRC, with the data group CRC enabled. Send an uncompressed MOT directory (group type 6) and object bodies (type 4) using ETSI EN 301 234.
2. Use one directory per application version. Repeat it at each carousel boundary for late listeners. Preserve transport IDs across identical repeats. Allocate a new directory ID on a change and new object IDs for changed bodies.
3. Set the DirectoryIndex parameter (`0x22`) to profile byte 1 followed
   by a relative entry path. Profile 1 designates the full receiver in
   the [radio proposal](https://arxiv.org/abs/1811.04193). Include one
   unambiguous entry for this profile. Use unique, case-sensitive relative
   ContentNames, slash-separated ASCII paths and UTF-8 text. Include all
   referenced documents and local resources, including NCLua scripts.
4. Identify the presentation language by the entry suffix. Use `.ncl`
   for Ginga-NCL and `.html` for Ginga-HTML5. The proposed baseline
   uses `main.ncl` or `index.html`. Neither the language nor the document
   version changes the application identifier. A receiver without the
   required runtime should report this and continue programme audio.
5. Reject absolute paths, traversal, ambiguous names and invalid groups. Bound storage and keep services and directory versions separate. Resolve references within the received application. Offer the entry point after all required files are complete. Require explicit user action before running received content. CRCs detect transmission errors and provide no sender authentication.

## Presentation languages

[ABNT NBR 25608:2025](https://forumsbtvd.org.br/normas-e-guias-operacionais-da-tv-3-0/)
and the [Fórum SBTVD TV 3.0 application coding guidelines](https://forumsbtvd.org.br/wp-content/uploads/2026/10/SBTVD-TV3.0-OG-08-Application-Coding.pdf)
describe Ginga-NCL with NCL 4.0 in Annex A and Ginga-HTML5 in Annex B.
This radio profile carries self-contained applications for these engines.
It also permits earlier NCL documents, including ITU-T H.761 material.
It specifies the DRM transport separately and requires no TV 3.0 bootstrap
service, television application catalogue or TV WebServices.
The earlier PUC-Rio test value `0x0001` is retained only for NCL replay.

## Specification and test material

The [transport proposal](ginga/main.pdf) specifies the signalling, directory and receiver behaviour. The [source and verification instructions](ginga/) include four MDI captures and the original application files.

The optional presentation in clauses 7 and 8 uses separate type 5 entities for DRTV and Journaline. It leaves the Ginga application identifier and MOT directory unchanged. Neither the Ginga descriptor nor a carousel update signals an emergency.

## Implementation evidence

The [WSCS examples](https://github.com/Drm-tools/wscs/tree/ginga-mot/examples)
include an NCL 4.0 school notice, an HTML5 agenda and earlier NCLua
applications. The [Dream receiver](https://github.com/Drm-tools/dream/tree/drtv-sync-video)
uses the MOT entry path to select a player after listener confirmation.
These examples exercise the radio mapping and selected language features.
They do not establish TV 3.0 receiver conformance.

In an earlier DRM+ bench test with the PUC-Rio identifier, WSCS sent live MDI to Dream TX. A LimeSDR Mini fed a dummy load and an Airspy HF+ received the signal for Dream RX. Dream recovered the guide's two files byte for byte. TeleMidia Ginga and GingaF v0.5.0 both displayed the guide and changed pages with the arrow keys. GingaF also rendered a separate text notice. These tests exercise the proposed transport and example content. They do not establish full H.761 conformance.

This is an individual submission. No organisational endorsement is claimed.

- [WSCS examples at the tested revision](https://github.com/Drm-tools/wscs/tree/20c86d5eda2c1d2759ef7c4e69a6cc35d7222581/examples) and [Mode E support](https://github.com/Drm-tools/wscs/pull/7)
- [Dream receiver](https://github.com/Drm-tools/dream/pull/117) and [Mode E support](https://github.com/Drm-tools/dream/pull/106)
- [Earlier PUC-Rio research](https://www.maxwell.vrac.puc-rio.br/25343/25343.PDF#page=41)
- [ETSI TS 101 968 V1.4.1](https://www.etsi.org/deliver/etsi_ts/101900_101999/101968/01.04.01_60/ts_101968v010401p.pdf) clauses 4, 5.2 and 6
- [ETSI ES 201 980 V4.3.1](https://www.etsi.org/deliver/etsi_es/201900_201999/201980/04.03.01_60/es_201980v040301p.pdf) clauses 6.3, 6.4 and 6.6
- [ETSI EN 301 234 V2.1.1](https://www.etsi.org/deliver/etsi_en/301200_301299/301234/02.01.01_60/en_301234v020101p.pdf)
- [ITU-T H.761](https://www.itu.int/rec/T-REC-H.761/en)
