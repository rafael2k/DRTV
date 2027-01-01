"""Measure application acquisition from lossless MDI frames with known stream mapping."""
from collections import Counter
from pathlib import Path
from statistics import median
import importlib.util
import sys

ginga = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[1] / 'docs/ginga'
spec = importlib.util.spec_from_file_location('verifier', ginga / 'verify.py')
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)


def measure(name, directory, entry, ms):
    records = list(v.frames((v.root / (name + '.mdi')).read_bytes()))
    app = v.root / directory
    source = {p.relative_to(app).as_posix():p.read_bytes() for p in app.rglob('*') if p.is_file()}
    counts = []
    for join in range(30):
        if join >= len(records):
            raise ValueError('Missing start frame')
        # Count whole logical frames, including the frame that completes the set.
        def data():
            for n, record in enumerate(records[join:], 1):
                data.elapsed = n
                yield record
        files = {}
        for group in v.groups(data(), b'str1', 68):
            payload = bytes(group[9:-2])
            v.check(len(payload)==int.from_bytes(group[7:9],'big'), 'group length')
            if group[0]==0x76:
                v.check(group[2:4]==b'\x80\x00' and entry.encode() in payload,'directory')
                off = 13 + int.from_bytes(payload[11:13], 'big')
                files, objects = {}, {}
                while off < len(payload):
                    tid = payload[off:off+2]
                    h = int.from_bytes(payload[off+2:off+9], 'big')
                    end = off + 2 + ((h >> 15) & 8191)
                    v.check(off+12 < end <= len(payload) and tid not in files,'file header')
                    key = payload[off+12:end].decode('ascii')
                    v.check(key in source and len(source[key])==h>>28, 'body size')
                    files[tid] = key
                    off = end
                v.check(sorted(files.values())==sorted(source),'inventory')
            elif group[0]==0x74 and files:
                tid=bytes(group[5:7])
                objects.setdefault(files[tid],bytearray()).extend(payload)
                if group[2]&128 and objects==source:
                    counts.append(ms*data.elapsed)
                    break
        else:
            raise ValueError(f'{name} incomplete at {join}')
    print(name, 'starts',len(counts),'min/median/max (ms)',min(counts),median(counts),max(counts),sorted(Counter(counts).items()))


measure('notice','ginga-notice','main.ncl',400)
measure('html','ginga-html','index.html',400)
measure('mode-e','ginga-guide','main.ncl',100)
