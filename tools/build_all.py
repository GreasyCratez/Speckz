#!/usr/bin/env python3
"""Speckz: build and check everything with Akai's MPC Plugin SDK.

    python tools/build_all.py     parameters and programs headers, native build, skin, logo check, tile, native + arm32 +
                                  arm64, UI preview, host_sim, the plugin's tests, preset report check, zip in dist/

The pages' materials are baked separately (python tools/bake_all.py, needs Blender 5.1); tools/chassis/ holds the
result. Levels after a sound change: python tools/level.py, then build again. MIT, (c) 2026 GreasyCratez."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
SDK = os.path.abspath(os.environ.get("MPC_SDK") or os.path.join(PROJ, "..", ".."))


def step(title, cmd, keep=None):
    print("== " + title, flush=True)
    r = subprocess.run(cmd, cwd=SDK, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    print(r.stdout, flush=True)
    if keep:
        with open(os.path.join(PROJ, "build", keep), "w", encoding="utf-8", newline="\n") as f:
            f.write(r.stdout)
    if r.returncode:
        sys.exit("FAILED: " + title)


def main():
    py = sys.executable
    tool = lambda n: [py, os.path.join(HERE, n)]  # noqa: E731
    build = [py, os.path.join(SDK, "tools", "build.py"), PROJ]
    step("parameters", tool("spec.py"))
    step("programs", tool("programs.py"))
    step("native build", build + ["--target", "native"])
    step("skin", tool("make_skin.py") + [os.path.join(PROJ, "build", "params.json"), os.path.join(PROJ, "skins")])
    logo = os.path.join(SDK, "plugins", "GreasyCratez-Handbook", "tools", "logo_check.py")
    if os.path.isfile(logo):
        step("logo check", [py, logo, PROJ])
    step("tile and icon", tool("tile.py"))
    step("native + arm32 + arm64, validate", build)
    step("UI preview", [py, os.path.join(SDK, "tools", "preview_ui.py"), PROJ])
    step("Q-Link previews", tool("qframes.py"))
    exe = ".exe" if os.name == "nt" else ""
    dll = os.path.join(PROJ, "build", "native", "speckz" + (".dll" if os.name == "nt" else ".so"))
    step("host_sim", [os.path.join(SDK, ".sdk-tools", "host_sim" + exe), dll, "test", "--wav", os.path.join(PROJ, "build", "test.wav")], "host.txt")
    step("plugin tests", [py, os.path.join(PROJ, "tests", "test.py")], "tests.txt")
    check = os.path.join(SDK, ".sdk-tools", "preset_report_check.exe")
    if os.path.isfile(check):
        step("preset report check", [check, dll])
    step("package (dist/)", [py, os.path.join(SDK, "tools", "package.py"), PROJ, "--out", os.path.join(PROJ, "dist")])


if __name__ == "__main__":
    main()
