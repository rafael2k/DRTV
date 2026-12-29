#!/usr/bin/env python3
"""Compare 1.2 s and 2 s VVC random access intervals on identical source frames."""
import json, tempfile, subprocess as sp
from pathlib import Path
import numpy as np
from bench import units, slots

def run(*cmd):
    sp.run(list(map(str,cmd)),check=True,stdout=sp.DEVNULL)

def experiment(work):
    w,h,rate,seconds=336,188,15,12
    size=w*h*3//2
    src=work/'input.yuv'
    run('ffmpeg','-loglevel','error','-f','lavfi','-i',f'testsrc2=size={w}x{h}:rate={rate}',
        '-frames:v',seconds*rate,'-pix_fmt','yuv420p',src)
    data=src.read_bytes()
    assert len(data)==seconds*rate*size
    for length in (18,30):
        segment,encoded,raw=(work/f'part.{s}' for s in ('yuv','266','raw'))
        for i in range(0,seconds*rate,length):
            segment.write_bytes(data[i*size:(i+length)*size])
            run('vvencapp','-v',0,'-i',segment,'-s',f'{w}x{h}','--fps','15/1','-t',4,
                '--preset','faster','-ip',32,'-rt','none','--additional',
                'GOPSize=8:PicReordering=0:AccessUnitDelimiter=1:POC0IDR=1:LookAhead=0:MCTF=0:BIM=0:MaxParallelFrames=0:QPA=0:GOPQPA=0:NumParallelGOPs=0',
                '-q',38,'-o',encoded)
            aus=units(str(encoded))
            assert len(aus)==length
            run('vvdecapp','-t',1,'-b',encoded,'-o',raw)
            x=np.fromfile(segment,'u1').reshape(length,-1)[:,:w*h].astype(float)
            assert raw.stat().st_size==length*size*2
            y=np.fromfile(raw,'<u2').reshape(length,-1)[:,:w*h]/4.
            lengths=[len(u) for u in aus]
            print(json.dumps(dict(start=i,frames=length,bytes=lengths,slots=sum(map(slots,lengths)),
                mse=float(np.mean((x-y)**2)))),flush=True)
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as work:
        experiment(Path(work))
