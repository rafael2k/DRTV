// SPDX-License-Identifier: GPL-2.0-or-later
#include <drtv/diveemo.hpp>
extern "C" {
#include <libavcodec/avcodec.h>
#include <libavutil/opt.h>
}
#include <algorithm>
#include <stdexcept>
#include <iterator>

namespace drtv::diveemo {
namespace {
constexpr unsigned samples_per_au = 1024;
void require(bool ok, const char* message)
{
    if (!ok) throw std::runtime_error(message);
}

struct Codec {
    const AVCodec* codec;
    AVCodecContext* ctx;
    AVFrame* frame;
    AVPacket* packet;
    explicit Codec(const char* name)
        : codec(avcodec_find_encoder_by_name(name)),ctx(avcodec_alloc_context3(codec)),
          frame(av_frame_alloc()),packet(av_packet_alloc())
    {
        if (!codec || !ctx || !frame || !packet) {
            clear();
            throw std::runtime_error("Diveemo requires libx264 and AAC in libavcodec");
        }
        ctx->log_level_offset = AV_LOG_INFO - AV_LOG_ERROR;
        ctx->thread_count = 1;
    }
    Codec(const Codec&) = delete;
    Codec& operator=(const Codec&) = delete;
    void clear()
    {
        avcodec_free_context(&ctx);
        av_frame_free(&frame);
        av_packet_free(&packet);
    }
    ~Codec() { clear(); }
    void open()
    {
        require(avcodec_open2(ctx,codec,nullptr) >= 0 && av_frame_get_buffer(frame,32) >= 0,
                "Cannot open Diveemo codec");
    }

    template<class Receive> void submit(AVFrame* input, Receive receive)
    {
        require(avcodec_send_frame(ctx,input) >= 0,"Diveemo encoder rejected input");
        for (;;) {
            int rc = avcodec_receive_packet(ctx,packet);
            if (rc == AVERROR(EAGAIN) || rc == AVERROR_EOF) break;
            require(rc == 0 && packet->size > 0,"Diveemo encoding failed");
            receive(*packet);
            av_packet_unref(packet);
        }
    }
};

std::vector<Unit> avc(const Bytes& data, std::uint64_t t, int qp)
{
    Codec c("libx264");
    auto* a = c.ctx;
    AVFrame* f = c.frame;
    a->width = f->width = width;
    a->height = f->height = height;
    f->format = a->pix_fmt = AV_PIX_FMT_YUV420P;
    a->sample_aspect_ratio = f->sample_aspect_ratio = {12,11};
    a->time_base = {1,fps};
    a->framerate = {fps,1};
    a->gop_size = pictures;
    a->max_b_frames = 0;
    a->refs = 3;
    require(av_opt_set(a->priv_data,"profile","baseline",0) >= 0 &&
            av_opt_set(a->priv_data,"tune","zerolatency",0) >= 0 &&
            av_opt_set_int(a->priv_data,"qp",qp,0) >= 0 &&
            av_opt_set(a->priv_data,"x264-params",
                "aud=1:repeat-headers=1:constrained-intra=1:scenecut=0:open-gop=0",0) >= 0,
            "Cannot configure Diveemo AVC");
    c.open();
    std::vector<Unit> units;
    auto receive = [&](const AVPacket& p) {
        const bool intra = p.flags & AV_PKT_FLAG_KEY;
        require(p.pts == std::int64_t(units.size()) && (intra || !units.empty()),
                "Expected closed AVC GOP in display order");
        units.push_back({Stream::video,t + units.size()*1000/fps,
                         Bytes(p.data,p.data+p.size),intra});
    };
    const auto* in = data.data();
    for (unsigned i=0; i<pictures; ++i) {
        require(av_frame_make_writable(f) >= 0,"AVC frame allocation");
        f->pts = i;
        for (int plane=0; plane<3; ++plane) {
            const unsigned w = width >> (plane != 0), h = height >> (plane != 0);
            for (unsigned row=0; row<h; ++row) {
                std::copy_n(in,w,f->data[plane]+row*f->linesize[plane]);
                in += w;
            }
        }
        c.submit(f,receive);
    }
    c.submit(nullptr,receive);
    require(units.size() == pictures,"Incomplete AVC GOP");
    return units;
}
}

bool available()
{
    return avcodec_find_encoder_by_name("libx264") && avcodec_find_encoder_by_name("aac");
}

struct Encoder::State {
    Profile profile;
    Codec audio{"aac"};
    std::uint64_t epoch = 0, fed = 0, emitted = 0;
    int qp;
    explicit State(Profile p) : profile(p),qp(p.qp)
    {
        // Leave space for the directory, AAC rate variation and an IDR.
        require(p.field_bytes <= 4096 && p.field_bytes*p.fields() >= p.audio_bps/4 + 4096 &&
                p.audio_bps >= 12000 && p.audio_bps <= 32000 && qp >= 1 && qp <= 51,
                "Invalid Diveemo allocation, bitrate or QP");
        require(available(),"Diveemo requires libx264 and AAC in libavcodec");
        auto* a = audio.ctx;
        auto* f = audio.frame;
        a->time_base = {1,rate};
        a->sample_rate = f->sample_rate = rate;
        a->bit_rate = p.audio_bps;
        av_channel_layout_default(&a->ch_layout,1);
        av_channel_layout_default(&f->ch_layout,1);
        f->format = a->sample_fmt = AV_SAMPLE_FMT_FLTP;
        f->nb_samples = samples_per_au;
        audio.open();
        require(a->frame_size == samples_per_au && a->initial_padding == samples_per_au &&
                a->extradata_size >= 2 && a->extradata[0] == 0x13 && a->extradata[1] == 0x08,
                "Expected AAC-LC mono at 24 kHz with 1024-sample priming");
    }

    std::uint64_t end() const
    {
        const auto n = (epoch+1)*2*rate;
        return (n+samples_per_au-1)/samples_per_au*samples_per_au;
    }

    std::vector<Unit> aac(const std::int16_t* src)
    {
        std::vector<Unit> units;
        // One frame of AAC lookahead plus the leading priming packet.
        while (fed < end()+2*samples_per_au) {
            auto* f = audio.frame;
            require(av_frame_make_writable(f) >= 0,"AAC frame allocation");
            f->pts = fed;
            auto* dst = reinterpret_cast<float*>(f->data[0]);
            for (unsigned i=0; i<samples_per_au; ++i) dst[i] = *src++ / 32768.f;
            audio.submit(f,[&](const AVPacket& p) {
                if (p.pts == -int(samples_per_au)) return; // Discard encoder priming once.
                require(p.pts == std::int64_t(emitted) && p.size <= 8184, "Unexpected AAC packet");
                units.push_back({Stream::audio,(emitted*1000 + rate/2)/rate,Bytes(p.data,p.data+p.size)});
                emitted += samples_per_au;
            });
            fed += samples_per_au;
        }
        require(emitted == end(),"AAC encoder delay changed");
        return units;
    }
};

Encoder::Encoder(Profile profile) : state_(std::make_unique<State>(profile)) {}
Encoder::~Encoder() = default;
unsigned Encoder::samples() const
{
    return unsigned(state_->end()+2*samples_per_au-state_->fed);
}

Block Encoder::encode(const Bytes& yuv, const std::vector<std::int16_t>& pcm)
{
    auto& s = *state_;
    if (yuv.size() != picture_bytes*pictures || pcm.size() != samples())
        throw std::invalid_argument("Expected one Diveemo interval with the requested PCM count");
    const auto& p = s.profile;
    auto audio = s.aac(pcm.data());
    int qp = s.qp;
    const unsigned budget = (p.field_bytes-2)*p.fields();
    for (;;) {
        auto video = avc(yuv,s.epoch*2000,qp);
        std::size_t cost = 0;
        for (auto& u : audio) cost += 9+u.data.size();
        for (auto& u : video) cost += 9+u.data.size();
        if (cost > budget && qp < 51) {
            qp = std::min(51,qp+(cost > 2*budget ? 6 : 2));
            continue;
        }
        // Account for unusable bytes at field boundaries with the actual
        // packetizer. At maximum QP only discard a dependent video suffix.
        for (;;) {
            std::vector<Unit> ordered;
            std::merge(video.begin(),video.end(),audio.begin(),audio.end(),
                       std::back_inserter(ordered),[](auto& a,auto& b){return a.ms < b.ms;});
            auto fields = pack(ordered,p.field_bytes);
            if (fields.size() <= p.fields()) {
                fields.resize(p.fields(),idle(p.field_bytes));
                s.qp = std::max(1,qp-(cost < budget*4/5 ? 2 : (cost < budget*9/10 ? 1 : 0)));
                ++s.epoch;
                return {std::move(fields),unsigned(video.size()),unsigned(audio.size()),qp};
            }
            if (qp < 51) { ++qp; break; }
            require(!video.empty(),"AAC exceeds Diveemo allocation");
            video.pop_back();
        }
    }
}
} // namespace drtv::diveemo
