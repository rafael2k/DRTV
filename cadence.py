#!/usr/bin/env python3
"""Build/check the twelve-format Mode E vector. Run from the matrix directory."""
import sys
import zlib
from pathlib import Path
from transport import H, WIRE, IDLE, append_du, units, DU_MAX, slots

K = 10
FRAME = 9000
LEAD = 180000

def clock_test():
    for step, count in [(9000,20),(7200,25),(6000,30)]:
        starts = [i*count*step//FRAME for i in range(51)]
        assert starts[-1] == 1000
        assert starts[:50] == list(range(0,1000,20))
        print(count*50, 'pictures in', starts[-1], 'logical frames')

def vector():
    packets = []
    time = 0
    for epoch,(w,h,num,q) in enumerate([(w,h,n,q) for w,h,q in
        [(336,188,38),(320,240,40),(720,480,41),(720,576,41)]
        for n in (10,25,15)],1):
        name = f'vvc-{w}-{h}-{num}-{q}.266'
        aus = units(name)
        ticks = {10:9000,25:7200,15:6000}[num]
        assert len(aus)==180000//ticks
        start = len(packets)
        assert start == time//FRAME*K
        for seq,au in enumerate(aus):
            f = len(packets)//K
            delta = time + LEAD - FRAME*f
            assert 0 < delta <= 450000
            flags = 0x10 if seq else 0x13
            assert 0<len(au)<=65535
            for off in range(0,len(au),DU_MAX):
                head = H.pack(flags,epoch,seq,delta,len(au),off,zlib.crc32(au))
                append_du(packets,head+au[off:off+DU_MAX])
            assert ((len(packets)+K-1)//K)*FRAME < time+LEAD
            time += ticks
        used = len(packets)-start
        assert used==sum(slots(len(x)) for x in aus)<=18*K
        while len(packets)<time//FRAME*K:
            append_du(packets,IDLE)
        print(name,len(aus),used,'slots')
    return b''.join(packets)

if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    clock_test()
    data=vector()
    Path('video.pkt').write_bytes(data)
    if len(sys.argv)>1:
        recovered = Path(sys.argv[1]).read_bytes()
        first = recovered.find(data)
        assert first>=0 and first%(K*WIRE)==0
        print(len(data),'bytes identical at frame',first//(K*WIRE))
