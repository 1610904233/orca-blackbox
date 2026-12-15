#!/usr/bin/env python3
# m8x_266_wall_loops_thin_wall_combo.py — 飞书基线 #266（工艺参数组合, P0）
# feishu: baseline#266
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 小船(3DBenchy)；
#       默认基准切片；设 wall_loops=4 / detect_thin_wall=1 后重新切片。
# 预期: 组合写入正确、切片成功；正常区域总墙数为 4 圈，薄壁生成单线墙；
#       每圈闭合无断墙，模型外形尺寸不变。
#
# 实测口径（12-15）：
#   - 模型 = Add Handy models > 3DBenchy（60.001×31.004×48mm，241 层）；
#   - Strength 页：'Wall loops' 数值行默认 2 → 4；'Detect thin walls'
#     复选框需 Advanced 打开（勾选 0.00→0.21）；预设默认
#     wall_loops=2 / detect_thin_wall=0 / wall_generator=classic；
#   - 正常区域总墙数（z<=8 船体：外墙段中点向内法线射线统计平行墙圈
#     数）：基线众数 2（~97%），组合众数 4（~96%）；
#   - 薄壁单线墙：detect_thin_wall=1 后出现宽度 <0.40mm 的单线墙段
#     （0.186–0.338mm，z=12.25/18.05），基线 0 条；消融证实仅设
#     wall_loops=4 时仍为 0 条，确由薄壁检测生成；
#   - 闭合：按端点连通分量（0.05mm）统计外墙(Outer+Overhang)/内墙
#     轮廓，闭合(间隙<=0.1mm)占比不降、断墙(间隙>0.5mm)占比不增；
#   - 外形：外墙包围盒 59.58×30.58mm、Zmax 48.05、241 层，均与基线一致；
#   - 判据：2 项回读 + 正常区墙圈众数 4 + 薄壁窄单线墙出现 +
#     闭合占比不降 + 外形尺寸差<=0.15mm。
#
# 录像: artifacts/shots/m8x_266_wall_loops_thin_wall_combo/m8x_266_wall_loops_thin_wall_combo_run.mp4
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

LOG = "[m8x266]"
KEYS = ("wall_loops", "detect_thin_wall", "wall_generator",
        "detect_overhang_wall", "inner_wall_line_width",
        "outer_wall_line_width")
OCR_BUDGET = 140
_ocr_used = [0]


def parse_gcode(txt):
    """Header echoes + per-z extrusion segments (E>0, ;TYPE, ;WIDTH)."""
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    layers = defaultdict(list)
    cur_z = 0.0
    cur_type = None
    cur_w = None
    x = y = None
    for raw in txt.splitlines():
        s = raw.strip()
        m = re.match(r";TYPE:(.+)$", s)
        if m:
            cur_type = m.group(1).strip()
            continue
        m = re.match(r";WIDTH:([0-9.]+)", s)
        if m:
            cur_w = float(m.group(1))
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
            seg = dict(x0=x, y0=y, x=nx, y=ny, e=float(me.group(1)),
                       t=cur_type, w=cur_w,
                       l=math.hypot(nx - x, ny - y) if x is not None else 0.0)
            if seg["l"] > 1e-6:
                layers[cur_z].append(seg)
        x, y = nx, ny
    return echo, layers


def wall_components(segs, tol=0.05, min_len=0.5):
    """Connected wall contours in one layer, ignoring print order/travels.
    Endpoints within `tol` are unioned; a component with even degree at every
    node is closed, otherwise odd endpoints give the seam gap."""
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
        a = node(s["x0"], s["y0"])
        b = node(s["x"], s["y"])
        union(a, b)
        edges.append((s, a, b))
    comps = {}
    for s, a, b in edges:
        comps.setdefault(find(a), []).append((s, a, b))
    out = []
    for items in comps.values():
        length = sum(s["l"] for s, _a, _b in items)
        if length < min_len:
            continue
        deg = Counter()
        for _s, a, b in items:
            deg[a] += 1
            deg[b] += 1
        odds = [k for k, d in deg.items() if d % 2 == 1]
        gap = None
        if len(odds) == 2:
            pa, pb = pts[odds[0]], pts[odds[1]]
            gap = math.hypot(pa[0] - pb[0], pa[1] - pb[1])
        out.append(dict(len=length, n=len(items), odd=len(odds), gap=gap))
    return out


def closure_stats(layers):
    """Wall-contour closure for outer contours (Outer+Overhang) and inner
    contours: closed (even or seam gap<=0.1mm) vs broken (gap>0.5mm)."""
    out = {}
    for label, types in (("outer", {"Outer wall", "Overhang wall"}),
                         ("inner", {"Inner wall"})):
        tot = closed = broken = 0
        for _z, segs in layers.items():
            sub = [s for s in segs if s["t"] in types]
            if not sub:
                continue
            for c in wall_components(sub):
                tot += 1
                if c["odd"] == 0 or (c["gap"] is not None
                                     and c["gap"] <= 0.1):
                    closed += 1
                elif c["gap"] is None or c["gap"] > 0.5:
                    broken += 1
        out[label] = dict(tot=tot, closed=closed, broken=broken)
    tot = out["outer"]["tot"] + out["inner"]["tot"]
    closed = out["outer"]["closed"] + out["inner"]["closed"]
    broken = out["outer"]["broken"] + out["inner"]["broken"]
    out["all"] = dict(tot=tot, closed=closed, broken=broken,
                      closed_frac=(closed / tot) if tot else 0.0,
                      broken_frac=(broken / tot) if tot else 0.0)
    return out


def _seg_int(px, py, dx, dy, x0, y0, x1, y1):
    ex, ey = x1 - x0, y1 - y0
    den = dx * ey - dy * ex
    if abs(den) < 1e-12:
        return None
    qx, qy = x0 - px, y0 - py
    t = (qx * ey - qy * ex) / den
    u = (qx * dy - qy * dx) / den
    if t > 0 and -1e-9 <= u <= 1 + 1e-9:
        return t
    return None


def loop_counts_normal(layers, z_lo=1.0, z_hi=8.0):
    """Normal-region wall loop count via inward-normal rays from each outer
    wall segment (z<=8 hull band): count the contiguous parallel wall lines
    crossed (spacing<=0.8mm) -> total loops incl. the outer wall itself."""
    hist = Counter()
    for z, segs in layers.items():
        if not (z_lo <= z <= z_hi):
            continue
        walls = [s for s in segs if s["t"] in ("Outer wall", "Inner wall")
                 and s["l"] >= 0.3]
        outers = [s for s in segs if s["t"] == "Outer wall"
                  and s["w"] is not None and s["w"] >= 0.4
                  and s["l"] >= 0.5]
        for s in outers:
            mx, my = (s["x0"] + s["x"]) / 2, (s["y0"] + s["y"]) / 2
            dx, dy = s["x"] - s["x0"], s["y"] - s["y0"]
            ln = math.hypot(dx, dy)
            nx, ny = -dy / ln, dx / ln
            counts = []
            for sign in (1, -1):
                ts = []
                for o in walls:
                    if o is s:
                        continue
                    t = _seg_int(mx + sign * nx * 0.05, my + sign * ny * 0.05,
                                 sign * nx, sign * ny,
                                 o["x0"], o["y0"], o["x"], o["y"])
                    if t is not None and 0.15 <= t <= 4.0:
                        ts.append(t)
                ts.sort()
                cl = []
                for t in ts:
                    if cl and abs(t - cl[-1]) < 0.15:
                        continue
                    cl.append(t)
                if cl:
                    cnt, prev = 1, cl[0]
                    for t in cl[1:]:
                        if t - prev <= 0.8:
                            cnt += 1
                            prev = t
                        else:
                            break
                    counts.append(cnt)
            if counts:
                hist[1 + max(counts)] += 1
    return hist


def narrow_wall_lines(layers, width_max=0.40):
    """Single-line thin walls: contiguous chains of wall segments whose
    ;WIDTH is below the nominal outer line width 0.42mm."""
    lines = []
    widths = Counter()
    zs = Counter()
    seg_count = 0
    for z, segs in layers.items():
        narrow = [s for s in segs
                  if s["t"] in ("Outer wall", "Inner wall", "Overhang wall")
                  and s["w"] is not None and s["w"] < width_max
                  and s["l"] > 1e-6]
        if not narrow:
            continue
        seg_count += len(narrow)
        for s in narrow:
            widths[round(s["w"], 3)] += 1
            zs[round(z, 2)] += 1
        # group touching narrow segments into lines (endpoint gap<=0.05)
        used = [False] * len(narrow)
        for i, s in enumerate(narrow):
            if used[i]:
                continue
            chain = [s]
            used[i] = True
            changed = True
            while changed:
                changed = False
                for j, o in enumerate(narrow):
                    if used[j]:
                        continue
                    ends = [(chain[-1]["x"], chain[-1]["y"]),
                            (chain[0]["x0"], chain[0]["y0"])]
                    if any(math.hypot(o["x0"] - ex, o["y0"] - ey) <= 0.05
                           for ex, ey in ends) or \
                            any(math.hypot(o["x"] - ex, o["y"] - ey) <= 0.05
                                for ex, ey in ends):
                        chain.append(o)
                        used[j] = True
                        changed = True
            lines.append(dict(z=round(z, 2),
                              length=sum(c["l"] for c in chain),
                              wmin=min(c["w"] for c in chain),
                              wmax=max(c["w"] for c in chain)))
    return dict(seg_count=seg_count, lines=len(lines), samples=lines[:6],
                widths=widths.most_common(6), zs=zs.most_common(6))


def analyze(txt):
    echo, layers = parse_gcode(txt)
    type_len = Counter()
    type_n = Counter()
    bbox = [1e9, 1e9, -1e9, -1e9]
    obox = [1e9, 1e9, -1e9, -1e9]
    zmax = 0.0
    for z, segs in layers.items():
        zmax = max(zmax, z)
        for s in segs:
            t = s["t"]
            if not t:
                continue
            type_len[t] += s["l"]
            type_n[t] += 1
            if s["l"] > 0:
                bbox[0] = min(bbox[0], s["x0"], s["x"])
                bbox[1] = min(bbox[1], s["y0"], s["y"])
                bbox[2] = max(bbox[2], s["x0"], s["x"])
                bbox[3] = max(bbox[3], s["y0"], s["y"])
                if t == "Outer wall":
                    obox[0] = min(obox[0], s["x0"], s["x"])
                    obox[1] = min(obox[1], s["y0"], s["y"])
                    obox[2] = max(obox[2], s["x0"], s["x"])
                    obox[3] = max(obox[3], s["y0"], s["y"])
    return dict(echo=echo, layers=len(layers), zmax=zmax,
                type_len=type_len, type_n=type_n,
                bbox=bbox, obox=obox,
                loops=loop_counts_normal(layers),
                narrow=narrow_wall_lines(layers),
                closure=closure_stats(layers))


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


def find_row(session, matcher, max_down=26):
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
            print(f"{LOG} scan[{i}] {join[:120]!r}")
            last_join = join
        vp = pp.options_viewport(session)
        if not vp:
            break
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.35)
    return None, None, ""


def open_strength_page(session):
    """Open Strength page with Advanced rows visible ('Detect thin walls').
    Toggles the Process Advanced switch only when the row is absent; avoids
    the pixel-reading ensure_advanced which misreads after a page rebuild."""
    from harness import process_panel as pp
    for attempt in range(4):
        tab = pp.click_tab(session, "Strength", "loop")
        print(f"{LOG} Strength tab attempt{attempt}={tab}")
        if not tab:
            time.sleep(1.5)
            continue
        joined = " ".join(w.lower() for w, *_ in pp.ocr_band(session))
        print(f"{LOG} strength band={joined[:120]!r}")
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


def toggle_thin_wall(session):
    from harness import process_panel as pp
    rect, y, txt = find_row(session, lambda t: "thin wall" in t)
    print(f"{LOG} thin-wall row {txt!r} rect={rect} y={y}")
    if not y:
        return False, None, None, txt
    for dy in (0, 10, -10, 15, -15):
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
        print(f"{LOG} thin-wall dy={dy}: {before:.2f} -> {after:.2f}")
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
    g0 = Path(args.datadir).parent / "m8x_266_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_266_g1.gcode"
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
        a0 = analyze(txt0) if txt0 else None
        if a0:
            print(f"{LOG} baseline echo={a0['echo']} layers={a0['layers']} "
                  f"zmax={a0['zmax']} obox={a0['obox']}")
            print(f"{LOG} baseline loops={a0['loops'].most_common(5)} "
                  f"narrow={a0['narrow']['lines']} "
                  f"closure={a0['closure']['all']}")
        results["基准切片+导出"] = (
            f"PASS (echo={len(a0['echo']) if a0 else 0} keys, "
            f"layers={a0['layers'] if a0 else 0})"
            if sliced0 and ok0 and a0 and a0["echo"] and a0["layers"]
            else "FAIL")
        if not results["基准切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        ok_page = open_strength_page(session)
        results["Strength 参数页"] = "PASS" if ok_page else "FAIL"
        if not ok_page:
            return m7.m7_verdict(results)

        ok_loops, old_l, new_l = set_row_float(
            session, lambda t: "wall loops" in t, "4")
        print(f"{LOG} wall_loops {old_l!r} -> {new_l!r} ok={ok_loops}")
        time.sleep(1.5)
        ok_thin, b_thin, a_thin, txt_thin = toggle_thin_wall(session)
        print(f"{LOG} detect_thin_wall ok={ok_thin} "
              f"{b_thin}->{a_thin} row={txt_thin!r}")
        time.sleep(2.5)
        results["2 项墙参数写入"] = (
            f"PASS (wall_loops={new_l}, detect_thin_wall={a_thin:.2f})"
            if ok_loops and ok_thin and new_l == "4"
            else f"FAIL (wall_loops={ok_loops}/{new_l}, "
                 f"thin={ok_thin}/{a_thin})")
        if not results["2 项墙参数写入"].startswith("PASS"):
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
            print(f"{LOG} combo echo={a1['echo']} layers={a1['layers']} "
                  f"zmax={a1['zmax']} obox={a1['obox']}")
            print(f"{LOG} combo loops={a1['loops'].most_common(5)} "
                  f"narrow={a1['narrow']} "
                  f"closure={a1['closure']['all']}")
            print(f"{LOG} combo type_len="
                  f"{[(t, round(v, 1)) for t, v in a1['type_len'].most_common(8)]}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(a1['echo']) if a1 else 0} keys, "
            f"layers={a1['layers'] if a1 else 0})"
            if sliced1 and ok1 and a1 and a1["echo"] and a1["layers"]
            else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        want = {"wall_loops": "4", "detect_thin_wall": "1"}
        echo_ok = all(str(a1["echo"].get(k, "")).strip() == v
                      for k, v in want.items())
        results["G-code 回读 2 项墙参数"] = (
            f"PASS (echo={a1['echo']})" if echo_ok
            else f"FAIL (echo={a1['echo']})")

        # normal-region wall loops (z<=8 hull band)
        l0, l1 = a0["loops"], a1["loops"]
        m0 = l0.most_common(1)[0] if l0 else (None, 0)
        m1 = l1.most_common(1)[0] if l1 else (None, 0)
        f0 = (m0[1] / sum(l0.values())) if l0 else 0.0
        f1 = (m1[1] / sum(l1.values())) if l1 else 0.0
        loops_ok = (m0[0] == 2 and m1[0] == 4 and f0 >= 0.85 and f1 >= 0.85)
        results["正常区域总墙数为4圈"] = (
            f"PASS (base mode={m0[0]}@{f0:.2f}, combo mode={m1[0]}@{f1:.2f})"
            if loops_ok else
            f"FAIL (base={m0[0]}@{f0:.2f}, combo={m1[0]}@{f1:.2f})")
        # thin wall single-line walls (width < 0.40mm) appear only in combo
        nw0, nw1 = a0["narrow"], a1["narrow"]
        thin_ok = (nw0["seg_count"] == 0 and nw1["lines"] >= 1)
        results["薄壁生成单线墙"] = (
            f"PASS (combo lines={nw1['lines']}, widths={nw1['widths']}, "
            f"z={nw1['zs']})" if thin_ok else
            f"FAIL (base={nw0['seg_count']}, combo={nw1})")
        # closure: closed fraction not lower, broken fraction not higher
        c0, c1 = a0["closure"]["all"], a1["closure"]["all"]
        closure_ok = (c1["closed_frac"] >= c0["closed_frac"] - 0.01
                      and c1["broken_frac"] <= c0["broken_frac"] + 0.02)
        results["每圈闭合无断墙（闭合占比不降）"] = (
            f"PASS (closed {c0['closed_frac']:.3f}->{c1['closed_frac']:.3f}, "
            f"broken {c0['broken_frac']:.3f}->{c1['broken_frac']:.3f})"
            if closure_ok else
            f"FAIL (closed {c0['closed_frac']:.3f}->{c1['closed_frac']:.3f}, "
            f"broken {c0['broken_frac']:.3f}->{c1['broken_frac']:.3f})")
        # outer bbox dimensions + height/layers unchanged
        w0 = a0["obox"][2] - a0["obox"][0]
        h0 = a0["obox"][3] - a0["obox"][1]
        w1 = a1["obox"][2] - a1["obox"][0]
        h1 = a1["obox"][3] - a1["obox"][1]
        size_ok = (abs(w1 - w0) <= 0.15 and abs(h1 - h0) <= 0.15
                   and a1["layers"] == a0["layers"]
                   and abs(a1["zmax"] - a0["zmax"]) <= 0.01)
        results["模型外形尺寸不变"] = (
            f"PASS ({w0:.3f}x{h0:.3f}->{w1:.3f}x{h1:.3f}, "
            f"zmax={a1['zmax']:.2f}, layers={a1['layers']})"
            if size_ok else
            f"FAIL ({w0:.3f}x{h0:.3f}->{w1:.3f}x{h1:.3f}, "
            f"zmax={a0['zmax']}->{a1['zmax']}, "
            f"layers={a0['layers']}->{a1['layers']})")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
