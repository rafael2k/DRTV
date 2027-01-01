#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline recovery and application detection on bundled MDI fixtures."""
import csv
from pathlib import Path
import sys
import unittest

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'tools'))
import diveemo as d
import find_diveemo as find
import recovery as r


class Recovery(unittest.TestCase):
    def test_recorded_erasures(self):
        cases = {'MDI-B': r.read_sequences(root/'vectors/xhe-b.mdi', 637, 5, 6),
                 'MDI-E': r.read_sequences(root/'vectors/xhe-e.mdi', 1390, 20, 8)}
        with (root/'results/recovery.csv').open() as f:
            expected = {(row['case'], int(row['interval']), int(row['erased']), int(row['first'])): row
                        for row in csv.DictReader(f) if row['case'] in cases}
        for name, sequences in cases.items():
            for i, seq in enumerate(sequences):
                for width in (1, 2):
                    for j in range(seq.fields-width+1):
                        row = expected.pop((name, i, width, j))
                        for scheme in ('field', 'parity', 'tail', 'striped'):
                            group = r.encode(seq, scheme)
                            group[j:j+width] = [None]*width
                            got = r.recover(group, seq.stride, scheme)
                            self.assertEqual(got, seq.units[:int(row[scheme])])
                            if name == 'MDI-E' and scheme == 'striped':
                                self.assertEqual(got, seq.units)
        self.assertFalse(expected)

    def test_repair_header_damage(self):
        seq = r.read_sequences(root/'vectors/xhe-e.mdi', 1390, 20, 8)[0]
        group = r.encode(seq, 'parity')
        n = len(seq.parts)
        self.assertIsNotNone(group[n])
        self.assertEqual(group[-2:], [None, None])
        group[0] = None
        self.assertEqual(r.recover(group, seq.stride, 'parity'), seq.units)
        group[n] = bytes([group[n][0] ^ 1]) + group[n][1:]
        self.assertEqual(r.recover(group, seq.stride, 'parity'), [])


class Signalling(unittest.TestCase):
    def test_control(self):
        found = find.inspect(root/'vectors/diveemo-lab.mdi')
        self.assertEqual((found['af'], found['fac27'], found[d.APP_ID]), (51, 51, 17))
        for name in ('xhe-b', 'xhe-e'):
            other = find.inspect(root/f'vectors/{name}.mdi')
            self.assertTrue(other[0xffff])
            self.assertFalse(other[d.APP_ID])

    def test_other_configuration(self):
        # Version flag set, nonzero Short ID and Stream ID, enhancement flag set.
        body = bytes.fromhex('00 04 10 54 56 09 5b 08 54 56 ff')
        self.assertEqual(list(find.applications(body)), [d.APP_ID])
        self.assertEqual(list(find.applications(body[:-1])), [])
        for descriptor in (0x80, 1):  # packet mode or different domain
            self.assertEqual(list(find.applications(body[:7]+bytes([descriptor])+body[8:])), [])

    def test_bad_crc_and_resync(self):
        packet = d.mdi(0, bytes(d.FIELD))
        corrupt = packet[:-1] + bytes([packet[-1] ^ 1])
        self.assertFalse(find.scan(corrupt))
        self.assertEqual(find.scan(b'junk'+corrupt+packet+b'AF')[d.APP_ID], 1)
        damaged = packet[:-2].replace(d.type5(), d.type5()[:-1]+b'\xff')
        found = find.scan(damaged+d.crc16(damaged).to_bytes(2, 'big'))
        self.assertEqual(found['fac27'], 1)
        self.assertFalse(found['sdc'])


if __name__ == '__main__':
    unittest.main()
