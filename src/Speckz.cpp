// Speckz - a micro-sound rhythm machine, by GreasyCratez. An instrument: a rhythm made of dust, seen through a lens.
//
// Signal flow and the seven sources: sz_engine.h. The crumbs and your files: sz_samples.h. Parameters (permanent
// order): sz_params.h, written by tools/spec.py. Programs with their patterns: tools/programs.py (sz_programs.h).
// This file: the sequencer, pads and keys, the editor that mirrors the chosen lane, the lens lights and the state.
//
// Playing: notes 36-43 hit lanes 1-8 (and choose the lane), 44-51 held: freeze, shrink, double, half, reverse,
// stutter, fill, mute. Notes 60-84 play the chosen lane up and down (a Pulsar lane holds as long as the key).
// The pattern runs with the MPC transport, or on its own while PLAY is on. Transport stop, Play off, All Notes Off
// and All Sound Off end everything, echoes and freeze too.
//
// Realtime: nothing in process() allocates, locks or reads files. The editor's pictures (step keys, lens specks) are
// parameters the plugin writes and reports to the MPC, a few at a time.
//
// SPDX-License-Identifier: MIT
#include "mpc_plugin.h"
#include "gc_preset_report.h"
#include "sz_engine.h"
#include "sz_programs.h"

#include <cstdio>
#include <memory>

namespace {

using namespace sz;

inline int laneParam(int lane, int key) { return p_l1_src + lane * kLaneStride + key; }
inline int lenParam(int lane) { return p_l1_len + lane * 2; }
inline int rateParam(int lane) { return p_l1_rate + lane * 2; }

// a step's value as the Step Shows choice sees it
inline uint8_t* field(Step& s, int show)
{
    uint8_t* f[7] = {&s.vel, &s.chance, &s.retrig, &s.ramp, &s.pitch, &s.loop, &s.lpitch};
    return f[mpc::clamp(show, 0, 6)];
}
static const int kLo[7] = {1, 0, 0, 0, 0, 0, 0};
static const int kHi[7] = {127, 100, 6, 200, 48, 5, 24};

struct Euclid { uint8_t steps = 16, hits = 0, rot = 0; };

class Speckz : public mpc::Plugin {
public:
    Speckz() : mpc::Plugin(makeInfo()), files_(new Files()), eng_(new Engine(*files_))
    {
        for (int i = 0; i < kNumParams; ++i) {
            const Def& d = kDefs[i];
            mpc::Param p;
            if (i == p_volume) p = mpc::floatParam(d.id, d.name, -48.f, 6.f, 0.f, "dB", 1);
            else if (d.kind == 0) p = mpc::floatParam(d.id, d.name, 0.f, 1.f, d.def, "", 3);
            else if (d.kind == 2) p = mpc::choiceParam(d.id, d.name, std::vector<std::string>(d.choice, d.choice + d.choices), (int)d.def);
            else p = mpc::boolParam(d.id, d.name, d.def >= .5f);
            if (i >= p_at) p.automatable = false;
            addParam(p);
        }
        for (int k = 0; k < kNumPrograms; ++k)
            addProgram(kProgramNames[k], std::vector<float>(kPrograms[k], kPrograms[k] + kNumParams));
        for (int i = 0; i < kNumParams; ++i) set(i, kPrograms[0][i]);
        loadPattern(0);
        std::memset(pending_, 0, sizeof pending_);
    }


    void prepare(double sampleRate, int) override
    {
        eng_->init(sampleRate);
        sr_ = (float)sampleRate;
        running_ = hostWas_ = false;
        quiet_ = (int)(sr_ * 2.f);
        resync();
    }
    void reset() override {}

    void saveExtraState(std::vector<uint8_t>& out) override
    {
        const char magic[4] = {'S', 'P', 'K', '1'};
        out.insert(out.end(), magic, magic + 4);
        // A load or a preset pick that the audio thread has not taken over yet is what gets saved. The audio thread
        // lowers each flag only after its copy is done, and only reads what is staged.
        Pattern built;
        Euclid builtEu[8];
        const Pattern* pat = &pat_;
        const Euclid* eu = eu_;
        const int program = picked_.load(std::memory_order_acquire);
        if (haveStaged_.load(std::memory_order_acquire)) { pat = &staged_; eu = stagedEu_; }
        else if (program >= 0 && program < kNumPrograms) { fromProgram(program, built, builtEu); pat = &built; eu = builtEu; }
        const uint8_t* p = reinterpret_cast<const uint8_t*>(pat);
        out.insert(out.end(), p, p + sizeof pat_);
        const uint8_t* e = reinterpret_cast<const uint8_t*>(eu);
        out.insert(out.end(), e, e + sizeof eu_);
        for (int l = 0; l < 8; ++l) {
            const std::string s = files_->path(l).substr(0, 1000);
            out.push_back((uint8_t)(s.size() & 255));
            out.push_back((uint8_t)(s.size() >> 8));
            out.insert(out.end(), s.begin(), s.end());
        }
    }
    void loadExtraState(const uint8_t* d, size_t n) override
    {
        if (n < 4 + sizeof(Pattern) + sizeof eu_ || std::memcmp(d, "SPK1", 4) != 0) return;
        Pattern in;
        std::memcpy(&in, d + 4, sizeof in);
        for (int l = 0; l < 8; ++l) for (int i = 0; i < 16; ++i) tidy(in.s[l][i]);
        staged_ = in;
        std::memcpy(stagedEu_, d + 4 + sizeof in, sizeof eu_);
        for (auto& e : stagedEu_) { e.steps = (uint8_t)mpc::clamp<int>(e.steps, 1, 16); e.hits = (uint8_t)mpc::clamp<int>(e.hits, 0, 16); e.rot &= 15; }
        size_t at = 4 + sizeof in + sizeof eu_;
        for (int l = 0; l < 8 && at + 2 <= n; ++l) {
            const size_t len = d[at] | (size_t)d[at + 1] << 8;
            at += 2;
            if (len > n - at) break;
            files_->setPath(l, std::string(reinterpret_cast<const char*>(d + at), len));
            at += len;
        }
        picked_.store(-1, std::memory_order_release);
        haveStaged_.store(true, std::memory_order_release);
    }

    // round effSetProgram / effSetChunk, on the host's thread
    void beginLoad(bool program)
    {
        guard_.fetch_add(1, std::memory_order_acq_rel);
        if (program) {
            for (int k = 0; k < 4; ++k) kept_[k] = getNormalised(kKeep[k]);
            haveStaged_.store(false, std::memory_order_release);       // a pick replaces a load still waiting
        }
    }
    void endLoad(int program)
    {
        if (program >= 0) {
            for (int k = 0; k < 4; ++k) setNormalised(kKeep[k], kept_[k]);
            picked_.store(program, std::memory_order_release);
        } else loaded_.store(true, std::memory_order_release);
        guard_.fetch_add(1, std::memory_order_acq_rel);
    }

    void process(mpc::ProcessContext& ctx) override
    {
        const unsigned g = guard_.load(std::memory_order_acquire);
        const bool settled = !(g & 1);
        if (settled && g != seen_) { seen_ = g; afterLoad(); }
        samples();
        const bool host = ctx.transport.valid && ctx.transport.playing;
        if (hostWas_ && !host) stopAll();                       // transport stop
        hostWas_ = host;
        if (settled) scan();
        tempo_ = ctx.transport.tempoValid && ctx.transport.bpm > 1 ? mpc::clamp(ctx.transport.bpm, 20.0, 400.0) : 120.0;
        float* L = ctx.outputs[0];
        float* R = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        const bool run = host || getBool(p_play);
        if (running_ && !run) eng_->allOff();
        if (run && !running_) { beat_ = 0; for (auto& k : lastK_) k = -1000000; }
        running_ = run;
        int at = 0;
        for (int m = 0; m <= ctx.numMidiEvents; ++m) {
            const int until = m < ctx.numMidiEvents ? mpc::clamp(ctx.midi[m].sampleOffset, at, ctx.numFrames) : ctx.numFrames;
            while (until > at) {
                const int n = std::min(until - at, kChunk);
                settings();
                if (running_) sequence(host && ctx.transport.ppqValid, ctx.transport.ppqPos + at * tempo_ / 60.0 / sr_, n);
                eng_->render(L + at, R + at, n);
                if (running_) beat_ = (host && ctx.transport.ppqValid ? ctx.transport.ppqPos + (at + n) * tempo_ / 60.0 / sr_ : beat_ + n * tempo_ / 60.0 / sr_);
                at += n;
            }
            if (m < ctx.numMidiEvents) handle(ctx.midi[m]);
        }
        lights(ctx.numFrames);
        report(ctx.numFrames);
    }

    bool formatValue(int i, float v, std::string& out) override
    {
        char b[48] = "";
        auto pc = [&](float x) { std::snprintf(b, sizeof b, "%.0f %%", (double)(x * 100.f)); };
        auto ms = [&](float t) {
            if (t < 1.f) std::snprintf(b, sizeof b, "%.2f ms", (double)t);
            else if (t < 9.95f) std::snprintf(b, sizeof b, "%.1f ms", (double)t);
            else if (t < 999.5f) std::snprintf(b, sizeof b, "%.0f ms", (double)t);
            else std::snprintf(b, sizeof b, "%.1f s", (double)(t / 1000.f));
        };
        auto hz = [&](float f) {
            if (f < 99.95f) std::snprintf(b, sizeof b, "%.1f Hz", (double)f);
            else if (f < 999.5f) std::snprintf(b, sizeof b, "%.0f Hz", (double)f);
            else std::snprintf(b, sizeof b, "%.1f kHz", (double)(f / 1000.f));
        };
        if (i >= p_fpos && i <= p_frev) {                    // the FILES windows: a dash unless the lane plays a crumb
            if (v < .0005f) { out = "-"; return true; }
            const float x = mpc::clamp((v - .001f) / .999f, 0.f, 1.f);
            const int l = mpc::clamp(getInt(p_lane), 0, 7);
            if (i == p_fgr) std::snprintf(b, sizeof b, "%d", 1 + (int)(x * 7.f + .5f));
            else if (i == p_fpos && getBool(laneParam(l, k_snap))) std::snprintf(b, sizeof b, "slice %d", 1 + mpc::clamp((int)(x * 15.f + .5f), 0, 15));
            else pc(x);
            out = b;
            return true;
        }
        int lane = -1, key = -1;
        if (i >= p_l1_src && i < p_l1_src + 8 * kLaneStride) { lane = (i - p_l1_src) / kLaneStride; key = (i - p_l1_src) % kLaneStride; }
        else if (i >= p_e_src && i < p_e_src + kLaneStride) { lane = mpc::clamp(getInt(p_lane), 0, 7); key = i - p_e_src; }
        if (lane >= 0) {
            const int src = mpc::clamp(getInt(laneParam(lane, k_src)), 0, (int)CRUMB);
            switch (key) {
            case k_src: case k_crumb: case k_snap: return false;
            case k_pitch:
                if (src == CRUMB) std::snprintf(b, sizeof b, "%+.0f st", (double)pitchSemis(v));
                else hz(pitchHz(src, v));
                break;
            case k_size: ms(sizeMs(src, v) * shrinkNow()); break;
            case k_tone:
                if (src == TICK) std::snprintf(b, sizeof b, "Q %.1f", (double)tickQ(v));
                else if (src == THUD) std::snprintf(b, sizeof b, "%.0f st", (double)thudDrop(v));
                else if (src == DUST) std::snprintf(b, sizeof b, "%.0f /s", (double)dustDensity(v));
                else if (src == PULSAR) hz(formantHz(v));
                else if (src == GLASS) ms(shrinkOf(v));
                else if (src == CRUMB && getBool(laneParam(lane, k_snap))) std::snprintf(b, sizeof b, "Cut %d", (int)(v * 15.f + .5f) + 1);
                else pc(v);
                break;
            case k_shape:
                if (src == THUD) ms(thudDropMs(v));
                else if (src == DUST) ms(dustGrainMs(v));
                else if (src == PULSAR) std::snprintf(b, sizeof b, "%+.1f oct", (double)((v - .5f) * 6.f));
                else pc(v);
                break;
            case k_extra:
                if (src == CRUMB) { const int n = 1 + (int)(v * 7.f + .5f); std::snprintf(b, sizeof b, n == 1 ? "%d grain" : "%d grains", n); }
                else pc(v);
                break;
            case k_pan: {
                const int p = (int)std::lround((v - .5f) * 200.f);
                if (!p) std::snprintf(b, sizeof b, "Centre");
                else std::snprintf(b, sizeof b, "%s %d %%", p < 0 ? "L" : "R", std::abs(p));
                break;
            }
            default: pc(v); break;
            }
            out = b;
            return true;
        }
        if (i == p_st_vel || i == p_st_chance || i == p_st_ramp || i == p_st_pitch || i == p_st_lpitch) {
            const int show = i == p_st_vel ? 0 : i == p_st_chance ? 1 : i == p_st_ramp ? 3 : i == p_st_pitch ? 4 : 6;
            const int n = kLo[show] + (int)std::lround(v * (float)(kHi[show] - kLo[show]));
            switch (show) {
            case 0: std::snprintf(b, sizeof b, "%d", n); break;
            case 1: std::snprintf(b, sizeof b, "%d %%", n); break;
            case 2: std::snprintf(b, sizeof b, "x %d", kRetrigs[n]); break;
            case 3: std::snprintf(b, sizeof b, n == 100 ? "%d %%" : "%+d %%", n - 100); break;
            case 4: std::snprintf(b, sizeof b, n == 24 ? "%d st" : "%+d st", n - 24); break;
            case 5: if (!n) std::snprintf(b, sizeof b, "Off"); else std::snprintf(b, sizeof b, "%.0f ms", (double)kLoopMs[n]); break;
            default: std::snprintf(b, sizeof b, n == 12 ? "%d st" : "%+d st", n - 12); break;
            }
            out = b;
            return true;
        }
        if (i >= p_name1 && i <= p_name8) {
            const int l = i - p_name1, src = mpc::clamp(getInt(laneParam(l, k_src)), 0, (int)CRUMB);
            const int c = getInt(laneParam(l, k_crumb));
            if (src != CRUMB) out = kDefs[p_l1_src].choice[src];
            else if (c >= kCrumbs) out = files_->name(l);
            else out = std::string("Crumb ") + kDefs[p_l1_crumb].choice[c];
            if (c < kCrumbs && src == CRUMB) out = kDefs[p_l1_crumb].choice[c];
            out = std::to_string(l + 1) + "  " + out;
            if (out.size() > 11) out = out.substr(0, 10) + ".";
            return true;
        }
        if (i >= p_br_n1 && i <= p_br_where) { out = files_->row(i - p_br_n1); return true; }
        switch (i) {
        case p_shrink: std::snprintf(b, sizeof b, "x %.2f", (double)shrinkOf(v)); break;
        case p_chance: case p_chaos: case p_freeze: case p_d_fb: case p_d_mix: case p_r_mix: case p_r_size: case p_crush: pc(v); break;
        case p_swing: std::snprintf(b, sizeof b, "%.0f %%", (double)(50.f + v * 25.f)); break;
        case p_trim: std::snprintf(b, sizeof b, "%+.1f dB", (double)(v * 36.f - 18.f)); break;
        case p_d_time: ms(echoSec(v) * 1000.f); break;
        case p_lowcut: if (v <= 0.f) std::snprintf(b, sizeof b, "Off"); else hz(expMap(v, 30.f, 900.f)); break;
        case p_e_file: {                                     // the list while the knob turns, else the lane's own file
            const float at = turnedAt_.load();
            out = at >= 0.f && std::fabs(v - at) < 1e-5f ? files_->listName(v) : files_->name(mpc::clamp(getInt(p_lane), 0, 7));
            if (out.size() > 10) out = out.substr(0, 9) + ".";
            return true;
        }
        default: return false;
        }
        out = b;
        return true;
    }

private:
    static constexpr int kKeep[4] = {p_volume, p_play, p_lane, p_lens};
    static constexpr int kPicked[7] = {p_st_vel, p_st_chance, p_st_retrig, p_st_ramp, p_st_pitch, p_st_loop, p_st_lpitch};

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Speckz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('S', 'p', 'k', 'z');
        i.version = 2000;
        i.isInstrument = true;
        i.numInputs = 0;
        i.numOutputs = 2;
        return i;
    }
    static void tidy(Step& s)
    {
        s.on = s.on ? 1 : 0;
        for (int k = 0; k < 7; ++k) { uint8_t* f = field(s, k); *f = (uint8_t)mpc::clamp<int>(*f, kLo[k], kHi[k]); }
    }
    float rnd() { seed_ ^= seed_ << 13; seed_ ^= seed_ >> 17; seed_ ^= seed_ << 5; return (float)(seed_ >> 8) * (1.f / 16777216.f); }
    static float shrinkOf(float v) { const float x = expMap(v, .1f, 4.f); return std::fabs(x - 1.f) < .004f ? 1.f : x; }
    float shrinkNow() const { return shrinkOf(get(p_shrink)); }
    float echoSec(float v) const { return std::min(expMap(v, .002f, 2.f), (float)(60.0 / tempo_)); }     // 2 ms to one beat

    void fromProgram(int program, Pattern& pat, Euclid* eu) const
    {
        for (int l = 0; l < 8; ++l) {
            int hits = 0;
            for (int i = 0; i < 16; ++i) {
                const uint8_t* d = kPatterns[program][l][i];
                Step& s = pat.s[l][i];
                s.on = d[0]; s.vel = d[1]; s.chance = d[2]; s.retrig = d[3]; s.ramp = d[4]; s.pitch = d[5]; s.loop = d[6]; s.lpitch = d[7];
                hits += s.on;
            }
            eu[l].steps = (uint8_t)(getInt(lenParam(l)) + 1);
            eu[l].hits = (uint8_t)std::min<int>(hits, eu[l].steps);
            eu[l].rot = 0;
        }
    }
    void loadPattern(int program)
    {
        fromProgram(program, pat_, eu_);
        undoLane_ = -1;
    }
    // the Pattern knob: another program's steps, lengths and rates under the sounds as they are
    void usePattern(int program)
    {
        for (int l = 0; l < 8; ++l)
            for (int i : {lenParam(l), rateParam(l)}) {
                setNormalised(i, param(i).toNormalised(kPrograms[program][i]));
                push(i);
            }
        loadPattern(program);
        showLane();
    }
    void afterLoad()
    {
        silent_ = true;
        quiet_ = (int)(sr_ * 2.f);
        int program = picked_.load(std::memory_order_acquire);
        if (program >= 0 && program < kNumPrograms) loadPattern(program);
        picked_.compare_exchange_strong(program, -1, std::memory_order_acq_rel);
        if (loaded_.exchange(false, std::memory_order_acq_rel)) {
            restoring_ = true;
            hold_ = quiet_;
            stopAll(false);
            if (haveStaged_.load(std::memory_order_acquire)) {
                pat_ = staged_;
                std::memcpy(eu_, stagedEu_, sizeof eu_);
                undoLane_ = -1;
                haveStaged_.store(false, std::memory_order_release);
            }
        }
        resync();
        silent_ = restoring_ = false;
        newNames_ = false;
    }

    void stopAll(bool playOff = true)
    {
        eng_->allOff();
        held_ = 0;
        perform_ = 0;
        for (auto& n : noteOn_) n = 0;
        if (playOff && getBool(p_play)) { setNormalised(p_play, 0.f); push(p_play); }
        running_ = false;
    }

    // ---- the editor --------------------------------------------------------------------------------------------------
    // silent_: while a pick or a state load is being shown. The preset report (or the host after a load) tells the
    // screen then; the plugin must not report on top of it.
    void push(int i) { if (!silent_ && !pending_[i]) { pending_[i] = 1; ++waiting_; } }
    void show(int i, float norm)
    {
        if (std::fabs(getNormalised(i) - norm) > 1e-5f) { setNormalised(i, norm); push(i); }
        last_[i] = getNormalised(i);
    }
    float choiceNorm(int i, int index) const { return param(i).toNormalised((float)index); }
    bool moved(int i)
    {
        const float v = getNormalised(i);
        if (std::fabs(v - last_[i]) <= 1e-5f) return false;
        last_[i] = v;
        return true;
    }
    float stepNorm(Step st, int sh) const { return (float)(*field(st, sh) - kLo[sh]) / (float)(kHi[sh] - kLo[sh]); }
    void showStep(int s)
    {
        Step st = pat_.s[lane_][s];
        show(p_s1 + s, st.on ? 1.f : 0.f);
        if (restoring_) return;                          // a saved state brings its own step pictures
        show(p_bar1 + s, st.on ? .03f + .97f * stepNorm(st, getInt(p_show)) : 0.f);
        const int glow = !st.on ? 4 : st.chance >= 88 ? 0 : st.chance >= 63 ? 1 : st.chance >= 38 ? 2 : 3;
        show(p_glow1 + s, choiceNorm(p_glow1 + s, glow));
    }
    void showPicked()
    {
        Step st = pat_.s[lane_][mpc::clamp(getInt(p_pick), 0, 15)];
        for (int k = 0; k < 7; ++k) show(kPicked[k], stepNorm(st, k));
    }
    void showCrumb()
    {
        if (restoring_) return;
        const bool crumb = getInt(laneParam(lane_, k_src)) == CRUMB;
        const int from[4] = {k_tone, k_shape, k_extra, k_rev};
        for (int k = 0; k < 4; ++k) show(p_fpos + k, crumb ? .001f + .999f * getNormalised(laneParam(lane_, from[k])) : 0.f);
    }
    void showSteps()
    {
        for (int s = 0; s < 16; ++s) showStep(s);
        showPicked();
    }
    void showEuclid()
    {
        show(p_eu_steps, choiceNorm(p_eu_steps, eu_[lane_].steps - 1));
        show(p_eu_hits, choiceNorm(p_eu_hits, eu_[lane_].hits));
        show(p_eu_rot, choiceNorm(p_eu_rot, eu_[lane_].rot));
    }
    void showLane()
    {
        lane_ = mpc::clamp(getInt(p_lane), 0, 7);
        turnedAt_.store(-1.f);
        for (int k = 0; k < kLaneStride; ++k) { show(p_e_src + k, getNormalised(laneParam(lane_, k))); last_[laneParam(lane_, k)] = getNormalised(laneParam(lane_, k)); }
        show(p_e_len, getNormalised(lenParam(lane_)));
        show(p_e_rate, getNormalised(rateParam(lane_)));
        last_[lenParam(lane_)] = getNormalised(lenParam(lane_));
        last_[rateParam(lane_)] = getNormalised(rateParam(lane_));
        showSteps();
        showEuclid();
    }
    void resync()
    {
        for (int i = 0; i < kNumParams; ++i) last_[i] = getNormalised(i);
        showLane();
        for (auto& w : was_) w = true;          // a held key at load time does nothing
        showCrumb();
        newNames_ = true;
    }
    void mirror(int editor, int real)
    {
        if (moved(editor)) { setNormalised(real, getNormalised(editor)); last_[real] = getNormalised(real); push(real); newNames_ = true; }
        else if (moved(real)) { show(editor, getNormalised(real)); newNames_ = true; }
    }
    void scan()
    {
        if (moved(p_lane)) showLane();
        for (int k = 0; k < kLaneStride; ++k) mirror(p_e_src + k, laneParam(lane_, k));
        mirror(p_e_len, lenParam(lane_));
        mirror(p_e_rate, rateParam(lane_));
        showCrumb();
        for (int l = 0; l < 8; ++l) {                        // names follow the sources of every lane
            const bool a = l != lane_ && moved(laneParam(l, k_src)), c = l != lane_ && moved(laneParam(l, k_crumb));
            if (a || c) newNames_ = true;
        }
        if (moved(p_show)) showSteps();
        if (moved(p_pick)) showPicked();
        for (int s = 0; s < 16; ++s) {
            if (!moved(p_s1 + s)) continue;                  // a tap on a key: the step turns and is picked
            pat_.s[lane_][s].on = getBool(p_s1 + s) ? 1 : 0;
            setNormalised(p_pick, choiceNorm(p_pick, s));
            push(p_pick);
            last_[p_pick] = getNormalised(p_pick);
            showStep(s);
            showPicked();
        }
        for (int k = 0; k < 7; ++k) {
            if (!moved(kPicked[k])) continue;
            const int s = mpc::clamp(getInt(p_pick), 0, 15);
            *field(pat_.s[lane_][s], k) = (uint8_t)(kLo[k] + (int)std::lround(getNormalised(kPicked[k]) * (float)(kHi[k] - kLo[k])));
            showStep(s);
        }
        if (moved(p_pattern)) usePattern(mpc::clamp(getInt(p_pattern), 0, kNumPrograms - 1));
        const bool a = moved(p_eu_steps), b = moved(p_eu_hits), c = moved(p_eu_rot);
        if (a || b || c) euclid();
        const int keys[3] = {p_dice, p_mutate, p_undo};
        for (int k = 0; k < 3; ++k) {
            const bool down = getBool(keys[k]);
            if (down && !was_[k]) {
                if (k == 0) dice();
                else if (k == 1) mutate();
                else undo();
            }
            was_[k] = down;
        }
        browserKeys();
        if (moved(p_e_file)) {
            turnedAt_.store(getNormalised(p_e_file));
            const int n = files_->count(), idx = (int)(get(p_e_file) * (float)n + .5f);
            files_->pick(lane_, idx);
            if (idx > 0) {                                   // a chosen file plays: the lane turns to it
                setLane(k_src, choiceNorm(p_e_src, CRUMB));
                setLane(k_crumb, choiceNorm(p_e_crumb, kCrumbs));
            }
            newNames_ = true;
        }
    }
    // The browser's keys. A touch sets one and the plugin puts it back up, so every tap counts. For 2 s after an open or
    // a load they come from the host, not from a finger.
    void browserKeys()
    {
        const int keys[gcb::kKeys] = {p_br_1, p_br_2, p_br_3, p_br_4, p_br_5, p_br_6, p_br_7, p_br_8, p_br_up, p_br_prev, p_br_next, p_rescan};
        unsigned cmd = 0;
        for (int k = 0; k < gcb::kKeys; ++k) {
            if (!getBool(keys[k])) continue;
            cmd |= 1u << k;
            show(keys[k], 0.f);
        }
        if (cmd && quiet_ <= 0) files_->press(cmd, lane_);
        for (int l = 0; l < 8; ++l) {
            float at = 0;
            if (!files_->tapped(l, at)) continue;
            const int src = laneParam(l, k_src), crumb = laneParam(l, k_crumb);
            show(src, choiceNorm(src, CRUMB));               // the lane plays its new file
            show(crumb, choiceNorm(crumb, kCrumbs));
            if (l == lane_) {
                show(p_e_src, getNormalised(src));
                show(p_e_crumb, getNormalised(crumb));
                show(p_e_file, at);
                turnedAt_.store(-1.f);
                showCrumb();
            }
            show(p_name1 + l, getNormalised(p_name1 + l) > .5f ? 0.f : 1.f);     // a label reads again when its value moves
            if (!running_) playLane(l, .9f, -1, 0.f, false);
        }
        if (files_->newRows()) {
            turnedAt_.store(-1.f);                           // another folder: the File window names the lane's file again
            for (int i = p_br_n1; i <= p_br_where; ++i) show(i, getNormalised(i) > .5f ? 0.f : 1.f);
        }
    }
    void setLane(int key, float norm)
    {
        setNormalised(laneParam(lane_, key), norm);
        push(laneParam(lane_, key));
        last_[laneParam(lane_, key)] = getNormalised(laneParam(lane_, key));
        show(p_e_src + key, norm);
    }

    void keep() { std::memcpy(undo_, pat_.s[lane_], sizeof undo_); undoLane_ = lane_; }
    void setLength(int steps)
    {
        setNormalised(lenParam(lane_), choiceNorm(lenParam(lane_), steps - 1));
        push(lenParam(lane_));
        last_[lenParam(lane_)] = getNormalised(lenParam(lane_));
        show(p_e_len, getNormalised(lenParam(lane_)));
    }
    void euclid()
    {
        Euclid& e = eu_[lane_];
        e.steps = (uint8_t)(mpc::clamp(getInt(p_eu_steps), 0, 15) + 1);
        e.hits = (uint8_t)mpc::clamp<int>(getInt(p_eu_hits), 0, e.steps);
        e.rot = (uint8_t)mpc::clamp(getInt(p_eu_rot), 0, 15);
        keep();
        for (int i = 0; i < e.steps; ++i) pat_.s[lane_][i].on = ((i + e.rot) * e.hits) % e.steps < e.hits ? 1 : 0;
        setLength(e.steps);
        showSteps();
        showEuclid();
    }
    void dice()
    {
        keep();
        const int len = getInt(lenParam(lane_)) + 1;
        const int hits = 1 + (int)(rnd() * (len * .6f)), rot = (int)(rnd() * len);
        for (int i = 0; i < 16; ++i) {
            Step s;
            s.on = ((i + rot) * hits) % len < hits || rnd() < .08f ? 1 : 0;
            s.vel = (uint8_t)(60 + rnd() * 66);
            s.chance = rnd() < .28f ? (uint8_t)(30 + 10 * (int)(rnd() * 6)) : 100;
            s.retrig = rnd() < .14f ? (uint8_t)(1 + (int)(rnd() * 4)) : 0;
            s.ramp = s.retrig ? (uint8_t)(40 + rnd() * 120) : 100;
            s.pitch = rnd() < .15f ? (uint8_t)(24 + (rnd() < .5f ? 12 : rnd() < .5f ? 7 : -12)) : 24;
            s.loop = rnd() < .08f ? (uint8_t)(1 + (int)(rnd() * 5)) : 0;
            pat_.s[lane_][i] = s;
        }
        eu_[lane_] = Euclid{(uint8_t)len, (uint8_t)std::min(hits, len), (uint8_t)(rot & 15)};
        showSteps();
        showEuclid();
    }
    void mutate()
    {
        keep();
        const int len = getInt(lenParam(lane_)) + 1;
        for (int n = 0; n < 2; ++n) {
            Step& s = pat_.s[lane_][(int)(rnd() * len) % len];
            const float w = rnd();
            if (w < .4f) s.on = !s.on;
            else if (w < .55f) s.vel = (uint8_t)(40 + rnd() * 87);
            else if (w < .7f) { s.on = 1; s.chance = (uint8_t)(30 + 10 * (int)(rnd() * 7)); }
            else if (w < .85f) { s.on = 1; s.retrig = (uint8_t)(1 + (int)(rnd() * 5)); }
            else { s.on = 1; s.pitch = (uint8_t)(12 + (int)(rnd() * 25)); }
        }
        showSteps();
    }
    void undo()
    {
        if (undoLane_ < 0) return;
        Step now[16];
        std::memcpy(now, pat_.s[undoLane_], sizeof now);      // a second Undo puts it back again
        std::memcpy(pat_.s[undoLane_], undo_, sizeof undo_);
        std::memcpy(undo_, now, sizeof now);
        if (undoLane_ == lane_) showSteps();
    }

    // ---- sound settings, sequencer, keys ----------------------------------------------------------------------------
    void settings()
    {
        Engine& e = *eng_;
        for (int l = 0; l < 8; ++l) {
            LaneSound& s = e.lane[l];
            const int base = laneParam(l, 0);
            s.src = getInt(base + k_src);
            s.pitch = get(base + k_pitch);
            s.size = get(base + k_size);
            s.tone = get(base + k_tone);
            s.shape = get(base + k_shape);
            s.extra = get(base + k_extra);
            s.scatter = get(base + k_scatter);
            s.level = get(base + k_level);
            s.pan = get(base + k_pan);
            s.send = get(base + k_send);
            s.crumb = getInt(base + k_crumb);
            s.rev = get(base + k_rev);
            s.snap = getBool(base + k_snap);
        }
        e.shrink = shrinkNow() * (perform_ & 2 ? .15f : 1.f);
        e.chaos = get(p_chaos);
        e.reverseAll = (perform_ & 16) != 0;
        e.dTimeSec = echoSec(get(p_d_time));
        e.dFb = get(p_d_fb);
        e.dMix = get(p_d_mix);
        e.rMix = get(p_r_mix);
        e.rSize = get(p_r_size);
        e.crush = get(p_crush);
        e.lowcut = get(p_lowcut);
        e.volume = std::pow(10.f, get(p_volume) / 20.f) * (get(p_volume) <= -47.9f ? 0.f : 1.f);
        e.trim = std::pow(10.f, (get(p_trim) * 36.f - 18.f) / 20.f);
        const bool may = running_ || held_ > 0;              // nothing is left looping once the playing stops
        e.freeze = !may ? 0.f : (perform_ & (1 | 32)) ? 1.f : get(p_freeze);
        e.freezeSec = (float)(60.0 / tempo_) / (perform_ & 32 ? 8.f : 4.f);
        e.muteTarget = perform_ & 128 ? 0.f : 1.f;
    }

    void sequence(bool locked, double hostBeat, int n)
    {
        const double b0 = locked ? hostBeat : beat_, per = tempo_ / 60.0 / sr_, b1 = b0 + n * per;
        const float swing = get(p_swing) * .5f, chance = get(p_chance), chaos = get(p_chaos);
        const bool fill = (perform_ & 64) != 0;
        for (int l = 0; l < 8; ++l) {
            double st = kRateBeats[mpc::clamp(getInt(rateParam(l)), 0, 6)];
            if (perform_ & 4) st *= .5;
            if (perform_ & 8) st *= 2.0;
            const int len = mpc::clamp(getInt(lenParam(l)), 0, 15) + 1;
            const long long first = (long long)std::floor(b0 / st) - 1;
            for (long long k = first; k <= first + 3 + (long long)((b1 - b0) / st); ++k) {
                if (k < 0) continue;
                const double t = (double)k * st + ((k & 1) ? swing * st : 0.0);
                if (t < b0 - per * .5 || t >= b1 - per * .5 || k == lastK_[l]) continue;
                lastK_[l] = k;
                const Step& s = pat_.s[l][(int)(k % len)];
                bool play = s.on && rnd() < s.chance / 100.f * chance;
                float vel = s.vel / 127.f;
                if (!s.on && fill && rnd() < .22f * chance) { play = true; vel = .45f; }
                if (!play) continue;
                const float stepSamples = (float)(st * (1.0 + ((k & 1) ? -swing : swing)) / per);   // as swung
                const int off = std::max(0, (int)((t - b0) / per));
                int hits = kRetrigs[s.on ? s.retrig : 0];
                if (chaos > 0.f && rnd() < chaos * chaos * .6f) hits = 2 + (int)(rnd() * 3.f);
                const float ramp = (s.ramp - 100) / 100.f, curve = std::pow(2.f, -ramp * 1.2f);
                const int mark = (int)((long long)std::floor(t * 4.0 + 1e-6) % 16) + 1;
                for (int h = 0; h < hits; ++h) {
                    const float x = (float)h / (float)hits;
                    const float ta = hits > 1 ? std::pow(x, curve) : 0.f;
                    const float tb = hits > 1 ? std::pow((float)(h + 1) / (float)hits, curve) : 1.f;
                    Event e;
                    e.at = eng_->now() + off + (int64_t)(ta * stepSamples);
                    e.lane = l;
                    e.vel = vel * mpc::clamp(1.f + ramp * (hits > 1 ? x - .5f : 0.f) * 1.2f, .25f, 1.6f);
                    e.semis = (float)(s.pitch - 24);
                    e.loop = s.loop;
                    e.loopSemis = (float)(s.lpitch - 12);
                    e.stepBeats = (tb - ta) * stepSamples;
                    e.mark = mark;
                    eng_->schedule(e);
                }
            }
        }
    }

    void playLane(int l, float vel, int note, float semis, bool held)
    {
        Event e;
        e.at = eng_->now();
        e.lane = l;
        e.vel = vel;
        e.semis = semis;
        e.note = note;
        e.held = held;
        e.mark = running_ ? (int)((long long)std::floor(beat_ * 4.0) % 16) + 1 : 1;
        settings();
        eng_->schedule(e);
    }
    void handle(const mpc::MidiEvent& e)
    {
        if (e.isNoteOn()) {
            const int n = e.note();
            const float v = .25f + .85f * e.velocity() / 127.f;
            if (n >= 36 && n <= 43) {
                if (!noteOn_[n]) { noteOn_[n] = 1; ++held_; }
                playLane(n - 36, v, n, 0.f, false);
                if (getInt(p_lane) != n - 36) { setNormalised(p_lane, choiceNorm(p_lane, n - 36)); push(p_lane); last_[p_lane] = getNormalised(p_lane); showLane(); }
            } else if (n >= 44 && n <= 51) {
                if (!noteOn_[n]) { noteOn_[n] = 1; ++held_; }
                perform_ |= 1 << (n - 44);
            } else if (n >= 60 && n <= 84) {
                if (!noteOn_[n]) { noteOn_[n] = 1; ++held_; }
                const int l = mpc::clamp(getInt(p_lane), 0, 7), src = getInt(laneParam(l, k_src));
                float semis = (float)(n - 60);
                if (src == PULSAR) semis = 12.f * std::log2(mpc::noteToHz((float)n - 12.f) / pitchHz(PULSAR, get(laneParam(l, k_pitch))));
                playLane(l, v, n, semis, src == PULSAR);
            }
        } else if (e.isNoteOff()) {
            const int n = e.note();
            if (noteOn_[n]) { noteOn_[n] = 0; --held_; }
            if (n >= 44 && n <= 51) perform_ &= ~(1 << (n - 44));
            eng_->release(n);
        } else if (e.isAllNotesOff()) stopAll();
    }

    // ---- files, lights, reports -------------------------------------------------------------------------------------
    void samples()
    {
        for (int l = 0; l < 8; ++l) {
            if (files_->hasOld(l)) continue;
            if (Sample* s = files_->incoming(l)) {
                const Sample* old = files_->user(l);
                if (old) eng_->dropSample(old);
                files_->swap(l, s);
                wait_[l] = old;
            }
        }
        for (int l = 0; l < 8; ++l)
            if (files_->hasOld(l) && !(wait_[l] && eng_->uses(wait_[l]))) { files_->released(l); wait_[l] = nullptr; }
    }
    void lights(int frames)
    {
        // After a state load the saved pictures stay up while reports are quiet; then they catch up and are reported.
        if (hold_ > 0) { hold_ -= frames; return; }
        const bool on = getBool(p_lens);
        const int step = running_ && on ? (int)((long long)std::floor(beat_ * 4.0) % 16) + 1 : 0;
        show(p_at, choiceNorm(p_at, mpc::clamp(step, 0, 16)));
        for (int l = 0; l < 8; ++l) {
            const int m = eng_->takeMark(l);
            if (m && on) { glowLeft_[l] = (int)(sr_ * .11f); show(p_speck1 + l, choiceNorm(p_speck1 + l, mpc::clamp(m, 1, 16))); }
            else if (glowLeft_[l] > 0) { glowLeft_[l] -= frames; if (glowLeft_[l] <= 0) show(p_speck1 + l, 0.f); }
        }
        show(p_frozen, eng_->frozen() > .02f ? 1.f : 0.f);
        const int c = files_->changes();
        if (c != fileChanges_) { fileChanges_ = c; newNames_ = true; }
    }
    void report(int frames)
    {
        since_ += frames;
        quiet_ = std::max(0, quiet_ - frames);
        sinceNames_ += frames;
        if (since_ < (int)(sr_ * .016f)) return;
        since_ = 0;
        int sent = 0;
        for (int k = 0; k < kNumParams && sent < 8 && waiting_ > 0; ++k) {
            const int i = (cursor_ + k) % kNumParams;
            if (!pending_[i] || (quiet_ > 0 && i >= p_at)) continue;    // live pictures wait out an open or a load
            pending_[i] = 0;
            --waiting_;
            notifyHostParameterChanged(i);
            ++sent;
            if (sent == 8) cursor_ = i + 1;
        }
        if (newNames_ && quiet_ <= 0 && sinceNames_ >= (int)(sr_ * .125f)) { newNames_ = false; sinceNames_ = 0; requestDisplayUpdate(); }
    }

    std::unique_ptr<Files> files_;
    std::unique_ptr<Engine> eng_;
    Pattern pat_{}, staged_{};
    Euclid eu_[8], stagedEu_[8];
    Step undo_[16];
    int undoLane_ = -1, lane_ = 0, held_ = 0, perform_ = 0, waiting_ = 0, cursor_ = 0, since_ = 0, fileChanges_ = 0, quiet_ = 0, sinceNames_ = 0, hold_ = 0;
    uint8_t noteOn_[128] = {}, pending_[kNumParams] = {};
    float last_[kNumParams] = {}, kept_[4] = {};
    const Sample* wait_[8] = {};
    int glowLeft_[8] = {};
    long long lastK_[8] = {};
    double beat_ = 0, tempo_ = 120;
    float sr_ = 44100.f;
    uint32_t seed_ = 0x5eed1234u;
    bool running_ = false, hostWas_ = false, silent_ = false, restoring_ = false, newNames_ = true, was_[3] = {};
    std::atomic<unsigned> guard_{0};
    unsigned seen_ = 0;
    std::atomic<int> picked_{-1};
    std::atomic<float> turnedAt_{-1.f};                    // where the File knob was last turned to, -1: not since
    std::atomic<bool> loaded_{false}, haveStaged_{false};
};

constexpr int Speckz::kKeep[4];
constexpr int Speckz::kPicked[7];

} // namespace

// The house's preset report, with the guard round the two calls in which the host's thread writes many parameters.
static VstIntPtr speckzDispatcher(AEffect* e, VstInt32 op, VstInt32 index, VstIntPtr value, void* ptr, float opt)
{
    typedef gc::PresetReporting<Speckz> Reporting;
    auto* p = e != nullptr && e->object != nullptr ? static_cast<Speckz*>(static_cast<mpc::Plugin*>(e->object)) : nullptr;
    const bool program = op == effSetProgram && p != nullptr && value >= 0 && value < p->numPrograms(), chunk = op == effSetChunk && p != nullptr;
    if (program || chunk) p->beginLoad(program);
    const VstIntPtr r = Reporting::dispatcher(e, op, index, value, ptr, opt);
    if (program || chunk) p->endLoad(program ? (int)value : -1);
    return r;
}
template <> inline AEffect* gc::PresetReporting<Speckz>::create(audioMasterCallback host)
{
    if (host != nullptr && host(nullptr, audioMasterVersion, 0, 0, nullptr, 0.0f) == 0) return nullptr;
    AEffect* e = mpc::detail::createEffect(new PresetReporting<Speckz>(), host);
    if (e != nullptr) e->dispatcher = &speckzDispatcher;
    return e;
}
GC_PLUGIN_ENTRY(Speckz)
