#!/usr/bin/env python3
"""Offline conversion of the 192 ksps CF32 capture centred on the occupied band."""
import argparse
import numpy as np
from scipy.signal import resample_poly, welch

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('capture')
parser.add_argument('--spectrum-start', type=int, default=4,
                    help='first second of the 8 s spectrum interval (8 for the Mode A bench capture)')
args = parser.parse_args()
x = np.fromfile(args.capture, '<c8')
fs = 192000
start = args.spectrum_start * fs
if start < 0 or start + 8*fs > len(x):
    parser.error('the spectrum interval must lie within the capture')
if len(x)<192000*12 or not np.isfinite(x).all():
    raise ValueError('Expected at least 12 seconds of finite 192 ksps CF32')
y=resample_poly(x,1,4)
z=(y*np.exp(2j*np.pi*12000*np.arange(len(y))/48000)).real
peak=np.quantile(abs(z[4*48000:12*48000]),.99999)
if not peak:
    raise ValueError('Silent recording')
pcm=np.clip(z*(25000/peak),-32767,32767).astype('<i2')
np.repeat(pcm,2).tofile('signal.pcm')
# Measure the original complex signal before IF conversion. Welch estimates
# are two-sided at 10 Hz spacing. Average power in linear units over 100 Hz.
freq, psd = welch(x[start:start + 8*fs], fs, window='hann', nperseg=19200,
                  noverlap=9600, detrend=False, return_onesided=False)
freq = np.fft.fftshift(freq)
psd = np.fft.fftshift(psd)
keep = (freq >= -18000) & (freq < 18000)
centres = (freq[keep][::10] + 50) / 1000
bands = psd[keep].reshape(-1, 10).mean(axis=1)
reference = np.median(bands[np.abs(centres) < 8])
relative = 10 * np.log10(bands / reference)
np.savetxt('spectrum.csv', np.column_stack((centres, relative)), delimiter=',',
           fmt='%.3f', header='offset_kHz,relative_dB', comments='')
