#!/usr/bin/env python3
# probe_269_where.py — fast no-slice UI scan: locate bridge_angle /
# internal_bridge_support_thickness / ensure_vertical_shell controls across
# Strength/Quality tabs. diag-only.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p269where]"


def dump_tab(session, name, expect, bands=14, notches=5):
    from harness import process_panel as pp, winutil
    tab = pp.click_tab(session, name, expect)
    print(f"{LOG} tab[{name}]={tab}")
    if not tab:
        return
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if vp:
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
    f = pp.frect(session)
    last = None
    same = 0
    for k in range(bands):
        if not vp:
            break
        words = pp.ocr_band(session)
        rows = {}
        for w, x, y, ww, hh in words:
            rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
        rowlist = [" ".join(t[0] for t in sorted(v, key=lambda q: q[1]))
                   for _key, v in sorted(rows.items())]
        joined = " | ".join(rowlist)
        print(f"{LOG} {name}[{k}] {joined[:420]}")
        if joined == last:
            same += 1
            if same >= 2:
                break
        else:
            same = 0
            last = joined
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.12)
        pp.wheel_viewport(session, vp, notches, delta=-120)
        time.sleep(0.6)


def main() -> int:
    import argparse
    import m7_common as m7
    from m3_common import add_common_args, boot_session
    import m8x_266_wall_loops_thin_wall_combo as c266

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} strength_open={c266.open_strength_page(session)}")
        dump_tab(session, "Strength", "loop", bands=14, notches=5)
        dump_tab(session, "Quality", "height", bands=14, notches=5)
        dump_tab(session, "Support", "support", bands=10, notches=5)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
