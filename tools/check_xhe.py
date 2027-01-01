#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent timing and picture check for the two 48 kHz USAC test vectors."""
import argparse
import binascii
from pathlib import Path
import struct
import subprocess
import sys
import zlib

from drm30 import af_packets
from receive import require

vectors = Path(__file__).resolve().parents[1] / 'vectors'


def audio_input(recovered):
    frames = list(af_packets((vectors/'xhe-e.mdi').read_bytes()))
    sdc = frames[0][b'sdc_']
    # Mode E test configuration, Short ID and stream ID 0, nine-byte body.
    pos = sdc.index(bytes.fromhex('1290c700')) + 2
    sys.stdout.buffer.write(sdc[pos:pos+9])
    if recovered:
        raw = recovered.read_bytes()
        require(len(raw) % 1530 == 0, 'partial MSC frame')
        audio = b''.join(raw[i:i+140] for i in range(0, len(raw), 1530))
    else:
        audio = b''.join(t[b'str0'] for t in frames)
    sys.stdout.buffer.write(audio[:len(audio)//280*280])


def compare_signalling(mode):
    original = list(af_packets((vectors/f'xhe-{mode}.mdi').read_bytes()))
    updated = list(af_packets((vectors/f'rt-{mode}.mdi').read_bytes()))
    require(len(original) == len(updated), 'different frame counts')
    seen = False
    for old, new in zip(original, updated):
        if b'sdc_' in old:
            sdc = old[b'sdc_']
            require(binascii.crc_hqx(sdc[:-2], 0xffff) ^ 0xffff == int.from_bytes(sdc[-2:], 'big'),
                    'original SDC CRC')
            legacy = bytes.fromhex('065100ffff')
            require(sdc[:-2].count(legacy) == 1, 'original synchronous descriptor')
            body = sdc[:-2].replace(legacy, bytes.fromhex('0651005254'))
            old[b'sdc_'] = body + (binascii.crc_hqx(body, 0xffff) ^ 0xffff).to_bytes(2, 'big')
            seen = True
        require(new == old, 'RT vector differs in content or signalling')
    require(seen, 'missing type 5 signalling')


def verify(mode, expected):
    compare_signalling(mode)
    step, length = (2, 4800) if mode == 'e' else (1, 19200)
    interval = 96000 // length
    # Annex H.9. The first active interval follows four seconds of idle fields.
    initial = bytes.fromhex('6b 03 00 14 00 00 33 80 38 34 00 00 22 2d 62 7d' if mode == 'e'
                            else '6b 03 00 14 00 00 39 00 08 9d 00 00 dd 26 00 8b')
    starts = 0
    lags = []
    data = bytearray()
    coded = 0
    bitstream = bytearray()
    header = None
    for i, t in enumerate(af_packets((vectors/f'xhe-{mode}.mdi').read_bytes())):
        require(int.from_bytes(t[b'dlfc'], 'big') == i+1, 'frame discontinuity')
        if i % step == 0:
            starts += t[b'str0'][0] >> 4
        field = t[b'str1']
        require(len(field) == (1390 if mode == 'e' else 637), 'field size')
        if not any(field):
            require(not data, 'interrupted sequence')
            continue
        tag, epoch, count, lag, size, offset, crc = struct.unpack_from('>BBHIHHI', field)
        require(tag == 0x6b and count == 20, 'expected marked HEVC, 10 fps')
        require(epoch == (i // interval + 1) % 256, 'epoch')
        require(2*count < size <= interval*(len(field)-16), 'payload size')
        require(offset == len(data) == (i % interval)*(len(field)-16), 'fragment')
        if not offset:
            require(i == (len(lags)+2)*interval and i % step == 0, 'anchor')
            require(lags or field[:16] == initial, 'initial header')
            require(lag <= 96000, 'lag range')
            require((i+step)*length-lag == (starts-1)*4096, 'audio sample position')
            lags.append(lag)
            header = epoch, lag, size, crc
        require(header == (epoch, lag, size, crc), 'inconsistent header')
        used = min(len(field)-16, size-offset)
        require(used > 0 and not any(field[16+used:]), 'fill')
        data.extend(field[16:16+used])
        if len(data) == size:
            require(zlib.crc32(data) == crc, 'payload CRC')
            lengths = struct.unpack_from('>20H', data)
            pictures = sum(bool(x) for x in lengths)
            require(pictures and all(lengths[:pictures]) and sum(lengths)+40 == size, 'directory')
            coded += pictures
            bitstream.extend(data[40:])
            data.clear()
    require(not data and len(lags) == expected, 'interval count')
    require(coded == expected*20, 'picture count')
    require((min(lags), max(lags)) == ((13184, 16768) if mode == 'e' else (13568, 18176)),
            'lag range in test vector')
    result = subprocess.run(['ffprobe', '-v', 'error', '-f', 'hevc', '-count_frames',
                             '-show_entries', 'stream=nb_read_frames', '-of', 'csv=p=0', '-'],
                            input=bitstream, capture_output=True, check=True)
    require(not result.stderr and int(result.stdout) == coded, 'HEVC decode')
    print(f'Mode {mode.upper()} · {len(lags)} intervals, {coded} pictures, '
          f'lag {min(lags)} to {max(lags)} samples')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audio', action='store_true', help='emit input for the drmplus test')
    parser.add_argument('--msc', type=Path, help='recovered Mode E MSC for the audio test')
    args = parser.parse_args()
    if args.audio:
        audio_input(args.msc)
    else:
        verify('e', 8)
        verify('b', 6)
