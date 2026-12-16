#!/usr/bin/env python3
# m8x_274_acceleration_feature_combo.py — 飞书基线 #274（工艺参数组合, P0）
# feishu: baseline#274
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 小船(3DBenchy)；
#       默认基准切片；设 default_acceleration=3000 /
#       initial_layer_acceleration=500 / outer_wall_acceleration=2000 /
#       inner_wall_acceleration=4000 / sparse_infill_acceleration=5000 /
#       travel_acceleration=8000 后重新切片。
# 预期（用户 12-16 依 2.4.2 参考 G-code 更新）:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、首层、外墙、内墙、稀疏填充、空驶加速度分别匹配
#          500/2000/4000/5000/8000（均未超机器上限）。
#       3、刀路与挤出F不变；内部实心/缝隙填充随默认加速度为3000，
#          桥接/内部桥接/悬垂墙按50%联动为1000，顶面保持2000。
#
# 实测口径（12-16，最新包 orca250_1215_adb6e40，与用户 2.4.2 参考
#           274.gcode 完全一致）：
#   - 模型 = Add Handy models > 3DBenchy；Speed 页 Acceleration 组据
#     OCR 行值定位：Normal printing 10000 / Outer wall 5000 /
#     Inner wall 10000 / Sparse infill 100% / First layer 500 /
#     Travel 10000；percent-or-absolute 字段（Sparse infill 100%）输入
#     5000 后存为绝对值 5000；
#   - 组合 echo（首挤出机）: default=3000 / initial_layer=500 /
#     outer_wall=2000 / inner_wall=4000 / sparse_infill=5000 /
#     travel=8000；非目标 bridge=50% / internal_solid=100% /
#     top_surface=2000 不变；
#   - G-code 实际 SET_VELOCITY_LIMIT ACCEL：首层挤出 500；外墙 2000；
#     内墙 4000；稀疏填充 5000；空驶主加速度 8000（约 99% 长度，
#     首层空驶同为 8000）；少量换缝空驶恒为 250（626 次/298.3mm，
#     基线与 2.4.2 一致，属固定特例）；
#   - 联动特征：内部实心填充/缝隙填充 10000→3000（100%×默认）；
#     桥接/内部桥接/悬垂墙 2500→1000（50%×外墙 5000→2000）；
#     顶面保持 2000；Custom 起始挤出保持 10000；
#   - 请求最大 8000 < 机器最大加速度 20000，未触发裁剪；
#   - 刀路/挤出核验：模型 bbox、层数、zmax 逐位一致；总挤出长度波动
#     ≤0.5%、总空驶长度波动 ≤2%（3DBenchy 切片对内部实心填充存在
#     非确定性微差，本用例按总长/外形 + 各特征主导 F 不变判定）。
#
# 录像: artifacts/shots/m8x_274_acceleration_feature_combo/m8x_274_acceleration_feature_combo_run.mp4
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

LOG = "[m8x274]"
KEYS = ("default_acceleration", "initial_layer_acceleration",
        "outer_wall_acceleration", "inner_wall_acceleration",
        "bridge_acceleration", "sparse_infill_acceleration",
        "internal_solid_infill_acceleration", "top_surface_acceleration",
        "travel_acceleration", "initial_layer_travel_acceleration",
        "bridge_speed", "internal_bridge_speed", "outer_wall_speed",
        "inner_wall_speed", "sparse_infill_speed", "travel_speed")
OCR_BUDGET = 280
_ocr_used = [0]


def first_val(v):
    return str(v or "").split(",")[0].strip()


def parse_echo(txt):
    out = {}
    for line in txt.splitlines():
        s = line.strip()
        for k in KEYS:
            pref = f"; {k} = "
            if s.startswith(pref):
                out[k] = s[len(pref):].strip()
    return out


def parse_accel_gcode(txt):
    echo = parse_echo(txt)
    moves = []
    limits = Counter()
    cur_z = 0.0
    cur_type = None
    accel = None
    x = y = None
    f_now = None
    zs = set()
    for raw in txt.splitlines():
        s = raw.strip()
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            continue
        if s.startswith(";Z:"):
            try:
                cur_z = float(s[3:])
            except ValueError:
                pass
            zs.add(cur_z)
            continue
        m = re.search(r"SET_VELOCITY_LIMIT ACCEL=(\d+)"
                      r"\s+ACCEL_TO_DECEL=(\d+)", s)
        if m:
            accel = int(m.group(1))
            limits[(int(m.group(1)), int(m.group(2)))] += 1
            continue
        m = re.match(r"M204\s+S(\d+)", s)
        if m:
            accel = int(m.group(1))
            continue
        mg = re.match(r"(G0|G1|G2|G3)\b(.*)$", s)
        if not mg:
            continue
        g = mg.group(1)
        rest = mg.group(2)
        mf = re.search(r"\bF(-?[0-9.]+)", rest)
        if mf:
            f_now = float(mf.group(1))
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        mz = re.search(r"\bZ(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        mi = re.search(r"\bI(-?[0-9.]+)", rest)
        mj = re.search(r"\bJ(-?[0-9.]+)", rest)
        mp = re.search(r"\bP(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y) if x is not None else 0.0
        epos = me is not None and float(me.group(1)) > 0
        arc = g in ("G2", "G3")
        t = cur_type if epos else ("TRAVEL" if me is None else "RETRACT")
        moves.append(dict(
            z=round(cur_z, 3), t=t, acc=accel, g=g, arc=arc, l=l,
            f=round(f_now or 0), epos=epos, no_e=(me is None),
            x0=x, y0=y, x=nx, y=ny,
            zt=float(mz.group(1)) if mz else None,
            i=round(float(mi.group(1)), 4) if mi else 0.0,
            j=round(float(mj.group(1)), 4) if mj else 0.0,
            p=round(float(mp.group(1)), 4) if mp else 0.0))
        x, y = nx, ny
    fz = None
    for mv in moves:
        if (mv["epos"] and mv["l"] > 0.5
                and mv["t"] in ("Outer wall", "Inner wall")):
            fz = mv["z"]
            break
    if fz is None:
        fz = min(mv["z"] for mv in moves) if moves else 0.0
    ext = defaultdict(lambda: defaultdict(lambda: [0, 0.0]))
    trv = defaultdict(lambda: defaultdict(lambda: [0, 0.0]))
    trv_ctx = defaultdict(Counter)
    type_len = defaultdict(float)
    type_flen = defaultdict(lambda: defaultdict(float))
    bbox = [1e9, 1e9, -1e9, -1e9]
    ext_tot = 0.0
    trv_tot = 0.0
    for mv in moves:
        z = mv["z"]
        fl = "first" if abs(z - fz) < 1e-6 else "other"
        is_ext = mv["epos"] and mv["l"] > 0.5
        if is_ext:
            rec = ext[(fl, mv["t"])][mv["acc"]]
            rec[0] += 1
            rec[1] += mv["l"]
            type_len[mv["t"]] += mv["l"]
            type_flen[mv["t"]][mv["f"]] += mv["l"]
            ext_tot += mv["l"]
            if mv["t"] != "Custom" and mv["x0"] is not None:
                bbox[0] = min(bbox[0], mv["x0"], mv["x"])
                bbox[1] = min(bbox[1], mv["y0"], mv["y"])
                bbox[2] = max(bbox[2], mv["x0"], mv["x"])
                bbox[3] = max(bbox[3], mv["y0"], mv["y"])
        elif mv["no_e"] and mv["l"] > 1e-6:
            if mv["arc"]:
                continue
            rec = trv[fl][mv["acc"]]
            rec[0] += 1
            rec[1] += mv["l"]
            trv_ctx[fl][(mv["t"], mv["acc"])] += 1
            if mv["l"] > 0.5:
                trv_tot += mv["l"]
    type_dom = {t: max(fl_d.items(), key=lambda kv: kv[1])[0]
                for t, fl_d in type_flen.items() if type_len[t] > 50}
    return dict(echo=echo, ext=ext, trv=trv, trv_ctx=trv_ctx,
                limits=limits, type_len=dict(type_len),
                type_dom=type_dom, bbox=bbox,
                ext_tot=ext_tot, trv_tot=trv_tot,
                nlayers=len({mv["z"] for mv in moves}),
                zmax=max(zs) if zs else 0.0, first_z=fz)


def acc_set(ext, key):
    d = ext.get(key, {})
    return {k: (v[0], round(v[1], 1)) for k, v in sorted(d.items())}


def acc_keys(ext, key):
    return set(ext.get(key, {}).keys())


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
            print(f"{LOG} scan[{i}] {join[:130]!r}")
            last_join = join
        vp = speed_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, None, ""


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
        if not (30 <= w <= 140 and 12 <= hh <= 26):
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
    import m8x_266_wall_loops_thin_wall_combo as c266

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    g0 = Path(args.datadir).parent / "m8x_274_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_274_g1.gcode"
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
        a0 = parse_accel_gcode(txt0) if txt0 else None
        if a0:
            print(f"{LOG} baseline echo="
                  f"{ {k: first_val(a0['echo'].get(k)) for k in KEYS[:10]} }")
            print(f"{LOG} baseline first_z={a0['first_z']} "
                  f"layers={a0['nlayers']} limits="
                  f"{a0['limits'].most_common(10)}")
            print(f"{LOG} baseline geom="
                  f"bbox={[round(v, 2) for v in a0['bbox']]} "
                  f"ext={a0['ext_tot']:.1f} trv={a0['trv_tot']:.1f} "
                  f"zmax={a0['zmax']:.2f} dom={a0['type_dom']}")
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
            ok_adv = c266.open_strength_page(session)
        except Exception as ex:
            print(f"{LOG} open_strength err={ex!r}")
        ok_speed = open_speed_page(session)
        results["Speed 参数页"] = (
            "PASS" if (ok_adv and ok_speed) else
            f"FAIL (adv={ok_adv}, speed={ok_speed})")
        if not ok_speed:
            return m7.m7_verdict(results)

        settings = [
            ("default_acceleration",
             lambda t: "normal printing" in t and "10000" in t, "3000"),
            ("outer_wall_acceleration",
             lambda t: "outer wall" in t and "5000" in t, "2000"),
            ("inner_wall_acceleration",
             lambda t: "inner wall" in t and "10000" in t, "4000"),
            ("sparse_infill_acceleration",
             lambda t: "sparse infill" in t and "100%" in t, "5000"),
            ("initial_layer_acceleration",
             lambda t: ("first layer" in t and "500" in t
                        and "infill" not in t and "travel" not in t), "500"),
            ("travel_acceleration",
             lambda t: ("travel" in t and "10000" in t
                        and "first" not in t), "8000"),
        ]
        res = {}
        for tag, matcher, val in settings:
            ok, old, new = set_row(session, matcher, val, tag)
            print(f"{LOG} {tag} {old!r}->{new!r} ok={ok}")
            res[tag] = (ok, old, new)
            time.sleep(1.5)
        ui_ok = all(v[0] for v in res.values())
        results["6 项加速度写入"] = (
            "PASS (" + ", ".join(f"{k}={v[2]}" for k, v in res.items()) + ")"
            if ui_ok else
            "FAIL (" + ", ".join(f"{k}={v[0]}/{v[2]}"
                                 for k, v in res.items()) + ")")
        if not ui_ok:
            return m7.m7_verdict(results)
        time.sleep(2.5)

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
        a1 = parse_accel_gcode(txt1) if txt1 else None
        if a1:
            print(f"{LOG} combo echo="
                  f"{ {k: first_val(a1['echo'].get(k)) for k in KEYS[:10]} }")
            print(f"{LOG} combo first_z={a1['first_z']} "
                  f"layers={a1['nlayers']} limits="
                  f"{a1['limits'].most_common(12)}")
            for k in sorted(a1["ext"], key=lambda q: (q[0], str(q[1]))):
                print(f"{LOG} combo EXT {k}="
                      f"{acc_set(a1['ext'], k)}")
            for fl in ("first", "other"):
                d = a1["trv"].get(fl, {})
                print(f"{LOG} combo TRAVEL {fl}="
                      f"{ {k: (v[0], round(v[1], 1)) for k, v in sorted(d.items())} }")
            print(f"{LOG} combo geom="
                  f"bbox={[round(v, 2) for v in a1['bbox']]} "
                  f"ext={a1['ext_tot']:.1f} trv={a1['trv_tot']:.1f} "
                  f"zmax={a1['zmax']:.2f} dom={a1['type_dom']}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(a1['echo']) if a1 else 0} keys, "
            f"layers={a1['nlayers'] if a1 else 0})"
            if sliced1 and ok1 and a1 and a1["echo"] and a1["nlayers"]
            else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        want = {"default_acceleration": "3000",
                "initial_layer_acceleration": "500",
                "outer_wall_acceleration": "2000",
                "inner_wall_acceleration": "4000",
                "sparse_infill_acceleration": "5000",
                "travel_acceleration": "8000"}
        echo_bad = {k: first_val(a1["echo"].get(k)) for k, v in want.items()
                    if first_val(a1["echo"].get(k)) != v}
        keep = ("bridge_acceleration", "internal_solid_infill_acceleration",
                "top_surface_acceleration")
        keep_bad = {k: (first_val(a0["echo"].get(k)),
                        first_val(a1["echo"].get(k)))
                    for k in keep
                    if first_val(a0["echo"].get(k))
                    != first_val(a1["echo"].get(k))}
        results["G-code 回读加速度参数"] = (
            f"PASS (target={ {k: first_val(a1['echo'].get(k)) for k in want} }, "
            f"keep={ {k: first_val(a1['echo'].get(k)) for k in keep} })"
            if not echo_bad and not keep_bad else
            f"FAIL (bad={echo_bad}, keep_bad={keep_bad})")

        first_keys = [k for k in a1["ext"] if k[0] == "first"]
        first_ok = bool(first_keys) and all(
            acc_keys(a1["ext"], k) == {500} for k in first_keys)
        outer_ok = acc_keys(a1["ext"], ("other", "Outer wall")) == {2000}
        inner_ok = acc_keys(a1["ext"], ("other", "Inner wall")) == {4000}
        sparse_ok = acc_keys(a1["ext"],
                             ("other", "Sparse infill")) == {5000}
        trv_first_ok = set(a1["trv"].get("first", {})) == {8000}
        ot = a1["trv"].get("other", {})
        ot_len = {k: v[1] for k, v in ot.items()}
        ot_tot = sum(ot_len.values()) or 1.0
        ot_dom = max(ot_len.items(), key=lambda kv: kv[1])
        trv_ok = (trv_first_ok and ot_dom[0] == 8000
                  and ot_dom[1] / ot_tot >= 0.95)
        results["首层/外墙/内墙/稀疏/空驶加速度匹配设置"] = (
            f"PASS (first={sorted(acc_keys(a1['ext'], first_keys[0]))}, "
            f"outer={sorted(acc_keys(a1['ext'], ('other', 'Outer wall')))}, "
            f"inner={sorted(acc_keys(a1['ext'], ('other', 'Inner wall')))}, "
            f"sparse={sorted(acc_keys(a1['ext'], ('other', 'Sparse infill')))}, "
            f"travel_first={sorted(a1['trv'].get('first', {}))}, "
            f"travel_other_dom={ot_dom[0]} frac={ot_dom[1] / ot_tot:.3f}, "
            f"residual250={ot.get(250, [0, 0.0])[0]})"
            if (first_ok and outer_ok and inner_ok and sparse_ok
                and trv_ok) else
            f"FAIL (first_ok={first_ok}, outer={acc_set(a1['ext'], ('other', 'Outer wall'))}, "
            f"inner={acc_set(a1['ext'], ('other', 'Inner wall'))}, "
            f"sparse={acc_set(a1['ext'], ('other', 'Sparse infill'))}, "
            f"travel_first={a1['trv'].get('first')}, travel_other={ot})")

        derived = [
            (("other", "Internal solid infill"), {3000}),
            (("other", "Gap infill"), {3000}),
            (("other", "Bridge"), {1000}),
            (("other", "Internal Bridge"), {1000}),
            (("other", "Overhang wall"), {1000}),
            (("other", "Top surface"), {2000}),
        ]
        d_bad = {str(k): sorted(acc_keys(a1["ext"], k))
                 for k, want_s in derived
                 if acc_keys(a1["ext"], k) != want_s}
        d_vals = {f"{k[1]}({k[0]})": sorted(acc_keys(a1["ext"], k))
                  for k, _w in derived}
        results["联动加速度（实心/缝隙3000，桥接类1000，顶面2000）"] = (
            f"PASS ({d_vals})" if not d_bad else
            f"FAIL (bad={d_bad}, vals={d_vals})")

        w0 = a0["bbox"][2] - a0["bbox"][0]
        h0 = a0["bbox"][3] - a0["bbox"][1]
        w1 = a1["bbox"][2] - a1["bbox"][0]
        h1 = a1["bbox"][3] - a1["bbox"][1]
        ext_delta = abs(a1["ext_tot"] - a0["ext_tot"]) / max(
            a0["ext_tot"], 1.0)
        trv_delta = abs(a1["trv_tot"] - a0["trv_tot"]) / max(
            a0["trv_tot"], 1.0)
        dom_diff = {}
        for t in sorted(set(a0["type_dom"]) | set(a1["type_dom"])):
            d0 = a0["type_dom"].get(t)
            d1 = a1["type_dom"].get(t)
            if d0 is None or d0 != d1:
                dom_diff[t] = (d0, d1)
        geom_ok = (abs(w1 - w0) <= 0.1 and abs(h1 - h0) <= 0.1
                   and a1["nlayers"] == a0["nlayers"]
                   and abs(a1["zmax"] - a0["zmax"]) <= 0.01
                   and ext_delta <= 0.005 and trv_delta <= 0.02
                   and not dom_diff)
        results["刀路与挤出F不变"] = (
            f"PASS (bbox {w0:.2f}x{h0:.2f}->{w1:.2f}x{h1:.2f}, "
            f"layers={a1['nlayers']}, zmax={a1['zmax']:.2f}, "
            f"ext_delta={ext_delta:.2%}, trv_delta={trv_delta:.2%}, "
            f"domF_types={len(a1['type_dom'])} unchanged)"
            if geom_ok else
            f"FAIL (bbox {w0:.2f}x{h0:.2f}->{w1:.2f}x{h1:.2f}, "
            f"layers={a0['nlayers']}->{a1['nlayers']}, "
            f"ext_delta={ext_delta:.2%}, trv_delta={trv_delta:.2%}, "
            f"dom_diff={dom_diff})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
