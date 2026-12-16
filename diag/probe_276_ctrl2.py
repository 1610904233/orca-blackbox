#!/usr/bin/env python3
# probe_276_ctrl2.py — material Advanced + printer Motion ability dumps.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p276c2]"


def dump_words(hwnd, tag, filt=None):
    import numpy as np
    from harness import winutil, mix_dialog_util as mdu
    w, h, bgra = winutil.capture_window(hwnd)
    img = np.frombuffer(bgra, np.uint8).reshape(h, w, 4)[:, :, :3]
    words = mdu.ocr_words_img(img, scale=3)
    rows = {}
    for wd, x, y, ww, hh in words:
        rows.setdefault(round(y / 10), []).append((wd, x, y, ww, hh))
    out = []
    for key in sorted(rows):
        toks = sorted(rows[key], key=lambda t: t[1])
        txt = " ".join(t[0] for t in toks)
        if filt is None or any(q in txt.lower() for q in filt):
            out.append((toks[0][2] + toks[0][4] // 2,
                        round(toks[0][1]), txt))
    print(f"{LOG} {tag} rows={out}")
    return words


def click_word(hwnd, target):
    from harness import winutil, mix_dialog_util as mdu
    w, h, bgra = winutil.capture_window(hwnd)
    import numpy as np
    img = np.frombuffer(bgra, np.uint8).reshape(h, w, 4)[:, :, :3]
    for wd, x, y, ww, hh in mdu.ocr_words_img(img, scale=3):
        if target.lower() in wd.lower():
            sx, sy = winutil.client_to_screen(hwnd, x + ww // 2, y + hh // 2)
            winutil.real_click_screen(sx, sy)
            time.sleep(1.5)
            print(f"{LOG} clicked {target!r} in {wd!r} @({sx},{sy})")
            return True
    print(f"{LOG} word {target!r} not found")
    return False


def dump_edits(hwnd, tag):
    from harness import winutil
    import material_settings_util as M
    ox, oy = winutil.client_to_screen(hwnd, 0, 0)
    for k in M.all_children(hwnd):
        if winutil.window_class(k) != "Edit":
            continue
        r = winutil.window_rect(k)
        print(f"{LOG} {tag} EDIT client_y={(r[1]+r[3])//2-oy} "
              f"rect={r} val={winutil.window_title(k)!r}")


def main():
    import argparse
    import m7_common as m7
    import m8x_265_overhang_fan_curl_combo as c265
    from harness import mixing_util, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add={c265.add_model(session)}")
        time.sleep(1.5)
        import material_settings_util as M
        dlg = M.open_dialog(session)
        print(f"{LOG} mat_dlg={dlg}")
        if dlg:
            dump_words(dlg, "mat_init", ["volum", "max", "advanced"])
            print(f"{LOG} click_adv={M.click_advanced_right(session, dlg)}")
            dump_words(dlg, "mat_adv_all")
            dump_words(dlg, "mat_adv_flow",
                       ["volum", "max", "flow", "speed"])
            dump_edits(dlg, "mat_adv")
            for step in range(1, 4):
                M.wheel_dialog(dlg, 3, -120)
                dump_words(dlg, f"mat_adv_s{step}",
                           ["volum", "max", "flow", "speed"])
            winutil.close_window(dlg)
            time.sleep(1.5)
        winutil.real_click_screen(383, 158)
        time.sleep(1.8)
        tops = list(mixing_util.toplevel(session.pid))
        pdlg = next((h for c, t, r, h in tops
                     if c == "#32770"
                     and "printer settings" in (t or "").lower()), None)
        print(f"{LOG} printer_dlg={pdlg}")
        if pdlg:
            print(f"{LOG} click_motion={click_word(pdlg, 'Motion')}")
            dump_words(pdlg, "printer_motion_all")
            dump_words(pdlg, "printer_motion_speed",
                       ["max", "speed", "x", "y", "z", "motion"])
            dump_edits(pdlg, "printer_motion")
            winutil.close_window(pdlg)
            time.sleep(1.5)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
