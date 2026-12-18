#!/usr/bin/env python3
# probe_286_calib2.py — Objects-scope Multimaterial tab click + set
# Flush into this object; re-slice combo and compare with baseline g0.
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p286b]"


def _ocr_rows(session, y0=735, y1=1040, x0=0, x1=428, scale=3):
    from harness import mix_dialog_util as mdu
    from harness.anchors import capture_bgr
    img = capture_bgr(session)
    crop = img[y0:y1, x0:x1]
    if crop.size == 0:
        return []
    words = mdu.ocr_words_img(crop, scale=scale)
    items = sorted([(w, x + x0, y + y0, ww, hh)
                    for w, x, y, ww, hh in words],
                   key=lambda q: q[2] + q[4] / 2)
    groups = []
    for w, x, y, ww, hh in items:
        cy = y + hh / 2
        if groups and abs(cy - groups[-1][0]) <= 9:
            groups[-1][1].append((w, x, y, ww, hh))
            groups[-1][0] = sum(t[2] + t[4] / 2
                                for t in groups[-1][1]) / len(groups[-1][1])
        else:
            groups.append([cy, [(w, x, y, ww, hh)]])
    return [(int(cy), " ".join(t[0] for t in sorted(v, key=lambda q: q[1])))
            for cy, v in groups]


def click_obj_mm_tab(session):
    from harness import winutil
    words = []
    from harness import mix_dialog_util as mdu
    from harness.anchors import capture_bgr
    img = capture_bgr(session)
    crop = img[690:760, 0:430]
    ws = mdu.ocr_words_img(crop, scale=3)
    words = [(w[0], w[1], w[2] + 690, w[3], w[4]) for w in ws]
    print(f"{LOG} obj tabs OCR={[(w[0], w[1], w[2]) for w in words]}")
    w = next((w for w in words
              if w[0].lower().startswith("multima") or
              "multim" in w[0].lower()), None)
    if not w:
        return False
    cx, cy = w[1] + w[3] // 2, w[2] + w[4] // 2
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.25)
    winutil.real_click_screen(cx, cy)
    time.sleep(1.5)
    print(f"{LOG} clicked obj Multimaterial tab @({cx},{cy})")
    return True


def find_obj_row(session, matcher, max_scroll=30):
    from harness import winutil, process_panel as pp
    # scroll to top
    pp.real_wheel(session, 200, 880, 30, delta=120)
    time.sleep(0.8)
    for i in range(max_scroll):
        rows = _ocr_rows(session)
        for y, txt in rows:
            if matcher(txt.lower()):
                print(f"{LOG} found row scroll={i} y={y} txt={txt!r}")
                return y, txt
        if i % 5 == 0:
            print(f"{LOG} scroll{i} rows="
                  f"{[(y, t[:32]) for y, t in rows][:12]}")
        pp.real_wheel(session, 200, 880, 1, delta=-120)
        time.sleep(0.4)
    return None, ""


def set_obj_checkbox(session, matcher, want, tag):
    from harness import process_panel as pp
    y, txt = find_obj_row(session, matcher)
    print(f"{LOG} [{tag}] y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    for dy in (0, 10, -10, 16, -16):
        cbs = pp.row_checkboxes(session, y + dy)
        print(f"{LOG} [{tag}] dy={dy} cbs="
              f"{[(r, h) for r, h in cbs]}")
        if not cbs:
            continue
        r, h = cbs[0]
        before = pp.checked_state(session, r)
        state = before > pp.CHECKED_FRACTION
        if state != want:
            pp.real_click(r)
            time.sleep(1.2)
        after = pp.checked_state(session, r)
        state2 = after > pp.CHECKED_FRACTION
        print(f"{LOG} [{tag}] {before:.2f}->{after:.2f} state={state2}")
        return state2 == want, before, state2, txt
    return False, None, None, txt


def main():
    import argparse
    import m7_common as m7
    import m8x_193
    import m8x_283_wipe_tower_combo as t283
    import m8x_285_ooze_prevention_combo as t285
    import m8x_238_export_gcode_gate as c238
    import probe_283_calib as c283
    import probe_286_calib as p286
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session
    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    w = Path(args.datadir).parent
    g0 = w / "probe286_g0.gcode"
    g1 = w / "probe286b_g1.gcode"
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
        # baseline slice after painting (final flow does this before settings)
        if c283.slice_export(session, g0, "baseline"):
            p286.report("baseline", g0)
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        pp.ensure_advanced(session, want=True)
        print(f"{LOG} global mm_tab="
              f"{pp.click_tab(session, 'Multimaterial', 'tower')}")
        time.sleep(1.0)
        ok_if, _, _, t_if = c283.set_checkbox(
            session, lambda t: "flush" in t and "infill" in t, True,
            "flush_into_infill")
        print(f"{LOG} infill ok={ok_if} row={t_if!r}")
        time.sleep(1.0)
        ok_pv, old_pv, new_pv, pvtxt = c283.set_float_row(
            session, lambda t: "prime volume" in t, "40", "prime_volume")
        print(f"{LOG} prime_volume {old_pv!r}->{new_pv!r} ok={ok_pv} "
              f"row={pvtxt!r}")
        time.sleep(1.0)
        print(f"{LOG} scope={p286.click_scope(session, 'Objects')}")
        print(f"{LOG} mm tab obj={click_obj_mm_tab(session)}")
        time.sleep(1.0)
        print(f"{LOG} obj rows head={_ocr_rows(session)[:25]}")
        ok_ob, b_ob, a_ob, t_ob = set_obj_checkbox(
            session, lambda t: "flush" in t and "this object" in t, True,
            "flush_into_objects")
        print(f"{LOG} flush_into_objects ok={ok_ob} {b_ob}->{a_ob} "
              f"row={t_ob!r}")
        time.sleep(1.0)
        try:
            from harness.anchors import capture_bgr
            import cv2
            cv2.imwrite(str(HERE / "artifacts" / "p286b_obj.png"),
                        capture_bgr(session))
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} shot err {exc!r}")
        if c283.slice_export(session, g1, "combo"):
            base = p286.report("baseline", g0) if g0.exists() else None
            combo = p286.report("combo", g1)
            txt1 = g1.read_text(errors="replace")
            fl = [ln.strip() for ln in txt1.splitlines()
                  if "flush_into" in ln][:10]
            print(f"{LOG} combo flush lines={fl}")
            if base:
                print(f"{LOG} base tower_vol={base['tower_vol']}")
                print(f"{LOG} combo tower_vol={combo['tower_vol']}")
                for t in ("Sparse infill", "Internal solid infill",
                          "Outer wall", "Inner wall", "Gap infill"):
                    print(f"{LOG} {t}: base="
                          f"{base['type_tool'].get(t)} combo="
                          f"{combo['type_tool'].get(t)}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
