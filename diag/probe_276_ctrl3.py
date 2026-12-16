#!/usr/bin/env python3
# probe_276_ctrl3.py — deep dump of material Advanced volumetric field and
# printer Motion ability tab.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p276c3]"
ART = HERE / "artifacts"


def save_png(hwnd, name):
    import numpy as np
    import cv2
    from harness import winutil
    w, h, bgra = winutil.capture_window(hwnd)
    img = np.frombuffer(bgra, np.uint8).reshape(h, w, 4)[:, :, :3]
    p = ART / name
    cv2.imwrite(str(p), img)
    print(f"{LOG} wrote {p} {w}x{h}")


def words(hwnd):
    import numpy as np
    from harness import winutil, mix_dialog_util as mdu
    w, h, bgra = winutil.capture_window(hwnd)
    img = np.frombuffer(bgra, np.uint8).reshape(h, w, 4)[:, :, :3]
    return mdu.ocr_words_img(img, scale=3)


def rows(hwnd):
    wr = words(hwnd)
    rr = {}
    for wd, x, y, ww, hh in wr:
        rr.setdefault(round(y / 10), []).append((wd, x, y, ww, hh))
    out = []
    for key in sorted(rr):
        toks = sorted(rr[key], key=lambda t: t[1])
        out.append((toks[0][2] + toks[0][4] // 2,
                    round(toks[0][1]), " ".join(t[0] for t in toks)))
    return out


def raw_words(hwnd, y0, y1):
    return [(wd, round(x), round(y), round(ww), round(hh))
            for wd, x, y, ww, hh in words(hwnd) if y0 <= y <= y1]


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


def click_word_xy(hwnd, needle, y0=None, y1=None):
    from harness import winutil
    for wd, x, y, ww, hh in words(hwnd):
        if needle.lower() in wd.lower() and (y0 is None or y0 <= y <= y1):
            sx, sy = winutil.client_to_screen(hwnd, x + ww // 2, y + hh // 2)
            winutil.real_click_screen(sx, sy)
            time.sleep(1.5)
            print(f"{LOG} clicked {needle!r} word={wd!r} @({sx},{sy})")
            return True
    print(f"{LOG} word {needle!r} not found y={y0}..{y1}")
    return False


def main():
    import argparse
    import m7_common as m7
    import m8x_265_overhang_fan_curl_combo as c265
    from harness import mixing_util, winutil
    from m3_common import add_common_args, boot_session
    import material_settings_util as M

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add={c265.add_model(session)}")
        time.sleep(1.5)
        dlg = M.open_dialog(session)
        print(f"{LOG} mat_dlg={dlg}")
        if dlg:
            M.click_advanced_right(session, dlg)
            for k in range(1, 7):
                M.wheel_dialog(dlg, 3, -120)
                time.sleep(0.3)
                if k == 6:
                    print(f"{LOG} mat_bottom rows={rows(dlg)}")
                    print(f"{LOG} mat_bottom words_vol="
                          f"{raw_words(dlg, 0, 1200)}")
                    print(f"{LOG} mat_bottom edits={edits(dlg)}")
                    save_png(dlg, "probe276_mat_bottom.png")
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
            save_png(pdlg, "probe276_printer_basic.png")
            print(f"{LOG} printer_tabwords={raw_words(pdlg, 40, 90)}")
            okadv = click_word_xy(pdlg, "Advanced", 300, 450)
            print(f"{LOG} adv_click={okadv}")
            print(f"{LOG} printer_after_adv rows={rows(pdlg)}")
            print(f"{LOG} printer_tabwords2={raw_words(pdlg, 40, 90)}")
            # try click tab by x near right end of tab row if Motion not OCR'd
            wr = raw_words(pdlg, 45, 85)
            print(f"{LOG} tabraw={wr}")
            winutil.close_window(pdlg)
            time.sleep(1.5)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
