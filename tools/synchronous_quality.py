#!/usr/bin/env python3
"""Check the DRM30 RSCI profile M recordings used in Annex H and measure HEVC output."""
import argparse
import csv
import math
from pathlib import Path
import struct
import subprocess
import zlib

import numpy as np

from drm30 import af_packets

# Case, robustness mode, audio and video bytes, first scheduled interval received.
CASES = [('A20', 0, 657, 2092, 0), ('B20', 1, 657, 1488, 0),
         ('B10', 1, 411, 637, 1), ('B10q44', 1, 411, 637, 0)]


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def luma(raw):
    return np.frombuffer(raw, np.uint8).reshape(-1, 270, 320)[:, :180].astype(float)


def demux(path, mode, audio, video, first, erasure):
    frames = [t for t in af_packets(path.read_bytes()) if t.get(b'str1')]
    descriptors = (bytes.fromhex('0651005254'), bytes.fromhex('065100ffff'))
    check(any(d in t.get(b'sdc_', b'') for t in frames for d in descriptors),
          'synchronous type 5 missing')
    marker = bytes([0x2b, 3+first, 0, 20])  # Four seconds of startup before transmission
    pos = next(i for i, t in enumerate(frames) if t[b'str1'].startswith(marker)
               and t[b'str1'][10:12] == bytes(2)) - 5*first
    check(pos >= 0 and len(frames) >= pos+100, 'recording does not span the programme')
    if erasure and not first:
        subprocess.run([erasure, str(video)], check=True,
                       input=b''.join(t[b'str1'] for t in frames[pos:pos+100]))
    count = int.from_bytes(frames[pos][b'dlfc'], 'big')
    for j in range(20):
        data = bytearray()
        header = None
        active = 0
        for k in range(5):
            t = frames[pos+5*j+k]
            check(int.from_bytes(t[b'dlfc'], 'big') == count + 5*j + k, 'gap in logical frames')
            field = t[b'str1']
            check(t[b'robm'] == bytes([mode]) and len(t[b'str0']) == audio and len(field) == video,
                  'unexpected mode or allocation')
            if not any(field):
                continue
            flags, epoch, n, pts, size, offset, crc = struct.unpack_from('>BBHIHHI', field)
            check((flags, epoch, n, pts) == (0x2b, j+3, 20, 180000), 'unexpected sequence')
            check(header in (None, (size, crc)), 'inconsistent size or CRC')
            header = size, crc
            check(offset == k*(video-16) == len(data) < size, 'fragment offset')
            used = min(video-16, size-offset)
            data.extend(field[16:16+used])
            check(not any(field[16+used:]), 'nonzero fill')
            active += 1
        if j < first:
            check(not data, 'expected idle interval')
            yield b"", 0, 0
            continue
        check(header == (len(data), zlib.crc32(data)), 'incomplete interval or invalid CRC')
        lengths = struct.unpack_from('>20H', data)
        coded = sum(bool(x) for x in lengths)
        check(coded and all(lengths[:coded]) and sum(lengths)+40 == len(data), 'AU directory')
        yield data[40:], active, coded


def trial(path, case, ref, out, erasure):
    name, mode, audio, video, first = case
    records = list(demux(path, mode, audio, video, first, erasure))
    # Count coded pictures from the validated directory, preserving trailing holds.
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-xerror', '-f', 'hevc', '-i', '-',
                                   '-fps_mode', 'passthrough', '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-'],
                                  input=b''.join(bytes(r[0]) for r in records))
    decoded = luma(raw)
    i = 0
    mse = []
    for j, (payload, active, coded) in enumerate(records):
        score = ''
        if coded:
            pictures = decoded[i:i+coded]
            check(len(pictures) == coded, 'decoder short output')
            display = pictures[np.minimum(np.arange(20), coded-1)]
            err = ((display-ref[j*20:j*20+20])**2).mean()
            mse.append(err)
            score = round(err, 6)
        out.writerow([name, j, active, len(payload), coded, 20-coded if coded else 0, score])
        i += coded
    check(len(decoded) == i, 'picture count')
    print(name, 'pictures', i, 'fields', sum(r[1] for r in records), 'bytes', sum(len(r[0]) for r in records),
          'kbit/s', sum(len(r[0]) for r in records)/5000,
          'PSNR', 10*math.log10(255**2/np.mean(mse)) if len(mse)==20 else 'incomplete')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='40 s 320x180p10 8-bit 4:2:0 reference')
    parser.add_argument('captures', type=Path, help='directory containing A20, B20, B10, B10q44')
    parser.add_argument('output', type=Path)
    parser.add_argument('--erasure', type=Path, help='path to the erase_field executable')
    args = parser.parse_args()
    ref = luma(subprocess.check_output(['ffmpeg','-v','error','-i',args.source,'-map','0:v:0',
                                        '-f','rawvideo','-pix_fmt','yuv420p','-']))
    check(len(ref) == 400, 'reference length')
    with args.output.open('x', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(['case','interval','active_fields','hevc_bytes','coded_pictures','held_positions','luma_mse'])
        for case in CASES:
            path, = (args.captures/case[0]).glob('*.rsM')
            trial(path, case, ref, writer, args.erasure.resolve() if args.erasure else None)
