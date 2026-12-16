#!/usr/bin/env python3
# probe_268_calib.py — calibrate #268 (cube; Strength > Infill): dump UI
# rows/combo options, set sparse_infill_density=20 / pattern=gyroid /
# direction=45 / infill_wall_overlap=15 / gap_fill_target=everywhere, slice
# baseline + combo, print G-code echo/spacing/direction/gap-fill stats.
# diag-only.
import ctypes
import math
import re
import statistics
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

LOG = "[p268cal]"
KEYS = ("sparse_infill_density", "sparse_infill_pattern", "infill_direction",
        "infill_wall_overlap", "gap_fill_target", "sparse_infill_line_width",
        "layer_height", "wall_loops", "sparse_infill_anchor")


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


def pattern_stats(segs):
    angs = Counter()
    lens = []
    for s in segs:
        dx, dy = s["x"] - s["x0"], s["y"] - s["y0"]
        ln = math.hypot(dx, dy)
        if ln <= 0.2:
            continue
        angs[round(math.degrees(math.atan2(dy, dx)) % 180, 0)] += ln
        lens.append(ln)
    tot = sum(angs.values()) or 1.0
    top = angs.most_common(8)
    # fraction in the dominant 45° diagonal families (grid) vs spread
    near45 = sum(v for a, v in angs.items() if min(abs(a - 45), abs(a - 135)) <= 4)
    return dict(n=len(lens), total=round(tot, 1),
                mean_len=round(statistics.mean(lens), 2) if lens else 0,
                max_len=round(max(lens), 2) if lens else 0,
                frac_45=round(near45 / tot, 3),
                top_angles=[(int(a), round(v, 1)) for a, v in top])


def scanline_spacings(layers, zs=(5.05, 10.05, 15.05, 20.05),
                      ys=(128.0, 132.0, 136.0, 140.0, 144.0)):
    diffs = []
    for z in zs:
        zz = min(layers, key=lambda q: abs(q - z)) if layers else None
        if zz is None or abs(zz - z) > 0.2:
            continue
        segs = [s for s in layers[zz] if s["t"] == "Sparse infill"]
        for yl in ys:
            xs = []
            for s in segs:
                y0, y1 = s["y0"], s["y"]
                if (y0 - yl) * (y1 - yl) <= 0 and abs(y1 - y0) > 1e-9:
                    if min(y0, y1) - 1e-9 <= yl <= max(y0, y1) + 1e-9:
                        xs.append(s["x0"] + (s["x"] - s["x0"])
                                  * (yl - y0) / (y1 - y0))
            xs.sort()
            cl = []
            for x in xs:
                if cl and abs(x - cl[-1]) < 0.25:
                    continue
                cl.append(x)
            for a, b in zip(cl, cl[1:]):
                if 0.3 <= (b - a) <= 12.0:
                    diffs.append(b - a)
    diffs.sort()
    if not diffs:
        return None
    n = len(diffs)
    return dict(n=n, median=round(statistics.median(diffs), 4),
                mean=round(statistics.mean(diffs), 4),
                p10=round(diffs[int(n * 0.1)], 4),
                p90=round(diffs[int(n * 0.9)], 4),
                common=[(round(k, 2), v) for k, v in
                        Counter(round(d, 1) for d in diffs).most_common(6)])


def analyze(txt):
    echo, layers = parse_gcode(txt)
    type_len = Counter()
    type_n = Counter()
    obox = [1e9, 1e9, -1e9, -1e9]
    gap_mid = 0.0
    sparse_mid = 0.0
    for z, segs in layers.items():
        for s in segs:
            if not s["t"]:
                continue
            type_len[s["t"]] += s["l"]
            type_n[s["t"]] += 1
            if s["t"] == "Outer wall":
                obox[0] = min(obox[0], s["x0"], s["x"])
                obox[1] = min(obox[1], s["y0"], s["y"])
                obox[2] = max(obox[2], s["x0"], s["x"])
                obox[3] = max(obox[3], s["y0"], s["y"])
            if 1.0 <= z <= 25.0:
                if s["t"] == "Gap infill":
                    gap_mid += s["l"]
                if s["t"] == "Sparse infill":
                    sparse_mid += s["l"]
    zs = sorted(layers)
    mid_segs = [s for z, segs in layers.items() if 2.0 <= z <= 22.0
                for s in segs if s["t"] == "Sparse infill"]
    return dict(echo=echo, nlayers=len(layers), zmax=max(zs) if zs else 0,
                type_len=type_len, type_n=type_n, obox=obox,
                gap_mid=gap_mid, sparse_mid=sparse_mid,
                pattern=pattern_stats(mid_segs),
                spacing=scanline_spacings(layers))


def dump_stats(tag, a):
    print(f"{LOG} {tag} echo={a['echo']}")
    print(f"{LOG} {tag} layers={a['nlayers']} zmax={a['zmax']} "
          f"outer_bbox={[round(x, 3) for x in a['obox']]} "
          f"size={a['obox'][2]-a['obox'][0]:.3f}x"
          f"{a['obox'][3]-a['obox'][1]:.3f}")
    print(f"{LOG} {tag} types="
          f"{[(t, round(v, 1), a['type_n'][t]) for t, v in a['type_len'].most_common()]}")
    print(f"{LOG} {tag} sparse_mid_len={a['sparse_mid']:.1f} "
          f"gap_mid_len={a['gap_mid']:.1f}")
    print(f"{LOG} {tag} pattern={a['pattern']}")
    print(f"{LOG} {tag} spacing={a['spacing']}")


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
            print(f"{LOG} scan[{i}] {join[:130]!r}")
            last_join = join
        vp = pp.options_viewport(session)
        if not vp:
            break
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.35)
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


def find_combo_control(session, y_row):
    from harness import process_panel as pp
    f = pp.frect(session)
    best = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "wxWindowNR" or not t.strip():
            continue
        if not pp.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        if not (90 <= w <= 260 and 14 <= hh <= 34):
            continue
        cy = (r[1] + r[3]) // 2 - f[1]
        if abs(cy - y_row) <= 16 and 180 <= lx <= 390:
            if best is None or abs(cy - y_row) < best[0]:
                best = (abs(cy - y_row), r, h, t.strip())
    if not best:
        return None
    return best[1], best[2], best[3]


def wheel_popup(pr, notches=3, delta=-120):
    from harness import winutil
    cx, cy = (pr[0] + pr[2]) // 2, (pr[1] + pr[3]) // 2
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.2)
    for _ in range(abs(notches)):
        ev = winutil._INPUT()
        ev.type = 0
        ev.value.dx = 0
        ev.value.dy = 0
        ev.value.mouseData = delta & 0xFFFFFFFF
        ev.value.dwFlags = 0x0800
        winutil.user32.SendInput(1, ctypes.byref(ev),
                                 ctypes.sizeof(winutil._INPUT))
        time.sleep(0.12)
    time.sleep(0.6)


def popup_find_click(popup, words, candidates):
    from harness import winutil
    pr = popup[2]
    texts = [t.lower() for t, *_ in words]
    for target_words in candidates:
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
            yc = int(sum(cys) / len(cys))
            winutil.user32.SetCursorPos(pr[0] + (x0 + x1) // 2, pr[1] + yc)
            time.sleep(0.15)
            winutil.real_click_screen(pr[0] + (x0 + x1) // 2, pr[1] + yc)
            print(f"{LOG} popup click {target_words} at "
                  f"({(x0 + x1) // 2},{yc})")
            return target_words
    return None


def set_combo(session, matcher, candidates, tag, scroll=True):
    from harness import export_util, mix_dialog_util as mdu, process_panel as pp
    from harness import winutil
    import numpy as np
    if candidates and isinstance(candidates[0], str):
        candidates = [candidates]
    rect, y_row, txt = find_row(session, matcher)
    print(f"{LOG} {tag} row {txt!r} rect={rect} y={y_row}")
    if not y_row:
        return False, None, None
    hit = find_combo_control(session, y_row)
    if not hit:
        f = pp.frect(session)
        for t, c, r, h, lx, ly in pp.kids(session):
            if not pp.user32.IsWindowVisible(h):
                continue
            cy = (r[1] + r[3]) // 2 - f[1]
            if abs(cy - y_row) <= 22 and lx < 430:
                print(f"{LOG}   {tag} kid c={c!r} t={t[:28]!r} "
                      f"local=({lx},{ly}) rect={r}")
        print(f"{LOG} {tag} combo control not found")
        return False, None, None
    r, h, cur = hit
    buf = ctypes.create_unicode_buffer(256)
    winutil.user32.GetWindowTextW(h, buf, 256)
    before = buf.value or cur
    print(f"{LOG} {tag} combo hwnd=0x{h:x} rect={r} cur={before!r}")
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    winutil.msg_click_screen(cx, cy, session.hwnd)
    popup = None
    for _ in range(20):
        popup = export_util.wait_popup(session.pid, timeout_s=0.5)
        if popup:
            break
    print(f"{LOG} {tag} popup={popup}")
    if not popup:
        return False, before, None
    pr, ph = popup[2], popup[3]
    time.sleep(0.8)
    picked = None
    for rnd in range(5 if scroll else 1):
        words = []
        for _ in range(3):
            w, hgt, bgra = winutil.capture_window(ph)
            img = np.frombuffer(bgra, np.uint8).reshape(hgt, w, 4)[:, :, :3]
            words = mdu.ocr_words_img(img, scale=3)
            if words:
                break
            time.sleep(0.6)
        print(f"{LOG} {tag} popup rnd{rnd} words="
              f"{[(t, x, y) for t, x, y, ww, hh in words]}")
        picked = popup_find_click(popup, words, candidates)
        if picked:
            print(f"{LOG} {tag} picked {picked}")
            break
        if rnd < 4 and scroll:
            wheel_popup(pr, 3, -120)
    if not picked:
        print(f"{LOG} {tag} targets {candidates} not found")
        winutil.user32.keybd_event(0x1B, 0, 0, 0)
        winutil.user32.keybd_event(0x1B, 0, 2, 0)
        time.sleep(0.5)
        return False, before, None
    time.sleep(1.5)
    hit2 = find_combo_control(session, y_row)
    after = None
    if hit2:
        buf = ctypes.create_unicode_buffer(256)
        winutil.user32.GetWindowTextW(hit2[1], buf, 256)
        after = buf.value or hit2[2]
    print(f"{LOG} {tag} after control={after!r}")
    return bool(after and picked[0].lower() in after.lower()), before, after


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
    g0 = Path(args.datadir).parent / "probe268_g0.gcode"
    g1 = Path(args.datadir).parent / "probe268_g1.gcode"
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
        print(f"{LOG} open_strength={open_strength_page(session)}")

        # dump rows on Strength page across bands (first 3 bands)
        pp.neutralize_focus(session)
        vp = pp.options_viewport(session)
        if vp:
            pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
            time.sleep(0.8)
        for k in range(3):
            words = pp.ocr_band(session)
            rows = {}
            for w, x, y, ww, hh in words:
                rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
            print(f"{LOG} band[{k}] rows="
                  f"{[' '.join(t[0] for t in sorted(v, key=lambda q: q[1])) for _k, v in sorted(rows.items())]}")
            pp.wheel_viewport(session, vp, 4, delta=-120)
            time.sleep(0.6)

        ok_den, old_den, new_den = set_row_float(
            session, lambda t: "sparse infill density" in t, "20")
        print(f"{LOG} density {old_den!r}->{new_den!r} ok={ok_den}")
        time.sleep(1.5)
        ok_pat, old_pat, new_pat = set_combo(
            session, lambda t: "sparse infill pattern" in t,
            ["Gyroid"], "pattern")
        print(f"{LOG} pattern {old_pat!r}->{new_pat!r} ok={ok_pat}")
        time.sleep(1.5)
        ok_dir, old_dir, new_dir = set_row_float(
            session, lambda t: "sparse infill direction" in t, "45")
        print(f"{LOG} direction {old_dir!r}->{new_dir!r} ok={ok_dir}")
        time.sleep(1.5)
        ok_ov, old_ov, new_ov = set_row_float(
            session, lambda t: "overlap" in t and "infill" in t, "15")
        print(f"{LOG} overlap {old_ov!r}->{new_ov!r} ok={ok_ov}")
        time.sleep(1.5)
        ok_gap, old_gap, new_gap = set_combo(
            session, lambda t: "gap fill" in t,
            [["Everywhere"], ["everywhere"], ["All", "surfaces"]], "gapfill")
        print(f"{LOG} gap_fill {old_gap!r}->{new_gap!r} ok={ok_gap}")
        time.sleep(2.5)
        print(f"{LOG} ui_ok den={ok_den} pat={ok_pat} dir={ok_dir} "
              f"ov={ok_ov} gap={ok_gap}")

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
