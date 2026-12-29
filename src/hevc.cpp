// SPDX-License-Identifier: GPL-2.0-or-later
#include <drtv/drtv.hpp>
extern "C" {
#include <libavcodec/avcodec.h>
#include <libavutil/opt.h>
}
#include <algorithm>
#include <memory>
#include <stdexcept>
#include <string>

namespace drtv {
bool hevc_available()
{
    const auto* codec = avcodec_find_encoder_by_name("libx265");
    if (!codec) return false;
    const AVPixelFormat* formats = nullptr;
#if LIBAVCODEC_VERSION_INT >= AV_VERSION_INT(61, 13, 100)
    const void* values = nullptr;
    if (avcodec_get_supported_config(nullptr, codec, AV_CODEC_CONFIG_PIX_FORMAT,
                                     0, &values, nullptr) < 0) return false;
    formats = static_cast<const AVPixelFormat*>(values);
#else
    formats = codec->pix_fmts;
#endif
    if (!formats) return false;
    for (; *formats != AV_PIX_FMT_NONE; ++formats)
        if (*formats == AV_PIX_FMT_YUV420P) return true;
    return false;
}

void compress_hevc(Video v, const std::uint8_t* source, Result& output)
{
    auto freeContext = [](AVCodecContext* p) { avcodec_free_context(&p); };
    auto freeFrame = [](AVFrame* p) { av_frame_free(&p); };
    auto freePacket = [](AVPacket* p) { av_packet_free(&p); };
    const auto* codec = avcodec_find_encoder_by_name("libx265");
    std::unique_ptr<AVCodecContext, decltype(freeContext)> ctx(avcodec_alloc_context3(codec), freeContext);
    std::unique_ptr<AVFrame, decltype(freeFrame)> frame(av_frame_alloc(), freeFrame);
    std::unique_ptr<AVPacket, decltype(freePacket)> pkt(av_packet_alloc(), freePacket);
    if (!ctx || !frame || !pkt) throw std::bad_alloc();

    const unsigned n = output.pictures;
    ctx->width = frame->width = v.width;
    ctx->height = frame->height = v.height;
    ctx->pix_fmt = AV_PIX_FMT_YUV420P;
    frame->format = ctx->pix_fmt;
    frame->sample_aspect_ratio = ctx->sample_aspect_ratio = {int(v.sar.width), int(v.sar.height)};
    ctx->time_base = {2, int(n)};
    ctx->framerate = {int(n), 2};
    ctx->gop_size = n;
    ctx->max_b_frames = 0;
    // Each encoder instance owns one independent interval. No SEI encoder
    // identification, filler, open GOPs or picture reordering on the bearer.
    const std::string params = "log-level=error:info=0:repeat-headers=1:open-gop=0:"
                               "scenecut=0:frame-threads=1:pools=" + std::to_string(v.threads);
    if (av_opt_set(ctx->priv_data, "preset", v.height >= 480 ? "veryfast" : "medium", 0) < 0 ||
        av_opt_set(ctx->priv_data, "tune", "zerolatency", 0) < 0 ||
        av_opt_set(ctx->priv_data, "x265-params", params.c_str(), 0) < 0 ||
        av_opt_set_int(ctx->priv_data, "qp", output.qp, 0) < 0 ||
        avcodec_open2(ctx.get(), codec, nullptr) < 0 || av_frame_get_buffer(frame.get(), 32) < 0)
        throw std::runtime_error("Cannot initialize 8-bit x265");

    for (unsigned i = 0; i <= n; ++i) {
        if (i < n) {
            if (av_frame_make_writable(frame.get()) < 0) throw std::bad_alloc();
            frame->pts = i;
            const auto index = (i * v.pictures + n/2) / n;
            const auto* in = source + index * v.width * v.height * 3 / 2;
            for (int plane = 0; plane < 3; ++plane) {
                const auto w = v.width >> (plane != 0), h = v.height >> (plane != 0);
                for (unsigned y = 0; y < h; ++y) {
                    std::copy_n(in, w, frame->data[plane] + y * frame->linesize[plane]);
                    in += w;
                }
            }
        }
        if (avcodec_send_frame(ctx.get(), i < n ? frame.get() : nullptr) < 0)
            throw std::runtime_error("x265 input failed");
        for (;;) {
            const int r = avcodec_receive_packet(ctx.get(), pkt.get());
            if (r == AVERROR(EAGAIN) || r == AVERROR_EOF) break;
            if (r < 0 || pkt->size <= 0 || pkt->pts != int64_t(output.units.size()) ||
                (output.units.empty() && !(pkt->flags & AV_PKT_FLAG_KEY)))
                throw std::runtime_error("Expected independent HEVC sequence in display order");
            output.units.emplace_back(pkt->data, pkt->data + pkt->size);
            av_packet_unref(pkt.get());
        }
    }
    if (output.units.size() != n) throw std::runtime_error("Incomplete HEVC sequence");
}
} // namespace drtv
