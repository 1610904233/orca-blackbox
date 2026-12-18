#!/usr/bin/env python3
# probe_286_calib3.py — isolate when painted second color disappears:
# after baseline, after global flush options, after Objects scope, after
# Flush into this object.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p286c]"


def brief(tag, path):
    import probe_286_calib as p286
    a = p286.parse_stats(path.read_text(errors="replace"))
    totals = {}
    for t, d in a["type_tool"].items():
        if t in ("Prime tower",):
            continue
        for k, v in d.items():
            totals[str(k)] = round(totals.get(k, 0.0) + v, 1)
    print(f"{LOG} {tag} echo_flush="
          f"{ {k: a['echo'].get(k) for k in ('flush_into_infill','flush_into_objects','flush_into_support','prime_volume')} } "
          f"used={a['used']} post={a['post_n']} cp={a['cp_tc']} "
          f"tower_vol={a['tower_vol']} model_len_by_tool={totals}")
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
    from harness import process_panel as pp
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
        print(f"{LOG} info={m7.object_info_text(session)[:100]!r}")
        print(f"{LOG} slots={t285.ensure_two_filaments(session)}")
        pt = m7.select_object_strict(session)
        pal_ok, px = m8x_193.open_paint_gizmo(session) if pt else (False, None)
        print(f"{LOG} selected={pt} pal_ok={pal_ok}")
        if not pal_ok:
            return 1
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
        g0 = w / "probe286c_0.gcode"
        g1 = w / "probe286c_1.gcode"
        g2 = w / "probe286c_2.gcode"
        g3 = w / "probe286c_3.gcode"
        if c283.slice_export(session, g0, "s0"):
            brief("s0_baseline", g0)
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        pp.ensure_advanced(session, want=True)
        print(f"{LOG} mm_tab={pp.click_tab(session, 'Multimaterial', 'tower')}")
        time.sleep(1.0)
        ok_if, _, _, t_if = c283.set_checkbox(
            session, lambda t: "flush" in t and "infill" in t, True,
            "flush_into_infill")
        print(f"{LOG} infill={ok_if} {t_if!r}")
        time.sleep(1.0)
        ok_pv, opv, npv, pvrow = c283.set_float_row(
            session, lambda t: "prime volume" in t, "40", "prime_volume")
        print(f"{LOG} prime_volume={ok_pv} {opv!r}->{npv!r}")
        time.sleep(1.0)
        if c283.slice_export(session, g1, "s1"):
            brief("s1_global_flush", g1)
        print(f"{LOG} scope={p286.click_scope(session, 'Objects')}")
        print(f"{LOG} objtab={p286b.click_obj_mm_tab(session)}")
        time.sleep(1.0)
        print(f"{LOG} rows={p286b._ocr_rows(session)[:12]}")
        if c283.slice_export(session, g2, "s2"):
            brief("s2_objects_scope", g2)
        ok_ob, b_ob, a_ob, t_ob = p286b.set_obj_checkbox(
            session, lambda t: "flush" in t and "this object" in t, True,
            "flush_into_objects")
        print(f"{LOG} flush_objects={ok_ob} {b_ob}->{a_ob} {t_ob!r}")
        time.sleep(1.0)
        if c283.slice_export(session, g3, "s3"):
            a = brief("s3_after_flush_objects", g3)
            txt = g3.read_text(errors="replace")
            print(f"{LOG} flush lines="
                  f"{[ln.strip() for ln in txt.splitlines() if 'flush_into' in ln][:8]}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
