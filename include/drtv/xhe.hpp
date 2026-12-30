// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include "drtv.hpp"

namespace drtv {
// One instance per uninterrupted 48 kHz USAC encoder run. Call once per
// logical frame, including fill. AU starts are counted when signalled,
// including a deferred 0xffe/0xfff border in the following directory.
class XheTiming {
    std::uint64_t starts = 0;
    unsigned lag = 0;
    bool valid = false;
public:
    void stamp(Bytes& field, std::uint64_t frame, bool modeE,
               std::uint8_t audioHeader, unsigned samplesPerUnit)
    {
        const unsigned step = modeE ? 2 : 1;
        if (frame % step == 0) starts += audioHeader >> 4;
        if (frame % (modeE ? 20 : 5) == 0) {
            // The final signalled AU is still open. Reference the end of
            // the first complete audio superframe of this interval.
            const auto nominal = (frame+step)*(modeE ? 4800 : 19200);
            const auto released = starts ? (starts-1)*samplesPerUnit : 0;
            valid = released && (audioHeader >> 4) && released <= nominal &&
                    nominal-released <= 96000;
            if (valid) lag = unsigned(nominal-released);
        }
        if (!valid || field.size() < 16 || (field[0]!=0x2b && field[0]!=0x23)) return;
        field[0] |= 0x40;
        for (unsigned i=0; i<4; ++i) field[4+i] = std::uint8_t(lag >> (24-8*i));
    }
};
}
