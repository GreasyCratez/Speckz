#!/usr/bin/env python3
"""python tools/bake_all.py [page ...]   renders tools/chassis/*.png with Blender (needs Blender 5.1; the results are
kept in the project, so building the skin does not). MIT, (c) 2026 GreasyCratez."""
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import layout  # noqa: E402

BLENDER = os.environ.get("BLENDER") or r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"


def main():
    job = ROOT / "build" / "bake"
    job.mkdir(parents=True, exist_ok=True)
    (HERE / "chassis").mkdir(exist_ok=True)
    data = {n: layout.page(n) for n in layout.PAGES}
    data.update(pages=layout.PAGES, plate=layout.PLATE, colours=layout.LANE_COL)
    (job / "layout.json").write_text(json.dumps(data))
    if not (job / "desk_albedo.png").exists():
        subprocess.check_call([sys.executable, str(HERE / "desk_wood.py"), "--out", str(job)])
    subprocess.check_call([BLENDER, "-b", "-t", "6", "--python", str(HERE / "bake.py"), "--", str(job / "layout.json"),
                           str(job / "desk_albedo.png"), str(HERE / "chassis")] + sys.argv[1:], stdout=subprocess.DEVNULL if "-q" in sys.argv else None)


if __name__ == "__main__":
    main()
