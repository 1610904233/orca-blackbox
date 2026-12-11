#!/usr/bin/env python3
# probe_260_combo.py — resolve the Wall generator combo and try native
# CB_FINDSTRING/CB_SETCURSEL (the popup row click does not commit on this
# 2-row menu). diag-only.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe260combo]"


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_260_arachne_wall_combo as c260
    from harness import process_panel as pp, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} advanced={pp.ensure_advanced(session, want=True)}")
        print(f"{LOG} quality={pp.click_tab(session, 'Quality', 'height')}")
        time.sleep(2.0)
        matcher = (lambda t: "wall generator" in t
                   and ("classic" in t or "arachne" in t))
        rect, y, txt = c260.find_row(session, matcher,
                                     stop_matcher=c260._after_wall_gen)
        print(f"{LOG} row={txt!r} rect={rect} y={y}")
        if not y:
            return 1
        f = pp.frect(session)
        sx = f[0] + max(rect[0] + 180, rect[2] - 30)
        sy = f[1] + y
        h = winutil.window_from_screen_point(sx, sy)
        print(f"{LOG} hwnd=0x{h:x} class={winutil.window_class(h)!r} "
              f"title={winutil.window_title(h)!r} rect={winutil.window_rect(h)}")
        print(f"{LOG} native select: {pp.set_combo_native(session, 'Classic', 'Arachne')}")
        time.sleep(3.0)
        rect2, y2, txt2 = c260.find_row(session, matcher,
                                        stop_matcher=c260._after_wall_gen)
        print(f"{LOG} after native: {txt2!r}")
        if "arachne" not in (txt2 or "").lower():
            r3 = winutil.window_rect(h)
            print(f"{LOG} cycle_combo_to: "
                  f"{pp.cycle_combo_to(session, r3, h, 'Arachne')}")
            time.sleep(3.0)
            rect3, y3, txt3 = c260.find_row(session, matcher,
                                            stop_matcher=c260._after_wall_gen)
            print(f"{LOG} after cycle: {txt3!r}")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
