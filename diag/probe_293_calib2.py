#!/usr/bin/env python3
# probe_293_calib2.py — test spiral vase on default 2-wall cylinder (expect
# limit/feedback), then wall_loops=1 + seam nearest + spiral vase slice and
# analyze continuous Z path; then multi-object slice restriction.
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p293b]"
KEYS = ("spiral_mode", "spiral_mode_smooth", "spiral_mode_smoothing_quality",
        "seam_position", "wall_loops", "layer_height",
        "print_settings_id", "filament_type")


def parse_spiral(path):
    txt = path.read_text(errors="replace")
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    lines = txt.splitlines()
    layers = -1
    types = set()
    type_counts = {}
    ext_moves = 0
    ext_with_z = 0
    ext_xyz = 0
    zvals = set()
    z_layers = {}
    cur_z = 0.0
    cur_type = None
    x = y = None
    travel_after_ext = 0
    prev_ext = False
    wipe = 0
    retract = 0
    first_spiral_samples = []
    sample = False
    for raw in lines:
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            layers += 1
            continue
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            types.add(cur_type)
            continue
        if s.startswith(";WIPE_START"):
            wipe += 1
            continue
        m = re.match(r";Z:([0-9.]+)", s)
        if m:
            cur_z = float(m.group(1))
            zvals.add(cur_z)
            z_layers.setdefault(layers, set()).add(cur_z)
            continue
        if not s.startswith(("G0 ", "G1 ")):
            continue
        mz = re.search(r"\bZ(-?[0-9.]+)", s)
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        me = re.search(r"\bE(-?[0-9.]+)", s)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        e = float(me.group(1)) if me else None
        if mz:
            cur_z = float(mz.group(1))
            zvals.add(cur_z)
            z_layers.setdefault(layers, set()).add(cur_z)
        if e is not None and e > 0 and nx is not None and ny is not None:
            ext_moves += 1
            type_counts[cur_type] = type_counts.get(cur_type, 0) + 1
            if mz:
                ext_with_z += 1
                if mx and my:
                    ext_xyz += 1
                if len(first_spiral_samples) < 12:
                    first_spiral_samples.append(s[:100])
            prev_ext = True
        elif e is not None and e < 0:
            retract += 1
            prev_ext = False
        elif e is None and prev_ext and nx is not None and ny is not None:
            travel_after_ext += 1
            prev_ext = False
        x, y = nx, ny
    multi = sum(1 for v in z_layers.values() if len(v) > 1)
    print(f"{LOG} echo={echo} size={path.stat().st_size}")
    print(f"{LOG} layers={layers+1} types={sorted(types)} "
          f"type_counts={type_counts}")
    print(f"{LOG} unique_z={len(zvals)} zmin={min(zvals) if zvals else None} "
          f"zmax={max(zvals) if zvals else None} multi_z_layers={multi}")
    print(f"{LOG} ext_moves={ext_moves} ext_with_z={ext_with_z} "
          f"ext_xyz={ext_xyz} travel_after_ext={travel_after_ext} "
          f"retract={retract} wipe={wipe}")
    print(f"{LOG} spiral_samples={first_spiral_samples[:8]}")
    # print context around layer change after first 20 layers
    shown = 0
    for i, ln in enumerate(lines):
        if ";LAYER_CHANGE" in ln:
            shown += 1
            if shown in (2, 40):
                print(f"{LOG} ctx layer {shown}: " +
                      " | ".join(x.strip()[:70] for x in lines[i:i + 14]))
    return echo


def toast_ocr(out_dir, tag):
    import cv2
    import numpy as np
    from harness import winutil, mix_dialog_util as mdu
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    cv2.imwrite(str(out_dir / f"probe293_{tag}.png"), img)
    crop = img[730:980, 1450:1915]
    ws = mdu.ocr_words_img(crop, scale=3, psm=6)
    print(f"{LOG} {tag} toast words={ws}")
    return ws


def toggle_spiral(session, tag):
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp
    pp.neutralize_focus(session)
    pp.click_tab(session, "Others", "skirt", timeout_s=20.0)
    time.sleep(1.0)
    y, txt = c290.find_row_mid(session, lambda t: "spiral vase" in t,
                               target_y=860)
    print(f"{LOG} {tag} spiral row y={y} txt={txt!r}")
    if y is None:
        return False, y, txt
    cbs = pp.row_checkboxes(session, y)
    print(f"{LOG} {tag} cbs={cbs}")
    if not cbs:
        return False, y, txt
    r, h = cbs[0]
    before = pp.checked_state(session, r)
    pp.real_click(r)
    time.sleep(1.2)
    after = pp.checked_state(session, r)
    print(f"{LOG} {tag} checked {before:.2f}->{after:.2f} rect={r}")
    return after > pp.CHECKED_FRACTION, y, txt


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_256_seam_combo as c256
    import m8x_273_travel_speed_combo as c273
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp, winutil, mixing_util
    import material_settings_util as M
    from m3_common import add_common_args, boot_session, export_and_check, \
        slice_and_wait
    from m2_slice_chain import wait_slicing_done, click_slice_start

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    out_dir = Path(args.datadir).parent
    g0 = out_dir / "probe293b_g0.gcode"
    g1 = out_dir / "probe293b_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_cylinder={c256.add_cylinder(session)}")
        time.sleep(1.5)
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} scope global={c286.click_scope(session, 'Global')}")
        time.sleep(1.0)
        print(f"{LOG} adv={c290.enable_advanced(session)}")

        # 1) try spiral vase with default wall_loops=2
        ok, y, txt = toggle_spiral(session, "wall2-first-try")
        print(f"{LOG} wall2 spiral toggle ok={ok}")
        toast_ocr(out_dir, "spiral_wall2_after_toggle")

        # 2) set wall_loops=1 on Quality
        ok_tab = pp.click_tab(session, "Quality", "height", timeout_s=20.0)
        print(f"{LOG} quality tab={ok_tab}")
        time.sleep(1.0)
        ok_wl, old_wl, new_wl, txt_wl = c290.set_float_checked(
            session, lambda t: "wall loops" in t, "1", "wall_loops")
        print(f"{LOG} wall_loops ok={ok_wl} {old_wl!r}->{new_wl!r} txt={txt_wl!r}")
        # seam nearest
        ok_s, before_s, after_s, txt_s = c290.select_enum_row(
            session, lambda t: "seam position" in t, "nearest", "seam_pos")
        print(f"{LOG} seam nearest ok={ok_s} {before_s!r}->{after_s!r} row={txt_s!r}")

        # 3) enable spiral vase again
        ok2, y2, txt2 = toggle_spiral(session, "wall1")
        print(f"{LOG} wall1 spiral toggle ok={ok2}")
        toast_ocr(out_dir, "spiral_wall1_after_toggle")
        # slice+export legal spiral if toggled
        pp.neutralize_focus(session)
        state = m7.wait_slice_button_ready(session, timeout_s=30)
        print(f"{LOG} slice state={state!r}")
        started = click_slice_start(session)
        print(f"{LOG} slice started={started}")
        time.sleep(10.0)
        print(f"{LOG} tops after slice={[(c,t) for c,t,r,h in mixing_util.toplevel(session.pid)]}")
        for c, t, r, h in mixing_util.toplevel(session.pid):
            if c == "#32770":
                try:
                    print(f"{LOG} dialog {t!r} rows={M.rows_of(M.capture_words(h))[:40]}")
                except Exception as e:
                    print(f"{LOG} dialog err={e}")
        toast_ocr(out_dir, "spiral_wall1_after_slice")
        try:
            done, score = wait_slicing_done(session, timeout_s=45)
            print(f"{LOG} wait_done={done} score={score}")
        except Exception as e:
            print(f"{LOG} wait_done err={e}")
            done = False
        if done:
            ok1, _ = export_and_check(session, g1, timeout_s=120)
            print(f"{LOG} export={ok1}")
            if ok1 and g1.exists():
                parse_spiral(g1)
        else:
            # print button template scores
            from harness import anchors
            from m1_minimal_loop import capture_bgr
            from m2_slice_chain import RESOURCE
            img = capture_bgr(session)
            i_s, _, _, _, _ = anchors.match(img, str(RESOURCE / "slice_plate_button.png"))
            d_s, _, _, _, _ = anchors.match(img, str(RESOURCE / "slice_button_done.png"))
            print(f"{LOG} slice templates idle={i_s:.3f} done={d_s:.3f}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
