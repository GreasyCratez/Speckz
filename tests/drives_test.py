"""Builds tests/drives_test.cpp for Linux with zig and runs it (through WSL from Windows) on a folder of this drive.
python tests/drives_test.py        MIT, (c) 2026 GreasyCratez."""
import os
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SDK = Path(os.environ.get("MPC_SDK") or ROOT.parents[1])
sys.path.insert(0, str(SDK / "tools"))
from build import find_zig  # noqa: E402

out = ROOT / "build" / "drives"
(out / "Sub").mkdir(parents=True, exist_ok=True)


def head(n):
    return b"RIFF" + struct.pack("<I", 36 + n) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 44100, 88200, 2, 16) + b"data" + struct.pack("<I", n)


(out / "Sub" / "Tone.wav").write_bytes(head(88200) + struct.pack("<h", 9000) * 44100)
(out / "Huge.wav").write_bytes(head(1500000000) + struct.pack("<h", 9000) * 44100 * 12)
subprocess.check_call(find_zig() + ["c++", "-std=c++17", "-O1", "-Wall", "-target", "x86_64-linux-gnu.2.31", "-I", str(SDK / "framework"),
                                    "-o", str(out / "drives_test"), str(ROOT / "tests" / "drives_test.cpp")])
here = str(out).replace("\\", "/")
if os.name == "nt":
    here = "/mnt/" + here[0].lower() + here[2:]
sys.exit(subprocess.call((["wsl", "-d", "Ubuntu-24.04", "--"] if os.name == "nt" else []) + [here + "/drives_test", here]))
