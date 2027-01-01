# Transport of Ginga applications over Digital Radio Mondiale

Rafael Diniz, January 2027. Individual proposal for discussion. The proposed
DRM application identifier 0x4749 (GI) is for coordinated trials only.
The separate DRTV proposal uses 0x5254 (RT). Neither is assigned.

[Read the proposal (PDF)](main.pdf) · [LaTeX source](main.tex) · [Registration proposal](../ginga-application-request.md)

## Live video and Journaline

Clauses 7 and 8 propose an optional presentation of DRTV video with Ginga
graphics and access to native Journaline pages. Table 6 gives a combined
signalling example. The four captures below test the Ginga transport alone.
[DRTV annex K](../report.pdf#page=36) quantifies the capacity reserved
for the shared packet stream.

## Source and build

The LaTeX source revises the transport provisions of the [2019 PUC-Rio
report](https://www.maxwell.vrac.puc-rio.br/60948/60948.PDF) by Rafael Diniz,
Álan L. V. Guedes and Sergio Colcher. The original source file main.tex
dated 12 June 2019 has SHA-256
b7d93a8277e923df3e641e385d031f84c82a14d0d1d285518cc7478e3e22ab80.
The earlier [arXiv edition](https://arxiv.org/abs/1811.04193) remains available.
This revision is a separate document.

Run `make` with GNU Make and pdfLaTeX to produce main.pdf. Run
`python3 -B verify.py` with Python 3.9 or later to verify the four MDI
captures offline. No hardware, network, player or external Python package
is required. The checker reads broadcast data without launching the applications.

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
