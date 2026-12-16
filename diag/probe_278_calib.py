#!/usr/bin/env python3
# probe_278_calib.py — calibrate #278 (3DBenchy; Support > Raft):
# baseline, set raft params via UI (test support off then support on),
# slice/export each stage, inspect echo and raft/support G-code geometry.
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

LOG = "[p278cal]"
KEYS = ("enable_support", "support_type", "support_style",
        "support_threshold_angle", "support_on_build_plate_only",
        "support_critical_regions_only", "raft_layers",
        "raft_contact_distance", "raft_expansion",
        "raft_first_layer_density", "raft_first_layer_expansion",
        "layer_height")
OCR_BUDGET = 260
_ocr_used = [0]


def parse_echo(txt):
    out = {}
    for line in txt.splitlines():
        s = line.strip()
        for k in KEYS:
            pref = f"; {k} = "
            if s.startswith(pref):
                out[k] = s[len(pref):].strip()
    return out


def parse_gcode(txt):
    echo = parse_echo(txt)
    cur_type = None
    cur_z = 0.0
    x = y = None
    layers = defaultdict(list)
    type_len = defaultdict(float)
    type_layers = defaultdict(set)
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
        if not s.startswith(("G1 ", "G0 ")):
            continue
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        me = re.search(r"\bE(-?[0-9.]+)", s)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if not (me and float(me.group(1)) > 0
                and nx is not None and ny is not None and x is not None):
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y)
        if l <= 1e-6 or not cur_type:
            x, y = nx, ny
            continue
        z = round(cur_z, 3)
        layers[z].append((cur_type, x, y, nx, ny, l))
        type_len[cur_type] += l
        type_layers[cur_type].add(z)
        x, y = nx, ny
    return dict(echo=echo, layers=layers, type_len=dict(type_len),
                type_layers={k: sorted(v) for k, v in type_layers.items()})


def support_facts(g):
    sl = {t: v for t, v in g["type_len"].items()
          if "support" in t.lower() or "raft" in t.lower()}
    layers = set()
    for t, zs in g["type_layers"].items():
        if "support" in t.lower() or "raft" in t.lower():
            layers.update(zs)
    return dict(sup_types={t: round(v, 1) for t, v in sl.items()},
                sup_len=round(sum(sl.values()), 1),
                layers=len(layers),
                zmin=min(layers) if layers else None,
                zmax=max(layers) if layers else None)


def geometry_summary(g):
    bbox = [1e9, 1e9, -1e9, -1e9]
    for z, segs in g["layers"].items():
        for t, x0, y0, x1, y1, l in segs:
            if "support" in t.lower() or "raft" in t.lower():
                continue
            bbox[0] = min(bbox[0], x0, x1)
            bbox[1] = min(bbox[1], y0, y1)
            bbox[2] = max(bbox[2], x0, x1)
            bbox[3] = max(bbox[3], y0, y1)
    return bbox


def add_benchy(session):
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
    ok = m7.click_menu_row(session, shwnd, shmenu, "3DBenchy") is not None
    m7.dismiss_menus(session)
    time.sleep(8.0)
    return ok


def rows_now(session):
    from harness import process_panel as pp
    words = pp.ocr_band(session)
    rr = {}
    for w, x, y, ww, hh in words:
        rr.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
    out = []
    for _k, v in sorted(rr.items()):
        toks = sorted(v, key=lambda q: q[1])
        out.append((toks[0][2] + toks[0][4] // 2,
                    " ".join(t[0] for t in toks)))
    return out


def find_row(session, matcher, max_down=40, reset=True):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        return None, None, ""
    if reset:
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
    f = pp.frect(session)
    for _ in range(max_down):
        for y, txt in rows_now(session):
            if matcher(txt.lower()):
                return y, y, txt
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, None, ""


def set_float_row(session, matcher, value, tag):
    from harness import process_panel as pp, mix_dialog_util as mdu
    y, _y2, txt = find_row(session, matcher)
    print(f"{LOG} {tag} row={txt!r} y={y}")
    if y is None:
        return False, None, None
    hit = pp.option_edit_at(session, y)
    if not hit:
        for dy in (10, -10, 14, -14):
            hit = pp.option_edit_at(session, y + dy)
            if hit:
                break
    if not hit:
        return False, None, None
    r, h = hit
    old = mdu.edit_value(h)
    new = pp.real_edit_set(session, r, h, value)
    pp.neutralize_focus(session)
    print(f"{LOG} {tag} {old!r}->{new!r}")
    return bool(new and new.startswith(value)), old, new


def set_checkbox(session, matcher, want, tag):
    from harness import process_panel as pp
    y, _y2, txt = find_row(session, matcher)
    print(f"{LOG} {tag} row={txt!r} y={y}")
    if y is None:
        return False, None, None
    for dy in (0, 10, -10):
        cbs = pp.row_checkboxes(session, y + dy)
        if not cbs:
            continue
        r, h = cbs[0]
        before = pp.checked_state(session, r)
        state = before > pp.CHECKED_FRACTION
        if state == want:
            return True, before, state
        pp.real_click(r)
        time.sleep(0.8)
        after = pp.checked_state(session, r)
        state2 = after > pp.CHECKED_FRACTION
        print(f"{LOG} {tag} {before:.2f}->{after:.2f}")
        if state2 == want:
            return True, before, state2
    return False, None, None


def add_raft_ui(session):
    res = {}
    ok, old, new = set_float_row(
        session, lambda t: "raft layers" in t, "3", "raft_layers")
    res["raft_layers"] = (ok, old, new)
    time.sleep(2.5)
    # dump rows mentioning raft after layers>0
    vp = None
    from harness import process_panel as pp
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if vp:
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
    for _ in range(18):
        rr = rows_now(session)
        if "raft" in " ".join(t for _y, t in rr).lower():
            print(f"{LOG} raft_rows={rr}")
        if not vp:
            break
        from harness import winutil
        f = pp.frect(session)
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.25)
    ok, old, new = set_float_row(
        session, lambda t: "contact z distance" in t, "0.20",
        "raft_contact_distance")
    res["raft_contact_distance"] = (ok, old, new)
    time.sleep(1.5)
    ok, old, new = set_float_row(
        session, lambda t: "first layer density" in t, "100",
        "raft_first_layer_density")
    res["raft_first_layer_density"] = (ok, old, new)
    time.sleep(1.5)
    ok, old, new = set_float_row(
        session, lambda t: "first layer expansion" in t, "5",
        "raft_first_layer_expansion")
    res["raft_first_layer_expansion"] = (ok, old, new)
    time.sleep(1.5)
    ok, old, new = set_float_row(
        session, lambda t: "raft expansion" in t, "5",
        "raft_expansion")
    res["raft_expansion"] = (ok, old, new)
    time.sleep(1.5)
    return res


def slice_export(session, path):
    import m7_common as m7
    from m2_slice_chain import wait_slicing_done
    from m3_common import export_and_check, slice_and_wait
    state = m7.wait_slice_button_ready(session, timeout_s=120)
    print(f"{LOG} slice state={state!r}")
    if state == "done":
        started = m7.click_slice_again(session)
        time.sleep(8.0)
        sliced = bool(started) and wait_slicing_done(
            session, timeout_s=300)[0]
        time.sleep(1.5)
    else:
        sliced = slice_and_wait(session, model_arrived=True, timeout_s=300)
    ok, _b = export_and_check(session, path, timeout_s=120)
    print(f"{LOG} slice={sliced} export={ok} -> {path.name}")
    return sliced and ok


def report_gcode(txt, tag):
    g = parse_gcode(txt)
    sf = support_facts(g)
    bbox = geometry_summary(g)
    print(f"{LOG} {tag} echo="
          f"{ {k: g['echo'].get(k) for k in KEYS} }")
    print(f"{LOG} {tag} facts={sf} model_bbox={[round(v,2) for v in bbox]}")
    print(f"{LOG} {tag} type_len="
          f"{ {k: round(v,1) for k, v in g['type_len'].items() if 'support' in k.lower() or 'raft' in k.lower() or k in ('Inner wall','Outer wall')} }")
    # raft/support layer z ranges & xy extents for support/raft types
    for t in sorted(g["type_len"]):
        if "raft" in t.lower() or "support" in t.lower():
            zs = g["type_layers"][t]
            print(f"{LOG} {tag} {t}: layers {zs[:4]}..{zs[-3:]} n={len(zs)}")
    return g


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session, export_and_check, \
        slice_and_wait

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g0 = Path(args.datadir).parent / "probe278_g0.gcode"
    g1 = Path(args.datadir).parent / "probe278_g1.gcode"
    g2 = Path(args.datadir).parent / "probe278_g2.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={add_benchy(session)}")
        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=300)
        ok0, _b0 = export_and_check(session, g0, timeout_s=120)
        print(f"{LOG} baseline slice={sliced0} export={ok0}")
        if ok0:
            report_gcode(g0.read_text(errors="replace"), "base")
        c238.switch_to_prepare(session)
        time.sleep(2.0)
        pp.ensure_advanced(session, want=True)
        print(f"{LOG} support_tab={pp.click_tab(session, 'Support', 'support')}")
        res = add_raft_ui(session)
        print(f"{LOG} ui res={res}")
        print(f"{LOG} support off before slice echo?")
        if slice_export(session, g1):
            report_gcode(g1.read_text(errors="replace"), "combo_no_support")
        # now enable support and slice again
        c238.switch_to_prepare(session)
        time.sleep(2.0)
        pp.ensure_advanced(session, want=True)
        pp.click_tab(session, "Support", "support")
        time.sleep(1.5)
        ok_en, before_en, state_en = set_checkbox(
            session, lambda t: "enable support" in t, True, "enable_support")
        print(f"{LOG} enable_support ok={ok_en} {before_en}->{state_en}")
        time.sleep(2.5)
        # re-verify raft values / dump raft rows
        rr = rows_now(session)
        print(f"{LOG} after support top rows={rr[:30]}")
        if slice_export(session, g2):
            report_gcode(g2.read_text(errors="replace"), "combo_support")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
