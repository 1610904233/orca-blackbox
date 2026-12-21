#!/usr/bin/env python3
# probe_292_calib2.py — Global scope, set print_sequence=by object, find
# extruder clearance fields in Printer settings, slice combo.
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

LOG = "[p292b]"


def parse_gcode(path):
    txt = path.read_text(errors="replace")
    echo = {}
    for raw in txt.splitlines():
        m = re.match(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$", raw.strip())
        if m and m.group(1) not in echo:
            echo[m.group(1)] = m.group(2).strip()
    print(f"{LOG} echo ps={echo.get('print_sequence')!r} "
          f"radius={echo.get('extruder_clearance_radius')!r} "
          f"height_rod={echo.get('extruder_clearance_height_to_rod')!r} "
          f"height_lid={echo.get('extruder_clearance_height_to_lid')!r}")
    lines = txt.splitlines()
    cur_obj = "?"
    layer = -1
    layer_objs = defaultdict(list)
    objs = {}
    x = y = None
    cur_tool = None
    for raw in lines:
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            layer += 1
            continue
        m = re.search(r"EXCLUDE_OBJECT_START NAME=([^\s]+)", s)
        if m:
            cur_obj = m.group(1)
            objs.setdefault(cur_obj, [1e9, -1e9, 1e9, -1e9, 0, set()])
            objs[cur_obj][5].add(layer)
            if cur_obj not in layer_objs[layer]:
                layer_objs[layer].append(cur_obj)
            continue
        if s.startswith("EXCLUDE_OBJECT_END"):
            cur_obj = "?"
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
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        if e > 0 and cur_obj in objs:
            b = objs[cur_obj]
            b[0] = min(b[0], nx); b[1] = max(b[1], nx)
            b[2] = min(b[2], ny); b[3] = max(b[3], ny); b[4] += 1
        x, y = nx, ny
    print(f"{LOG} layers={layer+1} objects={len(objs)} "
          f"multi_obj_layers={sum(1 for v in layer_objs.values() if len(v)>1)}")
    for o, b in sorted(objs.items()):
        print(f"{LOG} obj {o} bbox=({b[0]:.2f},{b[1]:.2f},{b[2]:.2f},{b[3]:.2f}) "
              f"size=({b[1]-b[0]:.2f},{b[3]-b[2]:.2f}) moves={b[4]} "
              f"layers={len(b[5])} minL={min(b[5])} maxL={max(b[5])}")
    keys = sorted(objs)
    if len(keys) == 2:
        a, b = objs[keys[0]], objs[keys[1]]
        dx = max(a[0]-b[1], b[0]-a[1], 0)
        dy = max(a[2]-b[3], b[2]-a[3], 0)
        print(f"{LOG} object bbox XY gaps dx={dx:.2f} dy={dy:.2f}")
    # order of object layer blocks
    seq = []
    for l in sorted(layer_objs):
        for o in layer_objs[l]:
            if not seq or seq[-1] != o:
                seq.append(o)
    print(f"{LOG} object sequence blocks={len(seq)} first={seq[:8]}")
    return echo, objs, layer_objs


def click_tab_word(pd, targets):
    from harness import winutil
    import material_settings_util as M
    words = M.capture_words(pd)
    for t, x, y, w, h in words:
        if y < 110 and any(q.lower() in t.lower() for q in targets):
            sx, sy = winutil.client_to_screen(pd, x + w // 2, y + h // 2)
            winutil.real_click_screen(sx, sy)
            time.sleep(1.5)
            print(f"{LOG} clicked printer tab word={t!r} @({sx},{sy})")
            return t
    return None


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_273_travel_speed_combo as c273
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp, winutil, mixing_util, mix_dialog_util as mdu
    import material_settings_util as M
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g0 = Path(args.datadir).parent / "probe292_g0.gcode"
    g1 = Path(args.datadir).parent / "probe292_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_cube={c273.add_cube(session)}")
        time.sleep(1.0)
        ok_clone, n_obj = c273.clone_once(session)
        print(f"{LOG} clone={ok_clone} n_obj={n_obj}")
        sliced0 = c290.slice_export(session, g0, "baseline")
        print(f"{LOG} baseline slice={sliced0} size={g0.stat().st_size if g0.exists() else 0}")
        if g0.exists():
            parse_gcode(g0)
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} scope global={c286.click_scope(session, 'Global')}")
        time.sleep(1.0)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        print(f"{LOG} tab others={pp.click_tab(session, 'Others', 'skirt', timeout_s=20.0)}")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        print(f"{LOG} rows={c290.rows_now(session)}")
        y, txt = c290.find_row(session, lambda t: "print sequence" in t,
                               max_down=30)
        print(f"{LOG} print_sequence row y={y} txt={txt!r}")
        if y is not None:
            for c in c290.row_controls(session, y):
                print(f"{LOG} ps ctl text={c['text']!r} cls={c['cls']!r} "
                      f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']}")
        ok_ps, before_ps, after_ps, tps = c290.select_enum_row(
            session, lambda t: "print sequence" in t, "object", "print_seq")
        print(f"{LOG} select by object ok={ok_ps} {before_ps!r}->{after_ps!r}")
        print(f"{LOG} toplevels={[(c, t) for c, t, r, h in mixing_util.toplevel(session.pid)]}")
        # Printer settings dialog: click word 'Extruder1' then scan; then Motion
        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.3)
        winutil.real_click_screen(383, 158)
        time.sleep(2.0)
        pd = next((h for c, t, r, h in mixing_util.toplevel(session.pid)
                   if c == "#32770" and "printer" in (t or "").lower()), None)
        print(f"{LOG} printer dialog={pd}")
        if pd:
            winutil.force_set_foreground(pd)
            time.sleep(0.4)
            rows = M.rows_of(M.capture_words(pd))
            print(f"{LOG} printer top={rows[:8]}")
            for tab in (("Extruder1", "Extruder 1", "Extruder"),
                        ("Motion", "M")):
                w = click_tab_word(pd, tab)
                print(f"{LOG} tabword={w!r}")
                rows = M.rows_of(M.capture_words(pd))
                print(f"{LOG} tab rows={rows[:45]}")
                # scroll dialog and collect clearance hits
                hits = []
                for k in range(8):
                    for yy, tt in rows:
                        if any(q in tt.lower() for q in
                               ("clearance", "rod", "radius", "lid")):
                            if tt not in hits:
                                hits.append(tt)
                    if hits:
                        break
                    M.wheel_dialog(pd, 4, -120)
                    time.sleep(0.4)
                    rows = M.rows_of(M.capture_words(pd))
                print(f"{LOG} tab hits={hits}")
                if hits:
                    print(f"{LOG} tab rows after scroll={rows[:35]}")
                    break
            winutil.close_window(pd)
            time.sleep(1.0)
        sliced1 = c290.slice_export(session, g1, "combo")
        print(f"{LOG} combo slice={sliced1} size={g1.stat().st_size if g1.exists() else 0}")
        if g1.exists():
            parse_gcode(g1)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
