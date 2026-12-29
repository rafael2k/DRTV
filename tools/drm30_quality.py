#!/usr/bin/env python3
"""Measure the 40 s, 320x180p10 DRM30 trial in clause E.7 from receiver captures."""
import argparse
import csv
from dataclasses import replace
import math
from pathlib import Path
import subprocess
import tempfile

import numpy as np

from bearer import PROFILES
from drm30 import af_packets
from receive import require, units_from_msc
from transport import slots


def luma(raw, dtype):
    samples = np.frombuffer(raw, dtype)
    return samples.reshape(400, 270, 320)[:, :180].astype(float)


def recover(path, mode):
    profile = replace(PROFILES[mode], audio=657)
    frames = [t for t in af_packets(path.read_bytes()) if t.get(b'str1')]
    # Four two-second lead intervals precede the first programme epoch.
    start = next(i for i, t in enumerate(frames)
                 if t[b'str1'][1:5] == bytes.fromhex('13050000'))
    frames = frames[start:start+100]
    require(len(frames) == 100, 'incomplete programme')
    count = int.from_bytes(frames[0][b'dlfc'], 'big')
    for j, t in enumerate(frames):
        require(int.from_bytes(t[b'dlfc'], 'big') == count+j, 'frame discontinuity')
        require(t[b'robm'] == bytes([profile.mode]), 'wrong mode')
        require(len(t[b'str0']) == profile.audio and len(t[b'str1']) == profile.stream_bytes,
                'wrong stream sizes')
    units = list(units_from_msc(b''.join(t[b'str1'] for t in frames), profile))
    require(len(units) == 400, 'picture count')
    for j, unit in enumerate(units):
        expected = (16 if j%20 else 19, 5+j//20, j%20, 180000+9000*j)
        require(unit[:4] == expected, 'flags, epoch, sequence or PTS')
    return [unit[-1] for unit in units]


def measure(mode, path, source, ref, out):
    pictures = recover(path, mode)
    with tempfile.TemporaryDirectory() as work:
        coded, raw, stats = [Path(work)/name for name in ('video.266', 'out.yuv', 'ssim.log')]
        coded.write_bytes(b''.join(pictures))
        subprocess.run(['vvdecapp', '-v', '2', '-t', '3', '-b', coded, '-o', raw],
                       check=True, stdout=subprocess.DEVNULL)
        decoded = luma(raw.read_bytes(), '<u2') / 4
        mse = ((decoded-ref)**2).mean(axis=(1, 2))
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', source.resolve(),
                        '-f', 'rawvideo', '-video_size', '320x180', '-pix_fmt', 'yuv420p10le',
                        '-framerate', '10', '-i', raw, '-filter_complex',
                        '[0:v]format=yuv420p10le[r];[r][1:v]ssim=stats_file=ssim.log',
                        '-an', '-f', 'null', '-'], cwd=work, check=True)
        scores = [float(line.split()[1][2:]) for line in stats.read_text().splitlines()]
        require(len(scores) == 400, 'SSIM frame count')
    for j in range(20):
        block = slice(20*j, 20*j+20)
        sizes = list(map(len, pictures[block]))
        demand = sum(slots(n) for n in sizes)
        require(demand <= PROFILES[mode].budget, 'slot budget')
        worst = max(mse[block].reshape(2, 10).mean(axis=1))
        out.writerow([mode.upper(), j, 20, demand, sum(sizes), round(mse[block].mean(), 6),
                      round(np.mean(scores[block]), 6), round(worst, 6)])
    print(mode.upper(), 'kbit/s', sum(map(len, pictures))/5000,
          'PSNR', 10*math.log10(255**2/mse.mean()), 'SSIM', np.mean(scores),
          'lowest 1 s PSNR', 10*math.log10(255**2/max(mse.reshape(40, 10).mean(axis=1))))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='40 s 320x180p10 8-bit 4:2:0 reference')
    parser.add_argument('mode_a', type=Path, help='raw RSCI profile M recording')
    parser.add_argument('mode_b', type=Path, help='raw RSCI profile M recording')
    parser.add_argument('output', type=Path, help='new CSV file')
    args = parser.parse_args()
    reference = luma(subprocess.check_output([
        'ffmpeg', '-v', 'error', '-i', args.source, '-map', '0:v:0', '-f', 'rawvideo',
        '-pix_fmt', 'yuv420p', '-']), 'u1')
    with args.output.open('x', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(['mode', 'interval', 'pictures', 'slots', 'vvc_bytes',
                         'luma_mse', 'ssim_y', 'worst_second_mse'])
        measure('a', args.mode_a, args.source, reference, writer)
        measure('b', args.mode_b, args.source, reference, writer)
