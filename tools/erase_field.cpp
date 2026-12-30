// SPDX-License-Identifier: GPL-2.0-or-later
// Annex H. Feed 100 recovered DRM30 stream fields to Dream's reassembler.
#include "datadecoding/VideoStream.h"
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

int main(int argc, char** argv) {
    if (argc != 2) throw std::invalid_argument("expected the field length in octets");
    const unsigned size = std::stoul(argv[1]);
    if (size <= 16 || size > 4095) throw std::invalid_argument("invalid length");
    using Field = std::vector<uint8_t>;
    std::vector<Field> source(100, Field(size));
    for (auto& f : source)
        if (!std::cin.read(reinterpret_cast<char*>(f.data()), size))
            throw std::runtime_error("short recording");
    if (std::cin.peek() != EOF) throw std::runtime_error("unexpected trailing data");
    int failures = 0, resumed = 0;
    for (unsigned k = 0; k < source.size(); ++k) {
        drmvideo::Stream rx;
        const auto start = k/5*5;
        // Repeat the first sequence after the final interval to check cold re-entry.
        for (unsigned j = start; j < start+10; ++j) {
            if (j != k) rx.push(source[j%source.size()], j);
            if ((j+1)%5) continue;
            const auto batch = rx.take(j);
            const bool erased = j == start+4 && source[k][0] != 0;
            if (batch.units.size() != (erased ? 0u : 20u))
                throw std::runtime_error("unexpected number of released access units");
            if (erased) ++failures;
            if (j == start+9) {
                if (!batch.units.front().randomAccess || batch.units.front().frame != start+5)
                    throw std::runtime_error("failed to resume at next random access point");
                ++resumed;
            }
        }
    }
    std::cout << size << " octets, " << failures << " affected, " << resumed << " resumed\n";
}
