#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Candidate Diveemo logical frames and an offline DRM mode A test multiplex."""
import argparse
import binascii
import heapq
from itertools import groupby
from dataclasses import dataclass
from pathlib import Path
import re
import struct
import sys

from drm30 import af_packets

VIDEO, AUDIO, PAD = 0, 1, 7
ENTRY = struct.Struct('>HHHHB')
FIELD = 2749  # A, 20 kHz, 64-QAM, EEP level 1
APP_ID = 0x5456
FAC_APP = 27


def check(ok, message):
    if not ok:
        raise ValueError(message)


def crc8(data):
    """Assume ES 201 980 Annex D for both short checks."""
    reg = 255
    for byte in data:
        reg ^= byte
        for _ in range(8):
            reg = ((reg << 1) ^ (0x1d if reg & 128 else 0)) & 255
    return reg ^ 255


def crc16(data):
    return binascii.crc_hqx(data, 0xffff) ^ 0xffff


@dataclass(frozen=True)
class AU:
    stream: int
    ms: int
    data: bytes
    intra: bool = False

    def entry(self, offset):
        check(0 <= self.stream <= PAD and 2 <= offset < 4096, 'invalid stream or offset')
        check(0 < len(self.data) <= 65535, 'AU length outside 1..65535')
        check(not self.intra or self.stream == VIDEO, 'unexpected intra flag')
        check(self.ms >= 0, 'negative timestamp')
        tag = self.stream << 13 | int(self.intra) << 12 | offset
        head = struct.pack('>HHHH', tag, len(self.data), self.ms % 65536, crc16(self.data))
        return head + bytes([crc8(head)])


def frames(units, size=FIELD):
    """Pack in presentation order. An AU has one entry even across many frames."""
    check(12 <= size <= 4096, 'field size outside 12..4096')
    pending = iter(units)
    unit = next(pending, None)
    tail = memoryview(b'')
    while unit is not None or tail:
        entries = []
        body = bytearray()
        free = size - 2
        while free:
            if not tail:
                if free <= ENTRY.size or len(entries) == 127:
                    break
                if unit is None:
                    # An explicit stream 7 accounts for the unused end of a block.
                    pad = AU(PAD, 0, bytes(free - ENTRY.size))
                    entries.append(pad.entry(2 + len(body)))
                    body.extend(pad.data)
                    break
                entries.append(unit.entry(2 + len(body)))
                free -= ENTRY.size
                tail = memoryview(unit.data)
                unit = next(pending, None)
            used = min(free, len(tail))
            body.extend(tail[:used])
            tail = tail[used:]
            free -= used
        header = bytes([len(entries)])
        data = bytes(body).ljust(size - 2 - ENTRY.size*len(entries), b'\0')
        yield header + bytes([crc8(header)]) + data + b''.join(reversed(entries))


class Reader:
    """Check each entry separately and resume at the next valid absolute offset."""
    def __init__(self):
        self.errors = []
        self.pending = None
        self.index = -1

    def fail(self, reason):
        self.errors.append((self.index, reason))

    def feed(self, frame):
        self.index += 1
        result = []
        if not 12 <= len(frame) <= 4096 or frame[0] & 128 or crc8(frame[:1]) != frame[1]:
            self.pending = None
            self.fail('missing or invalid frame header')
            return result
        count = frame[0]
        end = len(frame) - count*ENTRY.size
        if end < 2 + count:
            self.pending = None
            self.fail('impossible directory size')
            return result
        starts = []
        for i in range(count):
            pos = len(frame) - ENTRY.size*(i+1)
            tag, length, ms, checksum, checkbyte = ENTRY.unpack_from(frame, pos)
            offset, stream, intra = tag & 4095, tag >> 13, bool(tag & 4096)
            if crc8(frame[pos:pos+8]) != checkbyte:
                self.fail('entry CRC')
                continue
            if (not length or not 2 <= offset < end or (starts and offset <= starts[-1][0])
                    or (stream and intra)):
                self.fail('entry fields')
                continue
            starts.append((offset, stream, ms, intra, length, checksum))
        if self.pending:
            meta, buf = self.pending
            self.pending = None
            first = starts[0][0] if starts else end
            self._read(meta, buf, frame[2:first], first == end, result)
        for i, (offset, *meta) in enumerate(starts):
            stop = starts[i+1][0] if i+1 < len(starts) else end
            self._read(meta, bytearray(), frame[offset:stop], stop == end, result)
        return result

    def _read(self, meta, buf, portion, last, result):
        stream, ms, intra, length, expected = meta
        buf.extend(portion[:length-len(buf)])
        if len(buf) < length:
            if last:
                self.pending = meta, buf
            else:
                self.fail('overlapping AUs')
        elif crc16(buf) != expected:
            self.fail('AU CRC')
        elif stream != PAD:
            result.append(AU(stream, ms, bytes(buf), intra))
        elif any(buf):
            self.fail('nonzero padding')

    def finish(self):
        if self.pending:
            self.fail('truncated AU')
            self.pending = None


# Fixed lab profile. The configuration lengths include their two prefix octets.
# AVC QCIF 4:3 at 8 fps, followed by AAC-LC mono at 24 kHz. No application FEC.
def type5():
    geometry = (176 << 19) | (144 << 8) | 32
    video = bytes([6 << 3 | VIDEO, 0]) + geometry.to_bytes(4, 'big')
    audio = bytes([3 << 3 | AUDIO, 1 << 5, 3 << 2])
    app = struct.pack('>BHH', 0, APP_ID, 0) + video + audio
    return bytes([len(app) << 1, 0x50]) + app


def fac(index):
    # Frame identity, SO 5, short interleaver, one data service, test SID.
    channel = ((index % 3) << 17) | (5 << 13) | (1 << 12) | (1 << 5)
    service = (0xd00001 << 20) | (1 << 12) | (FAC_APP << 7)
    body = (channel << 44 | service).to_bytes(8, 'big')
    return body + bytes([crc8(body)])


def tag(key, value):
    return key + struct.pack('>I', 8*len(value)) + value


def mdi(index, frame):
    """One raw AF packet with a single synchronous stream and no transmitter clock."""
    check(len(frame) == FIELD, 'mode A field size')
    sdci = bytes([5]) + FIELD.to_bytes(3, 'big')
    payload = tag(b'*ptr', b'DMDI\0\0\0\0') + tag(b'dlfc', struct.pack('>I', index+1))
    payload += tag(b'fac_', fac(index))
    if index % 3 == 0:
        label = b'Diveemo lab'
        sdc = b'\0\x06' + sdci + bytes([len(label)*2, 0x10]) + label + type5()
        sdc = sdc.ljust(208, b'\0')
        payload += tag(b'sdc_', sdc + crc16(sdc).to_bytes(2, 'big'))
    payload += tag(b'sdci', sdci) + tag(b'robm', b'\0') + tag(b'str0', frame)
    raw = struct.pack('>2sIHBB', b'AF', len(payload), index % 65536, 0x90, 84) + payload
    return raw + crc16(raw).to_bytes(2, 'big')


def avc(data):
    # Each input picture must have an access unit delimiter before its NAL units.
    starts = [m.start() for m in re.finditer(rb'\x00\x00(?:\x00)?\x01\x09', data)]
    check(starts and starts[0] == 0, 'need Annex B with a leading AUD per picture')
    for i, (left, right) in enumerate(zip(starts, starts[1:]+[len(data)])):
        picture = data[left:right]
        kinds = {m[1][0] & 31 for m in re.finditer(rb'\0\0\x01(.)', picture, re.S)}
        check(kinds & {1, 5}, 'missing coded picture')
        check(i or {5, 7, 8} <= kinds, 'first picture needs SPS, PPS and IDR')
        yield AU(VIDEO, i*125, picture, 5 in kinds)


def adts_header(size):
    check(0 < size <= 8184, 'AAC AU too large for ADTS')
    n = size + 7
    return bytes([0xff, 0xf1, 0x58, 0x40 | (n >> 11), (n >> 3) & 255,
                  ((n & 7) << 5) | 31, 0xfc])


def aac(data):
    i = pos = 0
    while pos < len(data):
        h = data[pos:pos+7]
        check(len(h) == 7 and h[:3] == b'\xff\xf1\x58' and h[3] & 0xfc == 0x40
              and not h[6] & 3, 'expected single-block MPEG-4 AAC-LC mono 24 kHz ADTS')
        n = ((h[3] & 3) << 11) + (h[4] << 3) + (h[5] >> 5)
        check(7 < n <= len(data)-pos, 'invalid ADTS size')
        yield AU(AUDIO, (i*1024+12)//24, data[pos+7:pos+n])
        pos += n
        i += 1


IDLE = next(frames([AU(PAD, 0, bytes(FIELD-11))]))


def multiplex(video, audio):
    """Admit complete 2 s blocks and keep each within five 400 ms fields."""
    v, a = list(avc(video)), list(aac(audio))
    check(a and abs(len(v)*125 - len(a)*1024/24) <= 125, 'audio/video duration mismatch')
    fields = [IDLE]*12
    merged = heapq.merge(v, a, key=lambda u: u.ms)
    for block, units in groupby(merged, key=lambda u: u.ms//2000):
        group = list(frames(units))
        check(len(group) <= 5, f'block {block} exceeds budget ({len(group)} fields)')
        fields.extend(group + [IDLE]*(5-len(group)))
    fields.extend([IDLE]*(12 + (-len(fields)) % 3))
    return b''.join(mdi(i, f) for i, f in enumerate(fields))


def lab_field_size(sdc):
    """Read the EEP allocation for the single TV application on stream 0."""
    if len(sdc) < 8 or crc16(sdc[:-2]) != int.from_bytes(sdc[-2:], 'big'):
        return 0
    pos, size, tv = 1, 0, False
    while pos < len(sdc)-3 and sdc[pos]:
        length = sdc[pos] >> 1
        end = pos+2+length
        if not length or end > len(sdc)-2:
            return 0
        if sdc[pos:end] == type5():
            tv = True
        if not sdc[pos] & 1 and sdc[pos+1] >> 4 == 0:
            if length != 3:
                return 0
            size = int.from_bytes(sdc[pos+2:end], 'big')
        pos = end
    return size if tv and 12 <= size <= 4095 else 0


def lab_service(sdc):
    return bool(lab_field_size(sdc))


def recover(raw, guarded=False):
    """Extract the test profile from raw MDI or demodulated RSCI profile M."""
    reader = Reader()
    prev = None
    configured = 0
    received = []
    for t in af_packets(raw):
        sdc = t.get(b'sdc_', b'')
        if sdc:
            configured = lab_field_size(sdc)
        field = t.get(b'str0', b'')
        if not configured or not field:
            continue
        counter = int.from_bytes(t[b'dlfc'], 'big')
        if prev is not None and counter != (prev + 1) % (1 << 32):
            received.append(b'')
        prev = counter
        received.append(field if len(field) == configured else b'')
    check(received, 'no matching Diveemo test signalling')
    if guarded:
        # Bound the lab capture by runs of exact guard fields. Check all
        # intervening data including any gaps. Compare AUs to the source
        # separately to catch a capture truncated at an interior idle run.
        size = next((len(f) for f in received if f), FIELD)
        idle = next(frames([AU(PAD, 0, bytes(size-11))], size))
        edges = [i for i in range(len(received)-2) if received[i:i+3] == [idle]*3]
        check(edges and edges[-1] >= edges[0]+3, 'missing idle guards')
        received = received[edges[0]:edges[-1]+3]
    output = [u for field in received for u in reader.feed(field)]
    reader.finish()
    return output, reader.errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['mux', 'demux'])
    parser.add_argument('mdi', type=Path)
    parser.add_argument('avc', type=Path)
    parser.add_argument('aac', type=Path)
    parser.add_argument('--guarded', action='store_true',
                        help='bound a Dream test capture by the outer idle runs')
    args = parser.parse_args()
    if args.guarded and args.action != 'demux':
        parser.error('--guarded is only for test demodulation')
    if args.action == 'mux':
        raw = multiplex(args.avc.read_bytes(), args.aac.read_bytes())
        args.mdi.write_bytes(raw)
        print(f'{len(raw)} bytes of raw AF, mode A, 20 kHz')
        return
    units, errors = recover(args.mdi.read_bytes(), args.guarded)
    for number, reason in errors:
        print(f'field {number}: {reason}', file=sys.stderr)
    video = b''.join(u.data for u in units if u.stream == VIDEO)
    audio = b''.join(adts_header(len(u.data))+u.data for u in units if u.stream == AUDIO)
    check(video and audio, 'missing video or audio')
    args.avc.write_bytes(video)
    args.aac.write_bytes(audio)
    print(f'{len(units)} recovered AUs, {len(errors)} transport errors')
    if errors:
        sys.exit(1)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as err:
        sys.exit(str(err))
