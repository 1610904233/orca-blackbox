#!/usr/bin/env python3
# probe_276_ctrl4.py — cycle Printer settings tabs with Ctrl+Tab to Motion ability.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p276c4]"


def words(hwnd):
    import numpy as np
    from harness import winutil, mix_dialog_util as mdu
    w, h, bgra = winutil.capture_window(hwnd)
    img = np.frombuffer(bgra, np.uint8).reshape(h, w, 4)[:, :, :3]
    return mdu.ocr_words_img(img, scale=3)


def rows(hwnd):
    rr = {}
    for wd, x, y, ww, hh in words(hwnd):
        rr.setdefault(round(y / 10), []).append((wd, x, y, ww, hh))
    out = []
    for key in sorted(rr):
        toks = sorted(rr[key], key=lambda t: t[1])
        out.append((toks[0][2] + toks[0][4] // 2,
                    round(toks[0][1]), " ".join(t[0] for t in toks)))
    return out


def edits(hwnd):
    from harness import winutil, mix_dialog_util as mdu
    import material_settings_util as M
    ox, oy = winutil.client_to_screen(hwnd, 0, 0)
    out = []
    for k in M.all_children(hwnd):
        if winutil.window_class(k) != "Edit":
            continue
        r = winutil.window_rect(k)
        out.append(((r[1] + r[3]) // 2 - oy, r[0] - ox,
                    mdu.edit_value(k)))
    return sorted(out)


def main():
    import argparse
    import m7_common as m7
    import m8x_265_overhang_fan_curl_combo as c265
    from harness import mixing_util, winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add={c265.add_model(session)}")
        time.sleep(1.5)
        winutil.real_click_screen(383, 158)
        time.sleep(1.8)
        tops = list(mixing_util.toplevel(session.pid))
        pdlg = next((h for c, t, r, h in tops
                     if c == "#32770"
                     and "printer settings" in (t or "").lower()), None)
        print(f"{LOG} pdlg={pdlg}")
        if not pdlg:
            return 1
        winutil.force_set_foreground(pdlg)
        time.sleep(0.4)
        for i in range(12):
            mdu._send_keys([(0x11, False), (0x09, False),
                            (0x09, True), (0x11, True)])
            time.sleep(0.9)
            rs = rows(pdlg)
            head = [r for r in rs if 95 <= r[0] <= 200][:3]
            print(f"{LOG} tab{i} rows={rs[:18]}")
            if any("speed" in t.lower() or "motion" in t.lower()
                   or "velocity" in t.lower() for _y, _x, t in rs):
                print(f"{LOG} TAB{i} FULLROWS={rs}")
                print(f"{LOG} TAB{i} EDITS={edits(pdlg)}")
                import numpy as np
                import cv2
                w, h, bgra = winutil.capture_window(pdlg)
                img = np.frombuffer(bgra, np.uint8).reshape(h, w, 4)[:, :, :3]
                p = HERE / "artifacts" / f"probe276_printer_tab{i}.png"
                cv2.imwrite(str(p), img)
                print(f"{LOG} wrote {p}")
                break
        winutil.close_window(pdlg)
        time.sleep(1.5)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
