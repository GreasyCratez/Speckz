// sz_engine.h - the Speckz sound engine. Every sound is a burst of particles.
//
// Signal flow: sequencer / pads -> events -> up to 24 hits, each one of seven sources (tick, pip, thud, dust, pulsar,
// glass, crumb) with an optional micro-loop -> lane level and pan -> mix bus and send bus -> echo (ping-pong, 2 ms to
// one beat) and a small room on the send -> mix -> crush -> low cut -> freeze loop -> volume -> limiter.
//
// SPDX-License-Identifier: MIT
// Copyright (c) 2026 GreasyCratez
#pragma once

#include "sz_samples.h"

#include <cmath>
#include <cstring>

namespace sz {

constexpr float kPi = 3.14159265358979f;
constexpr int kHits = 32, kLive = 24, kChunk = 64, kEvents = 256;
enum { TICK, PIP, THUD, DUST, PULSAR, GLASS, CRUMB };

struct Step {
    uint8_t on = 0, vel = 100, chance = 100, retrig = 0, ramp = 100, pitch = 24, loop = 0, lpitch = 12;
};
struct Pattern { Step s[8][16]; };

static const int kRetrigs[7] = {1, 2, 3, 4, 6, 8, 12};
static const float kRateBeats[7] = {1.f, .5f, 1.f / 3.f, .25f, 1.f / 6.f, .125f, .0625f};
static const float kLoopMs[6] = {0.f, 4.f, 8.f, 16.f, 32.f, 64.f};

struct Tables {
    float sine[4097], hann[1025], gauss[1025];
    Tables()
    {
        for (int i = 0; i <= 4096; ++i) sine[i] = std::sin(2.f * kPi * (float)i / 4096.f);
        for (int i = 0; i <= 1024; ++i) {
            const float t = (float)i / 1024.f, g = (t - .5f) / .17f;
            hann[i] = .5f - .5f * std::cos(2.f * kPi * t);
            gauss[i] = (std::exp(-.5f * g * g) - std::exp(-.5f * 8.65f)) / (1.f - std::exp(-.5f * 8.65f));
        }
    }
};
inline const Tables& tables() { static const Tables t; return t; }
inline float sinT(float phase)                  // phase in turns
{
    phase -= (float)(int)phase;
    if (phase < 0.f) phase += 1.f;
    const float x = phase * 4096.f;
    const int i = (int)x;
    const float* s = tables().sine;
    return s[i & 4095] + (s[(i & 4095) + 1] - s[i & 4095]) * (x - (float)i);
}

inline float lerp(float a, float b, float t) { return a + (b - a) * t; }
inline float expMap(float v, float lo, float hi) { return lo * std::pow(hi / lo, mpc::clamp(v, 0.f, 1.f)); }

// what a lane's eight knobs mean, per source (also used by the display)
inline float pitchSemis(float v) { return std::floor(v * 72.f + .5f) - 36.f; }
inline float pitchHz(int src, float v)
{
    static const float base[7] = {3000.f, 660.f, 55.f, 3200.f, 45.f, 1600.f, 0.f};
    float hz = base[src] * std::pow(2.f, pitchSemis(v) / 12.f);
    return mpc::clamp(hz, src == PULSAR ? 2.f : 20.f, src == PULSAR ? 2000.f : 16000.f);
}
inline float sizeMs(int src, float v)
{
    switch (src) {
    case TICK: return expMap(v, .1f, 10.f);
    case PIP: return expMap(v, 2.f, 90.f);
    case THUD: return expMap(v, 8.f, 500.f);
    case DUST: return expMap(v, 5.f, 400.f);
    case PULSAR: return expMap(v, 20.f, 900.f);
    case GLASS: return expMap(v, 5.f, 600.f);
    default: return expMap(v, 1.f, 100.f);
    }
}
inline float tickQ(float tone) { return expMap(tone, .5f, 20.f); }
inline float thudDrop(float tone) { return tone * 48.f; }
inline float thudDropMs(float shape) { return expMap(shape, 1.f, 30.f) ; }
inline float dustDensity(float tone) { return expMap(tone, 20.f, 800.f); }
inline float dustGrainMs(float shape) { return expMap(shape, 1.f, 20.f); }
inline float formantHz(float tone) { return expMap(tone, 80.f, 10000.f); }

struct LaneSound {
    int src = TICK, crumb = 0;
    float pitch = .5f, size = .5f, tone = .5f, shape = .5f, extra = 0, scatter = 0, level = .75f, pan = .5f, send = 0, rev = 0;
    bool snap = false;
};

struct Grain { bool on = false; float pos = 0, len = 1, at = 0, step = 1, gain = 1; };

struct Hit {
    bool on = false, held = false, released = false;
    int lane = 0, src = 0, note = -1;
    uint32_t born = 0, rng = 1;
    int age = 0, len = 0, end = 0;          // samples: age, source length, hard end
    float fade = 1.f, fadeStep = 0.f;
    float gain = 1.f, gl = .7f, gr = .7f, send = 0.f;
    // source state
    float hz = 440, ph = 0, ph2 = 0, env = 1, envMul = 1, drop = 0, dropMul = 1, tone = .5f, shape = .5f, drive = 0;
    float ic1 = 0, ic2 = 0, a1 = 0, a2 = 0, a3 = 0, k = 1;         // SVF
    float y1[3] = {}, y2[3] = {}, c1[3] = {}, c2[3] = {}, amp[3] = {};   // resonators
    float formant = 900, glide = 1, mask = 0, winLen = 1, tau = 1e9f, muted = 0;
    float next = 0;                          // samples to the next dust / crumb grain
    int left = 0;                            // crumb grains still to start
    const Sample* sample = nullptr;
    float position = 0, jitter = 0, rate = 1, rev = 0, glen = 1;
    Grain g[4];
    // micro-loop
    int loopLen = 0, loopEnd = 0;
    float loopPos = 0, loopRatio = 1, loopMul = 1;
    float* mem = nullptr;
};

struct Event {
    bool on = false;
    int64_t at = 0;
    int lane = 0, note = -1;
    float vel = 1.f, semis = 0.f, stepBeats = 0.f;
    int loop = 0;
    float loopSemis = 0.f;
    bool held = false;
    int mark = 0;                            // step in the bar + 1 for the light
};

class Engine {
public:
    explicit Engine(Files& files) : files_(files) {}

    void init(double sr)
    {
        sr_ = (float)mpc::clamp(sr, 22050.0, 192000.0);
        loopMax_ = (int)(sr_ * .27f) + 8;
        mem_.assign((size_t)loopMax_ * kHits, 0.f);
        for (int i = 0; i < kHits; ++i) { hit_[i] = Hit(); hit_[i].mem = mem_.data() + (size_t)i * loopMax_; }
        dlyLen_ = (int)(sr_ * 2.1f);
        dly_.assign((size_t)dlyLen_ * 2, 0.f);
        frzLen_ = (int)(sr_ * 2.0f);
        frz_.assign((size_t)frzLen_ * 2, 0.f);
        static const float ms[4] = {17.3f, 23.9f, 31.1f, 41.7f};
        for (int i = 0; i < 4; ++i) { room_[i].assign((size_t)(ms[i] * .001f * sr_) + 4, 0.f); ri_[i] = 0; }
        tables();
        clearTails();
        now_ = 0;
        for (auto& e : ev_) e.on = false;
    }

    // ---- what the plugin sets before each block
    LaneSound lane[8];
    float shrink = 1.f, chaos = 0.f;
    float dTimeSec = .25f, dFb = .3f, dMix = .5f, rMix = .3f, rSize = .35f, crush = 0.f, lowcut = 0.f, volume = 1.f, trim = 1.f;
    float freeze = 0.f;          // 0..1
    float freezeSec = .125f;
    float muteTarget = 1.f;      // Mute All pad
    bool reverseAll = false;

    bool anyHit() const { for (const Hit& h : hit_) if (h.on) return true; return false; }
    bool uses(const Sample* s) const { for (const Hit& h : hit_) if (h.on && h.sample == s) return true; return false; }
    void dropSample(const Sample* s) { for (Hit& h : hit_) if (h.on && h.sample == s) kill(h, .004f); }
    int64_t now() const { return now_; }
    float frozen() const { return frzAmt_; }

    void schedule(const Event& e)
    {
        for (auto& x : ev_) if (!x.on) { x = e; x.on = true; return; }
    }
    void release(int note)
    {
        for (auto& x : ev_) if (x.on && x.note == note && x.held) x.held = false;
        for (Hit& h : hit_) if (h.on && h.held && h.note == note) { h.held = false; h.released = true; h.end = h.age + (int)(.03f * sr_); }
    }
    // everything ends: hits, waiting events, tails and the freeze loop
    void allOff()
    {
        for (auto& x : ev_) x.on = false;
        for (Hit& h : hit_) if (h.on) kill(h, .006f);
        killing_ = true;
    }

    // add `n` samples (n <= kChunk) into L, R
    void render(float* L, float* R, int n)
    {
        int done = 0;
        while (done < n) {
            int64_t soon = now_ + (n - done);
            Event* due = nullptr;
            for (auto& x : ev_) if (x.on && x.at < soon) { soon = x.at; due = &x; }
            const int upto = due ? (int)std::max<int64_t>(0, soon - now_) : n - done;
            if (upto > 0) { segment(L + done, R + done, upto); done += upto; now_ += upto; }
            if (due) { spawn(*due); due->on = false; }
        }
    }

    // lanes that fired since the last call: the step mark, else 0
    int takeMark(int l) { const int m = fired_[l]; fired_[l] = 0; return m; }

private:
    float rnd(uint32_t& s) const { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return (float)(s >> 8) * (1.f / 16777216.f); }
    float noise(uint32_t& s) const { return rnd(s) * 2.f - 1.f; }

    void kill(Hit& h, float seconds) { if (h.fadeStep <= 0.f) h.fadeStep = 1.f / (seconds * sr_); }

    Hit* freeHit()
    {
        int live = 0;
        Hit* oldest = nullptr;
        for (Hit& h : hit_)
            if (h.on && h.fadeStep <= 0.f) {
                ++live;
                if (!oldest || h.born < oldest->born) oldest = &h;
            }
        if (live >= kLive && oldest) kill(*oldest, .003f);
        for (Hit& h : hit_) if (!h.on) return &h;
        return nullptr;
    }

    void svf(Hit& h, float hz, float q)
    {
        const float g = std::tan(kPi * mpc::clamp(hz, 20.f, sr_ * .45f) / sr_);
        h.k = 1.f / q;
        h.a1 = 1.f / (1.f + g * (g + h.k));
        h.a2 = g * h.a1;
        h.a3 = g * h.a2;
    }
    float bandpass(Hit& h, float in)
    {
        const float v3 = in - h.ic2, v1 = h.a1 * h.ic1 + h.a2 * v3, v2 = h.ic2 + h.a2 * h.ic1 + h.a3 * v3;
        h.ic1 = 2.f * v1 - h.ic1;
        h.ic2 = 2.f * v2 - h.ic2;
        return v1 * h.k;
    }

    void spawn(const Event& e)
    {
        Hit* hp = freeHit();
        if (!hp) return;
        Hit& h = *hp;
        float* mem = h.mem;
        h = Hit();
        h.mem = mem;
        const LaneSound& s = lane[e.lane];
        h.on = true;
        h.lane = e.lane;
        h.src = mpc::clamp(s.src, 0, (int)CRUMB);
        h.born = ++births_;
        h.rng = 0x9e3779b9u * (births_ + 7u) | 1u;
        h.note = e.note;
        h.held = e.held && h.src == PULSAR;
        for (int i = 0; i < 4; ++i) rnd(h.rng);
        const float sc = mpc::clamp(s.scatter + chaos * .7f, 0.f, 1.f);
        const float dPitch = noise(h.rng) * sc * sc * 14.f;
        const float dPan = noise(h.rng) * sc * .9f;
        const float dSize = std::pow(2.f, noise(h.rng) * sc);
        const float semis = e.semis + dPitch;
        const float bend = std::pow(2.f, semis / 12.f);
        const float ms = sizeMs(h.src, s.size) * shrink * dSize;
        const float vel = mpc::clamp(e.vel, 0.f, 1.3f);
        const float lv = s.level * s.level;
        h.gain = vel * std::sqrt(vel) * lv * 1.2f;
        const float pan = mpc::clamp(s.pan + dPan * .5f, 0.f, 1.f);
        h.gl = sinT((1.f - pan) * .25f);
        h.gr = sinT(pan * .25f);
        h.send = s.send;
        h.tone = s.tone;
        h.shape = s.shape;
        h.drive = h.src == PULSAR || h.src == CRUMB ? 0.f : s.extra;
        h.hz = h.src == CRUMB ? 1.f : mpc::clamp(pitchHz(h.src, s.pitch) * bend, h.src == PULSAR ? 2.f : 20.f, sr_ * .45f);
        h.len = std::max(2, (int)(ms * .001f * sr_));
        switch (h.src) {
        case TICK: {
            const float q = tickQ(s.tone);
            svf(h, h.hz, q);
            h.len = std::max(1, (int)(ms * .001f * sr_));
            h.end = h.len + (int)(mpc::clamp(q / h.hz * 2.4f, .002f, .25f) * sr_);
            break;
        }
        case PIP:
            h.end = h.len;
            break;
        case THUD: {
            const float tau = thudDropMs(s.shape) * .001f * sr_ / 3.f;
            h.drop = std::pow(2.f, thudDrop(s.tone) / 12.f) - 1.f;
            h.dropMul = std::exp(-1.f / tau);
            h.envMul = std::exp(-6.2f / (float)h.len);
            h.end = h.len;
            break;
        }
        case DUST:
            svf(h, h.hz, 1.4f);
            h.glen = std::max(8.f, dustGrainMs(s.shape) * shrink * .001f * sr_);
            h.end = h.len + (int)h.glen + (int)(.01f * sr_);
            h.next = 0.f;
            break;
        case PULSAR:
            h.formant = mpc::clamp(formantHz(s.tone) * std::pow(2.f, dPitch / 12.f), 80.f, sr_ * .4f);
            h.glide = std::pow(2.f, (s.shape - .5f) * 6.f / (float)h.len);      // up to three octaves over the train
            h.mask = s.extra * .85f;
            h.tau = 1e9f;
            h.ph = 1.f;
            h.end = h.held ? 0x7fffffff : h.len;
            break;
        case GLASS: {
            static const float ratio[3] = {1.f, 2.32f, 4.25f};
            const float spread = .6f + s.shape * .8f;
            const float ring = mpc::clamp(ms * .001f, .004f, 2.4f);
            for (int i = 0; i < 3; ++i) {
                const float f = mpc::clamp(h.hz * (i ? std::pow(ratio[i], spread) : 1.f), 30.f, sr_ * .42f);
                const float r = std::pow(.001f, 1.f / (ring * sr_ * (1.f - .22f * (float)i)));
                const float w = 2.f * kPi * f / sr_;
                h.c1[i] = 2.f * r * std::cos(w);
                h.c2[i] = -r * r;
                h.amp[i] = std::sin(w) * (i == 0 ? 1.f : i == 1 ? .6f : .38f);
            }
            h.len = std::max(2, (int)(expMap(s.tone, .1f, 4.f) * .001f * sr_));     // the click that strikes it
            h.end = (int)(ring * sr_) + h.len;
            for (float& a : h.amp) a /= std::sqrt(1.f + (float)h.len * .12f);
            break;
        }
        default: {
            const Sample* u = s.crumb >= kCrumbs ? files_.user(e.lane) : nullptr;
            h.sample = u && u->x.size() > 64 ? u : files_.builtIn(s.crumb >= kCrumbs ? e.lane : s.crumb);
            h.left = 1 + (int)(s.extra * 7.f + .5f);
            h.glen = std::max(32.f, ms * .001f * sr_);
            h.position = s.snap ? h.sample->onset[mpc::clamp((int)(s.tone * 15.f + .5f), 0, 15)] : s.tone;
            h.jitter = mpc::clamp(s.shape + chaos * .3f, 0.f, 1.f);
            if (s.shape == .5f && chaos <= 0.f) h.jitter = .5f;
            h.rate = std::pow(2.f, (pitchSemis(s.pitch) + semis) / 12.f) * h.sample->rate / sr_;
            h.rev = reverseAll ? 1.f : s.rev;
            h.end = (int)(h.glen * (.5f * (float)h.left + .5f)) + 4;
            h.next = 0.f;
            break;
        }
        }
        if (e.loop > 0) {
            h.loopLen = mpc::clamp((int)std::lround(kLoopMs[e.loop] * shrink * .001f * sr_), (int)(.001f * sr_), loopMax_ - 4);
            h.loopEnd = std::max(h.loopLen * 2, (int)(e.stepBeats));
            h.loopMul = std::pow(2.f, e.loopSemis / 12.f);
            h.loopRatio = h.loopMul;
            h.end = h.loopEnd;
            h.held = false;
        }
        if (e.mark) fired_[e.lane] = e.mark;
    }

    // one sample of the source
    float source(Hit& h)
    {
        const float* hann = tables().hann;
        float v = 0.f;
        const int t = h.age;
        switch (h.src) {
        case TICK: {
            float exc = 0.f;
            if (t < h.len) {
                const float e = 1.f - (float)t / (float)h.len;
                exc = noise(h.rng) * e * h.shape * 1.3f;
            }
            if (t < 3) exc += (t == 1 ? 3.2f : 1.6f) * (1.f - h.shape * .7f);
            v = bandpass(h, exc) * (1.5f + h.tone * 2.2f) * std::min(3.f, std::sqrt(3000.f / std::max(500.f, h.hz)) + .3f);
            break;
        }
        case PIP: {
            const float x = (float)t / (float)h.len;
            if (x >= 1.f) break;
            const int i = (int)(x * 1024.f);
            const float edge = std::min(1.f, std::min(x, 1.f - x) * 16.f);
            const float win = lerp(edge * edge * (3.f - 2.f * edge), tables().gauss[i], h.shape);
            h.ph += h.hz / sr_;
            if (h.ph >= 1.f) h.ph -= 1.f;
            const float fold = h.tone > .02f && h.hz < 5000.f ? h.tone * .22f * (1.f - h.hz / 5000.f) : 0.f;
            v = sinT(h.ph + fold * sinT(h.ph * 2.f)) * win * .8f;
            break;
        }
        case THUD: {
            h.ph += h.hz * (1.f + h.drop) / sr_;
            h.drop *= h.dropMul;
            h.ph -= (float)(int)h.ph;
            const float a = std::min(1.f, (float)t / (.0012f * sr_));
            const float z = std::min(1.f, (float)(h.len - t) / (.006f * sr_));
            v = sinT(h.ph) * h.env * a * std::max(0.f, z);
            h.env *= h.envMul;
            break;
        }
        case DUST: {
            h.next -= 1.f;
            if (h.next <= 0.f && t < h.len) {
                for (Grain& g : h.g)
                    if (!g.on) { g.on = true; g.pos = 0.f; g.len = h.glen * (.5f + rnd(h.rng)); g.gain = .35f + .65f * rnd(h.rng); break; }
                h.next += sr_ / dustDensity(h.tone) * (.3f + 1.4f * rnd(h.rng));
                if (h.next < 1.f) h.next = 1.f;
            }
            float w = 0.f;
            for (Grain& g : h.g) {
                if (!g.on) continue;
                w += hann[(int)(g.pos / g.len * 1024.f)] * g.gain;
                g.pos += 1.f;
                if (g.pos >= g.len) g.on = false;
            }
            const float cloud = t < h.len ? 1.f - .75f * (float)t / (float)h.len : .25f;
            v = bandpass(h, noise(h.rng) * std::min(w, 1.5f)) * cloud * 1.5f;
            break;
        }
        case PULSAR: {
            float rate = h.hz;
            h.hz = mpc::clamp(h.hz * h.glide, 2.f, 2000.f);
            if (h.held) h.glide = h.glide > 1.f ? (h.hz < 1999.f ? h.glide : 1.f) : h.glide;
            h.ph += rate / sr_;
            if (h.ph >= 1.f) {
                h.ph -= (float)(int)h.ph;
                h.tau = h.ph * sr_ / rate;
                h.muted = rnd(h.rng) < h.mask ? 1.f : 0.f;
                h.winLen = std::min(sr_ / h.formant * 1.0f, sr_ / rate);
            }
            if (h.tau < h.winLen && h.muted < .5f)
                v = sinT(h.tau / h.winLen * std::max(1.f, std::floor(h.winLen * h.formant / sr_ + .5f))) * hann[(int)(h.tau / h.winLen * 1024.f)];
            h.tau += 1.f;
            const float a = std::min(1.f, (float)t / (.002f * sr_));
            const float z = h.held ? 1.f : std::max(0.f, std::min(1.f, (float)(h.end - t) / (.012f * sr_)));
            v *= a * z * .85f;
            break;
        }
        case GLASS: {
            const float exc = t < h.len ? noise(h.rng) * (1.f - (float)t / (float)h.len) + (t == 0 ? 1.5f : 0.f) : 0.f;
            for (int i = 0; i < 3; ++i) {
                const float y = exc * h.amp[i] + h.c1[i] * h.y1[i] + h.c2[i] * h.y2[i];
                h.y2[i] = h.y1[i];
                h.y1[i] = y;
                v += y;
            }
            v *= .55f;
            break;
        }
        default: {
            h.next -= 1.f;
            const int n = (int)h.sample->x.size();
            if (h.next <= 0.f && h.left > 0) {
                for (Grain& g : h.g)
                    if (!g.on) {
                        g.on = true;
                        g.pos = 0.f;
                        g.len = h.glen;
                        const float where = h.position + noise(h.rng) * h.jitter * h.jitter * .5f;
                        const bool back = rnd(h.rng) < h.rev;
                        const float span = g.len * h.rate;
                        float at = mpc::clamp(where, 0.f, 1.f) * std::max(1.f, (float)n - span - 2.f);
                        g.step = back ? -h.rate : h.rate;
                        g.at = back ? std::min((float)n - 2.f, at + span) : at;
                        break;
                    }
                --h.left;
                h.next += h.glen * .5f;
            }
            const float* x = h.sample->x.data();
            for (Grain& g : h.g) {
                if (!g.on) continue;
                const int i = (int)g.at;
                if (i >= 0 && i < n - 1) v += lerp(x[i], x[i + 1], g.at - (float)i) * hann[(int)(g.pos / g.len * 1024.f)];
                g.at += g.step;
                g.pos += 1.f;
                if (g.pos >= g.len) g.on = false;
            }
            v *= 1.1f;
            break;
        }
        }
        if (h.drive > 0.f) {
            const float d = 1.f + h.drive * 8.f;
            const float x = mpc::clamp(v * d, -3.f, 3.f);
            v = x * (27.f + x * x) / (27.f + 9.f * x * x) * (1.f / (1.f + h.drive * 1.4f));
        }
        return v;
    }

    float hitSample(Hit& h)
    {
        const int t = h.age;
        float v;
        if (h.loopLen == 0) v = source(h);
        else if (t < h.loopLen) {
            v = source(h);
            h.mem[t] = v;
            const int edge = std::min(t, h.loopLen - 1 - t);
            const int f = std::min(h.loopLen / 4, (int)(.0007f * sr_));
            if (t > h.loopLen / 2 && edge < f) v *= (float)edge / (float)f;
        } else {
            const int i = (int)h.loopPos;
            v = lerp(h.mem[i], h.mem[std::min(i + 1, h.loopLen - 1)], h.loopPos - (float)i);
            const float left = std::max(0.f, (float)h.loopLen - 1.f - h.loopPos);
            const float f = std::min((float)h.loopLen * .25f, .0007f * sr_);
            v *= std::min(1.f, std::min(h.loopPos, left) / f);
            h.loopPos += h.loopRatio;
            if (h.loopPos >= (float)h.loopLen - .5f) {     // one repeat is exactly loopLen samples
                h.loopPos = 0.f;
                h.loopRatio = mpc::clamp(h.loopRatio * h.loopMul, .125f, 8.f);
            }
        }
        const int tail = h.end - t;
        if (tail < 96) v *= std::max(0.f, (float)tail / 96.f);
        return v;
    }

    void segment(float* L, float* R, int n)
    {
        while (n > 0) {
            const int m = std::min(n, kChunk);
            float l[kChunk] = {}, r[kChunk] = {}, sl[kChunk] = {}, sr[kChunk] = {};
            for (Hit& h : hit_) {
                if (!h.on) continue;
                const float gl = h.gl * h.gain, gr = h.gr * h.gain;
                for (int i = 0; i < m; ++i) {
                    if (h.age >= h.end || h.fade <= 0.f) { h.on = false; break; }
                    const float v = hitSample(h) * h.fade;
                    h.fade -= h.fadeStep;
                    ++h.age;
                    l[i] += v * gl;
                    r[i] += v * gr;
                    sl[i] += v * gl * h.send;
                    sr[i] += v * gr * h.send;
                }
            }
            master(l, r, sl, sr, L, R, m);
            L += m;
            R += m;
            n -= m;
        }
    }

    void clearTails()
    {
        std::fill(dly_.begin(), dly_.end(), 0.f);
        std::fill(frz_.begin(), frz_.end(), 0.f);
        for (auto& r : room_) std::fill(r.begin(), r.end(), 0.f);
        for (float& d : damp_) d = 0.f;
        dw_ = fw_ = 0;
        fr_ = 0;
        frzAmt_ = 0.f;
        frzOn_ = false;
        frzFill_ = 0;
        frzHeard_ = 0.f;
        hpL_ = hpR_ = xL_ = xR_ = holdL_ = holdR_ = 0.f;
        holdN_ = 0.f;
    }

    void master(const float* l, const float* r, const float* sl, const float* sr, float* L, float* R, int n)
    {
        const float slew = 1.f - std::exp(-1.f / (.012f * sr_));
        const float dWant = mpc::clamp(dTimeSec * sr_, .001f * sr_, (float)dlyLen_ - 4.f);
        if (dNow_ <= 0.f) dNow_ = dWant;
        const float fbRoom = .45f + rSize * .45f;
        const float hpA = std::exp(-2.f * kPi * (lowcut <= 0.f ? 8.f : expMap(lowcut, 30.f, 900.f)) / sr_);
        for (int i = 0; i < n; ++i) {
            // ping-pong echo
            dNow_ += mpc::clamp((dWant - dNow_) * .0015f, -.6f, .6f);
            float rp = (float)dw_ - dNow_;
            if (rp < 0.f) rp += (float)dlyLen_;
            const float fr = rp - std::floor(rp);
            int a = (int)rp;
            if (a >= dlyLen_) a -= dlyLen_;                 // a float sum can round up to the very end of the line
            const int b = a + 1 >= dlyLen_ ? 0 : a + 1;
            const float eL = lerp(dly_[(size_t)a * 2], dly_[(size_t)b * 2], fr), eR = lerp(dly_[(size_t)a * 2 + 1], dly_[(size_t)b * 2 + 1], fr);
            fbNow_ += (dFb * .82f - fbNow_) * slew;
            dly_[(size_t)dw_ * 2] = (sl[i] + sr[i]) * .7f + eR * fbNow_;
            dly_[(size_t)dw_ * 2 + 1] = eL * fbNow_;
            if (++dw_ >= dlyLen_) dw_ = 0;
            // room: four combs, damped, mixed by a Hadamard
            float o[4];
            for (int k = 0; k < 4; ++k) { o[k] = room_[k][(size_t)ri_[k]]; damp_[k] += (o[k] - damp_[k]) * .45f; }
            const float in = (sl[i] + sr[i]) * .35f;
            const float h0 = damp_[0] + damp_[1], h1 = damp_[0] - damp_[1], h2 = damp_[2] + damp_[3], h3 = damp_[2] - damp_[3];
            const float fb = fbRoom * .5f;
            room_[0][(size_t)ri_[0]] = in + (h0 + h2) * fb;
            room_[1][(size_t)ri_[1]] = in + (h1 + h3) * fb;
            room_[2][(size_t)ri_[2]] = in + (h0 - h2) * fb;
            room_[3][(size_t)ri_[3]] = in + (h1 - h3) * fb;
            for (int k = 0; k < 4; ++k) if (++ri_[k] >= (int)room_[k].size()) ri_[k] = 0;
            dMixNow_ += (dMix - dMixNow_) * slew;
            rMixNow_ += (rMix - rMixNow_) * slew;
            float x = l[i] + eL * dMixNow_ * 1.3f + (o[0] + o[2]) * rMixNow_;
            float y = r[i] + eR * dMixNow_ * 1.3f + (o[1] + o[3]) * rMixNow_;
            // crush: rate and bits, faded in
            crushNow_ += (crush - crushNow_) * slew;
            if (crushNow_ > .001f) {
                holdN_ += 1.f;
                const float every = 1.f + crushNow_ * crushNow_ * 22.f;
                if (holdN_ >= every) {
                    holdN_ -= every;
                    const float q = 2.f + (1.f - crushNow_) * (1.f - crushNow_) * 500.f;
                    holdL_ = std::floor(x * q + .5f) / q;
                    holdR_ = std::floor(y * q + .5f) / q;
                }
                const float m = std::min(1.f, crushNow_ * 6.f);
                x = lerp(x, holdL_, m);
                y = lerp(y, holdR_, m);
            }
            // low cut (also removes DC)
            hpNow_ += (hpA - hpNow_) * slew;
            hpL_ = hpNow_ * (hpL_ + x - xL_);
            hpR_ = hpNow_ * (hpR_ + y - xR_);
            xL_ = x;
            xR_ = y;
            x = hpL_;
            y = hpR_;
            // freeze: keep writing until engaged, then loop the last slice
            const bool want = freeze > .001f;
            const int len = mpc::clamp((int)(freezeSec * sr_), 256, frzLen_ - 8);
            const int xf = std::min(len / 8, (int)(.004f * sr_));
            frzHeard_ += ((std::fabs(x) + std::fabs(y) > .004f ? 1.f : 0.f) - frzHeard_) / (float)len;
            if (want && !frzOn_ && frzFill_ >= len + xf && frzHeard_ > .06f) {   // never catch silence
                frzOn_ = true;
                fr_ = 0;
                frzL_ = len;
                frzStart_ = (fw_ - len + frzLen_) % frzLen_;
            }
            frzAmt_ += mpc::clamp((frzOn_ && want ? freeze : 0.f) - frzAmt_, -1.f / (.012f * sr_), 1.f / (.012f * sr_));
            if (frzOn_ && !want && frzAmt_ <= 0.f) frzOn_ = false;
            if (!frzOn_) {
                frz_[(size_t)fw_ * 2] = x;
                frz_[(size_t)fw_ * 2 + 1] = y;
                if (++fw_ >= frzLen_) fw_ = 0;
                if (frzFill_ < frzLen_) ++frzFill_;
            } else {
                const int xfl = std::min(frzL_ / 8, (int)(.004f * sr_));
                int p = (frzStart_ + fr_) % frzLen_;
                float fl = frz_[(size_t)p * 2], frr = frz_[(size_t)p * 2 + 1];
                if (fr_ >= frzL_ - xfl) {                                 // cross into the audio just before the slice
                    const float w = (float)(fr_ - (frzL_ - xfl)) / (float)xfl;
                    const int q = (frzStart_ - (frzL_ - fr_) + frzLen_) % frzLen_;
                    fl = lerp(fl, frz_[(size_t)q * 2], w);
                    frr = lerp(frr, frz_[(size_t)q * 2 + 1], w);
                }
                if (++fr_ >= frzL_) fr_ = 0;
                x = lerp(x, fl, frzAmt_);
                y = lerp(y, frr, frzAmt_);
            }
            // volume, mute, kill, limiter
            if (volNow_ < 0.f) volNow_ = volume * trim;               // the first block: no fade-in
            volNow_ += (volume * trim - volNow_) * slew;
            muteNow_ += mpc::clamp(muteTarget - muteNow_, -1.f / (.005f * sr_), 1.f / (.005f * sr_));
            if (killing_) {
                killGain_ -= 1.f / (.008f * sr_);
                if (killGain_ <= 0.f) { clearTails(); killing_ = false; killGain_ = 0.f; x = y = 0.f; }
            } else if (killGain_ < 1.f) killGain_ = std::min(1.f, killGain_ + 1.f / (.002f * sr_));
            const float g = volNow_ * muteNow_ * killGain_ * 2.6f;     // specks are small: make-up gain
            L[i] = limit(x * g);
            R[i] = limit(y * g);
        }
    }

    // soft knee: straight to 0.42, never past 0.64 (-3.9 dBFS), which leaves room for the peaks between samples
    static float limit(float x)
    {
        const float a = std::fabs(x);
        if (a < 1e-15f) return 0.f;                   // a dying echo is silence
        if (a <= .42f) return x;
        const float o = a - .42f, y = .42f + o / (1.f + o / .22f);
        return x < 0.f ? -y : y;
    }

    Files& files_;
    Hit hit_[kHits];
    Event ev_[kEvents];
    std::vector<float> mem_, dly_, frz_, room_[4];
    float sr_ = 44100.f, dNow_ = 0, fbNow_ = 0, dMixNow_ = 0, rMixNow_ = 0, crushNow_ = 0, hpNow_ = .999f, volNow_ = -1, muteNow_ = 1, killGain_ = 1;
    float hpL_ = 0, hpR_ = 0, xL_ = 0, xR_ = 0, holdL_ = 0, holdR_ = 0, holdN_ = 0, damp_[4] = {}, frzAmt_ = 0, frzHeard_ = 0;
    int loopMax_ = 0, dlyLen_ = 0, frzLen_ = 0, dw_ = 0, fw_ = 0, fr_ = 0, frzL_ = 0, frzStart_ = 0, frzFill_ = 0, ri_[4] = {};
    int fired_[8] = {};
    uint32_t births_ = 0;
    int64_t now_ = 0;
    bool frzOn_ = false, killing_ = false;
};

} // namespace sz
