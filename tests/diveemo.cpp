// SPDX-License-Identifier: GPL-2.0-or-later
#include <drtv/diveemo.hpp>
#include <algorithm>
#include <iostream>
#include <chrono>
#include <thread>
#include <random>
#include <stdexcept>
#include <string>
using namespace drtv::diveemo;
using drtv::Bytes;

static void check(bool valid)
{
    if (!valid) throw std::runtime_error("Diveemo check failed");
}
static Bytes fromHex(const std::string& hex)
{
    Bytes result;
    for (unsigned i=0; i<hex.size(); i+=2)
        result.push_back(std::stoul(hex.substr(i,2),nullptr,16));
    return result;
}

int main()
{
    check(application_data() == fromHex("5456000030000580902019200c"));
    std::vector<Unit> units{{Stream::video,65535,{'a','b','c','d'},true},
                            {Stream::audio,65536,{'e','f','g','h','i','j','k','l','m','n','o','p'}}};
    auto fields = pack(units,32);
    check(fields.size() == 2);
    check(fields[0] == fromHex("02016162636465666768696a6b6c2006000c0000403ed110020004ffffd30961"));
    Reader rx;
    auto first = rx.feed(fields[0]);
    auto second = rx.feed(fields[1]);
    check(first.size() == 1 && first[0].intra && first[0].ms == 65535 && first[0].data == units[0].data);
    check(second.size() == 1 && second[0].ms == 0 && second[0].data == units[1].data);
    rx.finish();
    check(!rx.errors());
    for (unsigned pos : {2u,31u}) {
        auto corrupt = fields.front();
        corrupt[pos] ^= 1;
        Reader damaged;
        check(damaged.feed(corrupt).empty());
        auto ok = damaged.feed(fields[1]);
        check(ok.size() == 1 && ok[0].data == units[1].data && damaged.errors() == 1);
    }
    Reader dropped;
    dropped.feed(fields.front());
    dropped.feed({});
    check(dropped.feed(fields.back()).empty() && dropped.errors() == 1);
    for (unsigned size : {12,32,621,2749,4096}) {
        check(rx.feed(idle(size)).empty());
        auto split = pack({{Stream::video,0,Bytes(60000,42),true}},size);
        unsigned count = 0;
        for (auto& f : split)
            for (auto& u : rx.feed(f)) {
                check(u.data == Bytes(60000,42));
                ++count;
            }
        check(count == 1 && !rx.errors());
    }
    auto many = pack(std::vector<Unit>(128,{Stream::audio,0,{1}}),4095);
    check(many.size() == 2 && many[0][0] == 127 && rx.feed(many[0]).size() == 127);
    check(rx.feed(many[1]).size() == 1 && !rx.errors());
    if (!available()) return 0;
    for (auto p : {Profile{},Profile{621,true}}) {
        Encoder encoder(p);
        Bytes yuv(picture_bytes*pictures,128);
        unsigned nv = 0, na = 0;
        // Run across an AAC frame-count transition and the 16-bit wrap.
        for (unsigned n=0; n<34; ++n) {
            std::vector<std::int16_t> pcm(encoder.samples());
            auto block = encoder.encode(yuv,pcm);
            check(block.fields.size() == p.fields() && block.video_units == pictures);
            for (const auto& field : block.fields) {
                check(field.size() == p.field_bytes);
                for (auto& u : rx.feed(field)) {
                    if (u.stream == Stream::video) {
                        check(u.ms == (nv*125 % 65536) && u.intra == (nv%16 == 0));
                        ++nv;
                    } else {
                        check(u.stream == Stream::audio && u.ms == ((na*1024+12)/24 % 65536));
                        ++na;
                    }
                }
            }
        }
        rx.finish();
        check(nv == 544 && na == 1594 && !rx.errors());
    }
    // A very noisy sequence forces rate adaptation. Even at maximum
    // quantization the encoder must retain all audio and only whole pictures.
    Encoder encoder({621,true,30});
    std::mt19937 random(17);
    Bytes yuv(picture_bytes*pictures);
    for (auto& b : yuv) b = std::uint8_t(random());
    auto block = encoder.encode(yuv,std::vector<std::int16_t>(encoder.samples()));
    check(block.fields.size() == 20 && block.qp > 30 && block.audio_units == 47);
    unsigned audio = 0, video = 0;
    for (auto& field : block.fields) {
        for (auto& unit : rx.feed(field)) {
            if (unit.stream == Stream::audio) ++audio;
            else { check(unit.ms == video*125); ++video; }
        }
    }
    rx.finish();
    check(!rx.errors() && audio == 47 && video == block.video_units);

    // Advance a virtual multiplex clock with a partial last interval.
    Live live;
    check(!live.picture(5,yuv.data(),picture_bytes));
    check(live.picture(0,yuv.data(),picture_bytes));
    std::vector<std::int16_t> pcm(rate/8);
    check(live.audio(0,pcm.data(),pcm.size()));
    live.finish();
    for (int i=0; i<10; ++i) check(live.next() == idle());
    for (int i=0; i<500 && !live.stats().encoded; ++i)
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    check(live.stats().encoded == 1 && !live.stats().late);
    check(live.next() != idle());
    for (int i=1; i<5; ++i) live.next();
    check(live.next() == idle());
    std::cout << "Diveemo AVC/AAC and transport checks passed\n";
}
