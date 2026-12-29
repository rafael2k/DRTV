#!/usr/bin/env python3
"""Measure PCM displacement relative to the nominal 2 s video lead in av.sh."""
import sys,wave
from pathlib import Path
import numpy as np
from scipy.signal import correlate
folder=Path(sys.argv[1])
with wave.open(str(folder/'part.wav')) as f:
    assert (f.getframerate(),f.getsampwidth(),f.getnchannels(),f.getnframes())==(48000,2,1,192000)
    x=np.frombuffer(f.readframes(192000),dtype='<i2').astype(float)
y=np.fromfile(folder/'decoded.pcm',dtype='<i2')[::2].astype(float)
for sec in [3,7,11]:
    start=sec*48000
    ref=x[48000:144000]
    window=y[start-24000:start+120000]
    if len(window)!=144000: raise ValueError('incomplete recording')
    norm2=np.cumsum(np.r_[0.,window**2])
    den=np.sqrt(np.maximum(0,norm2[len(ref):]-norm2[:-len(ref)]))*np.linalg.norm(ref)
    if not den.any():raise ValueError('no audio')
    rho=correlate(window,ref,'valid')/np.maximum(den,1.)
    j=int(np.argmax(rho))
    print('time_s',sec,'offset_samples',j-24000,'rho',round(rho[j],5))
