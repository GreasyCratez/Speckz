// Walks the file browser over real mounted drives on Linux, as on an MPC:   drives_test <folder under /mnt or /media>
// The folder holds Sub/Tone.wav (1 s) and Huge.wav (its header says 1.5 GB). SPDX-License-Identifier: MIT
#include "../src/sz_samples.h"
int main(int, char** a)
{
    int bad = 0;
    auto check = [&](bool ok, const std::string& t) { std::printf("%s %s\n", ok ? "ok  " : "FAIL", t.c_str()); bad += !ok; };
    auto nap = [] { std::this_thread::sleep_for(std::chrono::milliseconds(200)); };
    sz::Files f;
    auto tap = [&](unsigned k) { f.press(k, 4); do nap(); while (!f.newRows()); };
    auto go = [&](const std::string& name, bool folder) {
        const std::string want = folder ? "> " + gcb::fit(name, 20) : gcb::fit(name, 22);
        for (int page = 0; page < 60; ++page) {
            for (int r = 0; r < 8; ++r) if (f.row(r) == want) { tap(1u << r); return true; }
            tap(gcb::kNext);
        }
        return false;
    };
    check(f.row(8) == "DRIVES", "starts at the drives: " + f.row(0) + " " + f.row(1));
    std::string path = a[1], part;
    path = path.substr(path.find('/', 1) + 1) + "/";
    for (char c : path) { if (c != '/') { part += c; continue; } check(go(part, true), "open " + part + " -> " + f.row(8)); part.clear(); }
    float at = 0;
    check(go("Huge", false) && f.tapped(4, at) == false && f.incoming(4) != nullptr && f.tapped(4, at), "a huge WAV loads its first seconds: " + f.row(8));
    check(go("Sub", true) && go("Tone", false), "Sub/Tone: " + f.row(8));
    sz::Sample* s = f.incoming(4);
    check(s && s->x.size() == 44100 && f.path(4) == std::string(a[1]) + "/Sub/Tone.wav", "loaded " + f.path(4));
    std::string moved = a[1];                                    // the drive was called something else when the project was saved
    moved = moved.substr(0, moved.find('/', 1)) + "/old name" + moved.substr(moved.find('/', moved.find('/', 1) + 1)) + "/Sub/Tone.wav";
    check(sz::findAgain(moved) == f.path(4), "found again: " + moved);
    return bad;
}
