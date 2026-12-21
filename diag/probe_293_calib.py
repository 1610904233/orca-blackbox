#!/usr/bin/env python3
# probe_293_calib.py — baseline cylinder, set Others>Spiral vase +
# Quality>Seam position nearest, slice/export and inspect spiral G-code.
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p293]"
KEYS = ("spiral_mode", "seam_position", "wall_loops", "layer_height",
        "print_settings_id", "filament_type", "enable_support",
        "spiral_mode_smooth", "spiral_mode_smoothing_quality")


def parse_gcode(path):
    txt = path.read_text(errors="replace")
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    print(f"{LOG} echo={echo} size={path.stat().st_size}")
    lines = txt.splitlines()
    print(f"{LOG} head lines:")
    for ln in lines[:20]:
        print(f"{LOG}   {ln[:100]}")
    # raw Z statistics
    z_vals = []
    layer_idx = -1
    layer_z = {}
    layer_types = {}
    layer_moves = {}
    ext_with_z = 0
    ext_total = 0
    z_move_lines = 0
    cur_z = 0.0
    cur_type = None
    x = y = None
    cur_layer_z = set()
    for raw in lines:
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            layer_idx += 1
            cur_layer_z = set()
            continue
        m = re.match(r";TYPE:(.+)$", s)
        if m:
            cur_type = m.group(1).strip()
            continue
        m = re.match(r";Z:([0-9.]+)", s)
        if m:
            cur_z = float(m.group(1))
            cur_layer_z.add(cur_z)
            layer_z.setdefault(layer_idx, set()).add(cur_z)
            continue
        if not s.startswith(("G1 ", "G0 ")):
            continue
        mgz = re.search(r"\bZ(-?[0-9.]+)", s)
        if mgz:
            cur_z = float(mgz.group(1))
            z_move_lines += 1
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        me = re.search(r"\bE(-?[0-9.]+)", s)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        e = float(me.group(1)) if me else 0.0
        if e > 0 and nx is not None and ny is not None:
            ext_total += 1
            if mgz:
                ext_with_z += 1
                cur_layer_z.add(cur_z)
                layer_z.setdefault(layer_idx, set()).add(cur_z)
            if cur_type:
                layer_types.setdefault(layer_idx, set()).add(cur_type)
            layer_moves[layer_idx] = layer_moves.get(layer_idx, 0) + 1
        x, y = nx, ny
    n_layers = max(layer_idx + 1, 0)
    multi_z_layers = sum(1 for v in layer_z.values() if len(v) > 1)
    all_z = sorted({z for v in layer_z.values() for z in v})
    print(f"{LOG} layers={n_layers} z_min={min(all_z) if all_z else None} "
          f"z_max={max(all_z) if all_z else None} unique_z={len(all_z)} "
          f"multi_z_layers={multi_z_layers} z_move_lines={z_move_lines} "
          f"ext_total={ext_total} ext_with_z={ext_with_z}")
    print(f"{LOG} layer_types sample="
          f"{ {k: sorted(v) for k, v in list(layer_types.items())[:5]} }")
    # sample around first layer change / z moves
    shown = 0
    for i, ln in enumerate(lines):
        if "LAYER_CHANGE" in ln or ";Z:" in ln:
            print(f"{LOG} ctx@{i}: " + " | ".join(
                x.strip()[:60] for x in lines[i:i + 6]))
            shown += 1
            if shown >= 6:
                break
    return echo, dict(layers=n_layers, unique_z=len(all_z),
                      multi_z_layers=multi_z_layers,
                      ext_with_z=ext_with_z, ext_total=ext_total,
                      layer_z=layer_z, layer_types=layer_types)


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_256_seam_combo as c256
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
    g0 = out_dir / "probe293_g0.gcode"
    g1 = out_dir / "probe293_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        print(f"{LOG} empty frac={frac0:.4f}")
        ok_model = c256.add_cylinder(session)
        time.sleep(1.5)
        info = m7.object_info_text(session)
        print(f"{LOG} add_cylinder={ok_model} info={info[:80]!r}")
        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=180)
        ok0, _ = export_and_check(session, g0, timeout_s=120)
        print(f"{LOG} baseline slice={sliced0} export={ok0}")
        if ok0 and g0.exists():
            parse_gcode(g0)

        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} scope global={c286.click_scope(session, 'Global')}")
        time.sleep(1.0)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        print(f"{LOG} tab others={pp.click_tab(session, 'Others', 'skirt', timeout_s=20.0)}")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        rows = c290.rows_now(session)
        print(f"{LOG} others rows={rows}")
        # scroll until spiral vase visible
        y, txt = c290.find_row(session, lambda t: "spiral vase" in t, max_down=20)
        print(f"{LOG} spiral row y={y} txt={txt!r}")
        if y is not None:
            cbs = pp.row_checkboxes(session, y)
            print(f"{LOG} spiral checkboxes={cbs}")
            if cbs:
                r, h = cbs[0]
                before = pp.checked_state(session, r)
                pp.real_click(r)
                time.sleep(1.5)
                after = pp.checked_state(session, r)
                print(f"{LOG} spiral checked {before:.2f}->{after:.2f}")

        # seam position on Quality page
        print(f"{LOG} quality tab={pp.click_tab(session, 'Quality', 'height', timeout_s=20.0)}")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        y2, txt2 = c290.find_row(session, lambda t: "seam position" in t, max_down=40)
        print(f"{LOG} seam row y={y2} txt={txt2!r}")
        if y2 is not None:
            rc = c290.row_controls(session, y2)
            print(f"{LOG} seam controls={[(c['text'], c['cls'], c['rect']) for c in rc]}")
            ok_s, before_s, after_s, txt_s = c290.select_enum_row(
                session, lambda t: "seam position" in t, "nearest", "seam_pos")
            print(f"{LOG} seam nearest ok={ok_s} {before_s!r}->{after_s!r} row={txt_s!r}")
        # try slice+export
        pp.neutralize_focus(session)
        state = m7.wait_slice_button_ready(session, timeout_s=30)
        print(f"{LOG} slice btn state={state!r}")
        started = click_slice_start(session)
        print(f"{LOG} slice started={started}")
        time.sleep(10.0)
        tops = [(c, t) for c, t, r, h in mixing_util.toplevel(session.pid)]
        print(f"{LOG} tops after slice={tops}")
        for c, t, r, h in mixing_util.toplevel(session.pid):
            if c == "#32770":
                try:
                    ws = M.capture_words(h)
                    print(f"{LOG} dialog {t!r} words={ws[:60]}")
                except Exception as e:
                    print(f"{LOG} dialog capture err={e}")
        sw, sh, buf = winutil.screen_grab()
        import cv2
        import numpy as np
        img = np.frombuffer(buf, np.uint8).reshape(sh, sw, 4)[:, :, :3]
        cv2.imwrite(str(out_dir / "probe293_after_slice.png"), img)
        done = False
        try:
            done, score = wait_slicing_done(session, timeout_s=40)
            print(f"{LOG} wait_done done={done} score={score}")
        except Exception as e:
            print(f"{LOG} wait_done err={e}")
        if done:
            ok1, _ = export_and_check(session, g1, timeout_s=120)
            print(f"{LOG} combo export={ok1} size={g1.stat().st_size if g1.exists() else 0}")
            if ok1 and g1.exists():
                parse_gcode(g1)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
