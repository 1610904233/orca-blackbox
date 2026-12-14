#!/usr/bin/env python3
# probe_265_filament6.py — right-click a filament slot, capture the custom
# popup panel and OCR its rows to find the filament-settings entry.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe265f]"


def main() -> int:
    import argparse
    import numpy as np
    import cv2

    import m7_common as m7
    from harness import process_panel as pp, winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        main_hwnd = session.hwnd
        sx, sy = m7.client(session, 100, 424)
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(0.3)
        winutil.real_right_click_screen(sx, sy)
        time.sleep(1.2)
        # find new top-level windows
        for h, p in winutil.enum_windows():
            if p != session.pid or h == main_hwnd:
                continue
            if not winutil.user32.IsWindowVisible(h):
                continue
            r = winutil.window_rect(h)
            cls = winutil.window_class(h)
            title = winutil.window_title(h)
            w, hh = r[2] - r[0], r[3] - r[1]
            print(f"{LOG} win hwnd=0x{h:x} cls={cls!r} title={title!r} "
                  f"rect={r} size={w}x{hh}")
            if w < 40 or hh < 30 or w > 600:
                continue
            try:
                cw, ch, bgra = winutil.capture_window(h)
                img = np.frombuffer(bgra, np.uint8).reshape(ch, cw, 4)[:, :, :3]
                cv2.imwrite(r"C:\coil\slot_popup.png", img)
                for t, x, y, ww, wh in mdu.ocr_words_img(img, scale=3):
                    print(f"{LOG}  word {t!r} ({x},{y},{ww},{wh})")
            except Exception as ex:
                print(f"{LOG}  capture err={ex!r}")
        # dismiss
        m7.dismiss_menus(session)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
