"""Measure empty-cache acquisition at every distinct frame-aligned carousel start."""
import importlib.util
import sys
from math import gcd
from pathlib import Path
from statistics import median

base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / 'docs/ginga'
spec = importlib.util.spec_from_file_location('verifier', base / 'verify.py')
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)  # Also verifies the four source captures.

PACKET_BYTES = 68
STREAM = b'str1'


def cycle(frames):
    """The supplied captures start at a directory and repeat at a fixed period."""
    packets_per_frame, extra = divmod(len(frames[0][STREAM]), PACKET_BYTES)
    v.check(packets_per_frame > 0 and not extra, 'frame size')
    starts = []
    for frame_index, frame in enumerate(frames):
        stream = frame[STREAM]
        v.check(len(stream) == packets_per_frame * PACKET_BYTES, 'allocation change')
        for index in range(packets_per_frame):
            pos = PACKET_BYTES * index
            flags = stream[pos]
            # Start of data unit, followed by an optional useful-length octet.
            if flags & 0x80 and stream[pos + 1 + bool(flags & 8)] == 0x76:
                starts.append(frame_index * packets_per_frame + index)
    v.check(len(starts) >= 2 and starts[0] == 0, 'missing initial directory or repetition')
    period = starts[1]
    v.check(starts == list(range(0, len(frames) * packets_per_frame, period)),
            'irregular directory repetition')
    return period, packets_per_frame


def directory(payload, entry, source):
    size = int.from_bytes(payload[11:13], 'big')
    index = bytes([0xe2, len(entry) + 1, 1]) + entry.encode()
    v.check(index in payload[13:13 + size], 'entry point')
    pos = 13 + size
    files = {}
    while pos < len(payload):
        tid = payload[pos:pos + 2]
        header = int.from_bytes(payload[pos + 2:pos + 9], 'big')
        end = pos + 2 + ((header >> 15) & 8191)
        v.check(pos + 12 < end <= len(payload) and tid not in files, 'MOT header')
        ext = payload[pos + 9:end]
        v.check(ext[:3] == bytes([0xcc, len(ext) - 2, 0x40]), 'ContentName')
        key = ext[3:].decode('ascii')
        v.check(key in source and len(source[key]) == header >> 28, 'body size')
        files[tid] = key
        pos = end
    v.check(sorted(files.values()) == sorted(source), 'inventory')
    return files


def acquire(frames, join, entry, source):
    """Count complete logical frames up to the last matching object."""
    elapsed = 0

    def data():
        nonlocal elapsed
        for elapsed, frame in enumerate(frames[join:], 1):
            yield frame

    files = {}
    objects = {}
    for group in v.groups(data(), STREAM, PACKET_BYTES):
        payload = bytes(group[9:-2])
        v.check(len(payload) == int.from_bytes(group[7:9], 'big'), 'group length')
        if group[0] == 0x76:
            v.check(group[2:4] == b'\x80\x00', 'segmented directory')
            files = directory(payload, entry, source)
            objects = {}
        elif group[0] == 0x74 and files:
            tid = bytes(group[5:7])
            v.check(tid in files, 'unknown object')
            objects.setdefault(files[tid], bytearray()).extend(payload)
            if group[2] & 128 and objects == source:
                return elapsed
    raise ValueError(f'{entry} incomplete at frame {join}')


def measure(name, folder, entry, frame_ms):
    frames = list(v.frames((v.root / (name + '.mdi')).read_bytes()))
    app = v.root / folder
    source = {p.relative_to(app).as_posix(): p.read_bytes() for p in app.rglob('*') if p.is_file()}
    period, q = cycle(frames)
    # Advancing one frame moves q packets in a cycle of length period.
    phases = period // gcd(period, q)
    results = []
    for join in range(phases):
        elapsed = acquire(frames, join, entry, source)
        wait = (-q * join) % period
        expected = (period + wait + q - 1) // q
        v.check(elapsed == expected, f'{name} join {join} timing')
        results.append(elapsed * frame_ms)
    print(name, 'period (packets)', period, 'phases', phases, 'min/median/max (ms)',
          min(results), median(results), max(results), 'all (ms)', results)


measure('notice', 'ginga-notice', 'main.ncl', 400)
measure('html', 'ginga-html', 'index.html', 400)
measure('mode-e', 'ginga-guide', 'main.ncl', 100)
