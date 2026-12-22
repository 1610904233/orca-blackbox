#!/usr/bin/env python3
# probe_297_calib3.py — exclude one object via Objects tree Printable icon,
# slice and inspect G-code object blocks/paths vs baseline.
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p297c]"
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")


def analyze(path):
    txt = path.read_text(errors="replace")
    lines = txt.splitlines()
    echo = {}
    for raw in lines:
        m = ECHO_RE.match(raw.strip())
        if m and m.group(1) not in echo:
            echo[m.group(1)] = m.group(2).strip()
    cur_obj = None
    objs = {}
    x = y = None
    print_objs = Counter()
    for raw in lines:
        s = raw.strip()
        if "EXCLUDE_OBJECT_DEFINE" in s:
            objs.setdefault("__define__", 0)
            objs["__define__"] += 1
            continue
        m = re.search(r"EXCLUDE_OBJECT_START NAME=([^\s;]+)", s)
        if m:
            cur_obj = m.group(1)
            objs.setdefault(cur_obj, [0, 0.0, [1e9, -1e9, 1e9, -1e9], set()])
            continue
        m = re.search(r"^; printing object (.*)$", s)
        if m:
            print_objs[m.group(1).strip()] += 1
            continue
        if "EXCLUDE_OBJECT_END" in s:
            cur_obj = None
            continue
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        rest = s[3:]
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        e = float(me.group(1)) if me else 0.0
        if e > 0 and nx is not None and ny is not None and cur_obj in objs:
            b = objs[cur_obj]
            l = math.hypot(nx - x, ny - y) if x is not None else 0.0
            b[0] += 1
            b[1] += l
            b[2][0] = min(b[2][0], nx); b[2][1] = max(b[2][1], nx)
            b[2][2] = min(b[2][2], ny); b[2][3] = max(b[2][3], ny)
            # layer approximate via ;LAYER_CHANGE count? skip
        x, y = nx, ny
    keys = ("exclude_object", "reduce_infill_retraction",
            "gcode_flavor", "gcode_label_objects", "print_sequence",
            "different_settings_to_system")
    out = {k: echo.get(k) for k in keys if k in echo}
    print(f"{LOG} {path.name} echo={out}")
    print(f"{LOG} {path.name} defines={objs.get('__define__', 0)} "
          f"objs={ {k: (v[0], round(v[1], 1), [round(z, 2) for z in v[2]]) for k, v in objs.items() if k != '__define__'} }")
    print(f"{LOG} {path.name} print_objects="
          f"{ {k: v for k, v in print_objs.items()} }")
    return {"echo": out, "objs": objs, "print_objs": dict(print_objs)}


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_273_travel_speed_combo as c273
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args(); args.model = None
    out_dir = Path(args.datadir).parent
    g0 = out_dir / "probe297c_g0.gcode"
    gex = out_dir / "probe297c_ex.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        ok_cube = c273.add_cube(session)
        time.sleep(1.5)
        ok_clone, n_obj = c273.clone_once(session)
        print(f"{LOG} add_cube={ok_cube} clone={ok_clone} n_obj={n_obj}")
        sliced0 = c290.slice_export(session, g0, "baseline")
        b0 = analyze(g0) if g0.exists() else None

        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.2)
        # Objects scope likely active after clone
        rows = c286.ocr_rows_band(session, 550, 720, x0=0, x1x=430, scale=3)
        print(f"{LOG} tree rows={rows}")
        if not any("cube" in t.lower() for _y, t in rows):
            sc = c286.click_scope(session, "Objects")
            print(f"{LOG} click Objects scope={sc}")
            time.sleep(1.5)
            rows = c286.ocr_rows_band(session, 550, 720, x0=0, x1x=430, scale=3)
            print(f"{LOG} tree rows2={rows}")
        cube_rows = [y for y, t in rows if "cube" in t.lower()]
        y_row = cube_rows[0] if cube_rows else 606
        print(f"{LOG} cube_rows={cube_rows} click first row icon @(325,{y_row})")
        winutil.user32.SetCursorPos(325, y_row)
        time.sleep(0.3)
        winutil.real_click_screen(325, y_row)
        time.sleep(1.5)
        rows2 = c286.ocr_rows_band(session, 550, 720, x0=0, x1x=430, scale=3)
        print(f"{LOG} tree rows after toggle={rows2}")
        sw, sh, buf = winutil.screen_grab()
        import cv2
        import numpy as np
        img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                           cv2.COLOR_BGRA2BGR)
        cv2.imwrite(str(out_dir / "probe297c_after_toggle.png"), img)
        sliced_ex = c290.slice_export(session, gex, "excluded")
        b_ex = analyze(gex) if gex.exists() else None
        print(f"{LOG} excluded slice={sliced_ex}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
