// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include "drtv.hpp"
#include <memory>

namespace drtv::diveemo {
// Candidate TV profile. This is a separate data service, never an RT field.
constexpr unsigned application_id = 0x5456, fac_application = 27;
constexpr unsigned width = 176, height = 144, fps = 8, rate = 24000;
constexpr unsigned picture_bytes = width * height * 3 / 2;
constexpr unsigned pictures = 2 * fps;
Bytes application_data(); // SDC type 5 application bytes, including TV

enum class Stream : unsigned { video = 0, audio = 1, padding = 7 };
struct Unit {
    Stream stream;
    std::uint64_t ms; // Full time on input. Low 16 bits on reception.
    Bytes data;
    bool intra = false;
};

// One entry per access unit, including units crossing field boundaries.
// Accepts complete AVC Annex B pictures and raw AAC access units, without ADTS.
Sequence pack(const std::vector<Unit>& units, unsigned field_bytes = 2749);
Bytes idle(unsigned field_bytes = 2749);

class Reader {
public:
    // Pass an empty field for an erasure. Payload errors are local to one AU.
    std::vector<Unit> feed(const Bytes& field);
    void finish(); // Account for an incomplete final unit.
    std::uint64_t errors() const { return damage; }
private:
    Unit partial{};
    unsigned length = 0, checksum = 0;
    std::uint64_t damage = 0;
};

struct Profile {
    unsigned field_bytes = 2749;
    bool mode_e = false;
    int qp = 34;
    unsigned audio_bps = 16000;
    unsigned fields() const { return mode_e ? 20 : 5; } // Two seconds
};

struct Block {
    Sequence fields;
    unsigned video_units = 0, audio_units = 0;
    int qp = 0;
};

bool available(); // Both libx264 and native AAC-LC available through libavcodec.
class Encoder {
public:
    explicit Encoder(Profile = {});
    ~Encoder();
    // Exactly 16 consecutive I420 pictures. The amount of 24 kHz mono
    // PCM varies with AAC framing. Ask before each encode, including the first.
    unsigned samples() const;
    Block encode(const Bytes& yuv, const std::vector<std::int16_t>& pcm);
private:
    struct State;
    std::unique_ptr<State> state_;
};

struct Stats {
    std::uint64_t encoded{}, late{}, missing_pictures{}, missing_samples{}, omitted{};
    int qp{};
};

class Live {
public:
    explicit Live(Profile = {}, unsigned buffer_seconds = 0);
    ~Live();
    // One capture thread, time zero shared by both tracks. Retry on false.
    bool picture(std::uint64_t index, const std::uint8_t* yuv, std::size_t bytes);
    bool audio(std::uint64_t index, const std::int16_t* pcm, std::size_t frames);
    // After the last capture packet, pad the last interval and return
    // valid idle fields indefinitely without advancing either codec.
    void finish();
    // Called by the multiplex clock. All codec work runs on a separate thread.
    Bytes next();
    Stats stats() const;
private:
    struct State;
    std::unique_ptr<State> state_;
};
} // namespace drtv::diveemo
