"""Reproduce the two-second rates in Figure 3 from DRTV Annex H."""
from pathlib import Path
import csv
import sys

root = Path(__file__).resolve().parent
source = Path(sys.argv[1]) if len(sys.argv)>1 else root.parent / 'results/synchronous-quality.csv'
with source.open() as f:
    rows = [r for r in csv.DictReader(f) if r['case']=='A20']
if [int(r['interval']) for r in rows] != list(range(20)):
    raise ValueError('Expected 20 consecutive A20 intervals')
with (root/'interview.csv').open('w') as f:
    f.write('t,rate\n')
    for i, row in enumerate(rows):
        f.write(f"{2*i},{int(row['hevc_bytes']) / 250:.3f}\n")
    f.write('40,0\n')
