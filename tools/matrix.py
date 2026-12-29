#!/usr/bin/env python3
"""Low-delay screen. Run in an empty scratch directory, see docs/experiments.md."""
from bench import *
def case(codec,w,h,num,den,q):
    frames=round(2*num/den)
    stem=f'{codec}-{w}-{h}-{num}-{q}'
    src=f'{w}-{h}-{num}.yuv'
    if not Path(src).exists():
        sp.run(['ffmpeg','-loglevel','error','-f','lavfi','-i',f'testsrc2=size={w}x{h}:rate={num}/{den}',
                '-frames:v',str(frames),'-pix_fmt','yuv420p','-f','rawvideo','-y',src],check=True)
    yuv=stem+'.raw'
    if codec in ('vvc','minimal','wide'):
        bs=stem+'.266'
        enc=['vvencapp','-i',src,'-s',f'{w}x{h}','--fps',f'{num}/{den}','-t','4','--preset','faster',
             '-ip','32','-rt','none','--additional','GOPSize=8:PicReordering=0:AccessUnitDelimiter=1:POC0IDR=1:LookAhead=0:MCTF=0:BIM=0',
             '-q',str(q),'-o',bs]
        if codec=='wide':
            sar={480:'32x27',576:'64x45'}[h]
            enc[enc.index('--additional')+1]+=':AspectRatioInfoPresent=1:AspectRatioIdc=255:Sar='+sar
            enc.extend(['--vuiparameterspresent','1'])
        if codec=='minimal':
            enc[enc.index('--additional')+1]+=':MaxParallelFrames=0:QPA=0:GOPQPA=0:NumParallelGOPs=0'
        dec=['vvdecapp','-t','1','-b',bs,'-o',yuv]
    else:
        bs=stem+'.ivf'
        enc=['svtav2','-i',src,'-w',str(w),'-h',str(h),'--fps-num',str(num),'--fps-denom',str(den),
             '--input-depth','8','--pred-struct','1','--lp','2','--preset','5','--crf',str(q),'-b',bs]
        dec=['avmdec','--threads=1','--rawvideo','-o',yuv,bs]
    ew,ec=run(enc,stem+'.enc')
    dw,dc=run(dec,stem+'.dec')
    rows=units(bs)
    assert len(rows)==frames
    srcY=np.fromfile(src,'u1').reshape(frames,-1)[:,:w*h].astype(float)
    ten=Path(yuv).stat().st_size==w*h*frames*3
    assert Path(yuv).stat().st_size==w*h*frames*(3 if ten else 1.5)
    recY=np.fromfile(yuv,'<u2' if ten else 'u1').reshape(frames,-1)[:,:w*h].astype(float)/(4 if ten else 1)
    sizes=[len(x) for x in rows]
    print(json.dumps(dict(codec=codec,width=w,height=h,fps=f'{num}/{den}',q=q,
          frames=frames,kbit_s=round(sum(sizes)*8*num/den/frames/1000,3),
          slots=sum(map(slots,sizes)),first=slots(sizes[0]),psnr_y=round(10*math.log10(255**2/np.mean((srcY-recY)**2)),2),
          enc_wall=ew,enc_cpu=ec,dec_wall=dw,dec_cpu=dc,units=sizes)),flush=True)
if __name__=='__main__':
    if len(sys.argv)>1:
        case(sys.argv[1],*map(int,sys.argv[2:]))
    else:
        for w,h,q,c in [(336,188,38,172),(320,240,40,178),(720,480,49,220),(720,576,51,230)]:
            for n,d in [(25,2),(15000,1001)]:
                case('vvc',w,h,n,d,q)
                case('svt',w,h,n,d,c)
