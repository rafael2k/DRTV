// SPDX-License-Identifier: GPL-2.0-or-later
// Count input submissions required to get the first VVenC access unit.
#include <vvenc/vvenc.h>
#include <chrono>
#include <fstream>
#include <iostream>
#include <stdexcept>
using Clock = std::chrono::steady_clock;
int main(int argc, char **argv) {
    if (argc < 4) return 1;
    const int num = std::stoi(argv[1]), den = num==25 ? 2 : num==15000 ? 1001 : 1;
    const int n = den==1001 ? 30 : 2*num/den, w = 336, h = 188;
    std::ifstream input(argv[3],std::ios::binary);
    vvenc_config c;
    vvenc_init_default(&c,w,h,num/den,0,38,VVENC_FASTER);
    c.m_FrameRate=num; c.m_FrameScale=den;
    c.m_inputBitDepth[0]=c.m_inputBitDepth[1]=8;
    c.m_numThreads=argc>4?std::stoi(argv[4]):4; c.m_GOPSize=argc>5?std::stoi(argv[5]):8; c.m_IntraPeriod=32;
    c.m_picReordering=false; c.m_poc0idr=true; c.m_DecodingRefreshType=VVENC_DRT_NONE;
    c.m_AccessUnitDelimiter=1; c.m_LookAhead=0;
    c.m_vvencMCTF.MCTF=0; c.m_blockImportanceMapping=false;
    c.m_maxParallelFrames=std::stoi(argv[2]);
    if (argc>6) { c.m_usePerceptQPA=false; c.m_GOPQPA=0; c.m_numParallelGOPs=0; }
    auto *enc=vvenc_encoder_create();
    if (vvenc_encoder_open(enc,&c)) {
        std::cerr<<vvenc_get_last_error(enc)<<'\n'; return 2;
    }
    vvenc_get_config(enc,&c);
    auto *pic=vvenc_YUVBuffer_alloc();
    vvenc_YUVBuffer_alloc_buffer(pic,VVENC_CHROMA_420,w,h);
    auto *au=vvenc_accessUnit_alloc();
    vvenc_accessUnit_alloc_payload(au,1024*1024);
    int sent=0,got=0,first=-1,lag=0,delayed=0,bytes=0;
    bool done=false;
    auto begin=Clock::now();
    while(!done) {
        const bool draining=sent==n;
        if(!draining) {
            for(auto& p:pic->planes) {
                for(int y=0;y<p.height;y++) for(int x=0;x<p.width;x++) {
                    int v=input.get();
                    if(v<0) throw std::runtime_error("short source");
                    p.ptr[y*p.stride+x]=v<<(c.m_internalBitDepth[0]-8);
                }
            }
            pic->sequenceNumber=sent;
            pic->cts=int64_t(sent)*c.m_TicksPerSecond*den/num; pic->ctsValid=true;
            ++sent;
        }
        vvenc_accessUnit_reset(au);
        if(vvenc_encode(enc,draining?nullptr:pic,au,&done)) throw std::runtime_error(vvenc_get_last_error(enc));
        if(au->payloadUsedSize) {
            if(au->poc!=unsigned(got)) throw std::runtime_error("reordered output");
            if(!got) first=sent;
            if(draining) ++delayed;
            lag=std::max(lag,sent-got-1);
            ++got;
            bytes+=au->payloadUsedSize;
        }
    }
    std::cout<<num<<'/'<<den<<" threads="<<c.m_numThreads<<" gop="<<c.m_GOPSize<<" qpa="<<c.m_usePerceptQPA<<" parallel="<<c.m_maxParallelFrames<<" first="<<first
             <<" max_lag="<<lag<<" drain="<<delayed<<" output="<<got<<" bytes="<<bytes
             <<" seconds="<<std::chrono::duration<double>(Clock::now()-begin).count()<<'\n';
    vvenc_encoder_close(enc);
    vvenc_YUVBuffer_free(pic,true); vvenc_accessUnit_free(au,true);
    return got==n?0:3;
}
