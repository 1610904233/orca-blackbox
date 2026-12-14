#!/usr/bin/env python3
# probe_265_filament4.py — click the two remaining Filaments-header icons
# (372/392,379), identify the Filament settings dialog and its tab texts.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe265d]"


def vis_windows(pid):
    from harness import winutil
    out = []
    for h, p in winutil.enum_windows():
        if p != pid or not winutil.user32.IsWindowVisible(h):
            continue
        r = winutil.window_rect(h)
        if (r[2] - r[0]) > 150 and (r[3] - r[1]) > 100:
            out.append((h, winutil.window_class(h),
                        winutil.window_title(h), r))
    return out


def main() -> int:
    import argparse

    import m7_common as m7
    from harness import process_panel as pp, winutil, export_util
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        main_hwnd = session.hwnd
        for lx, ly in ((372, 379), (392, 379)):
            sx, sy = m7.client(session, lx, ly)
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.3)
            winutil.real_click_screen(sx, sy)
            time.sleep(2.5)
            wins = vis_windows(session.pid)
            print(f"{LOG} click ({lx},{ly}) wins="
                  f"{[(hex(w[0]), w[1], w[2], w[3]) for w in wins]}")
            for h, c, t, r in wins:
                if h == main_hwnd:
                    continue
                try:
                    texts = [x[0] for x in export_util._children_texts(h)]
                    print(f"{LOG}  {t!r} texts={texts[:60]}")
                except Exception as ex:
                    print(f"{LOG}  {t!r} dump err={ex!r}")
                winutil.close_window(h)
                time.sleep(1.0)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
