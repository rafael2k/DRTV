#!/usr/bin/env python3
"""Receive a clean Mode E or 20 kHz DRM30 VVC file capture. No encoder-side files needed."""
from bearer import PROFILES
import binascii
import json
from pathlib import Path
import subprocess as sp
import sys
import zlib
from transport import H, WIRE, IDLE, DU_MAX

def require(test, reason):
    if not test:
        raise ValueError(reason)

def units_from_msc(raw, profile=PROFILES['e']):
    """Cold join on the first complete offset-zero random access unit."""
    require(len(raw) % profile.stream_bytes == 0, 'partial MSC frame')
    du = bytearray()
    au = bytearray()
    first = None
    ci = None
    active = False
    for k in range(len(raw)//WIRE):
        p = raw[k*WIRE:(k+1)*WIRE]
        require(binascii.crc_hqx(p[:-2],0xffff)^0xffff == int.from_bytes(p[-2:],'big'), 'CRC16')
        if p[0]&0x30:
            continue  # Other packet IDs have independent continuity counters.
        require(ci is None or ci==p[0]&7,'continuity')
        ci = ((p[0]&7)+1)%8
        if p[0]&128:
            require(first is None, 'incomplete data unit')
            first = k
        if first is None:
            continue
        if p[0]&8:
            require(p[0]&64 and p[1]<121 and not any(p[2+p[1]:-2]),'padding')
            du.extend(p[2:2+p[1]])
        else:
            du.extend(p[1:-2])
        require(len(du)<=8*121, 'oversize data unit')
        if not p[0]&64:
            continue
        payload, frame = bytes(du), first//profile.slots
        first = None
        du.clear()
        if payload==IDLE:
            require(not au,'interrupted AU')
            continue
        require(len(payload)>H.size, 'short application header')
        flags,epoch,seq,delta,size,offset,crc = H.unpack_from(payload)
        require(flags in (16,18,19) and delta<=450000, 'unsupported version, codec or flags')
        if not active and (offset or not flags&2):
            continue
        active = True
        key = (flags,epoch,seq,delta,size,crc)
        if not offset:
            identity,pts = key,frame*profile.frame_ticks+delta
        require(offset==len(au) and key==identity, 'fragment mismatch')
        au.extend(payload[H.size:])
        require(len(au)<=size and (len(au)==size or len(payload)==DU_MAX+H.size),'AU length')
        if len(au)==size:
            require(zlib.crc32(au)==crc,'AU CRC32')
            yield flags,epoch,seq,pts,bytes(au)
            au.clear()

def receive(path, count, name='e'):
    # Lab sequences are closed every 2 seconds. Validate exact timing before
    # mapping a constant PTS step to the presentation file's frame rate.
    chunk = []
    end = None
    n = 0
    with open('playlist.txt','w') as playlist:
        for flags,epoch,seq,pts,data in units_from_msc(path.read_bytes(),PROFILES[name]):
            if not chunk:
                require(flags==19 and seq==0,'expected a closed sequence')
                require(end is None or pts==end,'PTS gap')
                begin, current = pts,epoch
            else:
                require(flags==16 and seq==len(chunk) and epoch==current,'sequence')
                if seq==1:
                    step = pts-begin
                    require(step in (11250,9000,7200,6000,3600,3000),'unsupported PTS cadence')
                require(pts==begin+seq*step,'presentation time')
            chunk.append(data)
            if seq and (seq+1)*step==180000:
                render(n,chunk,step,begin,name)
                playlist.write(f"file 'play-{n}.mkv'\nduration 2.000\n")
                end = begin+180000
                chunk.clear()
                n+=1
                if n==count:
                    break
    require(n==count,'incomplete capture')
    sp.run(['ffmpeg','-loglevel','error','-y','-f','concat','-i','playlist.txt','-c','copy','receiver.mkv'],check=True)

def render(n,chunk,step,pts,name):
    coded = Path(f'rx-{n}.266')
    coded.write_bytes(b''.join(chunk))
    meta = json.loads(sp.check_output(['ffprobe','-v','error','-show_entries',
        'stream=width,height,pix_fmt','-of','json',coded]))['streams'][0]
    w,h = meta['width'],meta['height']
    require(0<w<=960 and 0<h<=576 and meta['pix_fmt']=='yuv420p10le','unsupported format')
    sp.run(['vvdecapp','-v','0','-t','2','-b',coded,'-o','decoded.yuv'],check=True)
    require(Path('decoded.yuv').stat().st_size==w*h*3*len(chunk),'decoded size')
    title='DRM+' if name=='e' else 'DRM30  '+name.upper()+'  20 kHz'
    label=f'{title}    /    H.266     •     {w} × {h}     •     {90000/step:g} fps     •     {coded.stat().st_size/250:.1f} kbit/s'
    print('PTS',pts,label,flush=True)
    filters = ('pad=960:640:(ow-iw)/2:(576-ih)/2:0x142E42,setsar=1,'
               f'drawtext=font=Lato:text={label}:fontcolor=white:fontsize=23:x=(w-text_w)/2:y=597,format=yuv420p')
    sp.run(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','yuv420p10le',
        '-video_size',f'{w}x{h}','-framerate',f'90000/{step}','-i','decoded.yuv','-vf',filters,
        '-c:v','libx264','-preset','ultrafast','-qp','0','-an',f'play-{n}.mkv'],check=True)

if __name__=='__main__':
    receive(Path(sys.argv[1]),int(sys.argv[2]),sys.argv[3] if len(sys.argv)>3 else 'e')
