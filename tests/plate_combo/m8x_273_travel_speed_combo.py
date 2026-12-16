#!/usr/bin/env python3
# m8x_273_travel_speed_combo.py — 飞书基线 #273（工艺参数组合, P1）
# feishu: baseline#273
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加标准模型 > 立方体，复制为2个对象；
#       默认基准切片；设 travel_speed=300 后重新切片。
# 预期（用户 12-16 更新）:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、非首层纯XY空驶F≈18000；含Z轴升降的空驶受Z轴限速影响，
#          G3/纯Z段F≈1200，XY+Z斜向段F≈2408~18000。
#       3、挤出刀路不变；受默认层冷却影响，部分层外墙/内墙/稀疏填充F
#          由7914/7974变为8047/8164，其余特征F不变。
#
# 实测口径（12-16，最新包 orca250_1215_adb6e40，exe md5 035BAE3F…；
#           与旧包 fix_bdc5437 行为一致）：
#   - 模型 = Add Primitive > Cube + 对象右键 Clone（默认 1 份、自动排列）
#     → 2 个对象；预设默认 travel_speed=500,500 /
#     initial_layer_travel_speed=100%,100%；组合仅改 travel_speed 500→300，
#     G-code 回读 300,500；克隆后 Process 面板留在 Objects 子页，需点
#     Global 回 Global 模式再进 Strength/Speed 页；
#   - Speed 页 Travel speed 组在 Bridge 行之后，'Travel 500 mm/s' 行
#     数值 Edit 在 local x≈208；
#   - G-code 需解析 G2/G3（螺旋抬升弧带 F，G1 继承模态 F 与位置）：
#     非首层纯 XY 空驶（无 E、无 Z 变化、非 G2/G3）全部 F18000
#     （18722.6mm，134/134 层主导 F=18000；基线全部 F30000）；
#   - 含 Z 抬升/换层空驶：G3 抬升弧 134 条 F1200（第 27.05 层收尾
#     G3 抬升 1 条 F30000）；纯 Z 段全部 F1200（536 段/214.4mm）；
#     XY+Z 斜向段受 Z 轴 20mm/s 限速折算：F18000（2037.9mm）、
#     F13740（574.9mm）、F7600（15.0mm）、F8136（2.7mm）、F2408（1.4mm）；
#   - 136 层刀路几何签名 0 差异；
#   - 挤出 F：默认层冷却按整层时间降速，空驶变慢后层时间略增，外墙/内墙/
#     稀疏填充 F7914/7974→F8047/8164（各 63 层、504/504/3780 段），
#     内部实心仅 8 段联动 9829→10799（主导 F9720 不变）；顶面 9646、
#     内部桥接 4500 等主导 F 不变；2.4.2 参考 G-code 同样存在冷却缩放。
#
# 录像: artifacts/shots/m8x_273_travel_speed_combo/m8x_273_travel_speed_combo_run.mp4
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

LOG = "[m8x273]"
KEYS = ("travel_speed", "initial_layer_travel_speed", "initial_layer_speed",
        "initial_layer_infill_speed", "outer_wall_speed", "inner_wall_speed",
        "sparse_infill_speed", "top_surface_speed",
        "internal_solid_infill_speed", "gap_infill_speed", "bridge_speed",
        "internal_bridge_speed", "initial_layer_print_height",
        "layer_height", "wall_loops", "slow_down_layer_time",
        "slow_down_for_layer_cooling", "slow_down_min_speed")
OCR_BUDGET = 180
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
    zz = 0.0
    for raw in txt.splitlines():
        s = raw.strip()
        m = re.match(r";TYPE:(.+)$", s)
        if m:
            cur_type = m.group(1).strip()
            continue
        m = re.match(r";Z:([0-9.]+)", s)
        if m:
            cur_z = float(m.group(1))
            zz = cur_z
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
        nz = float(mz.group(1)) if mz else zz
        l = math.hypot(nx - x, ny - y) if (
            x is not None and nx is not None and ny is not None) else 0.0
        ext = me is not None and float(me.group(1)) > 0
        t = cur_type if ext else ("TRAVEL" if me is None else "RETRACT")
        layers[cur_z].append(dict(
            g=g, arc=g in ("G2", "G3"), x0=x, y0=y, x=nx, y=ny,
            z0=zz, z=nz, l=l, t=t, ext=ext, f=round(f_now or 0),
            dz=round(nz - zz, 4),
            i=round(float(mi.group(1)), 4) if mi else 0.0,
            j=round(float(mj.group(1)), 4) if mj else 0.0,
            p=round(float(mp.group(1)), 4) if mp else 0.0))
        if nx is not None:
            x = nx
        if ny is not None:
            y = ny
        zz = nz
    return echo, layers


def type_f_stats(layers, zmin, min_len=0.5):
    counts = defaultdict(Counter)
    lens = defaultdict(lambda: defaultdict(float))
    for z, segs in layers.items():
        if z <= zmin + 1e-6:
            continue
        for s in segs:
            if not s["ext"] or s["l"] < min_len:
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
                      lens=dict(ln), counts=dict(counts[t]), total=total)
    return out


def travel_stats(layers, zmin):
    pure = defaultdict(float)
    pure_c = Counter()
    diag = defaultdict(float)
    diag_c = Counter()
    purez = defaultdict(float)
    purez_c = Counter()
    arcs = Counter()
    pure_dom = []
    for z in sorted(layers):
        if z <= zmin + 1e-6:
            continue
        lc = defaultdict(float)
        for s in layers[z]:
            if s["t"] != "TRAVEL":
                continue
            if s["arc"]:
                arcs[s["f"]] += 1
            elif s["l"] > 1e-6 and abs(s["dz"]) < 1e-6:
                pure[s["f"]] += s["l"]
                pure_c[s["f"]] += 1
                lc[s["f"]] += s["l"]
            elif s["l"] > 1e-6 and abs(s["dz"]) > 1e-6:
                diag[s["f"]] += s["l"]
                diag_c[s["f"]] += 1
            elif s["l"] <= 1e-6 and abs(s["dz"]) > 1e-6:
                purez[s["f"]] += abs(s["dz"])
                purez_c[s["f"]] += 1
        if lc:
            df, dl = max(lc.items(), key=lambda kv: kv[1])
            pure_dom.append((round(z, 2), df,
                             round(dl / sum(lc.values()), 2)))
    return dict(pure=dict(pure), pure_counts=dict(pure_c),
                pure_dom=pure_dom,
                diag=dict(diag), diag_counts=dict(diag_c),
                purez=dict(purez), purez_counts=dict(purez_c),
                arcs=dict(arcs))


def geom_sig(layers):
    return {round(z, 3): tuple(
        (s["t"], s["g"], round(s["x0"], 3), round(s["y0"], 3),
         round(s["x"], 3), round(s["y"], 3), round(s["z"], 3),
         round(s["l"], 4), s["i"], s["j"], s["p"])
        for s in segs if s["l"] > 1e-9 or s["arc"])
        for z, segs in layers.items()}


def analyze(txt):
    echo, layers = parse_gcode(txt)
    zs = sorted(layers)
    fz = None
    for z in zs:
        if any(s["ext"] and s["t"] in ("Outer wall", "Inner wall")
               for s in layers[z]):
            fz = z
            break
    if fz is None:
        return None
    return dict(echo=echo, layers=layers, nlayers=len(layers),
                zmax=max(zs), fz=fz,
                fstats=type_f_stats(layers, fz),
                travel=travel_stats(layers, fz))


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


def clone_once(session):
    import m7_common as m7
    import m8x_241_auto_orient as c241
    import m8x_245_clone as c245
    pt = m7.select_object_strict(session)
    print(f"{LOG} select pt={pt}")
    if not pt:
        return False, 0
    dlg_hwnd, ctl = c245.open_clone(session, pt)
    print(f"{LOG} clone dialog hwnd={dlg_hwnd} ctl_keys={len(ctl or {})}")
    if not dlg_hwnd:
        return False, 0
    ok = c245.click_ctl(session, ctl, "OK")
    print(f"{LOG} clone click OK={ok}")
    time.sleep(2.0)
    n = c241.object_rows(session)
    print(f"{LOG} object_rows after clone={n}")
    return ok, n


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
    import m8x_254_layer_height_combo as c254
    from m2_slice_chain import wait_slicing_done
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)
    import m8x_266_wall_loops_thin_wall_combo as c266

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    g0 = Path(args.datadir).parent / "m8x_273_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_273_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_cube = add_cube(session)
        ok_clone, n_obj = clone_once(session) if ok_cube else (False, 0)
        results["添加立方体并克隆为2个对象"] = (
            f"PASS (object_rows={n_obj})"
            if ok_cube and ok_clone and n_obj == 2
            else f"FAIL (cube={ok_cube}, clone={ok_clone}, rows={n_obj})")
        if not results["添加立方体并克隆为2个对象"].startswith("PASS"):
            return m7.m7_verdict(results)

        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=300)
        ok0, _b0 = export_and_check(session, g0, timeout_s=120)
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        a0 = analyze(txt0) if txt0 else None
        if a0:
            tr0 = a0["travel"]
            print(f"{LOG} baseline echo="
                  f"{ {k: first_val(a0['echo'].get(k)) for k in ('travel_speed', 'initial_layer_travel_speed', 'layer_height')} }")
            print(f"{LOG} baseline layers={a0['nlayers']} fz={a0['fz']} "
                  f"pureXY={ {k: round(v, 1) for k, v in tr0['pure'].items()} } "
                  f"pureZ={ {k: round(v, 1) for k, v in tr0['purez'].items()} } "
                  f"arcs={tr0['arcs']} diag={ {k: round(v, 1) for k, v in tr0['diag'].items()} }")
        results["基准切片+导出"] = (
            f"PASS (echo={len(a0['echo']) if a0 else 0} keys, "
            f"layers={a0['nlayers'] if a0 else 0})"
            if sliced0 and ok0 and a0 and a0["echo"] and a0["nlayers"]
            else "FAIL")
        if not results["基准切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        try:
            print(f"{LOG} back_to_global={c254.back_to_global(session)}")
        except Exception as ex:
            print(f"{LOG} back_to_global err={ex!r}")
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

        ok_t, old_t, new_t = set_row(
            session,
            lambda t: ("travel" in t and "initial" not in t
                       and ("mm/s" in t or re.search(r"\d", t))),
            "300", "travel_speed")
        print(f"{LOG} travel_speed {old_t!r}->{new_t!r} ok={ok_t}")
        results["travel_speed=300 写入"] = (
            f"PASS ({old_t}->{new_t})" if ok_t
            else f"FAIL ({old_t}->{new_t}, ok={ok_t})")
        if not ok_t:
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
        a1 = analyze(txt1) if txt1 else None
        if a1:
            tr1 = a1["travel"]
            print(f"{LOG} combo echo="
                  f"{ {k: first_val(a1['echo'].get(k)) for k in ('travel_speed', 'initial_layer_travel_speed', 'layer_height')} }")
            print(f"{LOG} combo layers={a1['nlayers']} fz={a1['fz']} "
                  f"pureXY={ {k: round(v, 1) for k, v in tr1['pure'].items()} } "
                  f"pureZ={ {k: round(v, 1) for k, v in tr1['purez'].items()} } "
                  f"arcs={tr1['arcs']} diag={ {k: round(v, 1) for k, v in tr1['diag'].items()} }")
            print(f"{LOG} combo fstats="
                  f"{ {t: (v['dom_f'], v['max_f']) for t, v in a1['fstats'].items()} }")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(a1['echo']) if a1 else 0} keys, "
            f"layers={a1['nlayers'] if a1 else 0})"
            if sliced1 and ok1 and a1 and a1["echo"] and a1["nlayers"]
            else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        ts0 = first_val(a0["echo"].get("travel_speed"))
        ts1 = first_val(a1["echo"].get("travel_speed"))
        results["G-code 回读 travel_speed=300"] = (
            f"PASS (travel_speed {ts0}->{ts1})"
            if ts0 == "500" and ts1 == "300"
            else f"FAIL (travel_speed {ts0}->{ts1})")

        tr = a1["travel"]
        pure = tr["pure"]
        pdom = tr["pure_dom"]
        pure_ok = (set(pure) == {18000} and len(pdom) >= 130
                   and all(f == 18000 for _z, f, _fr in pdom))
        results["非首层纯XY空驶F≈18000"] = (
            f"PASS (combo Fs={sorted(pure)}, len={sum(pure.values()):.1f}mm, "
            f"layers={len(pdom)}/{len(pdom)} dom=18000, "
            f"baseline Fs={sorted(a0['travel']['pure'])})"
            if pure_ok else
            f"FAIL (combo pure={ {k: round(v, 1) for k, v in pure.items()} }, "
            f"pdom_bad={[q for q in pdom if q[1] != 18000][:5]})")

        arcs = tr["arcs"]
        pz = tr["purez"]
        arc_dom = max(arcs.items(), key=lambda kv: kv[1]) if arcs else (None, 0)
        arc_ok = (arc_dom[0] == 1200 and arc_dom[1] >= 130
                  and sum(arcs.values()) - arc_dom[1] <= 5)
        pz_ok = set(pz) == {1200} and sum(pz.values()) > 100
        results["G3/纯Z空驶F≈1200"] = (
            f"PASS (arcs={ {{k: v for k, v in sorted(arcs.items())}} }, "
            f"pureZ={ {k: round(v, 1) for k, v in pz.items()} }, "
            f"pureZ_n={sum(tr['purez_counts'].values())})"
            if arc_ok and pz_ok else
            f"FAIL (arcs={arcs}, pureZ={ {k: round(v, 1) for k, v in pz.items()} })")

        diag = tr["diag"]
        dvals = sorted(diag)
        diag_ok = (bool(diag) and max(dvals) == 18000
                   and min(dvals) >= 2400 and min(dvals) <= 2500
                   and len(dvals) >= 3)
        results["XY+Z斜向空驶F≈2408~18000"] = (
            f"PASS (combo Fs={ {k: round(v, 1) for k, v in sorted(diag.items())} }, "
            f"baseline Fs={ {k: round(v, 1) for k, v in sorted(a0['travel']['diag'].items())} })"
            if diag_ok else
            f"FAIL (diag={ {k: round(v, 1) for k, v in diag.items()} })")

        sg0 = geom_sig(a0["layers"])
        sg1 = geom_sig(a1["layers"])
        gdiff = [z for z in sorted(set(sg0) | set(sg1))
                 if sg0.get(z) != sg1.get(z)]
        geom_ok = (not gdiff and len(sg0) == len(sg1))
        results["挤出刀路不变"] = (
            f"PASS (layers={len(sg1)}, geom_diff=0)"
            if geom_ok else
            f"FAIL (geom_diff_layers={len(gdiff)}, first={gdiff[:5]})")

        mapping = {7914: 8047, 7974: 8164}
        cool_ok = True
        cool_parts = []
        for t in ("Outer wall", "Inner wall", "Sparse infill"):
            b = a0["fstats"].get(t, {})
            c = a1["fstats"].get(t, {})
            bl, cl = b.get("lens", {}), c.get("lens", {})
            bc, cc = b.get("counts", {}), c.get("counts", {})
            want_l = defaultdict(float)
            want_c = Counter()
            for f, v in bl.items():
                nf = mapping.get(f, f)
                want_l[nf] += v
                want_c[nf] += bc[f]
            keys_ok = set(want_l) == set(cl)
            val_ok = keys_ok and all(
                abs(want_l[f] - cl[f]) <= 1.0
                and want_c[f] == cc.get(f) for f in want_l)
            moved = all(f in bl and nf in cl for f, nf in mapping.items())
            ok_t = val_ok and moved
            cool_ok = cool_ok and ok_t
            cool_parts.append(
                f"{t}:7914/7974->{cl.get(8047, 0):.0f}/{cl.get(8164, 0):.0f}"
                f"{'' if ok_t else ' BAD'}")
        results["外墙/内墙/稀疏F 7914/7974→8047/8164"] = (
            "PASS (" + ", ".join(cool_parts) + ")"
            if cool_ok else "FAIL (" + ", ".join(cool_parts) + ")")

        other = ("Internal solid infill", "Top surface", "Internal Bridge")
        other_diff = {}
        other_vals = {}
        for t in other:
            b = a0["fstats"].get(t, {})
            c = a1["fstats"].get(t, {})
            other_vals[t] = c.get("dom_f")
            bt, ct = b.get("total", 0.0), c.get("total", 0.0)
            if b.get("dom_f") is None or b.get("dom_f") != c.get("dom_f"):
                other_diff[t] = (b.get("dom_f"), c.get("dom_f"))
            elif abs(ct - bt) > max(5.0, bt * 0.005):
                other_diff[t] = ("total", round(bt, 1), round(ct, 1))
        results["其余特征F不变"] = (
            "PASS (" + ", ".join(f"{t}={other_vals[t]}"
                                 for t in other) + ")"
            if not other_diff else f"FAIL ({other_diff})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
