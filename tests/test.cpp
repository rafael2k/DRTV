// SPDX-License-Identifier: GPL-2.0-or-later
#include <drtv/drtv.hpp>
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

void transport()
{
    check(slots_for(0) == 0 && slots_for(105) == 1 && slots_for(106) == 2 &&
          slots_for(952) == 8 && slots_for(953) == 9 && slots_for(1904) == 16,
          "Fragment and padding boundary");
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
        transport();
        encode();
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
