#!/usr/bin/env python3
# m8x_275_jerk_feature_combo.py — 飞书基线 #275（工艺参数组合, P1）
# feishu: baseline#275
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加标准模型 > 圆柱体；
#       默认基准切片；设 default_jerk=8 / initial_layer_jerk=4 /
#       outer_wall_jerk=5 / inner_wall_jerk=6 / infill_jerk=9 /
#       travel_jerk=10 后重新切片。
# 预期（用户 12-16 依 2.4.2 参考 G-code 更新）:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、首层、外墙、内墙、填充、空驶Jerk分别生效为4/5/6/9/9
#          （空驶请求10被机器上限裁剪为9）；默认抖动8作用于缝隙填充。
#       3、按Jerk输出SQUARE_CORNER_VELOCITY限制拐角速度，直线路径与
#          挤出F不变。
#
# 实测口径（12-16，最新包 orca250_1215_adb6e40，与用户 2.4.2 参考
#           275.gcode 映射完全一致）：
#   - 模型 = Add Primitive > Cylinder（136 层，zmax 27.05）；Speed 页
#     Jerk(XY) 组位于面板底部、行落在 700..800 OCR 带之外，需滚到底后
#     对左侧面板整幅 OCR（psm6/11）定位：Default 0 / Outer wall 9 /
#     Inner wall 9 / Infill 9 / Top surface 9 / First layer 9 /
#     First layer travel 100% / Travel 12；
#   - 组合 echo（首挤出机）: default_jerk 0→8 / initial_layer_jerk 9→4 /
#     outer_wall_jerk 9→5 / inner_wall_jerk 9→6 / infill_jerk 9 /
#     travel_jerk 12→10；非目标 top_surface_jerk=9 / first_layer_travel_jerk
#     =100% 不变；machine_max_jerk_x/y=9；
#   - 基线 default_jerk=0 时 G-code 不输出 SQUARE_CORNER_VELOCITY；组合
#     后 SET_VELOCITY_LIMIT SQUARE_CORNER_VELOCITY 实际生效：
#     首层挤出 4 / 外墙 5 / 内墙 6 / 稀疏填充+内部实心 9 /
#     缝隙填充 8（default_jerk）/ 内部桥接+顶面 9 / 空驶 9；
#     空驶请求 10 被 machine_max_jerk_x/y=9 裁剪为 9（头部仍回读 10）；
#   - 136 层 bbox/zmax 逐位一致，总挤出长度与各特征主导 F 不变
#     （圆柱体切片稳定，路径/挤出 F 0 差异）。
#
# 录像: artifacts/shots/m8x_275_jerk_feature_combo/m8x_275_jerk_feature_combo_run.mp4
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

LOG = "[m8x275]"
KEYS = ("default_jerk", "initial_layer_jerk", "outer_wall_jerk",
        "inner_wall_jerk", "infill_jerk", "top_surface_jerk",
        "travel_jerk", "first_layer_travel_jerk",
        "machine_max_jerk_x", "machine_max_jerk_y",
        "outer_wall_speed", "inner_wall_speed", "sparse_infill_speed",
        "travel_speed")
OCR_BUDGET = 300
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


def norm_jerk(v):
    if v is None:
        return None
    fv = float(v)
    return int(fv) if fv.is_integer() else fv


def parse_gcode(txt):
    echo = parse_echo(txt)
    moves = []
    jerk_cmds = Counter()
    cur_z = 0.0
    cur_type = None
    x = y = None
    f_now = None
    jerk = None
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
            continue
        if "SET_VELOCITY_LIMIT" in s:
            mj = re.search(r"SQUARE_CORNER_VELOCITY=([0-9.]+)", s)
            if mj:
                jerk = norm_jerk(mj.group(1))
                jerk_cmds[jerk] += 1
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
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y) if x is not None else 0.0
        epos = me is not None and float(me.group(1)) > 0
        moves.append(dict(z=round(cur_z, 3), t=cur_type, g=g,
                          arc=g in ("G2", "G3"), l=l,
                          f=round(f_now or 0), epos=epos,
                          no_e=(me is None), jerk=jerk,
                          x0=x, y0=y, x=nx, y=ny))
        x, y = nx, ny
    fz = None
    for mv in moves:
        if (mv["epos"] and mv["l"] > 0.5
                and mv["t"] in ("Outer wall", "Inner wall")):
            fz = mv["z"]
            break
    if fz is None:
        fz = min(mv["z"] for mv in moves) if moves else 0.0
    ext_jerk = defaultdict(lambda: defaultdict(lambda: [0, 0.0]))
    trv_jerk = defaultdict(lambda: defaultdict(lambda: [0, 0.0]))
    type_len = defaultdict(float)
    type_flen = defaultdict(lambda: defaultdict(float))
    bbox = [1e9, 1e9, -1e9, -1e9]
    ext_tot = 0.0
    trv_tot = 0.0
    fl_z = set()
    for mv in moves:
        z = mv["z"]
        fl = "first" if abs(z - fz) < 1e-6 else "other"
        if mv["epos"] and mv["l"] > 1e-6:
            rec = ext_jerk[(fl, mv["t"])][mv["jerk"]]
            rec[0] += 1
            rec[1] += mv["l"]
        if mv["epos"] and mv["l"] > 0.5:
            fl_z.add(z)
            type_len[mv["t"]] += mv["l"]
            type_flen[mv["t"]][mv["f"]] += mv["l"]
            ext_tot += mv["l"]
            if mv["t"] != "Custom" and mv["x0"] is not None:
                bbox[0] = min(bbox[0], mv["x0"], mv["x"])
                bbox[1] = min(bbox[1], mv["y0"], mv["y"])
                bbox[2] = max(bbox[2], mv["x0"], mv["x"])
                bbox[3] = max(bbox[3], mv["y0"], mv["y"])
        elif (mv["no_e"] and not mv["arc"]
              and mv["l"] > 1e-6):
            rec = trv_jerk[fl][mv["jerk"]]
            rec[0] += 1
            rec[1] += mv["l"]
            if mv["l"] > 0.5:
                trv_tot += mv["l"]
    type_dom = {t: max(d.items(), key=lambda kv: kv[1])[0]
                for t, d in type_flen.items() if type_len[t] > 50}
    return dict(echo=echo, ext_jerk=ext_jerk, trv_jerk=trv_jerk,
                jerk_cmds=dict(jerk_cmds), type_len=dict(type_len),
                type_dom=type_dom, bbox=bbox, ext_tot=ext_tot,
                trv_tot=trv_tot, nlayers=len(fl_z),
                zmax=max(fl_z) if fl_z else 0.0, first_z=fz)


def jerk_set(stats, key):
    return sorted(k for k in stats.get(key, {}) if k is not None)


def jerk_vals(stats, key):
    d = stats.get(key, {})
    return {k: (v[0], round(v[1], 1)) for k, v in sorted(
        d.items(), key=lambda kv: str(kv[0]))}


def add_cylinder(session):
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
    ok = m7.click_menu_row(session, shwnd, shmenu, "Cylinder") is not None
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


def full_rows(session, y0=650, y1=1045):
    from harness import mix_dialog_util as mdu
    from harness.anchors import capture_bgr
    img = capture_bgr(session)
    crop = img[y0:y1, 0:430]
    out = []
    for psm in (6, 11):
        words = mdu.ocr_words_img(crop, scale=3, psm=psm)
        rows = {}
        for w, x, y, ww, hh in words:
            rows.setdefault(round((y + y0) / 8), []).append(
                (w, x, y + y0, ww, hh))
        for _key, v in sorted(rows.items()):
            toks = sorted(v, key=lambda q: q[1])
            out.append((toks[0][2] + toks[0][4] // 2,
                        " ".join(t[0] for t in toks)))
    return out


def set_y(session, y_row, value, tag):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    f = pp.frect(session)
    best = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "Edit" or not pp.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        if not (30 <= w <= 140 and 12 <= hh <= 26):
            continue
        cy = (r[1] + r[3]) // 2 - f[1]
        if abs(cy - y_row) <= 25 and 180 <= lx <= 340:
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
    from harness import process_panel as pp
    from m2_slice_chain import wait_slicing_done
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)
    import m8x_266_wall_loops_thin_wall_combo as c266

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    g0 = Path(args.datadir).parent / "m8x_275_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_275_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_cyl = add_cylinder(session)
        info0 = m7.object_info_text(session)
        results["添加标准模型 圆柱体"] = (
            f"PASS (info={info0[:50]!r})"
            if ok_cyl and "cylinder" in info0.lower()
            else f"FAIL (ok={ok_cyl}, info={info0[:60]!r})")
        if not results["添加标准模型 圆柱体"].startswith("PASS"):
            return m7.m7_verdict(results)

        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=300)
        ok0, _b0 = export_and_check(session, g0, timeout_s=120)
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        a0 = parse_gcode(txt0) if txt0 else None
        if a0:
            print(f"{LOG} baseline echo="
                  f"{ {k: first_val(a0['echo'].get(k)) for k in KEYS[:10]} }")
            print(f"{LOG} baseline layers={a0['nlayers']} "
                  f"zmax={a0['zmax']:.2f} jerk_cmds={a0['jerk_cmds']} "
                  f"bbox={[round(v, 2) for v in a0['bbox']]} "
                  f"ext={a0['ext_tot']:.1f} dom={a0['type_dom']}")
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

        pp.neutralize_focus(session)
        vp = speed_viewport(session)
        if vp:
            pp.wheel_viewport(session, vp, 40, delta=-120)
            time.sleep(0.8)
        rows = full_rows(session)
        print(f"{LOG} jerk rows={rows}")
        wanted = [
            ("default_jerk", lambda t: t.startswith("default 0"), "8"),
            ("initial_layer_jerk",
             lambda t: ("first layer 9" in t and "travel" not in t), "4"),
            ("outer_wall_jerk",
             lambda t: "outer wall 9" in t, "5"),
            ("inner_wall_jerk",
             lambda t: "inner wall 9" in t, "6"),
            ("infill_jerk",
             lambda t: t.startswith("infill 9"), "9"),
            ("travel_jerk",
             lambda t: ("travel 12" in t and "first" not in t), "10"),
        ]
        res = {}
        for tag, matcher, val in wanted:
            hit = next(((y, txt) for y, txt in rows
                        if matcher(txt.lower())), None)
            print(f"{LOG} {tag} hit={hit}")
            if not hit:
                res[tag] = (False, None, None)
                continue
            ok, old, new = set_y(session, hit[0], val, tag)
            print(f"{LOG} {tag} {old!r}->{new!r} ok={ok}")
            res[tag] = (ok, old, new)
            time.sleep(1.5)
        ui_ok = all(v[0] for v in res.values())
        results["6 项 Jerk 写入"] = (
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
        a1 = parse_gcode(txt1) if txt1 else None
        if a1:
            print(f"{LOG} combo echo="
                  f"{ {k: first_val(a1['echo'].get(k)) for k in KEYS[:10]} }")
            print(f"{LOG} combo layers={a1['nlayers']} "
                  f"zmax={a1['zmax']:.2f} jerk_cmds={a1['jerk_cmds']} "
                  f"bbox={[round(v, 2) for v in a1['bbox']]} "
                  f"ext={a1['ext_tot']:.1f} dom={a1['type_dom']}")
            for k in sorted(a1["ext_jerk"], key=lambda q: (q[0], str(q[1]))):
                print(f"{LOG} combo EXT_JERK {k}="
                      f"{jerk_vals(a1['ext_jerk'], k)}")
            for fl in ("first", "other"):
                print(f"{LOG} combo TRV_JERK {fl}="
                      f"{jerk_vals(a1['trv_jerk'], fl)}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(a1['echo']) if a1 else 0} keys, "
            f"layers={a1['nlayers'] if a1 else 0})"
            if sliced1 and ok1 and a1 and a1["echo"] and a1["nlayers"]
            else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        want = {"default_jerk": "8", "initial_layer_jerk": "4",
                "outer_wall_jerk": "5", "inner_wall_jerk": "6",
                "infill_jerk": "9", "travel_jerk": "10"}
        echo_bad = {k: first_val(a1["echo"].get(k)) for k, v in want.items()
                    if first_val(a1["echo"].get(k)) != v}
        keep = ("top_surface_jerk", "first_layer_travel_jerk",
                "machine_max_jerk_x", "machine_max_jerk_y")
        keep_bad = {k: (first_val(a0["echo"].get(k)),
                        first_val(a1["echo"].get(k)))
                    for k in keep
                    if first_val(a0["echo"].get(k))
                    != first_val(a1["echo"].get(k))}
        results["G-code 回读 6 项 Jerk"] = (
            f"PASS (target={ {k: first_val(a1['echo'].get(k)) for k in want} }, "
            f"keep={ {k: first_val(a1['echo'].get(k)) for k in keep} })"
            if not echo_bad and not keep_bad else
            f"FAIL (bad={echo_bad}, keep_bad={keep_bad})")

        first_keys = [k for k in a1["ext_jerk"] if k[0] == "first"]
        first_ok = bool(first_keys) and all(
            jerk_set(a1["ext_jerk"], k) == [4] for k in first_keys)
        outer_ok = jerk_set(a1["ext_jerk"],
                            ("other", "Outer wall")) == [5]
        inner_ok = jerk_set(a1["ext_jerk"],
                            ("other", "Inner wall")) == [6]
        sparse_ok = jerk_set(a1["ext_jerk"],
                             ("other", "Sparse infill")) == [9]
        solid_ok = jerk_set(a1["ext_jerk"],
                            ("other", "Internal solid infill")) == [9]
        results["首层/外墙/内墙/填充Jerk 4/5/6/9"] = (
            f"PASS (first={sorted(jerk_set(a1['ext_jerk'], k) for k in first_keys)}, "
            f"outer={jerk_set(a1['ext_jerk'], ('other', 'Outer wall'))}, "
            f"inner={jerk_set(a1['ext_jerk'], ('other', 'Inner wall'))}, "
            f"sparse={jerk_set(a1['ext_jerk'], ('other', 'Sparse infill'))}, "
            f"solid={jerk_set(a1['ext_jerk'], ('other', 'Internal solid infill'))})"
            if (first_ok and outer_ok and inner_ok and sparse_ok
                and solid_ok) else
            f"FAIL (first_ok={first_ok}, outer={jerk_vals(a1['ext_jerk'], ('other', 'Outer wall'))}, "
            f"inner={jerk_vals(a1['ext_jerk'], ('other', 'Inner wall'))}, "
            f"sparse={jerk_vals(a1['ext_jerk'], ('other', 'Sparse infill'))})")

        gap_ok = jerk_set(a1["ext_jerk"],
                          ("other", "Gap infill")) == [8]
        trv_f = jerk_set(a1["trv_jerk"], "first")
        trv_o = jerk_set(a1["trv_jerk"], "other")
        travels = (a1["trv_jerk"].get("first", {}).get(9)
                   and a1["trv_jerk"].get("other", {}).get(9))
        travel_ok = (trv_f == [9] and trv_o == [9]
                     and not any(k != 9 for k in list(
                         a1["trv_jerk"].get("first", {}))
                         + list(a1["trv_jerk"].get("other", {}))))
        results["空驶Jerk请求10裁剪为9，默认8作用于缝隙填充"] = (
            f"PASS (travel first={trv_f}, other={trv_o}, "
            f"echo travel_jerk={first_val(a1['echo'].get('travel_jerk'))}, "
            f"max_jerk_x/y={first_val(a1['echo'].get('machine_max_jerk_x'))}, "
            f"gap_infill={jerk_set(a1['ext_jerk'], ('other', 'Gap infill'))})"
            if gap_ok and travel_ok else
            f"FAIL (gap={jerk_vals(a1['ext_jerk'], ('other', 'Gap infill'))}, "
            f"travel_first={jerk_vals(a1['trv_jerk'], 'first')}, "
            f"travel_other={jerk_vals(a1['trv_jerk'], 'other')})")

        base_cmds = a0["jerk_cmds"]
        combo_cmds = a1["jerk_cmds"]
        cmd_ok = (not base_cmds and bool(combo_cmds)
                  and set(combo_cmds) == {4, 5, 6, 8, 9})
        top_ok = jerk_set(a1["ext_jerk"],
                          ("other", "Top surface")) == [9]
        bridge_ok = jerk_set(a1["ext_jerk"],
                             ("other", "Internal Bridge")) == [9]
        results["SQUARE_CORNER_VELOCITY拐角速度受限"] = (
            f"PASS (base_cmds={base_cmds}, combo_vals={sorted(combo_cmds)}, "
            f"top={jerk_set(a1['ext_jerk'], ('other', 'Top surface'))}, "
            f"internal_bridge={jerk_set(a1['ext_jerk'], ('other', 'Internal Bridge'))})"
            if cmd_ok and top_ok and bridge_ok else
            f"FAIL (base={base_cmds}, combo={combo_cmds}, "
            f"top_ok={top_ok}, bridge_ok={bridge_ok})")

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
        results["直线路径与挤出F不变"] = (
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
