#!/usr/bin/env python3
# probe_288_calib16.py — screenshot Multimaterial page bottom after mix +
# advanced, verify scroll position and rows.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p288p]"
ART = HERE / "artifacts"


def screen_shot(name):
    import cv2
    import numpy as np
    from harness import winutil
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    cv2.imwrite(str(ART / name), img)
    print(f"{LOG} shot {name}")


def main():
    import argparse
    import m7_common as m7
    import m8x_286_flush_destination_combo as c286
    import m8x_238_export_gcode_gate as c238
    from harness import mix_dialog_util as mdu, import_util, process_panel as pp, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        c286.add_benchy(session)
        time.sleep(1.5)
        c286.ensure_two_filaments(session)
        time.sleep(1.0)
        import_util.hide_dim_overlays()
        dlg = mdu.open_add_mix_dialog(session)
        if dlg:
            mdu.click_tab(session, dlg, "Gradient")
            time.sleep(0.8)
            mdu.click_button(session, dlg, "OK")
            time.sleep(2.0)
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        sw = pp.advanced_switch(session)
        print(f"{LOG} sw={sw} on={pp.advanced_on(session)}")
        if sw:
            r = sw[0]
            cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
            winutil.user32.SetCursorPos(cx, cy)
            time.sleep(0.2)
            winutil.real_click_screen(cx, cy)
            time.sleep(1.5)
        print(f"{LOG} on after={pp.advanced_on(session)}")
        print(f"{LOG} tab mm={pp.click_tab(session, 'Multimaterial', 'tower')}")
        time.sleep(1.0)
        screen_shot("p288_mm_top.png")
        pp.neutralize_focus(session)
        vp = pp.options_viewport(session)
        print(f"{LOG} vp={vp}")
        if vp:
            pp.wheel_viewport(session, vp, 80, delta=-120)
            time.sleep(1.5)
        screen_shot("p288_mm_bottom.png")
        items = sorted(pp.ocr_band(session), key=lambda q: q[2] + q[4] / 2)
        groups = []
        for w, x, y, ww, hh in items:
            cy = y + hh / 2
            if groups and abs(cy - groups[-1][0]) <= 9:
                groups[-1][1].append((w, x, y, ww, hh))
                groups[-1][0] = sum(t[2] + t[4] / 2
                                    for t in groups[-1][1]) / len(groups[-1][1])
            else:
                groups.append([cy, [(w, x, y, ww, hh)]])
        rows = []
        for cy, v in groups:
            toks = sorted(v, key=lambda q: q[1])
            rows.append((int(cy), " ".join(t[0] for t in toks)))
        print(f"{LOG} rows={rows}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
