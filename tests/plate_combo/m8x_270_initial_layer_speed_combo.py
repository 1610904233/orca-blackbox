#!/usr/bin/env python3
# m8x_270_initial_layer_speed_combo.py — 飞书基线 #270（工艺参数组合, P0）
# feishu: baseline#270
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加标准模型 > 立方体；
#       默认基准切片；设 initial_layer_speed=30 /
#       initial_layer_infill_speed=40 / initial_layer_travel_speed=150
#       后重新切片。
# 预期: 组合写入正确、切片成功；首层外墙/内墙 F≈1800，填充 F≈2400，
#       空驶 F≈9000；第 2 层起恢复其他层速度，模型路径不变。
#
# 实测口径（12-16）：
#   - 模型 = Add Primitive > Cube（27×27×27mm，136 层）；
#     预设默认 initial_layer_speed=50,50 / initial_layer_infill_speed=
#     105,105 / initial_layer_travel_speed=100%,100%；
#   - Speed 页 UI：首层三行是 'First layer 50 mm/s'、'First layer infill
#     105 mm/s'、'Initial layer travel 100% mm/s or %'；数值 Edit 在
#     local x≈208（比常规选项列更靠左），travel 标签换行使 Edit 中心比
#     OCR 行低 ~18px；Speed 页可视面板高度 359（用 speed_viewport 兜底）；
#   - 组合 echo：initial_layer_speed=30,50 / initial_layer_infill_speed=
#     40,105 / initial_layer_travel_speed=150,100%（UI 只改第一项，其余
#     保持原值）；
#   - 首层 F（z=0.25）：外墙/内墙 1800（30mm/s×60），Bottom surface 填充
#     2400（40mm/s×60），空驶主 F=9000（150mm/s×60，长度占比 99%）；
#   - 第 2 层起（z=0.45）外墙 9742 / 内墙 9024 / 内部实心 9720 / 空驶
#     30000 与基线一致；全模型几何路径签名 0 层变化（仅 F 改变）。
#
# 录像: artifacts/shots/m8x_270_initial_layer_speed_combo/m8x_270_initial_layer_speed_combo_run.mp4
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

LOG = "[m8x270]"
KEYS = ("initial_layer_speed", "initial_layer_infill_speed",
        "initial_layer_travel_speed", "outer_wall_speed", "inner_wall_speed",
        "sparse_infill_speed", "top_surface_speed", "travel_speed",
        "initial_layer_line_width", "initial_layer_print_height",
        "layer_height", "wall_loops", "sparse_infill_density")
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
                                  t=cur_type if ext else "TRAVEL",
                                  f=f_now))
        x, y = nx, ny
    return echo, layers


def dominant_f(segs, types, min_len=0.5):
    c = Counter()
    for s in segs:
        if s["t"] in types and s["l"] >= min_len:
            c[round(s["f"] or 0)] += s["l"]
    tot = sum(c.values())
    if not c:
        return None, 0.0
    f, ln = c.most_common(1)[0]
    return f, (ln / tot if tot else 0.0)


def f_stats(segs):
    ext_len = defaultdict(float)
    trv_len = defaultdict(float)
    for s in segs:
        f = round(s["f"] or 0)
        if s["t"] == "TRAVEL":
            trv_len[f] += s["l"]
        else:
            ext_len[(s["t"], f)] += s["l"]
    top_ext = sorted(((t, f, round(l, 1)) for (t, f), l in ext_len.items()),
                     key=lambda q: -q[2])[:10]
    top_trv = sorted(((f, round(l, 1)) for f, l in trv_len.items()),
                     key=lambda q: -q[1])[:6]
    return dict(ext=top_ext, travel=top_trv)


def geom_sig(layers):
    """Layer path geometry ignoring speeds (type + XY endpoints)."""
    out = {}
    for z, segs in layers.items():
        out[round(z, 3)] = tuple(
            (s["t"], round(s["x0"], 3), round(s["y0"], 3),
             round(s["x"], 3), round(s["y"], 3))
            for s in segs if s["l"] > 0.5)
    return out


def speed_sig(layers, zmin=0.45):
    """Non-first-layer extrusion speed signature + per-layer dominant travel
    speed. The first few entry travel moves of z=0.45 inherit the preceding
    first-layer F until the first speed change, so travel is compared by
    length-dominant F (min_len 0.5mm) rather than exact sequence."""
    ext = {}
    trv = {}
    for z, segs in layers.items():
        if z < zmin - 1e-6:
            continue
        zz = round(z, 3)
        ext[zz] = tuple(
            (s["t"], round(s["f"] or 0), round(s["l"], 3))
            for s in segs if s["t"] != "TRAVEL" and s["l"] > 0.1)
        f, frac = dominant_f(segs, {"TRAVEL"}, min_len=0.5)
        trv[zz] = (f, round(frac, 2))
    return dict(ext=ext, trv=trv)


def first_layer_z(layers):
    for z in sorted(layers):
        if any(s["t"] in ("Outer wall", "Inner wall", "Bottom surface",
                          "Internal solid infill", "Top surface")
               for s in layers[z]):
            return z
    return None


def analyze(txt):
    echo, layers = parse_gcode(txt)
    zs = sorted(layers)
    fz = first_layer_z(layers)
    second_z = None
    if fz is not None:
        for z in zs:
            if z > fz + 1e-6 and any(
                    s["t"] == "Outer wall" for s in layers[z]):
                second_z = z
                break
    first = layers.get(fz, [])
    second = layers.get(second_z, [])
    return dict(echo=echo, nlayers=len(layers), zmax=max(zs) if zs else 0,
                first_z=fz, second_z=second_z,
                first_stats=f_stats(first),
                first_outer=dominant_f(first, {"Outer wall"}),
                first_inner=dominant_f(first, {"Inner wall"}),
                first_infill=dominant_f(first, {"Bottom surface"}),
                first_travel=dominant_f(first, {"TRAVEL"}),
                second_stats=f_stats(second),
                second_outer=dominant_f(second, {"Outer wall"}),
                second_inner=dominant_f(second, {"Inner wall"}),
                second_solid=dominant_f(second, {"Internal solid infill"}),
                second_travel=dominant_f(second, {"TRAVEL"}),
                geom=geom_sig(layers),
                speeds=speed_sig(layers))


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


def top_row(session, matcher):
    from harness import process_panel as pp
    pp.neutralize_focus(session)
    vp = speed_viewport(session)
    if vp:
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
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
    print(f"{LOG} top_row miss; words="
          f"{[(w, x, y) for w, x, y, ww, hh in words]}")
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


def set_speed_row(session, matcher, value):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    rect, y_row, txt = top_row(session, matcher)
    print(f"{LOG} row {txt!r} rect={rect} y={y_row}")
    if not y_row:
        return False, None, None
    r, h = edit_near_row(session, y_row)
    if not h:
        print(f"{LOG} no edit near y={y_row}")
        return False, None, None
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
    g0 = Path(args.datadir).parent / "m8x_270_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_270_g1.gcode"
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
                  f"first_z={a0['first_z']} second_z={a0['second_z']}")
            print(f"{LOG} baseline first_stats={a0['first_stats']}")
        results["基准切片+导出"] = (
            f"PASS (echo={len(a0['echo']) if a0 else 0} keys, "
            f"layers={a0['nlayers'] if a0 else 0})"
            if sliced0 and ok0 and a0 and a0["echo"] and a0["nlayers"]
            else "FAIL")
        if not results["基准切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        ok_page = False
        try:
            import m8x_266_wall_loops_thin_wall_combo as c266
            ok_page = c266.open_strength_page(session)
        except Exception as ex:
            print(f"{LOG} open_strength err={ex!r}")
        ok_speed = open_speed_page(session)
        results["Speed 参数页"] = (
            "PASS" if (ok_page and ok_speed) else
            f"FAIL (adv={ok_page}, speed={ok_speed})")
        if not ok_speed:
            return m7.m7_verdict(results)

        ok_ls, old_ls, new_ls = set_speed_row(
            session, lambda t: "first layer" in t and "infill" not in t
            and "travel" not in t, "30")
        print(f"{LOG} initial_layer_speed {old_ls!r}->{new_ls!r} "
              f"ok={ok_ls}")
        time.sleep(1.5)
        ok_is, old_is, new_is = set_speed_row(
            session, lambda t: "first layer infill" in t, "40")
        print(f"{LOG} initial_layer_infill_speed {old_is!r}->{new_is!r} "
              f"ok={ok_is}")
        time.sleep(1.5)
        ok_lt, old_lt, new_lt = set_speed_row(
            session, lambda t: "initial layer travel" in t
            or "first layer travel" in t, "150")
        print(f"{LOG} initial_layer_travel_speed {old_lt!r}->{new_lt!r} "
              f"ok={ok_lt}")
        time.sleep(2.5)
        ui_ok = all((ok_ls, ok_is, ok_lt))
        results["3 项首层速度写入"] = (
            f"PASS (speed={new_ls}, infill={new_is}, travel={new_lt})"
            if ui_ok else
            f"FAIL (speed={ok_ls}/{new_ls}, infill={ok_is}/{new_is}, "
            f"travel={ok_lt}/{new_lt})")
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
                  f"first_z={a1['first_z']} second_z={a1['second_z']}")
            print(f"{LOG} combo first_stats={a1['first_stats']}")
            print(f"{LOG} combo second_stats={a1['second_stats']}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(a1['echo']) if a1 else 0} keys, "
            f"layers={a1['nlayers'] if a1 else 0})"
            if sliced1 and ok1 and a1 and a1["echo"] and a1["nlayers"]
            else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        def first_val(v):
            return str(v or "").split(",")[0].strip()

        want = {"initial_layer_speed": "30",
                "initial_layer_infill_speed": "40",
                "initial_layer_travel_speed": "150"}
        echo_ok = all(
            first_val(a1["echo"].get(k)).lower().rstrip("%") == v
            for k, v in want.items())
        results["G-code 回读 3 项首层速度"] = (
            f"PASS (echo={ {k: a1['echo'].get(k) for k in want} })"
            if echo_ok else
            f"FAIL (echo={ {k: a1['echo'].get(k) for k in want} })")

        fo, _ = a1["first_outer"]
        fi, _ = a1["first_inner"]
        ff, _ = a1["first_infill"]
        ft, ft_frac = a1["first_travel"]
        walls_ok = (fo is not None and fi is not None
                    and abs(fo - 1800) <= 5 and abs(fi - 1800) <= 5)
        results["首层外墙/内墙F≈1800"] = (
            f"PASS (outer={fo}, inner={fi})"
            if walls_ok else f"FAIL (outer={fo}, inner={fi})")
        results["首层填充F≈2400"] = (
            f"PASS (Bottom surface F={ff})"
            if ff is not None and abs(ff - 2400) <= 5
            else f"FAIL (F={ff})")
        results["首层空驶F≈9000"] = (
            f"PASS (travel F={ft}, len_frac={ft_frac:.2f})"
            if ft is not None and abs(ft - 9000) <= 5 and ft_frac >= 0.9
            else f"FAIL (travel F={ft}, frac={ft_frac:.2f})")

        # layer 2 onwards: speeds and paths restored/unchanged
        s0, s1 = a0["second_stats"], a1["second_stats"]
        dom0 = (a0["second_outer"], a0["second_inner"],
                a0["second_solid"], a0["second_travel"])
        dom1 = (a1["second_outer"], a1["second_inner"],
                a1["second_solid"], a1["second_travel"])
        restored = (dom0 == dom1
                    and all(v[0] is not None for v in dom1))
        results["第2层起恢复其他层速度"] = (
            f"PASS (z={a1['second_z']} outer={dom1[0][0]} "
            f"inner={dom1[1][0]} solid={dom1[2][0]} "
            f"travel={dom1[3][0]})"
            if restored else
            f"FAIL (base={dom0}, combo={dom1}, stats0={s0}, stats1={s1})")
        sp0, sp1 = a0["speeds"], a1["speeds"]
        changed_ext = [z for z in sorted(set(sp0["ext"]) | set(sp1["ext"]))
                       if sp0["ext"].get(z) != sp1["ext"].get(z)]
        changed_trv = [z for z in sorted(set(sp0["trv"]) | set(sp1["trv"]))
                       if sp0["trv"].get(z) != sp1["trv"].get(z)]
        results["第2层起速度签名不变"] = (
            f"PASS (non-first layers={len(sp1['ext'])}, "
            f"ext_changed=0, travel_changed=0)"
            if not changed_ext and not changed_trv else
            f"FAIL (ext_changed={changed_ext[:6]}, "
            f"travel_changed={changed_trv[:6]})")
        g0s, g1s = a0["geom"], a1["geom"]
        changed_geom = [z for z in sorted(set(g0s) | set(g1s))
                        if g0s.get(z) != g1s.get(z)]
        results["模型路径不变（几何签名一致）"] = (
            f"PASS (layers={len(g1s)}, changed=0)"
            if not changed_geom else
            f"FAIL (changed={changed_geom[:8]})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
