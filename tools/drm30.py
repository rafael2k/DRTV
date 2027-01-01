#!/usr/bin/env python3
"""Read Dream's raw profile M recording and find an intact closed video cycle."""
import argparse
import binascii
from pathlib import Path
from bearer import PROFILES

def require(test, reason):
    if not test:
        raise ValueError(reason)

def af_packets(data):
    pos = 0
    while pos+12 <= len(data):
        require(data[pos:pos+2]==b'AF' and data[pos+8:pos+10]==b'\x90T',
                'expected raw profile M with AF CRC')
        end = pos+10+int.from_bytes(data[pos+2:pos+6],'big')
        if end+2 > len(data):
            break  # interrupted file capture
        crc = binascii.crc_hqx(data[pos:end],0xffff)^0xffff
        require(crc==int.from_bytes(data[end:end+2],'big'),'AF CRC')
        tags = {}
        i = pos+10
        while i<end:
            require(i+8<=end,'tag header truncated')
            size = (int.from_bytes(data[i+4:i+8],'big')+7)//8
            require(i+8+size<=end,'tag length')
            tags[data[i:i+4]]=data[i+8:i+8+size]
            i += 8+size
        yield tags
        pos = end+2

def has_profile(sdc, desc):
    # The low nibble of the first octet contains the AFS index.
    found=set()
    i=1
    while i+2<=len(sdc):
        length=sdc[i]>>1
        if not length or i+2+length>len(sdc):
            break
        entity=sdc[i:i+2+length]
        if entity==b'\x0c'+desc:
            found.add(0)
        if entity==bytes.fromhex('0851c079ffff'):
            found.add(5)
        if entity[1]==0x90:
            found.add(9)
        i+=2+length
    return found=={0,5,9}

def extract(data,profile):
    from receive import units_from_msc
    desc=b'\x05'+profile.audio.to_bytes(3,'big')+profile.stream_bytes.to_bytes(3,'big')
    configured=False
    buf=[]
    last=None
    for t in af_packets(data):
        if has_profile(t.get(b'sdc_',b''),desc):
            configured=True
        count=int.from_bytes(t.get(b'dlfc',b''),'big')
        stream=t.get(b'str1',b'')
        fac=t.get(b'fac_',b'')
        valid=(configured and t.get(b'robm')==bytes([profile.mode]) and
               len(fac)==9 and fac[0]&15==11 and fac[1]&0xe0==0x20 and
               t.get(b'sdci')==desc and len(t.get(b'dlfc',b''))==4 and
               len(stream)==profile.stream_bytes)
        if not valid or (last is not None and count!=(last+1)%2**32):
            buf=[]
        last=count
        if not valid:
            continue
        # The lab carousel starts each cycle with epoch 1, R+D, AU 0.
        # R and D are repeated on continuation fragments. Check offset zero.
        start=(stream[0]&0xf8==0x80 and stream[1:5]==bytes.fromhex('13010000')
               and stream[11:13]==bytes(2))
        if start:
            buf=[]
        if not buf and not start:
            continue
        buf.append(stream)
        if len(buf)==2*profile.blocks:
            cycle=b''.join(buf)
            try:
                pictures=list(units_from_msc(cycle,profile))
                for i,(flags,epoch,seq,pts,_) in enumerate(pictures):
                    require((flags,epoch,seq,pts)==(19 if i%20==0 else 16,
                            1+i//20,i%20,180000+i*9000),'unexpected cycle timing')
                require(len(pictures)==40,'incomplete video cycle')
            except ValueError:
                buf=[]
                continue
            yield count-len(buf)+1,cycle
            buf=[]

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['a','b'])
    parser.add_argument('path',type=Path)
    args=parser.parse_args()
    cycles=list(extract(args.path.read_bytes(),PROFILES[args.mode]))
    require(cycles,'No complete 40-picture cycle with valid service signalling')
    print('Validated cycle starts (DLFC):', [d for d,_ in cycles])
    Path('received.pkt').write_bytes(cycles[0][1])
