#!/usr/bin/env python3
"""Offline packet vector and reassembly checks for the paper. No RF output."""
import binascii
import struct
import sys
import zlib
from pathlib import Path
from bench import P, DU_MAX, slots, units

H = struct.Struct('>BBHIHHI')
K, PERIOD = 4, 20
WIRE = P + 3
IDLE = b'\x00'

def pkt(payload, first, last, ci):
    padded = len(payload)<P
    if padded:
        payload = (bytes([len(payload)])+payload).ljust(P,b'\0')
    h = (first<<7) | (last<<6) | (padded<<3) | (ci&7)
    body = bytes([h])+payload
    return body + (binascii.crc_hqx(body,0xffff)^0xffff).to_bytes(2,'big')

def append_du(packets, du):
    for i in range(0,len(du),P):
        packets.append(pkt(du[i:i+P],i==0,i+P>=len(du),len(packets)))

def encode(aus, codec):
    packets = []
    for i,au in enumerate(aus):
        flags = 0x10 | codec<<2 | (3 if i==0 else 0)
        delta = 180000 + i*11250 - (len(packets)//K)*9000
        for off in range(0,len(au),DU_MAX):
            head = H.pack(flags,codec+1,i,delta,len(au),off,zlib.crc32(au))
            append_du(packets,head+au[off:off+DU_MAX])
    assert len(packets)==sum(slots(len(x)) for x in aus)<=18*K
    while len(packets)<PERIOD*K:
        append_du(packets,IDLE)
    return b''.join(packets)

def reassemble(blob):
    # Strict check for this known two-second conformance vector, not a live demux.
    assert len(blob)==WIRE*K*PERIOD
    segment = bytearray()
    outputs = []
    du = bytearray()
    start = None
    idle = False
    for pos in range(0,len(blob),WIRE):
        p = blob[pos:pos+WIRE]
        assert binascii.crc_hqx(p[:-2],0xffff)^0xffff==int.from_bytes(p[-2:],'big')
        assert p[0]&0x37 == (pos//WIRE)%8
        if p[0]&128:
            assert not du
            if not segment:
                start = pos//WIRE//K
        else:
            assert du
        data = p[1:-2]
        if p[0]&8:
            assert data[0]<P and not any(data[1+data[0]:])
            data = data[1:1+data[0]]
        du.extend(data)
        assert len(du)<=8*P
        if not (p[0]&64):
            continue
        if du==IDLE:
            assert not segment
            idle = True
        else:
            assert not idle and len(du)>H.size
            flags,epoch,seq,dt,size,off,crc = H.unpack_from(du)
            assert off==len(segment) and seq==len(outputs)
            if off==0:
                identity = flags,epoch,seq,dt,size,crc
            assert identity==(flags,epoch,seq,dt,size,crc)
            assert flags in (0x10,0x14,0x13,0x17) and (flags&3)==(3 if seq==0 else 0)
            assert epoch==1+((flags>>2)&3)
            assert start*9000+dt==180000+seq*11250
            segment.extend(du[H.size:])
            assert len(segment)<=size
            if len(segment)==size:
                assert zlib.crc32(segment)==crc
                outputs.append(bytes(segment))
                segment.clear()
        du.clear()
    assert not du and not segment and len(outputs)==16
    return outputs

def main():
    if not __debug__:
        raise RuntimeError('Run without -O so validation checks are enabled')
    cycle = bytearray()
    for c,file in enumerate(['vvc36.266','av2160.ivf']):
        aus = units(file)
        data = encode(aus,c)
        assert reassemble(data)==aus
        bad = bytearray(data)
        bad[120]^=1
        try:
            reassemble(bad)
        except AssertionError:
            pass
        else:
            raise RuntimeError('corruption undetected')
        print(file,len(data),data[1:17].hex(),data[:WIRE].hex())
        cycle.extend(data)
    Path('video.pkt').write_bytes(cycle)
    if len(sys.argv)>1:
        recovered = Path(sys.argv[1]).read_bytes()
        first = recovered.find(cycle)
        assert first>=0 and first%(K*WIRE)==0
        print('complete cycles:',recovered.count(cycle),'first at logical frame offset',first//(K*WIRE))
        p = first
        for c,file in enumerate(['vvc36.266','av2160.ivf']):
            data = recovered[p:p+len(cycle)//2]
            aus = reassemble(data)
            assert aus==units(file)
            if c==0:
                Path('received.266').write_bytes(b''.join(aus))
            else:
                # Restore IVF file/record headers only for the test decoder.
                out=Path(file).read_bytes()[:32]
                for i,au in enumerate(aus):
                    out+=struct.pack('<IQ',len(au),i)+au
                Path('received.ivf').write_bytes(out)
            p+=len(cycle)//2
        print('All recovered access units identical')
if __name__=='__main__':
    main()
