#!/usr/bin/env python3
# probe_288_calib2.py — register a Gradient mix, inspect sidebar entries,
# Multimaterial process rows at bottom, and paint palette tiles.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p288b]"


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
    import m8x_193
    from harness import mix_dialog_util as mdu, mixing_util
    from harness import process_panel as pp, import_util
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={c286.add_benchy(session)}")
        time.sleep(1.5)
        print(f"{LOG} slots={c286.ensure_two_filaments(session)}")
        time.sleep(1.0)
        # create Gradient mix via Add Mix (+)
        import_util.hide_dim_overlays()
        dlg = mdu.open_add_mix_dialog(session)
        print(f"{LOG} add_mix dlg={hex(dlg) if dlg else None}")
        ok_created = False
        if dlg:
            print(f"{LOG} grad click={mdu.click_tab(session, dlg, 'Gradient')} "
                  f"active={mdu.active_tab(dlg)}")
            time.sleep(1.0)
            print(f"{LOG} ok_enabled={mdu.ok_enabled(dlg)} "
                  f"combos={[(c[0], c[1]) for c in mdu.filament_combos(dlg)]}")
            mdu.click_button(session, dlg, "OK")
            time.sleep(2.5)
            ok_created = mdu.find_mix_dialog(session.pid, timeout_s=3.0) is None
            print(f"{LOG} gradient created={ok_created}")
        ents = mdu.mix_entry_labels(session)
        print(f"{LOG} sidebar entries={[(t, r) for t, r, _h in ents]}")
        # enable advanced, open Multimaterial, scroll to bottom
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        sw = pp.advanced_switch(session)
        print(f"{LOG} adv sw={sw} on={pp.advanced_on(session)}")
        if sw:
            click_rect(sw[0])
            time.sleep(1.0)
            print(f"{LOG} adv on after={pp.advanced_on(session)}")
        print(f"{LOG} tab mm={pp.click_tab(session, 'Multimaterial', 'tower')}")
        time.sleep(1.0)
        vp = pp.options_viewport(session)
        if vp:
            pp.wheel_viewport(session, vp, 60, delta=-120)
            time.sleep(1.2)
        # a couple more down steps and dump rows
        for k in range(3):
            rows = ocr_rows(session)
            print(f"{LOG} mm bottom[{k}] rows={rows}")
            vp = pp.options_viewport(session)
            if vp:
                pp.wheel_viewport(session, vp, 6, delta=-120)
                time.sleep(0.8)
        # tab Others bottom rows search
        print(f"{LOG} tab others={pp.click_tab(session, 'Others', 'skirt')}")
        vp = pp.options_viewport(session)
        if vp:
            pp.wheel_viewport(session, vp, 60, delta=-120)
            time.sleep(1.0)
        print(f"{LOG} others bottom rows={ocr_rows(session)}")
        # paint palette check
        print(f"{LOG} tab prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.0)
        pt = m7.select_object_strict(session)
        print(f"{LOG} selected pt={pt}")
        pal_ok, px = m8x_193.open_paint_gizmo(session)
        print(f"{LOG} pal_ok={pal_ok} px={px}")
        if pal_ok:
            tiles = m8x_193.palette_tile_points(session)
            print(f"{LOG} palette tiles={tiles}")
            for i, tpt in enumerate(tiles):
                print(f"{LOG} tile[{i}] {tpt} rgb={m8x_193.region_rgb(session, tpt)}")
            m8x_193.close_paint_gizmo(session, px)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
