# Brazilian Contributions to Digital Radio Mondiale
## Ginga and Digital Radio TV

Rafael Diniz · January 2027 · English · Draft for review

[Read the six-page paper](main.pdf) · [LaTeX source](main.tex) · [Project overview](../README.md)

Run `make` in this directory with GNU Make and pdfLaTeX to rebuild the paper. The two illustrations
in figures/ are unmodified GingaF displays captured after receiving the DRM
school notice and event agenda examples. The applications use Portuguese
because they illustrate a local service in Brazil.

### Reproducing the results

Use Python 3.9 or later from this directory. The scripts need no radio,
network, application player or third-party Python packages.

- Run `python3 -B join_times.py` to check Table 1. The underlying Ginga verifier
  first validates the recording fixtures, then the script starts a fresh
  reassembly at every distinct frame position in a cycle. With four packets
  per frame, a cycle of P packets has P/gcd(P, 4) possible starts. The three
  cycles have 7, 17 and 39 starts respectively. Only complete
  groups following reception of a valid directory contribute to the result.
  The timer includes the final logical frame. These are elapsed times on the
  multiplex timeline, not a measure of computer performance or acquisition
  of an RF signal.
- Run `python3 -B make_plot.py` to regenerate `interview.csv` for Figure 3.
  Each entry is 8 times the measured number of coded picture bytes divided by
  2,000, in kbit/s. The last row supplies the right edge of the final bar.
  The horizontal line is the calculated limit from DRTV 001, Annex K.

The [Ginga recordings](../docs/ginga/vectors/) and [video measurements](../results/synchronous-quality.csv)
come from [revision 4acc0f9](https://github.com/rafael2k/DRTV/tree/4acc0f9422a56c337a0551139c83d1a85967fcf5).
See the [Ginga report](../docs/ginga/main.pdf) and the [DRTV specification](../docs/report.pdf)
for the transport details. The earlier Ginga prototype described
in the opening paragraph is from the author's 2015 NCL examples.

OpenAI Codex assisted with research, drafting, preparation of the figures and
analysis of the recorded multiplexes. This article is a draft for review.
