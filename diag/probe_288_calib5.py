#!/usr/bin/env python3
# probe_288_calib5.py — enable 'Subdivide all mix layers' and see if more
# mixing options (cadence heights / bias / gradient mode) become visible.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p288e]"


def ocr_rows(session):
    from harness import process_panel as pp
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
    out = []
    for cy, v in groups:
        toks = sorted(v, key=lambda q: q[1])
        out.append((int(cy), " ".join(t[0] for t in toks)))
    return out


def click_rect(rect):
    from harness import winutil
    x, y = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
    winutil.user32.SetCursorPos(x, y)
    time.sleep(0.2)
    winutil.real_click_screen(x, y)
    time.sleep(1.0)


def main():
    import argparse
    import m7_common as m7
    import m8x_286_flush_destination_combo as c286
    import m8x_238_export_gcode_gate as c238
    import m8x_279_support_filament_combo as c279
    from harness import mix_dialog_util as mdu, import_util
    from harness import process_panel as pp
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
        print(f"{LOG} entries={[(a, b) for a, b, _ in mdu.mix_entry_labels(session)]}")
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        sw = pp.advanced_switch(session)
        if sw:
            click_rect(sw[0])
            time.sleep(1.2)
        print(f"{LOG} tab mm={pp.click_tab(session, 'Multimaterial', 'tower')}")
        time.sleep(1.0)
        # toggle Subdivide all mix layers
        y, txt = c279.find_row(session, lambda t: "subdivide all mix" in t,
                               max_down=40)
        print(f"{LOG} subdivide row y={y} txt={txt!r}")
        toggled = False
        if y is not None:
            for dy in (0, 10, -10):
                cbs = pp.row_checkboxes(session, y + dy)
                if cbs:
                    r, h = cbs[0]
                    before = pp.checked_state(session, r)
                    print(f"{LOG} subdivide cb before={before:.2f}")
                    if before <= pp.CHECKED_FRACTION:
                        pp.real_click(r)
                        time.sleep(1.5)
                    after = pp.checked_state(session, r)
                    print(f"{LOG} subdivide cb after={after:.2f}")
                    toggled = after > pp.CHECKED_FRACTION
                    break
        print(f"{LOG} toggled={toggled}")
        vp = pp.options_viewport(session)
        if vp:
            pp.wheel_viewport(session, vp, 80, delta=-120)
            time.sleep(1.2)
        print(f"{LOG} mm bottom rows={ocr_rows(session)}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
