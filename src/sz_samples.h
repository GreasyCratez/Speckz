// sz_samples.h - the crumbs: 16 built-in WAVs and the user's own files. Loading runs on the constructor or on one worker
// thread of our own, never in process(). The audio thread only swaps pointers.
//
// SPDX-License-Identifier: MIT
// Copyright (c) 2026 GreasyCratez
#pragma once

#include "mpc_plugin.h"
#include "mpc_resources.h"
#include "sz_params.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#if !defined(_WIN32)
#include <dirent.h>
#endif
#include "gc_browser.h"

namespace sz {
#if defined(_WIN32)
using namespace winfs;
#endif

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

inline bool isWav(const std::string& n)
{
    if (n.size() < 5) return false;
    std::string e = n.substr(n.size() - 4);
    for (auto& c : e) c = (char)std::tolower((unsigned char)c);
    return e == ".wav";
}
inline std::string stemOf(const std::string& p)
{
    const std::string b = baseName(p);
    return isWav(b) ? b.substr(0, b.size() - 4) : b;
}
inline bool fileThere(const std::string& p)
{
    std::FILE* f = std::fopen(p.c_str(), "rb");
    if (f) std::fclose(f);
    return f != nullptr;
}
// a saved path whose drive has another name now: the same path on every other drive
inline std::string findAgain(const std::string& path)
{
    if (path.empty() || fileThere(path)) return path;
#if !defined(_WIN32)
    for (const char* root : {"/media/", "/mnt/"}) {
        const size_t rl = std::strlen(root);
        if (path.compare(0, rl, root) != 0) continue;
        const size_t k = path.find('/', rl);
        if (k == std::string::npos) continue;
        for (const char* other : {"/media/", "/mnt/"}) {
            DIR* d = opendir(other);
            if (!d) continue;
            std::string got;
            while (dirent* e = readdir(d)) {
                const std::string p = std::string(other) + e->d_name + path.substr(k);
                if (e->d_name[0] != '.' && fileThere(p)) { got = p; break; }
            }
            closedir(d);
            if (!got.empty()) return got;
        }
    }
#endif
    return path;
}

// PCM 8/16/24/32 or float32, up to 16 channels, mixed to mono. Reads only the first seconds: a tapped file may be huge.
inline Sample* readSample(const std::string& path, float maxSeconds = 10.f)
{
    struct Closer { std::FILE* f; ~Closer() { if (f) std::fclose(f); } } c{std::fopen(path.c_str(), "rb")};
    std::FILE* f = c.f;
    if (!f) return nullptr;
    auto u16 = [](const uint8_t* p) { return (uint32_t)p[0] | (uint32_t)p[1] << 8; };
    auto u32 = [&](const uint8_t* p) { return u16(p) | u16(p + 2) << 16; };
    uint8_t h[12];
    if (std::fread(h, 1, 12, f) != 12 || (std::memcmp(h, "RIFF", 4) && std::memcmp(h, "RF64", 4)) || std::memcmp(h + 8, "WAVE", 4)) return nullptr;
    uint32_t format = 0, channels = 0, rate = 0, bits = 0, len = 0;
    for (;;) {
        uint8_t k[8];
        if (std::fread(k, 1, 8, f) != 8) return nullptr;
        len = u32(k + 4);
        if (!std::memcmp(k, "data", 4)) break;
        if (len > 0x7ffffff0u) return nullptr;
        size_t skip = (size_t)len + (len & 1u);
        if (!std::memcmp(k, "fmt ", 4) && len >= 16) {
            uint8_t m[40] = {};
            const size_t want = std::min<size_t>(len, 40);
            if (std::fread(m, 1, want, f) != want) return nullptr;
            format = u16(m); channels = u16(m + 2); rate = u32(m + 4); bits = u16(m + 14);
            if (format == 0xFFFE && len >= 26) format = u16(m + 24);
            skip -= want;
        }
        if (skip && std::fseek(f, (long)skip, SEEK_CUR) != 0) return nullptr;
    }
    const bool isFloat = format == 3 && bits == 32;
    if (channels < 1 || channels > 16 || rate < 1000 || rate > 400000) return nullptr;
    if (!isFloat && !(format == 1 && (bits == 8 || bits == 16 || bits == 24 || bits == 32))) return nullptr;
    const size_t bytes = bits / 8, block = bytes * channels, most = (size_t)(maxSeconds * (float)rate);
    size_t frames = len == 0 ? most : std::min((size_t)len / block, most);      // 0: a recorder that never closed the file
    std::unique_ptr<Sample> s(new Sample);
    std::vector<uint8_t> buf(block * 4096);
    while (frames > 0) {
        const size_t got = std::fread(buf.data(), block, std::min<size_t>(4096, frames), f);
        if (!got) break;
        for (size_t i = 0; i < got; ++i) {
            float sum = 0;
            for (uint32_t ch = 0; ch < channels; ++ch) {
                const uint8_t* p = &buf[i * block + ch * bytes];
                float v;
                if (isFloat) { const uint32_t u = u32(p); std::memcpy(&v, &u, 4); }
                else if (bits == 8) v = (float)((int)p[0] - 128) / 128.f;
                else if (bits == 16) v = (float)(int16_t)u16(p) / 32768.f;
                else if (bits == 24) v = (float)((int32_t)((uint32_t)p[0] << 8 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 24) >> 8) / 8388608.f;
                else v = (float)(int32_t)u32(p) / 2147483648.f;
                if (v == v) sum += mpc::clamp(v, -4.f, 4.f) / (float)channels;
            }
            s->x.push_back(sum);
        }
        frames -= got;
    }
    if (s->x.size() < 64) return nullptr;
    s->rate = (float)rate;
    findOnsets(*s);
    return s.release();
}

// The user's files, from any folder of any drive: the browser on the FILES page (gc_browser.h) runs on the worker. The
// File knob goes through the WAVs of the open folder; while the browser shows the drives it goes through Content/User
// and "Speckz Samples" at the top of the plugin's drive, as 0.1.0 did.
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
        copyRows();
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
    // audio thread: keys of the browser (gcb bits); a tapped file goes to `lane`
    void press(unsigned keys, int lane) { pressLane_.store(lane); keys_.fetch_or(keys); }
    bool newRows() { return rowsNew_.exchange(false); }
    // audio thread: a tapped file is in place now (once per tap); `at` is where the File knob stands for it
    bool tapped(int lane, float& at)
    {
        if (!tapped_[lane].load() || next_[lane].load() != nullptr) return false;
        tapped_[lane].store(false);
        at = tapAt_[lane].load();
        return true;
    }
    std::string row(int r)                                      // 0..7 the rows, 8 where we are
    {
        std::lock_guard<std::mutex> g(lock_);
        return rows_[mpc::clamp(r, 0, gcb::kRows)];
    }
    int count() const { return count_.load(); }
    // any thread
    void setPath(int lane, const std::string& p)
    {
        std::lock_guard<std::mutex> g(lock_);
        want_[lane] = p;
        dirty_[lane] = true;
        tapped_[lane].store(false);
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
        const std::string b = stemOf(want_[lane]);
        return (loaded_[lane] || dirty_[lane]) ? b : "Missing: " + b;
    }
    std::string listName(float v)
    {
        std::lock_guard<std::mutex> g(lock_);
        const int i = (int)(v * (float)list_.size() + 0.5f);
        if (list_.empty()) return "No files";
        if (i <= 0) return "None";
        return stemOf(list_[(size_t)std::min(i, (int)list_.size()) - 1]);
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
                    const std::string n = e->d_name;
                    if (n[0] != '.' && isWav(n) && out.size() < 500) out.push_back(dir + "/" + n);
                }
                closedir(d);
            }
        }
        std::sort(out.begin(), out.end());
        const size_t old = out.size();                                    // the GreasyCratez standard place, after the others
        for (const std::string& dir : {mpc::contentPath("Banks"), root + "/Banks"}) {
            if (DIR* d = opendir(dir.c_str())) {
                while (dirent* e = readdir(d)) {
                    const std::string n = e->d_name;
                    if (n[0] != '.' && isWav(n) && out.size() < 500) out.push_back(dir + "/" + n);
                }
                closedir(d);
            }
        }
        std::sort(out.begin() + (long)old, out.end());
        setList(out);
    }
    void setList(const std::vector<std::string>& v)
    {
        std::lock_guard<std::mutex> g(lock_);
        list_ = v;
        count_.store((int)list_.size());
    }
    void copyRows()
    {
        std::lock_guard<std::mutex> g(lock_);
        for (int r = 0; r < gcb::kRows; ++r) rows_[r] = browser_.row(r);
        rows_[gcb::kRows] = browser_.where();
    }
    void browse(unsigned keys)
    {
        const int l = mpc::clamp(pressLane_.load(), 0, 7);
        const std::string p = browser_.run(keys);
        if (browser_.atDrives()) scan();
        else setList(browser_.files());
        if (!p.empty()) {
            if (Sample* s = readSample(p)) {
                int at = 0;
                {
                    std::lock_guard<std::mutex> g(lock_);
                    want_[l] = p;
                    dirty_[l] = false;
                    loaded_[l] = true;
                    for (size_t i = 0; i < list_.size(); ++i) if (list_[i] == p) at = (int)i + 1;
                    tapAt_[l].store(list_.empty() ? 0.f : (float)at / (float)list_.size());
                }
                pick_[l].store(-1);
                delete next_[l].exchange(s);
                tapped_[l].store(true);
                browser_.say("Lane " + std::to_string(l + 1) + ": " + gcb::fit(stemOf(p), 28));
            } else browser_.say("Cannot read that WAV file");
        }
        copyRows();
        rowsNew_.store(true);
        changes_.fetch_add(1);
    }
    void run()
    {
        while (!quit_.load()) {
            if (const unsigned keys = keys_.exchange(0)) browse(keys);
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
                Sample* s = p.empty() ? nullptr : readSample(findAgain(p));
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
    std::atomic<bool> quit_{false}, rowsNew_{false}, tapped_[8] = {};
    std::atomic<unsigned> keys_{0};
    std::atomic<int> pressLane_{0};
    std::atomic<float> tapAt_[8] = {};
    gcb::Browser browser_{isWav, 22, 4};                        // the worker's; the screen reads rows_
    std::string rows_[gcb::kRows + 1];
    std::mutex lock_;
    std::string want_[8];
    bool dirty_[8] = {}, loaded_[8] = {};
    std::vector<std::string> list_;
    std::thread thread_;
};

} // namespace sz
