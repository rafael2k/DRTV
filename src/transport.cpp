// SPDX-License-Identifier: GPL-2.0-or-later
#include <drtv/drtv.hpp>
#include <algorithm>
#include <stdexcept>
#include <zlib.h>

namespace drtv {
namespace {
constexpr unsigned payload = 121, header = Profile::header_bytes, fragment = 8 * payload - header;

void put(std::uint8_t* p, std::uint32_t value, unsigned n)
{
    while (n) {
        p[--n] = std::uint8_t(value);
        value >>= 8;
    }
}

std::uint16_t crc16(const std::uint8_t* data, unsigned n)
{
    std::uint16_t reg = 0xffff;
    while (n--) {
        reg ^= unsigned(*data++) << 8;
        for (int i = 0; i < 8; ++i)
            reg = std::uint16_t((reg << 1) ^ ((reg & 0x8000) ? 0x1021 : 0));
    }
    return reg ^ 0xffff;
}

// All packets, including idle DUs, advance the same continuity counter.
void packet(std::uint8_t* out, unsigned ci, const std::uint8_t* data,
            unsigned size, bool first, bool last)
{
    const bool pad = size < payload;
    out[0] = (first ? 128 : 0) | (last ? 64 : 0) | (pad ? 8 : 0) | (ci & 7);
    if (pad) {
        out[1] = std::uint8_t(size);
        std::fill(out + 2 + size, out + packet_bytes - 2, 0);
    }
    std::copy_n(data, size, out + 1 + pad);
    put(out + packet_bytes - 2, crc16(out, packet_bytes - 2), 2);
}

void idle(std::uint8_t* out, unsigned ci)
{
    constexpr std::uint8_t zero = 0;
    packet(out, ci, &zero, 1, true, true);
}

// A compact interval always starts at a logical frame boundary. Repeat the
// existing v2 header once per active frame. Unused octets and guards are zero.
Bytes packStream(Profile p, std::uint64_t index, const Bytes& data, unsigned pictures)
{
    Bytes result(p.frames() * p.sync_bytes);
    const unsigned step = p.sync_bytes - header;
    const auto crc = crc32(0, data.data(), static_cast<uInt>(data.size()));
    for (unsigned off = 0, pos = 0; off < data.size(); off += step, pos += p.sync_bytes) {
        auto* out = result.data() + pos;
        out[0] = p.format == Format::hevc ? 0x2b : 0x23;
        out[1] = std::uint8_t(index + 1);
        put(out + 2, pictures, 2);
        put(out + 4, sequence_ticks, 4);
        put(out + 8, data.size(), 2);
        put(out + 10, off, 2);
        put(out + 12, crc, 4);
        std::copy_n(data.data() + off, std::min(step, unsigned(data.size()) - off), out + header);
    }
    return result;
}

Bytes pack(Profile p, std::uint64_t index, const Sequence& units, unsigned pictures)
{
    const unsigned total = p.frames() * p.slots;
    const unsigned initial = unsigned(index & 7) * total;
    const bool compact = p.format != Format::legacy_vvc;
    const unsigned step = sequence_ticks / units.size();
    Bytes result(total * packet_bytes);
    unsigned slot = 0;
    for (unsigned i = 0; i < units.size(); ++i) {
        const auto& au = units[i];
        // The first packet anchors all fragments, even across frame boundaries.
        const unsigned delta = sequence_ticks + i * step - (slot / p.slots) * p.frame_ticks;
        const auto crc = crc32(0, au.data(), static_cast<uInt>(au.size()));
        for (unsigned off = 0; off < au.size(); off += fragment) {
            std::uint8_t du[header + fragment];
            du[0] = compact ? (p.format == Format::hevc ? 0x2b : 0x23)
                            : (i == 0 ? 0x13 : 0x10);
            du[1] = std::uint8_t(index + 1);
            put(du + 2, compact ? pictures : i, 2);
            put(du + 4, delta, 4);
            put(du + 8, unsigned(au.size()), 2);
            put(du + 10, off, 2);
            put(du + 12, crc, 4);
            const unsigned n = std::min(fragment, unsigned(au.size()) - off);
            std::copy_n(au.data() + off, n, du + header);
            for (unsigned j = 0; j < header + n; j += payload) {
                const unsigned count = std::min(payload, header + n - j);
                packet(result.data() + slot * packet_bytes, initial + slot,
                       du + j, count, j == 0, j + count == header + n);
                ++slot;
            }
        }
    }
    for (; slot < total; ++slot)
        idle(result.data() + slot * packet_bytes, initial + slot);
    return result;
}
} // namespace

void Profile::validate() const
{
    const bool badSize = sync_bytes ?
        (slots || sync_bytes <= header || sync_bytes > 4095 || format == Format::legacy_vvc) :
        (!slots || slots > 255);
    if ((frame_ticks != 9000 && frame_ticks != 36000) || badSize ||
        guard_frames >= frames() || (format != Format::legacy_vvc &&
        format != Format::hevc && format != Format::vvc))
        throw std::invalid_argument("Invalid DRM frame allocation");
}

std::size_t slots_for(std::size_t bytes)
{
    const auto remainder = bytes % fragment;
    return 8 * (bytes / fragment) + (remainder ? (remainder + header + payload - 1) / payload : 0);
}

std::size_t Profile::cost(std::size_t bytes) const
{
    return sync_bytes ? bytes : slots_for(bytes);
}

Mux::Mux(Profile profile, unsigned depth) : profile_(profile)
{
    profile_.validate();
    if (depth < 2 || depth > 32) throw std::invalid_argument("Invalid mux buffer depth");
    pending_.resize(depth);
}

Admission Mux::submit(std::uint64_t index, const Sequence& units)
{
    if (!std::binary_search(picture_counts.begin(), picture_counts.end(), units.size()))
        throw std::invalid_argument("Expected a complete two-second sequence");
    unsigned slots = 0, bytes = 2 * units.size();
    bool held = false;
    for (const auto& au : units) {
        if (au.empty()) {
            if (profile_.format != Format::hevc || units.front().empty())
                throw std::invalid_argument("Empty access unit");
            held = true;
            continue;
        }
        if (held) throw std::invalid_argument("Missing prediction reference");
        if (au.size() > 65535) return Admission::oversized;
        slots += slots_for(au.size());
        bytes += au.size();
    }
    const bool compact = profile_.format != Format::legacy_vvc;
    Sequence group;
    if (compact) {
        if (bytes > 65535 || profile_.cost(bytes) > profile_.budget()) return Admission::oversized;
        // A single directory and CRC cover the entire closed sequence.
        auto& payload = group.emplace_back(2 * units.size());
        payload.reserve(bytes);
        for (unsigned i = 0; i < units.size(); ++i) {
            put(payload.data() + 2*i, units[i].size(), 2);
            payload.insert(payload.end(), units[i].begin(), units[i].end());
        }
    } else if (slots > profile_.budget()) return Admission::oversized;
    auto packed = profile_.sync_bytes ?
        packStream(profile_, index, group.front(), units.size()) :
        pack(profile_, index, compact ? group : units, units.size());
    std::lock_guard<std::mutex> lock(mutex_);
    const auto first = frame_ / profile_.frames() + (frame_ % profile_.frames() != 0);
    if (index < first) return Admission::late;
    if (index - first >= pending_.size()) return Admission::ahead;
    auto& dest = pending_[index % pending_.size()];
    if (!dest.empty()) return Admission::duplicate;
    dest.swap(packed);
    return Admission::accepted;
}

LogicalFrame Mux::next()
{
    const unsigned size = profile_.frame_bytes();
    LogicalFrame out{0, false, Bytes(size)};
    {
        std::lock_guard<std::mutex> lock(mutex_);
        out.number = frame_++;
        const auto group = out.number / profile_.frames();
        const auto offset = out.number % profile_.frames();
        if (!offset) {
            current_.clear();
            current_.swap(pending_[group % pending_.size()]);
        }
        out.missing = current_.empty();
        if (!out.missing)
            std::copy_n(current_.data() + offset * size, size, out.packets.data());
    }
    if (out.missing && !profile_.sync_bytes) {
        for (unsigned i = 0; i < profile_.slots; ++i)
            idle(out.packets.data() + i * packet_bytes, unsigned(out.number * profile_.slots + i));
    }
    return out;
}
} // namespace drtv
