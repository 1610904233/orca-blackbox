#!/usr/bin/env python3
# m8x_272_overhang_tier_bridge_combo.py — 飞书基线 #272（工艺参数组合, P0）
# feishu: baseline#272
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 欧特克FDM测试；
#       默认基准切片；设 enable_overhang_speed=1 / overhang_1_4_speed=40 /
#       2_4=30 / 3_4=20 / 4_4=10 / totally=5 / bridge_speed=30 后重新切片。
# 预期（用户 12-16 依 2.4.2 参考 G-code 更新）:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、悬垂墙 F 按实际生效档位输出：100% 档 5mm/s→F300，其余档受
#          层冷却/最低速度约束为 6mm/s→F360。
#       3、桥接 F≈1800（30mm/s），内部桥接按默认 150% 比例联动为
#          F≈2700；其余非悬垂特征主速度不变（外墙 F9742 等）。
#
# 实测口径（12-16，2.5.0 与用户 2.4.2 参考 272.gcode 一致）：
#   - 预设默认 detect_overhang_wall=1 / enable_overhang_speed=1；
#     悬垂分档默认 0/50/30/10/10，组合改 1_4 0→40、2_4 50→30、
#     3_4 30→20、4_4 10 不变、totally 10→5；bridge_speed 50→30，
#     internal_bridge_speed 保持 150%；
#   - Speed 页签 Overhang speed 组无百分比标签可 OCR，五个窄 Edit 按
#     y 顺序（1_4→4_4→totally）定位；Bridge speed 行按 OCR 行内星号
#     （bridge 且排除 internal/overhang）定位最近的 Edit；
#   - 悬垂墙分档在默认层冷却（8s/20mm/s）下被压低：F300 1019 条
#     (1593.4mm) + F360 84 条(8.4mm)，其中 F360 全部是 ≤0.5mm 短段，
#     统计时不能按长段过滤；2.4.2 参考同为 1019/84 条；
#   - Bridge 全部 F1800（30mm/s×60，8062.3mm）；Internal Bridge 因
#     150% 相对比例联动由 F4500 变 F2700；其余主特征众数 F 不变：
#     Outer wall 9742 / Inner wall 9024 / Sparse infill 9024 /
#     Top surface 9724 / Bottom surface 6300 / Internal solid infill 9728；
#   - 判据：9 项头部回读 + 悬垂墙 F 集合 {300,360} + 桥接/内部桥接 F +
#     非悬垂主特征众数 F 不变 + 模型外形尺寸不变。
#
# 录像: artifacts/shots/m8x_272_overhang_tier_bridge_combo/m8x_272_overhang_tier_bridge_combo_run.mp4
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

LOG = "[m8x272]"
KEYS = ("detect_overhang_wall", "enable_overhang_speed",
        "overhang_1_4_speed", "overhang_2_4_speed", "overhang_3_4_speed",
        "overhang_4_4_speed", "overhang_totally_speed", "bridge_speed",
        "internal_bridge_speed", "outer_wall_speed", "inner_wall_speed",
        "sparse_infill_speed", "top_surface_speed",
        "internal_solid_infill_speed", "gap_infill_speed",
        "slow_down_layer_time", "slow_down_min_speed",
        "slow_down_for_layer_cooling")
OCR_BUDGET = 220
_ocr_used = [0]


def first_val(v):
    return str(v or "").split(",")[0].strip()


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
                                  f=round(f_now or 0)))
        x, y = nx, ny
    return echo, layers


def type_f_stats(layers):
    """Per-type F histogram (counts and length-weighted, all extrusion moves)."""
    counts = defaultdict(Counter)
    lens = defaultdict(lambda: defaultdict(float))
    for segs in layers.values():
        for s in segs:
            if s["t"] == "TRAVEL" or s["l"] <= 1e-9:
                continue
            counts[s["t"]][s["f"]] += 1
            lens[s["t"]][s["f"]] += s["l"]
    out = {}
    for t in counts:
        ln = lens[t]
        total = sum(ln.values())
        dom_f, dom_len = max(ln.items(), key=lambda kv: kv[1])
        out[t] = dict(max_f=max(ln), dom_f=dom_f,
                      dom_frac=(dom_len / total if total else 0.0),
                      len_at_max=ln[max(ln)], len_at_dom=dom_len,
                      lens=dict(ln), counts=dict(counts[t]), total=total)
    return out


def analyze(txt):
    echo, layers = parse_gcode(txt)
    fstats = type_f_stats(layers)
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
                obox=obox, fstats=fstats)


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


def find_row(session, matcher, max_down=40):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = speed_viewport(session)
    if not vp:
        print(f"{LOG} no viewport")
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


def collect_overhang_edits(session):
    """(group_y, [(y, rect, hwnd)]) for the five speed rows below the
    'Overhang speed' group title (checkbox rows have no Edit)."""
    from harness import process_panel as pp
    rect, gy, txt = find_row(session, lambda t: "overhang speed" in t)
    if not gy:
        return None, []
    out = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "Edit" or not pp.user32.IsWindowVisible(h):
            continue
        w = r[2] - r[0]
        hh = r[3] - r[1]
        if not (40 <= w <= 60 and 12 <= hh <= 26):
            continue
        if not (180 <= lx <= 380):
            continue
        if ly <= gy + 8:
            continue
        out.append((ly, r, h))
    out.sort(key=lambda t: t[0])
    out = out[:5]
    print(f"{LOG} overhang group y={gy} txt={txt!r} edits={len(out)} "
          f"ys={[round(t[0]) for t in out]}")
    return gy, out


def set_overhang_speeds(session, values):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    ok_all = True
    got = {}
    for idx, val in enumerate(values):
        ok = False
        old = new = None
        for _attempt in range(2):
            gy, edits = collect_overhang_edits(session)
            if not edits or len(edits) < len(values):
                continue
            y_row, r, h = edits[idx]
            old = mdu.edit_value(h)
            new = pp.real_edit_set(session, r, h, val)
            pp.neutralize_focus(session)
            ok = bool(new and new.startswith(val))
            if ok:
                break
            time.sleep(1.0)
        print(f"{LOG} overhang speed[{idx}] {old!r} -> {new!r} ok={ok}")
        got[idx] = (ok, old, new)
        ok_all = ok_all and ok
        time.sleep(1.0)
    return ok_all, got


def set_row(session, matcher, value, tag):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    rect, y_row, txt = find_row(session, matcher)
    print(f"{LOG} {tag} row {txt!r} rect={rect} y={y_row}")
    if not y_row:
        return False, None, None
    f = pp.frect(session)
    best = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "Edit" or not pp.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        if not (40 <= w <= 140 and 12 <= hh <= 26):
            continue
        cy = (r[1] + r[3]) // 2 - f[1]
        if abs(cy - y_row) <= 30 and 180 <= lx <= 340:
            if best is None or abs(cy - y_row) < best[0]:
                best = (abs(cy - y_row), r, h)
    if not best:
        print(f"{LOG} {tag} no edit near y={y_row}")
        return False, None, None
    r, h = best[1], best[2]
    old = mdu.edit_value(h)
    new = pp.real_edit_set(session, r, h, value)
    pp.neutralize_focus(session)
    return bool(new and new.startswith(value)), old, new


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from m2_slice_chain import wait_slicing_done
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    g0 = Path(args.datadir).parent / "m8x_272_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_272_g1.gcode"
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
            print(f"{LOG} baseline echo="
                  f"{ {k: first_val(a0['echo'].get(k)) for k in ('detect_overhang_wall', 'enable_overhang_speed', 'overhang_1_4_speed', 'overhang_2_4_speed', 'overhang_3_4_speed', 'overhang_4_4_speed', 'overhang_totally_speed', 'bridge_speed', 'internal_bridge_speed')} }")
            for t in ("Overhang wall", "Bridge", "Internal Bridge"):
                st = a0["fstats"].get(t, {})
                print(f"{LOG} baseline {t}: Fs={sorted(st.get('lens', {}))} "
                      f"dom={st.get('dom_f')} total={st.get('total', 0):.1f}")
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

        ok_ov, got = set_overhang_speeds(
            session, ["40", "30", "20", "10", "5"])
        print(f"{LOG} overhang speeds ok={ok_ov} got={got}")
        ok_br, old_br, new_br = set_row(
            session,
            lambda t: ("bridge" in t and "internal" not in t
                       and "overhang" not in t),
            "30", "bridge_speed")
        print(f"{LOG} bridge_speed {old_br!r}->{new_br!r} ok={ok_br}")
        time.sleep(2.5)
        ui_ok = ok_ov and ok_br
        results["悬垂5档+桥接速度写入"] = (
            "PASS (" + ", ".join(
                f"ov{i}={got[i][2]}" for i in range(5))
            + f", bridge={new_br})" if ui_ok else
            "FAIL (" + ", ".join(f"ov{i}={got[i][0]}/{got[i][2]}"
                                 for i in range(5))
            + f", bridge={ok_br}/{new_br})")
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
                  f"{ {k: first_val(a1['echo'].get(k)) for k in ('detect_overhang_wall', 'enable_overhang_speed', 'overhang_1_4_speed', 'overhang_2_4_speed', 'overhang_3_4_speed', 'overhang_4_4_speed', 'overhang_totally_speed', 'bridge_speed', 'internal_bridge_speed')} }")
            for t in ("Overhang wall", "Bridge", "Internal Bridge"):
                st = a1["fstats"].get(t, {})
                print(f"{LOG} combo {t}: Fs={sorted(st.get('lens', {}))} "
                      f"counts={ {k: st.get('counts', {}).get(k) for k in sorted(st.get('lens', {}))} } "
                      f"lens={ {k: round(v, 1) for k, v in sorted(st.get('lens', {}).items())} }")
            print(f"{LOG} combo dominants="
                  f"{ {t: a1['fstats'].get(t, {}).get('dom_f') for t in ('Outer wall', 'Inner wall', 'Sparse infill', 'Top surface', 'Bottom surface', 'Internal solid infill')} }")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(a1['echo']) if a1 else 0} keys, "
            f"layers={a1['nlayers'] if a1 else 0})"
            if sliced1 and ok1 and a1 and a1["echo"] and a1["nlayers"]
            else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        want = {"detect_overhang_wall": "1", "enable_overhang_speed": "1",
                "overhang_1_4_speed": "40", "overhang_2_4_speed": "30",
                "overhang_3_4_speed": "20", "overhang_4_4_speed": "10",
                "overhang_totally_speed": "5", "bridge_speed": "30",
                "internal_bridge_speed": "150%"}
        echo_bad = {k: first_val(a1["echo"].get(k)) for k, v in want.items()
                    if first_val(a1["echo"].get(k)).lower().rstrip("%")
                    != v.lower().rstrip("%")}
        results["G-code 回读悬垂5档+桥接参数"] = (
            f"PASS (echo={ {k: first_val(a1['echo'].get(k)) for k in want} })"
            if not echo_bad else f"FAIL (bad={echo_bad})")

        oh = a1["fstats"].get("Overhang wall", {})
        oh_counts = oh.get("counts", {})
        oh_lens = oh.get("lens", {})
        oh_ok = (set(oh_counts) == {300, 360}
                 and oh_counts.get(300, 0) > 0 and oh_counts.get(360, 0) > 0
                 and oh_lens.get(300, 0) > 1000 and oh_lens.get(360, 0) > 0
                 and oh.get("dom_f") == 300)
        results["悬垂墙F档位（300/360）"] = (
            f"PASS (Fs={sorted(oh_counts)}, counts={ {k: oh_counts[k] for k in sorted(oh_counts)} }, "
            f"lens={ {k: round(oh_lens[k], 1) for k in sorted(oh_lens)} })"
            if oh_ok else
            f"FAIL (Fs={sorted(oh_counts)}, counts={oh_counts})")
        results["基准悬垂墙F600"] = (
            f"PASS (Fs={sorted(a0['fstats'].get('Overhang wall', {}).get('counts', {}))})"
            if set(a0["fstats"].get("Overhang wall", {}).get("counts", {}))
            == {600} else
            f"FAIL (Fs={sorted(a0['fstats'].get('Overhang wall', {}).get('counts', {}))})")

        br0 = a0["fstats"].get("Bridge", {})
        br1 = a1["fstats"].get("Bridge", {})
        br_ok = (set(br1.get("lens", {})) == {1800}
                 and br1.get("dom_f") == 1800
                 and br0.get("dom_f") == 3000)
        results["桥接F≈1800（30mm/s）"] = (
            f"PASS (Bridge {sorted(br0.get('lens', {}))}->"
            f"{sorted(br1.get('lens', {}))}, len@1800="
            f"{br1.get('lens', {}).get(1800, 0):.1f}mm)"
            if br_ok else
            f"FAIL (base={sorted(br0.get('lens', {}))}, "
            f"combo={sorted(br1.get('lens', {}))})")

        ib0 = a0["fstats"].get("Internal Bridge", {})
        ib1 = a1["fstats"].get("Internal Bridge", {})
        ib_ok = (set(ib1.get("lens", {})) == {2700}
                 and ib1.get("dom_f") == 2700
                 and ib0.get("dom_f") == 4500
                 and first_val(a1["echo"].get("internal_bridge_speed")) == "150%")
        results["内部桥接按150%联动F≈2700"] = (
            f"PASS (Internal Bridge {sorted(ib0.get('lens', {}))}->"
            f"{sorted(ib1.get('lens', {}))}, echo internal_bridge_speed="
            f"{first_val(a1['echo'].get('internal_bridge_speed'))!r})"
            if ib_ok else
            f"FAIL (base={sorted(ib0.get('lens', {}))}, "
            f"combo={sorted(ib1.get('lens', {}))}, echo="
            f"{a1['echo'].get('internal_bridge_speed')!r})")

        main_types = ("Outer wall", "Inner wall", "Sparse infill",
                      "Top surface", "Bottom surface",
                      "Internal solid infill")
        dom_diffs = {}
        for t in main_types:
            d0 = a0["fstats"].get(t, {}).get("dom_f")
            d1 = a1["fstats"].get(t, {}).get("dom_f")
            if d0 is None or d0 != d1:
                dom_diffs[t] = (d0, d1)
        outer_dom = a1["fstats"].get("Outer wall", {}).get("dom_f")
        results["非悬垂特征主速度不变（外墙9742等）"] = (
            "PASS (" + ", ".join(
                f"{t}={a1['fstats'].get(t, {}).get('dom_f')}"
                for t in main_types) + ")"
            if not dom_diffs and outer_dom == 9742 else
            f"FAIL (diffs={dom_diffs}, outer={outer_dom})")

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
