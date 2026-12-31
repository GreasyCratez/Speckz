"""Turns every Q-Link control while the pattern plays and says whether the sound follows.
python tests/qlinks.py     (briefs/panel-check/instrument_qlinks.py has no settings for Speckz, so this is its twin)"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import host as H  # noqa: E402
import make_skin  # noqa: E402
import spec  # noqa: E402

SELECT = {"lane", "show", "pick", "e_rate", "e_file", "pattern"}       # choose what is shown or loaded


def render(k=None, v=None, setup=None):
    p = H.Plug()
    p.program(3)
    p.run(.05)
    p.set(**(setup or {}))
    p.run(.1)
    p.set(play=1.0)
    if k is not None:
        p.a.setParameter(p.e, H.IDS.index(k), v)
    return np.array(p.run(4.0, True))


dead, done = [], set()
NEED = {"e_crumb": dict(e_src="Crumb"), "e_snap": dict(e_src="Crumb"), "e_scatter": {}, "e_rev": dict(e_src="Crumb"),
        "d_time": dict(d_mix=.8, l1_send=1.0), "d_fb": dict(d_mix=.8, l1_send=1.0), "r_size": dict(r_mix=.8, l1_send=1.0),
        "d_mix": dict(l1_send=1.0), "r_mix": dict(l1_send=1.0), "e_send": dict(d_mix=.8), "st_lpitch": dict(st_loop=4),
        "st_ramp": dict(st_retrig=4), "eu_rot": {}, "l6_level": {}}
for page, cols in make_skin.COLUMNS.items():
    for col in cols:
        for k in col:
            if k in done:
                continue
            done.add(k)
            if k in SELECT:
                continue
            setup = NEED.get(k, {})
            base = render(setup=setup)
            noise = np.abs(render(setup=setup) - base).mean()
            cur = None
            p = H.Plug()
            p.program(3)
            p.run(.05)
            p.set(**setup)
            p.run(.1)
            cur = p.norm(k)
            diff = max(np.abs(render(k, v, setup) - base).mean() for v in (0.0, .3, .9, 1.0) if abs(v - cur) > .02)
            if not diff > 2 * noise + 1e-7:
                dead.append(k)
            print("%-12s %-6s %s" % (k, page, "ok" if k not in dead else "NO CHANGE"), flush=True)
print("\n%d controls turned, %d without effect: %s" % (len(done - SELECT), len(dead), dead))
