#!/usr/bin/env python3
# probe_276_ctrl5.py — reveal and click Motion ability tab, dump controls.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p276c5]"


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
        time.sleep(0.3)
        # Ctrl+Tab once makes the tab strip scroll to show right tabs
        mdu._send_keys([(0x11, False), (0x09, False),
                        (0x09, True), (0x11, True)])
        time.sleep(0.9)
        print(f"{LOG} topwords={[(wd, round(x), round(y)) for wd, x, y, ww, hh in words(pdlg) if 45 <= y <= 90]}")
        # click Motion ability word on tab row
        clicked = False
        wr = words(pdlg)
        for i, (wd, x, y, ww, hh) in enumerate(wr):
            if 45 <= y <= 90 and ("motion" in wd.lower()
                                  or (wd.strip() == "M")):
                # if token is just M, the next token may be ability
                tx, ty = x + ww // 2, y + hh // 2
                if wd.strip() == "M":
                    for wd2, x2, y2, ww2, hh2 in wr:
                        if abs(y2 - y) <= 5 and x2 > x and "ability" in wd2.lower():
                            tx = (x + x2 + ww2) // 2
                            break
                sx, sy = winutil.client_to_screen(pdlg, tx, ty)
                winutil.real_click_screen(sx, sy)
                time.sleep(1.5)
                print(f"{LOG} clicked Motion tab {wd!r} @({sx},{sy})")
                clicked = True
                break
        print(f"{LOG} clicked={clicked}")
        print(f"{LOG} motionrows={rows(pdlg)}")
        print(f"{LOG} motionedits={edits(pdlg)}")
        winutil.close_window(pdlg)
        time.sleep(1.5)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
