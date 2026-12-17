#!/usr/bin/env python3
# probe_283_prefs2.py — open Preferences via topbar dropdown menu and dump
# its tabs/labels (developer mode / experimental options?).
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p283p2]"
ART = HERE / "artifacts"


def main():
    import argparse
    import m7_common as m7
    from harness import winutil, export_util, mix_dialog_util as mdu, topbar_util
    from m3_common import add_common_args, boot_session
    import cv2
    import numpy as np

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_cube={m7.op_add_primitive(session, 'cube')}")
        time.sleep(1.0)
        menu = topbar_util.open_dropdown_menu(session)
        print(f"{LOG} dropdown menu={menu[:2] if menu else None}")
        if not menu:
            return 1
        rect, hwnd, hmenu = menu
        rows = [(x[0], x[1]) for x in topbar_util.menu_items(hmenu)]
        print(f"{LOG} rows={[(i, l) for i, l in rows]}")
        idx = next((i for i, l in rows if "preference" in l.lower()), None)
        print(f"{LOG} pref idx={idx}")
        if idx is None:
            topbar_util.close_menu_windows(session.pid)
            return 1
        # real click menu row
        ir = topbar_util.item_info(hmenu, idx)
        print(f"{LOG} item_info={ir}")
        mrect = m7._menu_item_rect(hwnd, hmenu, idx)
        print(f"{LOG} row rect={mrect}")
        if mrect:
            x = (mrect[0] + mrect[2]) // 2
            y = (mrect[1] + mrect[3]) // 2
            winutil.user32.SetCursorPos(x, y)
            time.sleep(0.2)
            winutil.real_click_screen(x, y)
            time.sleep(2.0)
        dlg = export_util.wait_toplevel(
            session.pid, lambda c, t, r: c == "#32770", timeout_s=8.0)
        print(f"{LOG} dlg={dlg}")
        if dlg:
            hwnd2, rect2 = dlg[3], dlg[2]
            time.sleep(0.8)
            kids = []
            for t, r, ch in export_util._children_texts(hwnd2):
                s = t.strip()
                if s:
                    kids.append((s[:100], r, winutil.window_class(ch)))
            print(f"{LOG} dlg rect={rect2} kids n={len(kids)}")
            for k in kids[:150]:
                print(f"{LOG} kid {k}")
            try:
                sw, sh, buf = winutil.screen_grab()
                img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                                   cv2.COLOR_BGRA2BGR)
                x0, y0, x1, y1 = rect2
                crop = img[max(0, y0):y1, max(0, x0):x1]
                ART.mkdir(parents=True, exist_ok=True)
                cv2.imwrite(str(ART / "p283_prefs2.png"), crop)
                print(f"{LOG} wrote p283_prefs2.png shape={crop.shape}")
                ws = mdu.ocr_words_img(crop, scale=2, psm=6)
                rr = {}
                for w, x, y, ww, hh in ws:
                    rr.setdefault(round(y / 10), []).append((w, x, y, ww, hh))
                for _k, v in sorted(rr.items()):
                    toks = sorted(v, key=lambda q: q[1])
                    print(f"{LOG} ocr {toks[0][2]}: "
                          f"{' '.join(t[0] for t in toks)!r}")
            except Exception as exc:  # noqa: BLE001
                print(f"{LOG} crop/ocr err {exc!r}")
            winutil.close_window(hwnd2)
            time.sleep(0.8)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
