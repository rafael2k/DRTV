#!/usr/bin/env python3
"""Offline conversion of the 192 ksps CF32 capture centred on the occupied band."""
import sys
import numpy as np
from scipy.signal import resample_poly

x=np.fromfile(sys.argv[1],'<c8')
if len(x)<192000*12 or not np.isfinite(x).all():
    raise ValueError('Expected at least 12 seconds of finite 192 ksps CF32')
y=resample_poly(x,1,4)
z=(y*np.exp(2j*np.pi*12000*np.arange(len(y))/48000)).real
peak=np.quantile(abs(z[4*48000:12*48000]),.99999)
if not peak:
    raise ValueError('Silent recording')
pcm=np.clip(z*(25000/peak),-32767,32767).astype('<i2')
np.repeat(pcm,2).tofile('signal.pcm')
s=np.mean(abs(np.fft.fftshift(np.fft.fft(x[4*192000:12*192000].reshape(-1,19200),axis=1),axes=1))**2,axis=0)
b=10*np.log10(s.reshape(-1,100).mean(axis=1))
np.savetxt('spectrum.csv',np.c_[np.arange(-17.5,18,1),b[78:114]-np.median(b[88:104])],
           delimiter=',',fmt='%.3f',header='offset_kHz,relative_dB')
