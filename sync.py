#!/usr/bin/env python3
"""Create a four-second lossless DRTV sync reference with sample-aligned markers."""
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FPS = 15
RATE = 48000
SECONDS = 4
MARK = 7
WIDTH, HEIGHT = 960, 540
INK, WHITE, GREEN = '#0b1c2a', '#f4f7fb', '#5be3be'


def picture(frame):
    image = Image.new('RGB', (WIDTH, HEIGHT), INK)
    pen = ImageDraw.Draw(image)
    def label(x, y, text, size, colour=WHITE, anchor='mm'):
        font = ImageFont.truetype('DejaVuSans-Bold.ttf', size)
        pen.text((x, y), text, font=font, fill=colour, anchor=anchor)

    phase = frame % FPS - MARK
    active = phase == 0
    label(56, 49, 'DRTV    /    A/V SYNC', 23, GREEN, 'lm')
    label(904, 49, '15 fps     48 kHz', 21, WHITE, 'rm')
    pen.line((56, 87, 904, 87), '#486478', 2)
    pen.rectangle((282, 116, 678, 334), WHITE if active else '#1b3345')
    label(480, 224, 'SYNC' if active else f'{phase:+d}', 94, INK if active else WHITE)
    for k in range(-MARK, MARK+1):
        cx = WIDTH//2 + k*56
        colour = GREEN if k == phase else WHITE if k == 0 else '#486478'
        pen.rectangle((cx-19, 374, cx+19, 410), colour)
        label(cx, 434, str(k), 17, WHITE if k else GREEN)
    label(56, 493, f'FRAME   {frame:02d} / 59', 21, WHITE, 'lm')
    label(904, 493, '1 kHz   /   1 frame', 21, GREEN, 'rm')
    return image


def generate(path):
    if path.suffix.lower() != '.mkv':
        raise ValueError('Specify an .mkv output path')
    if RATE % FPS:
        raise ValueError('Frame duration must be an integer number of samples')
    count = RATE // FPS
    sound = np.zeros(RATE * SECONDS, dtype='<i2')
    n = np.arange(count)
    # A two-millisecond raised-cosine ramp prevents clicks at both edges.
    fade = np.minimum(1, np.minimum(n, count-1-n) / (RATE * .002))
    tone = np.rint(4096 * np.sin(2*math.pi*1000*n/RATE) * np.sin(math.pi*fade/2)**2)
    for sec in range(SECONDS):
        start = sec * RATE + MARK * count
        sound[start:start+count] = tone
    with tempfile.TemporaryDirectory() as work:
        wav = Path(work)/'reference.wav'
        with wave.open(str(wav), 'wb') as audio:
            audio.setparams((1, 2, RATE, 0, 'NONE', ''))
            audio.writeframes(sound.tobytes())
        for frame in range(FPS * SECONDS):
            picture(frame).save(Path(work)/f'{frame:02d}.png')
        subprocess.run(['ffmpeg', '-v', 'error', '-n', '-framerate', str(FPS),
                        '-i', str(Path(work)/'%02d.png'), '-i', str(wav),
                        '-c:v', 'ffv1', '-pix_fmt', 'bgr0', '-c:a', 'pcm_s16le', str(path)],
                       check=True)


if __name__ == '__main__':
    generate(Path(sys.argv[1] if len(sys.argv)>1 else 'sync.mkv'))
