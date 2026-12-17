#!/usr/bin/env python3
# probe_283_calib.py — calibrate #283 (3DBenchy; 2 filaments/colors;
# Multimaterial > Prime tower params and tower geometry).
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

LOG = "[p283cal]"
KEYS = ("enable_prime_tower", "prime_tower_width", "prime_volume",
        "prime_tower_brim_width", "prime_tower_brim_chamfer",
        "wipe_tower_wall_type", "wipe_tower_no_sparse_layers",
        "wipe_tower_cone_angle", "wipe_tower_filament",
        "wipe_tower_x", "wipe_tower_y", "wipe_tower_wall_gap",
        "wipe_tower_extra_spacing", "wipe_tower_extra_flow",
        "wipe_tower_bridging", "wipe_tower_max_purge_speed",
        "support_ironing", "layer_height", "filament_colour",
        "filament_settings_id", "filament_type", "print_settings_id")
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


def dump_rows_matching(session, tag, needles, max_down=28):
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
            tl = t.lower()
            if any(n in tl for n in needles) and t not in seen:
                seen.add(t)
                hits.append((i, y, t))
                print(f"{LOG} {tag} p{i} y={y} {t!r}")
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


def set_float_row(session, matcher, value, tag, tol=16):
    from harness import process_panel as pp, mix_dialog_util as mdu
    y, txt = find_row_mid(session, matcher)
    print(f"{LOG} {tag} float row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    rc = row_controls(session, y, tol=tol)
    for c in rc:
        val = mdu.edit_value(c["hwnd"]) if c["cls"] == "Edit" else ""
        print(f"{LOG} {tag} ctl text={c['text']!r} cls={c['cls']!r} "
              f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']} val={val!r}")
    hit = pp.option_edit_at(session, y)
    if not hit:
        for dy in (10, -10, 14, -14, 20, -20):
            hit = pp.option_edit_at(session, y + dy)
            if hit:
                print(f"{LOG} {tag} edit via y+{dy}")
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
    print(f"{LOG} {tag} after title={title2!r} ok={ok}")
    return {"ok": ok, "before_title": title, "after_title": title2,
            "words": words}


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


def slot_summary(session):
    import m8_common as m8
    slots = m8.wait_slots(session, timeout_s=10.0)
    out = []
    for s in slots:
        combo = s.get("combo")
        txt = m8.combo_text(combo[2]) if combo and combo[2] else None
        out.append((s["slot"], txt))
    return out


def remove_last_filament(session):
    from harness import process_panel as pp, winutil
    before = slot_summary(session)
    f = pp.frect(session)
    y0 = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c == "Static" and t.strip() == "Filaments" \
                and winutil.user32.IsWindowVisible(h):
            y0 = (r[1] + r[3]) / 2 - f[1]
            break
    if y0 is None:
        return before
    btns = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "Button" or not winutil.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        cy = (r[1] + r[3]) / 2 - f[1]
        if abs(cy - y0) <= 16 and 330 <= lx <= 420 \
                and 10 <= w <= 24 and 12 <= hh <= 30:
            btns.append((lx, r, h))
    btns.sort()
    if len(btns) < 2:
        return before
    r = btns[1][1]
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.2)
    winutil.real_click_screen(cx, cy, hold_ms=120)
    time.sleep(1.3)
    after = slot_summary(session)
    print(f"{LOG} remove_last_filament {len(before)}->{len(after)} "
          f"slots={after}")
    return after


def ensure_two_filaments(session):
    slots = slot_summary(session)
    for _ in range(4):
        active = [s for s in slots if s[1]]
        if len(active) <= 2:
            break
        slots = remove_last_filament(session)
    return [s for s in slots if s[1]]


def dismiss_memory_warning(session, tag=""):
    from harness import export_util, winutil, mixing_util
    changed = False
    for attempt in range(6):
        hit = None
        for cls, title, rect, hwnd in mixing_util.toplevel(session.pid):
            if cls == "#32770" and "memory usage warning" in (title or "").lower():
                hit = (rect, hwnd)
                break
        if not hit:
            break
        rect, hwnd = hit
        kids = export_util._children_texts(hwnd)
        print(f"{LOG} {tag} memory_warning attempt={attempt} kids="
              f"{[k[0] for k in kids]}")
        target = None
        for t, r, ch in kids:
            if "yes, continue" in t.strip().lower():
                target = (r, ch)
                break
        if not target:
            break
        r, ch = target
        cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        if attempt < 2:
            winutil.user32.SetCursorPos(cx, cy)
            time.sleep(0.2)
            winutil.real_click_screen(cx, cy)
        elif attempt < 4:
            winutil.msg_click_screen(cx, cy)
        else:
            winutil.msg_click_screen(cx, cy, ch)
        time.sleep(1.0)
        changed = True
    still = any(cls == "#32770" and
                "memory usage warning" in (title or "").lower()
                for cls, title, rect, hwnd in mixing_util.toplevel(session.pid))
    print(f"{LOG} {tag} memory_warning changed={changed} still={still}")
    return changed and not still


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
    x = y = None
    types = defaultdict(float)
    tower = []
    tower_z = defaultdict(lambda: [0, 0.0])
    tower_e = 0.0
    tower_len = 0.0
    tool_seq = []
    cur_tool = None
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
        if s.startswith(";WIDTH:"):
            try:
                cur_w = float(s[7:])
            except ValueError:
                pass
            continue
        mt = re.match(r"^T(\d+)\b", s)
        if mt:
            cur_tool = int(mt.group(1))
            tool_seq.append((cur_tool, cur_type))
            continue
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        rest = s[3:]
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
            types[cur_type] += l
            if cur_type == "Prime tower":
                tower.append((x, y, nx, ny, e, l, cur_z, cur_f, cur_w,
                              cur_tool))
                tower_z[cur_z][0] += 1
                tower_z[cur_z][1] += l
                tower_e += e
                tower_len += l
        x, y = nx, ny
    used = None
    m = re.search(r"^;\s*filament used \[g\]\s*=\s*(.*)$", txt, re.M)
    used_raw = m.group(1).strip() if m else None
    if used_raw:
        vals = [float(v) for v in re.split(r"[, ]+", used_raw) if v]
        used = [i + 1 for i, v in enumerate(vals) if v > 0]
    return dict(echo=echo, echo_all=echo_all,
                types={t: round(v, 1) for t, v in types.items()},
                tower=tower, tower_z=dict(tower_z), tower_e=tower_e,
                tower_len=tower_len, tool_seq=tool_seq, used=used,
                used_raw=used_raw)


def report(txt, tag):
    g = parse_gcode(txt)
    print(f"{LOG} {tag} echo="
          f"{ {k: g['echo'].get(k) for k in KEYS} }")
    print(f"{LOG} {tag} types={g['types']}")
    print(f"{LOG} {tag} used={g['used']} raw={g['used_raw']!r} "
          f"tool_seq_n={len(g['tool_seq'])} "
          f"tool_head={g['tool_seq'][:12]}")
    tw = g["tower"]
    print(f"{LOG} {tag} tower segs={len(tw)} len={g['tower_len']:.1f} "
          f"e={g['tower_e']:.3f} z_layers={len(g['tower_z'])}")
    if tw:
        xs = [p[0] for p in tw] + [p[2] for p in tw]
        ys = [p[1] for p in tw] + [p[3] for p in tw]
        print(f"{LOG} {tag} tower bbox x{min(xs):.2f}..{max(xs):.2f} "
              f"y{min(ys):.2f}..{max(ys):.2f} "
              f"w={max(xs)-min(xs):.2f} h={max(ys)-min(ys):.2f}")
        zs = sorted(g["tower_z"])
        print(f"{LOG} {tag} tower z range={zs[0]}..{zs[-1]} "
              f"z_head={[(z, tuple(round(v,1) if isinstance(v,float) else v for v in g['tower_z'][z])) for z in zs[:5]]}")
        print(f"{LOG} {tag} tower widths={Counter(round(p[8],3) for p in tw if p[8]).most_common(5)} "
              f"F={Counter(round(p[7] or 0) for p in tw).most_common(8)} "
              f"tools={Counter(p[9] for p in tw)}")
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
    g0 = work / "probe283_g0.gcode"
    g1 = work / "probe283_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={add_benchy(session)}")
        time.sleep(1.5)
        slots = ensure_two_filaments(session)
        print(f"{LOG} slots={slots}")
        if slice_export(session, g0, "baseline"):
            report(g0.read_text(errors="replace"), "base")
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        pp.ensure_advanced(session, want=True)
        stab = pp.click_tab(session, "Multimaterial", "tower")
        print(f"{LOG} multimaterial_tab={stab}")
        if not stab:
            return 1
        time.sleep(1.0)
        dump_rows_matching(
            session, "tower",
            ("tower", "prime", "wipe", "brim", "cone", "sparse", "rib",
             "wall", "volume", "width", "enable", "filament"))
        res = {}
        # enable prime tower checkbox
        ok_en, b_en, a_en, etxt = set_checkbox(
            session, lambda t: "enable" in t and "tower" in t, True,
            "enable_prime_tower")
        print(f"{LOG} enable_prime_tower ok={ok_en} {b_en}->{a_en} "
              f"row={etxt!r}")
        res["enable"] = (ok_en, b_en, a_en, etxt)
        time.sleep(1.8)
        for tag, matcher, val in (
                ("width", lambda t: "tower" in t and "width" in t
                 and "brim" not in t, "30"),
                ("volume", lambda t: "volume" in t, "40"),
                ("brim", lambda t: "brim" in t and "width" in t, "5"),
                ("cone", lambda t: "cone" in t or
                 ("tower" in t and "angle" in t), "15"),
        ):
            ok, old, new, txt = set_float_row(session, matcher, val, tag)
            print(f"{LOG} {tag} {old!r}->{new!r} ok={ok} row={txt!r}")
            res[tag] = (ok, old, new, txt)
            time.sleep(1.8)
        ok_ns, b_ns, a_ns, nstxt = set_checkbox(
            session, lambda t: "sparse" in t, True, "no_sparse")
        print(f"{LOG} no_sparse ok={ok_ns} {b_ns}->{a_ns} row={nstxt!r}")
        res["no_sparse"] = (ok_ns, b_ns, a_ns, nstxt)
        time.sleep(1.8)
        rw = set_combo_row(
            session, lambda t: "wall" in t and "type" in t, "rib",
            "wall_type")
        print(f"{LOG} wall_type result={rw}")
        res["wall_type"] = rw
        time.sleep(1.8)
        rf = set_combo_row(
            session, lambda t: "tower" in t and "filament" in t, "0",
            "tower_filament")
        print(f"{LOG} tower_filament combo result={rf}")
        if not rf.get("ok"):
            ok_tf, old_tf, new_tf, tftxt = set_float_row(
                session, lambda t: "tower" in t and "filament" in t, "0",
                "tower_filament_edit")
            print(f"{LOG} tower_filament edit {old_tf!r}->{new_tf!r} "
                  f"ok={ok_tf} row={tftxt!r}")
            res["tower_filament"] = (ok_tf, old_tf, new_tf, rf)
        else:
            res["tower_filament"] = rf
        time.sleep(1.8)
        print(f"{LOG} ui_res={res}")
        if slice_export(session, g1, "combo"):
            report(g1.read_text(errors="replace"), "combo")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
