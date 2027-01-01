// SPDX-License-Identifier: GPL-2.0-or-later
#include <drtv/diveemo.hpp>
#include <algorithm>
#include <stdexcept>

namespace drtv::diveemo {
namespace {
constexpr unsigned entry_size = 9;
template<unsigned Bits, unsigned Polynomial>
unsigned crc(const std::uint8_t* bytes, std::size_t n)
{
    constexpr unsigned mask = (1u << Bits) - 1;
    unsigned value = mask;
    while (n--) {
        value ^= unsigned(*bytes++) << (Bits-8);
        for (int bit = 0; bit < 8; ++bit)
            value = ((value << 1) ^ ((value >> (Bits-1)) ? Polynomial : 0)) & mask;
    }
    return value ^ mask;
}
constexpr auto crc8 = crc<8,0x1d>;
constexpr auto crc16 = crc<16,0x1021>;
void put(std::uint8_t* p, unsigned n) { p[0] = n >> 8; p[1] = n; }
unsigned get(const std::uint8_t* p) { return (unsigned(p[0]) << 8) | p[1]; }

void entry(Bytes& field, unsigned pos, const Unit& u)
{
    auto* p = field.data() + field.size() - (++field[0])*entry_size;
    put(p, (unsigned(u.stream) << 13) | (unsigned(u.intra) << 12) | pos);
    put(p+2, unsigned(u.data.size()));
    put(p+4, unsigned(u.ms));
    put(p+6, crc16(u.data.data(),u.data.size()));
    p[8] = crc8(p,8);
}
void validate(unsigned size)
{
    if (size < 12 || size > 4096) throw std::invalid_argument("Invalid Diveemo field size");
}
}

Bytes application_data()
{
    // DRM domain 0, version 0.0, no enhancement/FEC. Six-octet AVC
    // configuration (4:3) followed by three-octet AAC-LC mono (24 kHz).
    const unsigned geometry = (width << 19) | (height << 8) | (fps * 4);
    Bytes data(13);
    put(data.data(),application_id);
    data[4] = 6 << 3;
    put(data.data()+6,geometry >> 16);
    put(data.data()+8,geometry);
    data[10] = (3 << 3) | 1;
    data[11] = 1 << 5;
    data[12] = 3 << 2;
    return data;
}

Bytes idle(unsigned size)
{
    validate(size);
    Bytes field(size);
    entry(field,2,{Stream::padding,0,Bytes(size-2-entry_size)});
    field[1] = crc8(field.data(),1);
    return field;
}

Sequence pack(const std::vector<Unit>& units, unsigned size)
{
    validate(size);
    Sequence output;
    std::size_t index = 0, sent = 0;
    while (index < units.size()) {
        auto& field = output.emplace_back(size,0);
        unsigned pos = 2, end = size;
        while (pos < end) {
            if (index == units.size()) {
                if (end-pos > entry_size && field[0] < 127)
                    entry(field,pos,{Stream::padding,0,Bytes(end-pos-entry_size)});
                break;
            }
            const auto& u = units[index];
            if (!sent) {
                if (end-pos <= entry_size || field[0] == 127) break;
                if (u.data.empty() || u.data.size() > 65535 ||
                    (u.stream != Stream::video && u.stream != Stream::audio) ||
                    (u.intra && u.stream != Stream::video) ||
                    (index && u.ms < units[index-1].ms))
                    throw std::invalid_argument("Invalid Diveemo access unit or order");
                entry(field,pos,u);
                end -= entry_size;
            }
            unsigned n = std::min(end-pos,unsigned(u.data.size()-sent));
            std::copy_n(u.data.data()+sent,n,field.data()+pos);
            pos += n;
            sent += n;
            if (sent == u.data.size()) { ++index; sent = 0; }
        }
        field[1] = crc8(field.data(),1);
    }
    return output;
}

void Reader::finish()
{
    if (length) { ++damage; length = 0; partial.data.clear(); }
}

std::vector<Unit> Reader::feed(const Bytes& field)
{
    std::vector<Unit> units;
    if (field.size() < 12 || field.size() > 4096 || field[0] > 127 ||
        2 + field[0]*(entry_size+1) > field.size() || crc8(field.data(),1) != field[1]) {
        ++damage;
        length = 0;
        partial.data.clear();
        return units;
    }
    unsigned pos = 2;
    const unsigned end = unsigned(field.size()) - field[0]*entry_size;
    auto consume = [&](unsigned stop) {
        if (!length) return; // Unknown continuation at tune-in.
        unsigned n = std::min(stop-pos,length-unsigned(partial.data.size()));
        partial.data.insert(partial.data.end(),field.begin()+pos,field.begin()+pos+n);
        if (partial.data.size() != length) return;
        length = 0;
        if (crc16(partial.data.data(),partial.data.size()) != checksum) ++damage;
        else if (partial.stream != Stream::padding) units.push_back(std::move(partial));
        else if (std::any_of(partial.data.begin(),partial.data.end(),[](auto b){return b != 0;}))
            ++damage;
    };
    unsigned previous = 1;
    for (unsigned i = 1; i <= field[0]; ++i) {
        const auto* p = field.data()+field.size()-i*entry_size;
        const unsigned tag = get(p), start = tag & 4095, size = get(p+2);
        const Stream stream = Stream(tag >> 13);
        const bool intra = tag & 4096;
        if (crc8(p,8) != p[8] || start <= previous || start >= end || !size ||
            (stream != Stream::video && stream != Stream::audio && stream != Stream::padding) ||
            (intra && stream != Stream::video)) {
            ++damage;
            continue;
        }
        consume(start);
        finish(); // A new offset terminates a damaged, overlapping unit.
        pos = previous = start;
        partial = {stream,get(p+4),{},intra};
        length = size;
        checksum = get(p+6);
    }
    consume(end);
    return units;
}
} // namespace drtv::diveemo
