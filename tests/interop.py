#!/usr/bin/env python3
"""Compare libdrtv packet output with the independent DRTV reference tools."""
from pathlib import Path
import random
import subprocess as sp
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from bearer import PROFILES
from receive import units_from_msc
from transport import H, DU_MAX, IDLE, append_du


def verify(raw, profile, count, pictures):
    groups = []
    for flags, epoch, seq, pts, data in units_from_msc(raw, profile):
        if not seq:
            groups.append([])
        groups[-1].append((pts, data))
    assert len(groups) == count
    packets = []
    for index, group in enumerate(groups):
        assert len(group) == pictures
        step = 180000 // len(group)
        for i, (pts, data) in enumerate(group):
            assert pts == (index+1)*180000 + i*step
            delta = pts - (len(packets)//profile.slots)*profile.frame_ticks
            for off in range(0, len(data), DU_MAX):
                h = H.pack(0x10 if i else 0x13, (index+1) % 256, i, delta,
                           len(data), off, zlib.crc32(data))
                append_du(packets, h + data[off:off+DU_MAX])
        assert len(packets)-index*profile.blocks*profile.slots <= profile.budget
        while len(packets) < (index+1)*profile.blocks*profile.slots:
            append_du(packets, IDLE)
    assert b''.join(packets) == raw


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    binary = sys.argv[1]
    if sys.argv[2:] == ['--live']:
        # A noisy sequence cannot fit in Mode B. The next interval has
        # low complexity and must recover without shifting its PTS.
        n = 20 * 192 * 144 * 3 // 2
        random_bytes = random.Random(5).getrandbits(8*n).to_bytes(n, 'little')
        source = random_bytes + bytes([128])*n + b'tail'
        cmd = [binary, '--live', 'b', '192', '144', '10', '30']
        result = sp.run(cmd, input=source, capture_output=True, timeout=20, check=True)
        assert b'over-budget' in result.stderr and b'interval=1 qp=35' in result.stderr, result.stderr
        raw = result.stdout
        assert len(raw) == 2*5*12*124
        assert all(raw[i+1:i+3] == b'\x01\x00' for i in range(0, len(raw)//2, 124))
        units = list(units_from_msc(raw, PROFILES['b']))
        assert units and units[0][:4] == (19, 2, 0, 360000), result.stderr
        sys.exit(0)
    # Exercise both full-rate SD settings through the Mode E packetizer.
    for height, fps, sar in [(480, 30, '32:27'), (576, 25, '16:15')]:
        cmd = [binary, '--file', 'e', '720', str(height), str(fps), '43', sar]
        source = bytes([128]) * (720 * height * 3 * fps)
        raw = sp.run(cmd, input=source, stdout=sp.PIPE, check=True).stdout
        verify(raw, PROFILES['e'], 1, 2 * fps)
    frame = bytes([128]) * (192*144*3//2)
    for mode, fps, n in [('e', '30', 60), ('e', '25', 50), ('e', '15', 30), ('e4', '12.5', 25), ('a', '10', 20), ('b', '8', 16)]:
        cmd = [binary, '--file', mode, '192', '144', fps, '41']
        raw = sp.run(cmd, input=frame*(2*n), stdout=sp.PIPE, check=True).stdout
        verify(raw, PROFILES[mode], 2, n)
        assert sp.run(cmd, input=frame, capture_output=True).returncode != 0
