#!/usr/bin/env python3
# probe_273_calib.py — calibrate #273 (Cube x2; Speed > Travel speed 500->300):
# clone cube to 2 objects, baseline slice/export, back to Process->Global,
# set travel_speed=300 via UI, reslice and compare travel/extrusion F + path.
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p273cal]"
KEYS = ("travel_speed", "initial_layer_travel_speed", "initial_layer_speed",
        "initial_layer_infill_speed", "outer_wall_speed", "inner_wall_speed",
        "sparse_infill_speed", "top_surface_speed",
        "internal_solid_infill_speed", "gap_infill_speed", "bridge_speed",
        "initial_layer_print_height", "layer_height", "wall_loops",
        "slow_down_layer_time", "slow_down_for_layer_cooling",
        "slow_down_min_speed")
OCR_BUDGET = 180
_ocr_used = [0]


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
        t = cur_type if ext else ("TRAVEL" if me is None else "RETRACT")
        layers[cur_z].append(dict(x0=x, y0=y, x=nx, y=ny, l=l,
                                  t=t, ext=ext, f=round(f_now or 0)))
        x, y = nx, ny
    return echo, layers


def f_hist(segs, kind, min_len=0.5):
    d = defaultdict(float)
    c = Counter()
    for s in segs:
        if s["l"] < min_len:
            continue
        if kind == "ext" and not s["ext"]:
            continue
        if kind == "travel" and s["t"] != "TRAVEL":
            continue
        d[s["f"]] += s["l"]
        c[s["f"]] += 1
    tot = sum(d.values()) or 1.0
    top = sorted(d.items(), key=lambda kv: -kv[1])[:6]
    return ([ (f, round(v, 1), round(v / tot, 3)) for f, v in top ],
            dict(c), round(tot, 2), dict(d))


def summarize(txt, tag):
    echo, layers = parse_gcode(txt)
    print(f"{LOG} {tag} echo="
          f"{ {k: echo.get(k) for k in ('travel_speed', 'initial_layer_travel_speed', 'initial_layer_speed', 'layer_height')} }")
    zs = sorted(layers)
    print(f"{LOG} {tag} layers={len(zs)} z0..z3={zs[:4]}")
    for z in zs[:4]:
        th, tc, tt, _ = f_hist(layers[z], "travel", min_len=0.5)
        eh, ec, et, _ = f_hist(layers[z], "ext", min_len=0.5)
        print(f"{LOG} {tag} z={z} travel top={th} tot={tt}")
        print(f"{LOG} {tag} z={z} ext top={eh[:3]} tot={et}")
    fz = None
    for z in zs:
        if any(s["ext"] and s["t"] in ("Outer wall", "Inner wall")
               for s in layers[z]):
            fz = z
            break
    nonfirst_trv = []
    nonfirst_ext = []
    for z in zs:
        if fz is not None and z <= fz + 1e-6:
            continue
        nonfirst_trv += [s for s in layers[z] if s["t"] == "TRAVEL"]
        nonfirst_ext += [s for s in layers[z] if s["ext"]]
    th, tc, tt, td = f_hist(nonfirst_trv, "travel", min_len=0.5)
    print(f"{LOG} {tag} nonfirst travel top={th} tot={tt} nF={len(td)}")
    per_layer_dom = []
    bad_layers = []
    for z in zs:
        if fz is not None and z <= fz + 1e-6:
            continue
        trv = [s for s in layers[z]
               if s["t"] == "TRAVEL" and s["l"] >= 0.5]
        c = defaultdict(float)
        for s in trv:
            c[s["f"]] += s["l"]
        if not c:
            continue
        dom = max(c.items(), key=lambda kv: kv[1])
        per_layer_dom.append((z, dom[0], round(dom[1] / sum(c.values()), 2)))
        if dom[0] != 18000:
            bad_layers.append((z, dom[0], round(dom[1], 1)))
    print(f"{LOG} {tag} nonfirst per-layer travel dom first5={per_layer_dom[:5]} "
          f"bad_dom={bad_layers[:10]} nbad={len(bad_layers)}")
    eh, ec, et, _ = f_hist(nonfirst_ext, "ext", min_len=0.5)
    print(f"{LOG} {tag} nonfirst ext top={eh[:4]} tot={et}")
    type_len = Counter()
    for s in nonfirst_ext:
        type_len[s["t"]] += s["l"]
    print(f"{LOG} {tag} nonfirst ext type len="
          f"{[(t, round(v, 1)) for t, v in type_len.most_common(8)]}")
    return dict(echo=echo, layers=layers, fz=fz, zs=zs)


def geom_sig(layers):
    return {round(z, 3): tuple(
        (s["t"], round(s["x0"], 3), round(s["y0"], 3),
         round(s["x"], 3), round(s["y"], 3), round(s["l"], 4))
        for s in segs if s["l"] > 1e-9)
        for z, segs in layers.items()}


def kind_speed_diff(a0, a1, pred, min_len=0.5):
    diff = []
    for z in sorted(set(a0["zs"]) | set(a1["zs"])):
        l0 = [(s["t"], s["f"], round(s["l"], 3))
              for s in a0["layers"].get(z, [])
              if pred(s) and s["l"] >= min_len]
        l1 = [(s["t"], s["f"], round(s["l"], 3))
              for s in a1["layers"].get(z, [])
              if pred(s) and s["l"] >= min_len]
        if l0 != l1:
            sr0 = sorted(set(f for _t, f, _l in l0))
            sr1 = sorted(set(f for _t, f, _l in l1))
            diff.append((z, len(l0), len(l1), sr0[:8], sr1[:8]))
    return diff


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


def clone_once(session):
    import m7_common as m7
    import m8x_241_auto_orient as c241
    import m8x_245_clone as c245
    pt = m7.select_object_strict(session)
    print(f"{LOG} select pt={pt}")
    if not pt:
        return False, 0
    dlg_hwnd, ctl = c245.open_clone(session, pt)
    print(f"{LOG} clone dialog hwnd={dlg_hwnd} ctl_keys={len(ctl or {})}")
    if not dlg_hwnd:
        return False, 0
    ok = c245.click_ctl(session, ctl, "OK")
    print(f"{LOG} clone click OK={ok}")
    time.sleep(2.0)
    n = c241.object_rows(session)
    print(f"{LOG} object_rows after clone={n}")
    return ok, n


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


def find_row(session, matcher, max_down=40):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = speed_viewport(session)
    if not vp:
        print(f"{LOG} no viewport")
        return None, None, ""
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    last_join = ""
    f = pp.frect(session)
    for i in range(max_down):
        _ocr_used[0] += 1
        if _ocr_used[0] > OCR_BUDGET:
            print(f"{LOG} OCR budget exceeded ({_ocr_used[0]}/{OCR_BUDGET})")
            return None, None, ""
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
        join = " ".join(w for w, *_ in words)
        if join != last_join:
            print(f"{LOG} scan[{i}] {join[:130]!r}")
            last_join = join
        vp = speed_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, None, ""


def set_row(session, matcher, value, tag):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    rect, y_row, txt = find_row(session, matcher)
    print(f"{LOG} {tag} row {txt!r} rect={rect} y={y_row}")
    if not y_row:
        return False, None, None
    f = pp.frect(session)
    best = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "Edit" or not pp.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        if not (40 <= w <= 140 and 12 <= hh <= 26):
            continue
        cy = (r[1] + r[3]) // 2 - f[1]
        if abs(cy - y_row) <= 30 and 180 <= lx <= 340:
            if best is None or abs(cy - y_row) < best[0]:
                best = (abs(cy - y_row), r, h)
    if not best:
        print(f"{LOG} {tag} no edit near y={y_row}")
        return False, None, None
    r, h = best[1], best[2]
    old = mdu.edit_value(h)
    new = pp.real_edit_set(session, r, h, value)
    pp.neutralize_focus(session)
    return bool(new and new.startswith(value)), old, new


def main() -> int:
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_254_layer_height_combo as c254
    from m2_slice_chain import wait_slicing_done
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)
    import m8x_266_wall_loops_thin_wall_combo as c266

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g0 = Path(args.datadir).parent / "probe273_g0.gcode"
    g1 = Path(args.datadir).parent / "probe273_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_cube={add_cube(session)}")
        ok_clone, n = clone_once(session)
        print(f"{LOG} clone ok={ok_clone} n={n}")
        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=300)
        ok0, _b0 = export_and_check(session, g0, timeout_s=120)
        print(f"{LOG} baseline slice={sliced0} export={ok0}")
        a0 = summarize(g0.read_text(errors="replace"), "base") if ok0 else None

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        try:
            print(f"{LOG} back_to_global={c254.back_to_global(session)}")
        except Exception as ex:
            print(f"{LOG} back_to_global err={ex!r}")
        ok_adv = False
        try:
            ok_adv = c266.open_strength_page(session)
        except Exception as ex:
            print(f"{LOG} open_strength err={ex!r}")
        ok_speed = open_speed_page(session)
        print(f"{LOG} adv={ok_adv} speed_tab={ok_speed}")
        if not ok_speed:
            return 1
        pp_mod = __import__("harness.process_panel", fromlist=["x"])
        pp_mod.neutralize_focus(session)
        vp = speed_viewport(session)
        if vp:
            pp_mod.wheel_viewport(session, vp, pp_mod.RESET_WHEEL_NOTCHES,
                                  delta=120)
            time.sleep(0.8)
        for k in range(8):
            words = pp_mod.ocr_band(session)
            rows = {}
            for w, x, y, ww, hh in words:
                rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
            out = []
            for _key, v in sorted(rows.items()):
                toks = sorted(v, key=lambda q: q[1])
                out.append((toks[0][2] + toks[0][4] // 2,
                            " ".join(t[0] for t in toks)))
            print(f"{LOG} band[{k}]={out}")
            if vp:
                pp_mod.wheel_viewport(session, vp, 2, delta=-120)
                time.sleep(0.45)
        ok_t, old_t, new_t = set_row(
            session,
            lambda t: ("travel" in t and "initial" not in t
                       and ("mm/s" in t or re.search(r"\d", t))),
            "300", "travel_speed")
        print(f"{LOG} travel_speed {old_t!r}->{new_t!r} ok={ok_t}")
        time.sleep(2.0)
        if not ok_t:
            return 1
        state = m7.wait_slice_button_ready(session, timeout_s=120)
        print(f"{LOG} slice button state={state!r}")
        if state == "done":
            started = m7.click_slice_again(session)
            time.sleep(8.0)
            sliced1 = bool(started) and wait_slicing_done(
                session, timeout_s=300)[0]
            time.sleep(1.5)
        else:
            sliced1 = slice_and_wait(session, model_arrived=True,
                                     timeout_s=300)
        ok1, _b1 = export_and_check(session, g1, timeout_s=120)
        print(f"{LOG} combo slice={sliced1} export={ok1}")
        if ok1 and a0:
            a1 = summarize(g1.read_text(errors="replace"), "combo")
            s0, s1 = geom_sig(a0["layers"]), geom_sig(a1["layers"])
            diff_layers = [z for z in sorted(set(s0) | set(s1))
                           if s0.get(z) != s1.get(z)]
            print(f"{LOG} geom diff layers={len(diff_layers)} "
                  f"first={diff_layers[:8]} total_layers={len(s0)}/{len(s1)}")
            for tag, pred in (
                    ("ext", lambda s: s["ext"]),
                    ("travel", lambda s: s["t"] == "TRAVEL"),
                    ("retract", lambda s: s["t"] == "RETRACT")):
                diffs = kind_speed_diff(a0, a1, pred)
                print(f"{LOG} {tag} speed diff layers={len(diffs)} "
                      f"first={diffs[:5]}")
            # count all non-first travel F values (no min_len) by length
            nf = []
            for z, segs in a1["layers"].items():
                if a1["fz"] is not None and z <= a1["fz"] + 1e-6:
                    continue
                nf += [s for s in segs if s["t"] == "TRAVEL" and s["l"] > 1e-6]
            c = defaultdict(float); cc = Counter()
            for s in nf:
                c[s["f"]] += s["l"]; cc[s["f"]] += 1
            print(f"{LOG} combo nonfirst travel all-moves F lens="
                  f"{sorted(((k, round(v, 1), cc[k]) for k, v in c.items()), key=lambda q: -q[1])[:10]}")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
