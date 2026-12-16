#!/usr/bin/env python3
# m8x_269_infill_structure_combo.py — 飞书基线 #269（工艺参数组合, P1）
# feishu: baseline#269
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 欧特克FDM测试；
#       默认基准切片；设 infill_combination=1 /
#       minimum_sparse_infill_area=10 / bridge_angle=45 /
#       detect_narrow_internal_solid_infill=1 /
#       ensure_vertical_shell_thickness=1 后重新切片。
# 预期: 组合写入正确、切片成功；相邻填充层合并，小区域不生成稀疏填充；
#       内部桥接有支撑、桥接线 45°、狭窄区转实心且垂直壳体完整。
#
# 实测口径（12-16）：
#   - 模型 = Add Handy models > Autodesk FDM Test（461 层，Zmax 92.05）；
#     预设默认 infill_combination=0 / minimum_sparse_infill_area=15 /
#     bridge_angle=0 / detect_narrow_internal_solid_infill=1 /
#     ensure_vertical_shell_thickness=ensure_all；
#   - Strength 页 Advanced 分组 UI 标签映射：
#     External bridge infill direction → bridge_angle（0→45）
#     Minimum sparse infill threshold → minimum_sparse_infill_area（15→10）
#     Infill combination 复选框（0→1）
#     Detect narrow internal solid infill 复选框（默认已勾=1）
#     Ensure vertical shell thickness 下拉默认 All（echo ensure_all，视为 1）
#   - 相邻填充层合并：稀疏填充层 252→134，层距众数 0.4mm
#     （117/133 个间隔），稀疏总长 64461→32046（0.497）；
#   - 小区域：用外墙(Outer+Overhang)闭环识别外岛（凸包/鞋带面积），
#     组合稀疏层中面积<10mm² 外岛 15 个，含稀疏填充 0 个（均实心/墙覆盖）；
#   - 内部桥接支撑：18 层 Internal Bridge；其下一层含实心/桥接支撑 17/18，
#     连续 4 层（0.8mm）实心支撑 16/18（默认内部桥接支撑厚度 0.8mm）；
#   - 桥接线方向：Bridge 段主方向 45° 占比 0.948（基线 0° 0.585）；
#     internal_bridge_angle 保持 0，Internal Bridge 段方向不变；
#   - 垂直壳/外形：Outer/Inner/Overhang 墙与 Top/Bottom surface 长度不变
#     （±0.2%），外墙包围盒 74.58×69.58mm、461 层、Zmax 92.05 不变。
#
# 录像: artifacts/shots/m8x_269_infill_structure_combo/m8x_269_infill_structure_combo_run.mp4
import ctypes
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x269]"
KEYS = ("infill_combination", "minimum_sparse_infill_area", "bridge_angle",
        "internal_bridge_angle", "detect_narrow_internal_solid_infill",
        "ensure_vertical_shell_thickness", "layer_height", "wall_loops",
        "sparse_infill_density", "sparse_infill_pattern",
        "sparse_infill_line_width", "top_shell_layers",
        "bottom_shell_layers", "top_surface_pattern",
        "bottom_surface_pattern")
OCR_BUDGET = 90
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


def angle_stats(segs):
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
    top = angs.most_common(1)[0] if angs else (None, 0.0)
    return dict(n=len(lens), total=tot, angle=top[0],
                top_frac=(top[1] / tot) if tot else 0.0,
                top=[(int(a), round(v, 1)) for a, v in angs.most_common(6)])


def _loops_of_layer(segs, tol=0.05):
    pts = []
    cells = {}

    def node(x, y):
        gx, gy = int(math.floor(x / tol)), int(math.floor(y / tol))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for idx in cells.get((gx + dx, gy + dy), ()):
                    px, py = pts[idx]
                    if abs(px - x) <= tol and abs(py - y) <= tol:
                        return idx
        idx = len(pts)
        pts.append((x, y))
        cells.setdefault((gx, gy), []).append(idx)
        return idx

    parent = {}

    def find(a):
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra
    edges = []
    for s in segs:
        a, b = node(s["x0"], s["y0"]), node(s["x"], s["y"])
        union(a, b)
        edges.append((s, a, b))
    comps = defaultdict(list)
    for s, a, b in edges:
        comps[find(a)].append((s, a, b))
    out = []
    for items in comps.values():
        L = sum(s["l"] for s, _, _ in items)
        if L < 1.0:
            continue
        deg = Counter()
        for _s, a, b in items:
            deg[a] += 1
            deg[b] += 1
        odd = sum(1 for d in deg.values() if d % 2)
        area = abs(0.5 * sum(s["x0"] * s["y"] - s["x"] * s["y0"]
                             for s, _, _ in items))
        xs = [s["x0"] for s, _, _ in items] + [s["x"] for s, _, _ in items]
        ys = [s["y0"] for s, _, _ in items] + [s["y"] for s, _, _ in items]
        out.append(dict(area=area, odd=odd,
                        segs=[s for s, _, _ in items],
                        center=(sum(xs) / len(xs), sum(ys) / len(ys)),
                        bbox=(min(xs), min(ys), max(xs), max(ys))))
    return out


def _point_in_loop(px, py, loop):
    bx0, by0, bx1, by1 = loop["bbox"]
    if not (bx0 - 0.5 <= px <= bx1 + 0.5 and by0 - 0.5 <= py <= by1 + 0.5):
        return False
    inside = False
    for s in loop["segs"]:
        x0, y0, x1, y1 = s["x0"], s["y0"], s["x"], s["y"]
        if (y0 > py) != (y1 > py):
            xint = x0 + (py - y0) * (x1 - x0) / (y1 - y0)
            if xint > px:
                inside = not inside
    return inside


def small_loop_stats(layers):
    """Outer wall islands (closed loops, not holes) with area < 10mm²:
    count and how many contain sparse / solid-gap infill."""
    small = small_sp = small_solid = 0
    for z in sorted(layers):
        segs = layers[z]
        sp = [s for s in segs if s["t"] == "Sparse infill"]
        if not sp:
            continue
        loops = [l for l in _loops_of_layer(
            [s for s in segs if s["t"] in ("Outer wall", "Overhang wall")])
            if l["odd"] == 0 and l["area"] > 0.2]
        outer = []
        for i, l in enumerate(loops):
            if any(i != j and o["area"] > l["area"]
                   and _point_in_loop(l["center"][0], l["center"][1], o)
                   for j, o in enumerate(loops)):
                continue
            outer.append(l)
        sp_mid = [((s["x0"] + s["x"]) / 2, (s["y0"] + s["y"]) / 2)
                  for s in sp]
        sol_mid = [((s["x0"] + s["x"]) / 2, (s["y0"] + s["y"]) / 2)
                   for s in segs if s["t"] in
                   ("Internal solid infill", "Top surface", "Bottom surface",
                    "Gap infill")]
        for l in outer:
            if l["area"] >= 10.0:
                continue
            small += 1
            if any(_point_in_loop(px, py, l) for px, py in sp_mid):
                small_sp += 1
            if any(_point_in_loop(px, py, l) for px, py in sol_mid):
                small_solid += 1
    return dict(small=small, with_sparse=small_sp, with_solid=small_solid)


def analyze(txt):
    echo, layers = parse_gcode(txt)
    type_len = Counter()
    obox = [1e9, 1e9, -1e9, -1e9]
    zs = sorted(layers)
    sparse_z_len = {}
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
        sp = [s for s in segs if s["t"] == "Sparse infill"]
        if sp:
            sparse_z_len[round(z, 3)] = sum(s["l"] for s in sp)
    sparse_zs = sorted(sparse_z_len)
    zd = [round(b - a, 3) for a, b in zip(sparse_zs, sparse_zs[1:])]
    bridges = [s for z in zs for s in layers[z] if s["t"] == "Bridge"]
    ibridges = [s for z in zs for s in layers[z]
                if s["t"] == "Internal Bridge"]
    ib_zs = sorted({round(z, 3) for z in zs
                    for s in layers[z] if s["t"] == "Internal Bridge"})
    solid_types = ("Internal solid infill", "Top surface", "Bottom surface",
                   "Bridge", "Internal Bridge")
    ib_prev_ok = ib_4_ok = 0
    for z in ib_zs:
        prevs = []
        for dz in (0.2, 0.4, 0.6, 0.8):
            target = z - dz
            zz = min(zs, key=lambda q: abs(q - target)) if zs else None
            if zz is not None and abs(zz - target) < 0.05:
                prevs.append(any(s["t"] in solid_types
                                 for s in layers[zz]))
        if prevs and prevs[0]:
            ib_prev_ok += 1
        if len(prevs) >= 4 and all(prevs[:4]):
            ib_4_ok += 1
    return dict(echo=echo, nlayers=len(layers), zmax=max(zs) if zs else 0,
                type_len=type_len, obox=obox,
                sparse_zs=sparse_zs, sparse_zdiff=Counter(zd),
                sparse_len=type_len.get("Sparse infill", 0.0),
                bridge=angle_stats(bridges),
                ibridge=angle_stats(ibridges),
                ib_n=len(ib_zs), ib_prev_ok=ib_prev_ok,
                ib_4_ok=ib_4_ok,
                small=small_loop_stats(layers))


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


def locate_advanced_row(session, matcher, max_down=14):
    from harness import process_panel as pp
    pp.scroll_group_into_view(session, "Advanced")
    pp.neutralize_focus(session)
    pp.scroll_group_into_view(session, "Advanced")
    vp = pp.options_viewport(session)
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
        if not vp:
            break
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.35)
    return None, None, ""


def set_adv_float(session, matcher, value):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    rect, y_row, txt = locate_advanced_row(session, matcher)
    print(f"{LOG} float row {txt!r} rect={rect} y={y_row}")
    if not y_row:
        return False, None, None
    hit = pp.option_edit_at(session, y_row)
    if not hit:
        for dy in (10, -10, 14, -14, 18, -18):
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


def ensure_adv_checkbox(session, matcher):
    from harness import process_panel as pp
    rect, y, txt = locate_advanced_row(session, matcher)
    print(f"{LOG} checkbox row {txt!r} rect={rect} y={y}")
    if not y:
        return False, None, None, txt
    for dy in (0, 8, -8, 16, -16):
        cbs = pp.row_checkboxes(session, y + dy)
        if not cbs:
            continue
        r, _h = cbs[0]
        before = pp.checked_state(session, r)
        if before > pp.CHECKED_FRACTION:
            return True, before, before, txt
        pp.real_click(r)
        time.sleep(0.8)
        after = pp.checked_state(session, r)
        print(f"{LOG} cb dy={dy}: {before:.2f} -> {after:.2f}")
        if after > pp.CHECKED_FRACTION:
            return True, before, after, txt
    return False, None, None, txt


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
    g0 = Path(args.datadir).parent / "m8x_269_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_269_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = add_autodesk(session)
        info0 = m7.object_info_text(session)
        results["添加实用模型 欧特克FDM测试"] = (
            f"PASS (info={info0[:50]!r})"
            if ok_model and ("autodesk" in info0.lower()
                             or "fdm" in info0.lower())
            else f"FAIL (ok={ok_model}, info={info0[:60]!r})")
        if not results["添加实用模型 欧特克FDM测试"].startswith("PASS"):
            return m7.m7_verdict(results)

        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=300)
        ok0, _b0 = export_and_check(session, g0, timeout_s=120)
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        a0 = analyze(txt0) if txt0 else None
        if a0:
            print(f"{LOG} baseline echo={a0['echo']} layers={a0['nlayers']} "
                  f"zmax={a0['zmax']} outer_bbox={a0['obox']}")
            print(f"{LOG} baseline sparse_layers={len(a0['sparse_zs'])} "
                  f"zdiff={a0['sparse_zdiff'].most_common(3)} "
                  f"bridge={a0['bridge']['top']} "
                  f"ib={a0['ib_n']}/{a0['ib_prev_ok']}/{a0['ib_4_ok']} "
                  f"small={a0['small']}")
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

        ok_ba, old_ba, new_ba = set_adv_float(
            session, lambda t: "external bridge" in t, "45")
        print(f"{LOG} bridge_angle(External bridge infill direction) "
              f"{old_ba!r}->{new_ba!r} ok={ok_ba}")
        time.sleep(1.5)
        ok_ms, old_ms, new_ms = set_adv_float(
            session, lambda t: "minimum sparse" in t, "10")
        print(f"{LOG} minimum_sparse_infill_area "
              f"{old_ms!r}->{new_ms!r} ok={ok_ms}")
        time.sleep(1.5)
        ok_ic, b_ic, a_ic, t_ic = ensure_adv_checkbox(
            session, lambda t: "infill combination" in t)
        print(f"{LOG} infill_combination {b_ic}->{a_ic} ok={ok_ic} "
              f"row={t_ic!r}")
        time.sleep(1.5)
        ok_dn, b_dn, a_dn, t_dn = ensure_adv_checkbox(
            session, lambda t: "narrow internal" in t)
        print(f"{LOG} detect_narrow_internal_solid_infill {b_dn}->{a_dn} "
              f"ok={ok_dn} row={t_dn!r}")
        time.sleep(1.5)
        rect_ev, y_ev, txt_ev = locate_advanced_row(
            session, lambda t: "vertical shell" in t)
        print(f"{LOG} ensure_vertical_shell row={txt_ev!r} "
              f"rect={rect_ev} y={y_ev}")
        time.sleep(2.5)
        ui_ok = all((ok_ba, ok_ms, ok_ic, ok_dn, bool(txt_ev)))
        results["5 项高级参数写入"] = (
            f"PASS (bridge_angle={new_ba}, "
            f"minimum_sparse_area={new_ms}, "
            f"infill_combination={a_ic:.2f}, "
            f"detect_narrow={a_dn:.2f}, "
            f"ensure_vertical_shell={'All' if txt_ev else None})"
            if ui_ok else
            f"FAIL (ba={ok_ba}/{new_ba}, ms={ok_ms}/{new_ms}, "
            f"ic={ok_ic}/{a_ic}, dn={ok_dn}/{a_dn}, evs={txt_ev!r})")
        if not ui_ok:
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
        a1 = analyze(txt1) if txt1 else None
        if a1:
            print(f"{LOG} combo echo={a1['echo']} layers={a1['nlayers']} "
                  f"zmax={a1['zmax']} outer_bbox={a1['obox']}")
            print(f"{LOG} combo sparse_layers={len(a1['sparse_zs'])} "
                  f"sparse_len={a1['sparse_len']:.1f} "
                  f"zdiff={a1['sparse_zdiff'].most_common(3)}")
            print(f"{LOG} combo bridge={a1['bridge']} "
                  f"ibridge={a1['ibridge']}")
            print(f"{LOG} combo ib={a1['ib_n']}/{a1['ib_prev_ok']}/"
                  f"{a1['ib_4_ok']} small={a1['small']}")
            print(f"{LOG} combo types="
                  f"{[(t, round(v, 1)) for t, v in a1['type_len'].most_common(10)]}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(a1['echo']) if a1 else 0} keys, "
            f"layers={a1['nlayers'] if a1 else 0})"
            if sliced1 and ok1 and a1 and a1["echo"] and a1["nlayers"]
            else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        want = {"infill_combination": "1",
                "minimum_sparse_infill_area": "10",
                "bridge_angle": "45",
                "detect_narrow_internal_solid_infill": "1",
                "ensure_vertical_shell_thickness": "ensure_all"}
        echo_ok = all(str(a1["echo"].get(k, "")).strip().lower() == v
                      for k, v in want.items())
        results["G-code 回读 5 项高级参数"] = (
            f"PASS (echo={ {k: a1['echo'].get(k) for k in want} })"
            if echo_ok else
            f"FAIL (echo={ {k: a1['echo'].get(k) for k in want} })")

        # adjacent infill layers combined
        n0, n1 = len(a0["sparse_zs"]), len(a1["sparse_zs"])
        zd_n = sum(a1["sparse_zdiff"].values()) or 1
        frac_04 = a1["sparse_zdiff"].get(0.4, 0) / zd_n
        sl_ratio = (a1["sparse_len"] / a0["sparse_len"]
                    if a0["sparse_len"] else 1.0)
        combo_ok = (n1 <= 0.65 * n0 and frac_04 >= 0.7
                    and 0.4 <= sl_ratio <= 0.6)
        results["相邻填充层合并"] = (
            f"PASS (sparse layers {n0}->{n1}, z-gap 0.4mm="
            f"{frac_04:.2f}, sparse_len {a0['sparse_len']:.0f}->"
            f"{a1['sparse_len']:.0f} ratio={sl_ratio:.3f})"
            if combo_ok else
            f"FAIL (layers {n0}->{n1}, frac04={frac_04:.2f}, "
            f"len_ratio={sl_ratio:.3f})")

        # small areas (<10mm²) do not get sparse infill
        sm = a1["small"]
        small_ok = (str(a1["echo"].get("minimum_sparse_infill_area"))
                    == "10" and sm["small"] > 0
                    and sm["with_sparse"] == 0)
        results["小区域不生成稀疏填充"] = (
            f"PASS (threshold=10, outer loops<10mm²={sm['small']}, "
            f"with sparse={sm['with_sparse']}, solid/gap={sm['with_solid']})"
            if small_ok else
            f"FAIL (echo={a1['echo'].get('minimum_sparse_infill_area')}, "
            f"small={sm})")

        # internal bridge has support below
        ib_frac = (a1["ib_prev_ok"] / a1["ib_n"]) if a1["ib_n"] else 0.0
        ib4_frac = (a1["ib_4_ok"] / a1["ib_n"]) if a1["ib_n"] else 0.0
        ib_ok = a1["ib_n"] >= 1 and ib_frac >= 0.8 and ib4_frac >= 0.75
        results["内部桥接有支撑"] = (
            f"PASS (Internal Bridge layers={a1['ib_n']}, below-solid="
            f"{a1['ib_prev_ok']}/{a1['ib_n']} ({ib_frac:.2f}), "
            f"4-layer solid={a1['ib_4_ok']}/{a1['ib_n']})"
            if ib_ok else
            f"FAIL (ib={a1['ib_n']}, prev={a1['ib_prev_ok']}, "
            f"four={a1['ib_4_ok']})")

        # bridge lines 45°
        br = a1["bridge"]
        br_ok = (br["angle"] is not None
                 and (abs(br["angle"] - 45) <= 2
                      or abs(br["angle"] - 135) <= 2)
                 and br["top_frac"] >= 0.85)
        results["桥接线方向45°"] = (
            f"PASS (dominant={br['angle']}°, frac={br['top_frac']:.3f}, "
            f"base dominant={a0['bridge']['angle']}° "
            f"frac={a0['bridge']['top_frac']:.3f})"
            if br_ok else
            f"FAIL (combo={br}, base={a0['bridge']})")

        # narrow regions -> solid (detect_narrow=1; small islands no sparse,
        # solid/gap infill present; internal solid infill exists)
        narrow_ok = (str(a1["echo"].get(
                        "detect_narrow_internal_solid_infill")) == "1"
                     and sm["with_sparse"] == 0
                     and a1["type_len"].get("Internal solid infill", 0) > 0)
        results["狭窄区转实心"] = (
            f"PASS (detect_narrow=1, small islands={sm['small']} "
            f"sparse=0, Internal solid infill="
            f"{a1['type_len'].get('Internal solid infill', 0):.0f}mm)"
            if narrow_ok else
            f"FAIL (echo={a1['echo'].get('detect_narrow_internal_solid_infill')}, "
            f"small={sm})")

        # vertical shell completeness: echo ensure_all + wall/surface lengths
        # unchanged vs baseline (outside Bridge/Internal solid/Sparse)
        def _rel(k):
            v0 = a0["type_len"].get(k, 0.0)
            v1 = a1["type_len"].get(k, 0.0)
            return abs(v1 - v0) / v0 if v0 else 1.0
        shell_keys = ("Outer wall", "Inner wall", "Overhang wall",
                      "Top surface", "Bottom surface")
        shell_ratios = {k: _rel(k) for k in shell_keys}
        shell_ok = (str(a1["echo"].get("ensure_vertical_shell_thickness"))
                    == "ensure_all"
                    and all(v <= 0.002 for v in shell_ratios.values()))
        results["垂直壳体完整"] = (
            f"PASS (echo=ensure_all, wall/surface max_rel_diff="
            f"{max(shell_ratios.values()):.5f})"
            if shell_ok else
            f"FAIL (echo={a1['echo'].get('ensure_vertical_shell_thickness')}, "
            f"ratios={shell_ratios})")

        # outer dimensions unchanged
        w0 = a0["obox"][2] - a0["obox"][0]
        h0 = a0["obox"][3] - a0["obox"][1]
        w1 = a1["obox"][2] - a1["obox"][0]
        h1 = a1["obox"][3] - a1["obox"][1]
        size_ok = (abs(w1 - w0) <= 0.1 and abs(h1 - h0) <= 0.1
                   and a1["nlayers"] == a0["nlayers"]
                   and abs(a1["zmax"] - a0["zmax"]) <= 0.01)
        results["模型外形尺寸不变"] = (
            f"PASS ({w0:.2f}x{h0:.2f}->{w1:.2f}x{h1:.2f}, "
            f"layers={a1['nlayers']}, zmax={a1['zmax']:.2f})"
            if size_ok else
            f"FAIL ({w0:.2f}x{h0:.2f}->{w1:.2f}x{h1:.2f}, "
            f"layers={a0['nlayers']}->{a1['nlayers']}, "
            f"zmax={a0['zmax']}->{a1['zmax']})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
