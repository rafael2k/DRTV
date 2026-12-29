// SPDX-License-Identifier: GPL-2.0-or-later
// Offline probe for the paper's lab-only multiplex. Signed little-endian .iq192.
#include "modee/Receiver.h"
#include <cstdint>
#include <fstream>
#include <iostream>
#include <stdexcept>
using namespace modee;
int main(int argc, char **argv) {
    const bool wide = argc==2 && std::string(argv[1])=="wide";
    const int audio = wide ? 290 : 249, dataBytes = wide ? 1240 : 496;
    const int total = audio + dataBytes;
    std::ifstream in("bearer.iq192", std::ios::binary);
    std::ofstream out("received.pkt", std::ios::binary);
    if (!in || !out) return 1;
    int count = 0;
    Receiver receiver([](const Status&, const Multiplex&) {},
        [&](int, const Bits& bits, const Multiplex& mux) {
            const auto &p = mux.services[0].packet;
            if (p.stream != 1 || p.domain != 0 || p.application != 65535 ||
                p.length != 121 || p.id != 0 || mux.streams[0].low != audio ||
                mux.streams[1].low != dataBytes || bits.size() < size_t(total)*8)
                throw std::runtime_error("unexpected multiplex");
            for (int i = audio; i < total; ++i) {
                unsigned v = 0;
                for (int j = 0; j < 8; ++j) v = (v << 1) | bits[8*i+j];
                out.put(static_cast<char>(v));
            }
            ++count;
        });
    std::array<unsigned char, 8*1920> data;
    std::array<IQ, 1920> samples;
    auto read = [&](int i) {
        const auto* p = &data[4*i];
        return (p[0]+256.*p[1]+65536.*p[2]+16777216.*(p[3]<128?int(p[3]):int(p[3])-256))/2147483648.;
    };
    while (in.read(reinterpret_cast<char*>(data.data()), data.size())) {
        for (int i=0;i<1920;++i) samples[i] = {read(2*i),read(2*i+1)};
        receiver.feed(samples.data(), samples.size());
    }
    out.close();
    std::cout << count << " MSC frames recovered\n";
    return count && out && in.eof() && !in.gcount() ? 0 : 1;
}
