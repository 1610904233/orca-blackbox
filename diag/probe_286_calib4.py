#!/usr/bin/env python3
# probe_286_calib4.py — test tree-row select + flush_into_objects and whether
# repainting after enabling flush_into_objects restores two-tool slicing.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p286d]"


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
          f"len_by_tool={totals}")
    return a


def click_tree_benchy(session):
    from harness import mix_dialog_util as mdu, winutil
    from harness.anchors import capture_bgr
    import m7_common as m7
    img = capture_bgr(session)
    crop = img[520:700, 0:430]
    ws = mdu.ocr_words_img(crop, scale=3)
    words = [(w[0], w[1], w[2] + 520, w[3], w[4]) for w in ws]
    print(f"{LOG} tree OCR={[(w[0], w[1], w[2]) for w in words][:30]}")
    w = next((w for w in words if "benchy" in w[0].lower()), None)
    if not w:
        return False
    cx, cy = w[1] + w[3] // 2, w[2] + w[4] // 2
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.25)
    winutil.real_click_screen(cx, cy)
    time.sleep(1.2)
    print(f"{LOG} clicked tree row {w[0]!r} @({cx},{cy}) "
          f"selected={m7.object_selected(session)}")
    return True


def paint(session, pt):
    import m7_common as m7
    import m8x_193
    import m8x_283_wipe_tower_combo as t283
    pal_ok, px = m8x_193.open_paint_gizmo(session) if pt else (False, None)
    print(f"{LOG} pal_ok={pal_ok}")
    if not pal_ok:
        return False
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
    return True


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_285_ooze_prevention_combo as t285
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
        print(f"{LOG} add={c283.add_benchy(session)}")
        time.sleep(1.5)
        print(f"{LOG} slots={t285.ensure_two_filaments(session)}")
        pt = m7.select_object_strict(session)
        print(f"{LOG} pt={pt}")
        paint(session, pt)
        g0 = w / "probe286d_0.gcode"
        g1 = w / "probe286d_1.gcode"
        g2 = w / "probe286d_2.gcode"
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
        print(f"{LOG} tree={click_tree_benchy(session)}")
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
        if a1 is not None and a1["used"] != [1, 2]:
            print(f"{LOG} used={a1['used']} -> repaint after enabling")
            pt2 = m7.select_object_strict(session)
            print(f"{LOG} pt2={pt2} selected={m7.object_selected(session)}")
            paint(session, pt2)
            if c283.slice_export(session, g2, "s2"):
                brief("s2_repainted", g2)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
