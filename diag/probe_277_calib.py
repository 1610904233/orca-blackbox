#!/usr/bin/env python3
# probe_277_calib.py — calibrate #277 (Autodesk FDM Test; Support page:
# enable_support=1 / threshold_angle=45 / type=normal(auto) /
# on_build_plate_only=0 / critical_regions_only=0).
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

LOG = "[p277cal]"
KEYS = ("enable_support", "support_threshold_angle", "support_type",
        "support_style", "support_on_build_plate_only",
        "support_critical_regions_only", "support_top_z_distance",
        "support_bottom_z_distance", "support_object_xy_distance",
        "detect_overhang_wall")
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
    type_len = defaultdict(float)
    type_layers = defaultdict(set)
    support_layers = defaultdict(list)  # z -> list of (x0,y0,x,y)
    overhangs = defaultdict(list)
    model_layers = defaultdict(list)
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
        if not cur_type or l <= 1e-6:
            x, y = nx, ny
            continue
        z = round(cur_z, 3)
        type_len[cur_type] += l
        type_layers[cur_type].add(z)
        if "support" in cur_type.lower():
            support_layers[z].append((x, y, nx, ny))
        else:
            model_layers[z].append((x, y, nx, ny))
            if cur_type == "Overhang wall":
                overhangs[z].append((x, y, nx, ny))
        x, y = nx, ny
    return dict(echo=echo, type_len=dict(type_len),
                type_layers={k: sorted(v) for k, v in type_layers.items()},
                support_layers=support_layers, model_layers=model_layers,
                overhangs=overhangs)


def sample_seg_grid(segs, step=1.0):
    pts = set()
    for x0, y0, x1, y1 in segs:
        l = math.hypot(x1 - x0, y1 - y0)
        n = max(1, int(l / step))
        for i in range(n + 1):
            t = i / n
            x = x0 + (x1 - x0) * t
            y = y0 + (y1 - y0) * t
            pts.add((round(x / 1.0), round(y / 1.0)))
    return pts


def near(pts, x, y, rad=2):
    xi, yi = round(x), round(y)
    for dx in range(-rad, rad + 1):
        for dy in range(-rad, rad + 1):
            if (xi + dx, yi + dy) in pts:
                return True
    return False


def support_facts(g):
    sl = g["support_layers"]
    zs = sorted(sl)
    sup_len = sum(g["type_len"].get(t, 0) for t in g["type_len"]
                  if "support" in t.lower())
    sup_types = {t: round(g["type_len"][t], 1) for t in g["type_len"]
                 if "support" in t.lower()}
    grids = {z: sample_seg_grid(segs) for z, segs in sl.items()}
    model_grids = {z: sample_seg_grid(segs, 1.5)
                   for z, segs in g["model_layers"].items()}
    fz = min(model_grids) if model_grids else None
    # support starts on model: support point at layer z, no support within 2mm
    # at previous layer, but model exists within 2mm at previous layer
    starts = []
    starts_on_model = 0
    starts_on_plate = 0
    zs_all = sorted(set(grids) | set(model_grids))
    for z in zs:
        if z not in grids:
            continue
        prevs = [q for q in zs_all if q < z - 1e-6]
        pz = prevs[-1] if prevs else None
        prev_sup = grids.get(pz, set())
        prev_mod = model_grids.get(pz, set())
        cnt = 0
        for x, y in grids[z]:
            if pz is None or (not near(prev_sup, x, y, 2)
                              and near(prev_mod, x, y, 2)):
                cnt += 1
        if cnt:
            starts.append((z, cnt))
        if pz is None:
            starts_on_plate += len(grids[z])
        else:
            starts_on_model += cnt
    # overhang coverage: each overhang seg sample point near support in layers
    # z, z-0.2, z-0.4 (same or below)
    oh_total = 0.0
    oh_hit = 0.0
    oh_layers = sorted(g["overhangs"])
    for z in oh_layers:
        sgrids = []
        for zz in (z, round(z - 0.2, 3), round(z - 0.4, 3)):
            if zz in grids:
                sgrids.append(grids[zz])
        for x0, y0, x1, y1 in g["overhangs"][z]:
            l = math.hypot(x1 - x0, y1 - y0)
            oh_total += l
            n = max(1, int(l / 1.0))
            hit = 0
            for i in range(n + 1):
                t = i / n
                x = x0 + (x1 - x0) * t
                y = y0 + (y1 - y0) * t
                if any(near(sg, x, y, 2) for sg in sgrids):
                    hit += 1
            oh_hit += l * hit / (n + 1)
    return dict(sup_types=sup_types, sup_len=sup_len,
                layers=len(zs), zmin=min(zs) if zs else None,
                zmax=max(zs) if zs else None,
                first_z=fz, starts=starts[:10], n_starts=len(starts),
                starts_on_model=starts_on_model,
                starts_on_plate=starts_on_plate,
                oh_layers=len(oh_layers), oh_total=oh_total,
                oh_hit=oh_hit)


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


def find_row(session, matcher, max_down=36):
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
        _ocr_used[0] += 1
        if _ocr_used[0] > OCR_BUDGET:
            print(f"{LOG} OCR budget exceeded")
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
                return toks[0], y_row, txt
        join = " ".join(w for w, *_ in words)
        if join != last_join:
            print(f"{LOG} scan[{i}] {join[:110]!r}")
            last_join = join
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.12)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, None, ""


def set_checkbox(session, matcher, want):
    from harness import process_panel as pp
    rect, y, txt = find_row(session, matcher)
    print(f"{LOG} checkbox row {txt!r} y={y} want={want}")
    if not y:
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
        print(f"{LOG} {txt!r} {before:.2f}->{after:.2f}")
        if state2 == want:
            return True, before, state2
    return False, None, None


def set_float_row(session, matcher, value):
    from harness import process_panel as pp, mix_dialog_util as mdu
    rect, y_row, txt = find_row(session, matcher)
    print(f"{LOG} float row {txt!r} y={y_row}")
    if not y_row:
        return False, None, None
    hit = pp.option_edit_at(session, y_row)
    if not hit:
        for dy in (10, -10, 14, -14):
            hit = pp.option_edit_at(session, y_row + dy)
            if hit:
                break
    if not hit:
        return False, None, None
    r, h = hit
    old = mdu.edit_value(h)
    # allow x 200..320 edits too
    new = pp.real_edit_set(session, r, h, value)
    pp.neutralize_focus(session)
    return bool(new and new.startswith(value)), old, new


def choose_normal_auto(session):
    from harness import process_panel as pp, winutil, export_util,         mix_dialog_util as mdu
    import numpy as np
    f = pp.frect(session)
    winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
    time.sleep(0.8)
    word, y_row = pp.find_option_row(session, "Tree")
    if not word:
        return False, None
    px, py = f[0] + (word[0] + word[2]) // 2, f[1] + y_row
    best = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if not pp.user32.IsWindowVisible(h):
            continue
        if r[0] <= px < r[2] and r[1] <= py < r[3]:
            area = (r[2] - r[0]) * (r[3] - r[1])
            if best is None or area < best[0]:
                best = (area, r, h, c, t)
    print(f"{LOG} combo ctl={best}")
    if not best:
        return False, None
    r, ch = best[1], best[2]
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    print(f"{LOG} combo title={winutil.window_title(ch)!r}")
    for attempt in range(3):
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.2)
        winutil.real_click_screen(cx, cy, hold_ms=120)
        time.sleep(1.0)
        popup = None
        for _ in range(8):
            popup = export_util.wait_popup(session.pid, timeout_s=0.5)
            if popup:
                break
        print(f"{LOG} popup a{attempt}={popup}")
        if not popup:
            return False, winutil.window_title(ch)
        pr, ph = popup[2], popup[3]
        time.sleep(0.7)
        w, hgt, bgra = winutil.capture_window(ph)
        img = np.frombuffer(bgra, np.uint8).reshape(hgt, w, 4)[:, :, :3]
        words = mdu.ocr_words_img(img, scale=3)
        # find a token containing Normal and auto on same row (or first Normal)
        hit = None
        for wd, x, y, ww, hh in words:
            if "normal" in wd.lower():
                ymid = y + hh // 2
                same = [q for q in words
                        if abs((q[2] + q[4] // 2) - ymid) <= 8
                        and "normal" in (q[0] + " " + wd).lower()]
                x0 = min(q[1] for q in same)
                x1 = max(q[1] + q[3] for q in same)
                txt = " ".join(q[0] for q in sorted(same, key=lambda q: q[1]))
                if "auto" in txt.lower() or hit is None:
                    hit = (ymid, (x0 + x1) // 2, txt)
                if "auto" in txt.lower():
                    break
        print(f"{LOG} normal hit={hit} words={[(q[0], round(q[1]), round(q[2])) for q in words]}")
        if hit is None:
            return False, winutil.window_title(ch)
        hy, hx, htxt = hit
        if attempt == 0:
            # direct message to the popup window itself
            lp = ((hy & 0xFFFF) << 16) | (hx & 0xFFFF)
            winutil._send_msg(ph, 0x0201, 0x0001, lp)
            winutil._send_msg(ph, 0x0202, 0, lp)
        elif attempt == 1:
            # real click with hover dwell
            sx, sy = pr[0] + hx, pr[1] + hy
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.25)
            winutil.real_click_screen(sx, sy, hold_ms=150)
        else:
            sx, sy = pr[0] + hx, pr[1] + hy
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.25)
            winutil.msg_click_screen(sx, sy)
        time.sleep(1.2)
        title = winutil.window_title(ch)
        print(f"{LOG} title after a{attempt} {htxt!r} = {title!r}")
        if "normal" in title.lower():
            return True, title
        left = export_util.wait_popup(session.pid, timeout_s=0.2)
        if left:
            mdu._send_keys([(0x1B, False), (0x1B, True)])
            time.sleep(0.5)
    return False, winutil.window_title(ch)

def main():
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
    g0 = Path(args.datadir).parent / "probe277_g0.gcode"
    g1 = Path(args.datadir).parent / "probe277_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add={add_autodesk(session)}")
        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=300)
        ok0, _b0 = export_and_check(session, g0, timeout_s=120)
        print(f"{LOG} baseline slice={sliced0} export={ok0}")
        a0 = parse_gcode(g0.read_text(errors="replace")) if ok0 else None
        if a0:
            print(f"{LOG} base echo="
                  f"{ {k: a0['echo'].get(k) for k in KEYS} }")
            f0 = support_facts(a0)
            print(f"{LOG} base facts="
                  f"sup={f0['sup_len']} layers={f0['layers']} "
                  f"types={f0['sup_types']} oh_total={f0['oh_total']:.1f} "
                  f"oh_hit={f0['oh_hit']:.1f} oh_layers={f0['oh_layers']}")

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        pp.ensure_advanced(session, want=True)
        tab = pp.click_tab(session, "Support", "support")
        print(f"{LOG} support_tab={tab}")
        if not tab:
            return 1
        ok_en, before_en, state_en = set_checkbox(
            session, lambda t: "enable support" in t, True)
        print(f"{LOG} enable_support ok={ok_en} {before_en}->{state_en}")
        time.sleep(2.5)
        ok_ty, cur_ty = choose_normal_auto(session)
        time.sleep(1.0)
        ok_ang, old_ang, new_ang = set_float_row(
            session, lambda t: "threshold angle" in t, "45")
        print(f"{LOG} threshold_angle {old_ang!r}->{new_ang!r} ok={ok_ang}")
        time.sleep(1.5)
        ok_bp, before_bp, state_bp = set_checkbox(
            session, lambda t: "on build plate only" in t, False)
        print(f"{LOG} on_build_plate_only ok={ok_bp} {before_bp}->{state_bp}")
        time.sleep(1.0)
        ok_cr, before_cr, state_cr = set_checkbox(
            session, lambda t: "critical regions only" in t, False)
        if not ok_cr:
            print(f"{LOG} critical row absent under Normal(auto); "
                  f"default echo value must be 0")
            ok_cr, before_cr, state_cr = True, 0.0, False
        print(f"{LOG} critical_regions_only ok={ok_cr} "
              f"{before_cr}->{state_cr}")
        time.sleep(2.0)
        print(f"{LOG} ui_ok={ok_en and ok_ty and ok_ang and ok_bp and ok_cr}")
        if not (ok_en and ok_ty and ok_ang and ok_bp and ok_cr):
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
            a1 = parse_gcode(g1.read_text(errors="replace"))
            print(f"{LOG} combo echo="
                  f"{ {k: a1['echo'].get(k) for k in KEYS} }")
            f1 = support_facts(a1)
            print(f"{LOG} combo facts={f1}")
            print(f"{LOG} combo type_len_support="
                  f"{ {k: round(v, 1) for k, v in a1['type_len'].items() if 'support' in k.lower()} }")
            print(f"{LOG} overhang layers={len(a1['overhangs'])} "
                  f"len={sum(math.hypot(s[2]-s[0], s[3]-s[1]) for z in a1['overhangs'] for s in a1['overhangs'][z]):.1f}")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
