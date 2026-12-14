#!/usr/bin/env python3
# probe_265_filament11.py — open slot '...' > Edit and dump the Material
# Settings dialog: tabs, Cooling rows, child Edit/Button controls.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe265k]"


def main() -> int:
    import argparse
    import ctypes
    import numpy as np

    import m7_common as m7
    from harness import process_panel as pp, winutil, mix_dialog_util as mdu
    from harness import topbar_util
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        main_hwnd = session.hwnd
        target = None
        for t, c, r, h, lx, ly in pp.kids(session):
            if c == "Button" and not t.strip() and 180 <= lx <= 210 \
                    and 410 <= ly <= 430:
                target = r
                break
        cx, cy = (target[0] + target[2]) // 2, (target[1] + target[3]) // 2
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.3)
        winutil.real_click_screen(cx, cy)
        time.sleep(1.0)
        menus = topbar_util.wait_menu_popup(session.pid, timeout_s=3.0)
        print(f"{LOG} menu={menus}")
        if not menus:
            return 1
        hwnd = menus[0][4]
        hmenu = topbar_util.menu_hmenu(hwnd)
        print(f"{LOG} rows={[l for _i, l in m7.list_menu(hmenu)]}")
        hit = m7.click_menu_row(session, hwnd, hmenu, "Edit")
        print(f"{LOG} clicked Edit: {hit}")
        time.sleep(2.5)
        dlg = None
        for h, p in winutil.enum_windows():
            if p != session.pid or h == main_hwnd:
                continue
            if not winutil.user32.IsWindowVisible(h):
                continue
            r = winutil.window_rect(h)
            if (r[2] - r[0]) > 300 and (r[3] - r[1]) > 300:
                dlg = h
                print(f"{LOG} DLG hwnd=0x{h:x} cls={winutil.window_class(h)!r} "
                      f"title={winutil.window_title(h)!r} rect={r}")
        if not dlg:
            return 1
        cw, ch, bgra = winutil.capture_window(dlg)
        img = np.frombuffer(bgra, np.uint8).reshape(ch, cw, 4)[:, :, :3]
        ws = mdu.ocr_words_img(img, scale=3)
        print(f"{LOG} OCR={[(t, x, y) for t, x, y, ww, wh in ws][:80]}")
        CB = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        kids = []
        def cb(k, _l):
            kids.append(k); return True
        winutil.user32.EnumChildWindows(dlg, CB(cb), 0)
        for k in kids[:120]:
            try:
                c = winutil.window_class(k)
                t = winutil.window_title(k)
                r = winutil.window_rect(k)
                if c in ("Edit", "ComboBox", "Button", "Static", "wxWindowNR") \
                        and winutil.user32.IsWindowVisible(k):
                    print(f"{LOG}  kid {c!r} t={t!r} rect={r}")
            except Exception:
                pass
        winutil.close_window(dlg)
        time.sleep(1.0)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
