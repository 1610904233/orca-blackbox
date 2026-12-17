#!/usr/bin/env python3
# probe_280_calib.py — calibrate #280 (Autodesk FDM Test; Support ironing:
# support_ironing=1 / flow=10% / spacing=0.15 / pattern=rectilinear).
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

LOG = "[p280cal]"
KEYS = ("enable_support", "support_filament", "support_interface_filament",
        "support_type", "support_style", "support_threshold_angle",
        "support_interface_pattern", "support_top_z_distance",
        "support_bottom_z_distance", "support_object_xy_distance",
        "support_ironing", "support_ironing_flow", "support_ironing_spacing",
        "support_ironing_pattern", "support_ironing_angle",
        "support_ironing_speed", "ironing_type", "ironing_flow",
        "ironing_spacing", "ironing_speed", "layer_height",
        "filament_diameter", "enable_prime_tower", "print_settings_id")
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")


def norm(t):
    return t.replace("lroning", "ironing")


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
            if matcher(norm(txt).lower()):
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
            if matcher(norm(t).lower()):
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


def dump_page_rows(session, max_pages=35):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if vp:
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
    f = pp.frect(session)
    seen = []
    last_sig = None
    same = 0
    for p in range(max_pages):
        rr = rows_now(session)
        sig = "|".join(t for _y, t in rr)
        for y, t in rr:
            if not seen or all(t != s[2] for s in seen[-50:]):
                seen.append((p, y, t))
        if sig == last_sig:
            same += 1
            if same >= 2:
                break
        else:
            same = 0
        last_sig = sig
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 2, delta=-120)
        time.sleep(0.3)
    for p, y, t in seen:
        print(f"{LOG} row p{p} y={y} {t!r}")
    return seen


def dump_rows_matching(session, tag, needles, max_down=45):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        return []
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    f = pp.frect(session)
    hits = []
    seen = set()
    for i in range(max_down):
        for y, t in rows_now(session):
            tl = norm(t).lower()
            if any(n in tl for n in needles) and t not in seen:
                seen.add(t)
                hits.append((i, y, t))
                print(f"{LOG} {tag} row p{i} y={y} {t!r}")
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return hits


def set_checkbox(session, matcher, want, tag):
    from harness import process_panel as pp
    y, txt = find_row_mid(session, matcher, target_y=900)
    print(f"{LOG} {tag} checkbox row y={y} txt={txt!r}")
    if y is None:
        return None, None, None, txt
    rc = row_controls(session, y)
    for c in rc:
        print(f"{LOG} {tag} ctl text={c['text']!r} cls={c['cls']!r} "
              f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']} "
              f"hwnd=0x{c['hwnd']:x}")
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
    rc = row_controls(session, y)
    for c in rc:
        print(f"{LOG} {tag} ctl text={c['text']!r} cls={c['cls']!r} "
              f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']} "
              f"hwnd=0x{c['hwnd']:x}")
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
              f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']} "
              f"hwnd=0x{c['hwnd']:x}")
    cands = [c for c in rc if c["cls"] == "wxWindowNR" and c["lx"] > 180
             and c["w"] >= 40 and c["w"] <= 220]
    if not cands:
        return {"ok": False, "reason": "no combo control"}
    ctl = min(cands, key=lambda z: z["w"] * z["h"])
    title = winutil.window_title(ctl["hwnd"])
    r = ctl["rect"]
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    print(f"{LOG} {tag} ctl rect={r} title={title!r}")
    popup = None
    for attempt in range(2):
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
    print(f"{LOG} {tag} popup size={pr[2]-pr[0]}x{pr[3]-pr[1]} "
          f"words={[(q[0], q[1], q[2]) for q in ws]}")
    # match target as substring or word in OCR, else blind rows 28px pitch
    hit = None
    for wq, x, yy, ww, hh in ws:
        if target_substr.lower() in wq.lower():
            hit = (yy + hh // 2, x + ww // 2)
            break
    if hit is None:
        pw, phh = pr[2] - pr[0], pr[3] - pr[1]
        nrows = max(1, round(phh / 28))
        # caller can pass numeric index via target_substr='#idx'
        if target_substr.startswith("#"):
            idx = int(target_substr[1:])
            hit = (14 + 28 * idx, pw // 2)
        else:
            mdu._send_keys([(0x1B, False), (0x1B, True)])
            time.sleep(0.5)
            return {"ok": False, "reason": "target not in popup",
                    "before_title": title,
                    "words": [q[0] for q in ws], "nrows": nrows}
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
    y2, txt2 = find_row(session, matcher, reset=False)
    print(f"{LOG} {tag} after title={title2!r} row={txt2!r}")
    return {"ok": True, "before_title": title, "after_title": title2,
            "row": txt2, "words": [q[0] for q in ws]}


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
    lines = txt.splitlines()
    cur_type = "Unknown"
    cur_z = 0.0
    cur_f = None
    x = y = None
    type_len = defaultdict(float)
    type_e = defaultdict(float)
    type_f = defaultdict(Counter)
    iron_hits = []
    type_set = set()
    first_si = None
    for i, raw in enumerate(lines):
        s = raw.strip()
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            type_set.add(cur_type)
            continue
        if s.startswith(";Z:"):
            try:
                cur_z = float(s[3:])
            except ValueError:
                pass
            continue
        if re.search(r"iron", s, re.I) and len(iron_hits) < 40:
            iron_hits.append((i, s[:160]))
        mf = re.search(r"\bF(-?[0-9.]+)", s)
        if mf and re.match(r"^(G0|G1|G2|G3)\b", s):
            cur_f = float(mf.group(1))
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        rest = s[3:]
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y) if x is not None and y is not None else 0.0
        if me and float(me.group(1)) > 0 and l > 1e-6:
            e = float(me.group(1))
            type_len[cur_type] += l
            type_e[cur_type] += e
            type_f[cur_type][int(round(cur_f or 0))] += 1
            if cur_type == "Support interface" and first_si is None:
                first_si = (i, cur_z)
        x, y = nx, ny
    # print top F per type
    type_f_top = {}
    for t in type_len:
        type_f_top[t] = type_f[t].most_common(8)
    return dict(echo=echo, echo_all=echo_all, types=sorted(type_set),
                type_len={t: round(v, 1) for t, v in type_len.items()},
                type_e={t: round(v, 4) for t, v in type_e.items()},
                type_f_top=type_f_top, iron_hits=iron_hits,
                first_si=first_si)


def report(txt, tag):
    g = parse_gcode(txt)
    print(f"{LOG} {tag} echo="
          f"{ {k: g['echo'].get(k) for k in KEYS} }")
    print(f"{LOG} {tag} types={g['types']}")
    print(f"{LOG} {tag} type_len="
          f"{ {t: v for t, v in g['type_len'].items() if 'support' in t.lower() or 'iron' in t.lower()} }")
    print(f"{LOG} {tag} type_f_top="
          f"{ {t: g['type_f_top'][t] for t in g['type_f_top'] if 'support' in t.lower() or 'iron' in t.lower()} }")
    print(f"{LOG} {tag} iron_hits_n={len(g['iron_hits'])} "
          f"sample={g['iron_hits'][:20]}")
    print(f"{LOG} {tag} first_si={g['first_si']}")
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
    g0 = work / "probe280_g0.gcode"
    g1 = work / "probe280_g1.gcode"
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
        ok_ir, b_ir, a_ir, itxt = set_checkbox(
            session, lambda t: "ironing support interface" in norm(t), True,
            "ironing_cb")
        print(f"{LOG} ironing_cb ok={ok_ir} {b_ir}->{a_ir} row={itxt!r}")
        time.sleep(2.5)
        ok_f, old_f, new_f, ftxt = set_float_row(
            session, lambda t: "support ironing flow" in norm(t), "10",
            "flow")
        print(f"{LOG} flow {old_f!r}->{new_f!r} ok={ok_f} row={ftxt!r}")
        time.sleep(1.5)
        ok_s, old_s, new_s, stxt = set_float_row(
            session,
            lambda t: "ironing" in norm(t)
            and ("linespacing" in norm(t) or "line spacing" in norm(t)),
            "0.15", "spacing")
        print(f"{LOG} spacing {old_s!r}->{new_s!r} ok={ok_s} row={stxt!r}")
        time.sleep(1.5)
        res_p = set_combo_row(
            session, lambda t: "support ironing pattern" in norm(t),
            "rectilinear", "pattern")
        print(f"{LOG} pattern result={res_p}")
        time.sleep(1.5)
        if slice_export(session, g1, "combo"):
            report(g1.read_text(errors="replace"), "combo")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
