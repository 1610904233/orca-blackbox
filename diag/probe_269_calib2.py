#!/usr/bin/env python3
# probe_269_calib2.py — combo-only calibration for updated #269 (5 params):
# infill_combination=1, minimum_sparse_infill_area=10, bridge_angle=45,
# detect_narrow_internal_solid_infill=1, ensure_vertical_shell_thickness=1.
# Reuses baseline probe269_g0.gcode. diag-only.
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

LOG = "[p269c2]"
KEYS = ("infill_combination", "minimum_sparse_infill_area", "bridge_angle",
        "internal_bridge_angle", "detect_narrow_internal_solid_infill",
        "ensure_vertical_shell_thickness", "layer_height", "wall_loops",
        "sparse_infill_density", "sparse_infill_pattern",
        "sparse_infill_line_width", "top_shell_layers",
        "bottom_shell_layers", "bridge_flow", "internal_bridge_flow",
        "top_surface_pattern", "bottom_surface_pattern")


def parse_gcode(txt):
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    layers = defaultdict(list)
    cur_z = 0.0
    cur_type = None
    cur_w = None
    x = y = None
    for raw in txt.splitlines():
        s = raw.strip()
        m = re.match(r";TYPE:(.+)$", s)
        if m:
            cur_type = m.group(1).strip()
            continue
        m = re.match(r";WIDTH:([0-9.]+)", s)
        if m:
            cur_w = float(m.group(1))
            continue
        m = re.match(r";Z:([0-9.]+)", s)
        if m:
            cur_z = float(m.group(1))
            continue
        if not s.startswith(("G0 ", "G1 ")):
            continue
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        me = re.search(r"\bE(-?[0-9.]+)", s)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        if me is not None and float(me.group(1)) > 0:
            l = math.hypot(nx - x, ny - y) if x is not None else 0.0
            if l > 1e-6:
                layers[cur_z].append(dict(x0=x, y0=y, x=nx, y=ny,
                                          e=float(me.group(1)), t=cur_type,
                                          w=cur_w, l=l))
        x, y = nx, ny
    return echo, layers


def angle_stats(segs):
    angs = Counter()
    lens = []
    for s in segs:
        dx, dy = s["x"] - s["x0"], s["y"] - s["y0"]
        ln = math.hypot(dx, dy)
        if ln <= 0.2:
            continue
        ang = round(math.degrees(math.atan2(dy, dx)) % 180, 0)
        angs[ang] += ln
        lens.append(ln)
    tot = sum(angs.values()) or 1.0
    return dict(n=len(lens), total=round(tot, 1),
                top=[(int(a), round(v, 1)) for a, v in angs.most_common(6)],
                top_frac=round(angs.most_common(1)[0][1] / tot, 3)
                if angs else 0.0)


def analyze(txt):
    echo, layers = parse_gcode(txt)
    type_len = Counter()
    type_layers = defaultdict(set)
    obox = [1e9, 1e9, -1e9, -1e9]
    zs = sorted(layers)
    sparse_z_len = {}
    for z, segs in layers.items():
        for s in segs:
            if not s["t"]:
                continue
            type_len[s["t"]] += s["l"]
            type_layers[s["t"]].add(round(z, 3))
            if s["t"] == "Outer wall":
                obox[0] = min(obox[0], s["x0"], s["x"])
                obox[1] = min(obox[1], s["y0"], s["y"])
                obox[2] = max(obox[2], s["x0"], s["x"])
                obox[3] = max(obox[3], s["y0"], s["y"])
        sp = [s for s in segs if s["t"] == "Sparse infill"]
        if sp:
            sparse_z_len[round(z, 3)] = sum(s["l"] for s in sp)
    sparse_zs = sorted(sparse_z_len)
    zd = [round(b - a, 3) for a, b in zip(sparse_zs, sparse_zs[1:])]
    bridges = [s for z in zs for s in layers[z] if s["t"] == "Bridge"]
    ibridges = [s for z in zs for s in layers[z]
                if s["t"] == "Internal Bridge"]
    # per-layer TYPE signature for diff (lengths rounded to 0.5)
    sig = {}
    for z, segs in layers.items():
        d = defaultdict(float)
        for s in segs:
            if s["t"]:
                d[s["t"]] += s["l"]
        sig[round(z, 3)] = tuple(sorted((t, round(v)) for t, v in d.items()))
    return dict(echo=echo, nlayers=len(layers), zmax=max(zs) if zs else 0,
                type_len=type_len, type_layers=type_layers, obox=obox,
                sparse_zs=sparse_zs, sparse_z_len=sparse_z_len,
                sparse_zdiff=Counter(zd),
                bridge=angle_stats(bridges),
                ibridge=angle_stats(ibridges), sig=sig)


def dump(tag, a):
    print(f"{LOG} {tag} echo={a['echo']}")
    print(f"{LOG} {tag} layers={a['nlayers']} zmax={a['zmax']} "
          f"outer_bbox={[round(x, 2) for x in a['obox']]}")
    print(f"{LOG} {tag} types="
          f"{[(t, round(v, 1), len(a['type_layers'][t])) for t, v in a['type_len'].most_common()]}")
    print(f"{LOG} {tag} sparse_layers={len(a['sparse_zs'])} "
          f"zdiff={a['sparse_zdiff'].most_common(4)} "
          f"zs={a['sparse_zs'][:24]}")
    print(f"{LOG} {tag} bridge={a['bridge']} ibridge={a['ibridge']}")


def add_autodesk(session):
    import m7_common as m7
    import m8x_240_arrange_plate as c240
    menu = c240.open_plate_menu(session)
    if not menu:
        return False
    sub = m7.click_menu_row(session, menu[0], menu[1], "Add Handy models",
                            nested=True)
    if not sub:
        m7.dismiss_menus(session)
        return False
    _idx, (shwnd, shmenu) = sub
    ok = m7.click_menu_row(session, shwnd, shmenu,
                           "Autodesk FDM Test") is not None
    m7.dismiss_menus(session)
    time.sleep(8.0)
    return ok


def locate_advanced_row(session, matcher, max_down=14):
    """Scroll to the Strength 'Advanced' group title (window-based, no OCR)
    then OCR down a few notches to find a row."""
    from harness import process_panel as pp
    pp.scroll_group_into_view(session, "Advanced")
    pp.neutralize_focus(session)
    pp.scroll_group_into_view(session, "Advanced")
    vp = pp.options_viewport(session)
    for i in range(max_down):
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
        if i == 0:
            print(f"{LOG} adv band0="
                  f"{[' '.join(t[0] for t in sorted(v, key=lambda q: q[1])) for _k, v in sorted(rows.items())]}")
        if not vp:
            break
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.35)
    return None, None, ""


def set_adv_float(session, matcher, value):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    rect, y_row, txt = locate_advanced_row(session, matcher)
    print(f"{LOG} float row {txt!r} rect={rect} y={y_row}")
    if not y_row:
        return False, None, None
    hit = pp.option_edit_at(session, y_row)
    if not hit:
        for dy in (10, -10, 14, -14, 18, -18):
            hit = pp.option_edit_at(session, y_row + dy)
            if hit:
                print(f"{LOG} edit via y+{dy}")
                break
    if not hit:
        return False, None, None
    r, h = hit
    old = mdu.edit_value(h)
    new = pp.real_edit_set(session, r, h, value)
    pp.neutralize_focus(session)
    return bool(new and new.startswith(value)), old, new


def toggle_adv_checkbox(session, matcher):
    from harness import process_panel as pp
    rect, y, txt = locate_advanced_row(session, matcher)
    print(f"{LOG} checkbox row {txt!r} rect={rect} y={y}")
    if not y:
        return False, None, None, txt
    for dy in (0, 8, -8, 16, -16):
        cbs = pp.row_checkboxes(session, y + dy)
        if not cbs:
            continue
        r, _h = cbs[0]
        before = pp.checked_state(session, r)
        if before > pp.CHECKED_FRACTION:
            return True, before, before, txt
        pp.real_click(r)
        time.sleep(0.8)
        after = pp.checked_state(session, r)
        print(f"{LOG} cb dy={dy}: {before:.2f} -> {after:.2f}")
        if after > pp.CHECKED_FRACTION:
            return True, before, after, txt
    return False, None, None, txt


def main() -> int:
    import argparse
    import m7_common as m7
    from harness import process_panel as pp
    from m2_slice_chain import wait_slicing_done
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)
    import m8x_266_wall_loops_thin_wall_combo as c266

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g0 = Path(args.datadir).parent / "probe269_g0.gcode"
    g1 = Path(args.datadir).parent / "probe269_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_model={add_autodesk(session)}")
        print(f"{LOG} strength_open={c266.open_strength_page(session)}")
        print(f"{LOG} g0_exists={g0.exists()}")

        ok_ba, old_ba, new_ba = set_adv_float(
            session, lambda t: "external bridge" in t, "45")
        print(f"{LOG} bridge_angle(External bridge infill direction) "
              f"{old_ba!r}->{new_ba!r} ok={ok_ba}")
        time.sleep(1.5)
        ok_ms, old_ms, new_ms = set_adv_float(
            session, lambda t: "minimum sparse" in t, "10")
        print(f"{LOG} minimum_sparse_infill_area (Minimum sparse infill "
              f"threshold) {old_ms!r}->{new_ms!r} ok={ok_ms}")
        time.sleep(1.5)
        ok_ic, b_ic, a_ic, t_ic = toggle_adv_checkbox(
            session, lambda t: "infill combination" in t)
        print(f"{LOG} infill_combination ok={ok_ic} {b_ic}->{a_ic} "
              f"row={t_ic!r}")
        time.sleep(1.5)
        ok_dn, b_dn, a_dn, t_dn = toggle_adv_checkbox(
            session, lambda t: "narrow internal" in t)
        print(f"{LOG} detect_narrow ok={ok_dn} {b_dn}->{a_dn} "
              f"row={t_dn!r}")
        time.sleep(1.5)
        rect_ev, y_ev, txt_ev = locate_advanced_row(
            session, lambda t: "vertical shell" in t)
        print(f"{LOG} ensure_vertical_shell row={txt_ev!r} rect={rect_ev} "
              f"y={y_ev}")
        print(f"{LOG} ui_ok ba={ok_ba} ms={ok_ms} ic={ok_ic} "
              f"dn={ok_dn} evs_row={bool(txt_ev)}")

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
        ok1, _ = export_and_check(session, g1, timeout_s=120)
        print(f"{LOG} combo slice={sliced1} export={ok1}")
        if ok1:
            a0 = analyze(g0.read_text(errors="replace"))
            a1 = analyze(g1.read_text(errors="replace"))
            dump("base", a0)
            dump("combo", a1)
            print(f"{LOG} type_len diffs:")
            for t in sorted(set(a0["type_len"]) | set(a1["type_len"])):
                v0, v1 = a0["type_len"].get(t, 0), a1["type_len"].get(t, 0)
                if abs(v1 - v0) > 0.5:
                    print(f"{LOG}   {t}: {v0:.1f} -> {v1:.1f}")
            # layer type-diff summary
            changed = [z for z in sorted(set(a0["sig"]) | set(a1["sig"]))
                       if a0["sig"].get(z) != a1["sig"].get(z)]
            print(f"{LOG} layers with type diffs={len(changed)} "
                  f"sample={changed[:12]}")
            # per-layer sparse lengths for first 12 sparse layers base/combo
            print(f"{LOG} base sparse lens="
                  f"{[(z, round(a0['sparse_z_len'][z], 1)) for z in a0['sparse_zs'][:12]]}")
            print(f"{LOG} combo sparse lens="
                  f"{[(z, round(a1['sparse_z_len'][z], 1)) for z in a1['sparse_zs'][:12]]}")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
