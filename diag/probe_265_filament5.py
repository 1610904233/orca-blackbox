#!/usr/bin/env python3
# probe_265_filament5.py — click slot-1's side button and the slot value,
# looking for the Filament settings dialog (tabs Filament/Cooling).
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe265e]"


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
        tries = [("slot1 side btn", 198, 431),
                 ("slot1 value", 100, 424),
                 ("slot1 side btn right", 404, 431)]
        for tag, lx, ly in tries:
            sx, sy = m7.client(session, lx, ly)
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.3)
            winutil.real_click_screen(sx, sy)
            time.sleep(2.5)
            wins = vis_windows(session.pid)
            print(f"{LOG} {tag} ({lx},{ly}) wins="
                  f"{[(hex(w[0]), w[1], w[2]) for w in wins]}")
            for h, c, t, r in wins:
                if h == main_hwnd:
                    continue
                try:
                    texts = [x[0] for x in export_util._children_texts(h)]
                    print(f"{LOG}  {t!r} texts={texts[:80]}")
                except Exception as ex:
                    print(f"{LOG}  {t!r} dump err={ex!r}")
                winutil.close_window(h)
                time.sleep(1.0)
            w2 = m7.words(session)
            print(f"{LOG}  left words={[w[0] for w in w2[:18]]}")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
