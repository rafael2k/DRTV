#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline field-loss study. No new DRTV wire identifiers or live traffic."""
import argparse
import binascii
import csv
from dataclasses import dataclass
from pathlib import Path
import struct
import subprocess
from zlib import crc32

from drm30 import af_packets

ROOT = Path(__file__).resolve().parents[1]
HEADER = struct.Struct('>BBHIHH')
H = HEADER.size + 4


def check(ok, what):
    if not ok:
        raise ValueError(what)


def xor(parts):
    value = 0
    for part in parts:
        value ^= int.from_bytes(part, 'big')
    return value.to_bytes(len(parts[0]), 'big')


def pictures(data, count):
    """Only complete pictures up to the first gap. Never use a later P picture."""
    pos = 2*count
    if len(data) < pos:
        return []
    out = []
    for length in struct.unpack_from(f'>{count}H', data):
        if not length or pos+length > len(data):
            break
        out.append(data[pos:pos+length])
        pos += length
    return out


@dataclass(frozen=True)
class Sequence:
    meta: tuple  # format, epoch, count, timing, length
    stride: int
    fields: int
    parts: list
    units: list


def parse(group):
    stride = len(group[0])-H
    meta = HEADER.unpack_from(group[0])[:-1]
    flag, epoch, count, time, length = meta
    check(flag in (0x23, 0x2b, 0x63, 0x6b) and count == 20, 'expected 10 fps')
    check(2*count < length <= stride*len(group), 'invalid size')
    checksum = int.from_bytes(group[0][12:H], 'big')
    parts = []
    for i, field in enumerate(group):
        check(len(field) == H+stride, 'allocation changed')
        if i*stride >= length:
            check(not any(field), 'non-idle suffix')
            continue
        check(HEADER.unpack_from(field) == (*meta, i*stride) and
              int.from_bytes(field[12:H], 'big') == checksum, 'field mismatch')
        parts.append(field[H:])
    data = b''.join(parts)
    check(not any(data[length:]) and crc32(data[:length]) == checksum, 'input CRC or padding')
    units = pictures(data[:length], count)
    check(len(units) == count and 2*count+sum(map(len, units)) == length, 'need full sequence')
    return Sequence(meta, stride, len(group), parts, units)


def read_sequences(path, field_size, slots, expected, raw=False):
    if raw:
        data = path.read_bytes()
        check(len(data) % field_size == 0, 'short field')
        fields = [data[i:i+field_size] for i in range(0, len(data), field_size)]
    else:
        af = [t for t in af_packets(path.read_bytes()) if t.get(b'str1')]
        fields = [t[b'str1'] for t in af]
    first = next(i for i, f in enumerate(fields) if len(f) == field_size
                 and f[0] in (0x2b, 0x6b, 0x23, 0x63) and f[10:12] == b'\0\0')
    stop = first + slots*expected
    check(stop <= len(fields), 'short programme')
    if not raw:
        counts = [int.from_bytes(t[b'dlfc'], 'big') for t in af[first:stop]]
        check(counts == list(range(counts[0], counts[0]+len(counts))), 'capture gap')
    return [parse(fields[i:i+slots]) for i in range(first, stop, slots)]


# The profile choice is supplied out of band in this simulation. It would
# require separate signalling. The 16-byte header budget is unchanged.
def stripes(slots, n, scheme):
    # Keep both mode E guard fields. Never move a video byte.
    spare = slots - (2 if slots == 20 else 0) - n
    return min(spare, 2 if scheme == 'striped' else 1) if spare > 0 else 0


def encode(seq, scheme):
    parts = seq.parts.copy()
    n = len(parts)
    u = seq.stride
    if scheme in ('parity', 'tail', 'striped'):
        k = stripes(seq.fields, n, scheme)
        if k:
            # Data and parity in adjacent slots belong to different stripes.
            for j in range(n, n+k):
                parts.append(xor(seq.parts[j % k::k]))
        elif scheme == 'tail' and n == seq.fields:
            spare = n*u - seq.meta[4]
            if spare:
                # The last field protects the start of every earlier field.
                parts[-1] = parts[-1][:-spare] + xor([p[:spare] for p in parts[:-1]])
    result = []
    for j, part in enumerate(parts):
        offset = j*u if j < n else 0xffff-(j-n)
        header = HEADER.pack(*seq.meta, offset)
        result.append(header + crc32(header+part).to_bytes(4, 'big') + part)
    return result + [None]*(seq.fields-len(parts))


def recover(group, u, scheme):
    """Inputs include the known interval phase and field allocation only."""
    metadata = None
    good = {}
    for j, field in enumerate(group):
        if field is None or len(field) != H+u:
            continue
        if int.from_bytes(field[12:H], 'big') != crc32(field[:12]+field[H:]):
            continue
        *meta, offset = HEADER.unpack_from(field)
        if metadata is not None and meta != metadata:
            return []
        metadata = meta
        good[j] = offset, field[H:]
    if metadata is None:
        return []
    _, _, count, _, length = metadata
    if count != 20 or not 2*count < length <= u*len(group):
        return []
    n = (length+u-1)//u
    parts = [good[j][1] if j in good and good[j][0] == j*u else None for j in range(n)]
    k = stripes(len(group), n, scheme) if scheme != 'field' else 0
    for j in range(n, n+k):
        if j not in good or good[j][0] != 0xffff-(j-n):
            continue
        indices = range(j % k, n, k)
        holes = [i for i in indices if parts[i] is None]
        if len(holes) == 1:
            parts[holes[0]] = xor([good[j][1]] + [parts[i] for i in indices if parts[i] is not None])
    if scheme == 'tail' and n == len(group) and parts.count(None) == 1:
        missing = parts.index(None)
        if missing < n-1 and length < n*u:
            width = n*u-length
            parts[missing] = xor([parts[-1][-width:]] +
                                 [x[:width] for x in parts[:-1] if x is not None])
    prefix = bytearray()
    for part in parts:
        if part is None:
            break
        prefix.extend(part)
        if len(part) < u:
            break
    return pictures(bytes(prefix[:length]), count)


def decode(codec, data):
    command = ['ffmpeg', '-v', 'error', '-xerror', '-threads', '1', '-c:v', codec,
               '-f', codec, '-i', '-', '-fps_mode', 'passthrough', '-f', 'framehash', '-']
    proc = subprocess.run(command, input=data, capture_output=True, check=True)
    check(not proc.stderr, proc.stderr.decode())
    return [line.rsplit(b',', 1)[1].strip() for line in proc.stdout.splitlines()
            if line.startswith(b'0,')]


def verify(seqs, sizes):
    """Decode each distinct recovered prefix followed by an intact random access point."""
    codec = 'hevc' if seqs[0].meta[0] & 8 else 'vvc'
    full = [b''.join(s.units) for s in seqs]
    ref = decode(codec, b''.join(full))
    check(len(ref) == 20*len(seqs), 'reference decode')
    stream, want = bytearray(), []
    for i, length in sorted(sizes):
        j = (i+1) % len(seqs)
        stream.extend(b''.join(seqs[i].units[:length]))
        stream.extend(full[j])
        want.extend(ref[i*20:i*20+length])
        want.extend(ref[j*20:j*20+20])
    check(decode(codec, stream) == want, 'decoded picture mismatch')
    return len(want)


def au_trials(name, seq, index, schemes, sizes):
    """One payload bit per AU. Directory and timing remain intact in this test."""
    # Store a CRC-16 after each AU, allowing two more bytes per picture.
    protected = b''.join(u + (binascii.crc_hqx(u, 65535) ^ 65535).to_bytes(2, 'big')
                         for u in seq.units)
    directory = 2*len(seq.units)
    extra = len(protected) + directory
    bound = seq.fields - (2 if seq.fields == 20 else 0)
    check(extra <= bound*seq.stride, 'AU checks exceed allocation')
    offset = 0
    for j, unit in enumerate(seq.units):
        mid = len(unit)//2
        damaged = bytearray(protected)
        damaged[offset + 2*j + mid] ^= 1
        decoded = []
        start = 0
        for other in seq.units:
            end = start+len(other)
            data = damaged[start:end]
            expected = int.from_bytes(damaged[end:end+2], 'big')
            if binascii.crc_hqx(data, 65535) ^ 65535 != expected:
                break
            decoded.append(data)
            start = end+2
        check(decoded == seq.units[:j], 'AU checksum failed')
        sizes.add((index, j))
        slot, pos = divmod(directory + offset + mid, seq.stride)
        counts = []
        for key, fields in schemes.items():
            corrupt = fields.copy()
            value = bytearray(corrupt[slot])
            value[H+pos] ^= 1
            corrupt[slot] = value
            units = recover(corrupt, seq.stride, key)
            check(units == seq.units[:len(units)], 'bad AU release')
            counts.append(len(units))
        offset += len(unit)
        yield [name, index, j, slot, (extra+seq.stride-1)//seq.stride, len(decoded), *counts]


def measure(name, seqs, corruption):
    sizes = set()
    rows = []
    for i, seq in enumerate(seqs):
        sizes.add((i, len(seq.units)))
        schemes = {k: encode(seq, k) for k in ('field', 'parity', 'tail', 'striped')}
        for key, fields in schemes.items():
            check(recover(fields, seq.stride, key) == seq.units, 'clean round trip')
        corruption.extend(au_trials(name, seq, i, schemes, sizes))
        for width in (1, 2):
            for j in range(seq.fields+1-width):
                baseline = 20 if j >= len(seq.parts) else 0
                row = [name, i, len(seq.parts), width, j, baseline]
                for key, fields in schemes.items():
                    erased = fields.copy()
                    erased[j:j+width] = [None]*width
                    units = recover(erased, seq.stride, key)
                    check(units == seq.units[:len(units)], 'incorrect recovered bytes')
                    if width == 1 and fields[j]:
                        corrupt = fields.copy()
                        f = corrupt[j]
                        corrupt[j] = f[:H] + bytes([f[H] ^ 1]) + f[H+1:]
                        check(recover(corrupt, seq.stride, key) == units, 'CRC rejection')
                    sizes.add((i, len(units)))
                    row.append(len(units))
                rows.append(row)
    checked = verify(seqs, sizes)
    single = [r for r in rows if r[3] == 1 and not r[5]]
    print(name, len(seqs), 'sequences,', len(single), 'active erasures,',
          [sum(r[k] for r in single) for k in (6, 7, 8, 9)], 'pictures out of', 20*len(single),
          '|', len(sizes), 'prefixes,', checked, 'frame hashes checked', flush=True)
    return rows


def datasets(args):
    if args.captures:
        for case, size in [('A20', 2092), ('B20', 1488), ('B10q44', 637)]:
            path, = (args.captures / case).glob('*.rsM')
            yield case, read_sequences(path, size, 5, 20)
    yield 'MDI-B', read_sequences(ROOT/'vectors/xhe-b.mdi', 637, 5, 6)
    yield 'MDI-E', read_sequences(ROOT/'vectors/xhe-e.mdi', 1390, 20, 8)
    if args.rf:
        for label, folder, size, n, k in [('RF-A', 'A20/rf', 2092, 5, 6),
                                          ('RF-B', 'B10x/rf', 637, 5, 6),
                                          ('RF-E-HEVC', 'hevc', 1390, 20, 8),
                                          ('RF-E-VVC', 'vvc', 1240, 20, 8)]:
            yield label, read_sequences(args.rf/folder/'fields.bin', size, n, k, raw=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--captures', type=Path, help='local Annex H.3 recordings')
    parser.add_argument('--rf', type=Path, help='local Annex H.8 demodulated fields')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    bits = args.output.with_suffix('.bits.csv')
    if args.output.exists() or bits.exists():
        parser.error('choose unused paths for both output files')
    corruption = []
    rows = [r for name, sequences in datasets(args) for r in measure(name, sequences, corruption)]
    with bits.open('x', newline='') as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(['case', 'interval', 'au', 'field_index', 'fields_with_crc16', 'au_crc16',
                         'field', 'parity', 'tail', 'striped'])
        writer.writerows(corruption)
    with args.output.open('x', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(['case', 'interval', 'active', 'erased', 'first', 'v1', 'field', 'parity', 'tail', 'striped'])
        writer.writerows(rows)
