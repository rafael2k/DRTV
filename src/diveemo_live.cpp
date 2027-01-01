// SPDX-License-Identifier: GPL-2.0-or-later
#include <drtv/diveemo.hpp>
#include <algorithm>
#include <condition_variable>
#include <deque>
#include <map>
#include <stdexcept>
#include <thread>

namespace drtv::diveemo {
#ifndef DRTV_DIVEEMO
struct Encoder::State {};
bool available() { return false; }
Encoder::Encoder(Profile) { throw std::runtime_error("Build libdrtv with DRTV_DIVEEMO=ON"); }
Encoder::~Encoder() = default;
unsigned Encoder::samples() const { return 0; }
Block Encoder::encode(const Bytes&, const std::vector<std::int16_t>&)
{
    throw std::runtime_error("Diveemo encoder disabled");
}
#endif

namespace {
unsigned delay(unsigned reserve)
{
    if (reserve > 60 || reserve%2) throw std::invalid_argument("Invalid Diveemo buffer duration");
    return 4+reserve;
}
}

struct Live::State {
    const unsigned lead, step, capacity;
    Encoder encoder;
    const Bytes padding;
    std::mutex lock;
    std::condition_variable changed;
    std::vector<std::int16_t> ring;
    std::vector<bool> present;
    std::map<std::uint64_t,Bytes> video;
    std::uint64_t elapsed = 0, consumed = 0, start = 0;
    std::uint64_t last = 0;
    bool stop = false, eof = false;
    Stats stats;
    std::exception_ptr error;
    Sequence ready;
    std::deque<Bytes> sending;
    std::thread worker;

    State(Profile p, unsigned seconds)
        : lead(delay(seconds)*rate),step(2*rate/p.fields()),capacity(lead+2*rate),
          encoder(p),padding(idle(p.field_bytes)),ring(capacity),present(capacity),
          worker([this]{ run(); }) {}

    ~State()
    {
        {
            std::lock_guard<std::mutex> guard(lock);
            stop = true;
        }
        changed.notify_one();
        worker.join();
    }

    void run() noexcept
    {
        try {
            for (;;) {
                std::vector<std::int16_t> pcm(encoder.samples());
                Bytes yuv(picture_bytes*pictures);
                std::unique_lock<std::mutex> guard(lock);
                // Two seconds of content, AAC lookahead and capture jitter.
                // Keep 1.2 s for coding. Never delay the multiplex clock.
                changed.wait(guard,[&]{return stop || elapsed+rate*6/5 >= start+lead;});
                if (stop || (eof && start >= last)) return;
                const auto deadline = start+lead;
                const auto first = start*fps/rate;
                for (auto& sample : pcm) {
                    const unsigned pos = consumed++ % capacity;
                    if (present[pos]) sample = ring[pos];
                    else if (!eof || consumed <= last) ++stats.missing_samples;
                    present[pos] = false;
                }
                for (unsigned i=0; i<pictures; ++i) {
                    auto it = video.find(first+i);
                    auto* dest = yuv.data()+i*picture_bytes;
                    if (it != video.end()) {
                        std::copy(it->second.begin(),it->second.end(),dest);
                        video.erase(it);
                    } else {
                        if (!eof || (first+i)*(rate/fps) < last) ++stats.missing_pictures;
                        if (i) std::copy_n(dest-picture_bytes,picture_bytes,dest);
                        else {
                            std::fill_n(dest,width*height,16);
                            std::fill(dest+width*height,dest+picture_bytes,128);
                        }
                    }
                }
                start += 2*rate;
                guard.unlock();
                auto block = encoder.encode(yuv,pcm);
                guard.lock();
                if (elapsed > deadline) { ++stats.late; continue; }
                stats.omitted += pictures-block.video_units;
                stats.qp = block.qp;
                ++stats.encoded;
                ready = std::move(block.fields);
            }
        } catch (...) {
            std::lock_guard<std::mutex> guard(lock);
            error = std::current_exception();
        }
    }
};

Live::Live(Profile p, unsigned reserve) : state_(std::make_unique<State>(p,reserve)) {}
Live::~Live() = default;

bool Live::picture(std::uint64_t index, const std::uint8_t* src, std::size_t n)
{
    if (!src || n != picture_bytes) throw std::invalid_argument("Expected a QCIF I420 picture");
    auto& s = *state_;
    std::lock_guard<std::mutex> guard(s.lock);
    if (s.eof) throw std::logic_error("Picture after end of Diveemo source");
    if (index > (s.elapsed+rate/2)*fps/rate || index >= (s.start+s.capacity)*fps/rate)
        return false;
    s.last = std::max(s.last,(index+1)*(rate/fps));
    if (index >= s.start*fps/rate) s.video[index].assign(src,src+n);
    return true;
}

bool Live::audio(std::uint64_t index, const std::int16_t* src, std::size_t n)
{
    if (!src || !n || n > rate) throw std::invalid_argument("Expected up to one second of PCM");
    auto& s = *state_;
    std::lock_guard<std::mutex> guard(s.lock);
    if (s.eof) throw std::logic_error("PCM after end of Diveemo source");
    if (index > s.elapsed+rate/2 || index+n > s.consumed+s.capacity) return false;
    s.last = std::max(s.last,index+n);
    for (std::size_t i=0; i<n; ++i) {
        if (index+i < s.consumed) continue;
        auto pos = (index+i)%s.capacity;
        s.ring[pos] = src[i];
        s.present[pos] = true;
    }
    return true;
}

void Live::finish()
{
    std::lock_guard<std::mutex> guard(state_->lock);
    state_->eof = true;
}

Bytes Live::next()
{
    auto& s = *state_;
    std::lock_guard<std::mutex> guard(s.lock);
    if (s.error) std::rethrow_exception(s.error);
    if (s.elapsed >= s.lead && s.elapsed%(2*rate) == 0) {
        for (auto& field : s.ready) s.sending.push_back(std::move(field));
        s.ready.clear();
    }
    s.elapsed += s.step;
    s.changed.notify_one();
    if (s.sending.empty()) return s.padding;
    auto field = std::move(s.sending.front());
    s.sending.pop_front();
    return field;
}

Stats Live::stats() const
{
    std::lock_guard<std::mutex> guard(state_->lock);
    return state_->stats;
}
} // namespace drtv::diveemo
