#!/usr/bin/env python3
# probe_276_ctrl.py — dump Material settings + Printer settings dialogs for
# filament_max_volumetric_speed and machine_max_speed_x controls.
import ctypes
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p276ctrl]"


def capture_words(hwnd):
    import numpy as np
    from harness import winutil, mix_dialog_util as mdu
    w, h, bgra = winutil.capture_window(hwnd)
    img = np.frombuffer(bgra, np.uint8).reshape(h, w, 4)[:, :, :3]
    return mdu.ocr_words_img(img, scale=3)


def dump_words(hwnd, tag, filt=None):
    words = capture_words(hwnd)
    rows = {}
    for w, x, y, ww, hh in words:
        rows.setdefault(round(y / 10), []).append((w, x, y, ww, hh))
    out = []
    for key in sorted(rows):
        toks = sorted(rows[key], key=lambda t: t[1])
        txt = " ".join(t[0] for t in toks)
        if filt is None or any(q in txt.lower() for q in filt):
            out.append((toks[0][2] + toks[0][4] // 2,
                        round(toks[0][1]), txt))
    print(f"{LOG} {tag} rows={out}")


def dump_controls(hwnd, tag):
    from harness import winutil
    import material_settings_util as M
    ox, oy = winutil.client_to_screen(hwnd, 0, 0)
    for k in M.all_children(hwnd):
        cls = winutil.window_class(k)
        if cls not in ("Edit", "ComboBox", "Button"):
            continue
        r = winutil.window_rect(k)
        txt = winutil.window_title(k)
        if cls == "Edit":
            print(f"{LOG} {tag} EDIT {r} val={txt!r}")
        elif cls == "ComboBox" and txt.strip():
            print(f"{LOG} {tag} COMBO {r} val={txt!r}")


def main():
    import argparse
    import m7_common as m7
    import m8x_265_overhang_fan_curl_combo as c265
    from harness import mixing_util, process_panel as pp, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_autodesk={c265.add_model(session)}")
        time.sleep(1.5)
        import material_settings_util as M
        dlg = M.open_dialog(session)
        print(f"{LOG} material_dlg={dlg}")
        if dlg:
            dump_words(dlg, "mat_all")
            dump_controls(dlg, "mat")
            for step in range(1, 7):
                M.wheel_dialog(dlg, 3, -120)
                time.sleep(0.5)
                dump_words(dlg, f"mat_scroll{step}")
                dump_words(dlg, f"mat_flow{step}",
                           ["volum", "flow", "speed", "max"])
            M.wheel_dialog(dlg, 60, 120)
            time.sleep(0.6)
            # click Cooling tab then back? try find all tab labels already
            winutil.close_window(dlg)
            time.sleep(1.5)
        # printer settings pencil
        winutil.real_click_screen(383, 158)
        time.sleep(1.8)
        tops = list(mixing_util.toplevel(session.pid))
        print(f"{LOG} tops={[(c, t, r) for c, t, r, _h in tops]}")
        pdlg = next((h for c, t, r, h in tops
                     if c == "#32770"
                     and "printer settings" in (t or "").lower()), None)
        print(f"{LOG} printer_dlg={pdlg}")
        if pdlg:
            dump_words(pdlg, "printer_all")
            dump_words(pdlg, "printer_speed",
                       ["speed", "max", "machine", "x", "velocity"])
            dump_controls(pdlg, "printer")
            winutil.close_window(pdlg)
            time.sleep(1.5)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
