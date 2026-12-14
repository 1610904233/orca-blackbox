#!/usr/bin/env python3
# probe_265_filament.py — find the Filament settings entry (gear) and dump
# the opened panel's tabs/rows (Cooling / overhang fan). diag-only.
import ctypes
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe265]"


def dump_windows(pid):
    import numpy as np
    from harness import winutil, mix_dialog_util as mdu
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    for h, p in winutil.enum_windows():
        if p != pid:
            continue
        cls = winutil.window_class(h)
        title = winutil.window_title(h)
        r = winutil.window_rect(h)
        vis = winutil.user32.IsWindowVisible(h)
        print(f"{LOG} WIN hwnd=0x{h:x} cls={cls!r} title={title!r} "
              f"rect={r} visible={vis}")
        if not vis or (r[2] - r[0]) < 50:
            continue
        kids = []
        def cb(k, _l):
            kids.append(k); return True
        winutil.user32.EnumChildWindows(h, CB(cb), 0)
        for k in kids[:80]:
            try:
                kc = winutil.window_class(k)
                kt = winutil.window_title(k)
                kr = winutil.window_rect(k)
                kv = winutil.user32.IsWindowVisible(k)
                if kt.strip() or kc in ("Edit", "ComboBox", "Button"):
                    print(f"{LOG}   kid {kc!r} {kt!r} {kr} vis={kv}")
            except Exception:
                pass


def main() -> int:
    import argparse

    import m7_common as m7
    from harness import process_panel as pp, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        # click the gear next to the Filaments header (client ~ (390, 381))
        f = pp.frect(session)
        print(f"{LOG} frame={f}")
        for cx, cy in ((390, 381), (408, 381), (370, 381)):
            sx, sy = m7.client(session, cx, cy)
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.2)
            winutil.real_click_screen(sx, sy)
            time.sleep(2.0)
            # any new dialog?
            wins = [h for h, p in winutil.enum_windows()
                    if p == session.pid and winutil.user32.IsWindowVisible(h)
                    and (winutil.window_rect(h)[2] - winutil.window_rect(h)[0])
                    > 200 and "snapmaker orca" not in
                    winutil.window_title(h).lower()]
            print(f"{LOG} click ({cx},{cy}) new_windows="
                  f"{[(hex(h), winutil.window_class(h), winutil.window_title(h)) for h in wins]}")
            if wins:
                break
        dump_windows(session.pid)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
