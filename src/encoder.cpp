// SPDX-License-Identifier: GPL-2.0-or-later
#include <drtv/drtv.hpp>
#include <vvenc/vvenc.h>
#include <algorithm>
#include <chrono>
#include <iterator>
#include <memory>
#include <stdexcept>

namespace drtv {
#ifdef DRTV_HEVC
void compress_hevc(Video, const std::uint8_t*, Result&);
#else
bool hevc_available() { return false; }
#endif
namespace {
void free_frame(vvencYUVBuffer* p) { vvenc_YUVBuffer_free(p, true); }
void free_au(vvencAccessUnit* p) { vvenc_accessUnit_free(p, true); }

void compress(Video v, const std::uint8_t* source, Profile profile, Result& output)
{
    const auto pictures = output.pictures;
    const bool compact = profile.format != Format::legacy_vvc;
    std::size_t length = 2 * pictures;
    const auto qp = output.qp;
    vvenc_config c;
    if (vvenc_init_default(&c, v.width, v.height, pictures / 2, 0, qp, VVENC_FASTER))
        throw std::runtime_error("Cannot initialize VVenC defaults");
    c.m_FrameRate = pictures % 2 ? pictures : pictures / 2;
    c.m_FrameScale = pictures % 2 ? 2 : 1;
    c.m_TicksPerSecond = 90000;
    c.m_inputBitDepth[0] = c.m_inputBitDepth[1] = 8;
    c.m_numThreads = v.threads;
    c.m_verbosity = VVENC_SILENT;
    c.m_GOPSize = 8;
    // One random access point per sequence, including 50/60-picture input.
    c.m_IntraPeriod = pictures > 32 ? 64 : 32;
    if (v.sar.width != v.sar.height) {
        c.m_vuiParametersPresent = 1;
        c.m_aspectRatioInfoPresent = true;
        c.m_aspectRatioIdc = 255;
        c.m_sarWidth = int(v.sar.width);
        c.m_sarHeight = int(v.sar.height);
    }
    c.m_picReordering = false;
    c.m_poc0idr = true;
    c.m_DecodingRefreshType = VVENC_DRT_NONE;
    c.m_AccessUnitDelimiter = 1;
    c.m_LookAhead = 0;
    c.m_vvencMCTF.MCTF = 0;
    c.m_blockImportanceMapping = false;
    c.m_maxParallelFrames = 0;
    c.m_usePerceptQPA = false;
    c.m_GOPQPA = 0;
    c.m_numParallelGOPs = 0;

    // Keep the full-rate SD configuration even when the controller temporarily
    // drops pictures. Enabling expensive filters during overload slows recovery.
    if (v.height >= 480 && v.pictures >= 50) {
        c.m_internalBitDepth[0] = c.m_internalBitDepth[1] = 10;
        c.m_alf = c.m_ccalf = false;
        c.m_SearchRange = 32;
        c.m_minSearchWindow = 16;
    }

    // VVenC cannot reconfigure QP in place. Each interval starts at an IDR.
    std::unique_ptr<vvencEncoder, decltype(&vvenc_encoder_close)>
        enc(vvenc_encoder_create(), vvenc_encoder_close);
    if (!enc) throw std::bad_alloc();
    if (vvenc_encoder_open(enc.get(), &c) || vvenc_get_config(enc.get(), &c))
        throw std::runtime_error(vvenc_get_last_error(enc.get()));

    std::unique_ptr<vvencYUVBuffer, decltype(&free_frame)> pic(vvenc_YUVBuffer_alloc(), free_frame);
    std::unique_ptr<vvencAccessUnit, decltype(&free_au)> au(vvenc_accessUnit_alloc(), free_au);
    if (!pic || !au) throw std::bad_alloc();
    vvenc_YUVBuffer_alloc_buffer(pic.get(), VVENC_CHROMA_420, v.width, v.height);
    vvenc_accessUnit_alloc_payload(au.get(), 1024 * 1024);
    if (!au->payload) throw std::bad_alloc();

    auto& result = output.units;
    result.reserve(pictures);
    unsigned sent = 0;
    bool done = false;
    while (!done) {
        const bool draining = sent == pictures;
        if (!draining) {
            // Select the nearest source sample without accumulating fractional drift.
            const unsigned index = (sent * v.pictures + pictures / 2) / pictures;
            auto in = source + index * v.width * v.height * 3 / 2;
            for (auto& plane : pic->planes) {
                if (!plane.ptr) throw std::bad_alloc();
                for (int y = 0; y < plane.height; ++y)
                    for (int x = 0; x < plane.width; ++x)
                        plane.ptr[y * plane.stride + x] = *in++ << (c.m_internalBitDepth[0] - 8);
            }
            pic->sequenceNumber = sent;
            pic->cts = sent * sequence_ticks / pictures;
            pic->ctsValid = true;
            ++sent;
        }
        vvenc_accessUnit_reset(au.get());
        if (vvenc_encode(enc.get(), draining ? nullptr : pic.get(), au.get(), &done))
            throw std::runtime_error(vvenc_get_last_error(enc.get()));
        if (au->payloadUsedSize) {
            if (result.size() >= pictures || au->poc != result.size() || (result.empty() && !au->rap))
                throw std::runtime_error("Expected an independent sequence in display order");
            length += au->payloadUsedSize;
            output.slots = compact ? profile.cost(length) : output.slots + slots_for(au->payloadUsedSize);
            // Only version 1 needs a separate packet per remaining picture.
            const auto remaining = compact ? 0u : pictures - result.size() - 1;
            if (au->payloadUsedSize > 65535 || (compact && length > 65535) ||
                output.slots + remaining > profile.budget()) {
                result.clear();
                return;
            }
            result.emplace_back(au->payload, au->payload + au->payloadUsedSize);
        }
    }
    if (result.size() != pictures) throw std::runtime_error("Incomplete VVenC output");
}
} // namespace

void SampleAspect::validate() const
{
    if (!width || !height || width > 65535 || height > 65535)
        throw std::invalid_argument("Invalid sample aspect ratio");
}

std::size_t Video::input_bytes() const
{
    sar.validate();
    if (width < 64 || height < 64 || width > 960 || height > 576 || (width | height) & 1 ||
        std::find(picture_counts.begin(), picture_counts.end(), pictures) == picture_counts.end() ||
        qp < 0 || qp > 63 || threads < 1 || threads > 64)
        throw std::invalid_argument("Invalid DRTV input dimensions, cadence, QP or thread count");
    return width * height * 3 / 2 * pictures;
}

Encoder::Encoder(Profile profile, Video input)
    : profile_(profile), input_(input), pictures_(input.pictures), qp_(input.qp)
{
    profile_.validate();
    input_.input_bytes();
    if (profile.format == Format::hevc) {
        if (!hevc_available()) throw std::invalid_argument("libx265 unavailable");
        if (qp_ > 51) throw std::invalid_argument("HEVC QP must be 0 to 51");
    }
    if (profile.format != Format::legacy_vvc) return;
    if (profile_.budget() < picture_counts.front())
        throw std::invalid_argument("Insufficient slots at 8 fps");
    // Each AU consumes at least one packet, even at maximum QP.
    pictures_ = *std::prev(std::upper_bound(picture_counts.begin(), picture_counts.end(),
                                           std::min(pictures_, profile_.budget())));
}

Result Encoder::encode(const std::uint8_t* samples, std::size_t bytes)
{
    if (!samples || bytes != input_.input_bytes())
        throw std::invalid_argument("Expected exactly two seconds of YUV420p");
    using Clock = std::chrono::steady_clock;
    const auto start = Clock::now();
    Result out{{}, 0, pictures_, qp_, 0.0};
    const bool compact = profile_.format != Format::legacy_vvc;
#ifdef DRTV_HEVC
    if (profile_.format == Format::hevc)
        compress_hevc(input_, samples, out);
    else
#endif
        compress(input_, samples, profile_, out);
    const auto budget = profile_.budget();
    unsigned requested = out.slots;
    bool overflow = out.units.empty();
    if (profile_.format == Format::hevc) {
        std::size_t length = 2 * out.pictures;
        for (const auto& unit : out.units) length += unit.size();
        requested = profile_.cost(length);
        // No B pictures or cross-interval references. Removing a suffix
        // preserves the IDR and all references of the retained pictures.
        // Keep all directory positions so the presentation step is unchanged.
        unsigned keep = out.pictures;
        while (keep && (length > 65535 || profile_.cost(length) > budget)) {
            auto& tail = out.units[--keep];
            length -= tail.size();
            tail.clear();
        }
        overflow = keep != out.pictures;
        if (!keep) out.units.clear();
        out.slots = keep ? profile_.cost(length) : requested;
    }
    out.seconds = std::chrono::duration<double>(Clock::now() - start).count();

    // Only the next sequence is adjusted. Never retry a live interval.
    const auto rate = std::find(picture_counts.begin(), picture_counts.end(), pictures_);
    if (overflow || out.seconds > 1.8 || out.slots * 100 > budget * 92) {
        spare_ = 0;
        const int change = overflow ? (requested * 4 > budget * 5 ? 5 : 3) : 1;
        if ((out.seconds > 1.8 || (overflow && qp_ >= 46)) && rate != picture_counts.begin())
            pictures_ = *std::prev(rate);
        qp_ = std::min(profile_.format == Format::hevc ? 51 : 63, qp_ + change);
    } else if (out.slots * 100 < budget * 78 && out.seconds < 1.5) {
        if (++spare_ >= 3) {
            if (pictures_ < input_.pictures && (compact || *std::next(rate) <= budget))
                pictures_ = *std::next(rate);
            else qp_ = std::max(0, qp_ - 1);
            spare_ = 0;
        }
    } else {
        spare_ = 0;
    }
    return out;
}
} // namespace drtv
