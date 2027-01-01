# Request for a DRM application identifier for Digital Radio TV Broadcast

Draft for review by Rafael Diniz. No application has been submitted.

**To** DRM Project Office, applications@drm.org

**Subject** Inclusion of Digital Radio TV Broadcast in ETSI TS 101 968

Dear members of the DRM Technical Committee,

I request the inclusion of Digital Radio TV Broadcast (DRTV) as an openly
specified data application under clause 4.1 of
[ETSI TS 101 968 V1.4.1](https://www.etsi.org/deliver/etsi_ts/101900_101999/101968/01.04.01_60/ts_101968v010401p.pdf).
Please assign one 16-bit user application identifier in DRM application
domain 0. The suggested value is `0x5254` (ASCII `RT`), subject to your review of
current assignments and pending requests. Any available value in the
public range would meet the requirement.

DRTV carries progressive video associated with a DRM audio programme in
robustness modes A, B and E. A receiver may reproduce the audio alone.
A receiver supporting DRTV selects the corresponding synchronous stream
by the service Short ID and presents the decoded pictures in relation to
the programme audio. Both H.265 and H.266 use the same application
identifier. The video field distinguishes the two coding formats.

## Proposed signalling

The FAC identifies an audio service. No standalone FAC application
identifier is requested. SDC entity type 0 specifies the lengths of the
MSC streams. Type 9 describes the native DRM audio component. The
associated type 5 entity, defined in clause 6.4.3.6 of
[ETSI ES 201 980 V4.3.1](https://www.etsi.org/deliver/etsi_es/201900_201999/201980/04.03.01_60/es_201980v040301p.pdf),
has the following fields.

| Field | Width in bits | Value |
|---|---:|---|
| Short ID | 2 | Same as the audio component |
| Stream ID | 2 | Video stream, distinct from the audio stream |
| Packet mode indicator | 1 | 0, synchronous stream |
| Reserved | 3 | 000 |
| Enhancement flag | 1 | 0 |
| Application domain | 3 | 000, DRM |
| Application data | 16 or 48 | Assigned application identifier, most significant octet first, optionally followed by content role and language |

For the base form the length field is 3. With version 0, Short ID 0, Stream ID 1 and
assigned octets HH and LL, the complete entity is `06 51 00 HH LL`.
The proposed test descriptor is `06 51 00 52 54`.

The [optional sign language indication](synchronous.md#optional-sign-language-indication) uses the same
identifier. The length field is 7. Role `01` and the three lowercase ASCII
letters of the ISO 639-3 code follow the identifier. For Libras (`bzs`)
the proposed test descriptor is `0E 51 00 52 54 01 62 7A 73`.

The original Annex H.9
recordings retain `FF FF` for replay. Neither test value conveys an
assignment. The separate [Ginga request](ginga-application-request.md)
concerns packet-mode applications and requests no additional video ID.

## Public specification and evidence

[DRTV 001 V1.0.0](https://github.com/rafael2k/DRTV/blob/main/docs/report.pdf)
defines signalling in clause 4, syntax in clause 5, allocation in clause 6,
timing in clause 7 and receiver behaviour in clause 8. Annex H reports
the trials. [Test vectors and verification procedures](https://github.com/rafael2k/DRTV/tree/main/tools/interop)
are available with the source code. The request is made in an individual
capacity. No institutional endorsement is claimed.

Please circulate this proposal for member comment under clause 4.1 and
advise me of any additional information required for consideration.

Yours sincerely,

Rafael Diniz
