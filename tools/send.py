#!/usr/bin/env python3
"""Offline video file demo with packet budget enforcement."""
from pathlib import Path
import sys
import zlib
from transport import H, append_du, units, slots, DU_MAX, IDLE
import subprocess as sp
from bearer import PROFILES
def run(*cmd):
    sp.run(list(map(str,cmd)),check=True)
if not __debug__:
    raise RuntimeError("Run without -O")
v=Path(sys.argv[1]).resolve(strict=True)
begin=float(sys.argv[2])
name=sys.argv[3] if len(sys.argv)>3 else 'e'
profile=PROFILES[name]
timeline={'e':[(960,540,15,1,37),(854,480,15,1,37)],
          'a':[(336,188,10,1,35)], 'b':[(336,188,10,1,39)]}[name]
K=profile.slots
packets=[]

for j,(w,h,num,den,q) in enumerate(timeline):
    for half in range(2):
        ix=j*2+half
        numframes=num*2//den
        start=len(packets)
        run('ffmpeg','-loglevel','error','-y','-ss',begin+half*2,'-i',v,'-an','-vf',f'fps={num}/{den},scale={w}:{h}:flags=lanczos,setsar=1','-pix_fmt','yuv420p','-frames:v',numframes,'-f','rawvideo','src.yuv')
        if Path('src.yuv').stat().st_size != numframes*w*h*3//2:
            raise ValueError('Need four seconds of source video at the chosen position')
        while True:
            run('vvencapp','-v','0','-i','src.yuv','-s',f'{w}x{h}','--fps',f'{num}/{den}','-t',4,'--preset','faster','-ip',32,'-rt','none','--additional','GOPSize=8:PicReordering=0:AccessUnitDelimiter=1:POC0IDR=1:LookAhead=0:MCTF=0:BIM=0:MaxParallelFrames=0:QPA=0:GOPQPA=0:NumParallelGOPs=0','-q',q,'-o',f'{ix}.266')
            aus=units(f'{ix}.266')
            assert len(aus)==numframes
            used=sum(slots(len(x)) for x in aus)
            if used<=profile.budget: break
            q+=2
            if q>51: raise ValueError('Clip exceeds the slot budget at maximum QP')
        rate=sum(map(len,aus))/250
        print(ix,w,h,num/den,q,used,rate,flush=True)
        for i,au in enumerate(aus):
            dt=180000+i*(90000*den//num)-profile.frame_ticks*((len(packets)-start)//K)
            for off in range(0,len(au),DU_MAX):
                append_du(packets,H.pack(0x10 if i else 0x13,ix+1,i,dt,len(au),off,zlib.crc32(au))+au[off:off+DU_MAX])
        while len(packets)-start<profile.blocks*K: append_du(packets,IDLE)
Path('video.pkt').write_bytes(b''.join(packets))
