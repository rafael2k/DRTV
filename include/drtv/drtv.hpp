// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <array>
#include <cstddef>
#include <cstdint>
#include <mutex>
#include <vector>

namespace drtv {
using Bytes = std::vector<std::uint8_t>;
// One closed two-second sequence in display order. In compact HEVC only,
// empty entries at the end extend the display time of the last coded picture.
using Sequence = std::vector<Bytes>;

constexpr unsigned packet_bytes = 124;
constexpr unsigned sequence_ticks = 180000;

// Keep the original per-picture syntax for existing applications and vectors.
enum class Format { legacy_vvc, vvc, hevc };
bool hevc_available();

struct Profile {
    unsigned frame_ticks;       // 9000 in E, 36000 in A and B
    unsigned slots;             // Dedicated 124-byte packets per logical frame
    unsigned guard_frames;
    Format format = Format::legacy_vvc;
    // With sync_bytes set, each logical frame contains one compact fragment
    // and slots must be zero. Rate control then counts payload bytes.
    unsigned sync_bytes = 0;
    static constexpr unsigned header_bytes = 16;
    unsigned frame_bytes() const { return sync_bytes ? sync_bytes : slots * packet_bytes; }
    std::size_t cost(std::size_t bytes) const;
    void validate() const;
    unsigned frames() const { return sequence_ticks / frame_ticks; }
    unsigned budget() const { return (frames() - guard_frames) *
        (sync_bytes ? sync_bytes - header_bytes : slots); }
};

inline constexpr Profile mode_e{9000, 10, 2};
inline constexpr Profile mode_e_4qam{9000, 4, 2};
inline constexpr Profile mode_a{36000, 16, 1};
inline constexpr Profile mode_b{36000, 12, 1};

// Number of progressive pictures in each two-second closed sequence.
inline constexpr std::array<unsigned,6> picture_counts{16, 20, 25, 30, 50, 60};

struct SampleAspect {
    unsigned width = 1, height = 1;
    void validate() const;
};

struct Video {
    unsigned width, height;
    unsigned pictures; // One of picture_counts
    int qp = 40;
    int threads = 4;
    SampleAspect sar{};
    std::size_t input_bytes() const;
};

struct Result {
    Sequence units; // Empty if the sequence could not be admitted
    unsigned slots; // Actual packets or synchronous payload bytes processed, a lower bound if rejected early
    unsigned pictures; // Nominal count, including any held positions
    int qp;
    double seconds;
    unsigned codedPictures() const {
        unsigned n = unsigned(units.size());
        while (n && units[n-1].empty()) --n;
        return n;
    }
};

// The caller owns capture and scheduling. Use a single encoding worker.
// Input is two seconds of contiguous 8-bit planar YUV 4:2:0.
class Encoder {
public:
    Encoder(Profile profile, Video input);
    Result encode(const std::uint8_t* samples, std::size_t bytes);
private:
    Profile profile_;
    Video input_;
    unsigned pictures_, spare_ = 0;
    int qp_;
};

std::size_t slots_for(std::size_t bytes);

enum class Admission { accepted, oversized, late, ahead, duplicate };

struct LogicalFrame {
    std::uint64_t number;
    bool missing; // No complete sequence was ready at its first frame
    Bytes packets; // Entire stream field, raw logical frame in synchronous mode
};

// Submit from a worker. Call next() once per MSC logical frame, starting
// with frame zero. No codec or source I/O runs on the multiplex thread.
class Mux {
public:
    // Number of unstarted two-second intervals retained in the ring.
    explicit Mux(Profile profile, unsigned depth = 2);
    Admission submit(std::uint64_t index, const Sequence& units);
    LogicalFrame next();
private:
    Profile profile_;
    std::mutex mutex_;
    std::uint64_t frame_ = 0;
    std::vector<Bytes> pending_;
    Bytes current_;
};
} // namespace drtv
