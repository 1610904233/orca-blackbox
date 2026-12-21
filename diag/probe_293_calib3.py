#!/usr/bin/env python3
# probe_293_calib3.py — spiral vase auto-correct dialog (No/Yes), seam
# nearest, spiral G-code analysis, then multi-object slice restriction.
import math
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p293c]"
KEYS = ("spiral_mode", "spiral_mode_smooth", "spiral_mode_smoothing_quality",
        "seam_position", "wall_loops", "top_shell_layers",
        "sparse_infill_density", "enable_support", "timelapse_type",
        "layer_height", "print_settings_id", "filament_type")


def parse_spiral(path):
    txt = path.read_text(errors="replace")
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    print(f"{LOG} echo={echo} size={path.stat().st_size}")
    lines = txt.splitlines()
    # gather layer blocks
    layers = {}
    layer = -1
    cur_type = None
    cur_z = 0.0
    x = y = None
    z_moves = 0
    xyz_ext = 0
    z_ext = 0
    ext_moves = 0
    travel = 0
    retract = 0
    wipe = 0
    z_in_move = set()
    first_xyz = []
    first_zmove = []
    layer_zrange = {}
    for raw in lines:
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            layer += 1
            layers[layer] = dict(zs=set(), types=set(), ext=0, travel=0)
            continue
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            if layer < 0:
                layer = 0
                layers.setdefault(layer, dict(zs=set(), types=set(), ext=0, travel=0))
            layers[layer]["types"].add(cur_type)
            continue
        if s.startswith(";WIPE_START"):
            wipe += 1
            continue
        mz = re.match(r";Z:([0-9.]+)", s)
        if mz:
            cur_z = float(mz.group(1))
            if layer >= 0:
                layers[layer]["zs"].add(cur_z)
            continue
        if not s.startswith(("G0 ", "G1 ")):
            continue
        mz = re.search(r"\bZ(-?[0-9.]+)", s)
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        me = re.search(r"\bE(-?[0-9.]+)", s)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if mz:
            cur_z = float(mz.group(1))
            z_moves += 1
            z_in_move.add(round(cur_z, 4))
            if layer >= 0:
                layers[layer]["zs"].add(cur_z)
        e = float(me.group(1)) if me else None
        if e is not None and e > 0 and nx is not None and ny is not None:
            ext_moves += 1
            if layer >= 0:
                layers[layer]["ext"] += 1
            if mz:
                z_ext += 1
                if mx and my:
                    xyz_ext += 1
                    if len(first_xyz) < 6:
                        first_xyz.append(s[:90])
        elif e is not None and e < 0:
            retract += 1
        elif e is None and nx is not None and ny is not None:
            travel += 1
            if layer >= 0:
                layers[layer]["travel"] += 1
        x, y = nx, ny
    zr = {}
    for k, v in layers.items():
        zs = sorted(v["zs"])
        if zs:
            zr[k] = (round(zs[0], 3), round(zs[-1], 3), len(zs))
    multi = sum(1 for a, b, n in zr.values() if n > 1 or b > a)
    print(f"{LOG} layers={len(layers)} z_moves={z_moves} "
          f"xyz_ext={xyz_ext} z_ext={z_ext} ext={ext_moves} "
          f"travel={travel} retract={retract} wipe={wipe} "
          f"multi_z_layers={multi}")
    print(f"{LOG} types={sorted({t for v in layers.values() for t in v['types']})}")
    print(f"{LOG} xyz_samples={first_xyz}")
    # print a couple of layer-boundary samples
    for idx in (2, 20):
        hits = 0
        target = idx
        for i, ln in enumerate(lines):
            if ";LAYER_CHANGE" in ln:
                hits += 1
                if hits == target:
                    print(f"{LOG} ctx layer {target}: " +
                          " | ".join(x.strip()[:65] for x in lines[i:i + 12]))
                    break
    # print samples of ext with Z mid path
    for i, ln in enumerate(lines):
        if re.search(r"G[01] .*Z[0-9.]+.*E[0-9.]+", ln):
            print(f"{LOG} zext ctx: " + " | ".join(
                x.strip()[:70] for x in lines[i:i + 4]))
            break
    return echo


def info_dialog(session, timeout_s=6.0):
    from harness import mixing_util
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        for c, t, r, h in mixing_util.toplevel(session.pid):
            if c == "#32770" and h != session.hwnd and (
                    "snapmaker orca info" in (t or "").lower()
                    or (r[3] - r[1]) < 320):
                return h, t, r
        time.sleep(0.2)
    return None


def dialog_words(h):
    from harness import export_util
    return [(t.strip(), r) for t, r, _h in export_util._children_texts(h)
            if t.strip()]


def click_button_text(h, text):
    from harness import winutil
    for t, r in dialog_words(h):
        if t.lower() == text.lower():
            cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
            winutil.user32.SetCursorPos(cx, cy)
            time.sleep(0.25)
            winutil.real_click_screen(cx, cy)
            time.sleep(1.2)
            print(f"{LOG} clicked dialog button {t!r} @({cx},{cy})")
            return True
    print(f"{LOG} button {text!r} not in {dialog_words(h)}")
    return False


def click_spiral_checkbox(session, tag):
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp
    pp.neutralize_focus(session)
    pp.click_tab(session, "Others", "skirt", timeout_s=20.0)
    time.sleep(1.0)
    y, txt = c290.find_row_mid(session, lambda t: "spiral vase" in t,
                               target_y=860)
    print(f"{LOG} {tag} spiral row y={y} txt={txt!r}")
    cbs = pp.row_checkboxes(session, y) if y is not None else []
    print(f"{LOG} {tag} cbs={cbs}")
    if not cbs:
        return False
    r, h = cbs[0]
    before = pp.checked_state(session, r)
    pp.real_click(r)
    time.sleep(1.0)
    after = pp.checked_state(session, r)
    print(f"{LOG} {tag} click state {before:.2f}->{after:.2f}")
    dlg = info_dialog(session)
    if dlg:
        h, t, rr = dlg
        print(f"{LOG} {tag} info dialog hwnd={h} title={t!r} rect={rr} "
              f"words={dialog_words(h)}")
        return h
    print(f"{LOG} {tag} no info dialog")
    return True


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_256_seam_combo as c256
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp, winutil, mixing_util
    import material_settings_util as M
    from m3_common import add_common_args, boot_session, export_and_check
    from m2_slice_chain import wait_slicing_done, click_slice_start

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    out_dir = Path(args.datadir).parent
    g1 = out_dir / "probe293c_g1.gcode"
    g2 = out_dir / "probe293c_g2.gcode"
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

        # 1) spiral click on default wall_loops=2 -> dialog -> click No
        res = click_spiral_checkbox(session, "first")
        if isinstance(res, int):
            click_button_text(res, "No")
            time.sleep(1.0)
            print(f"{LOG} after No dialog still={info_dialog(session,1.0)}")

        # 2) spiral click again -> dialog -> click Yes (auto correct)
        res2 = click_spiral_checkbox(session, "second")
        if isinstance(res2, int):
            click_button_text(res2, "Yes")
            time.sleep(1.5)
            print(f"{LOG} after Yes dialog still={info_dialog(session,1.0)}")

        # 3) set seam_position nearest on Quality page
        ok_tab = pp.click_tab(session, "Quality", "height", timeout_s=20.0)
        print(f"{LOG} quality tab={ok_tab}")
        time.sleep(1.0)
        ok_s, before_s, after_s, txt_s = c290.select_enum_row(
            session, lambda t: "seam position" in t, "nearest", "seam_pos")
        print(f"{LOG} seam nearest ok={ok_s} {before_s!r}->{after_s!r} row={txt_s!r}")

        # 4) slice/export
        pp.neutralize_focus(session)
        state = m7.wait_slice_button_ready(session, timeout_s=30)
        print(f"{LOG} slice state={state!r}")
        started = click_slice_start(session)
        print(f"{LOG} slice started={started}")
        time.sleep(10.0)
        print(f"{LOG} tops after slice={[(c,t) for c,t,r,h in mixing_util.toplevel(session.pid)]}")
        for c, t, r, h in mixing_util.toplevel(session.pid):
            if c == "#32770":
                print(f"{LOG} dialog {t!r} words={dialog_words(h)[:20]}")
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
            from harness import anchors
            from m1_minimal_loop import capture_bgr
            from m2_slice_chain import RESOURCE
            img = capture_bgr(session)
            i_s, _, _, _, _ = anchors.match(img, str(RESOURCE / "slice_plate_button.png"))
            d_s, _, _, _, _ = anchors.match(img, str(RESOURCE / "slice_button_done.png"))
            print(f"{LOG} slice template idle={i_s:.3f} done={d_s:.3f}")

        if not (done and g1.exists()):
            print(f"{LOG} legal spiral failed, stop")
            return 0

        # 5) multi-object: add second cylinder -> slice attempt
        print(f"{LOG} prepare2={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        ok_c2 = c256.add_cylinder(session)
        time.sleep(2.0)
        print(f"{LOG} add second cylinder={ok_c2}")
        # maybe info dialog? print toplevels
        print(f"{LOG} tops after add2={[(c,t) for c,t,r,h in mixing_util.toplevel(session.pid)]}")
        pp.neutralize_focus(session)
        started2 = click_slice_start(session)
        print(f"{LOG} multi-obj slice started={started2}")
        time.sleep(8.0)
        tops = [(c, t) for c, t, r, h in mixing_util.toplevel(session.pid)]
        print(f"{LOG} tops after multi slice={tops}")
        for c, t, r, h in mixing_util.toplevel(session.pid):
            if c == "#32770":
                print(f"{LOG} multi dialog {t!r} words={dialog_words(h)[:20]}")
        sw, sh, buf = winutil.screen_grab()
        import cv2
        import numpy as np
        img = np.frombuffer(buf, np.uint8).reshape(sh, sw, 4)[:, :, :3]
        cv2.imwrite(str(out_dir / "probe293c_multi.png"), img)
        from harness import anchors
        from m1_minimal_loop import capture_bgr
        from m2_slice_chain import RESOURCE
        imgf = capture_bgr(session)
        i_s, _, _, _, _ = anchors.match(imgf, str(RESOURCE / "slice_plate_button.png"))
        d_s, _, _, _, _ = anchors.match(imgf, str(RESOURCE / "slice_button_done.png"))
        print(f"{LOG} multi slice template idle={i_s:.3f} done={d_s:.3f}")
        try:
            done2, score2 = wait_slicing_done(session, timeout_s=25)
            print(f"{LOG} multi wait_done={done2} score={score2}")
        except Exception as e:
            print(f"{LOG} multi wait err={e}")
            done2 = False
        if done2:
            ok2, _ = export_and_check(session, g2, timeout_s=60)
            print(f"{LOG} multi export={ok2} exists={g2.exists()}")
            if ok2 and g2.exists():
                parse_spiral(g2)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
