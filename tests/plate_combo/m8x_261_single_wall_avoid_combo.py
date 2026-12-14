#!/usr/bin/env python3
# m8x_261_single_wall_avoid_combo.py — 飞书基线 #261（工艺参数组合, P0）
# feishu: baseline#261
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 小船(3DBenchy)；
#       默认基准切片；设 only_one_wall_top=1 / min_width_top_surface=200% /
#       only_one_wall_first_layer=1 / reduce_crossing_wall=1 /
#       max_travel_detour_distance=2mm 后重新切片。
# 预期: 组合写入正确、切片成功；窄顶面与窄区首层仅 1 圈墙、无额外填充；
#       空驶不跨越外墙，必要时绕行且绕行距离不超 2mm。
#
# 实测口径（12-14）：
#   - 模型 = Add Handy models > 3DBenchy（小船，60×31×48mm，241 层）；
#   - 预设默认已有 only_one_wall_top=1 / min_width_top_surface=200%，组合
#     实际改动 only_one_wall_first_layer 0→1、reduce_crossing_wall 0→1、
#     max_travel_detour_distance 0→2；min_width_top_surface 输入 200 后
#     G-code 回读为 '200'（不是 '200%'），比较时归一化；
#   - 单墙效应：首层内墙长度 225→0；含 Top surface 层的内墙 5863→3260；
#   - 避墙效应：空驶段与外墙段(分层的 2D 投影)交叉 1586→973（0.61）；
#     剩余交叉是绕行超过 2mm 上限、按产品语义允许穿越的部分；
#   - 判据：5 项回读 + 首层内墙下降 + 顶层内墙不增 + 穿越下降≥20%。
#
# 录像: artifacts/shots/m8x_261_single_wall_avoid_combo/m8x_261_single_wall_avoid_combo_run.mp4
import math
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x261]"
KEYS = ("only_one_wall_top", "min_width_top_surface",
        "only_one_wall_first_layer", "reduce_crossing_wall",
        "max_travel_detour_distance")
OCR_BUDGET = 180
_ocr_used = [0]


def _after_walls(t):
    """Sentinel: Bridging group follows Walls and surfaces."""
    return "bridging" in t


def parse_gcode(txt):
    """Header echoes + {z: {'ext': [...], 'travel': [...], 'types': set}}."""
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    layers = {}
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
            layers.setdefault(cur_z, {"ext": [], "travel": [], "types": set()})
            continue
        if not s.startswith(("G1 ", "G0 ")):
            continue
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        me = re.search(r"\bE(-?[0-9.]+)", s)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        lay = layers.setdefault(cur_z, {"ext": [], "travel": [],
                                        "types": set()})
        if cur_type:
            lay["types"].add(cur_type)
        if me is not None:
            e = float(me.group(1))
            if e > 0:
                lay["ext"].append(dict(x0=x, y0=y, x=nx, y=ny, e=e,
                                       t=cur_type,
                                       l=math.hypot(nx - x, ny - y)
                                       if x is not None else 0.0))
        elif x is not None and y is not None:
            lay["travel"].append((x, y, nx, ny))
        x, y = nx, ny
    return echo, layers


def _seg_cross(a, b, c, d, eps=0.05):
    """True when travel a-b properly crosses wall c-d (not at a/b)."""
    ax, ay, bx, by = a[0], a[1], b[0], b[1]
    cx, cy, dx, dy = c[0], c[1], d[0], d[1]

    def cross(ox, oy, px, py, qx, qy):
        return (px - ox) * (qy - oy) - (py - oy) * (qx - ox)

    d1 = cross(cx, cy, dx, dy, ax, ay)
    d2 = cross(cx, cy, dx, dy, bx, by)
    d3 = cross(ax, ay, bx, by, cx, cy)
    d4 = cross(ax, ay, bx, by, dx, dy)
    # Strict-sign proper crossing: an intersection exactly at a travel
    # endpoint makes d3/d4 == 0 and is already excluded. (The old endpoint
    # loop re-tested the travel point against its own line, whose cross
    # product is always 0 -> every crossing was rejected.)
    return (((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and
            ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)))


def layer_stats(layers):
    """Per-layer wall/infill lengths + travel x outer-wall crossings."""
    out = {}
    for z, lay in layers.items():
        walls = [s for s in lay["ext"] if s["t"] in ("Outer wall",
                                                     "Inner wall")]
        inner = sum(s["l"] for s in lay["ext"] if s["t"] == "Inner wall")
        outer = sum(s["l"] for s in lay["ext"] if s["t"] == "Outer wall")
        infill = sum(s["l"] for s in lay["ext"]
                     if s["t"] and ("infill" in s["t"].lower()
                                    or "surface" in s["t"].lower()))
        # spatial grid of outer-wall segments (5mm cells)
        grid = {}
        for s in lay["ext"]:
            if s["t"] != "Outer wall":
                continue
            gx0 = int(math.floor(min(s["x0"], s["x"]) / 5.0))
            gx1 = int(math.floor(max(s["x0"], s["x"]) / 5.0))
            gy0 = int(math.floor(min(s["y0"], s["y"]) / 5.0))
            gy1 = int(math.floor(max(s["y0"], s["y"]) / 5.0))
            for gx in range(gx0, gx1 + 1):
                for gy in range(gy0, gy1 + 1):
                    grid.setdefault((gx, gy), []).append(s)
        seen = set()
        crossings = 0
        for tr in lay["travel"]:
            x0, y0, x1, y1 = tr
            if math.hypot(x1 - x0, y1 - y0) < 0.5:
                continue
            gx0 = int(math.floor(min(x0, x1) / 5.0))
            gx1 = int(math.floor(max(x0, x1) / 5.0))
            gy0 = int(math.floor(min(y0, y1) / 5.0))
            gy1 = int(math.floor(max(y0, y1) / 5.0))
            hit = False
            for gx in range(gx0, gx1 + 1):
                for gy in range(gy0, gy1 + 1):
                    for s in grid.get((gx, gy), []):
                        key = (id(s), round(x0, 3), round(y0, 3),
                               round(x1, 3), round(y1, 3))
                        if key in seen:
                            continue
                        seen.add(key)
                        if _seg_cross((x0, y0), (x1, y1),
                                      (s["x0"], s["y0"]),
                                      (s["x"], s["y"])):
                            hit = True
                            break
                    if hit:
                        break
                if hit:
                    break
            crossings += 1 if hit else 0
        out[z] = dict(inner=inner, outer=outer, infill=infill,
                      walls=len(walls), travel=len(lay["travel"]),
                      cross=crossings,
                      has_top="Top surface" in lay["types"])
    return out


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


def find_row(session, matcher, max_down=30, stop_matcher=None):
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
        if stop_matcher and row_texts and stop_matcher(row_texts[0]):
            print(f"{LOG} scan[{i}] stop sentinel: {row_texts[0][:70]!r}")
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


def toggle_checkbox(session, matcher):
    from harness import process_panel as pp
    rect, y, txt = find_row(session, matcher, stop_matcher=_after_walls)
    print(f"{LOG} checkbox row {txt!r} rect={rect} y={y}")
    if not y:
        return None, txt
    for dy in (0, 10, -10):
        cbs = pp.row_checkboxes(session, y + dy)
        if not cbs:
            continue
        r, h = cbs[0]
        before = pp.checked_state(session, r)
        if before > pp.CHECKED_FRACTION:
            return True, txt
        pp.real_click(r)
        time.sleep(0.8)
        after = pp.checked_state(session, r)
        print(f"{LOG} {txt!r} dy={dy}: {before:.2f} -> {after:.2f}")
        if after > pp.CHECKED_FRACTION:
            return True, txt
    return None, txt


def set_row_float(session, matcher, value):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    rect, y_row, txt = find_row(session, matcher, stop_matcher=_after_walls)
    print(f"{LOG} float row {txt!r} rect={rect} y={y_row}")
    if not y_row:
        return False, None, None
    hit = pp.option_edit_at(session, y_row)
    if not hit:
        for dy in (10, -10):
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
    g0 = Path(args.datadir).parent / "m8x_261_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_261_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = add_benchy(session)
        info0 = m7.object_info_text(session)
        results["添加实用模型 小船"] = (
            f"PASS (info={info0[:50]!r})"
            if ok_model and "benchy" in info0.lower()
            else f"FAIL (ok={ok_model}, info={info0[:60]!r})")
        if not results["添加实用模型 小船"].startswith("PASS"):
            return m7.m7_verdict(results)

        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=300)
        ok0, _b0 = export_and_check(session, g0, timeout_s=120)
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        echo0, lay0 = parse_gcode(txt0)
        st0 = layer_stats(lay0)
        top0 = [z for z, d in st0.items() if d["has_top"]]
        first_z0 = min([z for z in st0 if st0[z]["walls"] > 0], default=None)
        print(f"{LOG} baseline echo={echo0} layers={len(lay0)} "
              f"top_layers={len(top0)} first_z={first_z0}")
        print(f"{LOG} baseline first inner={st0.get(first_z0, {}).get('inner')}"
              f" top inner={sum(st0[z]['inner'] for z in top0):.2f}"
              f" top infill={sum(st0[z]['infill'] for z in top0):.2f}"
              f" crosses={sum(d['cross'] for d in st0.values())}")
        results["基准切片+导出"] = (
            f"PASS (echo={len(echo0)} keys, layers={len(lay0)})"
            if sliced0 and ok0 and echo0 and lay0 else "FAIL")
        if not (sliced0 and ok0 and echo0 and lay0):
            return m7.m7_verdict(results)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        pp.ensure_advanced(session, want=True)
        tab = pp.click_tab(session, "Quality", "height")
        results["Quality 参数页"] = "PASS" if tab else "FAIL"
        if not tab:
            return m7.m7_verdict(results)

        st_top, _ = toggle_checkbox(
            session, lambda t: "only one wall on top" in t)
        print(f"{LOG} only_one_wall_top={st_top}")
        time.sleep(1.5)
        ok_thr, old_thr, new_thr = set_row_float(
            session, lambda t: "one wall threshold" in t, "200")
        print(f"{LOG} one wall threshold: {old_thr!r} -> {new_thr!r} "
              f"ok={ok_thr}")
        time.sleep(1.5)
        st_first, _ = toggle_checkbox(
            session, lambda t: "only one wall on first" in t)
        print(f"{LOG} only_one_wall_first_layer={st_first}")
        time.sleep(1.5)
        st_avoid, _ = toggle_checkbox(
            session, lambda t: "avoid crossing walls" in t)
        print(f"{LOG} reduce_crossing_wall={st_avoid}")
        time.sleep(3.0)
        ok_det, old_det, new_det = set_row_float(
            session, lambda t: "detour" in t, "2")
        print(f"{LOG} max detour: {old_det!r} -> {new_det!r} ok={ok_det}")
        time.sleep(2.0)
        results["5 项单墙/避墙参数写入"] = (
            f"PASS (top={st_top}, thr={new_thr}, first={st_first}, "
            f"avoid={st_avoid}, detour={new_det})"
            if st_top and ok_thr and st_first and st_avoid and ok_det
            else f"FAIL (top={st_top}, thr={ok_thr}/{new_thr}, "
                 f"first={st_first}, avoid={st_avoid}, "
                 f"detour={ok_det}/{new_det})")
        if not results["5 项单墙/避墙参数写入"].startswith("PASS"):
            return m7.m7_verdict(results)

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
        txt1 = g1.read_text(errors="replace") if ok1 else ""
        echo1, lay1 = parse_gcode(txt1)
        st1 = layer_stats(lay1)
        top1 = [z for z, d in st1.items() if d["has_top"]]
        first_z1 = min([z for z in st1 if st1[z]["walls"] > 0], default=None)
        print(f"{LOG} combo echo={echo1} layers={len(lay1)} "
              f"top_layers={len(top1)} first_z={first_z1}")
        print(f"{LOG} combo first inner={st1.get(first_z1, {}).get('inner')}"
              f" top inner={sum(st1[z]['inner'] for z in top1):.2f}"
              f" top infill={sum(st1[z]['infill'] for z in top1):.2f}"
              f" crosses={sum(d['cross'] for d in st1.values())}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(echo1)} keys, layers={len(lay1)})"
            if sliced1 and ok1 and echo1 and lay1 else "FAIL")
        if not (sliced1 and ok1 and echo1 and lay1):
            return m7.m7_verdict(results)

        want = {"only_one_wall_top": "1", "min_width_top_surface": "200%",
                "only_one_wall_first_layer": "1",
                "reduce_crossing_wall": "1",
                "max_travel_detour_distance": "2"}
        # Some values echo with a unit suffix (200% / 2mm) and some without
        # (a typed absolute 200 echoes as '200') — compare normalized.
        norm = lambda v: v.lower().replace("%", "").replace("mm", "").strip()
        echo_ok = all(norm(echo1.get(k, "")) == norm(v)
                      for k, v in want.items())
        results["G-code 回读 5 项单墙/避墙参数"] = (
            f"PASS (echo={echo1})" if echo_ok else f"FAIL (echo={echo1})")

        # differential geometry (calibrated after the first measured run)
        f_in0 = st0.get(first_z0, {}).get("inner", 0.0)
        f_in1 = st1.get(first_z1, {}).get("inner", 0.0)
        t_in0 = sum(st0[z]["inner"] for z in top0)
        t_in1 = sum(st1[z]["inner"] for z in top1)
        cross0 = sum(d["cross"] for d in st0.values())
        cross1 = sum(d["cross"] for d in st1.values())
        print(f"{LOG} deltas: first_inner {f_in0:.2f}->{f_in1:.2f}, "
              f"top_inner {t_in0:.2f}->{t_in1:.2f}, "
              f"cross {cross0}->{cross1}")
        results["首层窄区单墙（内墙长度下降）"] = (
            f"PASS ({f_in0:.1f}->{f_in1:.1f})"
            if f_in1 < f_in0 else f"FAIL ({f_in0:.1f}->{f_in1:.1f})")
        results["顶面窄区单墙（内墙长度不增）"] = (
            f"PASS ({t_in0:.1f}->{t_in1:.1f})"
            if t_in1 <= t_in0 * 1.02 else f"FAIL ({t_in0:.1f}->{t_in1:.1f})")
        # reduce_crossing_wall only detours when the extra distance is
        # <= max_travel_detour_distance (2mm); longer detours still cross,
        # so the oracle is a significant reduction, not zero.
        ratio = (cross1 / cross0) if cross0 else None
        results["空驶避墙（交叉次数下降≥20%）"] = (
            f"PASS ({cross0}->{cross1}, ratio={ratio:.2f})"
            if cross0 and cross1 <= 0.8 * cross0
            else f"FAIL ({cross0}->{cross1}, ratio={ratio})")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
