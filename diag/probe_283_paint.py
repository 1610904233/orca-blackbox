#!/usr/bin/env python3
# probe_283_paint.py — paint 3DBenchy with second filament via Color
# Painting gizmo, then slice with prime_volume=40 and analyze tower geometry.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p283paint]"


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import probe_283_calib as c283
    import m8x_193 as m193
    import m4e_mixing_paint as m4e
    from harness import process_panel as pp, winutil
    from harness.anchors import capture_bgr
    from m3_common import add_common_args, boot_session
    import cv2
    import numpy as np

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g1 = Path(args.datadir).parent / "probe283_paint_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={c283.add_benchy(session)}")
        time.sleep(1.5)
        print(f"{LOG} slots={c283.ensure_two_filaments(session)}")
        pt = m7.select_object_strict(session)
        info = m7.object_info_text(session)
        print(f"{LOG} selected pt={pt} info={info[:100]!r}")
        if pt is None:
            return 1
        if "benchy" not in (info or "").lower():
            print(f"{LOG} WARN info not benchy")
        # open paint gizmo
        pal_ok, px = m8x_193.open_paint_gizmo(session)
        print(f"{LOG} pal_ok={pal_ok} slot_x={px}")
        if not pal_ok:
            return 1
        tiles = m8x_193.palette_tile_points(session)
        target = (174, 193, 0)   # BGR of slot2 #00C1AE
        best = None
        for tpt in tiles:
            col = m8x_193.region_rgb(session, tpt, r=3)
            d = m8x_193.rgb_dist(col, target) if col else 1e9
            print(f"{LOG} tile {tpt} rgb={col} dist_to_slot2={d:.1f}")
            if best is None or d < best[1]:
                best = (tpt, d, col)
        if best is None:
            print(f"{LOG} no palette tiles")
            return 1
        tile_pt = best[0]
        print(f"{LOG} chosen tile={tile_pt} {best[2]}")
        blob = m8x_193.blob_at(session, pt)
        print(f"{LOG} blob={blob}")
        if blob:
            cx, cy, bw, bh = blob
            x0, y0, x1, y1 = cx - bw // 2, cy - bh // 2, cx + bw // 2, cy + bh // 2
        else:
            cx, cy = pt
            bw, bh = 80, 100
            x0, y0, x1, y1 = cx - 40, cy - 50, cx + 40, cy + 50
        # vertical stroke across the middle of the model
        sx = cx
        a = (sx, int(y0 + bh * 0.15))
        b = (sx + 6, int(y1 - bh * 0.10))
        spt = ((a[0] + b[0]) // 2, (a[1] + b[1]) // 2)
        c0 = m8x_193.region_rgb(session, spt)
        # real-click tile to choose colour
        t1, t2 = m4e.client(session, *tile_pt)
        winutil.user32.SetCursorPos(t1, t2)
        time.sleep(0.25)
        winutil.real_click_screen(t1, t2)
        time.sleep(1.0)
        # hover to arm brush then drag
        h1, h2 = m4e.client(session, *a)
        winutil.user32.SetCursorPos(h1, h2)
        time.sleep(1.0)
        img_b = m4e.viewport_img(session)
        m7.real_drag_screen(session, a, b, steps=45, settle=1.0)
        time.sleep(1.2)
        img_a = m4e.viewport_img(session)
        diff = float(abs(img_a.astype(int) - img_b.astype(int)).mean())
        c1 = m8x_193.region_rgb(session, spt)
        print(f"{LOG} stroke a={a} b={b} spt={spt} c0={c0} c1={c1} "
              f"diff={diff:.2f}")
        # save crop screenshot of painted model
        cv2.imwrite(str(HERE / "artifacts" / "p283_painted.png"), img_a)
        m8x_193.close_paint_gizmo(session, px)
        # set prime volume 40 on Multimaterial page
        c238.switch_to_prepare(session)
        time.sleep(1.2)
        pp.ensure_advanced(session, want=True)
        print(f"{LOG} tab={pp.click_tab(session, 'Multimaterial', 'tower')}")
        time.sleep(0.8)
        ok_pv, old_pv, new_pv, pvtxt = c283.set_float_row(
            session, lambda t: "prime volume" in t, "40", "prime_volume")
        print(f"{LOG} prime_volume {old_pv!r}->{new_pv!r} ok={ok_pv} "
              f"row={pvtxt!r}")
        time.sleep(1.5)
        if c283.slice_export(session, g1, "combo"):
            data = g1.read_bytes()
            c283.report(g1.read_text(errors="replace"), "combo")
            import m8_common as m8
            print(f"{LOG} used_filaments={m8.used_filaments(data)}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
