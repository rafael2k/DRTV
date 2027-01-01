#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build both DRTV publications and test the self-contained arXiv source ZIP."""
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
ARXIV = ROOT / 'arxiv'
SOURCE = ARXIV / 'source'
FILES = ('main.tex', 'camera.png', 'drm30.png', 'hevc.png', 'spectrum.csv', 'sync.png')


def normative(text):
    start = text.index(r'\section{Service organization')
    end = text.index(r'\annex{informative}', start)
    return re.sub(r'\\setlength\{\\parskip\}\{\d+pt\}', '', text[start:end])


def compile_pdf(folder, name, out):
    out.mkdir()
    for _ in range(3):
        build = subprocess.run(
            ['pdflatex', '-interaction=nonstopmode', '-halt-on-error', '-no-shell-escape',
             f'-output-directory={out}', name + '.tex'], cwd=folder, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, errors='replace')
        if build.returncode:
            raise RuntimeError(build.stdout[-2000:])
    issues = [line for line in (out / (name + '.log')).read_text().splitlines()
              if ('Warning:' in line or 'Overfull' in line)
              and 'epstopdf Warning: Shell escape feature is not enabled' not in line]
    if issues:
        raise RuntimeError('\n'.join(issues))
    pdf = out / (name + '.pdf')
    fonts = subprocess.check_output(['pdffonts', pdf], text=True).splitlines()[2:]
    if not fonts or any(line.split()[-5] != 'yes' for line in fonts):
        raise RuntimeError(f'Check font embedding in {name}')
    info = subprocess.check_output(['pdfinfo', pdf], text=True)
    fields = dict(line.split(':', 1) for line in info.splitlines() if ':' in line)
    print(name, fields['Pages'].strip(), 'pages,', len(fonts), 'embedded fonts')
    return pdf, {k: v.strip() for k, v in fields.items()}


def metadata(text, fields):
    abstract = text.split(r'\begin{abstract}')[1].split(r'\end{abstract}')[0].strip()
    abstract = abstract.replace('~', ' ').replace(r'\times', ' by ').replace('$', '')
    if not abstract.isascii() or '\\' in abstract or len(abstract) > 1920:
        raise ValueError('Check abstract formatting and length')
    figures = text.count(r'\fig{')
    edition = re.search(r'DRTV 001 V[0-9.]+', text).group()
    return f"""Title
{fields['Title']}

Author
{fields['Author']}

Suggested primary category
cs.MM (Multimedia)

Abstract
{abstract}

Comments
{fields['Pages']} pages, {figures} figures. Includes the {edition} transport specification, receiver implementation and measurements. Code and data at https://github.com/rafael2k/DRTV
"""


def build(work):
    text = (SOURCE / 'main.tex').read_text()
    report = ROOT / 'docs'
    if normative(text) != normative((report / 'report.tex').read_text()):
        raise ValueError('Normative clauses differ between publications')
    for asset, original in [('spectrum.csv', ROOT / 'results/spectrum.csv'),
                            ('hevc.png', report / 'images/drtv-4.png')]:
        if (SOURCE / asset).read_bytes() != original.read_bytes():
            raise ValueError(f'Stale arXiv asset {asset}')
    archive = work / 'DRTV-arXiv.zip'
    with ZipFile(archive, 'w') as package:
        for name in FILES:
            entry = ZipInfo(name, (2027, 1, 1, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            package.writestr(entry, (SOURCE / name).read_bytes(), ZIP_DEFLATED)
    with ZipFile(archive) as package:
        package.extractall(work / 'source')
    preprint, info = compile_pdf(work / 'source', 'main', work / 'paper')
    spec, _ = compile_pdf(report, 'report', work / 'spec')
    submission = metadata(text, info)
    shutil.copyfile(spec, report / 'report.pdf')
    shutil.copyfile(preprint, ARXIV / 'DRTV-preprint.pdf')
    shutil.copyfile(archive, ARXIV / archive.name)
    (ARXIV / 'metadata.txt').write_text(submission)


if __name__ == '__main__':
    os.environ.update(LC_ALL='C', TZ='UTC')
    os.environ.setdefault('SOURCE_DATE_EPOCH', '1798761600')
    with TemporaryDirectory() as temporary:
        build(Path(temporary))
