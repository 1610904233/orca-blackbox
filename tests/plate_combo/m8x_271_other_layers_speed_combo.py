#!/usr/bin/env python3
# m8x_271_other_layers_speed_combo.py — 飞书基线 #271（工艺参数组合, P0）
# feishu: baseline#271
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 小船(3DBenchy)；
#       默认基准切片；设 outer_wall_speed=100 / inner_wall_speed=150 /
#       sparse_infill_speed=200 / top_surface_speed=120 /
#       small_perimeter_threshold=10mm / small_perimeter_speed=50 后重新切片。
# 预期（用户 12-16 依 2.4.2 参考 G-code 更新）:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、未受最小层时间降速的层上，外墙/内墙/顶面F分别达到
#          6000/9000/7200；稀疏填充受默认最大容积速度限制，实际F≈9024。
#       3、等效半径≤10mm的loop使用50mm/s（F3000），其他特征F不变。
#
# 实测口径（12-16，2.5.0 与用户 2.4.2 参考 271.gcode 完全一致）：
#   - 模型 = Add Handy models > 3DBenchy（241 层）；预设默认
#     outer_wall_speed=200,500 / inner_wall_speed=300,600 /
#     sparse_infill_speed=270,600 / top_surface_speed=200,200 /
#     small_perimeter_threshold=0,0 / small_perimeter_speed=50%,50%；
#   - Speed 页 UI：Other layers speed 组数值 Edit 在 local x≈208；
#     'Small perimeters threshold' 标签换行为两行，需以 OCR 词
#     threshold + small/perimeters 关联并选附近值为 0 的 Edit；
#   - 组合 echo（第一挤出机）: outer=100 / inner=150 / sparse=200 /
#     top=120 / small_threshold=10 / small_speed=50；
#   - 层冷却（slow_down_for_layer_cooling=1 / layer_time=8s / min=20mm/s）
#     会把小层的整层速度按比例降速；未降速层上外墙/内墙/顶面 max F =
#     6000/9000/7200；稀疏填充设置 200mm/s 但被耗材
#     filament_max_volumetric_speed=12mm³/s 限制，实际 max F=9024
#     （150.4mm/s；2.4.2 参考同样 9024，基线 270mm/s 也被限到 9024）；
#   - small_perimeter_threshold=10 按产品说明作用于半径 <=10mm 的
#     loop（等效周长 <=2π×10≈62.83mm）；F3000 墙链 885 条，长度
#     0.02–62.74mm，无 >62.9mm；2.4.2 参考同为 885 条 / 62.74mm；
#   - 其他特征主导 F 不变：Overhang wall 600 / Internal solid infill
#     9684 / Gap infill 15000 / Bridge 3000 / Internal Bridge 4500
#     （与基线及 2.4.2 参考一致；层冷却造成的次要 F 偏移属全局缩放）。
#
# 录像: artifacts/shots/m8x_271_other_layers_speed_combo/m8x_271_other_layers_speed_combo_run.mp4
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

LOG = "[m8x271]"
KEYS = ("outer_wall_speed", "inner_wall_speed", "sparse_infill_speed",
        "top_surface_speed", "small_perimeter_threshold",
        "small_perimeter_speed", "travel_speed",
        "internal_solid_infill_speed", "gap_infill_speed", "bridge_speed",
        "internal_bridge_speed", "filament_max_volumetric_speed",
        "slow_down_layer_time", "layer_height")
OCR_BUDGET = 150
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
            continue
        if not s.startswith(("G0 ", "G1 ")):
            continue
        mf = re.search(r"\bF(-?[0-9.]+)", s)
        if mf:
            f_now = float(mf.group(1))
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        me = re.search(r"\bE(-?[0-9.]+)", s)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y) if x is not None else 0.0
        ext = me is not None and float(me.group(1)) > 0
        layers[cur_z].append(dict(x0=x, y0=y, x=nx, y=ny, l=l,
                                  e=float(me.group(1)) if ext else 0.0,
                                  t=cur_type if ext else "TRAVEL",
                                  f=round(f_now or 0)))
        x, y = nx, ny
    return echo, layers


def type_f_stats(layers, zmin=0.4, min_len=0.5):
    """Per-type F histogram (length-weighted) over non-first layers."""
    hist = defaultdict(Counter)
    for z, segs in layers.items():
        if z < zmin - 1e-6:
            continue
        for s in segs:
            if s["t"] == "TRAVEL" or s["l"] < min_len:
                continue
            hist[s["t"]][s["f"]] += s["l"]
    out = {}
    for t, c in hist.items():
        tot = sum(c.values())
        dom_f, dom_len = c.most_common(1)[0]
        out[t] = dict(max_f=max(c), dom_f=dom_f,
                      dom_frac=(dom_len / tot if tot else 0.0),
                      len_at_max=c[max(c)], len_at_dom=dom_len, total=tot)
    return out


def first_val(v):
    return str(v or "").split(",")[0].strip()


def small_perimeter_chains(layers, zmin=0.4):
    """Print-order wall chains whose segments are all F==3000 (small
    perimeter 50mm/s). Returns list of (z, length, nseg, type)."""
    out = []
    for z in sorted(layers):
        if z < zmin - 1e-6:
            continue
        cur = []
        for s in layers[z]:
            ok = (s["t"] in ("Outer wall", "Inner wall", "Overhang wall")
                  and s["l"] > 1e-6 and s["f"] == 3000)
            if not ok:
                if cur:
                    out.append((round(z, 2),
                                sum(x["l"] for x in cur), len(cur),
                                cur[0]["t"]))
                    cur = []
                continue
            if cur and cur[-1]["t"] == s["t"] \
                    and back_adjacent(cur[-1], s):
                cur.append(s)
            else:
                if cur:
                    out.append((round(z, 2),
                                sum(x["l"] for x in cur), len(cur),
                                cur[0]["t"]))
                cur = [s]
        if cur:
            out.append((round(z, 2), sum(x["l"] for x in cur), len(cur),
                        cur[0]["t"]))
    return out


def back_adjacent(a, b, tol=0.05):
    return math.hypot(b["x0"] - a["x"], b["y0"] - a["y"]) <= tol


def analyze(txt):
    echo, layers = parse_gcode(txt)
    fstats = type_f_stats(layers)
    sp = small_perimeter_chains(layers)
    obox = [1e9, 1e9, -1e9, -1e9]
    for segs in layers.values():
        for s in segs:
            if s["t"] == "Outer wall" and s["l"] > 1e-6:
                obox[0] = min(obox[0], s["x0"], s["x"])
                obox[1] = min(obox[1], s["y0"], s["y"])
                obox[2] = max(obox[2], s["x0"], s["x"])
                obox[3] = max(obox[3], s["y0"], s["y"])
    return dict(echo=echo, nlayers=len(layers),
                zmax=max(layers) if layers else 0,
                obox=obox, fstats=fstats, small_chains=sp)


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


def open_speed_page(session):
    from harness import process_panel as pp
    for attempt in range(3):
        tab = pp.click_tab(session, "Speed", "first layer")
        print(f"{LOG} Speed tab attempt{attempt}={tab}")
        if tab:
            return True
        time.sleep(1.5)
    return False


def speed_viewport(session):
    from harness import process_panel as pp
    vp = pp.options_viewport(session)
    if vp:
        return vp
    cands = [(r, h) for t, c, r, h, lx, ly in pp.kids(session)
             if c == "wxWindowNR" and t.strip() == "panel"
             and 380 <= (r[2] - r[0]) <= 440
             and 50 <= (r[3] - r[1]) <= 600 and lx < 430]
    return max(cands, key=lambda rh: rh[0][1]) if cands else None


def find_row(session, matcher, max_down=26):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = speed_viewport(session)
    if not vp:
        return None, None, ""
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    last_join = ""
    f = pp.frect(session)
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
        vp = speed_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, None, ""


def edit_near_row(session, y_row, tol=30):
    from harness import process_panel as pp
    f = pp.frect(session)
    best = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "Edit" or not pp.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        if not (40 <= w <= 140 and 12 <= hh <= 26):
            continue
        cy = (r[1] + r[3]) // 2 - f[1]
        if abs(cy - y_row) <= tol and 180 <= lx <= 340:
            if best is None or abs(cy - y_row) < best[0]:
                best = (abs(cy - y_row), r, h)
    return (best[1], best[2]) if best else (None, None)


def set_row(session, matcher, value, tag):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    rect, y_row, txt = find_row(session, matcher)
    print(f"{LOG} {tag} row {txt!r} rect={rect} y={y_row}")
    if not y_row:
        return False, None, None
    r, h = edit_near_row(session, y_row)
    if not h:
        print(f"{LOG} {tag} no edit near y={y_row}")
        return False, None, None
    old = mdu.edit_value(h)
    new = pp.real_edit_set(session, r, h, value)
    pp.neutralize_focus(session)
    return bool(new and new.startswith(value)), old, new


def set_small_threshold(session, value="10"):
    """Threshold label wraps over two OCR lines; anchor on threshold word
    next to small/perimeters and pick the nearby Edit currently showing 0."""
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = speed_viewport(session)
    if not vp:
        return False, None, None
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    f = pp.frect(session)
    for _i in range(26):
        _ocr_used[0] += 1
        if _ocr_used[0] > OCR_BUDGET:
            return False, None, None
        words = pp.ocr_band(session)
        ths = [(w, x, y + hh // 2) for w, x, y, ww, hh in words
               if "threshold" in w.lower()]
        smalls = [(w, x, y + hh // 2) for w, x, y, ww, hh in words
                  if "small" in w.lower() or "perim" in w.lower()]
        hit = None
        for tw, tx, ty in ths:
            for sw, sx, sy in smalls:
                if abs(ty - sy) <= 35:
                    hit = ((ty + sy) // 2, ty, sy)
                    break
            if hit:
                break
        if hit:
            y_mid = hit[0]
            print(f"{LOG} threshold words y_mid={y_mid} hit={hit}")
            cands = []
            for t, c, r, h, lx, ly in pp.kids(session):
                if c != "Edit" or not pp.user32.IsWindowVisible(h):
                    continue
                w, hh = r[2] - r[0], r[3] - r[1]
                if not (40 <= w <= 140 and 12 <= hh <= 26):
                    continue
                cy = (r[1] + r[3]) // 2 - f[1]
                if 180 <= lx <= 340 and abs(cy - y_mid) <= 35:
                    val = mdu.edit_value(h)
                    cands.append((abs(cy - y_mid), val == "0", r, h, val))
            if not cands:
                break
            cands.sort(key=lambda q: (not q[1], q[0]))
            _d, _z, r, h, old = cands[0]
            new = pp.real_edit_set(session, r, h, value)
            pp.neutralize_focus(session)
            print(f"{LOG} small_perimeter_threshold {old!r}->{new!r}")
            return bool(new and new.startswith(value)), old, new
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    print(f"{LOG} small_perimeter_threshold not found")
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
    g0 = Path(args.datadir).parent / "m8x_271_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_271_g1.gcode"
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
            print(f"{LOG} baseline echo="
                  f"{ {k: first_val(a0['echo'].get(k)) for k in ('outer_wall_speed', 'inner_wall_speed', 'sparse_infill_speed', 'top_surface_speed', 'small_perimeter_threshold', 'small_perimeter_speed')} }")
            print(f"{LOG} baseline fstats="
                  f"{ {t: (v['max_f'], v['dom_f']) for t, v in a0['fstats'].items() if t in ('Outer wall', 'Inner wall', 'Sparse infill', 'Top surface')} }")
        results["基准切片+导出"] = (
            f"PASS (echo={len(a0['echo']) if a0 else 0} keys, "
            f"layers={a0['nlayers'] if a0 else 0})"
            if sliced0 and ok0 and a0 and a0["echo"] and a0["nlayers"]
            else "FAIL")
        if not results["基准切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        ok_adv = False
        try:
            import m8x_266_wall_loops_thin_wall_combo as c266
            ok_adv = c266.open_strength_page(session)
        except Exception as ex:
            print(f"{LOG} open_strength err={ex!r}")
        ok_speed = open_speed_page(session)
        results["Speed 参数页"] = (
            "PASS" if (ok_adv and ok_speed) else
            f"FAIL (adv={ok_adv}, speed={ok_speed})")
        if not ok_speed:
            return m7.m7_verdict(results)

        res = {}
        sets = [
            ("outer_wall_speed", lambda t: "outer wall" in t, "100"),
            ("inner_wall_speed", lambda t: "inner wall" in t, "150"),
            ("sparse_infill_speed", lambda t: "sparse infill" in t, "200"),
            ("top_surface_speed", lambda t: "top surface" in t, "120"),
            ("small_perimeter_speed",
             lambda t: "small perimeter" in t and "threshold" not in t,
             "50"),
        ]
        for tag, matcher, val in sets:
            ok, old, new = set_row(session, matcher, val, tag)
            print(f"{LOG} {tag} {old!r}->{new!r} ok={ok}")
            res[tag] = (ok, old, new)
            time.sleep(1.5)
        ok, old, new = set_small_threshold(session, "10")
        print(f"{LOG} small_perimeter_threshold {old!r}->{new!r} ok={ok}")
        res["small_perimeter_threshold"] = (ok, old, new)
        time.sleep(2.5)
        ui_ok = all(v[0] for v in res.values())
        results["6 项其他层速度写入"] = (
            "PASS (" + ", ".join(f"{k}={v[2]}" for k, v in res.items())
            + ")" if ui_ok else
            "FAIL (" + ", ".join(f"{k}={v[0]}/{v[2]}"
                                 for k, v in res.items()) + ")")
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
            print(f"{LOG} combo echo="
                  f"{ {k: a1['echo'].get(k) for k in ('outer_wall_speed', 'inner_wall_speed', 'sparse_infill_speed', 'top_surface_speed', 'small_perimeter_threshold', 'small_perimeter_speed')} }")
            print(f"{LOG} combo fstats="
                  f"{ {t: (v['max_f'], v['dom_f'], round(v['dom_frac'], 2)) for t, v in a1['fstats'].items()} }")
            lens = sorted(x[1] for x in a1["small_chains"])
            print(f"{LOG} combo small chains n={len(lens)} "
                  f"min={lens[0] if lens else None} "
                  f"max={lens[-1] if lens else None}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(a1['echo']) if a1 else 0} keys, "
            f"layers={a1['nlayers'] if a1 else 0})"
            if sliced1 and ok1 and a1 and a1["echo"] and a1["nlayers"]
            else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        want = {"outer_wall_speed": "100", "inner_wall_speed": "150",
                "sparse_infill_speed": "200", "top_surface_speed": "120",
                "small_perimeter_threshold": "10",
                "small_perimeter_speed": "50"}
        echo_bad = {k: a1["echo"].get(k) for k, v in want.items()
                    if first_val(a1["echo"].get(k)).lower().rstrip("%") != v}
        results["G-code 回读 6 项其他层速度"] = (
            f"PASS (echo={ {k: a1['echo'].get(k) for k in want} })"
            if not echo_bad else f"FAIL (bad={echo_bad})")

        def max_f(a, t):
            return a["fstats"].get(t, {}).get("max_f")

        def len_at(a, t, f):
            st = a["fstats"].get(t, {})
            return st.get("len_at_max", 0.0) if st.get("max_f") == f else 0.0

        targets = (("Outer wall", 6000), ("Inner wall", 9000),
                   ("Top surface", 7200))
        ok_target = True
        parts = []
        for t, f in targets:
            mf = max_f(a1, t)
            ln = len_at(a1, t, f)
            parts.append(f"{t} maxF={mf} len@F={ln:.0f}")
            if mf is None or abs(mf - f) > 5 or ln < 200:
                ok_target = False
        results["外墙/内墙/顶面F达到6000/9000/7200"] = (
            "PASS (" + ", ".join(parts) + ")"
            if ok_target else "FAIL (" + ", ".join(parts) + ")")

        sp_max = max_f(a1, "Sparse infill")
        sp_dom = a1["fstats"].get("Sparse infill", {}).get("dom_f")
        base_sp_max = max_f(a0, "Sparse infill")
        sp_ok = (sp_max is not None and abs(sp_max - 9024) <= 5
                 and sp_dom == sp_max and base_sp_max == sp_max)
        results["稀疏填充受容积限速实际F≈9024"] = (
            f"PASS (combo max/dom={sp_max}/{sp_dom}, "
            f"baseline max={base_sp_max}, echo sparse_infill_speed="
            f"{first_val(a1['echo'].get('sparse_infill_speed'))})"
            if sp_ok else
            f"FAIL (combo max/dom={sp_max}/{sp_dom}, "
            f"baseline max={base_sp_max})")

        # small perimeter chains: radius <=10mm (perimeter <= 2*pi*10)
        sc = a1["small_chains"]
        lens = sorted(x[1] for x in sc)
        cap = 2.0 * math.pi * 10.0
        small_ok = (len(lens) >= 100 and lens[-1] <= cap + 0.2
                    and lens[-1] > 20.0)
        results["等效半径≤10mm的loop使用F3000"] = (
            f"PASS (chains={len(lens)}, len {lens[0]:.2f}–{lens[-1]:.2f}mm "
            f"≤2π×10={cap:.2f}mm)"
            if small_ok else
            f"FAIL (chains={len(lens)}, min/max="
            f"{(lens[0] if lens else None)}/"
            f"{(lens[-1] if lens else None)}, cap={cap:.2f})")

        # other features dominant F unchanged
        other_types = ("Overhang wall", "Internal solid infill", "Gap infill",
                       "Bridge", "Internal Bridge")
        diffs = {}
        for t in other_types:
            d0 = a0["fstats"].get(t, {}).get("dom_f")
            d1 = a1["fstats"].get(t, {}).get("dom_f")
            if d0 is None or d0 != d1:
                diffs[t] = (d0, d1)
        echo_keep = ("travel_speed", "internal_solid_infill_speed",
                     "gap_infill_speed", "bridge_speed",
                     "internal_bridge_speed")
        cfg_diffs = {k: (a0["echo"].get(k), a1["echo"].get(k))
                     for k in echo_keep
                     if a0["echo"].get(k) != a1["echo"].get(k)}
        results["其他特征F不变"] = (
            "PASS (" + ", ".join(
                f"{t}={a1['fstats'].get(t, {}).get('dom_f')}"
                for t in other_types) + ")"
            if not diffs and not cfg_diffs else
            f"FAIL (dom_diffs={diffs}, cfg_diffs={cfg_diffs})")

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
            f"layers={a0['nlayers']}->{a1['nlayers']})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
