// SPDX-License-Identifier: GPL-2.0-or-later
// Encode complete two-second probes, including those too large for Mode E.
#include <drtv/drtv.hpp>
#include <iostream>
#include <string>
int main(int argc, char** argv)
{
    if (argc != 7) return 2;
    auto u = [&](int i) { return unsigned(std::stoul(argv[i])); };
    const drtv::Video v{u(1),u(2),u(3),std::stoi(argv[4]),4,{u(5),u(6)}};
    drtv::Bytes in(v.input_bytes());
    if (!std::cin.read(reinterpret_cast<char*>(in.data()),in.size())) return 3;
    drtv::Encoder encoder({9000,255,0},v);
    auto r = encoder.encode(in.data(),in.size());
    if (r.units.size()!=v.pictures) return 4;
    unsigned bytes = 0;
    for (const auto& au : r.units) bytes += au.size();
    std::cerr << v.width << ',' << v.height << ',' << v.pictures/2.0 << ','
              << v.sar.width << ':' << v.sar.height << ',' << r.qp << ',' << r.seconds
              << ',' << bytes/250.0 << ',' << r.slots << '\n';
    drtv::Mux mux(drtv::mode_e);
    if (mux.submit(0,r.units) != drtv::Admission::accepted) return 0;
    for (unsigned i=0; i<drtv::mode_e.frames(); ++i) {
        const auto f=mux.next();
        std::cout.write(reinterpret_cast<const char*>(f.packets.data()),f.packets.size());
    }
    return std::cout ? 0 : 5;
}
