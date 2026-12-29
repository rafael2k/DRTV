#!/usr/bin/env python3
"""Dependency-light regression checks against real Mode A RF and Mode B file vectors."""
from pathlib import Path
from drm30 import PROFILES,extract,require
from receive import units_from_msc
from transport import WIRE,slots

vectors=Path(__file__).resolve().parents[1]/'vectors'
for name,file in [('a','airspy-a'),('b','file-b')]:
    p=PROFILES[name]
    data=(vectors/(file+'.rsM')).read_bytes()
    expected=(vectors/(file+'.pkt')).read_bytes()
    runs=list(extract(data,p))
    require(runs and all(payload==expected for _,payload in runs),'cycle mismatch')
    frames=list(units_from_msc(expected,p))
    require(len(frames)==40,'frame count')
    for j in range(2):
        chunk=[row[-1] for row in frames[20*j:20*(j+1)]]
        require(sum(slots(len(x)) for x in chunk)<=p.budget,'slot budget')
        if name=='a':
            require(b''.join(chunk)==(vectors/f'{j}.266').read_bytes(),'VVC mismatch')
    for bad in (expected[:WIRE]+expected[2*WIRE:],bytes([expected[0]^1])+expected[1:]):
        try:
            list(units_from_msc(bad,p))
        except ValueError:
            continue
        raise RuntimeError('missing or damaged packet accepted')
    print(name,len(runs),'cycles matched, 40 pictures per cycle, negative checks passed')
