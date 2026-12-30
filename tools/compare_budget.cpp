// SPDX-License-Identifier: GPL-2.0-or-later
// Encode the same DRM30 source under the two Annex H admission rules.
#include <drtv/drtv.hpp>
#include <iostream>
#include <stdexcept>
#include <string>

int main(int argc, char** argv) {
    if (argc != 4) throw std::invalid_argument("expected packet|sync, bytes/frame, initial QP");
    const std::string transport = argv[1];
    if (transport != "sync" && transport != "packet") throw std::invalid_argument("transport");
    const auto b = static_cast<unsigned>(std::stoul(argv[2]));
    const bool sync = transport == "sync";
    const drtv::Profile profile{36000, sync ? 0u : b/drtv::packet_bytes, 0,
                                drtv::Format::hevc, sync ? b : 0u};
    const drtv::Video video{320, 180, 20, std::stoi(argv[3]), 4};
    drtv::Encoder encoder(profile, video);
    drtv::Mux mux(profile);
    drtv::Bytes samples(video.input_bytes());
    for (unsigned j = 0; j < 20; ++j) {
        if (!std::cin.read(reinterpret_cast<char*>(samples.data()), samples.size()))
            throw std::runtime_error("short reference");
        const auto result = encoder.encode(samples.data(), samples.size());
        if (result.pictures != 20 || result.units.empty() || result.seconds >= 1.5)
            throw std::runtime_error("incomplete interval or controller affected by CPU load");
        if (mux.submit(j, result.units) != drtv::Admission::accepted)
            throw std::runtime_error("mux rejected interval");
        for (unsigned k = 0; k < profile.frames(); ++k)
            if (mux.next().missing) throw std::runtime_error("missing output");
        size_t bytes = 0;
        for (const auto& au : result.units) bytes += au.size();
        std::cout << result.qp << ' ' << result.codedPictures() << ' ' << bytes << '\n';
        for (const auto& au : result.units)
            if (!au.empty()) std::cout.write(reinterpret_cast<const char*>(au.data()), au.size());
    }
    if (std::cin.peek() != EOF) throw std::runtime_error("long reference");
}
