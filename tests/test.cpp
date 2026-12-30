// SPDX-License-Identifier: GPL-2.0-or-later
#include <drtv/live.hpp>
#include <drtv/xhe.hpp>
#include <chrono>
#include <thread>
#include <algorithm>
#include <iostream>
#include <stdexcept>

namespace {
using namespace drtv;

void check(bool value, const char* message)
{
    if (!value) throw std::runtime_error(message);
}

template<class F> void invalid(F fn)
{
    try { fn(); }
    catch (const std::invalid_argument&) { return; }
    throw std::runtime_error("Invalid input accepted");
}

void timing()
{
    for (bool modeE : {false,true}) {
        XheTiming timing;
        const unsigned frames = modeE ? 20 : 5;
        unsigned borders = 0;
        for (unsigned i=0; i<2*frames; ++i) {
            Bytes field(16,0);
            if (i>=frames) field[0]=modeE ? 0x23 : 0x2b;
            const unsigned count = modeE ? (i%2 ? 15 : 2) : 4;
            if (i<=frames && (!modeE || !(i%2))) borders+=count;
            timing.stamp(field,i,modeE,uint8_t(count<<4),4096);
            if (i<frames) check(field==Bytes(16,0),"fill changed");
            else {
                const unsigned expected=96000+(modeE ? 9600 : 19200)-(borders-1)*4096;
                check(field[0]==(modeE ? 0x63 : 0x6b) && !field[4] && !field[5] &&
                      field[6]*256u+field[7]==expected,"repeated USAC sample reference");
            }
        }
    }
}

void transport()
{
    invalid([] { Mux m({9000, 0, 2, Format::hevc, 16}); });
    invalid([] { Mux m({9000, 0, 2, Format::hevc, 4096}); });
    invalid([] { Mux m({9000, 1, 2, Format::hevc, 1399}); });
    invalid([] { Mux m({9000, 0, 2, Format::legacy_vvc, 1399}); });
    for (Profile p : {Profile{36000,0,0,Format::hevc,2092},
                      Profile{9000,0,2,Format::vvc,1399}}) {
        Mux mux(p);
        Sequence units(20, Bytes(1, 0x42));
        units.front().resize(p.budget()-59, 0x41);
        check(mux.submit(0,units)==Admission::accepted, "Exact synchronous capacity");
        units.back().push_back(1);
        check(mux.submit(1,units)==Admission::oversized, "One byte over capacity");
        for (unsigned i=0; i<2*p.frames(); ++i) {
            const auto frame = mux.next();
            const auto& b = frame.packets;
            check(b.size()==p.sync_bytes && frame.missing==(i>=p.frames()), "Synchronous frame");
            if (i>=p.frames()-p.guard_frames)
                check(b==Bytes(p.sync_bytes), "Idle frame and guard are zero");
            else
                check(b[1]==1 && (unsigned(b[10])*256+b[11])==i*(p.sync_bytes-16),
                      "Synchronous fragment offset");
        }
    }
    check(slots_for(0) == 0 && slots_for(105) == 1 && slots_for(106) == 2 &&
          slots_for(952) == 8 && slots_for(953) == 9 && slots_for(1904) == 16,
          "Fragment and padding boundary");
    invalid([] { Mux m(mode_e, 1); });
    invalid([] { Mux m(mode_e, 33); });
    invalid([] { Mux m({0, 4, 0}); });
    invalid([] { Mux m({9000, 0, 0}); });
    invalid([] { Mux m({36000, 12, 5}); });
    invalid([] { Mux(mode_e).submit(0, Sequence(29, Bytes{1})); });
    invalid([] { Mux(mode_e).submit(0, Sequence(20)); });

    // An allocation with a non-integral number of CI cycles per interval.
    Profile profile{36000, 5, 1};
    Mux mux(profile);
    Sequence full(20, Bytes(105, 0x21));
    auto excess = full;
    excess.back().push_back(0);
    check(mux.submit(0, excess) == Admission::oversized, "Reject one slot over budget");
    check(mux.submit(0, full) == Admission::accepted, "Exact budget");
    check(mux.submit(0, full) == Admission::duplicate, "No replacement");
    check(mux.submit(2, full) == Admission::ahead, "Queue bound");

    for (unsigned i = 0; i < 15; ++i) {
        const auto frame = mux.next();
        check(frame.number == i && frame.packets.size() == 5 * packet_bytes, "Frame size");
        check(frame.missing == (i >= 5 && i < 10), "Whole missing interval");
        for (unsigned s = 0; s < 5; ++s) {
            const auto* pkt = frame.packets.data() + s * packet_bytes;
            check((pkt[0] & 7) == ((5 * i + s) & 7), "Continuity across gaps");
            if (frame.missing || i % 5 == 4)
                check((pkt[0] & 0xf8) == 0xc8 && pkt[1] == 1 && pkt[2] == 0, "Idle DU");
            else if (i % 5 == 0 && !s)
                check(pkt[1] == 0x13 && pkt[2] == i / 5 + 1, "Restart with epoch");
        }
        if (i == 0) check(mux.submit(2, full) == Admission::accepted, "Queue next after gap");
        if (i == 5) check(mux.submit(1, full) == Admission::late, "No partial late join");
    }
}

void buffered()
{
    const Video v{192,144,16,38,2};
    invalid([&] { Live l(mode_e,v,1,0,1); });
    invalid([&] { Live l(mode_e,v,1,0,62); });
    invalid([] { Video{720,576,50,38,4,{0,15}}.input_bytes(); });
    invalid([] { Video{720,480,60,38,4,{32,65536}}.input_bytes(); });
    check(Video{720,576,50,38,4,{16,15}}.input_bytes()==31104000,"576p25 input");
    check(Video{720,480,60,38,4,{32,27}}.input_bytes()==31104000,"480p30 input");

    // Fill a seven-interval ring and cycle it twice with 60 pictures per IDR.
    Mux m(mode_e,7);
    Sequence full(60,Bytes{1});
    for (unsigned i=0;i<7;++i)
        check(m.submit(i,full)==Admission::accepted,"preload mux");
    check(m.submit(7,full)==Admission::ahead,"bounded mux");
    for (unsigned i=0;i<14;++i) {
        for (unsigned f=0;f<mode_e.frames();++f) {
            const auto frame=m.next();
            check(!frame.missing,"buffered interval missing");
            if (!f) check(frame.packets[2]==0x13 && frame.packets[3]==i+1,"mux ring epoch");
        }
        check(m.submit(i+7,full)==Admission::accepted,"reuse mux slot");
    }

    // Present all audio samples exactly once, including across ring wrap.
    for (const Profile p : {mode_e,mode_b}) {
        Live l(p,v,1,0,10);
        const unsigned step=96000/p.frames();
        std::vector<std::int16_t> pcm(step);
        std::uint64_t read=0;
        for (unsigned i=0;i<20*p.frames();++i) {
            for (unsigned j=0;j<step;++j) pcm[j]=1+(i*step+j)%31000;
            check(l.audio(i*step,pcm.data(),step),"write PCM");
            const auto f=l.next();
            check(!f.missing_samples,"PCM buffer underflow");
            for (const auto sample : f.pcm) {
                check(sample==(read < 16*48000 ? 0 : 1+(read-16*48000)%31000),
                      "PCM buffer order");
                ++read;
            }
        }
    }
}

void programme()
{
    const Video v{192,144,16,38,2};
    invalid([&]{ Live l(mode_e, v, 3, 0); });
    invalid([&]{ Live l(mode_e, v, 1, 96000); });
    for (const Profile p : {mode_e, mode_b}) {
        Live l(p, v, 2, 3004);
        const std::int16_t pair[] = {100,-200,300,-400};
        check(!l.audio(48000, pair, 2), "Audio backpressure");
        check(l.audio(0, pair, 2), "Audio accepted");
        check(l.audio(3, pair, 1), "Audio after a timestamp gap");
        const auto block = p.frame_ticks == 9000 ? 9600u : 19200u;
        const Bytes pic(v.input_bytes()/v.pictures,128);
        check(!l.picture(16, pic.data(), pic.size()), "Video backpressure");
        unsigned sent = 0;
        for (unsigned i = 0; i < p.frames()*3; ++i) {
            while (sent < v.pictures && l.picture(sent,pic.data(),pic.size())) ++sent;
            if (i == p.frames()*2) {
                for (int j = 0; j < 500 && !l.stats().encoded; ++j)
                    std::this_thread::sleep_for(std::chrono::milliseconds(10));
                check(l.stats().encoded == 1, "First sequence accepted");
            }
            const auto f = l.next();
            check(f.video.number == i && f.video.missing == (i < p.frames()*2),
                  "Video prebuffer and presentation lead");
            if (p.frame_ticks == 9000 && i % 2) {
                check(f.pcm.empty(), "Second half reuses encoded audio");
                continue;
            }
            check(f.pcm.size() == block*2, "Audio superframe");
            if (i + (p.frame_ticks == 9000 ? 2 : 1) == p.frames()*3) {
                const auto* x = f.pcm.data() + (block-3004)*2;
                check(x[-1] == 0 && x[0] == 100 && x[1] == -200 && x[2] == 300 &&
                      x[3] == -400 && x[4] == 0 && x[5] == 0 && x[6] == 100 &&
                      f.missing_samples == 3001, "Exact FDK advance and silence in gap");
            } else check(!f.missing_samples, "No underflow during priming");
        }
        check(l.audio(0,pair,1), "Discard obsolete PCM");
        check(l.next().missing_samples == block, "Never replay obsolete PCM");
    }
}

void compact()
{
    for (auto format : {Format::hevc, Format::vvc}) {
        Profile p{36000,16,0,format};
        Sequence units(20, Bytes(474, 1));
        Mux mux(p);
        check(mux.submit(0, units) == Admission::accepted, "Exact compact capacity");
        units[0].push_back(0);
        check(mux.submit(1, units) == Admission::oversized, "Reject one extra octet");
        const auto first = mux.next();
        const auto* du = first.packets.data()+1;
        check(du[0] == (format==Format::hevc ? 0x2b : 0x23) && du[1]==1 &&
              du[2]==0 && du[3]==20 && du[16]==1 && du[17]==218, "Compact directory");
        if (format==Format::hevc && !hevc_available()) continue;
        Video input{160,120,16,40,2};
        Bytes samples(input.input_bytes(), 128);
        auto r = Encoder(p,input).encode(samples.data(), samples.size());
        check(r.units.size()==16 && r.slots<=80, "Compact encoding");
        check(mux.submit(1,r.units)==Admission::accepted, "Submit compact encoding");
    }
}

void hevcPrefix()
{
    const Profile p{9000, 1, 2, Format::hevc};
    Sequence units(20, Bytes{42});
    units[18].clear();
    invalid([&] { Mux(p).submit(0, units); });
    units[19].clear();
    invalid([&] { Mux({9000, 1, 2, Format::vvc}).submit(0, units); });
    Mux mux(p);
    check(mux.submit(0, units)==Admission::accepted, "HEVC held positions");
    const auto frame = mux.next();
    // Padded packet, 16-byte header, 40-byte directory, 18 bytes of video.
    const auto* du = frame.packets.data()+2;
    check(frame.packets[1]==74 && du[3]==20 && du[9]==58 &&
          du[51]==1 && !du[53] && !du[55], "Preserve cadence and trim payload");
    units.front().clear();
    invalid([&] { Mux(p).submit(0, units); });
    if (!hevc_available()) return;

    // A flat IDR fits. The following noisy picture cannot fit, and no
    // subsequent P picture may be sent without it.
    Video v{160,120,20,24,1};
    Bytes samples(v.input_bytes(),128);
    const size_t size = samples.size()/v.pictures;
    unsigned seed = 1;
    for (size_t i=size; i<2*size; ++i) {
        seed = 1664525u*seed + 1013904223u;
        samples[i] = seed >> 24;
    }
    Encoder encoder(p,v);
    auto r = encoder.encode(samples.data(), samples.size());
    check(r.pictures==20 && r.codedPictures()==1 && r.slots<=p.budget() &&
          mux.submit(1,r.units)==Admission::accepted, "Keep complete IDR");
    std::swap_ranges(samples.begin(),samples.begin()+size,samples.begin()+size);
    auto next = encoder.encode(samples.data(),samples.size());
    check(next.qp>r.qp && next.units.empty(), "Raise QP and reject oversized IDR");
}

void encode()
{
    Video v{192, 144, 16, 38, 2};
    invalid([] { Encoder e(mode_a, {193, 144, 16}); });
    invalid([] { Encoder e(mode_a, {192, 144, 17}); });
    Encoder enc(mode_e, v);
    Bytes samples(v.input_bytes(), 128);
    invalid([&] { enc.encode(samples.data(), samples.size()-1); });
    auto r = enc.encode(samples.data(), samples.size());
    check(r.units.size() == 16 && r.qp == v.qp && r.slots <= mode_e.budget(), "VVC encoding");
    check(Mux(mode_e).submit(0, r.units) == Admission::accepted, "Encoder to multiplexer");

    // Sixteen slots cannot accommodate a nontrivial IDR plus 15 pictures.
    Encoder tight({9000, 1, 4}, v);
    r = tight.encode(samples.data(), samples.size());
    check(r.units.empty() && r.slots > 1, "Reject complete oversized sequence");
    const auto next = tight.encode(samples.data(), samples.size());
    check(next.qp > r.qp, "Raise QP after an overflow");
}
} // namespace

int main()
{
    try {
        timing();
        transport();
        encode();
        compact();
        hevcPrefix();
        programme();
        buffered();
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
