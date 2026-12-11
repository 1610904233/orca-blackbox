#!/usr/bin/env python3
# probe_260_text.py — click Add Primitive > Text and dump the dialog/window
# structure (the Feishu #260 'text emboss' model entry). diag-only.
import ctypes
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe260text]"


def dump_children(hwnd):
    out = []
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(h, _lp):
        out.append(h)
        return True

    ctypes.windll.user32.EnumChildWindows(hwnd, CB(cb), 0)
    rows = []
    from harness import winutil
    for h in out:
        try:
            t = winutil.window_title(h)
            c = winutil.window_class(h)
            r = winutil.window_rect(h)
            rows.append((c, t, r))
        except Exception:
            pass
    return rows


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_240_arrange_plate as c240
    from harness import winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        menu = c240.open_plate_menu(session)
        sub = m7.click_menu_row(session, menu[0], menu[1],
                                "Add Primitive", nested=True)
        print(f"{LOG} Add Primitive submenu: {bool(sub)}")
        if not sub:
            return 1
        _i, (shwnd, shmenu) = sub
        hit = m7.click_menu_row(session, shwnd, shmenu, "Text")
        print(f"{LOG} clicked Text: {hit}")
        time.sleep(3.0)
        wins = []
        for hwnd, pid in winutil.enum_windows():
            if pid != session.pid:
                continue
            wins.append(hwnd)
            print(f"{LOG} WINDOW hwnd=0x{hwnd:x} class={winutil.window_class(hwnd)!r} "
                  f"title={winutil.window_title(hwnd)!r} rect={winutil.window_rect(hwnd)}")
            for c, t, r in dump_children(hwnd)[:40]:
                print(f"{LOG}   child {c!r} {t!r} {r}")
        time.sleep(1.0)
        print(f"{LOG} object_info={m7.object_info_text(session)!r}")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
