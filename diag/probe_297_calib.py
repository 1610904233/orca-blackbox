#!/usr/bin/env python3
# probe_297_calib.py — #297 calibration: defaults/UI states for
# exclude_object & reduce_infill_retraction; compare reduce 0 vs 1 G-code
# retractions per feature; inspect object context menu for Exclude action.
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

LOG = "[p297]"
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")


def analyze(path):
    txt = path.read_text(errors="replace")
    lines = txt.splitlines()
    echo = {}
    for raw in lines:
        m = ECHO_RE.match(raw.strip())
        if m and m.group(1) not in echo:
            echo[m.group(1)] = m.group(2).strip()
    layers = 0
    cur_type = "?"
    cur_obj = None
    objs = {}
    retract_by_type = Counter()
    retract_len_by_type = defaultdict(float)
    wipe_by_type = Counter()
    retract_with_obj = Counter()
    ext_by_obj = Counter()
    ext_by_type = Counter()
    n_neg = 0
    n_wipe = 0
    n_exclude_start = 0
    n_exclude_end = 0
    n_define = 0
    for raw in lines:
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            layers += 1
            continue
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            continue
        if s == ";WIPE_START":
            wipe_by_type[cur_type] += 1
            n_wipe += 1
            continue
        if "EXCLUDE_OBJECT_DEFINE" in s:
            n_define += 1
            continue
        m = re.search(r"EXCLUDE_OBJECT_START NAME=([^\s;]+)", s)
        if m:
            cur_obj = m.group(1)
            objs.setdefault(cur_obj, [0, 0.0])
            n_exclude_start += 1
            continue
        if "EXCLUDE_OBJECT_END" in s:
            n_exclude_end += 1
            cur_obj = None
            continue
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        rest = s[3:]
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        if not me:
            continue
        e = float(me.group(1))
        if e < 0:
            n_neg += 1
            retract_by_type[cur_type] += 1
            retract_len_by_type[cur_type] += -e
            if cur_obj:
                retract_with_obj[cur_obj] += 1
        elif e > 0:
            ext_by_type[cur_type] += 1
            if cur_obj:
                ext_by_obj[cur_obj] += 1
                objs[cur_obj][0] += 1
                objs[cur_obj][1] += e
    keys = ("exclude_object", "reduce_infill_retraction",
            "gcode_flavor", "gcode_label_objects", "gcode_comments",
            "print_sequence", "sparse_infill_density", "enable_support",
            "support_type", "layer_height", "print_settings_id",
            "different_settings_to_system")
    return {
        "echo": {k: echo.get(k) for k in keys if k in echo},
        "layers": layers, "lines": len(lines),
        "n_define": n_define,
        "n_start": n_exclude_start, "n_end": n_exclude_end,
        "objs": {k: (v[0], round(v[1], 4)) for k, v in objs.items()},
        "ext_by_obj": dict(ext_by_obj),
        "ext_by_type": dict(ext_by_type),
        "retract_total": n_neg, "wipe_total": n_wipe,
        "retract_by_type": dict(retract_by_type),
        "retract_len_by_type": {k: round(v, 3) for k, v in retract_len_by_type.items()},
        "wipe_by_type": dict(wipe_by_type),
        "retract_with_obj": dict(retract_with_obj),
    }


def set_check(session, matcher, tag, want=True):
    from harness import process_panel as pp
    import m8x_290_skirt_draft_shield_combo as c290
    y, txt = c290.find_row(session, matcher, max_down=50)
    print(f"{LOG} {tag} row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    cbs = pp.row_checkboxes(session, y)
    if not cbs:
        for dy in (10, -10, 14, -14):
            cbs = pp.row_checkboxes(session, y + dy)
            if cbs:
                print(f"{LOG} {tag} checkbox via dy={dy}")
                break
    if not cbs:
        print(f"{LOG} {tag} no checkbox row={txt!r}")
        return False, None, None, txt
    r, h = cbs[0]
    before = pp.checked_state(session, r)
    state = before > pp.CHECKED_FRACTION
    if state != want:
        pp.real_click(r)
        time.sleep(1.2)
    after = pp.checked_state(session, r)
    state2 = after > pp.CHECKED_FRACTION
    print(f"{LOG} {tag} checked {before:.2f}->{after:.2f} state={state2}")
    return state2 == want, before, state2, txt


def dump_object_menu(session):
    import m7_common as m7
    import m8x_152 as c152
    from harness import winutil
    pt = m7.select_object_strict(session)
    print(f"{LOG} select pt={pt}")
    if not pt:
        return None, []
    sx, sy = m7.client(session, pt[0], pt[1])
    winutil.force_set_foreground(session.hwnd)
    time.sleep(0.3)
    winutil.user32.SetCursorPos(sx, sy)
    time.sleep(0.3)
    winutil.real_click_screen(sx, sy)
    time.sleep(0.6)
    winutil.real_right_click_screen(sx, sy)
    got = c152._poll_menu_at(session, sx, sy, timeout_s=4.0)
    if not got:
        print(f"{LOG} no object menu")
        return None, []
    labels = [l for _i, l in m7.list_menu(got[1])]
    print(f"{LOG} object menu rows={labels}")
    return got, labels


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_273_travel_speed_combo as c273
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args(); args.model = None
    out_dir = Path(args.datadir).parent
    g0 = out_dir / "probe297_g0.gcode"
    g_off = out_dir / "probe297_red0.gcode"
    g_on = out_dir / "probe297_red1.gcode"
    g_ex = out_dir / "probe297_excluded.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        ok_cube = c273.add_cube(session)
        time.sleep(1.5)
        ok_clone, n_obj = c273.clone_once(session)
        print(f"{LOG} add_cube={ok_cube} clone={ok_clone} n_obj={n_obj}")
        sliced0 = c290.slice_export(session, g0, "baseline")
        a0 = analyze(g0) if g0.exists() else None
        print(f"{LOG} baseline slice={sliced0} echo={a0['echo'] if a0 else None}")
        if a0:
            print(f"{LOG} baseline layers={a0['layers']} lines={a0['lines']} "
                  f"defs={a0['n_define']} start/end={a0['n_start']}/{a0['n_end']} "
                  f"objs={a0['objs']} ext_by_obj={a0['ext_by_obj']}")
            print(f"{LOG} baseline retract total={a0['retract_total']} "
                  f"by_type={a0['retract_by_type']} wipe={a0['wipe_by_type']}")
            print(f"{LOG} baseline retract_len={a0['retract_len_by_type']}")

        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.2)
        print(f"{LOG} scope global={c286.click_scope(session, 'Global')}")
        time.sleep(1.0)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        print(f"{LOG} others={pp.click_tab(session, 'Others', 'skirt', timeout_s=20.0)}")
        time.sleep(1.0)
        # report default states then toggle reduce off/on
        ok_ex_row, ex_b, ex_a, ex_txt = set_check(
            session, lambda t: "exclude objects" in t, "exclude_row", True)
        ok_red_row, red_b, red_a, red_txt = set_check(
            session, lambda t: "reduce infill retraction" in t,
            "reduce_row_keep1", True)
        # toggle off -> slice red0
        ok_off, b_off, a_off, t_off = set_check(
            session, lambda t: "reduce infill retraction" in t,
            "reduce_off", False)
        sliced_off = c290.slice_export(session, g_off, "red0")
        # toggle on -> slice red1
        ok_on, b_on, a_on, t_on = set_check(
            session, lambda t: "reduce infill retraction" in t,
            "reduce_on", True)
        sliced_on = c290.slice_export(session, g_on, "red1")
        a_off = analyze(g_off) if g_off.exists() else None
        a_on = analyze(g_on) if g_on.exists() else None
        for tag, ax, sl in (("red0", a_off, sliced_off), ("red1", a_on, sliced_on)):
            if ax:
                print(f"{LOG} {tag} slice={sl} echo={ax['echo']}")
                print(f"{LOG} {tag} retract total={ax['retract_total']} "
                      f"by_type={ax['retract_by_type']} "
                      f"wipe={ax['wipe_by_type']} "
                      f"retract_len={ax['retract_len_by_type']}")
                print(f"{LOG} {tag} ext_by_obj={ax['ext_by_obj']} "
                      f"defs={ax['n_define']} start/end={ax['n_start']}/{ax['n_end']}")
        if a_off and a_on:
            diffs = {k: (a_off["retract_by_type"].get(k, 0),
                         a_on["retract_by_type"].get(k, 0))
                     for k in set(a_off["retract_by_type"]) |
                     set(a_on["retract_by_type"])
                     if a_off["retract_by_type"].get(k, 0)
                     != a_on["retract_by_type"].get(k, 0)}
            print(f"{LOG} retract diffs red0->red1={diffs} "
                  f"total {a_off['retract_total']}->{a_on['retract_total']}")

        # inspect object context menu
        print(f"{LOG} prepare3={c238.switch_to_prepare(session)}")
        time.sleep(1.0)
        got, labels = dump_object_menu(session)
        if got:
            hit = [l for l in labels if "exclude" in l.lower()
                   or "禁止" in l or "排除" in l]
            print(f"{LOG} exclude menu hits={hit}")
            if hit:
                idx = m7.click_menu_row(session, got[0], got[1], hit[0])
                print(f"{LOG} clicked exclude row idx={idx}")
                time.sleep(1.5)
                from harness import mixing_util
                tops = [(c, t, r) for c, t, r, h in
                        mixing_util.toplevel(session.pid) if h != session.hwnd]
                print(f"{LOG} after exclude toplevels={tops}")
                sliced_ex = c290.slice_export(session, g_ex, "excluded")
                a_ex = analyze(g_ex) if g_ex.exists() else None
                print(f"{LOG} excluded slice={sliced_ex} echo="
                      f"{a_ex['echo'] if a_ex else None}")
                if a_ex:
                    print(f"{LOG} excluded objs={a_ex['objs']} "
                          f"ext_by_obj={a_ex['ext_by_obj']} "
                          f"defs={a_ex['n_define']} "
                          f"start/end={a_ex['n_start']}/{a_ex['n_end']}")
        else:
            m7.dismiss_menus(session)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
