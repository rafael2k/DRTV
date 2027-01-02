# Transport of Ginga applications over Digital Radio Mondiale

Rafael Diniz, January 2027. Technical proposal. The proposed
DRM application identifier 0x4749 (GI) is provisional and used for coordinated tests.
The separate DRTV proposal uses 0x5254 (RT). Neither is assigned.

[Read the proposal (PDF)](main.pdf) · [LaTeX source](main.tex) · [Registration proposal](../ginga-application-request.md)

The proposal specifies the service and component signalling, the MOT
directory and entry document, the receiver rules and optional presentation
facilities. Clauses 9 to 12 evaluate the acquisition rules of clause 4
using the programme-associated multiplexes of clause 6.

## Live video and Journaline

Clauses 7 and 8 propose an optional presentation of DRTV video with Ginga
graphics and access to native Journaline pages. Table 6 gives a combined
signalling example. The four captures below test the Ginga transport alone.
[DRTV annex K](../report.pdf#page=37) quantifies the capacity reserved
for the shared packet stream.

## Source and build

Rafael Diniz is the sole author of this proposal. It builds on the original
mapping by Rafael Diniz, Álan L. V. Guedes and Sergio Colcher in their
[2019 PUC-Rio report](https://www.maxwell.vrac.puc-rio.br/60948/60948.PDF)
and [arXiv:1811.04193v2](https://arxiv.org/abs/1811.04193v2).
The original PUC-Rio LaTeX file dated 12 June 2019 has SHA-256
`b7d93a8277e923df3e641e385d031f84c82a14d0d1d285518cc7478e3e22ab80`.

Run `make` here with pdfLaTeX, TikZ and PGFPlots. The PDF uses the two
GingaF screenshots under images/ and the recorded distribution in
analysis/guide.csv. Typesetting requires no access to the radio or network.

## Examples

| MDI capture | WSCS configuration | Application directory |
| --- | --- | --- |
| card.mdi | services-ginga.xml | ginga |
| notice.mdi | services-ginga-notice.xml | ginga-notice |
| html.mdi | services-ginga-html.xml | ginga-html |
| mode-e.mdi | services-ginga-mode-e.xml | ginga-guide |

The vectors directory contains captures at the multiplex interface, before
RF modulation, with the original application files and example configurations.
The notice uses NCL 4.0 and the agenda uses HTML5. The card and guide illustrate
earlier NCL applications. The checker skips the first frame and recovers a
complete carousel from each capture. It checks the signalling, CRCs,
directory and recovered object contents. Expect 1327, 594, 863 and 1949
object body octets respectively. This test does not measure RF performance,
decode the audio or certify a TV 3.0 implementation.

## Reproduce the acquisition measurements

With Bash and Python 3.9 or later, run `make check`. It verifies the
recordings, compares reassembly with the independent packet schedule and
checks the data in [tables 7 and 8](analysis/acquisition.csv) and
[figure 3](analysis/guide.csv). Run `python3 -B verify.py` for the
four application checks alone.

For the additional Dream test run `make check DREAM=/path/to/dream`.
Use a C++17 compiler, the FFTW3 development library and
[Dream revision 91834e70](https://github.com/Drm-tools/dream/tree/91834e70e955d26d7e1af9ef424ac50aaf4a2aa3).
The test feeds complete data units to a fresh Ginga decoder in each case.
It compares the first complete result with the expected logical frame,
entry path, filenames and original contents. The expected result is
`566 trials, 0 timing mismatches`.

The CSV numbers starting frames from zero. An erasure offset of −1 denotes
an intact recording. Other offsets count frames from entry, beginning at
zero. Multiply the frame counts for restart, directory-first collection and
early collection by `frame_ms` to obtain milliseconds. Dream is checked
against early collection. These are replay times at the multiplex interface.
They exclude tuning, RF channel decoding and player startup.
