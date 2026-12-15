#!/usr/bin/env python3
# probe_267_calib.py — calibrate #267 (cube; Strength > Top/bottom shells):
# dump UI rows/combo options, set top_shell_layers=5 / bottom_shell_layers=3 /
# top_color_penetration_layers=3 / top_surface_pattern=concentric /
# bottom_surface_pattern=rectilinear, slice baseline + combo and print
# G-code echo/layer/pattern stats. diag-only.
import ctypes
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

LOG = "[p267cal]"
KEYS = ("top_shell_layers", "bottom_shell_layers", "top_surface_pattern",
        "bottom_surface_pattern", "top_color_penetration_layers",
        "bottom_color_penetration_layers", "top_shell_thickness",
        "bottom_shell_thickness", "layer_height", "wall_loops")


def parse_gcode(txt):
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    layers = defaultdict(list)
    cur_z = 0.0
    cur_type = None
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
                                          l=l))
        x, y = nx, ny
    return echo, layers


def dir_stats(segs):
    """Direction/length summary for a set of segments (pattern fingerprint)."""
    by = Counter()
    angs = Counter()
    long_cnt = 0
    closed_like = 0
    for s in segs:
        dx, dy = s["x"] - s["x0"], s["y"] - s["y0"]
        ln = math.hypot(dx, dy)
        if ln <= 0.2:
            continue
        if ln >= 1.0:
            long_cnt += 1
        ang = round(math.degrees(math.atan2(dy, dx)) % 180, 1)
        angs[ang] += 1
        if abs(dx) >= 2.0 * abs(dy):
            by["H"] += ln
        elif abs(dy) >= 2.0 * abs(dx):
            by["V"] += ln
        else:
            by["D"] += ln
    return dict(n=len(segs), long=long_cnt,
                dir={k: round(v, 1) for k, v in by.items()},
                top_ang=angs.most_common(6))


def analyze(txt):
    echo, layers = parse_gcode(txt)
    type_len = Counter()
    type_n = Counter()
    bbox = [1e9, 1e9, -1e9, -1e9]
    obox = [1e9, 1e9, -1e9, -1e9]
    for z, segs in layers.items():
        for s in segs:
            if not s["t"]:
                continue
            type_len[s["t"]] += s["l"]
            type_n[s["t"]] += 1
            bbox[0] = min(bbox[0], s["x0"], s["x"])
            bbox[1] = min(bbox[1], s["y0"], s["y"])
            bbox[2] = max(bbox[2], s["x0"], s["x"])
            bbox[3] = max(bbox[3], s["y0"], s["y"])
            if s["t"] == "Outer wall":
                obox[0] = min(obox[0], s["x0"], s["x"])
                obox[1] = min(obox[1], s["y0"], s["y"])
                obox[2] = max(obox[2], s["x0"], s["x"])
                obox[3] = max(obox[3], s["y0"], s["y"])
    zs = sorted(layers)
    per = []
    for z in zs:
        segs = layers[z]
        tlen = Counter()
        for s in segs:
            if s["t"]:
                tlen[s["t"]] += s["l"]
        per.append((z, dict(tlen), len(segs)))
    top_zs = [z for z in zs if any(s["t"] == "Top surface"
                                  for s in layers[z])]
    bot_zs = [z for z in zs if any(s["t"] == "Bottom surface"
                                  for s in layers[z])]
    top_z = max(top_zs) if top_zs else (max(zs) if zs else None)
    bot_z = min(bot_zs) if bot_zs else (min(zs) if zs else None)
    top_segs = [s for s in layers.get(top_z, []) if s["t"]]
    bot_segs = [s for s in layers.get(bot_z, []) if s["t"]]
    top_surf = [s for s in layers.get(top_z, []) if s["t"] == "Top surface"]
    bot_surf = [s for s in layers.get(bot_z, []) if s["t"] == "Bottom surface"]
    return dict(echo=echo, nlayers=len(layers), zmin=bot_z,
                zmax=max(zs) if zs else None,
                type_len=type_len, type_n=type_n, bbox=bbox, obox=obox,
                per=per,
                top=dir_stats(top_surf or top_segs),
                bot=dir_stats(bot_surf or bot_segs),
                top_types={t: round(sum(s["l"] for s in top_segs
                                        if s["t"] == t), 1)
                           for t in sorted({s["t"] for s in top_segs})},
                bot_types={t: round(sum(s["l"] for s in bot_segs
                                        if s["t"] == t), 1)
                           for t in sorted({s["t"] for s in bot_segs})})


def dump_stats(tag, a):
    print(f"{LOG} {tag} echo={a['echo']}")
    print(f"{LOG} {tag} layers={a['nlayers']} top_layer_z={a['zmin']}.."
          f"{a['zmax']} bbox={[round(x, 3) for x in a['bbox']]} "
          f"outer_bbox={[round(x, 3) for x in a['obox']]}")
    ow = a["obox"][2] - a["obox"][0]
    oh = a["obox"][3] - a["obox"][1]
    print(f"{LOG} {tag} outer_size={ow:.3f}x{oh:.3f}")
    print(f"{LOG} {tag} types="
          f"{[(t, round(v, 1), a['type_n'][t]) for t, v in a['type_len'].most_common()]}")
    print(f"{LOG} {tag} top_types={a['top_types']} top_path={a['top']}")
    print(f"{LOG} {tag} bot_types={a['bot_types']} bot_path={a['bot']}")
    print(f"{LOG} {tag} bottom 8 layers:")
    for z, tlen, n in a["per"][:8]:
        print(f"{LOG}   z={z} n={n} "
              f"{[(t, round(v, 1)) for t, v in sorted(tlen.items(), key=lambda kv: -kv[1])[:4]]}")
    print(f"{LOG} {tag} top 10 layers:")
    for z, tlen, n in a["per"][-10:]:
        print(f"{LOG}   z={z} n={n} "
              f"{[(t, round(v, 1)) for t, v in sorted(tlen.items(), key=lambda kv: -kv[1])[:4]]}")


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


def find_row(session, matcher, max_down=32):
    from harness import process_panel as pp
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        return None, None, ""
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    last_join = ""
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
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.35)
    return None, None, ""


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


def find_combo_control(session, y_row):
    """The actual value widget is a wxWindowNR with the current value as its
    window text (e.g. 'Monotonic line'), centered on the OCR row."""
    from harness import process_panel as pp, winutil
    f = pp.frect(session)
    best = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "wxWindowNR" or not t.strip():
            continue
        if not pp.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        if not (100 <= w <= 220 and 14 <= hh <= 34):
            continue
        cy = (r[1] + r[3]) // 2 - f[1]
        if abs(cy - y_row) <= 16 and 180 <= lx <= 380:
            if best is None or abs(cy - y_row) < best[0]:
                best = (abs(cy - y_row), r, h, t.strip())
    if not best:
        return None
    return best[1], best[2], best[3]


def combo_hwnd_at(session, rect, y_row):
    from harness import winutil
    hit = find_combo_control(session, y_row)
    if not hit:
        return None, "", 0, 0
    r, h, cur = hit
    sx, sy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    buf = ctypes.create_unicode_buffer(256)
    winutil.user32.GetWindowTextW(h, buf, 256)
    return h, buf.value or cur, sx, sy


def popup_open(session, rect, y_row):
    from harness import export_util, mix_dialog_util as mdu, winutil
    import numpy as np
    h, cur, sx, sy = combo_hwnd_at(session, rect, y_row)
    if h:
        print(f"{LOG} combo hwnd=0x{h:x} cls={winutil.window_class(h)!r} "
              f"cur={cur!r} center=({sx},{sy})")
    else:
        print(f"{LOG} no combo control near y={y_row}")
        return None, None, "", []
    winutil.msg_click_screen(sx, sy, session.hwnd)
    popup = None
    for _ in range(20):
        popup = export_util.wait_popup(session.pid, timeout_s=0.5)
        if popup:
            break
    print(f"{LOG} popup={popup}")
    if not popup:
        return h, None, cur, []
    pr, ph = popup[2], popup[3]
    time.sleep(0.8)
    words = []
    for _ in range(3):
        w, hgt, bgra = winutil.capture_window(ph)
        img = np.frombuffer(bgra, np.uint8).reshape(hgt, w, 4)[:, :, :3]
        words = mdu.ocr_words_img(img, scale=3)
        if words:
            break
        time.sleep(0.6)
    print(f"{LOG} popup words="
          f"{[(t, x, y) for t, x, y, ww, hh in words]}")
    return h, popup, cur, words


def popup_click(popup, words, target_words):
    from harness import winutil
    pr = popup[2]
    texts = [t.lower() for t, *_ in words]
    tw = [x.lower() for x in target_words]
    n = len(tw)
    for i in range(len(texts) - n + 1):
        if texts[i:i + n] != tw:
            continue
        toks = words[i:i + n]
        cys = [t[2] + t[4] / 2.0 for t in toks]
        if max(cys) - min(cys) > 14:
            continue
        x0 = min(t[1] for t in toks)
        x1 = max(t[1] + t[3] for t in toks)
        cy = int(sum(cys) / len(cys))
        winutil.user32.SetCursorPos(pr[0] + (x0 + x1) // 2, pr[1] + cy)
        time.sleep(0.15)
        winutil.real_click_screen(pr[0] + (x0 + x1) // 2, pr[1] + cy)
        print(f"{LOG} popup click {target_words} at "
              f"({(x0 + x1) // 2},{cy})")
        time.sleep(1.5)
        return True
    return False


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import export_util, mix_dialog_util as mdu, winutil
    from m2_slice_chain import wait_slicing_done
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)
    import numpy as np

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g0 = Path(args.datadir).parent / "probe267_g0.gcode"
    g1 = Path(args.datadir).parent / "probe267_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_cube={add_cube(session)} "
              f"info={m7.object_info_text(session)[:80]!r}")
        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=180)
        ok0, _ = export_and_check(session, g0, timeout_s=120)
        print(f"{LOG} baseline slice={sliced0} export={ok0}")
        if ok0:
            dump_stats("base", analyze(g0.read_text(errors="replace")))
        if not (sliced0 and ok0):
            return 1

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        import m8x_266_wall_loops_thin_wall_combo as c266
        print(f"{LOG} open_strength={c266.open_strength_page(session)}")

        # dump all rows on the Strength page top-to-bottom
        from harness import process_panel as pp
        pp.neutralize_focus(session)
        vp = pp.options_viewport(session)
        if vp:
            pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
            time.sleep(0.8)
        for k in range(4):
            words = pp.ocr_band(session)
            rows = {}
            for w, x, y, ww, hh in words:
                rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
            print(f"{LOG} band[{k}] rows="
                  f"{[' '.join(t[0] for t in sorted(v, key=lambda q: q[1])) for _key, v in sorted(rows.items())]}")
            pp.wheel_viewport(session, vp, 4, delta=-120)
            time.sleep(0.6)

        # numeric rows: inspect defaults first via live values
        for label, matcher in (
                ("top_shell_layers", lambda t: "top shell layers" in t),
                ("bottom_shell_layers", lambda t: "bottom shell layers" in t),
                ("top_color_penetration_layers",
                 lambda t: "paint penetration" in t and "top" in t)):
            rect, y, txt = find_row(session, matcher)
            hit = pp.option_edit_at(session, y) if y else None
            val = mdu.edit_value(hit[1]) if hit else None
            print(f"{LOG} default {label}: row={txt!r} edit={val!r}")

        ok_tl, old_tl, new_tl = set_row_float(
            session, lambda t: "top shell layers" in t, "5")
        print(f"{LOG} top_shell_layers {old_tl!r}->{new_tl!r} ok={ok_tl}")
        time.sleep(1.5)
        ok_bl, old_bl, new_bl = set_row_float(
            session, lambda t: "bottom shell layers" in t, "3")
        print(f"{LOG} bottom_shell_layers {old_bl!r}->{new_bl!r} ok={ok_bl}")
        time.sleep(1.5)
        ok_pen, old_pen, new_pen = set_row_float(
            session, lambda t: "paint penetration" in t and "top" in t, "3")
        print(f"{LOG} top_color_penetration {old_pen!r}->{new_pen!r} "
              f"ok={ok_pen}")
        time.sleep(1.5)

        # top surface pattern combo: dump options then click Concentric
        def do_combo(matcher, target_words_batch, tag):
            rect, y_row, txt = find_row(session, matcher)
            print(f"{LOG} {tag} combo row {txt!r} rect={rect} y={y_row}")
            if not y_row:
                return False
            h, popup, cur, words = popup_open(session, rect, y_row)
            if not popup:
                return False
            ok = False
            for tw in target_words_batch:
                if popup_click(popup, words, tw):
                    print(f"{LOG} {tag} picked {tw}")
                    ok = True
                    break
            if not ok:
                print(f"{LOG} {tag} no target in {target_words_batch}")
                winutil.user32.keybd_event(0x1B, 0, 0, 0)
                winutil.user32.keybd_event(0x1B, 0, 2, 0)
                time.sleep(0.5)
                return ok
            time.sleep(1.5)
            hit = find_combo_control(session, y_row)
            print(f"{LOG} {tag} after click control="
                  f"{hit[2] if hit else None!r}")
            return ok

        ok_tp = do_combo(lambda t: "top surface pattern" in t,
                         [["Concentric"], ["concentric"]], "top_pattern")
        time.sleep(1.5)
        ok_bp = do_combo(lambda t: "bottom surface pattern" in t,
                         [["Rectilinear"], ["rectilinear"],
                          ["Aligned", "rectilinear"]], "bottom_pattern")
        time.sleep(2.5)
        print(f"{LOG} ui_ok tl={ok_tl} bl={ok_bl} pen={ok_pen} "
              f"tp={ok_tp} bp={ok_bp}")
        # re-dump live values and current pattern rows
        for label, matcher in (
                ("top_shell_layers", lambda t: "top shell layers" in t),
                ("bottom_shell_layers", lambda t: "bottom shell layers" in t),
                ("top_color_penetration_layers",
                 lambda t: "paint penetration" in t and "top" in t),
                ("top_surface_pattern",
                 lambda t: "top surface pattern" in t),
                ("bottom_surface_pattern",
                 lambda t: "bottom surface pattern" in t)):
            rect, y, txt = find_row(session, matcher)
            hit = pp.option_edit_at(session, y) if y else None
            val = mdu.edit_value(hit[1]) if hit else None
            print(f"{LOG} after {label}: row={txt!r} edit={val!r}")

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
            dump_stats("combo", analyze(g1.read_text(errors="replace")))
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
