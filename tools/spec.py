#!/usr/bin/env python3
"""The one parameter list: writes src/sz_params.h; the skin, tests and programs read it too.
Order is permanent. MIT, (c) 2026 GreasyCratez."""
from pathlib import Path

F, B, C, A = "float", "bool", "choice", "action"
SOURCES = ["Tick", "Pip", "Thud", "Dust", "Pulsar", "Glass", "Crumb"]
CRUMBS = ["paper", "rice", "keys", "beads", "needle", "tape", "drops", "static", "wood", "filings", "breath", "bell",
          "sines", "gravel", "moth", "spark"]
CRUMB_CH = [c.title() for c in CRUMBS] + ["Your File"]
RATES = ["1/4", "1/8", "1/8T", "1/16", "1/16T", "1/32", "1/64"]
SHOWS = ["Velocity", "Chance", "Retrig", "Ramp", "Pitch", "Loop", "Loop Pitch"]
NUM = [str(i) for i in range(1, 17)]
PATTERNS = ["Specimen One", "Lab Clicks", "Dust Waltz", "Pulsar Walk", "Glass Garden", "Crumb Kit", "Night Moth", "Micro Skip",
            "Rain Table", "Metronome Ghost", "Broken Tape", "Eight Bit Dust", "Slow Orbit", "Hail Machine", "Heartbeat",
            "Spark Gap", "Poly Seven", "Triplet Sand", "Deep Bench", "Morse Code", "Paper Birds", "Geiger", "Comb Field",
            "Lullaby Dots", "Stutter Press", "Cold Store", "Ant March", "Ghost Signal", "Small Parade", "Empty Room",
            "Wire Loom", "Snow Count", "Init Specks"]
RETRIG = ["x1", "x2", "x3", "x4", "x6", "x8", "x12"]
LOOPS = ["Off", "4 ms", "8 ms", "16 ms", "32 ms", "64 ms"]
P = []                                      # (id, name, kind, default (0..1 or index), choices)


def add(i, n, k, d=0.0, ch=None):
    P.append((i, n, k, d, ch or ([] if k != C else None)))


# ---- globals
add("volume", "Volume", F, 48 / 54)          # -48 .. +6 dB
add("play", "Play", B, 0)
add("shrink", "Shrink", F, 0.6241)           # x0.1 .. x4 ; x1 = log(10)/log(40)
add("chance", "Chance", F, 1.0)
add("chaos", "Chaos", F, 0.0)
add("freeze", "Freeze", F, 0.0)
add("swing", "Swing", F, 0.0)                # 50 .. 75 %
add("lane", "Lane", C, 0, NUM[:8])
add("trim", "Program Trim", F, 0.5)          # -18 .. +18 dB, set by the programs
# ---- the eight lanes
LANE_KEYS = ["src", "pitch", "size", "tone", "shape", "extra", "scatter", "level", "pan", "send", "crumb", "rev", "snap"]
LANE_NAMES = ["Source", "Pitch", "Size", "Tone", "Shape", "Extra", "Scatter", "Level", "Pan", "Send", "Crumb", "Reverse", "Slice"]
LANE_SRC = [2, 3, 0, 1, 4, 5, 6, 6]
for l in range(8):
    for k, n in zip(LANE_KEYS, LANE_NAMES):
        i, name = "l%d_%s" % (l + 1, k), "%d %s" % (l + 1, n)
        if k == "src":
            add(i, name, C, LANE_SRC[l], SOURCES)
        elif k == "crumb":
            add(i, name, C, l, CRUMB_CH)
        elif k == "snap":
            add(i, name, B, 0)
        else:
            add(i, name, F, {"level": 0.75, "scatter": 0.0, "send": 0.0, "rev": 0.0, "extra": 0.0}.get(k, 0.5))
for l in range(8):
    add("l%d_len" % (l + 1), "%d Length" % (l + 1), C, 15, NUM)
    add("l%d_rate" % (l + 1), "%d Rate" % (l + 1), C, 3, RATES)
# ---- effects
add("d_time", "Echo Time", F, 0.6)
add("d_fb", "Echo Feedback", F, 0.35)
add("d_mix", "Echo Level", F, 0.6)
add("r_mix", "Room Level", F, 0.3)
add("r_size", "Room Size", F, 0.35)
add("crush", "Crush", F, 0.0)
add("lowcut", "Low Cut", F, 0.0)
add("lens", "Lens Lights", B, 1)
# ---- the editor: the chosen lane, mirrored
for k, n in zip(LANE_KEYS, LANE_NAMES):
    d = next(p for p in P if p[0] == "l1_" + k)
    add("e_" + k, "Edit " + n, d[2], d[3], d[4])
add("e_len", "Edit Length", C, 15, NUM)
add("e_rate", "Edit Rate", C, 3, RATES)
add("show", "Step Shows", C, 0, SHOWS)
for s in range(16):
    add("s%d" % (s + 1), "Step %d" % (s + 1), B, 0)
add("pick", "Step", C, 0, NUM)
add("st_vel", "Velocity", F, 0.8)
add("st_chance", "Step Chance", F, 1.0)
add("st_retrig", "Retrig", C, 0, RETRIG)
add("st_ramp", "Ramp", F, 0.5)
add("st_pitch", "Step Pitch", F, 0.5)
add("st_loop", "Loop", C, 0, LOOPS)
add("st_lpitch", "Loop Pitch", F, 0.5)
add("pattern", "Pattern", C, 0, PATTERNS)
add("eu_steps", "Euclid Steps", C, 15, NUM)
add("eu_hits", "Euclid Hits", C, 0, ["0"] + NUM)
add("eu_rot", "Euclid Rotate", C, 0, ["0"] + NUM[:15])
add("dice", "Dice", A)
add("mutate", "Mutate", A)
add("undo", "Undo", A)
add("e_file", "Your File", F, 0.0)
add("rescan", "Rescan", A)
# ---- lights (written by the plugin only)
FIRST_LIGHT = None
add("at", "Light Step", C, 0, ["-"] + NUM)
for l in range(8):
    add("speck%d" % (l + 1), "Light %d" % (l + 1), C, 0, ["-"] + NUM)
for s in range(16):
    add("glow%d" % (s + 1), "Light Chance %d" % (s + 1), C, 0, ["100", "75", "50", "25", "Off"])
add("frozen", "Light Frozen", B, 0)
for s in range(16):
    add("bar%d" % (s + 1), "Light Bar %d" % (s + 1), F, 0.0)
for i, n in (("fpos", "Position"), ("fjit", "Jitter"), ("fgr", "Grains"), ("frev", "Reverse")):
    add(i, "Light " + n, F, 0.0)
for l in range(8):
    add("name%d" % (l + 1), "Lane %d Sound" % (l + 1), F, 0.0)

# ---- 0.2.0: the file browser on FILES (rows, keys; the plugin puts each key back up), then its texts
for r in range(8):
    add("br_%d" % (r + 1), "Browser Row %d" % (r + 1), A)
add("br_up", "Browser Up", A)
add("br_prev", "Browser Page Back", A)
add("br_next", "Browser Page On", A)
for r in range(8):
    add("br_n%d" % (r + 1), "Browser Text %d" % (r + 1), F, 0.0)
add("br_where", "Browser Folder", F, 0.0)

IDS = [p[0] for p in P]
INDEX = {p[0]: i for i, p in enumerate(P)}
assert len(set(IDS)) == len(IDS)


def header():
    o = ["// sz_params.h - written by tools/spec.py; do not edit. Order is permanent.", "#pragma once", "", "namespace sz {", "",
         "enum Param {"]
    o += ["    p_%s," % i for i in IDS]
    o += ["    kNumParams", "};", "",
          "static constexpr int kLaneStride = %d;" % len(LANE_KEYS),
          "enum LaneKey { %s };" % ", ".join("k_" + k for k in LANE_KEYS),
          "static constexpr int kCrumbs = %d;" % len(CRUMBS),
          "static const char* const kCrumbFile[kCrumbs] = {%s};" % ", ".join('"%s"' % c for c in CRUMBS), "",
          "struct Def { const char* id; const char* name; int kind; float def; int choices; const char* const* choice; };"]
    lists = {}
    for p in P:
        if p[2] == C and tuple(p[4]) not in lists:
            lists[tuple(p[4])] = "kList%d" % len(lists)
            o.append("static const char* const %s[] = {%s};" % (lists[tuple(p[4])], ", ".join('"%s"' % c for c in p[4])))
    o.append("static const Def kDefs[kNumParams] = {")
    for i, n, k, d, ch in P:
        o.append('    {"%s", "%s", %d, %.6ff, %d, %s},' % (i, n, [F, B, C, A].index(k), float(d), len(ch), lists.get(tuple(ch), "nullptr") if k == C else "nullptr"))
    o += ["};", "", "} // namespace sz", ""]
    return "\n".join(o)


def write():
    (Path(__file__).resolve().parents[1] / "src" / "sz_params.h").write_text(header(), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    write()
    print(len(P), "parameters")
