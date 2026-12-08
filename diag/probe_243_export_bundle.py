#!/usr/bin/env python3
# probe_243_export_bundle.py — probe the 2.5.0 "File -> Export -> Export Preset
# Bundle..." dialog: dump toplevels/children/screenshots. Not a baseline case.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe237]"


def main() -> int:
    import argparse

    import cv2
    import numpy as np

    import m7_common as m7
    from harness import export_util, topbar_util, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        time.sleep(2.0)
        menu = topbar_util.open_file_menu(session)
        if not menu:
            print(f"{LOG} no file menu")
            return 1
        mrect, mhwnd, mhmenu = menu
        items = m7.list_menu(mhmenu)
        print(f"{LOG} file items: {[l for _i, l in items]}")
        idx = topbar_util.find_item(mhmenu, "export")
        if idx is None:
            print(f"{LOG} no Export row")
            return 1
        topbar_util.hover_row(mrect, len(items), idx)
        sub = topbar_util.wait_submenu(session.pid, {mhwnd}, timeout_s=5.0)
        if not sub:
            print(f"{LOG} no export submenu")
            return 1
        srect, shmenu = sub[0], sub[2]
        sub_items = m7.list_menu(shmenu)
        print(f"{LOG} export items: {[l for _i, l in sub_items]}")
        row = next((i for i, l in sub_items
                    if "preset" in l.lower() or "bundle" in l.lower()), None)
        print(f"{LOG} bundle row={row}")
        if row is None:
            return 1
        cx = (srect[0] + srect[2]) // 2
        for yy in topbar_util.submenu_row_candidates(srect, len(sub_items), row):
            print(f"{LOG} click candidate ({cx},{yy})")
            winutil.user32.SetCursorPos(cx, yy)
            time.sleep(0.2)
            winutil.real_click_screen(cx, yy)
            time.sleep(2.5)
            tops = list(m7._visible_toplevels(session.pid))
            print(f"{LOG} tops: {[(c, t, r) for c, t, r, _h in tops]}")
            extra = [x for x in tops if x[3] != session.hwnd
                     and (x[2][2] - x[2][0]) > 200
                     and (x[2][3] - x[2][1]) > 120]
            if extra:
                break
        time.sleep(1.0)
        for cls, title, rect, hwnd in m7._visible_toplevels(session.pid):
            print(f"{LOG} TOP cls={cls!r} title={title!r} rect={rect} hwnd={hwnd:#x}")
            if hwnd == session.hwnd:
                continue
            for text, rr, ch in export_util._children_texts(hwnd):
                print(f"{LOG}   CHILD text={text!r} "
                      f"cls={winutil.window_class(ch)!r} rect={rr} hwnd={ch:#x}")
            try:
                w, h, bgra = winutil.capture_window(hwnd)
                img = np.frombuffer(bgra, np.uint8).reshape(h, w, 4)[:, :, :3]
                p = HERE / "artifacts" / f"probe237_{hwnd:x}.png"
                cv2.imwrite(str(p), img)
                print(f"{LOG} saved {p} {w}x{h}")
            except Exception as exc:                           # noqa: BLE001
                print(f"{LOG} capture error {exc!r}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
