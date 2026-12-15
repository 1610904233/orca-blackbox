#!/usr/bin/env python3
# m8x_267_shell_pattern_color_combo.py — 飞书基线 #267（工艺参数组合, P0）
# feishu: baseline#267
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加标准模型 > 立方体；
#       默认基准切片；设 top_shell_layers=5 / bottom_shell_layers=3 /
#       top_surface_pattern=concentric / bottom_surface_pattern=rectilinear /
#       top_color_penetration_layers=3 后重新切片。
# 预期: 组合写入正确、切片成功；顶/底实体层数分别为 5/3 层，图案按设置切换；
#       顶部颜色渗透 3 层，颜色边界与层号一致，模型外形不变。
#
# 实测口径（12-15）：
#   - 模型 = Add Primitive > Cube（27×27×27mm，136 层）；预设默认
#     top_shell_layers=5 / bottom_shell_layers=3 / top_surface_pattern=
#     monotonicline / bottom_surface_pattern=monotonic /
#     top_color_penetration_layers=5；组合实际改动
#     top_color_penetration_layers 5→3 与两个 surface pattern；
#   - Strength 页下拉控件是带当前值文本的 wxWindowNR（如 'Monotonic line'，
#     local x≈253）；点其中心消息点击开弹窗，弹窗项用真实点击选中；
#     顶部下拉含 Concentric，底部含 Rectilinear；
#   - 顶/底实体层数按层 TYPE 计：底部 z=0.25 Bottom surface + 0.45/0.65
#     Internal solid infill = 3 层，其后 Sparse infill；顶部 z=27.05 Top
#     surface + 26.45/26.65/26.85 Internal solid infill + 26.25 Internal
#     Bridge = 5 层，26.05 起 Sparse infill；
#   - 图案：顶部 concentric 为轴对齐同心环（H/V 长度≈相等，无 45° 斜线），
#     基线 monotonicline 全 45° 斜线；底部 rectilinear 首层为 45° 平行直线
#     （27mm 凸方形上 monotonic 与 rectilinear 路径逐段一致——实测首层
#     153 段完全相同，故底部以 echo+直线指纹判，顶面以几何切换判）；
#   - 颜色渗透：top_color_penetration_layers=3 回读；单色立方体 T1=0，
#     无涂色边界；顶 3 层均在 5 层顶壳内；
#   - 外形：外墙包围盒 26.580×26.580mm、136 层、Zmax 27.05 均不变；
#     顶层以下挤出总量不变（实测切片器偶发在顶层相邻内实心层有 ~0.02%
#     微小段差异，属非确定性；总量对比容忍 <=0.5%）。
#
# 录像: artifacts/shots/m8x_267_shell_pattern_color_combo/m8x_267_shell_pattern_color_combo_run.mp4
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

LOG = "[m8x267]"
KEYS = ("top_shell_layers", "bottom_shell_layers", "top_surface_pattern",
        "bottom_surface_pattern", "top_color_penetration_layers",
        "bottom_color_penetration_layers")
OCR_BUDGET = 180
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


def dir_stats(segs):
    """Pattern fingerprint: H/V/D length split + angle histogram."""
    by = Counter()
    angs = Counter()
    nlong = 0
    for s in segs:
        dx, dy = s["x"] - s["x0"], s["y"] - s["y0"]
        ln = math.hypot(dx, dy)
        if ln <= 0.2:
            continue
        if ln >= 1.0:
            nlong += 1
        angs[round(math.degrees(math.atan2(dy, dx)) % 180, 1)] += 1
        if abs(dx) >= 2.0 * abs(dy):
            by["H"] += ln
        elif abs(dy) >= 2.0 * abs(dx):
            by["V"] += ln
        else:
            by["D"] += ln
    tot = sum(by.values()) or 1.0
    h, v = by["H"], by["V"]
    return dict(n=len(segs), long=nlong, H=h, V=v, D=by["D"],
                frac_hv=(h + v) / tot, frac_diag=by["D"] / tot,
                hv_ratio=(min(h, v) / max(h, v)) if max(h, v) else 1.0,
                angles=angs.most_common(4))


def shell_layer_counts(layers):
    """Solid shell layers at bottom/top from per-layer TYPE sets."""
    zs = sorted(layers)
    bottom = 0
    bottom_zs = []
    for z in zs:
        ts = {s["t"] for s in layers[z] if s["t"]}
        if not ts or ts <= {"Custom"}:
            continue
        if "Sparse infill" in ts:
            break
        if ts & {"Bottom surface", "Internal solid infill"}:
            bottom += 1
            bottom_zs.append(z)
    top = 0
    top_zs = []
    for z in reversed(zs):
        ts = {s["t"] for s in layers[z] if s["t"]}
        if not ts or ts <= {"Custom"}:
            continue
        if "Sparse infill" in ts:
            break
        if ts & {"Top surface", "Internal solid infill", "Internal Bridge"}:
            top += 1
            top_zs.append(z)
    return dict(bottom=bottom, top=top,
                bottom_zs=sorted(bottom_zs), top_zs=sorted(top_zs))


def layer_sig(layers):
    out = {}
    for z, segs in layers.items():
        out[round(z, 3)] = tuple(
            (s["t"], round(s["x0"], 3), round(s["y0"], 3),
             round(s["x"], 3), round(s["y"], 3), round(s["e"], 5))
            for s in segs)
    return out


def analyze(txt):
    echo, layers = parse_gcode(txt)
    type_len = Counter()
    bbox = [1e9, 1e9, -1e9, -1e9]
    obox = [1e9, 1e9, -1e9, -1e9]
    for z, segs in layers.items():
        for s in segs:
            if not s["t"]:
                continue
            type_len[s["t"]] += s["l"]
            bbox[0] = min(bbox[0], s["x0"], s["x"])
            bbox[1] = min(bbox[1], s["y0"], s["y"])
            bbox[2] = max(bbox[2], s["x0"], s["x"])
            bbox[3] = max(bbox[3], s["y0"], s["y"])
            if s["t"] == "Outer wall":
                obox[0] = min(obox[0], s["x0"], s["x"])
                obox[1] = min(obox[1], s["y0"], s["y"])
                obox[2] = max(obox[2], s["x0"], s["x"])
                obox[3] = max(obox[3], s["y0"], s["y"])
    zs = sorted(layers)
    top_zs = [z for z in zs if any(s["t"] == "Top surface"
                                   for s in layers[z])]
    bot_zs = [z for z in zs if any(s["t"] == "Bottom surface"
                                   for s in layers[z])]
    top_z = max(top_zs) if top_zs else (max(zs) if zs else None)
    bot_z = min(bot_zs) if bot_zs else (min(zs) if zs else None)
    top_surf = [s for s in layers.get(top_z, []) if s["t"] == "Top surface"]
    bot_surf = [s for s in layers.get(bot_z, []) if s["t"] == "Bottom surface"]
    t1 = len(re.findall(r"(?m)^T1\b", txt))
    t0 = len(re.findall(r"(?m)^T0\b", txt))
    layer_len = {round(z, 3): sum(s["l"] for s in segs)
                 for z, segs in layers.items()}
    return dict(echo=echo, nlayers=len(layers), zmax=max(zs) if zs else 0,
                type_len=type_len, bbox=bbox, obox=obox,
                top_z=top_z, bot_z=bot_z,
                top=dir_stats(top_surf), bot=dir_stats(bot_surf),
                shells=shell_layer_counts(layers),
                t0=t0, t1=t1, sig=layer_sig(layers),
                layer_len=layer_len)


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


def find_row(session, matcher, max_down=32):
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
    """Open Strength page with Advanced rows visible (top/bottom shells
    values + pattern combos). Toggles the Process Advanced switch only when
    the row is absent."""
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
        for dy in (10, -10, 14, -14):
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


def find_combo_control(session, y_row):
    """Painted option combos are wxWindowNR whose window text is the current
    value (e.g. 'Monotonic line'), centered on the OCR row."""
    from harness import process_panel as pp
    f = pp.frect(session)
    best = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "wxWindowNR" or not t.strip():
            continue
        if not pp.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        if not (100 <= w <= 220 and 14 <= hh <= 34):
            continue
        cy = (r[1] + r[3]) // 2 - f[1]
        if abs(cy - y_row) <= 16 and 180 <= lx <= 380:
            if best is None or abs(cy - y_row) < best[0]:
                best = (abs(cy - y_row), r, h, t.strip())
    if not best:
        return None
    return best[1], best[2], best[3]


def set_combo_pattern(session, matcher, target_words, tag):
    """Open a painted combo popup and real-click the target row; verify the
    control text changed. Returns (ok, before, after)."""
    from harness import export_util, mix_dialog_util as mdu, process_panel as pp
    from harness import winutil
    import numpy as np
    rect, y_row, txt = find_row(session, matcher)
    print(f"{LOG} {tag} row {txt!r} rect={rect} y={y_row}")
    if not y_row:
        return False, None, None
    hit = find_combo_control(session, y_row)
    if not hit:
        print(f"{LOG} {tag} combo control not found")
        return False, None, None
    r, h, cur = hit
    buf = ctypes.create_unicode_buffer(256)
    winutil.user32.GetWindowTextW(h, buf, 256)
    before = buf.value or cur
    print(f"{LOG} {tag} combo hwnd=0x{h:x} rect={r} cur={before!r}")
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    winutil.msg_click_screen(cx, cy, session.hwnd)
    popup = None
    for _ in range(20):
        popup = export_util.wait_popup(session.pid, timeout_s=0.5)
        if popup:
            break
    print(f"{LOG} {tag} popup={popup}")
    if not popup:
        return False, before, None
    pr, ph = popup[2], popup[3]
    time.sleep(0.8)
    words = []
    for _ in range(3):
        w, hgt, bgra = winutil.capture_window(ph)
        img = np.frombuffer(bgra, np.uint8).reshape(hgt, w, 4)[:, :, :3]
        words = mdu.ocr_words_img(img, scale=3)
        if words:
            break
        time.sleep(0.6)
    print(f"{LOG} {tag} popup words="
          f"{[(t, x, y) for t, x, y, ww, hh in words]}")
    texts = [t.lower() for t, *_ in words]
    tw = [x.lower() for x in target_words]
    n = len(tw)
    clicked = False
    for i in range(len(texts) - n + 1):
        if texts[i:i + n] != tw:
            continue
        toks = words[i:i + n]
        cys = [t[2] + t[4] / 2.0 for t in toks]
        if max(cys) - min(cys) > 14:
            continue
        x0 = min(t[1] for t in toks)
        x1 = max(t[1] + t[3] for t in toks)
        yc = int(sum(cys) / len(cys))
        winutil.user32.SetCursorPos(pr[0] + (x0 + x1) // 2, pr[1] + yc)
        time.sleep(0.15)
        winutil.real_click_screen(pr[0] + (x0 + x1) // 2, pr[1] + yc)
        print(f"{LOG} {tag} popup click {target_words} at "
              f"({(x0 + x1) // 2},{yc})")
        clicked = True
        break
    if not clicked:
        print(f"{LOG} {tag} target {target_words} not found in popup")
        winutil.user32.keybd_event(0x1B, 0, 0, 0)
        winutil.user32.keybd_event(0x1B, 0, 2, 0)
        time.sleep(0.5)
        return False, before, None
    time.sleep(1.5)
    hit2 = find_combo_control(session, y_row)
    if hit2:
        buf = ctypes.create_unicode_buffer(256)
        winutil.user32.GetWindowTextW(hit2[1], buf, 256)
        after = buf.value or hit2[2]
    else:
        after = None
    print(f"{LOG} {tag} after control={after!r}")
    return bool(after and target_words[0].lower() in after.lower()), \
        before, after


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
    g0 = Path(args.datadir).parent / "m8x_267_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_267_g1.gcode"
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
                  f"zmax={a0['zmax']} outer_bbox={a0['obox']}")
            print(f"{LOG} baseline top={a0['top']} bot={a0['bot']}")
            print(f"{LOG} baseline shells={a0['shells']} "
                  f"t0={a0['t0']} t1={a0['t1']}")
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

        ok_tl, old_tl, new_tl = set_row_float(
            session, lambda t: "top shell layers" in t, "5")
        print(f"{LOG} top_shell_layers {old_tl!r}->{new_tl!r} ok={ok_tl}")
        time.sleep(1.5)
        ok_bl, old_bl, new_bl = set_row_float(
            session, lambda t: "bottom shell layers" in t, "3")
        print(f"{LOG} bottom_shell_layers {old_bl!r}->{new_bl!r} "
              f"ok={ok_bl}")
        time.sleep(1.5)
        ok_pen, old_pen, new_pen = set_row_float(
            session, lambda t: "paint penetration" in t and "top" in t, "3")
        print(f"{LOG} top_color_penetration_layers {old_pen!r}->{new_pen!r} "
              f"ok={ok_pen}")
        time.sleep(1.5)
        ok_tp, old_tp, new_tp = set_combo_pattern(
            session, lambda t: "top surface pattern" in t,
            ["Concentric"], "top_pattern")
        print(f"{LOG} top_surface_pattern {old_tp!r}->{new_tp!r} "
              f"ok={ok_tp}")
        time.sleep(1.5)
        ok_bp, old_bp, new_bp = set_combo_pattern(
            session, lambda t: "bottom surface pattern" in t,
            ["Rectilinear"], "bottom_pattern")
        print(f"{LOG} bottom_surface_pattern {old_bp!r}->{new_bp!r} "
              f"ok={ok_bp}")
        time.sleep(2.5)
        ui_ok = all((ok_tl, ok_bl, ok_pen, ok_tp, ok_bp))
        results["5 项外壳参数写入"] = (
            f"PASS (top_layers={new_tl}, bottom_layers={new_bl}, "
            f"penetration={new_pen}, top_pattern={new_tp}, "
            f"bottom_pattern={new_bp})"
            if ui_ok else
            f"FAIL (tl={ok_tl}/{new_tl}, bl={ok_bl}/{new_bl}, "
            f"pen={ok_pen}/{new_pen}, tp={ok_tp}/{new_tp}, "
            f"bp={ok_bp}/{new_bp})")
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
                  f"zmax={a1['zmax']} outer_bbox={a1['obox']}")
            print(f"{LOG} combo top={a1['top']} bot={a1['bot']}")
            print(f"{LOG} combo shells={a1['shells']} "
                  f"t0={a1['t0']} t1={a1['t1']}")
            print(f"{LOG} combo types="
                  f"{[(t, round(v, 1)) for t, v in a1['type_len'].most_common(8)]}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(a1['echo']) if a1 else 0} keys, "
            f"layers={a1['nlayers'] if a1 else 0})"
            if sliced1 and ok1 and a1 and a1["echo"] and a1["nlayers"]
            else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        want = {"top_shell_layers": "5", "bottom_shell_layers": "3",
                "top_surface_pattern": "concentric",
                "bottom_surface_pattern": "rectilinear",
                "top_color_penetration_layers": "3"}
        echo_ok = all(str(a1["echo"].get(k, "")).strip().lower() == v
                      for k, v in want.items())
        results["G-code 回读 5 项外壳参数"] = (
            f"PASS (echo={a1['echo']})" if echo_ok
            else f"FAIL (echo={a1['echo']})")

        sh = a1["shells"]
        shells_ok = (sh["top"] == 5 and sh["bottom"] == 3
                     and a0["shells"]["top"] == 5
                     and a0["shells"]["bottom"] == 3)
        results["顶/底实体层数分别为5/3层"] = (
            f"PASS (top={sh['top']} layers z={sh['top_zs']}, "
            f"bottom={sh['bottom']} layers z={sh['bottom_zs']})"
            if shells_ok else
            f"FAIL (base top={a0['shells']['top']}/bottom="
            f"{a0['shells']['bottom']}, combo top={sh['top']}/"
            f"bottom={sh['bottom']})")

        # top surface pattern: baseline diagonal lines -> combo axis-aligned
        # concentric loops (H/V comparable, no diagonal)
        t0, t1 = a0["top"], a1["top"]
        top_pat_ok = (t0["frac_diag"] >= 0.9
                      and t1["frac_hv"] >= 0.9 and t1["frac_diag"] <= 0.1
                      and t1["hv_ratio"] >= 0.9)
        results["顶面图案切换为同心（concentric）"] = (
            f"PASS (base diag={t0['frac_diag']:.2f}, combo H/V="
            f"{t1['H']:.1f}/{t1['V']:.1f} ratio={t1['hv_ratio']:.2f}, "
            f"n={t0['n']}->{t1['n']})"
            if top_pat_ok else
            f"FAIL (base={t0}, combo={t1})")

        # bottom surface pattern: rectilinear echoes + straight 45° lines
        b0, b1 = a0["bot"], a1["bot"]
        bot_pat_ok = (str(a1["echo"].get("bottom_surface_pattern", ""))
                      .lower() == "rectilinear"
                      and b1["frac_diag"] >= 0.9 and b1["n"] >= 50)
        results["底面图案切换为rectilinear（直线填充）"] = (
            f"PASS (echo={a1['echo'].get('bottom_surface_pattern')}, "
            f"bot diag={b1['frac_diag']:.2f}, n={b1['n']})"
            if bot_pat_ok else
            f"FAIL (echo={a1['echo'].get('bottom_surface_pattern')}, "
            f"bot={b1})")

        # top color penetration: echo=3; single-material cube has no T1
        # color boundary; top 3 layers are within the 5 solid top layers
        pen = int(a1["echo"].get("top_color_penetration_layers", "0") or 0)
        top3 = a1["shells"]["top_zs"][-3:]
        top3_ok = (len(top3) == 3
                   and abs(round(top3[-1], 2) - round(a1["zmax"], 2)) <= 0.01
                   and abs((top3[-1] - top3[0]) - 0.4) <= 0.11)
        color_ok = (pen == 3 and a1["t1"] == 0 and top3_ok
                    and sh["top"] >= pen)
        results["顶部颜色渗透3层，颜色边界与层号一致"] = (
            f"PASS (echo={pen}, T1={a1['t1']}, top_solid={sh['top']}, "
            f"top3_z={top3})"
            if color_ok else
            f"FAIL (echo={pen}, T1={a1['t1']}, shells={sh})")

        # model dims unchanged
        w0 = a0["obox"][2] - a0["obox"][0]
        h0 = a0["obox"][3] - a0["obox"][1]
        w1 = a1["obox"][2] - a1["obox"][0]
        h1 = a1["obox"][3] - a1["obox"][1]
        size_ok = (abs(w1 - w0) <= 0.1 and abs(h1 - h0) <= 0.1
                   and a1["nlayers"] == a0["nlayers"]
                   and abs(a1["zmax"] - a0["zmax"]) <= 0.01)
        results["模型外形不变"] = (
            f"PASS ({w0:.3f}x{h0:.3f}->{w1:.3f}x{h1:.3f}, "
            f"layers={a1['nlayers']}, zmax={a1['zmax']:.2f})"
            if size_ok else
            f"FAIL ({w0:.3f}x{h0:.3f}->{w1:.3f}x{h1:.3f}, "
            f"layers={a0['nlayers']}->{a1['nlayers']}, "
            f"zmax={a0['zmax']}->{a1['zmax']})")

        # non-top layers: total extrusion length within 0.5% (slicer can
        # emit tiny nondeterministic solid-infill segment splits)
        zs = sorted(set(a0["sig"]) | set(a1["sig"]))
        changed = [z for z in zs if a0["sig"].get(z) != a1["sig"].get(z)]
        tz = round(a1["top_z"], 3)
        l0 = sum(v for z, v in a0["layer_len"].items() if z != tz)
        l1 = sum(v for z, v in a1["layer_len"].items() if z != tz)
        ratio = abs(l1 - l0) / l0 if l0 else 1.0
        non_target_ok = ratio <= 0.005
        results["非目标层挤出总量不变（顶层除外≤0.5%）"] = (
            f"PASS (len {l0:.1f}->{l1:.1f}, diff={ratio:.4%}, "
            f"changed_layers={changed[:6]})"
            if non_target_ok else
            f"FAIL (len {l0:.1f}->{l1:.1f}, diff={ratio:.4%}, "
            f"changed_layers={changed[:10]})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
