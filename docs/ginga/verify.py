#!/usr/bin/env python3
"""Check the four supplied finite MDI multiplexes. No radio or player required."""
from pathlib import Path
from binascii import crc_hqx

root = Path(__file__).parent / 'vectors'


def check(ok, where):
    if not ok:
        raise ValueError(where)


def crc(data):
    check(len(data) >= 2 and (crc_hqx(data[:-2], 0xffff) ^ 0xffff) ==
          int.from_bytes(data[-2:], 'big'), 'CRC')


def frames(data):
    pos = 0
    while pos < len(data):
        end = pos+12+int.from_bytes(data[pos+2:pos+6], 'big')
        check(data[pos:pos+2] == b'AF' and end <= len(data), 'AF')
        crc(data[pos:end])
        pos += 10
        tags = {}
        while pos < end-2:
            bits = int.from_bytes(data[pos+4:pos+8], 'big')
            stop = pos+8+(bits+7)//8
            check(stop <= end-2, 'tag')
            tags[data[pos:pos+4]] = data[pos+8:stop]
            pos = stop
        pos = end
        yield tags


def groups(records, tag, length):
    group = None
    for tags in records:
        stream = tags[tag]
        for offset in range(0, len(stream), length):
            packet = stream[offset:offset+length]
            check(len(packet) == length and packet[0] & 0x30 == 0, 'packet')
            crc(packet)
            if packet[0] & 128:
                group = bytearray()
            if group is None:
                continue
            if packet[0] & 8:
                check(packet[1] <= length-4, 'useful length')
                group.extend(packet[2:2+packet[1]])
            else:
                group.extend(packet[1:-2])
            if packet[0] & 64:
                if group:
                    crc(group)
                    yield group
                group = None


def verify(name, source, entry, audio, mode):
    tags = list(frames((root/(name+'.mdi')).read_bytes()))
    descriptor = bytes.fromhex('0851c0414749' if audio else '0850c0804749')
    sdc = tags[0][b'sdc_']
    crc(sdc)
    check(descriptor in sdc, 'SDC type 5')
    tag = b'str1' if audio else b'str0'
    for frame in tags:
        check(frame[b'robm'] == bytes([mode]), 'robustness')
        check(len(frame[tag]) == (272 if audio else 1048), 'packet stream')
        if audio:
            check(len(frame[b'str0']) == audio, 'audio')
    files = {f.relative_to(root/source).as_posix(): f.read_bytes()
             for f in (root/source).rglob('*') if f.is_file()}
    # A late join omits the first logical frame.
    bodies, expected = {}, {}
    for group in groups(tags[1:], tag, 68 if audio else 131):
        payload = group[9:-2]
        check(int.from_bytes(group[7:9], 'big') == len(payload), 'segment length')
        if group[0] == 0x76:
            index = bytes([0xe2, len(entry)+1, 1])+entry.encode()
            check(index in payload and entry in files, 'directory index')
            pos = 13+int.from_bytes(payload[11:13], 'big')
            expected.clear()
            bodies.clear()
            while pos < len(payload):
                tid = int.from_bytes(payload[pos:pos+2], 'big')
                header = int.from_bytes(payload[pos+2:pos+9], 'big')
                stop = pos+2+((header >> 15) & 0x1fff)
                check(pos+9 < stop <= len(payload) and tid not in expected, 'MOT header')
                ext = payload[pos+9:stop]
                check(ext[0] == 0xcc and ext[1] == len(ext)-2 and ext[2] == 0x40, 'ContentName')
                key = ext[3:].decode('ascii')
                check(key in files and len(files[key]) == header >> 28, 'body size')
                expected[tid] = key
                pos = stop
            check(sorted(expected.values()) == sorted(files), 'directory contents')
        elif group[0] == 0x74 and expected:
            tid = int.from_bytes(group[5:7], 'big')
            check(tid in expected, 'transport ID')
            bodies.setdefault(tid, bytearray()).extend(payload)
            if group[2] & 128 and len(bodies) == len(files):
                check(all(bodies[k] == files[v] for k, v in expected.items()), 'body')
                print(name, descriptor.hex(' '), len(files), 'files,',
                      sum(map(len, files.values())), 'body octets')
                return
    raise ValueError('incomplete carousel')


verify('card', 'ginga', 'main.ncl', 0, 1)
verify('notice', 'ginga-notice', 'main.ncl', 776, 1)
verify('html', 'ginga-html', 'index.html', 776, 1)
verify('mode-e', 'ginga-guide', 'main.ncl', 349, 4)
