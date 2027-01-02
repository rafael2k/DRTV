"""Reproduce the acquisition and erasure measurements of clauses 9 to 12."""
import argparse
import csv
from collections import Counter
from math import gcd
from pathlib import Path
from statistics import median
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import verify as mdi  # The existing checker first validates all four input captures.

# Capture, application directory, entry point, frame duration in ms, packet period,
# directory span, number of frames. All three applications occupy stream 1.
CASES = (
    ('notice', 'ginga-notice', 'main.ncl', 400, 14, 2, 50),
    ('html', 'ginga-html', 'index.html', 400, 17, 1, 50),
    ('mode-e', 'ginga-guide', 'main.ncl', 100, 39, 2, 160),
)
PACKETS = 4
LENGTH = 68
STREAM = b'str1'


def verify_schedule(frames, period, span):
    """Check all spans, including the final partial carousel."""
    segments = {}
    for frame_index, frame in enumerate(frames):
        stream = frame[STREAM]
        for k in range(PACKETS):
            pos = (frame_index * PACKETS + k) % period
            packet = stream[k * LENGTH:(k + 1) * LENGTH]
            mdi.crc(packet)
            flags = packet[0]
            mdi.check(not flags & 0x30, 'packet ID')
            mdi.check(bool(flags & 128) == (pos == 0 or pos >= span), 'first packet')
            mdi.check(bool(flags & 64) == (pos >= span - 1), 'last packet')
            if flags & 128:
                start = 1 + bool(flags & 8)
                mdi.check(packet[start] == (0x76 if pos == 0 else 0x74), 'group order')
                if pos >= span:
                    # Body identifier and segment number must recur at this position.
                    key = (packet[start + 5:start + 7], packet[start + 2:start + 4])
                    mdi.check(segments.setdefault(pos, key) == key, 'segment changed')
    mdi.check(len(set(segments.values())) == period - span, 'duplicate segment')


def directory(payload, entry, files):
    size = int.from_bytes(payload[11:13], 'big')
    index = bytes([0xe2, len(entry) + 1, 1]) + entry.encode()
    mdi.check(index in payload[13:13 + size], 'entry point')
    pos = 13 + size
    names = {}
    while pos < len(payload):
        tid = payload[pos:pos + 2]
        header = int.from_bytes(payload[pos + 2:pos + 9], 'big')
        end = pos + 2 + ((header >> 15) & 8191)
        mdi.check(pos + 12 < end <= len(payload) and tid not in names, 'object header')
        ext = payload[pos + 9:end]
        mdi.check(ext[:3] == bytes([0xcc, len(ext) - 2, 0x40]), 'ContentName')
        key = ext[3:].decode('ascii')
        mdi.check(key in files and len(files[key]) == header >> 28, 'body size')
        names[tid] = key
        pos = end
    mdi.check(sorted(names.values()) == sorted(files), 'inventory')
    return names


def units(frames, join, loss):
    """A missing frame cuts the current data unit. Keep the original frame count."""
    elapsed = 0

    def span(first, end):
        nonlocal elapsed
        for offset in range(first, end):
            elapsed = offset + 1
            yield frames[join + offset]

    # Each invocation of groups starts without a partial data unit.
    if loss >= 0:
        yield from ((elapsed, unit) for unit in mdi.groups(span(0, loss), STREAM, LENGTH))
    for unit in mdi.groups(span(loss + 1, len(frames) - join), STREAM, LENGTH):
        yield elapsed, unit


def receive(groups, loss, policy, entry, files):
    """Reference receiver for the three policies on an unchanged carousel."""
    bodies, last, names = {}, {}, None
    for frame, group in groups:
        if policy == 'restart' and frame <= loss:
            continue
        payload = bytes(group[9:-2])
        mdi.check(len(payload) == int.from_bytes(group[7:9], 'big'), 'group length')
        tid = bytes(group[5:7])
        segment = int.from_bytes(group[2:4], 'big')
        index = segment & 32767
        if group[0] == 0x76:
            mdi.check(segment == 32768, 'segmented directory')
            current = directory(payload, entry, files)
            mdi.check(names is None or names == current, 'directory changed')
            names = current
        elif group[0] == 0x74:
            if names is None and policy != 'early':
                continue
            parts = bodies.setdefault(tid, {})
            mdi.check(parts.setdefault(index, payload) == payload, 'conflicting segments')
            if segment & 32768:
                mdi.check(last.setdefault(tid, index) == index, 'conflicting final index')
        else:
            raise ValueError('unexpected group type')
        if not names or names.keys() != last.keys():
            continue
        if all(set(bodies[t]) == set(range(last[t] + 1)) for t in names):
            for t, name in names.items():
                data = b''.join(bodies[t][s] for s in range(last[t] + 1))
                mdi.check(data == files[name], 'body mismatch')
            return frame
    raise ValueError('recording exhausted')


def predict(period, span, join, loss, policy):
    """Calculate the waiting time from the schedule alone, without any object data."""
    first = join * PACKETS
    start = first + (loss + 1) * PACKETS if policy == 'restart' else first

    def available(a, b):
        return a >= start and (loss < 0 or (b-first)//PACKETS < loss or
                               (a-first)//PACKETS > loss)

    seen = set()
    have_directory = False
    for pos in range(start, start + 5 * period):
        k = pos % period
        if k == span - 1 and available(pos - span + 1, pos):
            have_directory = True
        if k >= span and (have_directory or policy == 'early') and available(pos, pos):
            seen.add(k)
        if have_directory and len(seen) == period - span:
            return (pos - first) // PACKETS + 1
    raise ValueError('incomplete schedule')


def trials(dream):
    for name, folder, entry, ms, period, span, size in CASES:
        frames = list(mdi.frames((mdi.root / (name + '.mdi')).read_bytes()))
        mdi.check(len(frames) == size, 'recording length')
        verify_schedule(frames, period, span)
        app = mdi.root / folder
        files = {f.relative_to(app).as_posix(): f.read_bytes()
                 for f in sorted(app.rglob('*')) if f.is_file()}
        for join in range(period // gcd(period, PACKETS)):
            phase = PACKETS * join % period
            wait = (-phase) % period
            extra = span - phase if 0 < phase < span else 0
            full = (period + PACKETS - 1) // PACKETS
            for loss in range(-1, full):
                groups = list(units(frames, join, loss))
                times = []
                for policy in ('restart', 'directory', 'early'):
                    count = receive(groups, loss, policy, entry, files)
                    mdi.check(count == predict(period, span, join, loss, policy), 'model')
                    times.append(count)
                if loss == -1:
                    for delay, count in zip((wait, wait, extra), times):
                        mdi.check(count == (period + delay + PACKETS - 1) // PACKETS,
                                  'intact schedule')
                mdi.check(times[0] >= times[1] >= times[2], 'policy order')
                if dream:
                    print(name, join, loss, times[2], entry, len(files), file=dream)
                    for path, data in files.items():
                        print(path, data.hex(), file=dream)
                    for frame, unit in groups:
                        if frame > times[2]:
                            break
                        print(frame, unit.hex(), file=dream)
                    print(0, file=dream)
                yield name, join, loss, ms, *times


def report(rows, out):
    with (out / 'acquisition.csv').open('w', newline='') as f:
        csvout = csv.writer(f, lineterminator='\n')
        csvout.writerow(('capture', 'start_frame', 'erasure_offset', 'frame_ms',
                         'restart_frames', 'directory_frames', 'early_frames'))
        csvout.writerows(rows)
    for name, *_ in CASES:
        for intact in (True, False):
            group = [r for r in rows if r[0] == name and (r[2] == -1) == intact]
            print(name, 'intact' if intact else 'one erasure', len(group), 'cases')
            for i, label in enumerate(('R', 'D', 'E'), 4):
                values = [r[i]*r[3] for r in group]
                print(label, 'min/median/max in ms', min(values), median(values), max(values))
            print('D faster than R', sum(r[5] < r[4] for r in group),
                  'E faster than D', sum(r[6] < r[5] for r in group))
    counts = [Counter(r[i] for r in rows if r[0] == 'mode-e' and r[2] >= 0)
              for i in (4, 5, 6)]
    with (out / 'guide.csv').open('w') as f:
        print('seconds,R,D,E', file=f)
        for i in range(10, 31):
            totals = [sum(n for t, n in freq.items() if t <= i) for freq in counts]
            print(f'{i/10:.1f}', *totals, sep=',', file=f)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--dream', type=Path, help='compiled dream_compare executable')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.dream:
        with subprocess.Popen([str(args.dream.resolve())], stdin=subprocess.PIPE, text=True) as proc:
            results = list(trials(proc.stdin))
        mdi.check(proc.returncode == 0, 'Dream comparison failed')
    else:
        results = list(trials(None))
    mdi.check(len(results) == 566, 'trial count')
    report(results, args.output)
