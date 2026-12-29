// SPDX-License-Identifier: GPL-2.0-or-later
#include <drtv/live.hpp>
#include <algorithm>
#include <condition_variable>
#include <stdexcept>
#include <thread>

namespace drtv {
namespace {
constexpr unsigned rate = 48000;
constexpr unsigned lead = 6 * rate; // 2 s capture, 2 s encode, 2 s presentation
constexpr unsigned capacity = 8 * rate;
constexpr unsigned ahead = rate / 2;
}

struct Live::State {
    Profile profile;
    Video video;
    Encoder encoder;
    Mux mux;
    unsigned channels, delay;
    std::vector<std::int16_t> ring;
    std::array<bool,capacity> present{};
    Bytes building, pending;
    std::uint64_t group = 0, queued = 0, elapsed = 0, consumed = 0;
    std::mutex lock;
    std::condition_variable ready;
    LiveStats stats;
    bool stop = false;
    std::exception_ptr error;
    std::thread worker;

    State(Profile p, Video v, unsigned n, unsigned d)
        : profile(p), video(v), encoder(p,v), mux(p), channels(n), delay(d)
    {
        if ((n != 1 && n != 2) || d >= 2 * rate)
            throw std::invalid_argument("Invalid channel count or encoder delay");
        ring.resize(capacity * n);
        worker = std::thread([this] { encode(); });
    }

    ~State()
    {
        {
            std::lock_guard<std::mutex> guard(lock);
            stop = true;
        }
        ready.notify_one();
        worker.join();
    }

    void encode() noexcept
    {
        try {
            for (;;) {
                Bytes samples;
                std::uint64_t index;
                {
                    std::unique_lock<std::mutex> guard(lock);
                    ready.wait(guard, [&]{ return stop || !pending.empty(); });
                    if (stop) return;
                    samples.swap(pending);
                    index = queued;
                }
                auto r = encoder.encode(samples.data(), samples.size());
                // The first two intervals carry idle packets. Keep source
                // numbering through omissions to preserve the audio phase.
                const bool accepted = !r.units.empty() &&
                    mux.submit(index + 2, r.units) == Admission::accepted;
                std::lock_guard<std::mutex> guard(lock);
                if (accepted) ++stats.encoded;
                else if (r.units.empty()) ++stats.overflow;
                else ++stats.late;
                stats.pictures = r.pictures;
                stats.slots = r.slots;
                stats.qp = r.qp;
                stats.seconds = r.seconds;
            }
        } catch (...) {
            std::lock_guard<std::mutex> guard(lock);
            error = std::current_exception();
        }
    }
};

Live::Live(Profile p, Video v, unsigned n, unsigned d)
    : state_(std::make_unique<State>(p, v, n, d)) {}
Live::~Live() = default;

bool Live::picture(std::uint64_t index, const std::uint8_t* yuv, std::size_t bytes)
{
    auto& s = *state_;
    const unsigned count = s.video.pictures;
    if (!yuv || bytes != s.video.input_bytes() / count)
        throw std::invalid_argument("Expected one YUV420p picture");
    const auto part = index % count;
    const auto group = index / count;
    {
        std::lock_guard<std::mutex> guard(s.lock);
        if (index > (s.elapsed + ahead) * count / (2 * rate)) return false;
        if ((group + 2) * 2 * rate < s.elapsed) return true;
    }
    // A gap invalidates the interval. Only its first picture can start it.
    if (!part) {
        s.group = group;
        s.building.clear();
        s.building.reserve(s.video.input_bytes());
    }
    if (group != s.group || s.building.size() != part * bytes) return true;
    s.building.insert(s.building.end(), yuv, yuv + bytes);
    if (part + 1 == count) {
        std::lock_guard<std::mutex> guard(s.lock);
        if (!s.pending.empty()) ++s.stats.replaced;
        s.pending.swap(s.building);
        s.building.clear();
        s.queued = group;
        s.ready.notify_one();
    }
    return true;
}

bool Live::audio(std::uint64_t index, const std::int16_t* pcm, std::size_t frames)
{
    if (!pcm || !frames || frames > rate)
        throw std::invalid_argument("Expected up to one second of PCM");
    auto& s = *state_;
    std::lock_guard<std::mutex> guard(s.lock);
    if (index > s.elapsed + ahead) return false;
    // At most lead + ahead + one packet separates writer and reader.
    // Track gaps separately from valid samples of digital silence.
    for (std::size_t i = 0; i < frames; ++i) {
        if (index + i < s.consumed) continue;
        const auto pos = (index + i) % capacity;
        std::copy_n(pcm + i*s.channels, s.channels, &s.ring[pos*s.channels]);
        s.present[pos] = true;
    }
    return true;
}

ProgrammeFrame Live::next()
{
    auto& s = *state_;
    ProgrammeFrame out{s.mux.next(), {}, 0};
    const unsigned step = 2 * rate / s.profile.frames();
    const unsigned block = step == 4800 ? 2 * step : step;
    std::lock_guard<std::mutex> guard(s.lock);
    if (s.error) std::rethrow_exception(s.error);
    if (s.elapsed % block == 0) {
        out.pcm.resize(block * s.channels);
        for (unsigned i = 0; i < block; ++i) {
            if (s.elapsed + i + s.delay < lead) continue;
            const auto pos = s.consumed++ % capacity;
            if (s.present[pos]) {
                std::copy_n(&s.ring[pos*s.channels], s.channels, &out.pcm[i*s.channels]);
                s.present[pos] = false;
            } else ++out.missing_samples;
        }
    }
    s.elapsed += step;
    return out;
}

LiveStats Live::stats() const
{
    std::lock_guard<std::mutex> guard(state_->lock);
    return state_->stats;
}
} // namespace drtv
