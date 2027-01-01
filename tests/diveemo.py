#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Transport regression checks with hand-specified headers and split positions."""
from pathlib import Path
import random
import sys
import unittest

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'tools'))
import diveemo as d


def read(fields):
    r = d.Reader()
    out = [au for field in fields for au in r.feed(field)]
    r.finish()
    return out, r.errors


class TestDiveemo(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(d.crc8(b'123456789'), 0x4b)
        self.assertEqual(d.crc16(b'123456789'), 0xd64e)
        self.assertEqual(d.fac(0).hex(), '0b020d0000101d8088')
        self.assertEqual(d.type5().hex(), '1c50005456000030000580902019200c')

    def test_continuation_and_timestamp_wrap(self):
        units = [d.AU(0, 65535, b'abcd', True), d.AU(1, 65536, b'efghijklmnop')]
        a, b = d.frames(units, 32)
        # 2 entries in reverse order. First AU at byte 2, second at byte 6.
        self.assertEqual(a.hex(), '02016162636465666768696a6b6c2006000c0000403ed110020004ffffd30961')
        self.assertEqual(b[2:6], b'mnop')
        self.assertEqual(read([a, b]), ([units[0], d.AU(1, 0, units[1].data)], []))
        self.assertEqual(read([b]), ([], []))  # late acquisition

    def test_local_recovery(self):
        units = [d.AU(i % 2, i, b'abc') for i in range(3)]
        frame, = d.frames(units, 38)
        for pos, reason in [(2, 'AU CRC'), (-1, 'entry CRC')]:
            damaged = bytearray(frame)
            damaged[pos] ^= 1
            self.assertEqual(read([damaged]), (units[1:], [(0, reason)]))
        bad = bytearray(frame)
        bad[1] ^= 1
        self.assertEqual(read([bad, frame]), (units, [(0, 'missing or invalid frame header')]))

    def test_discontinuity(self):
        first = d.AU(0, 0, bytes(57))
        second = d.AU(1, 42, b'next')
        a, b, c = d.frames([first, second], 32)
        self.assertEqual(b[0], 0)
        self.assertEqual(read([a])[1], [(0, 'truncated AU')])
        self.assertEqual(read([a, b'', c]), ([second], [(1, 'missing or invalid frame header')]))
        self.assertEqual(read([a, b, c]), ([first, second], []))

    def test_boundaries(self):
        rng = random.Random(5456)
        for size in (12, 31, 512, 2749, 4096):
            units = [d.AU(i % 2, i, rng.randbytes(rng.randint(1, 71))) for i in range(160)]
            packed = list(d.frames(units, size))
            self.assertTrue(all(len(f) == size for f in packed))
            self.assertEqual(read(packed), (units, []))
        tiny = [d.AU(0, i, b'x') for i in range(130)]
        self.assertEqual(read(d.frames(tiny, 4096)), (tiny, []))
        with self.assertRaises(ValueError):
            list(d.frames([d.AU(0, 0, bytes(65536))]))

    def test_lab_losses(self):
        raw = (root / 'vectors/diveemo-lab.mdi').read_bytes()
        fields = [t[b'str0'] for t in d.af_packets(raw)]
        ref, errors = read(fields)
        self.assertFalse(errors)
        starts = []
        losses = []
        for i, f in enumerate(fields):
            if f == d.IDLE:
                continue
            got, errors = read(fields[:i]+[b'']+fields[i+1:])
            self.assertTrue(errors)
            kept = set(got)
            self.assertEqual(got, [u for u in ref if u in kept])
            missing = [u for u in ref if u not in kept]
            video = [u for u in missing if u.stream == d.VIDEO]
            # Count dependent pictures through the next two-second IDR.
            lost = 16-(video[0].ms//125)%16 if video else 0
            losses.append((bool(video), len(video), len(missing)-len(video), lost))
            for j in range(f[0]):
                pos = len(f)-(j+1)*d.ENTRY.size
                tag = d.ENTRY.unpack_from(f, pos)[0]
                if tag >> 13 != d.PAD:
                    starts.append((i, pos, tag & 4095))
        self.assertEqual(tuple(map(sum, zip(*losses))), (13, 69, 193, 140))
        self.assertEqual(len(starts), len(ref))
        for index, (i, entry, payload) in enumerate(starts):
            for offset in (entry, payload):
                damaged = bytearray(fields[i])
                damaged[offset] ^= 1
                got, errors = read(fields[:i]+[damaged]+fields[i+1:])
                self.assertTrue(errors)
                self.assertEqual(got, ref[:index]+ref[index+1:])

    def test_mdi(self):
        sample = (root / 'vectors/diveemo-lab.mdi').read_bytes()
        packets = list(d.af_packets(sample))
        self.assertEqual(len(packets), 51)
        for i, t in enumerate(packets):
            self.assertEqual(t[b'fac_'], d.fac(i))
            self.assertEqual(len(t[b'str0']), d.FIELD)
            if i % 3 == 0:
                self.assertTrue(d.lab_service(t[b'sdc_']))
                self.assertFalse(d.lab_service(t[b'sdc_'][:-2]+b'\0\0'))
        units, errors = d.recover(sample)
        self.assertEqual(errors, [])
        self.assertEqual(units, d.recover(sample, guarded=True)[0])
        self.assertEqual([u.ms for u in units if u.stream == 0], list(range(0, 8000, 125)))
        self.assertEqual(sum(u.stream == 1 for u in units), 189)
        self.assertEqual([u.ms for u in units if u.intra], [0, 2000, 4000, 6000])
        video = b''.join(u.data for u in units if not u.stream)
        audio = b''.join(d.adts_header(len(u.data))+u.data for u in units if u.stream == 1)
        self.assertEqual(d.multiplex(video, audio), sample)
        with self.assertRaisesRegex(ValueError, 'exceeds budget'):
            d.multiplex(video + bytes(20000), audio)


if __name__ == '__main__':
    unittest.main()
