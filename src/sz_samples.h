// sz_samples.h - the crumbs: 16 built-in WAVs and the user's own files. Loading runs on the constructor or on one worker
// thread of our own, never in process(). The audio thread only swaps pointers.
//
// SPDX-License-Identifier: MIT
// Copyright (c) 2026 GreasyCratez
#pragma once

#include "mpc_plugin.h"
#include "dsp/wav.h"
#include "sz_params.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#include <dirent.h>

namespace sz {

struct Sample {
    std::vector<float> x;               // mono
    float rate = 44100.f;
    float onset[16] = {};               // 0..1, the 16 strongest starts, in time order
};

inline std::string baseName(const std::string& p)
{
    const size_t k = p.find_last_of("/\\");
    return k == std::string::npos ? p : p.substr(k + 1);
}

inline void findOnsets(Sample& s)
{
    const int hop = 256, n = (int)s.x.size() / hop;
    for (int i = 0; i < 16; ++i) s.onset[i] = (float)i / 16.f;
    if (n < 32) return;
    std::vector<float> e((size_t)n), rise((size_t)n, 0.f);
    for (int i = 0; i < n; ++i) {
        float sum = 0;
        for (int k = 0; k < hop; ++k) sum += std::fabs(s.x[(size_t)(i * hop + k)]);
        e[(size_t)i] = sum / hop;
    }
    float prev = 0;
    for (int i = 0; i < n; ++i) { rise[(size_t)i] = std::max(0.f, e[(size_t)i] - prev); prev = e[(size_t)i]; }
    std::vector<int> picked;
    const int gap = std::max(2, n / 48);
    while ((int)picked.size() < 16) {
        int best = -1;
        for (int i = 0; i < n; ++i) {
            if (rise[(size_t)i] <= 1e-5f || (best >= 0 && rise[(size_t)i] <= rise[(size_t)best])) continue;
            bool close = false;
            for (int q : picked) if (std::abs(q - i) < gap) { close = true; break; }
            if (!close) best = i;
        }
        if (best < 0) break;
        picked.push_back(best);
    }
    if (picked.empty()) return;
    std::sort(picked.begin(), picked.end());
    for (int i = 0; i < 16; ++i) s.onset[i] = (float)(picked[(size_t)(i % (int)picked.size())] * hop) / (float)s.x.size();
}

inline Sample* readSample(const std::string& path, float maxSeconds = 10.f)
{
    dsp::WavData w;
    if (!dsp::loadWav(path, w) || w.numFrames() < 64) return nullptr;
    Sample* s = new Sample;
    const size_t n = std::min(w.numFrames(), (size_t)(maxSeconds * w.sampleRate));
    s->x.assign(n, 0.f);
    for (int c = 0; c < w.numChannels(); ++c)
        for (size_t i = 0; i < n; ++i) {
            const float v = w.channels[(size_t)c][i];
            if (v == v) s->x[i] += mpc::clamp(v, -4.f, 4.f) / (float)w.numChannels();
        }
    s->rate = (float)w.sampleRate;
    findOnsets(*s);
    return s;
}

// The user's files: Content/User in the plugin folder and "Speckz Samples" at the top of the plugin's drive.
class Files {
public:
    Files()
    {
        for (int i = 0; i < kCrumbs; ++i) {
            builtIn_[i] = readSample(mpc::contentPath(std::string("Crumbs/") + kCrumbFile[i] + ".wav"));
            if (!builtIn_[i]) {                       // a missing file: a short click stands in
                builtIn_[i] = new Sample;
                builtIn_[i]->x.assign(4096, 0.f);
                unsigned r = 1u + (unsigned)i;
                for (int k = 0; k < 4096; ++k) { r = r * 1664525u + 1013904223u; builtIn_[i]->x[(size_t)k] = ((int)(r >> 16) - 32768) / 40000.f * (1.f - k / 4096.f); }
                findOnsets(*builtIn_[i]);
            }
        }
        for (int l = 0; l < 8; ++l) { next_[l] = nullptr; used_[l] = nullptr; old_[l] = nullptr; loaded_[l] = false; pick_[l] = -1; }
        scan();
        thread_ = std::thread([this] { run(); });
    }
    ~Files()
    {
        quit_.store(true);
        if (thread_.joinable()) thread_.join();
        for (auto* s : builtIn_) delete s;
        for (int l = 0; l < 8; ++l) { delete next_[l].load(); delete used_[l]; delete old_[l].load(); }
    }
    const Sample* builtIn(int i) const { return builtIn_[mpc::clamp(i, 0, kCrumbs - 1)]; }
    // audio thread: the user's file of a lane, or null. `busy` says whether a voice still reads the old one.
    const Sample* user(int lane) const { return used_[lane]; }
    Sample* incoming(int lane) { return old_[lane].load() ? nullptr : next_[lane].exchange(nullptr); }
    void swap(int lane, Sample* s) { old_[lane].store(used_[lane]); used_[lane] = s; }
    void released(int lane) { done_[lane].store(true); }        // no voice reads the old sample any more
    bool hasOld(int lane) const { return old_[lane].load() != nullptr; }
    // audio thread: the Your File knob
    void pick(int lane, int index) { pick_[lane].store(index); }
    void rescan() { rescan_.store(true); }
    int count() const { return count_.load(); }
    // any thread
    void setPath(int lane, const std::string& p)
    {
        std::lock_guard<std::mutex> g(lock_);
        want_[lane] = p;
        dirty_[lane] = true;
    }
    std::string path(int lane)
    {
        std::lock_guard<std::mutex> g(lock_);
        return want_[lane];
    }
    std::string name(int lane)
    {
        std::lock_guard<std::mutex> g(lock_);
        if (want_[lane].empty()) return "No file";
        const std::string b = baseName(want_[lane]);
        return (loaded_[lane] || dirty_[lane]) ? b : "Missing: " + b;
    }
    std::string listName(float v)
    {
        std::lock_guard<std::mutex> g(lock_);
        const int i = (int)(v * (float)list_.size() + 0.5f);
        if (list_.empty()) return "No files";
        if (i <= 0) return "None";
        return baseName(list_[(size_t)std::min(i, (int)list_.size()) - 1]);
    }
    int changes() const { return changes_.load(); }

private:
    void scan()
    {
        std::vector<std::string> out;
        const std::string root = mpc::pluginFolder();
        for (const std::string& dir : {mpc::contentPath("User"), root + "/../../Speckz Samples"}) {
            if (DIR* d = opendir(dir.c_str())) {
                while (dirent* e = readdir(d)) {
                    std::string n = e->d_name;
                    if (n.size() < 5 || n[0] == '.') continue;
                    std::string end = n.substr(n.size() - 4);
                    for (auto& c : end) c = (char)std::tolower((unsigned char)c);
                    if (end == ".wav" && out.size() < 500) out.push_back(dir + "/" + n);
                }
                closedir(d);
            }
        }
        std::sort(out.begin(), out.end());
        std::lock_guard<std::mutex> g(lock_);
        list_ = out;
        count_.store((int)list_.size());
    }
    void run()
    {
        while (!quit_.load()) {
            if (rescan_.exchange(false)) { scan(); changes_.fetch_add(1); }
            for (int l = 0; l < 8; ++l) {
                if (done_[l].exchange(false)) delete old_[l].exchange(nullptr);
                const int k = pick_[l].exchange(-1);
                std::string p;
                bool load = false;
                {
                    std::lock_guard<std::mutex> g(lock_);
                    if (k >= 0) {
                        const std::string q = k == 0 || list_.empty() ? std::string() : list_[(size_t)std::min(k, (int)list_.size()) - 1];
                        if (q != want_[l]) { want_[l] = q; dirty_[l] = true; }
                    }
                    if (dirty_[l] && next_[l].load() == nullptr) { p = want_[l]; load = true; }
                }
                if (!load) continue;
                Sample* s = p.empty() ? nullptr : readSample(p);
                const bool ok = s != nullptr;
                if (!s) s = new Sample;                       // empty = fall back to the built-in crumb
                {
                    std::lock_guard<std::mutex> g(lock_);
                    loaded_[l] = ok;
                    if (want_[l] == p) dirty_[l] = false;
                }
                delete next_[l].exchange(s);
                changes_.fetch_add(1);
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(30));
        }
    }

    Sample* builtIn_[kCrumbs] = {};
    std::atomic<Sample*> next_[8], old_[8];
    Sample* used_[8] = {};
    std::atomic<bool> done_[8] = {};
    std::atomic<int> pick_[8], count_{0}, changes_{0};
    std::atomic<bool> quit_{false}, rescan_{false};
    std::mutex lock_;
    std::string want_[8];
    bool dirty_[8] = {}, loaded_[8] = {};
    std::vector<std::string> list_;
    std::thread thread_;
};

} // namespace sz
