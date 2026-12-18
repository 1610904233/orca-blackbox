#!/usr/bin/env python3
# probe_286_calib5.py — after setting Flush into this object (which clears
# the painted colors), try repainting and re-slicing; also print objective
# G-code delta for flush destinations.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p286e]"


def brief(tag, path):
    import probe_286_calib as p286
    a = p286.parse_stats(path.read_text(errors="replace"))
    totals = {}
    for t, d in a["type_tool"].items():
        if t == "Prime tower":
            continue
        for k, v in d.items():
            totals[str(k)] = round(totals.get(k, 0.0) + v, 1)
    print(f"{LOG} {tag} flush="
          f"{ {k: a['echo'].get(k) for k in ('flush_into_infill','flush_into_objects','flush_into_support','prime_volume')} } "
          f"used={a['used']} post={a['post_n']} tower_vol={a['tower_vol']} "
          f"tower_sec={a['tower_sec']} len_by_tool={totals}")
    return a


def main():
    import argparse
    import m7_common as m7
    import m8x_193
    import m8x_283_wipe_tower_combo as t283
    import m8x_285_ooze_prevention_combo as t285
    import m8x_238_export_gcode_gate as c238
    import probe_283_calib as c283
    import probe_286_calib as p286
    import probe_286_calib2 as p286b
    from harness import process_panel as pp, winutil
    from m3_common import add_common_args, boot_session
    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    w = Path(args.datadir).parent
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add={t283.add_benchy(session)}")
        time.sleep(1.5)
        print(f"{LOG} slots={t285.ensure_two_filaments(session)}")
        pt = m7.select_object_strict(session)
        print(f"{LOG} pt={pt}")
        pal_ok, px = m8x_193.open_paint_gizmo(session) if pt else (False, None)
        print(f"{LOG} pal={pal_ok}")
        if pal_ok:
            tiles = m8x_193.palette_tile_points(session)
            target = (174, 193, 0)
            best = None
            for tpt in tiles:
                col = m8x_193.region_rgb(session, tpt, r=3)
                d = m8x_193.rgb_dist(col, target) if col else 1e9
                if best is None or d < best[1]:
                    best = (tpt, d)
            blob = m8x_193.blob_at(session, pt)
            print(f"{LOG} blob={blob} best={best}")
            if best:
                t283.paint_serpentine(session, blob, best[0])
            m8x_193.close_paint_gizmo(session, px)
            time.sleep(1.0)
        g0 = w / "probe286e_0.gcode"
        g1 = w / "probe286e_1.gcode"
        g2 = w / "probe286e_2.gcode"
        if c283.slice_export(session, g0, "s0"):
            brief("s0_painted", g0)
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        pp.ensure_advanced(session, want=True)
        pp.click_tab(session, "Multimaterial", "tower")
        time.sleep(0.8)
        c283.set_checkbox(session, lambda t: "flush" in t and "infill" in t,
                          True, "flush_infill")
        c283.set_float_row(session, lambda t: "prime volume" in t, "40",
                           "prime_volume")
        time.sleep(0.8)
        print(f"{LOG} scope={p286.click_scope(session, 'Objects')}")
        # click 3DBenchy tree row between Plate1 (~y544) and Outside (~y588)
        winutil.user32.SetCursorPos(70, 566)
        time.sleep(0.25)
        winutil.real_click_screen(70, 566)
        time.sleep(1.0)
        print(f"{LOG} tree click selected={m7.object_selected(session)}")
        print(f"{LOG} objtab={p286b.click_obj_mm_tab(session)}")
        time.sleep(0.8)
        ok_ob, b_ob, a_ob, t_ob = p286b.set_obj_checkbox(
            session, lambda t: "flush" in t and "this object" in t, True,
            "flush_into_objects")
        print(f"{LOG} flush_objects={ok_ob} {b_ob}->{a_ob} {t_ob!r}")
        time.sleep(1.0)
        if c283.slice_export(session, g1, "s1"):
            a1 = brief("s1_after_flush_objects", g1)
        else:
            a1 = None
        # try switching back to Global scope then repaint
        print(f"{LOG} global scope="
              f"{p286.click_scope(session, 'Global')}")
        time.sleep(0.8)
        m7.ensure_maximized(session)
        pt2 = m7.select_object_strict(session)
        print(f"{LOG} pt2={pt2} selected={m7.object_selected(session)}")
        if pt2:
            pal_ok2, px2 = m8x_193.open_paint_gizmo(session)
            print(f"{LOG} pal2={pal_ok2}")
            if pal_ok2:
                tiles = m8x_193.palette_tile_points(session)
                best = None
                for tpt in tiles:
                    col = m8x_193.region_rgb(session, tpt, r=3)
                    d = m8x_193.rgb_dist(col, target) if col else 1e9
                    if best is None or d < best[1]:
                        best = (tpt, d)
                blob2 = m8x_193.blob_at(session, pt2)
                print(f"{LOG} blob2={blob2} best={best}")
                if best:
                    t283.paint_serpentine(session, blob2, best[0])
                m8x_193.close_paint_gizmo(session, px2)
                time.sleep(1.0)
                if c283.slice_export(session, g2, "s2"):
                    brief("s2_repainted", g2)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
