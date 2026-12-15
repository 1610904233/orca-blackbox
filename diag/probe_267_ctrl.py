#!/usr/bin/env python3
# probe_267_ctrl.py — locate the actual combo control for the Strength page
# 'Top/Bottom surface pattern' rows, dump nearby child windows and try
# msg/real clicks until a popup opens; print popup option labels. diag-only.
import ctypes
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p267ctrl]"


def main() -> int:
    import argparse

    import m7_common as m7
    from harness import export_util, mix_dialog_util as mdu, process_panel as pp
    from harness import winutil
    from m3_common import add_common_args, boot_session
    import m8x_266_wall_loops_thin_wall_combo as c266
    import numpy as np

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} strength={c266.open_strength_page(session)}")
        f = pp.frect(session)
        print(f"{LOG} frect={f}")
        band = pp.view_band(session)
        vp = pp.options_viewport(session)
        print(f"{LOG} view_band={band} vp={vp}")
        for tag, matcher in (
                ("top_pattern", lambda t: "top surface pattern" in t),
                ("bottom_pattern", lambda t: "bottom surface pattern" in t)):
            rect, y_row, txt = c266.find_row(session, matcher)
            print(f"{LOG} {tag} row={txt!r} rect={rect} y={y_row}")
            if not y_row:
                continue
            print(f"{LOG} {tag} kids near y={y_row}:")
            for t, c, r, h, lx, ly in pp.kids(session):
                if not pp.user32.IsWindowVisible(h):
                    continue
                cy = (r[1] + r[3]) // 2 - f[1]
                if abs(cy - y_row) <= 25 and lx < 430:
                    print(f"{LOG}   kid c={c!r} t={t[:30]!r} rect={r} "
                          f"local=({lx},{ly}) h=0x{h:x} "
                          f"en={bool(pp.user32.IsWindowEnabled(h))}")
            print(f"{LOG} {tag} WindowFromPoint across row:")
            seen = []
            for x in range(150, 380, 10):
                sx, sy = f[0] + x, f[1] + y_row
                h = winutil.window_from_screen_point(sx, sy)
                if not h:
                    continue
                c = winutil.window_class(h)
                r = winutil.window_rect(h)
                key = (h, c, r)
                if key not in seen:
                    seen.append(key)
                    print(f"{LOG}   x={x} -> 0x{h:x} {c!r} rect={r} "
                          f"t={winutil.window_title(h)[:20]!r}")
            # try clicking the value area around local x=260..330
            opened = None
            for mode in ("msg", "real"):
                for x in (270, 300, 250):
                    sx, sy = f[0] + x, f[1] + y_row
                    if mode == "msg":
                        winutil.msg_click_screen(sx, sy, session.hwnd)
                    else:
                        winutil.user32.SetCursorPos(sx, sy)
                        time.sleep(0.15)
                        winutil.real_click_screen(sx, sy)
                    time.sleep(0.8)
                    popup = export_util.wait_popup(session.pid, timeout_s=0.6)
                    print(f"{LOG} {tag} {mode} click ({sx},{sy}) -> "
                          f"popup={popup}")
                    if popup:
                        opened = (mode, x, popup)
                        break
                if opened:
                    break
            if opened:
                mode, x, popup = opened
                pr, ph = popup[2], popup[3]
                time.sleep(0.5)
                w, hgt, bgra = winutil.capture_window(ph)
                img = np.frombuffer(bgra, np.uint8).reshape(hgt, w, 4)[:, :, :3]
                words = mdu.ocr_words_img(img, scale=3)
                print(f"{LOG} {tag} popup ocr="
                      f"{[(t, xx, yy) for t, xx, yy, ww, hh in words]}")
                # close popup with ESC real key
                winutil.keybd_event(0x1B, 0, 0, 0)
                winutil.keybd_event(0x1B, 0, 2, 0)
                time.sleep(0.6)
            else:
                print(f"{LOG} {tag} no popup from any click")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
