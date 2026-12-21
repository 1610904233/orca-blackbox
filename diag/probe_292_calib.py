#!/usr/bin/env python3
# probe_292_calib.py — #292 calibration: cube clone x2, baseline, print
# sequence By object, Printer settings extruder clearance inspection.
import math
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p292]"


def parse_gcode(path):
    txt = path.read_text(errors="replace")
    echo = {}
    for raw in txt.splitlines():
        m = re.match(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$", raw.strip())
        if m and m.group(1) not in echo:
            echo[m.group(1)] = m.group(2).strip()
    print(f"{LOG} echo interesting="
          f"{ {k: v for k, v in echo.items() if any(w in k.lower() for w in ('print_sequence','extruder','machine','clearance'))} }")
    print(f"{LOG} echo print_sequence={echo.get('print_sequence')!r} "
          f"radius={echo.get('extruder_clearance_radius')!r} "
          f"height_rod={echo.get('extruder_clearance_height_to_rod')!r}")
    cur_obj = "?"
    layer = -1
    layer_objs = defaultdict(list)
    obj_start_count = 0
    obj_ranges = []
    cur_start = None
    cur_layer_first = None
    for raw in txt.splitlines():
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            layer += 1
            continue
        m = re.search(r"EXCLUDE_OBJECT_START NAME=([^\s]+)", s)
        if m:
            obj_start_count += 1
            cur_obj = m.group(1)
            if cur_start is None:
                cur_start = (cur_obj, layer)
            if cur_obj not in layer_objs[layer]:
                layer_objs[layer].append(cur_obj)
            continue
        if s.startswith("EXCLUDE_OBJECT_END"):
            if cur_start and cur_start[0] == cur_obj:
                obj_ranges.append((cur_start[0], cur_start[1], layer))
            cur_obj = "?"
            cur_start = None
            continue
        if s.startswith(";TYPE:") and cur_obj != "?":
            if cur_obj not in layer_objs[layer]:
                layer_objs[layer].append(cur_obj)
    print(f"{LOG} layers={layer+1} exclude_starts={obj_start_count} "
          f"layer_objs_head={[(k, v) for k, v in sorted(layer_objs.items())[:6]]} "
          f"layer_objs_tail={[(k, v) for k, v in sorted(layer_objs.items())[-4:]]}")
    multi = [k for k, v in layer_objs.items() if len(v) > 1]
    print(f"{LOG} layers_with_multiple_objects={len(multi)}")
    # object block size / layer sets
    obj_layers = defaultdict(set)
    for l, objs in layer_objs.items():
        for o in objs:
            obj_layers[o].add(l)
    for o, ls in sorted(obj_layers.items()):
        print(f"{LOG} obj {o}: layers={len(ls)} min={min(ls)} max={max(ls)}")
    return echo, layer_objs, obj_layers


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_273_travel_speed_combo as c273
    import m8x_283_wipe_tower_combo as c283
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp, winutil, mixing_util, mix_dialog_util as mdu
    import material_settings_util as M
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g0 = Path(args.datadir).parent / "probe292_g0.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_cube={c273.add_cube(session)}")
        time.sleep(1.0)
        ok_clone, n_obj = c273.clone_once(session)
        print(f"{LOG} clone={ok_clone} n_obj={n_obj}")
        # try read selected position
        cur, boxes = c283.read_position(session)
        print(f"{LOG} selected pos x={cur} boxes={boxes[:1] if boxes else None}")
        sliced = c290.slice_export(session, g0, "baseline")
        print(f"{LOG} baseline slice={sliced} size={g0.stat().st_size if g0.exists() else 0}")
        if g0.exists():
            parse_gcode(g0)
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        print(f"{LOG} tab others={pp.click_tab(session, 'Others', 'skirt')}")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        print(f"{LOG} rows={c290.rows_now(session)}")
        y, txt = c290.find_row(session, lambda t: "print sequence" in t,
                               max_down=30)
        print(f"{LOG} print_sequence row y={y} txt={txt!r}")
        if y is not None:
            rc = c290.row_controls(session, y)
            for c in rc:
                print(f"{LOG} ps ctl text={c['text']!r} cls={c['cls']!r} "
                      f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']}")
        ok_ps, before_ps, after_ps, tps = c290.select_enum_row(
            session, lambda t: "print sequence" in t, "object", "print_seq")
        print(f"{LOG} select by object ok={ok_ps} {before_ps!r}->{after_ps!r}")
        # inspect dialogs/toasts after selection
        import cv2
        import numpy as np
        sw, sh, buf = winutil.screen_grab()
        img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                           cv2.COLOR_BGRA2BGR)
        cv2.imwrite(str(HERE / "artifacts" / "p292_after_ps.png"), img)
        print(f"{LOG} toplevels={[(c, t, r) for c, t, r, h in mixing_util.toplevel(session.pid)]}")
        # Open printer settings (pencil near printer)
        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.3)
        print(f"{LOG} clicking printer pencil")
        winutil.real_click_screen(383, 158)
        time.sleep(2.0)
        pd = next((h for c, t, r, h in mixing_util.toplevel(session.pid)
                   if c == "#32770" and "printer" in (t or "").lower()), None)
        print(f"{LOG} printer dialog={pd} title="
              f"{next((t for c,t,r,h in mixing_util.toplevel(session.pid) if h==pd), None) if pd else None}")
        if pd:
            rows0 = M.rows_of(M.capture_words(pd))
            print(f"{LOG} printer top rows={rows0[:35]}")
            # scan tabs via Ctrl+Tab
            for k in range(8):
                rows = M.rows_of(M.capture_words(pd))
                hits = [(yy, tt) for yy, tt in rows
                        if "clearance" in tt.lower() or "extruder" in tt.lower()]
                print(f"{LOG} printer tabscan{k} hits={hits[:8]}")
                if hits:
                    # print rows around first hit
                    print(f"{LOG} rows near hits={rows[:30]}")
                mdu._send_keys([(0x11, False), (0x09, False),
                                (0x09, True), (0x11, True)])
                time.sleep(0.8)
            winutil.close_window(pd)
            time.sleep(1.0)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
