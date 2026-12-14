#!/usr/bin/env python3
# probe_265_filament10.py — click the slot-1 '...' button (screen center),
# enumerate ALL visible pid windows incl. small popups, OCR them.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe265j]"


def main() -> int:
    import argparse
    import numpy as np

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
        # find the '...' button of slot 1 (empty Button, lx ~190, ly ~419)
        target = None
        for t, c, r, h, lx, ly in pp.kids(session):
            if c == "Button" and not t.strip() and 180 <= lx <= 210 \
                    and 410 <= ly <= 430:
                target = r
                break
        print(f"{LOG} target rect={target}")
        if not target:
            return 1
        cx, cy = (target[0] + target[2]) // 2, (target[1] + target[3]) // 2
        print(f"{LOG} click screen ({cx},{cy})")
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.3)
        winutil.real_click_screen(cx, cy)
        time.sleep(2.0)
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
                  f"rect={r} {w}x{hh}")
            if w < 40 or hh < 30:
                continue
            try:
                cw, ch, bgra = winutil.capture_window(h)
                img = np.frombuffer(bgra, np.uint8).reshape(ch, cw, 4)[:, :, :3]
                ws = mdu.ocr_words_img(img, scale=3)
                print(f"{LOG}  words={[(t, x, y) for t, x, y, ww, wh in ws][:40]}")
            except Exception as ex:
                print(f"{LOG}  capture err={ex!r}")
        m7.dismiss_menus(session)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
