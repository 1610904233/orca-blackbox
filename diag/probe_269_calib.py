#!/usr/bin/env python3
# probe_269_calib.py — calibrate #269 (Autodesk FDM Test; Strength>Advanced):
# dump Strength page rows, set infill_combination=1 /
# internal_bridge_support_thickness=0.6 / minimum_sparse_infill_area=10 /
# bridge_angle=45 / detect_narrow_internal_solid_infill=1 /
# ensure_vertical_shell_thickness=1, slice baseline + combo and print rich
# G-code diffs. diag-only.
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

LOG = "[p269cal]"
KEYS = ("infill_combination", "internal_bridge_support_thickness",
        "minimum_sparse_infill_area", "bridge_angle",
        "detect_narrow_internal_solid_infill",
        "ensure_vertical_shell_thickness", "layer_height", "wall_loops",
        "sparse_infill_density", "sparse_infill_line_width",
        "internal_bridge_flow", "bridge_flow", "top_shell_layers",
        "bottom_shell_layers")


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
        ang = round(math.degrees(math.atan2(dy, dx)) % 180, 1)
        angs[ang] += ln
        lens.append(ln)
    tot = sum(angs.values()) or 1.0
    return dict(n=len(lens), total=round(tot, 1),
                top=[(a, round(v, 1)) for a, v in angs.most_common(8)],
                top_frac=round(angs.most_common(1)[0][1] / tot, 3)
                if angs else 0.0)


def analyze(txt):
    echo, layers = parse_gcode(txt)
    type_len = Counter()
    type_layers = defaultdict(set)
    per_type_z = defaultdict(Counter)
    obox = [1e9, 1e9, -1e9, -1e9]
    zs = sorted(layers)
    sparse_z_len = {}
    for z, segs in layers.items():
        for s in segs:
            if not s["t"]:
                continue
            type_len[s["t"]] += s["l"]
            type_layers[s["t"]].add(round(z, 3))
            per_type_z[s["t"]][round(z, 3)] += s["l"]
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
    # internal bridge layers + neighbor layer type presence
    ib_zs = sorted(set(round(z, 3) for z in zs
                       for s in layers[z] if s["t"] == "Internal Bridge"))
    ib_ctx = []
    for z in ib_zs[:12]:
        ctx = {}
        for dz in (-0.4, -0.2, 0.0, 0.2):
            zz = min(zs, key=lambda q: abs(q - (z + dz))) if zs else None
            if zz is not None and abs(zz - (z + dz)) < 0.05:
                ts = sorted({s["t"] for s in layers[zz] if s["t"]})
                ctx[round(zz, 2)] = ts
        ib_ctx.append(ctx)
    return dict(echo=echo, nlayers=len(layers), zmax=max(zs) if zs else 0,
                type_len=type_len, type_layers=type_layers,
                obox=obox, sparse_zs=sparse_zs, sparse_z_len=sparse_z_len,
                sparse_zdiff=Counter(zd), bridge=angle_stats(bridges),
                ibridge=angle_stats(ibridges), ib_zs=ib_zs, ib_ctx=ib_ctx,
                per_type_z=per_type_z)


def dump_stats(tag, a):
    print(f"{LOG} {tag} echo={a['echo']}")
    print(f"{LOG} {tag} layers={a['nlayers']} zmax={a['zmax']} "
          f"outer_bbox={[round(x, 2) for x in a['obox']]}")
    print(f"{LOG} {tag} types="
          f"{[(t, round(v, 1), len(a['type_layers'][t])) for t, v in a['type_len'].most_common()]}")
    print(f"{LOG} {tag} sparse layers={len(a['sparse_zs'])} "
          f"zdiff={a['sparse_zdiff'].most_common(4)} "
          f"lens={[(z, round(a['sparse_z_len'][z], 1)) for z in a['sparse_zs'][:12]]}")
    print(f"{LOG} {tag} bridge={a['bridge']} ibridge={a['ibridge']}")
    print(f"{LOG} {tag} ib_zs={a['ib_zs'][:12]}")
    for i, ctx in enumerate(a["ib_ctx"][:4]):
        print(f"{LOG} {tag} ib_ctx[{i}]={ctx}")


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


def find_row(session, matcher, max_down=64):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        return None, None, ""
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    last_join = ""
    f = pp.frect(session)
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
        join = " ".join(w for w, *_ in words)
        if join != last_join:
            print(f"{LOG} scan[{i}] {join[:120]!r}")
            last_join = join
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.12)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, None, ""


def open_strength_page(session):
    from harness import process_panel as pp
    for attempt in range(4):
        tab = pp.click_tab(session, "Strength", "loop")
        if not tab:
            time.sleep(1.5)
            continue
        joined = " ".join(w.lower() for w, *_ in pp.ocr_band(session))
        print(f"{LOG} strength band{attempt}={joined[:110]!r}")
        if "thin wall" in joined:
            return True
        sw = pp.advanced_switch(session)
        if not sw:
            print(f"{LOG} Advanced switch not found")
            return False
        pp.real_click(sw[0])
        time.sleep(2.5)
    return False


def set_row_float(session, matcher, value):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    rect, y_row, txt = find_row(session, matcher)
    print(f"{LOG} float row {txt!r} rect={rect} y={y_row}")
    if not y_row:
        return False, None, None
    hit = pp.option_edit_at(session, y_row)
    if not hit:
        for dy in (10, -10, 14, -14):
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


def toggle_checkbox(session, matcher):
    from harness import process_panel as pp
    rect, y, txt = find_row(session, matcher)
    print(f"{LOG} checkbox row {txt!r} rect={rect} y={y}")
    if not y:
        return False, None, None, txt
    for dy in (0, 10, -10, 15, -15):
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
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp
    from m2_slice_chain import wait_slicing_done
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g0 = Path(args.datadir).parent / "probe269_g0.gcode"
    g1 = Path(args.datadir).parent / "probe269_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_model={add_autodesk(session)} "
              f"info={m7.object_info_text(session)[:80]!r}")
        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=300)
        ok0, _ = export_and_check(session, g0, timeout_s=120)
        print(f"{LOG} baseline slice={sliced0} export={ok0}")
        if ok0:
            dump_stats("base", analyze(g0.read_text(errors="replace")))
        if not (sliced0 and ok0):
            return 1

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        print(f"{LOG} open_strength={open_strength_page(session)}")

        # dump deep bands from top to bottom (8 bands x 5 notches)
        pp.neutralize_focus(session)
        vp = pp.options_viewport(session)
        if vp:
            pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
            time.sleep(0.8)
        for k in range(10):
            words = pp.ocr_band(session)
            rows = {}
            for w, x, y, ww, hh in words:
                rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
            print(f"{LOG} band[{k}]="
                  f"{[' '.join(t[0] for t in sorted(v, key=lambda q: q[1])) for _k, v in sorted(rows.items())]}")
            if not vp:
                break
            pp.wheel_viewport(session, vp, 5, delta=-120)
            time.sleep(0.6)

        results = {}
        ok_ic, b_ic, a_ic, t_ic = toggle_checkbox(
            session, lambda t: "infill combination" in t)
        print(f"{LOG} infill_combination ok={ok_ic} {b_ic}->{a_ic} "
              f"row={t_ic!r}")
        time.sleep(1.5)
        ok_ibst, old_ibst, new_ibst = set_row_float(
            session, lambda t: "internal bridge support" in t, "0.6")
        print(f"{LOG} internal_bridge_support_thickness {old_ibst!r}->"
              f"{new_ibst!r} ok={ok_ibst}")
        time.sleep(1.5)
        ok_msia, old_msia, new_msia = set_row_float(
            session, lambda t: "minimum sparse infill" in t, "10")
        print(f"{LOG} minimum_sparse_infill_area {old_msia!r}->"
              f"{new_msia!r} ok={ok_msia}")
        time.sleep(1.5)
        ok_ba, old_ba, new_ba = set_row_float(
            session, lambda t: "bridge angle" in t, "45")
        print(f"{LOG} bridge_angle {old_ba!r}->{new_ba!r} ok={ok_ba}")
        time.sleep(1.5)
        ok_dni, b_dni, a_dni, t_dni = toggle_checkbox(
            session, lambda t: "narrow internal" in t)
        print(f"{LOG} detect_narrow_internal_solid_infill ok={ok_dni} "
              f"{b_dni}->{a_dni} row={t_dni!r}")
        time.sleep(1.5)
        ok_evs, b_evs, a_evs, t_evs = toggle_checkbox(
            session, lambda t: "vertical shell" in t)
        print(f"{LOG} ensure_vertical_shell_thickness ok={ok_evs} "
              f"{b_evs}->{a_evs} row={t_evs!r}")
        time.sleep(2.5)
        print(f"{LOG} ui_ok ic={ok_ic} ibst={ok_ibst} msia={ok_msia} "
              f"ba={ok_ba} dni={ok_dni} evs={ok_evs}")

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
            dump_stats("combo", a1)
            print(f"{LOG} diff type_len:")
            for t in sorted(set(a0["type_len"]) | set(a1["type_len"])):
                v0, v1 = a0["type_len"].get(t, 0), a1["type_len"].get(t, 0)
                if abs(v1 - v0) > 0.5:
                    print(f"{LOG}   {t}: {v0:.1f} -> {v1:.1f}")
            print(f"{LOG} sparse layer count {len(a0['sparse_zs'])} -> "
                  f"{len(a1['sparse_zs'])}")
            print(f"{LOG} base sparse zs={a0['sparse_zs'][:30]}")
            print(f"{LOG} combo sparse zs={a1['sparse_zs'][:30]}")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
