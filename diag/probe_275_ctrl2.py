#!/usr/bin/env python3
# probe_275_ctrl2.py — full-panel OCR/window dump of bottom Speed page Jerk(XY).
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p275ctrl2]"


def speed_viewport(session):
    from harness import process_panel as pp
    vp = pp.options_viewport(session)
    if vp:
        return vp
    cands = [(r, h) for t, c, r, h, lx, ly in pp.kids(session)
             if c == "wxWindowNR" and t.strip() == "panel"
             and 380 <= (r[2] - r[0]) <= 440
             and 50 <= (r[3] - r[1]) <= 600 and lx < 430]
    return max(cands, key=lambda rh: rh[0][1]) if cands else None


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_240_arrange_plate as c240
    from harness import process_panel as pp, mix_dialog_util as mdu, export_util
    from harness.anchors import capture_bgr
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        menu = c240.open_plate_menu(session)
        ok = False
        if menu:
            sub = m7.click_menu_row(session, menu[0], menu[1],
                                    "Add Primitive", nested=True)
            if sub:
                _i, (shwnd, shmenu) = sub
                ok = m7.click_menu_row(session, shwnd, shmenu,
                                       "Cylinder") is not None
            m7.dismiss_menus(session)
        print(f"{LOG} add_cyl={ok}")
        time.sleep(2.0)
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        import m8x_266_wall_loops_thin_wall_combo as c266
        print(f"{LOG} strength={c266.open_strength_page(session)}")
        tab = pp.click_tab(session, "Speed", "first layer")
        print(f"{LOG} speed_tab={tab}")
        pp.neutralize_focus(session)
        vp = speed_viewport(session)
        if vp:
            pp.wheel_viewport(session, vp, 40, delta=-120)
            time.sleep(0.8)
        # full left panel OCR crop
        img = capture_bgr(session)
        crop = img[650:1045, 0:430]
        for psm in (6, 11):
            ws = mdu.ocr_words_img(crop, scale=3, psm=psm)
            print(f"{LOG} FULLOCR psm{psm}="
                  f"{[(w[0], w[1], w[2] + 650, w[3], w[4]) for w in ws]}")
        # tree children in panel region
        rows = export_util._children_texts(session.hwnd)
        for t, r, h in rows:
            if r[1] >= 640 and r[3] <= 1045 and (t.strip() or True):
                if r[2] - r[0] > 5:
                    print(f"{LOG} CHILD {r} {t!r}")
        # visible edits bottom
        eds = []
        for t, c, r, h, lx, ly in pp.kids(session):
            if c == "Edit" and pp.user32.IsWindowVisible(h):
                w, hh = r[2] - r[0], r[3] - r[1]
                if 30 <= w <= 160 and 10 <= hh <= 30 and 120 <= lx <= 380:
                    eds.append((round(ly), lx, round(w), round(hh),
                                mdu.edit_value(h)))
        print(f"{LOG} EDITS={eds[-25:]}")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
