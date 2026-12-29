// SPDX-License-Identifier: GPL-2.0-or-later
// Read VVC Annex B AUs with AUDs from the lab vector. Verify wide SD signalling.
#include <vvdec/vvdec.h>
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <vector>
int main(int argc,char **argv){
    if (argc!=2) return 1;
    std::ifstream in(argv[1],std::ios::binary);
    std::vector<unsigned char> data((std::istreambuf_iterator<char>(in)),{});
    std::vector<size_t> starts;
    for(size_t i=0;i+5<data.size();i++){
        if(data[i] || data[i+1] || data[i+2]!=1 || data[i+4]>>3!=20) continue;
        starts.push_back(i && data[i-1]==0 ? i-1 : i);
    }
    if(starts.empty() || starts.front()!=0) return 2;
    starts.push_back(data.size());
    vvdecParams params;
    vvdec_params_default(&params);
    params.threads=1;
    auto *dec=vvdec_decoder_open(&params);
    if(!dec) return 3;
    size_t frames=0;
    for(size_t i=0;i<2*starts.size();i++){
        vvdecFrame *pic=nullptr;
        int ret;
        if(i+1<starts.size()){
            vvdecAccessUnit au;
            vvdec_accessUnit_default(&au);
            au.payload=data.data()+starts[i];
            au.payloadSize=au.payloadUsedSize=int(starts[i+1]-starts[i]);
            ret=vvdec_decode(dec,&au,&pic);
        } else ret=vvdec_flush(dec,&pic);
        if(ret!=VVDEC_OK && ret!=VVDEC_TRY_AGAIN && ret!=VVDEC_EOF) return 4;
        if(pic) {
            auto *v=pic->picAttributes ? pic->picAttributes->vui : nullptr;
            if(!v || !v->aspectRatioInfoPresentFlag) throw std::runtime_error("missing SAR");
            if(!frames) std::cout<<pic->width<<"x"<<pic->height<<" IDC "<<v->aspectRatioIdc<<" SAR "<<v->sarWidth<<"/"<<v->sarHeight<<std::endl;
            if(v->aspectRatioIdc!=255 || v->sarHeight<=0 ||
               9*pic->width*v->sarWidth!=16*pic->height*v->sarHeight)
                throw std::runtime_error("expected 16:9");
            ++frames;
            vvdec_frame_unref(dec,pic);
        }
        if(ret==VVDEC_EOF) break;
    }
    vvdec_decoder_close(dec);
    std::cout<<frames<<" pictures checked\n";
    return frames+1==starts.size()?0:5;
}
