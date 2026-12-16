#!/usr/bin/env python3
# probe_275_ctrl.py — dump Speed page Jerk(XY) controls on Cylinder.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p275ctrl]"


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


def dump_rows(session, tag):
    from harness import process_panel as pp
    words = pp.ocr_band(session)
    rows = {}
    for w, x, y, ww, hh in words:
        rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
    out = []
    for _key, v in sorted(rows.items()):
        toks = sorted(v, key=lambda q: q[1])
        out.append((toks[0][2] + toks[0][4] // 2,
                    " ".join(t[0] for t in toks)))
    print(f"{LOG} {tag} rows={out}")


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session
    import m8x_240_arrange_plate as c240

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
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        import m8x_266_wall_loops_thin_wall_combo as c266
        print(f"{LOG} strength={c266.open_strength_page(session)}")
        tab = pp.click_tab(session, "Speed", "first layer")
        print(f"{LOG} speed_tab={tab}")
        if not tab:
            return 1
        pp.neutralize_focus(session)
        vp = speed_viewport(session)
        print(f"{LOG} vp={vp}")
        if vp:
            pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
            time.sleep(0.8)
        for k in range(24):
            words = pp.ocr_band(session)
            rows = {}
            for w, x, y, ww, hh in words:
                rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
            out = []
            for _key, v in sorted(rows.items()):
                toks = sorted(v, key=lambda q: q[1])
                out.append((toks[0][2] + toks[0][4] // 2,
                            " ".join(t[0] for t in toks)))
            print(f"{LOG} band{k} rows={out}")
            if vp:
                pp.wheel_viewport(session, vp, 1, delta=-120)
                time.sleep(0.35)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
