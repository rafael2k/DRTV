// SPDX-License-Identifier: GPL-2.0-or-later
#include <drtv/drtv.hpp>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <future>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <thread>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

namespace {
using namespace std::chrono;
using Clock = steady_clock;

int number(const std::string& value)
{
    std::size_t end;
    const auto n = std::stoi(value, &end);
    if (end != value.size() || n < 0) throw std::invalid_argument("Invalid integer: " + value);
    return n;
}

drtv::Profile profile(const std::string& name)
{
    if (name == "e") return drtv::mode_e;
    if (name == "e4") return drtv::mode_e_4qam;
    if (name == "a") return drtv::mode_a;
    if (name == "b") return drtv::mode_b;
    throw std::invalid_argument("Expected profile e, e4, a or b");
}

void output(const drtv::LogicalFrame& frame)
{
    const auto& p = frame.packets;
    if (std::fwrite(p.data(), 1, p.size(), stdout) != p.size() || std::fflush(stdout))
        throw std::runtime_error("Cannot write video packets");
}

bool read_block(drtv::Bytes& yuv, bool live)
{
    std::cin.read(reinterpret_cast<char*>(yuv.data()), yuv.size());
    if (std::cin) return true;
    if (std::cin.eof() && !std::cin.bad()) {
        if (!std::cin.gcount()) return false;
        if (live) {
            std::fprintf(stderr, "Discarding incomplete final interval\n");
            return false;
        }
    }
    throw std::runtime_error("Expected complete two-second input blocks");
}

void encode(drtv::Encoder& encoder, drtv::Mux& mux, std::uint64_t index,
            const drtv::Bytes& yuv, bool live)
{
    auto r = encoder.encode(yuv.data(), yuv.size());
    // File mode promises every requested picture or an explicit failure.
    const auto coded = r.codedPictures();
    const auto outcome = !coded || (!live && coded != r.pictures)
        ? drtv::Admission::oversized : mux.submit(index, r.units);
    const char* status = outcome == drtv::Admission::accepted ? "accepted" :
                         outcome == drtv::Admission::oversized ? "over-budget" :
                         outcome == drtv::Admission::late ? "late" : "queue-error";
    std::fprintf(stderr, "interval=%llu qp=%d pictures=%u slots=%u seconds=%.3f %s\n",
                 static_cast<unsigned long long>(index), r.qp, coded, r.slots, r.seconds, status);
    if (outcome != drtv::Admission::accepted &&
        (!live || (outcome != drtv::Admission::oversized && outcome != drtv::Admission::late)))
        throw std::runtime_error("Sequence rejected. Check input rate, QP and packet budget");
}

void stream(drtv::Profile p, drtv::Video v, bool live)
{
    if (!live && p.format == drtv::Format::legacy_vvc && v.pictures > p.budget())
        throw std::invalid_argument("Too few slots for the requested picture count");
    drtv::Mux mux(p);
    drtv::Bytes input(v.input_bytes());
    if (!live) {
        for (std::uint64_t i = 0; read_block(input, live); ++i) {
            // File encoding has no CPU deadline. Keep the requested cadence
            // and QP across independent intervals even on a slow host.
            drtv::Encoder encoder(p,v);
            encode(encoder, mux, i, input, false);
            for (unsigned j = 0; j < p.frames(); ++j) output(mux.next());
        }
        return;
    }

    drtv::Encoder encoder(p,v);
    // One capture buffer and at most one encoding job. Start the multiplex
    // clock four seconds after the first input byte, independent of encoder I/O.
    if (std::cin.peek() == EOF) return;
    const auto start = Clock::now();
    const auto period = milliseconds(p.frame_ticks / 90);
    std::atomic<std::uint64_t> stop{std::numeric_limits<std::uint64_t>::max()};
    auto clock = std::async(std::launch::async, [&] {
        for (std::uint64_t n = 0; n < stop; ++n) {
            std::this_thread::sleep_until(start + seconds(4) + period * n);
            if (n >= stop) break;
            auto frame = mux.next();
            if (frame.missing && n % p.frames() == 0)
                std::fprintf(stderr, "interval=%llu idle\n", static_cast<unsigned long long>(n/p.frames()));
            output(frame);
        }
    });
    try {
        std::future<void> job;
        std::uint64_t i = 0;
        while (read_block(input, live)) {
            if (clock.wait_for(seconds(0)) == std::future_status::ready) clock.get();
            // Pace file input. After a capture stall, skip intervals that can
            // no longer be sent instead of accumulating an unbounded delay.
            const auto elapsed = duration_cast<milliseconds>(Clock::now() - start).count();
            if (elapsed >= 4000) i = std::max(i, std::uint64_t((elapsed - 2000) / 2000));
            std::this_thread::sleep_until(start + seconds(2 * (i + 1)));
            if (job.valid() && job.wait_for(seconds(0)) != std::future_status::ready) {
                std::fprintf(stderr, "interval=%llu encoder-busy\n", static_cast<unsigned long long>(i));
            } else {
                if (job.valid()) job.get();
                job = std::async(std::launch::async, [&, i, block=std::move(input)] {
                    encode(encoder, mux, i, block, true);
                });
                input.resize(v.input_bytes());
            }
            ++i;
        }
        stop = i * p.frames();
        if (job.valid()) job.get();
        clock.get();
    } catch (...) {
        stop = 0;
        throw;
    }
}
} // namespace

int main(int argc, char** argv)
{
    // With no explicit codec, retain byte compatibility with the reference vectors.
    std::string codec = "vvc-legacy";
    if (argc > 2 && std::string(argv[1]) == "--codec") {
        codec = argv[2];
        argc -= 2;
        argv += 2;
    }
    if ((argc != 7 && argc != 8) || (std::string(argv[1]) != "--file" && std::string(argv[1]) != "--live")) {
        std::cerr << "Usage: drtv-encode [--codec hevc|vvc|vvc-legacy] --file|--live e|e4|a|b WIDTH HEIGHT 8|10|12.5|15|25|30 QP [SAR_W:SAR_H]"
                     " < input.yuv > video.pkt\n";
        return 2;
    }
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    std::cin.tie(nullptr);
    try {
        const unsigned pictures = std::string(argv[5]) == "12.5" ? 25u : 2u * number(argv[5]);
        drtv::SampleAspect sar;
        if (argc == 8) {
            const std::string ratio(argv[7]);
            const auto colon = ratio.find(':');
            if (colon == std::string::npos) throw std::invalid_argument("Expected SAR_W:SAR_H");
            sar = {unsigned(number(ratio.substr(0,colon))), unsigned(number(ratio.substr(colon+1)))};
        }
        auto p = profile(argv[2]);
        if (codec == "hevc") p.format = drtv::Format::hevc;
        else if (codec == "vvc") p.format = drtv::Format::vvc;
        else if (codec != "vvc-legacy") throw std::invalid_argument("Unknown video codec");
        if (p.format != drtv::Format::legacy_vvc && p.frame_ticks == 36000) p.guard_frames = 0;
        stream(p, {unsigned(number(argv[3])), unsigned(number(argv[4])),
                                  pictures, number(argv[6]), 4, sar}, std::string(argv[1]) == "--live");
    } catch (const std::exception& e) {
        std::cerr << "drtv-encode: " << e.what() << '\n';
        return 1;
    }
}
