#!/usr/bin/env python3
# m8x_259_ironing_top_combo.py — 飞书基线 #259（工艺参数组合, P0）
# feishu: baseline#259
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加标准模型 > 立方体；
#       默认基准切片；设 ironing_type=top、ironing_flow=10%、
#       ironing_spacing=0.15、ironing_speed=60 后重新切片。
# 预期: 组合写入正确、切片成功；仅顶面生成熨烫路径、线距≈0.15mm；
#       熨烫 E 按 10% 流量生效、F≈3600，非目标表面不变。
#
# 实测口径（12-11）：
#   - 本预设默认 ironing_type=no ironing / flow=10% / spacing=0.15 /
#     speed=30，组合实际改动 type 与 speed；四项仍逐项写入，G-code 头部
#     回读为唯一判据；
#   - 2.5.0 UI：类型下拉的真实标签是 'All top surfaces'（enum=top）；
#     type=No ironing 时 flow/spacing/speed 行根本不渲染，必须先设类型；
#     数值行标签为 'Ironing line spacing'（OCR 常丢掉前缀 'Ironing'）；
#   - 顶面熨烫是 45° 斜线（240 条长斜线 + 边界 0.1~0.2mm 连接段），
#     线距必须按长线段主方向的法向间距量（实测 0.1499mm），混入连接段
#     会得到 0.106 的假值；
#   - E/mm=0.001222，spacing×layer_height×flow/耗材截面积=0.001247
#     （比值 0.980）；F=3600（500/500 段）；
#   - 非目标表面 = 顶层以下 135 层挤出段 (X,Y,E) 签名与基准逐层一致。
#
# 录像: artifacts/shots/m8x_259_ironing_top_combo/m8x_259_ironing_top_combo_run.mp4
import math
import re
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x259]"
KEYS = ("ironing_type", "ironing_flow", "ironing_spacing", "ironing_speed")


def _norm(t):
    """Tesseract reads the capital-I label 'Ironing' as 'lroning' under this
    font (measured 12-11 scan frames) — normalize before matching."""
    return t.replace("lroning", "ironing")


def _after_ironing(t):
    """Sentinel row: the Wall generator group starts right below Ironing
    Type, so a scan that reaches it has passed every Ironing row."""
    return "wall generator" in t


def parse_gcode(txt):
    """header echoes + {z: [positive-E segments]} for M83 G-code."""
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    layers = {}
    cur_z = 0.0
    cur_type = None
    f_now = None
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
            layers.setdefault(cur_z, [])
            continue
        if not s.startswith(("G1 ", "G0 ")):
            continue
        mf = re.search(r"\bF([0-9.]+)", s)
        if mf:
            f_now = float(mf.group(1))
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        me = re.search(r"\bE(-?[0-9.]+)", s)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if me is not None and nx is not None and ny is not None:
            e = float(me.group(1))
            if e > 0:
                seg = dict(x0=x, y0=y, x=nx, y=ny, e=e, f=f_now,
                           t=cur_type,
                           l=math.hypot(nx - x, ny - y)
                           if x is not None else 0.0)
                layers.setdefault(cur_z, []).append(seg)
        x, y = nx, ny
    return echo, layers


def split_ironing(layers):
    """(segments_with_z, mode, type_names). Prefer ;TYPE containing 'iron';
    fall back to F≈3600 extrusion moves on the topmost layer."""
    types = Counter(s["t"] for seg in layers.values() for s in seg)
    iron_types = {t for t in types if t and "iron" in t.lower()}
    if iron_types:
        out = [(z, s) for z, seg in layers.items() for s in seg
               if s["t"] in iron_types]
        return out, "type", sorted(iron_types)
    if not layers:
        return [], "none", []
    top_z = max(layers)
    out = [(z, s) for s in layers[top_z]
           if s["f"] is not None and abs(s["f"] - 3600) <= 1]
    return out, "F3600", []


def extrusion_signature(segments):
    return tuple((round(s["x"], 4), round(s["y"], 4), round(s["e"], 5))
                 for s in segments if s["l"] > 1e-9)


def line_spacing(iron_segs):
    """Median perpendicular pitch of the ironing HATCH lines.

    MEASURED 12-11: the top surface is ironed with 45° hatch lines plus
    ~0.1-0.2mm axis-aligned connectors at the boundary (serpentine turns).
    Mixing both gave a bogus 0.106 median; the hatch itself is 0.150.
    Keep the long segments, take their dominant direction, and cluster the
    midpoint offsets along that direction's normal."""
    segs = [s for _z, s in iron_segs if s["l"] > 0.5]
    if not segs:
        return None, 0
    long = [s for s in segs if s["l"] >= 1.0]
    use = long if len(long) >= 3 else segs
    angs = Counter(
        round(math.degrees(math.atan2(s["y"] - s["y0"],
                                      s["x"] - s["x0"])) % 180, 1)
        for s in use)
    ang = angs.most_common(1)[0][0]
    use = [s for s in use
           if abs((round(math.degrees(math.atan2(s["y"] - s["y0"],
                                                 s["x"] - s["x0"]))
                        % 180) - ang + 90) % 180 - 90) <= 1.0]
    a = math.radians(ang)
    nx, ny = -math.sin(a), math.cos(a)
    offs = sorted(nx * (s["x0"] + s["x"]) / 2
                  + ny * (s["y0"] + s["y"]) / 2 for s in use)
    clusters = []
    for v in offs:
        if clusters and abs(v - clusters[-1][-1]) <= 0.02:
            clusters[-1].append(v)
        else:
            clusters.append([v])
    centers = [sum(c) / len(c) for c in clusters]
    diffs = [b - a2 for a2, b in zip(centers, centers[1:]) if b - a2 > 0.02]
    if not diffs:
        return None, len(centers)
    return statistics.median(diffs), len(centers)


def header_val(txt, key):
    m = re.search(rf"; {key}\s*[:=]\s*([^\n]+)", txt)
    return m.group(1).strip() if m else None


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


def find_row(session, matcher, max_down=32, stop_matcher=None):
    """Reset the options viewport to the top, then step down one notch at a
    time until an OCR row satisfies `matcher` (lowercased row text).

    MEASURED 12-11: scroll_group_into_view('Ironing') misses the group — its
    4-notch jumps skip the group-title control, and the wheel stalls while
    focus sits on the tab strip. OCR row scanning + neutralize_focus works.
    `stop_matcher` bounds the hunt at the group that follows Ironing (Wall
    generator) — the old unbounded retries ran ~260 OCR passes and drove the
    guest into VMEM exhaustion (tesseract crash -> session logoff).
    Returns (rect, row_center_y, row_text) or (None, None, '')."""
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
        row_texts = []
        for key in sorted(rows):
            toks = sorted(rows[key], key=lambda t: t[1])
            txt = " ".join(t[0] for t in toks)
            row_texts.append(txt.lower())
            if matcher(txt.lower()):
                y_row = toks[0][2] + toks[0][4] // 2
                rect = (toks[0][1], toks[0][2],
                        toks[-1][1] + toks[-1][3],
                        toks[-1][2] + toks[-1][4])
                return rect, y_row, txt
        # Stop only when the TOPMOST recognized row is already the sentinel
        # group: a boundary viewport can clip the Ironing row while still
        # showing 'Wall generator' below it (measured 12-11, scan[12]).
        if stop_matcher and row_texts and stop_matcher(row_texts[0]):
            print(f"{LOG} scan[{i}] stop sentinel at top: "
                  f"{row_texts[0][:80]!r}")
            return None, None, ""
        join = " ".join(w for w, *_ in words)
        if join != last_join:
            print(f"{LOG} scan[{i}] {join[:110]!r}")
            last_join = join
        vp = pp.options_viewport(session)
        if not vp:
            break
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.35)
    return None, None, ""


def set_combo_at_row(session, y_row, target, rect=None, log=LOG):
    """Open the options combo on the OCR row `y_row` and click the popup row
    whose text contains the FULL label `target` (so 'Top surfaces' cannot be
    confused with 'Topmost surface'). Returns (found, clicked).

    MEASURED 12-11: `option_combo_at` finds nothing here — Orca paints the
    combo value and the control class/size does not match its ComboBox
    filter. Resolve the control under the value text with WindowFromPoint
    (m5h's find_option_combo mechanic) instead."""
    import ctypes
    import numpy as np
    from harness import export_util, mix_dialog_util as mdu, winutil
    from harness import process_panel as pp
    h = None
    cur = ""
    if rect is not None:
        f = pp.frect(session)
        sx = f[0] + max(rect[0] + 180, rect[2] - 30)
        sy = f[1] + y_row
        h = winutil.window_from_screen_point(sx, sy)
        print(f"{log} value point ({sx},{sy}) hwnd={h}")
        if h and h != session.hwnd:
            buf = ctypes.create_unicode_buffer(256)
            winutil.user32.GetWindowTextW(h, buf, 256)
            cur = buf.value
        else:
            h = None
    if h:
        r = winutil.window_rect(h)
    else:
        hit = pp.option_combo_at(session, y_row)
        print(f"{log} fallback option_combo_at: {hit}")
        if not hit:
            return False, False
        r, h, cur = hit
    print(f"{log} combo hwnd=0x{h:x} rect={r} text={cur!r}")
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    winutil.msg_click_screen(cx, cy, session.hwnd)
    popup = None
    for _ in range(20):
        popup = export_util.wait_popup(session.pid, timeout_s=0.5)
        if popup:
            break
    print(f"{log} popup: {popup}")
    if not popup:
        return True, False
    pr, ph = popup[2], popup[3]
    time.sleep(0.8)
    words = []
    for _attempt in range(3):
        w, hgt, bgra = winutil.capture_window(ph)
        img = np.frombuffer(bgra, np.uint8).reshape(hgt, w, 4)[:, :, :3]
        words = mdu.ocr_words_img(img, scale=3)
        if words:
            break
        time.sleep(0.6)
    print(f"{log} popup rows: "
          f"{' | '.join(t for t, *_ in words)[:160]!r}")
    # psm3 line segmentation on this small menu is unreliable: it put
    # 'all surfaces' and 'top' in different buckets while they are one
    # visual row (measured 12-13). Match the target as a run of CONSECUTIVE
    # OCR words in reading order and require the run to be visually flat.
    texts = [t.lower() for t, *_ in words]
    tw = target.lower().split()
    n = len(tw)
    for i in range(len(texts) - n + 1):
        if texts[i:i + n] != tw:
            continue
        toks = words[i:i + n]
        # vertical CENTERS, not tops/baselines: ascenders ('t') and
        # descenders ('p') shift both while the center stays put.
        cys = [t[2] + t[4] / 2.0 for t in toks]
        if max(cys) - min(cys) > 14:
            continue
        x0 = min(t[1] for t in toks)
        x1 = max(t[1] + t[3] for t in toks)
        cy = int(sum(cys) / len(cys))
        winutil.msg_click_screen(pr[0] + (x0 + x1) // 2, pr[1] + cy)
        print(f"{log} popup click {target!r} at "
              f"({(x0 + x1) // 2},{cy})")
        time.sleep(1.5)
        return True, True
    print(f"{log} popup target {target!r} not found")
    return True, False


def set_row_float(session, matcher, value, stop_matcher=None):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    for _attempt in range(2):
        rect, y_row, txt = find_row(session, matcher,
                                    stop_matcher=stop_matcher)
        print(f"{LOG} row match {txt!r} rect={rect} y={y_row}")
        if not y_row:
            continue
        hit = pp.option_edit_at(session, y_row)
        if not hit:
            continue
        r, h = hit
        old = mdu.edit_value(h)
        new = pp.real_edit_set(session, r, h, value)
        pp.neutralize_focus(session)
        return bool(new and new.startswith(value)), old, new
    return False, None, None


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
    g0 = Path(args.datadir).parent / "m8x_259_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_259_g1.gcode"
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
        ok0, _b0 = export_and_check(session, g0)
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        echo0, lay0 = parse_gcode(txt0)
        iron0, mode0, iron_types0 = split_ironing(lay0)
        print(f"{LOG} baseline echo={echo0} layers={len(lay0)} "
              f"ironing={len(iron0)} detect={mode0} types={iron_types0}")
        results["基准切片+导出"] = (
            f"PASS (echo={len(echo0)} keys, layers={len(lay0)}, "
            f"ironing={len(iron0)})"
            if sliced0 and ok0 and echo0 and lay0 else "FAIL")
        if not (sliced0 and ok0 and echo0 and lay0):
            return m7.m7_verdict(results)
        results["基准无熨烫路径"] = (
            f"PASS (type={echo0.get('ironing_type')!r}, "
            f"segments={len(iron0)})"
            if echo0.get("ironing_type", "").lower() == "no ironing"
            and not iron0 else f"FAIL (echo={echo0}, n={len(iron0)})")

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        pp.ensure_advanced(session, want=True)
        tab = pp.click_tab(session, "Quality", "height")
        results["Quality 参数页"] = "PASS" if tab else "FAIL"
        if not tab:
            return m7.m7_verdict(results)

        # Ironing Type FIRST: with 'No ironing' the detail rows (flow /
        # spacing / speed) are not rendered at all — measured 12-11, the OCR
        # scans went straight from 'Convert holes to polyholes' to
        # 'Ironing type'. The commit also rebuilds the page, so the wheel
        # must stay idle until the long settle + tab round-trip (PITFALLS
        # 17.9 / m5h).
        rect_t, y_t, txt_t = find_row(
            session, lambda t: "ironing type" in _norm(t))
        print(f"{LOG} ironing type row: {txt_t!r} rect={rect_t} y={y_t}")
        _opened, ui_click = (set_combo_at_row(session, y_t, "All top surfaces",
                                              rect=rect_t)
                             if y_t else (False, False))
        print(f"{LOG} ironing type -> All top surfaces: opened={_opened} "
              f"clicked={ui_click} alive={session.alive()}")
        pp.neutralize_focus(session)
        results["ironing_type=top（All top surfaces）写入"] = (
            f"PASS (opened={_opened}, clicked={ui_click})"
            if rect_t and _opened and ui_click
            else f"FAIL (row={txt_t!r}, opened={_opened}, "
                 f"clicked={ui_click})")
        time.sleep(12.0)
        if not results["ironing_type=top（All top surfaces）写入"].startswith("PASS"):
            return m7.m7_verdict(results)
        pp.click_tab(session, "Strength", "loops")
        pp.click_tab(session, "Quality", "height")
        time.sleep(2.0)

        ok_flow, old_flow, new_flow = set_row_float(
            session, lambda t: "ironing flow" in _norm(t), "10",
            stop_matcher=_after_ironing)
        print(f"{LOG} ironing flow: {old_flow!r} -> {new_flow!r} "
              f"ok={ok_flow}")
        time.sleep(2.0)
        ok_sp, old_sp, new_sp = set_row_float(
            session, lambda t: "line spacing" in _norm(t), "0.15",
            stop_matcher=_after_ironing)
        print(f"{LOG} ironing spacing: {old_sp!r} -> {new_sp!r} "
              f"ok={ok_sp}")
        time.sleep(2.0)
        ok_speed, old_speed, new_speed = set_row_float(
            session, lambda t: "ironing speed" in _norm(t), "60",
            stop_matcher=_after_ironing)
        print(f"{LOG} ironing speed: {old_speed!r} -> {new_speed!r} "
              f"ok={ok_speed}")
        time.sleep(5.0)
        results["3 项熨烫数值写入"] = (
            f"PASS (flow={new_flow}, spacing={new_sp}, speed={new_speed})"
            if ok_flow and ok_sp and ok_speed
            else f"FAIL (flow={ok_flow}/{new_flow}, spacing={ok_sp}/{new_sp}, "
                 f"speed={ok_speed}/{new_speed})")
        if not results["3 项熨烫数值写入"].startswith("PASS"):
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
        ok1, _b1 = export_and_check(session, g1)
        txt1 = g1.read_text(errors="replace") if ok1 else ""
        echo1, lay1 = parse_gcode(txt1)
        iron1, mode1, iron_types1 = split_ironing(lay1)
        print(f"{LOG} combo echo={echo1} layers={len(lay1)} "
              f"ironing={len(iron1)} detect={mode1} types={iron_types1}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(echo1)} keys, layers={len(lay1)}, "
            f"ironing={len(iron1)})"
            if sliced1 and ok1 and echo1 and lay1 else "FAIL")
        if not (sliced1 and ok1 and echo1 and lay1):
            return m7.m7_verdict(results)

        want = {"ironing_type": "top", "ironing_flow": "10%",
                "ironing_spacing": "0.15", "ironing_speed": "60"}
        echo_ok = all(echo1.get(k, "").lower() == v for k, v in want.items())
        results["G-code 回读 4 项熨烫参数"] = (
            f"PASS (echo={echo1})" if echo_ok else f"FAIL (echo={echo1})")

        top_z = max(lay1) if lay1 else None
        iron_z = sorted({round(z, 3) for z, _s in iron1})
        results["仅顶层生成熨烫路径"] = (
            f"PASS (segments={len(iron1)}, z={iron_z}, top_z={top_z})"
            if iron1 and iron_z == [round(top_z, 3)]
            else f"FAIL (segments={len(iron1)}, z={iron_z}, top_z={top_z})")

        spacing_mm, n_lines = line_spacing(iron1)
        results["熨烫线距≈0.15mm"] = (
            f"PASS (median={spacing_mm:.4f}mm, lines={n_lines})"
            if spacing_mm is not None and abs(spacing_mm - 0.15) <= 0.01
            else f"FAIL (median={spacing_mm}, lines={n_lines})")

        tot_e = sum(s["e"] for _z, s in iron1)
        tot_l = sum(s["l"] for _z, s in iron1)
        e_per_mm = tot_e / tot_l if tot_l else None
        try:
            # filament_diameter is a multi-filament list: '1.75,1.75,...'
            fil_s = header_val(txt1, "filament_diameter") or "1.75"
            fil = float(re.match(r"[0-9.]+", fil_s).group(0))
            lh = float(header_val(txt1, "layer_height") or 0)
            sp = float(echo1.get("ironing_spacing", "0").rstrip("mm"))
            flow = float(echo1.get("ironing_flow", "0").rstrip("%")) / 100.0
            expect = (sp * lh * flow
                      / (math.pi * (fil / 2.0) ** 2)) if lh and sp else None
        except (ValueError, AttributeError):
            expect = None
        print(f"{LOG} ironing E/mm={e_per_mm} expected={expect} "
              f"(E={tot_e:.4f}, len={tot_l:.2f})")
        e_ok = (e_per_mm is not None and expect
                and abs(e_per_mm - expect) <= 0.10 * expect)
        results["熨烫 E 按 10% 流量生效"] = (
            f"PASS (E/mm={e_per_mm:.6f}, theory={expect:.6f})"
            if e_ok else f"FAIL (E/mm={e_per_mm}, theory={expect})")

        f_counts = Counter(round(s["f"]) for _z, s in iron1
                           if s["f"] is not None)
        f_mode, f_n = f_counts.most_common(1)[0] if f_counts else (None, 0)
        f_tot = sum(f_counts.values())
        results["熨烫 F≈3600"] = (
            f"PASS (mode={f_mode} x{f_n}/{f_tot})"
            if f_mode is not None and abs(f_mode - 3600) <= 1
            and f_n >= 0.8 * f_tot
            else f"FAIL (F={f_counts.most_common(4)})")

        common = sorted(set(lay0) & set(lay1))
        top_common = max(common) if common else None
        lower = [z for z in common
                 if top_common is not None and z < top_common - 1e-6]
        bad = [z for z in lower
               if extrusion_signature(lay0[z]) != extrusion_signature(lay1[z])]
        z_sets_ok = (set(round(z, 6) for z in lay0)
                     == set(round(z, 6) for z in lay1))
        print(f"{LOG} layers baseline={len(lay0)} combo={len(lay1)} "
              f"z_sets_ok={z_sets_ok} lower={len(lower)} "
              f"mismatch={bad[:5]}")
        results["非目标表面不变（顶层以下逐层一致）"] = (
            f"PASS (layers={len(lower)}, z_sets_ok={z_sets_ok})"
            if z_sets_ok and lower and not bad
            else f"FAIL (z_sets_ok={z_sets_ok}, layers={len(lower)}, "
                 f"mismatch={bad[:5]})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
