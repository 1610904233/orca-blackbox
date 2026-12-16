#!/usr/bin/env python3
# m8x_268_infill_density_pattern_combo.py — 飞书基线 #268（工艺参数组合, P0）
# feishu: baseline#268
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加标准模型 > 立方体；
#       默认基准切片；设 sparse_infill_density=20% /
#       sparse_infill_pattern=gyroid / infill_direction=45 /
#       infill_wall_overlap=15% / gap_fill_target=everywhere 后重新切片。
# 预期: 组合写入正确、切片成功；填充线距对应 20% 密度，图案和方向符合设置；
#       填充与墙重叠 15%，缝隙填充完整，外墙尺寸不变。
#
# 实测口径（12-16）：
#   - 模型 = Add Primitive > Cube（27×27×27mm，136 层）；预设默认
#     sparse_infill_density=15% / pattern=grid / direction=45 /
#     infill_wall_overlap=15% / gap_fill_target=topbottom；组合实际改动
#     density、pattern、gap_fill_target（direction/overlap 写入并回读=45/15%）；
#   - Strength > Infill 页：稀疏密度/方向/重叠是数值 Edit；图案下拉是带
#     值文本的 wxWindowNR，弹窗较长（Gyroid 在下滚 3 档后出现）；
#     'Apply gap fill' 下拉三项 Everywhere / Top and bottom surfaces /
#     Nowhere，选 Everywhere；
#   - 密度/间距：中段层（2<=z<=25）内墙凸包面积 A、稀疏填充总长 L，
#     覆盖率 w·L/A（w=0.45）基线 grid15%=0.186、组合 gyroid20%=0.226
#     （标称 20%，容差 ±25%）；水平扫描线交点中位线距 2.54mm vs 标称
#     w/密度=2.25mm（+13%，容差 ±25%）；
#   - 图案：基线 grid 直长段平均 9.16mm、45°/135° 占比 0.86；组合 gyroid
#     细曲线平均 0.73mm、45883 段、最大 4.73mm、45° 占比 0.13、角度分散；
#   - 缝隙填充：方形实体墙+填充无缝隙段（Gap infill=0），目标回读 everywhere；
#   - 重叠/外形：infill_wall_overlap 回读 15%；外墙包围盒 26.580×26.580mm、
#     136 层、Zmax 27.05、内外墙总长不变。
#
# 录像: artifacts/shots/m8x_268_infill_density_pattern_combo/m8x_268_infill_density_pattern_combo_run.mp4
import ctypes
import math
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x268]"
KEYS = ("sparse_infill_density", "sparse_infill_pattern", "infill_direction",
        "infill_wall_overlap", "gap_fill_target", "sparse_infill_line_width",
        "layer_height", "wall_loops")
OCR_BUDGET = 200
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


def hull_area(pts):
    pts = sorted(set((round(x, 3), round(y, 3)) for x, y in pts))
    if len(pts) < 3:
        return 0.0

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo = []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    up = []
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    h = lo[:-1] + up[:-1]
    a = 0.0
    for (x1, y1), (x2, y2) in zip(h, h[1:] + h[:1]):
        a += x1 * y2 - x2 * y1
    return abs(a) / 2.0


def pattern_stats(segs):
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
    near45 = sum(v for a, v in angs.items()
                 if min(abs(a - 45), abs(a - 135)) <= 4)
    return dict(n=len(lens), total=tot,
                mean_len=statistics.mean(lens) if lens else 0.0,
                max_len=max(lens) if lens else 0.0,
                frac_45=near45 / tot,
                top_angles=[(int(a), round(v, 1))
                            for a, v in angs.most_common(6)])


def scanline_spacing(layers, z=10.05):
    zz = min(layers, key=lambda q: abs(q - z)) if layers else None
    if zz is None or abs(zz - z) > 0.2:
        return None
    segs = [s for s in layers[zz] if s["t"] == "Sparse infill"]
    diffs = []
    for yl in (125.0, 127.0, 129.0, 131.0, 133.0, 135.0, 137.0, 139.0,
               141.0, 143.0, 145.0, 147.0):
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
            if cl and abs(x - cl[-1]) < 0.15:
                continue
            cl.append(x)
        diffs += [b - a for a, b in zip(cl, cl[1:]) if b - a > 0.2]
    if not diffs:
        return None
    diffs.sort()
    n = len(diffs)
    return dict(n=n, median=statistics.median(diffs),
                p25=diffs[int(n * 0.25)], p75=diffs[int(n * 0.75)])


def analyze(txt):
    echo, layers = parse_gcode(txt)
    type_len = Counter()
    obox = [1e9, 1e9, -1e9, -1e9]
    gaps = 0.0
    for z, segs in layers.items():
        for s in segs:
            if not s["t"]:
                continue
            type_len[s["t"]] += s["l"]
            if s["t"] == "Outer wall":
                obox[0] = min(obox[0], s["x0"], s["x"])
                obox[1] = min(obox[1], s["y0"], s["y"])
                obox[2] = max(obox[2], s["x0"], s["x"])
                obox[3] = max(obox[3], s["y0"], s["y"])
            if s["t"] == "Gap infill":
                gaps += s["l"]
    zs = sorted(layers)
    w = float(str(echo.get("sparse_infill_line_width", "0.45"))
              .replace("%", "").strip() or 0.45)
    # mid-layer density coverage: w * L_sparse / A_inner (inner wall hull)
    covs = []
    for z in zs:
        if not (2.0 <= z <= 25.0):
            continue
        segs = layers[z]
        sp = [s for s in segs if s["t"] == "Sparse infill"]
        iw = [s for s in segs if s["t"] == "Inner wall"]
        if not sp or not iw:
            continue
        pts = [(s["x0"], s["y0"]) for s in iw] \
            + [(s["x"], s["y"]) for s in iw]
        area = hull_area(pts)
        if area > 100.0:
            covs.append(w * sum(s["l"] for s in sp) / area)
    mid_segs = [s for z in zs if 2.0 <= z <= 22.0
                for s in layers[z] if s["t"] == "Sparse infill"]
    # sparse infill extents in mid layers (overlap-to-wall check)
    sbox = [1e9, 1e9, -1e9, -1e9]
    for s in mid_segs:
        sbox[0] = min(sbox[0], s["x0"], s["x"])
        sbox[1] = min(sbox[1], s["y0"], s["y"])
        sbox[2] = max(sbox[2], s["x0"], s["x"])
        sbox[3] = max(sbox[3], s["y0"], s["y"])
    return dict(echo=echo, nlayers=len(layers), zmax=max(zs) if zs else 0,
                type_len=type_len, obox=obox, gaps=gaps,
                wall_len=type_len.get("Outer wall", 0.0)
                + type_len.get("Inner wall", 0.0),
                coverage=statistics.mean(covs) if covs else 0.0,
                coverage_n=len(covs),
                pattern=pattern_stats(mid_segs),
                spacing=scanline_spacing(layers), sbox=sbox)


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
        print(f"{LOG} Strength tab attempt{attempt}={tab}")
        if not tab:
            time.sleep(1.5)
            continue
        joined = " ".join(w.lower() for w, *_ in pp.ocr_band(session))
        print(f"{LOG} strength band={joined[:110]!r}")
        if "thin wall" in joined:
            return True
        sw = pp.advanced_switch(session)
        if not sw:
            print(f"{LOG} Advanced switch not found")
            return False
        print(f"{LOG} toggling Advanced switch {sw[0]}")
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
    results = {}
    g0 = Path(args.datadir).parent / "m8x_268_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_268_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = add_cube(session)
        info0 = m7.object_info_text(session)
        results["添加标准模型 立方体"] = (
            f"PASS (info={info0[:44]!r})"
            if ok_model and "cube" in info0.lower()
            else f"FAIL (ok={ok_model}, info={info0[:60]!r})")
        if not results["添加标准模型 立方体"].startswith("PASS"):
            return m7.m7_verdict(results)

        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=180)
        ok0, _b0 = export_and_check(session, g0, timeout_s=120)
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        a0 = analyze(txt0) if txt0 else None
        if a0:
            print(f"{LOG} baseline echo={a0['echo']} layers={a0['nlayers']} "
                  f"zmax={a0['zmax']} outer_bbox={a0['obox']}")
            print(f"{LOG} baseline coverage={a0['coverage']:.4f} "
                  f"pattern={a0['pattern']} spacing={a0['spacing']} "
                  f"gaps={a0['gaps']:.1f}")
        results["基准切片+导出"] = (
            f"PASS (echo={len(a0['echo']) if a0 else 0} keys, "
            f"layers={a0['nlayers'] if a0 else 0})"
            if sliced0 and ok0 and a0 and a0["echo"] and a0["nlayers"]
            else "FAIL")
        if not results["基准切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        ok_page = open_strength_page(session)
        results["Strength 参数页"] = "PASS" if ok_page else "FAIL"
        if not ok_page:
            return m7.m7_verdict(results)

        ok_den, old_den, new_den = set_row_float(
            session, lambda t: "sparse infill density" in t, "20")
        print(f"{LOG} density {old_den!r}->{new_den!r} ok={ok_den}")
        time.sleep(1.5)
        ok_pat, old_pat, new_pat = set_combo(
            session, lambda t: "sparse infill pattern" in t,
            [["Gyroid"]], "pattern")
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
            [["Everywhere"]], "gapfill", scroll=False)
        print(f"{LOG} gap_fill {old_gap!r}->{new_gap!r} ok={ok_gap}")
        time.sleep(2.5)
        ui_ok = all((ok_den, ok_pat, ok_dir, ok_ov, ok_gap))
        results["5 项填充参数写入"] = (
            f"PASS (density={new_den}, pattern={new_pat}, "
            f"direction={new_dir}, overlap={new_ov}, gap={new_gap})"
            if ui_ok else
            f"FAIL (den={ok_den}/{new_den}, pat={ok_pat}/{new_pat}, "
            f"dir={ok_dir}/{new_dir}, ov={ok_ov}/{new_ov}, "
            f"gap={ok_gap}/{new_gap})")
        if not ui_ok:
            return m7.m7_verdict(results)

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
        ok1, _b1 = export_and_check(session, g1, timeout_s=120)
        txt1 = g1.read_text(errors="replace") if ok1 else ""
        a1 = analyze(txt1) if txt1 else None
        if a1:
            print(f"{LOG} combo echo={a1['echo']} layers={a1['nlayers']} "
                  f"zmax={a1['zmax']} outer_bbox={a1['obox']}")
            print(f"{LOG} combo coverage={a1['coverage']:.4f} "
                  f"pattern={a1['pattern']} spacing={a1['spacing']} "
                  f"gaps={a1['gaps']:.1f}")
            print(f"{LOG} combo types="
                  f"{[(t, round(v, 1)) for t, v in a1['type_len'].most_common(8)]}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(a1['echo']) if a1 else 0} keys, "
            f"layers={a1['nlayers'] if a1 else 0})"
            if sliced1 and ok1 and a1 and a1["echo"] and a1["nlayers"]
            else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        want = {"sparse_infill_density": "20%",
                "sparse_infill_pattern": "gyroid",
                "infill_direction": "45",
                "infill_wall_overlap": "15%",
                "gap_fill_target": "everywhere"}
        echo_ok = all(str(a1["echo"].get(k, "")).strip().lower() == v
                      for k, v in want.items())
        results["G-code 回读 5 项填充参数"] = (
            f"PASS (echo={a1['echo']})" if echo_ok
            else f"FAIL (echo={a1['echo']})")

        # density / line spacing corresponds to 20%
        w = float(str(a1["echo"].get("sparse_infill_line_width", "0.45"))
                  .strip() or 0.45)
        dens = 0.20
        cov = a1["coverage"]
        sp = a1["spacing"] or {}
        med = sp.get("median")
        nominal_pitch = w / dens
        cov_ok = abs(cov / dens - 1.0) <= 0.25
        pitch_ok = (med is not None
                    and abs(med / nominal_pitch - 1.0) <= 0.25)
        results["填充线距对应20%密度"] = (
            f"PASS (coverage={cov:.3f} vs 0.20, median_pitch="
            f"{med:.2f}mm vs nominal {nominal_pitch:.2f}mm)"
            if cov_ok and pitch_ok else
            f"FAIL (coverage={cov:.3f}, median_pitch={med}, "
            f"nominal={nominal_pitch:.2f})")

        # pattern gyroid: curved fine segments vs baseline straight grid
        p0, p1 = a0["pattern"], a1["pattern"]
        pat_ok = (str(a1["echo"].get("sparse_infill_pattern", "")).lower()
                  == "gyroid"
                  and p1["n"] >= 20000 and p1["mean_len"] <= 2.0
                  and p1["frac_45"] <= 0.30
                  and p0["mean_len"] >= 5.0 and p0["frac_45"] >= 0.70)
        results["图案切换为gyroid（曲线指纹）"] = (
            f"PASS (base n={p0['n']} mean={p0['mean_len']:.2f}mm "
            f"45°={p0['frac_45']:.2f}; combo n={p1['n']} "
            f"mean={p1['mean_len']:.2f}mm 45°={p1['frac_45']:.2f})"
            if pat_ok else
            f"FAIL (base={p0}, combo={p1})")

        results["填充方向45°"] = (
            f"PASS (echo infill_direction="
            f"{a1['echo'].get('infill_direction')!r})"
            if str(a1["echo"].get("infill_direction", "")).strip() == "45"
            else f"FAIL (echo={a1['echo'].get('infill_direction')!r})")

        # overlap 15%: echo + sparse infill extents equivalent to baseline
        sb0, sb1 = a0["sbox"], a1["sbox"]
        ext_diff = max(abs(sb1[i] - sb0[i]) for i in range(4))
        ov_ok = (str(a1["echo"].get("infill_wall_overlap", "")).lower()
                 == "15%" and ext_diff <= 0.25)
        results["填充与墙重叠15%"] = (
            f"PASS (echo={a1['echo'].get('infill_wall_overlap')}, "
            f"sparse_extent_diff={ext_diff:.2f}mm, sbox={[round(x,2) for x in sb1]})"
            if ov_ok else
            f"FAIL (echo={a1['echo'].get('infill_wall_overlap')}, "
            f"extent_diff={ext_diff:.2f})")

        # gap fill target everywhere; this cube has no gap segments
        gap_ok = (str(a1["echo"].get("gap_fill_target", "")).lower()
                  == "everywhere")
        results["缝隙填充目标everywhere（方形无缝隙段）"] = (
            f"PASS (echo=everywhere, Gap infill={a1['gaps']:.1f}mm)"
            if gap_ok else
            f"FAIL (echo={a1['echo'].get('gap_fill_target')}, "
            f"gaps={a1['gaps']:.1f})")

        # outer wall size / layers / wall length unchanged
        w0 = a0["obox"][2] - a0["obox"][0]
        h0 = a0["obox"][3] - a0["obox"][1]
        w1 = a1["obox"][2] - a1["obox"][0]
        h1 = a1["obox"][3] - a1["obox"][1]
        wall_ratio = (abs(a1["wall_len"] - a0["wall_len"])
                      / a0["wall_len"] if a0["wall_len"] else 1.0)
        size_ok = (abs(w1 - w0) <= 0.1 and abs(h1 - h0) <= 0.1
                   and a1["nlayers"] == a0["nlayers"]
                   and abs(a1["zmax"] - a0["zmax"]) <= 0.01
                   and wall_ratio <= 0.005)
        results["外墙尺寸不变"] = (
            f"PASS ({w0:.3f}x{h0:.3f}->{w1:.3f}x{h1:.3f}, "
            f"layers={a1['nlayers']}, wall_len_diff={wall_ratio:.4%})"
            if size_ok else
            f"FAIL ({w0:.3f}x{h0:.3f}->{w1:.3f}x{h1:.3f}, "
            f"layers={a0['nlayers']}->{a1['nlayers']}, "
            f"wall_len_diff={wall_ratio:.4%})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
