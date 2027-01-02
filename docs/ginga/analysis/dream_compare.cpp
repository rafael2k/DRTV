// SPDX-License-Identifier: GPL-2.0-or-later
#include "datadecoding/GingaCarousel.h"
#include <iostream>
#include <string>
#include <map>
#include <cassert>
std::string unhex(std::string s){
    std::string out;
    assert(s.size()%2==0);
    for(size_t i=0;i<s.size();i+=2)
        out.push_back(char(std::stoi(s.substr(i,2),nullptr,16)));
    return out;
}
int main(){
    std::string name,entry,path,hex;
    int join,loss,expected,n,frame,count=0,errors=0;
    while(std::cin>>name>>join>>loss>>expected>>entry>>n){
        CGingaCarousel rx(1,true);
        std::map<std::string,std::string> files;
        for(int i=0;i<n;++i){
            std::cin>>path>>hex;
            files[path]=unhex(hex);
        }
        int first=-1;
        while(std::cin>>frame && frame){
            std::cin>>hex;
            if(first>=0)continue;
            CVector<_BINARY> bits(int(hex.size()*4));
            bits.ResetBitAccess();
            for(unsigned char c:unhex(hex))bits.Enqueue(c,8);
            rx.AddDataUnit(bits);
            const auto app=rx.snapshot(true);
            if(app.ready()){
                if(app.files!=files || app.entry!=entry) return 2;
                first=frame;
            }
        }
        if(first!=expected){
            std::cerr<<name<<" "<<join<<" "<<loss<<" expected "<<expected<<" found "<<first<<"\n";
            errors++;
        }
        count++;
    }
    std::cout<<count<<" trials, "<<errors<<" timing mismatches\n";
    return (errors || count!=566)?1:0;
}
