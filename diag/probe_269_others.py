#!/usr/bin/env python3
# probe_269_others.py — scan the 'Others' tab (tooltip-proof) for
# Internal bridge support thickness. diag-only.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p269oth]"


def park(session):
    from harness import process_panel as pp, winutil
    f = pp.frect(session)
    winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)


def main() -> int:
    import argparse
    import m7_common as m7
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session
    import m8x_266_wall_loops_thin_wall_combo as c266

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} strength_open={c266.open_strength_page(session)}")
        hit = pp.tab_button(session, "Others")
        print(f"{LOG} others_tab={hit[0] if hit else None}")
        if hit:
            pp.real_click(hit[0])
            time.sleep(2.0)
        pp.neutralize_focus(session)
        vp = pp.options_viewport(session)
        park(session); time.sleep(0.1)
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        park(session); time.sleep(0.3)
        last = None
        same = 0
        for k in range(24):
            words = pp.ocr_band(session)
            rows = {}
            for w, x, y, ww, hh in words:
                rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
            rowlist = [" ".join(t[0] for t in sorted(v, key=lambda q: q[1]))
                       for _key, v in sorted(rows.items())]
            joined = " | ".join(rowlist)
            print(f"{LOG} [{k}] {joined[:520]}")
            if joined == last:
                same += 1
                if same >= 2:
                    print(f"{LOG} bottom at {k}")
                    break
            else:
                same = 0
                last = joined
            park(session); time.sleep(0.1)
            pp.wheel_viewport(session, vp, 4, delta=-120)
            park(session); time.sleep(0.5)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
