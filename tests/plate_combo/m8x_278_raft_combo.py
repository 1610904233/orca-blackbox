#!/usr/bin/env python3
# m8x_278_raft_combo.py — 飞书基线 #278（工艺参数组合, P0）
# feishu: baseline#278
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 小船(3DBenchy)；
#       默认基准切片；设 raft_layers=3 / raft_contact_distance=0.20mm /
#       raft_expansion=5mm / raft_first_layer_density=100% /
#       raft_first_layer_expansion=5mm 后重新切片。
# 预期（用户 12-16 依 2.4.2 参考 G-code 更新）:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、模型下方生成3层筏层，接触Z间隙≈0.20mm。
#       3、首层筏层XY外扩≈6.5mm、水平线距≈0.45mm（首层密度100%）；
#          上层筏层按默认 raft_expansion=1.5 外扩，且不超打印区域。
#
# 实测口径（12-16，最新包 orca250_1215_adb6e40，与用户 2.4.2 参考
#           278.gcode 完全一致）：
#   - 模型 = Add Handy models > 3DBenchy；预设默认 enable_support=0 /
#     support_type=tree(auto) / raft_layers=0 / raft_contact_distance=0.1 /
#     raft_expansion=1.5 / raft_first_layer_density=90% /
#     raft_first_layer_expansion=-1；
#   - Support 页：Raft 组只有 Raft layers 与 Raft contact Z distance
#     （后者 raft_layers>0 才渲染）；First layer density / First layer
#     expansion 位于 Support 组顶部（On build plate only 上方），实际对应
#     G-code 的 raft_first_layer_density / raft_first_layer_expansion；
#     raft_expansion 在 2.5.0/2.4.2 均无界面入口，保持默认1.5；
#   - 组合 echo：enable_support=0 / support_type=tree(auto) /
#     raft_layers=3 / raft_contact_distance=0.2 / raft_expansion=1.5 /
#     raft_first_layer_density=100% / raft_first_layer_expansion=5；
#     保持 enable_support=0 仍生成筏层；
#   - 3 层筏层：z=0.25 Support（2857.3mm，height0.25）、z=0.55/0.85
#     Support interface（868.3/805.0mm，height0.3）；模型首层 z=1.25、
#     height0.2，筏层顶 z=0.85 → 间隙 (1.25-0.2)-0.85=0.20mm；
#   - 模型首层外轮廓 bbox x109.84..148.30 / y128.11..143.89；
#     筏层 bbox：z0.25 x103.38..154.87/y121.65..150.35（XY外扩≈6.5mm）、
#     z0.55 外扩≈2.0mm、z0.85 外扩≈1.5mm；
#   - 首层筏层线宽0.5mm、水平线距中位数0.45mm（密度100%）；
#     全部筏层 bbox 位于 printable_area（0.5..270.5 / 1..271）内。
#
# 录像: artifacts/shots/m8x_278_raft_combo/m8x_278_raft_combo_run.mp4
import math
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x278]"
KEYS = ("enable_support", "support_type", "support_style",
        "support_threshold_angle", "support_on_build_plate_only",
        "support_critical_regions_only", "raft_layers",
        "raft_contact_distance", "raft_expansion",
        "raft_first_layer_density", "raft_first_layer_expansion",
        "support_line_width", "initial_layer_line_width",
        "printable_area", "layer_height")
OCR_BUDGET = 260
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


def parse_gcode(txt):
    echo = parse_echo(txt)
    cur_type = None
    cur_z = 0.0
    cur_h = None
    cur_w = None
    x = y = None
    layers = defaultdict(list)
    layer_height = {}
    for raw in txt.splitlines():
        s = raw.strip()
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            continue
        m = re.match(r";Z:([0-9.]+)", s)
        if m:
            cur_z = round(float(m.group(1)), 3)
            continue
        m = re.match(r";HEIGHT:([0-9.]+)", s)
        if m:
            cur_h = float(m.group(1))
            continue
        m = re.match(r";WIDTH:([0-9.]+)", s)
        if m:
            cur_w = float(m.group(1))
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
        l = math.hypot(nx - x, ny - y) if x is not None else 0.0
        if not (me and float(me.group(1)) > 0 and l > 0.5 and cur_type):
            x, y = nx, ny
            continue
        seg = dict(t=cur_type, x0=x, y0=y, x=nx, y=ny, l=l,
                   h=cur_h, w=cur_w)
        layers[cur_z].append(seg)
        if cur_h is not None:
            layer_height[cur_z] = cur_h
        x, y = nx, ny
    return dict(echo=echo, layers=layers, layer_height=layer_height)


def is_raft_type(t):
    return "support" in t.lower() or "raft" in t.lower()


def bbox_of(segs, pred=None):
    bb = [1e9, 1e9, -1e9, -1e9]
    for s in segs:
        if pred and not pred(s):
            continue
        bb[0] = min(bb[0], s["x0"], s["x"])
        bb[1] = min(bb[1], s["y0"], s["y"])
        bb[2] = max(bb[2], s["x0"], s["x"])
        bb[3] = max(bb[3], s["y0"], s["y"])
    if bb[0] > bb[2]:
        return None
    return bb


def raft_facts(g):
    zs = sorted(g["layers"])
    raft_layers = {}
    for z in zs:
        segs = [s for s in g["layers"][z] if is_raft_type(s["t"])]
        if segs:
            raft_layers[z] = segs
    model_z = None
    for z in zs:
        if any((not is_raft_type(s["t"])) and s["t"] != "Custom"
               for s in g["layers"][z]):
            model_z = z
            break
    model_segs = [s for s in g["layers"].get(model_z, [])
                  if not is_raft_type(s["t"]) and s["t"] != "Custom"] \
        if model_z is not None else []
    fb = bbox_of(model_segs)
    raft_bb = {z: bbox_of(segs) for z, segs in raft_layers.items()}
    rz = sorted(raft_layers)
    margins = {}
    if fb:
        for z in rz:
            bb = raft_bb[z]
            if bb:
                margins[z] = [
                    round(fb[0] - bb[0], 2), round(bb[2] - fb[2], 2),
                    round(fb[1] - bb[1], 2), round(bb[3] - fb[3], 2)]
    gap = None
    if rz and model_z is not None:
        mh = g["layer_height"].get(model_z)
        if mh is not None:
            gap = round((model_z - mh) - max(rz), 3)
    first_line = None
    first_width = None
    first_spacing = None
    if rz:
        z0 = rz[0]
        segs = raft_layers[z0]
        ws = Counter(round(s["w"], 3) for s in segs if s["w"])
        first_width = ws.most_common(1)[0][0] if ws else None
        ys = sorted(set(round(s["y0"], 2) for s in segs
                        if abs(s["y"] - s["y0"]) < 0.05 and s["l"] >= 5))
        diffs = [round(b - a, 3) for a, b in zip(ys, ys[1:])]
        first_spacing = statistics.median(diffs) if diffs else None
        first_line = round(sum(s["l"] for s in segs), 1)
    return dict(raft_zs=rz, n=len(rz),
                types={str(round(z, 2)): dict(Counter(s["t"] for s in segs))
                       for z, segs in raft_layers.items()},
                lens={str(round(z, 2)): round(sum(s["l"] for s in segs), 1)
                      for z, segs in raft_layers.items()},
                model_z=model_z, model_h=g["layer_height"].get(model_z),
                model_bb=fb, raft_bb=raft_bb, margins=margins,
                gap=gap, first_line=first_line,
                first_width=first_width, first_spacing=first_spacing)


def printable_bbox(echo):
    area = echo.get("printable_area", "")
    pts = [(float(a), float(b)) for a, b in
           re.findall(r"([0-9.]+)x([0-9.]+)", area)]
    if not pts:
        return None
    return [min(p[0] for p in pts), min(p[1] for p in pts),
            max(p[0] for p in pts), max(p[1] for p in pts)]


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


def rows_now(session):
    from harness import process_panel as pp
    words = pp.ocr_band(session)
    rr = {}
    for w, x, y, ww, hh in words:
        rr.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
    out = []
    for _k, v in sorted(rr.items()):
        toks = sorted(v, key=lambda q: q[1])
        out.append((toks[0][2] + toks[0][4] // 2,
                    " ".join(t[0] for t in toks)))
    return out


def find_row(session, matcher, max_down=40):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        return None, None, ""
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    f = pp.frect(session)
    for i in range(max_down):
        _ocr_used[0] += 1
        if _ocr_used[0] > OCR_BUDGET:
            print(f"{LOG} OCR budget exceeded")
            return None, None, ""
        for y, txt in rows_now(session):
            if matcher(txt.lower()):
                return y, y, txt
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, None, ""


def set_float_row(session, matcher, value, tag):
    from harness import process_panel as pp, mix_dialog_util as mdu
    y, _y2, txt = find_row(session, matcher)
    print(f"{LOG} {tag} row={txt!r} y={y}")
    if y is None:
        return False, None, None, txt
    hit = pp.option_edit_at(session, y)
    if not hit:
        for dy in (10, -10, 14, -14):
            hit = pp.option_edit_at(session, y + dy)
            if hit:
                break
    if not hit:
        return False, None, None, txt
    r, h = hit
    old = mdu.edit_value(h)
    new = pp.real_edit_set(session, r, h, value)
    pp.neutralize_focus(session)
    print(f"{LOG} {tag} {old!r}->{new!r}")
    return bool(new and new.startswith(value)), old, new, txt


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
    g0 = Path(args.datadir).parent / "m8x_278_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_278_g1.gcode"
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
        a0 = parse_gcode(txt0) if txt0 else None
        f0 = raft_facts(a0) if a0 else None
        if a0:
            print(f"{LOG} baseline echo="
                  f"{ {k: first_val(a0['echo'].get(k)) for k in KEYS[:11]} }")
            print(f"{LOG} baseline raft={f0}")
        results["基准切片+导出"] = (
            f"PASS (echo={len(a0['echo']) if a0 else 0} keys, "
            f"raft_layers={f0['n']})"
            if sliced0 and ok0 and a0 and a0["echo"] and f0
            else "FAIL")
        if not results["基准切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        pp.ensure_advanced(session, want=True)
        stab = pp.click_tab(session, "Support", "support")
        results["Support 参数页"] = "PASS" if stab else "FAIL"
        if not stab:
            return m7.m7_verdict(results)

        res = {}
        ok, old, new, _ = set_float_row(
            session, lambda t: "raft layers" in t, "3", "raft_layers")
        res["raft_layers"] = (ok, old, new)
        time.sleep(2.5)
        ok, old, new, _ = set_float_row(
            session, lambda t: "contact z distance" in t, "0.20",
            "raft_contact_distance")
        res["raft_contact_distance"] = (ok, old, new)
        time.sleep(1.5)
        ok, old, new, _ = set_float_row(
            session, lambda t: "first layer density" in t, "100",
            "raft_first_layer_density")
        res["raft_first_layer_density"] = (ok, old, new)
        time.sleep(1.5)
        ok, old, new, _ = set_float_row(
            session, lambda t: "first layer expansion" in t, "5",
            "raft_first_layer_expansion")
        res["raft_first_layer_expansion"] = (ok, old, new)
        time.sleep(1.5)
        # raft_expansion has no UI control in 2.5.0 Support page; confirm
        y_exp, _y2, txt_exp = find_row(
            session, lambda t: "raft expansion" in t)
        print(f"{LOG} raft_expansion UI row={txt_exp!r} y={y_exp}")
        results["raft_expansion UI缺失确认"] = (
            "PASS (no UI row; echo stays default 1.5)"
            if y_exp is None else f"UNEXPECTED (row={txt_exp!r})")
        ui_ok = all(v[0] for v in res.values())
        results["4 项筏层参数写入"] = (
            "PASS (" + ", ".join(
                f"{k}={v[2]}" for k, v in res.items()) + ")"
            if ui_ok else
            "FAIL (" + ", ".join(
                f"{k}={v[0]}/{v[2]}" for k, v in res.items()) + ")")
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
        a1 = parse_gcode(txt1) if txt1 else None
        f1 = raft_facts(a1) if a1 else None
        if a1:
            print(f"{LOG} combo echo="
                  f"{ {k: first_val(a1['echo'].get(k)) for k in KEYS[:11]} }")
            print(f"{LOG} combo raft={f1}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(a1['echo']) if a1 else 0} keys)"
            if sliced1 and ok1 and a1 and a1["echo"] and f1
            else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        want = {"enable_support": "0", "support_type": "tree(auto)",
                "raft_layers": "3", "raft_contact_distance": "0.2",
                "raft_expansion": "1.5",
                "raft_first_layer_density": "100%",
                "raft_first_layer_expansion": "5"}
        echo_bad = {k: first_val(a1["echo"].get(k))
                    for k, v in want.items()
                    if first_val(a1["echo"].get(k)) != v}
        results["G-code 回读筏层参数"] = (
            f"PASS (echo={ {k: first_val(a1['echo'].get(k)) for k in want} })"
            if not echo_bad else
            f"FAIL (bad={echo_bad}, echo={ {k: a1['echo'].get(k) for k in want} })")

        rl_ok = (f0["n"] == 0 and f1["n"] == 3
                 and sorted(f1["raft_zs"]) == [0.25, 0.55, 0.85]
                 and set(f1["types"].get("0.25", {})) == {"Support"}
                 and set(f1["types"].get("0.55", {})) == {"Support interface"}
                 and set(f1["types"].get("0.85", {})) == {"Support interface"}
                 and 2800 <= f1["lens"].get("0.25", 0) <= 2900
                 and 750 <= f1["lens"].get("0.55", 0) <= 950
                 and 750 <= f1["lens"].get("0.85", 0) <= 950
                 and abs(f1["gap"] - 0.20) <= 0.02)
        results["3层筏层+接触Z间隙≈0.20mm"] = (
            f"PASS (layers={sorted(f1['raft_zs'])}, types={f1['types']}, "
            f"model_z={f1['model_z']} h={f1['model_h']}, gap={f1['gap']}mm)"
            if rl_ok else
            f"FAIL (base_n={f0['n']}, n={f1['n']}, zs={f1['raft_zs']}, "
            f"types={f1['types']}, gap={f1['gap']})")

        margins = f1["margins"]
        m_first = margins.get(0.25) if margins else None
        m_mid = margins.get(0.55) if margins else None
        m_top = margins.get(0.85) if margins else None
        first_mean = (statistics.mean(m_first) if m_first else None)
        mid_mean = (statistics.mean(m_mid) if m_mid else None)
        top_mean = (statistics.mean(m_top) if m_top else None)
        exp_ok = (first_mean is not None
                  and abs(first_mean - 6.5) <= 0.4
                  and top_mean is not None and 1.3 <= top_mean <= 1.8
                  and mid_mean is not None and 1.6 <= mid_mean <= 2.5
                  and f1["first_width"] == 0.5
                  and f1["first_spacing"] is not None
                  and 0.35 <= f1["first_spacing"] <= 0.55)
        results["首层外扩≈6.5mm+线距≈0.45mm（密度100%）"] = (
            f"PASS (first_margins={m_first}, mean={first_mean:.2f}mm, "
            f"width={f1['first_width']}, spacing={f1['first_spacing']}, "
            f"mid_mean={mid_mean:.2f}, top_mean={top_mean:.2f})"
            if exp_ok else
            f"FAIL (first={m_first}, mean={first_mean}, "
            f"mid={m_mid}, top={m_top}, width={f1['first_width']}, "
            f"spacing={f1['first_spacing']})")

        pb = printable_bbox(a1["echo"])
        flat = []
        for z, bb in f1["raft_bb"].items():
            if bb:
                flat.append(bb)
        area_ok = (pb is not None and bool(flat)
                   and all(bb[0] >= pb[0] - 0.01 and bb[1] >= pb[1] - 0.01
                           and bb[2] <= pb[2] + 0.01 and bb[3] <= pb[3] + 0.01
                           for bb in flat))
        results["筏层不超打印区域"] = (
            f"PASS (printable={pb}, raft_bboxes={flat})"
            if area_ok else
            f"FAIL (printable={pb}, raft_bboxes={flat})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
