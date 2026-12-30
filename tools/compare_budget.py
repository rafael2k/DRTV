#!/usr/bin/env python3
"""Compare packet and synchronous admission with the same HEVC controller (Annex H)."""
import argparse
import csv
from io import BytesIO
from pathlib import Path
import subprocess

from synchronous_quality import CASES, check, demux, luma
import numpy as np


def probe(executable, transport, b, qp, samples):
    stream = BytesIO(subprocess.check_output([executable, transport, str(b), str(qp)], input=samples))
    for _ in range(20):
        q, n, size = map(int, stream.readline().split())
        payload = stream.read(size)
        check(len(payload) == size and 0 < n <= 20, 'encoder output')
        yield q, n, payload
    check(not stream.read(), 'unexpected output')


def compare(args, case, samples, ref, out):
    name, mode, audio, video, first = case
    capture, = (args.captures/name).glob('*.rsM')
    recovered = list(demux(capture, mode, audio, video, first, None))
    for transport in ('packet', 'sync'):
        initial = 44 if name == 'B10q44' else 36
        records = list(probe(args.executable.resolve(), transport, video, initial, samples))
        if transport == 'sync':
            for (_, n, data), (received, _, count) in zip(records, recovered):
                check(n == count and data == received, 'HEVC mismatch with receiver')
        bitstream = b''.join(data for _, _, data in records)
        decoded = luma(subprocess.check_output([
            'ffmpeg', '-v', 'error', '-xerror', '-f', 'hevc', '-i', '-', '-fps_mode', 'passthrough',
            '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-'], input=bitstream))
        check(len(decoded) == sum(r[1] for r in records), 'decoder output count')
        mse = []
        start = 0
        for j, (qp, count, data) in enumerate(records):
            display = decoded[start + np.minimum(np.arange(20), count-1)]
            err = ((display-ref[j*20:j*20+20])**2).mean()
            mse.append(err)
            out.writerow([name, transport, j, qp, len(data), count, round(err, 6)])
            start += count
        print(name, transport, len(bitstream)/5000, 'kbit/s', start, 'pictures',
              10*np.log10(255**2/np.mean(mse)), 'dB')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('executable', 'source', 'captures', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    samples = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', args.source, '-map', '0:v:0',
                                       '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-'])
    ref = luma(samples)
    with args.output.open('x', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(['case', 'transport', 'interval', 'qp', 'hevc_bytes', 'coded_pictures', 'luma_mse'])
        for case in CASES:
            if case[-1] == 0:
                compare(args, case, samples, ref, writer)
