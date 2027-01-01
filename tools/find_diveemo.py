#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Look for historical Diveemo signalling in contiguous CRC-protected AF packets."""
import argparse
from collections import Counter
import mmap
from pathlib import Path
import re

from diveemo import APP_ID, FAC_APP, crc8, crc16
from drm30 import af_packets

AF = re.compile(rb'AF.{6}\x90T', re.DOTALL)


def packets(data):
    # A transport header or an incomplete AF packet can precede a valid one.
    start = 0
    while (match := AF.search(data, start)):
        pos = match.start()
        end = pos+12+int.from_bytes(data[pos+2:pos+6], 'big')
        start = pos+2
        if end > len(data) or end-pos > 1024*1024:
            continue
        try:
            tags = next(af_packets(data[pos:end]))
        except (ValueError, StopIteration):
            continue
        yield tags
        start = end


def applications(body):
    """Read synchronous DRM IDs independently of service, version and config length."""
    pos = 1  # AFS index
    while pos+2 <= len(body):
        size = body[pos] >> 1
        kind = body[pos+1] >> 4
        end = pos+2+size
        if end > len(body) or (size == 0 and kind == 0):
            return
        if kind == 5 and size >= 3 and body[pos+2] & 0x87 == 0:
            yield int.from_bytes(body[pos+3:pos+5], 'big')
        pos = end


def scan(data):
    stats = Counter()
    for tags in packets(data):
        stats['af'] += 1
        fac = tags.get(b'fac_', b'')
        if len(fac) == 9 and crc8(fac[:8]) == fac[8]:
            bits = int.from_bytes(fac[:8], 'big')
            if bits & (1 << 12) and (bits >> 7) & 31 == FAC_APP:
                stats['fac27'] += 1
        sdc = tags.get(b'sdc_', b'')
        if len(sdc) >= 5 and crc16(sdc[:-2]) == int.from_bytes(sdc[-2:], 'big'):
            stats['sdc'] += 1
            stats.update(applications(sdc[:-2]))
    return stats


def inspect(path):
    if not path.stat().st_size:
        return Counter()
    with path.open('rb') as src, mmap.mmap(src.fileno(), 0, access=mmap.ACCESS_READ) as data:
        return scan(data)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths', type=Path, nargs='+')
    for path in parser.parse_args().paths:
        counts = inspect(path)
        status = ('candidate' if counts[APP_ID] else
                  'inconclusive' if not counts['sdc'] else 'no match in valid SDC')
        apps = ','.join(f'0x{x:04x}' for x in counts if isinstance(x, int))
        print(f"{path}: {status}, AF={counts['af']} SDC={counts['sdc']} "
              f"FAC27={counts['fac27']} synchronous={apps or '-'}")
