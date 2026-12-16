#!/usr/bin/env python3
# probe_270_calib.py — calibrate #270 (cube; Speed > initial layer speeds):
# scan Speed page rows, set initial_layer_speed=30 /
# initial_layer_infill_speed=40 / initial_layer_travel_speed=150, slice
# baseline + combo, print echo and first-layer F by type/travel. diag-only.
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

LOG = "[p270cal]"
KEYS = ("initial_layer_speed", "initial_layer_infill_speed",
        "initial_layer_travel_speed", "outer_wall_speed", "inner_wall_speed",
        "sparse_infill_speed", "top_surface_speed", "travel_speed",
        "initial_layer_line_width", "initial_layer_print_height",
        "layer_height", "wall_loops", "sparse_infill_density")


def parse_gcode(txt):
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    layers = defaultdict(list)
    cur_z = 0.0
    cur_type = None
    f_now = None
    x = y = None
    for raw in txt.splitlines():
        s = raw.strip()
        m = re.match(r";TYPE:(.+)$", s)
        if m:
            cur_type = m.group(1).strip()
            continue
        m = re.match(r";Z:([0-9.]+)", s)
        if m:
            cur_z = float(m.group(1))
            continue
        if not s.startswith(("G0 ", "G1 ")):
            continue
        mf = re.search(r"\bF(-?[0-9.]+)", s)
        if mf:
            f_now = float(mf.group(1))
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        me = re.search(r"\bE(-?[0-9.]+)", s)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y) if x is not None else 0.0
        ext = me is not None and float(me.group(1)) > 0
        layers[cur_z].append(dict(x0=x, y0=y, x=nx, y=ny, l=l,
                                  t=cur_type if ext else "TRAVEL",
                                  f=f_now))
        x, y = nx, ny
    return echo, layers


def f_stats(layers, z):
    ext = Counter()
    ext_len = defaultdict(float)
    trv = Counter()
    trv_len = defaultdict(float)
    for s in layers.get(z, []):
        f = round(s["f"] or 0)
        if s["t"] == "TRAVEL":
            trv[f] += 1
            trv_len[f] += s["l"]
        else:
            ext[(s["t"], f)] += 1
            ext_len[(s["t"], f)] += s["l"]
    return dict(ext=sorted(((t, f, ext[(t, f)], round(ext_len[(t, f)], 1))
                            for (t, f) in ext),
                           key=lambda q: -q[3])[:12],
                travel=[(f, round(trv_len[f], 1), trv[f])
                        for f, _ in sorted(trv_len.items(),
                                           key=lambda kv: -kv[1])[:8]])


def path_sig(layers):
    out = {}
    for z, segs in layers.items():
        # ignore F (speed) but keep geometry/type/length
        out[round(z, 3)] = tuple(
            (s["t"], round(s["x0"], 3), round(s["y0"], 3),
             round(s["x"], 3), round(s["y"], 3))
            for s in segs if s["t"] != "TRAVEL" or s["l"] > 0.5)
    return out


def add_cube(session):
    import m7_common as m7
    import m8x_240_arrange_plate as c240
    menu = c240.open_plate_menu(session)
    if not menu:
        return False
    sub = m7.click_menu_row(session, menu[0], menu[1], "Add Primitive",
                            nested=True)
    if not sub:
        m7.dismiss_menus(session)
        return False
    _idx, (shwnd, shmenu) = sub
    ok = m7.click_menu_row(session, shwnd, shmenu, "Cube") is not None
    m7.dismiss_menus(session)
    time.sleep(2.0)
    return ok


def open_speed_page(session):
    from harness import process_panel as pp
    for attempt in range(3):
        tab = pp.click_tab(session, "Speed", "first layer")
        print(f"{LOG} Speed tab attempt{attempt}={tab}")
        if tab:
            return True
        time.sleep(1.5)
    return False


def speed_viewport(session):
    from harness import process_panel as pp
    vp = pp.options_viewport(session)
    if vp:
        return vp
    cands = [(r, h) for t, c, r, h, lx, ly in pp.kids(session)
             if c == "wxWindowNR" and t.strip() == "panel"
             and 380 <= (r[2] - r[0]) <= 440
             and 50 <= (r[3] - r[1]) <= 600 and lx < 430]
    return max(cands, key=lambda rh: rh[0][1]) if cands else None


def top_row(session, matcher):
    """Speed page top rows (First layer group) sit in the top band; reset
    scroll to top and match one OCR row."""
    from harness import process_panel as pp
    pp.neutralize_focus(session)
    vp = speed_viewport(session)
    if vp:
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
    words = pp.ocr_band(session)
    rows = {}
    for w, x, y, ww, hh in words:
        rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
    for key in sorted(rows):
        toks = sorted(rows[key], key=lambda t: t[1])
        txt = " ".join(t[0] for t in toks)
        if matcher(txt.lower()):
            y_row = toks[0][2] + toks[0][4] // 2
            rect = (toks[0][1], toks[0][2],
                    toks[-1][1] + toks[-1][3],
                    toks[-1][2] + toks[-1][4])
            return rect, y_row, txt
    print(f"{LOG} top_row miss; words="
          f"{[(w, x, y) for w, x, y, ww, hh in words]}")
    return None, None, ""


def edit_near_row(session, y_row, tol=30):
    from harness import process_panel as pp
    f = pp.frect(session)
    best = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "Edit" or not pp.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        if not (40 <= w <= 140 and 12 <= hh <= 26):
            continue
        cy = (r[1] + r[3]) // 2 - f[1]
        if abs(cy - y_row) <= tol and 180 <= lx <= 340:
            if best is None or abs(cy - y_row) < best[0]:
                best = (abs(cy - y_row), r, h, cy)
    return (best[1], best[2]) if best else (None, None)


def set_row_float(session, matcher, value):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    rect, y_row, txt = top_row(session, matcher)
    print(f"{LOG} float row {txt!r} rect={rect} y={y_row}")
    if not y_row:
        return False, None, None
    r, h = edit_near_row(session, y_row)
    if not h:
        print(f"{LOG} no edit near y={y_row}")
        return False, None, None
    old = mdu.edit_value(h)
    new = pp.real_edit_set(session, r, h, value)
    pp.neutralize_focus(session)
    return bool(new and new.startswith(value)), old, new


def main() -> int:
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp
    from m2_slice_chain import wait_slicing_done
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)
    import m8x_266_wall_loops_thin_wall_combo as c266

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g0 = Path(args.datadir).parent / "probe270_g0.gcode"
    g1 = Path(args.datadir).parent / "probe270_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_cube={add_cube(session)}")
        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=180)
        ok0, _ = export_and_check(session, g0, timeout_s=120)
        print(f"{LOG} base slice={sliced0} export={ok0}")
        if ok0:
            e0, l0 = parse_gcode(g0.read_text(errors="replace"))
            print(f"{LOG} base echo={e0}")
            for z in (0.0, 0.25, 0.45):
                print(f"{LOG} base z={z} fstats={f_stats(l0, z)}")
        if not (sliced0 and ok0):
            return 1

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        print(f"{LOG} strength_open={c266.open_strength_page(session)}")
        print(f"{LOG} speed_open={open_speed_page(session)}")
        # dump first few bands of Speed page
        pp.neutralize_focus(session)
        vp = speed_viewport(session)
        print(f"{LOG} speed_vp={vp}")
        if vp:
            pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
            time.sleep(0.8)
        for k in range(3):
            words = pp.ocr_band(session)
            rows = {}
            for w, x, y, ww, hh in words:
                rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
            print(f"{LOG} band[{k}]="
                  f"{[' '.join(t[0] for t in sorted(v, key=lambda q: q[1])) for _k, v in sorted(rows.items())]}")
            if vp:
                pp.wheel_viewport(session, vp, 2, delta=-120)
                time.sleep(0.5)

        ok_ls, old_ls, new_ls = set_row_float(
            session, lambda t: "first layer" in t and "infill" not in t
            and "travel" not in t, "30")
        print(f"{LOG} initial_layer_speed {old_ls!r}->{new_ls!r} "
              f"ok={ok_ls}")
        time.sleep(1.5)
        ok_is, old_is, new_is = set_row_float(
            session, lambda t: "first layer infill" in t, "40")
        print(f"{LOG} initial_layer_infill_speed {old_is!r}->{new_is!r} "
              f"ok={ok_is}")
        time.sleep(1.5)
        ok_lt, old_lt, new_lt = set_row_float(
            session, lambda t: "initial layer travel" in t
            or "first layer travel" in t, "150")
        print(f"{LOG} initial_layer_travel_speed {old_lt!r}->{new_lt!r} "
              f"ok={ok_lt}")
        time.sleep(2.5)
        print(f"{LOG} ui_ok ls={ok_ls} is={ok_is} lt={ok_lt}")

        state = m7.wait_slice_button_ready(session, timeout_s=120)
        print(f"{LOG} slice button state={state!r}")
        if state == "done":
            started = m7.click_slice_again(session)
            time.sleep(8.0)
            sliced1 = bool(started) and wait_slicing_done(
                session, timeout_s=180)[0]
            time.sleep(1.5)
        else:
            sliced1 = slice_and_wait(session, model_arrived=True,
                                     timeout_s=180)
        ok1, _ = export_and_check(session, g1, timeout_s=120)
        print(f"{LOG} combo slice={sliced1} export={ok1}")
        if ok1:
            e1, l1 = parse_gcode(g1.read_text(errors="replace"))
            print(f"{LOG} combo echo={e1}")
            for z in (0.0, 0.25, 0.45):
                print(f"{LOG} combo z={z} fstats={f_stats(l1, z)}")
            s0, s1 = path_sig(l0), path_sig(l1)
            changed = [z for z in sorted(set(s0) | set(s1))
                       if s0.get(z) != s1.get(z)]
            print(f"{LOG} path changed layers={len(changed)} "
                  f"sample={changed[:10]}")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
