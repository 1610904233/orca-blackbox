#!/usr/bin/env python3
# probe_283_prefs.py — open Preferences dialog and dump tabs/labels to find
# developer/experimental option gating 'No sparse layers (beta)'.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p283prefs]"
ART = HERE / "artifacts"


def main():
    import argparse
    import m7_common as m7
    from harness import winutil, export_util, mix_dialog_util as mdu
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
        ok, dlg = m7.file_menu_dispatch(
            session, "Preferences", expect_dialog=True, timeout_s=10.0)
        print(f"{LOG} dispatch ok={ok} dlg={dlg}")
        if not dlg:
            return 1
        hwnd = dlg[3]
        rect = dlg[2]
        time.sleep(1.0)
        kids = []
        for t, r, ch in export_util._children_texts(hwnd):
            s = t.strip()
            if s:
                kids.append((s[:80], r, winutil.window_class(ch)))
        print(f"{LOG} dlg rect={rect} kids n={len(kids)}")
        for k in kids[:120]:
            print(f"{LOG} kid {k}")
        # screenshot dialog via screen grab crop
        try:
            sw, sh, buf = winutil.screen_grab()
            img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                               cv2.COLOR_BGRA2BGR)
            x0, y0, x1, y1 = rect
            crop = img[max(0, y0):y1, max(0, x0):x1]
            ART.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(ART / "p283_prefs.png"), crop)
            print(f"{LOG} wrote p283_prefs.png size={crop.shape}")
            ws = mdu.ocr_words_img(crop, scale=2, psm=6)
            rows = {}
            for w, x, y, ww, hh in ws:
                rows.setdefault(round(y / 10), []).append((w, x, y, ww, hh))
            for _k, v in sorted(rows.items()):
                toks = sorted(v, key=lambda q: q[1])
                print(f"{LOG} ocr {toks[0][2]}: "
                      f"{' '.join(t[0] for t in toks)!r}")
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} crop/ocr err {exc!r}")
        winutil.close_window(hwnd)
        time.sleep(1.0)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
