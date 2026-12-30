// SPDX-License-Identifier: GPL-2.0-or-later
#include "drm-decoder.h"
#include "xheaac-processor.h"
#include "fdk-aac.h"
#include <cstdio>

class Audio : public fdkAAC {
public:
    using fdkAAC::fdkAAC;
    void decodeFrame(uint8_t* v, uint32_t n, bool* ok, int16_t* buf,
                     int16_t* count, int32_t* rate) override
    {
        fdkAAC::decodeFrame(v,n,ok,buf,count,rate);
        if (*ok) fwrite(buf,2*sizeof(*buf),*count,stdout);
    }
};

int main()
{
    drmDecoder ui;
    drmParameters params{};
    auto& stream = params.theStreams[0];
    unsigned char desc[9];
    if (fread(desc,1,9,stdin)!=9) return 1;
    stream.audioCoding = desc[0]>>6;
    stream.audioSamplingRate = desc[0]&7;
    stream.xHE_AAC.assign(desc+2,desc+9);

    RingBuffer<std::complex<float>> ring(1<<21);
    Audio fdk(&ui,&params);
    xheaacProcessor processor(&ui,&ring,&params,&fdk);
    uint8_t bytes[280], bits[2240];
    int frames = 0;
    while (fread(bytes,1,280,stdin)==280) {
        for (int j=0; j<2240; ++j) bits[j]=(bytes[j/8]>>(7-j%8))&1;
        processor.process_usac(bits,0,0,0,0,280);
        ++frames;
    }
    fprintf(stderr,"ASF %d good %d bad %d\n",frames,ui.good,ui.bad);
    return !ui.good || ui.bad || ferror(stdin) || ferror(stdout);
}
