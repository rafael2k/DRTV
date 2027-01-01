#!/usr/bin/env python3
"""Check Ginga table 6 and DRTV annex K against the recorded interval sizes."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def descriptor(stream, identifier, packet=None, domain=0, extra=b''):
    """SDC type 5, short ID 0, version 0, enhancement flag clear."""
    params = bytes([domain]) if packet is None else bytes([0xc0 | packet << 4 | domain, 121])
    body = params + identifier.to_bytes(2, 'big') + extra
    return bytes([len(body) << 1, 0x50 | stream]) + body


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify():
    ginga = (ROOT / 'docs/ginga/main.tex').read_text()
    table = ginga.split('Example of one service with three associated data applications')[1]
    for entity in (descriptor(1, 0x5254), descriptor(2, 0x4749, 0),
                   descriptor(2, 0x44a, 1, 1, b'\0\0')):
        text = entity.hex(' ').upper()
        require(text in table, text)
        print(text)

    with (ROOT / 'results/synchronous-quality.csv').open(newline='') as f:
        data = list(csv.DictReader(f))
    annexes = []
    for path in ('docs/report.tex', 'arxiv/source/main.tex'):
        text = (ROOT / path).read_text()
        annexes.append(text.split(r'\annex{informative}{Video with interactive radio applications}')[1]
                        .split(r'\endgroup')[0])
    require(annexes[0] == annexes[1], 'Annex K differs between editions')
    # C = 20 pictures, 16 header octets per active field. Clause 6.
    for case, msc, audio, fields in (('A20', 2749, 657, 5), ('B20', 2145, 657, 5),
                                     ('B10q44', 1048, 411, 5), ('E', 1530, 140, 18)):
        sizes = [int(r['hevc_bytes']) for r in data if r['case'] == case]
        require(len(sizes) == (0 if case == 'E' else 20), case)
        cells = []
        for reserved in (0, 68, 124):
            limit = (msc - audio - reserved - 16) * fields - 2 * 20
            cell = f'{limit / 250:.3f}'
            if sizes:
                cell += f' ({sum(n > limit for n in sizes)})'
            cells.append(cell)
        require('&'.join(cells) in annexes[0], case)
        print(case, *cells)


if __name__ == '__main__':
    verify()
