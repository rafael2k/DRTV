#!/usr/bin/env python3
"""Check the dedicated Mode E video stream in a WSCS AF capture against its input."""
from pathlib import Path
import sys

from bearer import PROFILES


def check(directory):
    size = PROFILES['e'].stream_bytes
    packets = (directory / 'video.pkt').read_bytes()
    if not packets or len(packets) % size:
        raise ValueError('Expected an integral number of logical frames in video.pkt')
    count = 0
    with (directory / 'dump.mdi').open('rb') as mdi:
        while header := mdi.read(10):
            if len(header) != 10 or header[:2] != b'AF' or header[9:] != b'T':
                raise ValueError(f'Invalid AF header at frame {count}')
            length = int.from_bytes(header[2:6], 'big')
            data = mdi.read(length)
            if len(data) != length or (header[8] & 0x80 and len(mdi.read(2)) != 2):
                raise ValueError(f'Truncated AF packet at frame {count}')
            stream = None
            i = 0
            while i < length:
                if i + 8 > length:
                    raise ValueError(f'Truncated tag header at frame {count}')
                tag = data[i:i+4]
                bits = int.from_bytes(data[i+4:i+8], 'big')
                end = i + 8 + (bits+7)//8
                if end > length:
                    raise ValueError(f'Truncated tag at frame {count}')
                if tag == b'str1':
                    if stream is not None or bits != size*8:
                        raise ValueError(f'Invalid video stream at frame {count}')
                    stream = data[i+8:end]
                i = end
            pos = count * size % len(packets)
            if stream != packets[pos:pos+size]:
                raise ValueError(f'Video packet mismatch at logical frame {count}. '
                                 'Check WSCS PacketFile startup and multiplex allocation.')
            count += 1
    if count == 0:
        raise ValueError('Empty MDI file')
    return count


if __name__ == '__main__':
    folder = Path(sys.argv[1]) if len(sys.argv)>1 else Path.cwd()
    print(f'Verified {check(folder)} consecutive logical frames at the intended multiplex positions')
