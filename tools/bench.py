#!/usr/bin/env python3
"""Measure a two-second, low-delay codec probe.
Run in a scratch directory with vvencapp, vvdecapp, avmenc and avmdec on PATH.
Output is one JSON record per run. See docs/experiments.md for the toolchain.
"""
import json
import math
import re
import resource
import struct
import subprocess as sp
import sys
import time
from pathlib import Path
import numpy as np

W, H, N, FPS = 192, 144, 16, 8
P = 121
DU_MAX = 8 * P - 16

def slots(n):
    q, rem = divmod(n, DU_MAX)
    return 8*q + (math.ceil((rem+16)/P) if rem else 0)

def units(name):
    data = Path(name).read_bytes()
    if name.endswith('.266'):
        # Keep the Annex B prefix with the access unit delimiter that follows it.
        offsets = [m.start() for m in re.finditer(rb'\x00\x00\x00?\x01..', data, re.S)
                   if (m.group()[-1] >> 3) == 20]
        assert offsets[0] == 0
        offsets.append(len(data))
        return [data[a:b] for a,b in zip(offsets,offsets[1:])]
    assert data[:4] == b'DKIF'
    pos = 32
    out = []
    while pos < len(data):
        size, pts = struct.unpack_from('<IQ', data, pos)
        pos += 12
        assert size and pos + size <= len(data)
        out.append(data[pos:pos+size])
        pos += size
    return out

def run(cmd, log):
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.perf_counter()
    with open(log,'wb') as f:
        sp.run(cmd, check=True, stdout=f, stderr=sp.STDOUT)
    end = time.perf_counter()
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    return round(end-start,3), round(after.ru_utime+after.ru_stime-before.ru_utime-before.ru_stime,3)

def probe(codec, qp):
    stem = f'{codec}{qp}'
    yuv = stem + '.yuv'
    if codec == 'vvc':
        bs = stem+'.266'
        enc = ['vvencapp','-i','source.yuv','-s','192x144','-r','8','-t','1','--preset','faster',
               '-ip','16','-rt','none','--additional','GOPSize=8:PicReordering=0:AccessUnitDelimiter=1:POC0IDR=1',
               '-q',str(qp),'-o',bs]
        dec = ['vvdecapp','-t','1','-b',bs,'-o',yuv]
    elif codec == 'av2':
        bs = stem+'.ivf'
        enc = ['avmenc','--ivf','--width=192','--height=144','--fps=8/1','--limit=16',
               '--threads=1','--cpu-used=9','--passes=1','--bit-depth=10','--input-bit-depth=8',
               '--lag-in-frames=0','--auto-alt-ref=0','--end-usage=q','--qp='+str(qp),
               '-o',bs,'source.yuv']
        dec = ['avmdec','--threads=1','--rawvideo','-o',yuv,bs]
    elif codec == 'svt':
        bs=stem+'.ivf'
        enc=['svtav2','-i','source.yuv','-w','192','-h','144','--fps-num','8','--fps-denom','1',
             '--input-depth','8','--pred-struct','1','--lp','1','--preset','5','--crf',str(qp),'-b',bs]
        dec=['avmdec','--threads=1','--rawvideo','-o',yuv,bs]
    else:
        raise ValueError(codec)
    ew, ec = run(enc, stem+'.enc')
    dw, dc = run(dec, stem+'.dec')
    lengths = [len(au) for au in units(bs)]
    assert len(lengths) == N
    plane = W*H
    ref = np.fromfile('source.yuv','u1').reshape(N,plane*3//2)[:,:plane].astype(float)
    ten = Path(yuv).stat().st_size == plane * N * 3
    pix = np.fromfile(yuv,'<u2' if ten else 'u1').reshape(N,plane*3//2)[:,:plane]
    err = ref - pix.astype(float)/(4 if ten else 1)
    psnr = 10*math.log10(255**2/np.mean(err**2))
    print(json.dumps(dict(codec=codec,qp=qp,octets=sum(lengths),kbit_s=sum(lengths)/250,
        packets=sum(map(slots,lengths)),first_packets=slots(lengths[0]),psnr_y=round(psnr,2),
        enc_wall=ew,enc_cpu=ec,dec_wall=dw,dec_cpu=dc,out_bits=10 if ten else 8,units=lengths)),flush=True)

if __name__ == '__main__':
    sp.run(['ffmpeg','-loglevel','error','-f','lavfi','-i','testsrc2=size=192x144:rate=8:duration=2',
            '-pix_fmt','yuv420p','-f','rawvideo','-y','source.yuv'],check=True)
    for q in sys.argv[2:]:
        probe(sys.argv[1],int(q))
