# Digital Radio TV Broadcast for Digital Radio Mondiale

Rafael Diniz · DRTV 001 V1.0.0

* [Preprint](DRTV-preprint.pdf) compiled from the [source archive](DRTV-arXiv.zip)
* [Title, author, abstract and suggested category](metadata.txt)
* [Technical specification](../docs/report.pdf) with the same normative clauses

For an [arXiv TeX submission](https://info.arxiv.org/help/submit_tex.html),
upload the source archive, select `main.tex` with pdfLaTeX and review the
generated PDF. The archive contains four PNG figures and the spectrum
data used by PGFPlots. References appear in the manuscript. The author
selects the distribution licence and confirms the submission.

## Rebuild

From the repository root run `python3 scripts/build-paper.py` with Python
3, TeX Live including the additional fonts, PGFPlots and LaTeX packages,
and Poppler utilities installed. The script compares the normative text,
extracts the ZIP in an empty directory, compiles each document three
times, checks the logs and embedded fonts, and updates the metadata.
Run `python3 -B tools/check_xhe.py` with FFprobe for the Annex H.9 checks.
