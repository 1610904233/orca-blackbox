#!/usr/bin/env python3
# probe_281_calib.py — calibrate #281 (Autodesk FDM Test; Support advanced:
# top_z=0.20 / bottom_z=0.20 / object_xy=0.50 / interface_top_layers=3 /
# interface_spacing=0 / interface_pattern=rectilinear).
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

LOG = "[p281cal]"
KEYS = ("enable_support", "support_type", "support_style",
        "support_threshold_angle", "support_top_z_distance",
        "support_bottom_z_distance", "support_object_xy_distance",
        "support_object_first_layer_gap", "support_interface_top_layers",
        "support_interface_bottom_layers", "support_interface_spacing",
        "support_bottom_interface_spacing", "support_interface_pattern",
        "support_interface_loop_pattern", "support_base_pattern",
        "support_on_build_plate_only", "support_critical_regions_only",
        "support_ironing", "layer_height", "initial_layer_height",
        "filament_diameter", "print_settings_id")
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")


def first_val(v):
    return str(v or "").split(",")[0].strip()


def rows_now(session):
    from harness import process_panel as pp
    words = pp.ocr_band(session)
    items = sorted(words, key=lambda q: q[2] + q[4] / 2)
    groups = []
    for w, x, y, ww, hh in items:
        cy = y + hh / 2
        if groups and abs(cy - groups[-1][0]) <= 9:
            groups[-1][1].append((w, x, y, ww, hh))
            toks = groups[-1][1]
            groups[-1][0] = sum(t[2] + t[4] / 2 for t in toks) / len(toks)
        else:
            groups.append([cy, [(w, x, y, ww, hh)]])
    out = []
    for cy, v in groups:
        toks = sorted(v, key=lambda q: q[1])
        out.append((int(cy), " ".join(t[0] for t in toks)))
    return out


def find_row(session, matcher, max_down=45, reset=True):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        return None, ""
    if reset:
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
    f = pp.frect(session)
    for _ in range(max_down):
        for y, txt in rows_now(session):
            if matcher(txt.lower()):
                return y, txt
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, ""


def find_row_mid(session, matcher, target_y=890):
    from harness import process_panel as pp, winutil
    y, txt = find_row(session, matcher, reset=True)
    print(f"{LOG} initial row y={y} txt={txt!r}")
    f = pp.frect(session)
    for _ in range(16):
        if y is None or y <= target_y:
            break
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
        hit = None
        for yy, t in rows_now(session):
            if matcher(t.lower()):
                hit = (yy, t)
                break
        if hit:
            y, txt = hit
    print(f"{LOG} mid row y={y} txt={txt!r}")
    return y, txt


def row_controls(session, y_row, tol=16):
    from harness import process_panel as pp, winutil
    f = pp.frect(session)
    out = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if not winutil.user32.IsWindowVisible(h):
            continue
        cy = (r[1] + r[3]) / 2 - f[1]
        if abs(cy - y_row) <= tol and (r[2] - r[0]) > 4:
            out.append({"text": t.strip(), "cls": c, "lx": lx, "ly": ly,
                        "w": r[2] - r[0], "h": r[3] - r[1],
                        "rect": r, "hwnd": h})
    out.sort(key=lambda z: z["lx"])
    return out


def set_checkbox(session, matcher, want, tag):
    from harness import process_panel as pp
    y, txt = find_row_mid(session, matcher, target_y=900)
    print(f"{LOG} {tag} row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    for dy in (0, 10, -10):
        cbs = pp.row_checkboxes(session, y + dy)
        if not cbs:
            continue
        r, h = cbs[0]
        before = pp.checked_state(session, r)
        state = before > pp.CHECKED_FRACTION
        if state != want:
            pp.real_click(r)
            time.sleep(1.2)
        after = pp.checked_state(session, r)
        state2 = after > pp.CHECKED_FRACTION
        print(f"{LOG} {tag} {before:.2f}->{after:.2f} state={state2}")
        return state2 == want, before, state2, txt
    return False, None, None, txt


def set_float_row(session, matcher, value, tag):
    from harness import process_panel as pp, mix_dialog_util as mdu
    y, txt = find_row_mid(session, matcher)
    print(f"{LOG} {tag} float row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    for c in row_controls(session, y):
        print(f"{LOG} {tag} ctl text={c['text']!r} cls={c['cls']!r} "
              f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']}")
    hit = pp.option_edit_at(session, y)
    if not hit:
        for dy in (10, -10, 14, -14):
            hit = pp.option_edit_at(session, y + dy)
            if hit:
                break
    if not hit:
        return False, None, None, txt
    r, h = hit
    old = mdu.edit_value(h)
    new = pp.real_edit_set(session, r, h, value)
    pp.neutralize_focus(session)
    print(f"{LOG} {tag} {old!r}->{new!r}")
    return bool(new and new.startswith(value)), old, new, txt


def set_combo_row(session, matcher, target_substr, tag):
    import numpy as np
    from harness import process_panel as pp, winutil, export_util
    from harness import mix_dialog_util as mdu
    y, txt = find_row_mid(session, matcher)
    print(f"{LOG} {tag} combo row y={y} txt={txt!r}")
    if y is None:
        return {"ok": False, "reason": "row not found"}
    rc = row_controls(session, y)
    for c in rc:
        print(f"{LOG} {tag} ctl text={c['text']!r} cls={c['cls']!r} "
              f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']}")
    cands = [c for c in rc if c["cls"] == "wxWindowNR" and c["lx"] > 180
             and 40 <= c["w"] <= 220]
    if not cands:
        return {"ok": False, "reason": "no combo control"}
    ctl = min(cands, key=lambda z: z["w"] * z["h"])
    title = winutil.window_title(ctl["hwnd"])
    r = ctl["rect"]
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    print(f"{LOG} {tag} ctl rect={r} title={title!r}")
    popup = None
    for _attempt in range(2):
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.25)
        winutil.real_click_screen(cx, cy, hold_ms=120)
        time.sleep(1.0)
        for _ in range(8):
            popup = export_util.wait_popup(session.pid, timeout_s=0.5)
            if popup:
                break
        if popup:
            break
    print(f"{LOG} {tag} popup={popup[:3] if popup else None}")
    if not popup:
        return {"ok": False, "before_title": title}
    pr, ph = popup[2], popup[3]
    time.sleep(0.8)
    w, hgt, bgra = winutil.capture_window(ph)
    img = np.frombuffer(bgra, np.uint8).reshape(hgt, w, 4)[:, :, :3]
    ws = mdu.ocr_words_img(img, scale=3)
    words = [q[0] for q in ws]
    print(f"{LOG} {tag} popup size={pr[2]-pr[0]}x{pr[3]-pr[1]} words={words}")
    hit = None
    for wq, x, yy, ww, hh in ws:
        if target_substr.lower() in wq.lower():
            hit = (yy + hh // 2, x + ww // 2)
            break
    if hit is None:
        mdu._send_keys([(0x1B, False), (0x1B, True)])
        time.sleep(0.5)
        return {"ok": False, "reason": "target not in popup",
                "before_title": title, "words": words}
    hy, hx = hit
    lp = ((hy & 0xFFFF) << 16) | (hx & 0xFFFF)
    winutil._send_msg(ph, 0x0201, 0x0001, lp)
    winutil._send_msg(ph, 0x0202, 0, lp)
    time.sleep(1.4)
    left = export_util.wait_popup(session.pid, timeout_s=0.2)
    if left:
        mdu._send_keys([(0x1B, False), (0x1B, True)])
        time.sleep(0.5)
    title2 = winutil.window_title(ctl["hwnd"])
    ok = target_substr.lower() in (title2 or "").lower()
    y2, txt2 = find_row(session, matcher, reset=False)
    print(f"{LOG} {tag} after title={title2!r} row={txt2!r} ok={ok}")
    return {"ok": ok, "before_title": title, "after_title": title2,
            "row": txt2, "words": words}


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


def dismiss_memory_warning(session, tag=""):
    from harness import export_util, winutil, mixing_util
    for cls, title, rect, hwnd in mixing_util.toplevel(session.pid):
        if cls == "#32770" and "memory usage warning" in (title or "").lower():
            kids = export_util._children_texts(hwnd)
            print(f"{LOG} {tag} memory_warning kids="
                  f"{[k[0] for k in kids]}")
            for t, r, _ch in kids:
                if "yes, continue" in t.strip().lower():
                    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
                    winutil.user32.SetCursorPos(cx, cy)
                    time.sleep(0.2)
                    winutil.real_click_screen(cx, cy)
                    time.sleep(1.2)
                    print(f"{LOG} {tag} dismissed Memory Usage Warning")
                    return True
            return False
    return False


def slice_export(session, path, tag):
    import m7_common as m7
    from m2_slice_chain import wait_slicing_done
    from m3_common import export_and_check, slice_and_wait
    state = m7.wait_slice_button_ready(session, timeout_s=120)
    print(f"{LOG} {tag} slice state={state!r}")
    if state == "done":
        started = m7.click_slice_again(session)
        time.sleep(8.0)
        sliced = bool(started) and wait_slicing_done(
            session, timeout_s=300)[0]
        time.sleep(1.5)
    else:
        sliced = slice_and_wait(session, model_arrived=True, timeout_s=300)
    if not sliced:
        if dismiss_memory_warning(session, tag + "/slice"):
            time.sleep(2.0)
            sliced = wait_slicing_done(session, timeout_s=300)[0]
    dismiss_memory_warning(session, tag)
    time.sleep(0.5)
    ok, _b = export_and_check(session, path, timeout_s=120)
    if not ok:
        if dismiss_memory_warning(session, tag + "/export"):
            time.sleep(0.8)
            ok, _b = export_and_check(session, path, timeout_s=120)
    print(f"{LOG} {tag} slice={sliced} export={ok} size="
          f"{path.stat().st_size if path.exists() else 0}")
    return sliced and ok


def parse_gcode(txt):
    echo_all = {}
    for raw in txt.splitlines():
        s = raw.strip()
        m = ECHO_RE.match(s)
        if m and m.group(1) not in echo_all:
            echo_all[m.group(1)] = m.group(2).strip()
    echo = {k: echo_all.get(k) for k in KEYS}
    cur_type = "Unknown"
    cur_z = 0.0
    cur_f = None
    cur_w = None
    cur_h = None
    x = y = None
    type_len = defaultdict(float)
    type_z = defaultdict(set)
    support_grid = defaultdict(set)   # z -> 1mm grid
    model_grid = defaultdict(set)
    interface_layers = defaultdict(float)
    for raw in txt.splitlines():
        s = raw.strip()
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            continue
        if s.startswith(";Z:"):
            try:
                cur_z = round(float(s[3:]), 3)
            except ValueError:
                pass
            continue
        if s.startswith(";HEIGHT:"):
            try:
                cur_h = float(s[8:])
            except ValueError:
                pass
            continue
        if s.startswith(";WIDTH:"):
            try:
                cur_w = float(s[7:])
            except ValueError:
                pass
            continue
        mg = re.match(r"^(G0|G1|G2|G3)\b(.*)$", s)
        if not mg:
            continue
        rest = mg.group(2)
        mf = re.search(r"\bF(-?[0-9.]+)", rest)
        if mf:
            cur_f = float(mf.group(1))
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y) \
            if x is not None and y is not None else 0.0
        e = float(me.group(1)) if me else None
        if e is not None and e > 0 and l > 1e-6:
            z = round(cur_z, 3)
            type_len[cur_type] += l
            type_z[cur_type].add(z)
            if "support" in cur_type.lower():
                support_grid[z].add((round(x), round(y)))
                support_grid[z].add((round(nx), round(ny)))
                if cur_type == "Support interface":
                    interface_layers[z] += l
            elif cur_type not in ("Ironing", "Custom", "Prime tower"):
                model_grid[z].add((round(x), round(y)))
                model_grid[z].add((round(nx), round(ny)))
        x, y = nx, ny
    return dict(echo=echo, echo_all=echo_all,
                type_len={t: round(v, 1) for t, v in type_len.items()},
                type_z={t: sorted(v) for t, v in type_z.items()},
                support_grid=support_grid, model_grid=model_grid,
                interface_layers=dict(interface_layers))


def report(txt, tag):
    g = parse_gcode(txt)
    print(f"{LOG} {tag} echo="
          f"{ {k: g['echo'].get(k) for k in KEYS} }")
    print(f"{LOG} {tag} types_len={g['type_len']}")
    sup_types = {t: len(zs) for t, zs in g["type_z"].items()
                 if "support" in t.lower()}
    print(f"{LOG} {tag} support_type_layers={sup_types} "
          f"support_z_ranges="
          f"{ {t: (zs[:2], zs[-2:]) for t, zs in g['type_z'].items() if 'support' in t.lower()} }")
    print(f"{LOG} {tag} interface_layers_n={len(g['interface_layers'])} "
          f"z_head={sorted(g['interface_layers'])[:12]}")
    # quick vertical gap check: support points vs nearest model layer above
    sup_zs = sorted(g["support_grid"])
    mod_zs = sorted(g["model_grid"])
    # sample support interface z layers only
    si_zs = sorted(g["interface_layers"])
    print(f"{LOG} {tag} z_counts model={len(mod_zs)} sup={len(sup_zs)}")
    return g


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    work = Path(args.datadir).parent
    g0 = work / "probe281_g0.gcode"
    g1 = work / "probe281_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_autodesk={add_autodesk(session)}")
        time.sleep(1.5)
        if slice_export(session, g0, "baseline"):
            report(g0.read_text(errors="replace"), "base")
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        pp.ensure_advanced(session, want=True)
        stab = pp.click_tab(session, "Support", "support")
        print(f"{LOG} support_tab={stab}")
        if not stab:
            return 1
        time.sleep(1.0)
        ok_en, b_en, a_en, etxt = set_checkbox(
            session, lambda t: "enable support" in t, True, "enable_support")
        print(f"{LOG} enable_support ok={ok_en} {b_en}->{a_en} row={etxt!r}")
        time.sleep(2.0)
        res = {}
        tests = (
            ("top_z", lambda t: "top z distance" in t, "0.20"),
            ("bottom_z", lambda t: "bottom z distance" in t, "0.20"),
            ("xy_dist", lambda t: ("object" in t and "distance" in t
                                   and "xy" in t), "0.50"),
            ("top_layers", lambda t: "top interface layers" in t, "3"),
            ("iface_spacing", lambda t: "top interface spacing" in t, "0"),
        )
        for tag, matcher, val in tests:
            ok, old, new, txt = set_float_row(session, matcher, val, tag)
            print(f"{LOG} {tag} {old!r}->{new!r} ok={ok} row={txt!r}")
            res[tag] = (ok, old, new, txt)
            time.sleep(1.8)
        resp = set_combo_row(
            session, lambda t: "interface pattern" in t, "rectilinear",
            "iface_pattern")
        print(f"{LOG} iface_pattern result={resp}")
        res["iface_pattern"] = resp
        time.sleep(2.0)
        if slice_export(session, g1, "combo"):
            report(g1.read_text(errors="replace"), "combo")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
