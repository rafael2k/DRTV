// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include "drtv.hpp"
#include <memory>

namespace drtv {
struct ProgrammeFrame {
    LogicalFrame video;
    // Interleaved 48 kHz samples for one audio superframe. Empty on the
    // second half of a Mode E superframe.
    std::vector<std::int16_t> pcm;
    unsigned missing_samples; // Per channel, excluding initial silence
};

struct LiveStats {
    std::uint64_t encoded{}, overflow{}, late{}, replaced{};
    unsigned pictures{}, slots{};
    int qp{};
    double seconds{};
};

// Supply timestamped CFR pictures and PCM on one capture thread, both
// starting at the same epoch. The multiplex thread calls next() exactly
// once per logical frame. No source or encoder work runs on that thread.
class Live {
public:
    // Extra transmitter buffering, in even seconds from zero through 60.
    Live(Profile, Video, unsigned channels, unsigned encoder_delay_samples,
         unsigned buffer_seconds = 0);
    ~Live();
    // False means backpressure. Retry that packet after the clock advances.
    // Positions refer to picture and sample-frame indices, respectively.
    bool picture(std::uint64_t index, const std::uint8_t* yuv, std::size_t bytes);
    bool audio(std::uint64_t index, const std::int16_t* pcm, std::size_t frames);
    ProgrammeFrame next();
    LiveStats stats() const;
private:
    struct State;
    std::unique_ptr<State> state_;
};
} // namespace drtv
