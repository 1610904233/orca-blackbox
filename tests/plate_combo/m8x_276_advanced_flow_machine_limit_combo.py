#!/usr/bin/env python3
# m8x_276_advanced_flow_machine_limit_combo.py — 飞书基线 #276（工艺参数组合, P0）
# feishu: baseline#276
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加标准模型 > 立方体；默认基准切片；
#       设 outer_wall_speed=700 / layer_height=0.20 /
#       outer_wall_line_width=0.42 / filament_max_volumetric_speed=15 /
#       machine_max_speed_x=500 后重新切片。
# 预期（用户 12-16 依 2.4.2 参考 G-code 更新）:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、外墙受体积流量限制：无层冷却降速层F≈12177（约203mm/s），
#          其余层受默认层冷却降速到约F≈3745~3770。
#       3、全文件F不超过30000（机器X轴500mm/s），超限部分降速且
#          路径/挤出量不变。
#
# 实测口径（12-16，最新包 orca250_1215_adb6e40，与用户 2.4.2 参考
#           276.gcode 一致）：
#   - 模型 = Add Primitive > Cube；预设默认 outer_wall_speed=200 /
#     layer_height=0.2 / outer_wall_line_width=0.42 /
#     filament_max_volumetric_speed=12 / machine_max_speed_x=500；
#   - 组合写入：Speed>Other layers 的 Outer wall 200→700；Quality 页
#     第 1 个 float Edit（Layer height）0.2→0.20、Line 组 Outer 0.42；
#     材质设置对话框（Advanced 已开则不再点，否则点 Advanced 右侧开关；
#     滚到底）Max volumetric speed 12→15；Printer settings 铅笔 →
#     Motion ability 标签（标签名被对话框右缘裁切，点击 'M' 词即可）→
#     Maximum speed X 字段 500；
#   - G-code 回读（首挤出机）: outer_wall_speed=700 /
#     layer_height=0.2 / outer_wall_line_width=0.42 /
#     filament_max_volumetric_speed=15 / machine_max_speed_x=500；
#   - 体积流量限速：Orca 按圆角线材截面积算流量
#     (0.42*0.2 - 0.2^2*(1-pi/4))*0.98 ≈ 0.07391 mm²，
#     15/0.07391≈202.95mm/s → F≈12177（基线 12 → F9742，比值1.25）；
#   - 中间层默认层冷却继续降速：外墙主导 F≈3752/3770（基线 3753/3771；
#     2.4.2 参考为 3745/3755）；首层外墙 F3000；
#   - 全文件最大 F=30000（500mm/s，travel_speed 500），未超过
#     machine_max_speed_x=500；9664 条移动、总挤出 76487.0、bbox 与
#     各特征挤出长度不变（仅挤出 F 变化：内部实心 9720→12150、
#     顶面 9646→12000 同受容积上限提升）。
#
# 录像: artifacts/shots/m8x_276_advanced_flow_machine_limit_combo/m8x_276_advanced_flow_machine_limit_combo_run.mp4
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

LOG = "[m8x276]"
KEYS = ("outer_wall_speed", "layer_height", "outer_wall_line_width",
        "filament_max_volumetric_speed", "machine_max_speed_x",
        "machine_max_speed_y", "inner_wall_speed", "sparse_infill_speed",
        "travel_speed")
OCR_BUDGET = 200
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
    cur_z = 0.0
    cur_type = None
    x = y = None
    f_now = None
    outer_flen = defaultdict(float)
    outer_len_by_z = defaultdict(float)
    type_len = defaultdict(float)
    type_flen = defaultdict(lambda: defaultdict(float))
    bbox = [1e9, 1e9, -1e9, -1e9]
    ext_tot = 0.0
    trv_tot = 0.0
    all_fmax = 0.0
    moves = 0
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
        mg = re.match(r"(G0|G1|G2|G3)\b(.*)$", s)
        if not mg:
            continue
        g = mg.group(1)
        rest = mg.group(2)
        mf = re.search(r"\bF(-?[0-9.]+)", rest)
        if mf:
            f_now = float(mf.group(1))
            all_fmax = max(all_fmax, f_now)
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
        moves += 1
        if epos and l > 0.5:
            z = round(cur_z, 3)
            f = round(f_now or 0)
            type_len[cur_type] += l
            type_flen[cur_type][f] += l
            ext_tot += l
            if cur_type != "Custom":
                bbox[0] = min(bbox[0], x, nx)
                bbox[1] = min(bbox[1], y, ny)
                bbox[2] = max(bbox[2], x, nx)
                bbox[3] = max(bbox[3], y, ny)
            if cur_type == "Outer wall":
                outer_flen[f] += l
                outer_len_by_z[z] += l
        elif me is None and l > 0.5:
            trv_tot += l
        x, y = nx, ny
    return dict(echo=echo, outer_flen=dict(outer_flen),
                outer_len_by_z=dict(outer_len_by_z),
                type_len=dict(type_len), bbox=bbox,
                ext_tot=ext_tot, trv_tot=trv_tot,
                all_fmax=all_fmax, moves=moves)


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


def find_speed_row(session, matcher, max_down=40):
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
            print(f"{LOG} OCR budget exceeded")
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
                return toks[0], y_row, txt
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


def set_speed_row(session, matcher, value, tag):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    rect, y_row, txt = find_speed_row(session, matcher)
    print(f"{LOG} {tag} row={txt!r} y={y_row}")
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


def set_material_volumetric(session, value="15"):
    from harness import winutil, mix_dialog_util as mdu
    import material_settings_util as M
    dlg = M.open_dialog(session)
    print(f"{LOG} mat_dlg={dlg}")
    if not dlg:
        return False, None, None, None
    rows0 = M.rows_of(M.capture_words(dlg))
    top_txt = " ".join(t for y, t in rows0 if y < 120).lower()
    adv_on = "multimaterial" in top_txt and "dependencies" in top_txt
    print(f"{LOG} mat_adv_on={adv_on}")
    if not adv_on:
        M.click_advanced_right(session, dlg)
        time.sleep(1.0)
    for _ in range(6):
        M.wheel_dialog(dlg, 3, -120)
        time.sleep(0.3)
    rows = M.rows_of(M.capture_words(dlg))
    hit = next((y for y, txt in rows
                if "volumetric" in txt.lower()
                and "max" in txt.lower()), None)
    print(f"{LOG} volumetric row_y={hit}")
    if hit is None:
        return False, None, None, dlg
    ox, oy = winutil.client_to_screen(dlg, 0, 0)
    old = None
    for k in M.all_children(dlg):
        if winutil.window_class(k) != "Edit":
            continue
        r = winutil.window_rect(k)
        cy = (r[1] + r[3]) // 2 - oy
        if abs(cy - hit) <= 18:
            old = mdu.edit_value(k)
            break
    ok = M.set_speed_edit(session, dlg, hit, value)
    time.sleep(0.5)
    rows2 = M.rows_of(M.capture_words(dlg))
    row_after = next((txt for y, txt in rows2
                      if "volumetric" in txt.lower()
                      and "max" in txt.lower()), None)
    print(f"{LOG} mat volumetric old={old!r} ok={ok} "
          f"row_after={row_after!r}")
    return ok, old, row_after, dlg


def open_printer_motion(session):
    import numpy as np
    from harness import winutil, mixing_util, mix_dialog_util as mdu
    winutil.real_click_screen(383, 158)
    time.sleep(1.8)
    tops = list(mixing_util.toplevel(session.pid))
    pdlg = next((h for c, t, r, h in tops
                 if c == "#32770"
                 and "printer settings" in (t or "").lower()), None)
    print(f"{LOG} printer_dlg={pdlg}")
    if not pdlg:
        return None
    winutil.force_set_foreground(pdlg)
    time.sleep(0.3)
    mdu._send_keys([(0x11, False), (0x09, False),
                    (0x09, True), (0x11, True)])
    time.sleep(0.9)
    w, h, bgra = winutil.capture_window(pdlg)
    img = np.frombuffer(bgra, np.uint8).reshape(h, w, 4)[:, :, :3]
    words = mdu.ocr_words_img(img, scale=3)
    for wd, x, y, ww, hh in words:
        if 45 <= y <= 90 and ("motion" in wd.lower()
                              or wd.strip().upper() == "M"):
            sx, sy = winutil.client_to_screen(pdlg, x + ww // 2, y + hh // 2)
            winutil.real_click_screen(sx, sy)
            time.sleep(1.5)
            print(f"{LOG} clicked Motion tab word={wd!r} @({sx},{sy})")
            return pdlg
    return pdlg


def set_printer_max_speed_x(session, pdlg, value="500"):
    from harness import winutil, mix_dialog_util as mdu
    import material_settings_util as M
    rows = M.rows_of(M.capture_words(pdlg))
    hit = next((y for y, txt in rows if "speed x" in txt.lower()), None)
    print(f"{LOG} speed_x row_y={hit}")
    if hit is None:
        return False, None, None
    old = None
    target = None
    ox, oy = winutil.client_to_screen(pdlg, 0, 0)
    for k in M.all_children(pdlg):
        if winutil.window_class(k) != "Edit":
            continue
        r = winutil.window_rect(k)
        cy = (r[1] + r[3]) // 2 - oy
        if abs(cy - hit) <= 18:
            old = mdu.edit_value(k)
            target = (k, r)
            break
    if not target:
        return False, old, value
    k, r = target
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    winutil.real_click_with_foreground(pdlg, cx, cy)
    time.sleep(0.4)
    mdu._send_keys([(0x11, False), (0x41, False), (0x41, True),
                    (0x11, True)])
    mdu._send_keys([(0x2E, False), (0x2E, True)])
    time.sleep(0.2)
    mdu._send_chars(str(value))
    time.sleep(0.3)
    mdu._send_keys([(0x0D, False), (0x0D, True)])
    time.sleep(0.8)
    live = mdu.edit_value(k)
    ok = bool(live and live.strip() == str(value))
    print(f"{LOG} machine_max_speed_x old={old!r} live={live!r} ok={ok}")
    return ok, old, value


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp, winutil
    from m2_slice_chain import wait_slicing_done
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    g0 = Path(args.datadir).parent / "m8x_276_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_276_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_cube = add_cube(session)
        info0 = m7.object_info_text(session)
        results["添加标准模型 立方体"] = (
            f"PASS (info={info0[:50]!r})"
            if ok_cube and "cube" in info0.lower()
            else f"FAIL (ok={ok_cube}, info={info0[:60]!r})")
        if not results["添加标准模型 立方体"].startswith("PASS"):
            return m7.m7_verdict(results)

        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=300)
        ok0, _b0 = export_and_check(session, g0, timeout_s=120)
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        a0 = parse_gcode(txt0) if txt0 else None
        if a0:
            print(f"{LOG} baseline echo="
                  f"{ {k: first_val(a0['echo'].get(k)) for k in KEYS[:5]} }")
            print(f"{LOG} baseline outer_top="
                  f"{sorted(a0['outer_flen'].items(), key=lambda kv: -kv[1])[:6]} "
                  f"fmax={a0['all_fmax']} moves={a0['moves']} "
                  f"ext={a0['ext_tot']:.1f} bbox={[round(v, 2) for v in a0['bbox']]}")
        results["基准切片+导出"] = (
            f"PASS (echo={len(a0['echo']) if a0 else 0} keys)"
            if sliced0 and ok0 and a0 and a0["echo"] and a0["moves"]
            else "FAIL")
        if not results["基准切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        pp.ensure_advanced(session, want=True)
        qtab = pp.click_tab(session, "Quality", "height")
        results["Quality 参数页"] = "PASS" if qtab else "FAIL"
        if not qtab:
            return m7.m7_verdict(results)

        qres = {}
        eds = pp.float_edits_in_view(session)
        print(f"{LOG} quality floats="
              f"{[(e[2], round(e[0][1])) for e in eds[:3]]}")
        ok_lh = old_lh = new_lh = None
        if eds:
            old_lh = eds[0][2]
            new_lh = pp.real_edit_set(session, eds[0][0], eds[0][1], "0.20")
            pp.neutralize_focus(session)
            ok_lh = bool(new_lh and new_lh.startswith("0.2"))
        qres["layer_height"] = (bool(ok_lh), old_lh, new_lh)
        time.sleep(1.5)
        vp = pp.options_viewport(session)
        if vp:
            pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
            time.sleep(0.6)
        ok_lw, old_lw, new_lw = pp.set_option_float(
            session, "Outer", "0.42", group_substr="Line")
        qres["outer_wall_line_width"] = (ok_lw, old_lw, new_lw)
        print(f"{LOG} quality writes: lh={qres['layer_height']} "
              f"lw={qres['outer_wall_line_width']}")
        time.sleep(1.5)

        stab = pp.click_tab(session, "Speed", "first layer")
        results["Speed 参数页"] = "PASS" if stab else "FAIL"
        if not stab:
            return m7.m7_verdict(results)
        ok_ow, old_ow, new_ow = set_speed_row(
            session,
            lambda t: "outer wall" in t and "200" in t,
            "700", "outer_wall_speed")
        print(f"{LOG} outer_wall_speed {old_ow!r}->{new_ow!r} ok={ok_ow}")
        time.sleep(1.5)

        ok_mv, old_mv, row_mv, mdlg = set_material_volumetric(session, "15")
        if mdlg:
            winutil.close_window(mdlg)
            time.sleep(1.8)
        pdlg = open_printer_motion(session)
        ok_px, old_px, _v = False, None, None
        if pdlg:
            ok_px, old_px, _v = set_printer_max_speed_x(
                session, pdlg, "500")
            winutil.close_window(pdlg)
            time.sleep(1.8)
        all_ui = (bool(ok_lh) and bool(ok_lw) and ok_ow and ok_mv
                  and ok_px)
        results["5 项组合参数写入"] = (
            f"PASS (layer_height={new_lh}, outer_width={new_lw}, "
            f"outer_speed={new_ow}, max_volumetric={old_mv}->"
            f"{row_mv}, machine_max_speed_x={old_px}->500)"
            if all_ui else
            f"FAIL (lh={qres['layer_height']}, lw={qres['outer_wall_line_width']}, "
            f"ow={ok_ow}/{new_ow}, mv={ok_mv}/{old_mv}/{row_mv}, "
            f"px={ok_px}/{old_px})")
        if not all_ui:
            return m7.m7_verdict(results)
        time.sleep(2.0)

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
                  f"{ {k: first_val(a1['echo'].get(k)) for k in KEYS[:5]} }")
            print(f"{LOG} combo outer_top="
                  f"{sorted(a1['outer_flen'].items(), key=lambda kv: -kv[1])[:6]} "
                  f"fmax={a1['all_fmax']} moves={a1['moves']} "
                  f"ext={a1['ext_tot']:.1f} bbox={[round(v, 2) for v in a1['bbox']]}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(a1['echo']) if a1 else 0} keys)"
            if sliced1 and ok1 and a1 and a1["echo"] and a1["moves"]
            else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        want = {"outer_wall_speed": "700", "layer_height": "0.2",
                "outer_wall_line_width": "0.42",
                "filament_max_volumetric_speed": "15",
                "machine_max_speed_x": "500"}
        echo_bad = {k: first_val(a1["echo"].get(k))
                    for k, v in want.items()
                    if first_val(a1["echo"].get(k)) != v}
        keep = ("inner_wall_speed", "sparse_infill_speed", "travel_speed")
        keep_bad = {k: (first_val(a0["echo"].get(k)),
                        first_val(a1["echo"].get(k)))
                    for k in keep
                    if first_val(a0["echo"].get(k))
                    != first_val(a1["echo"].get(k))}
        results["G-code 回读 5 项参数"] = (
            f"PASS (target={ {k: first_val(a1['echo'].get(k)) for k in want} }, "
            f"keep={ {k: first_val(a1['echo'].get(k)) for k in keep} })"
            if not echo_bad and not keep_bad else
            f"FAIL (bad={echo_bad}, keep_bad={keep_bad})")

        of = a1["outer_flen"]
        of0 = a0["outer_flen"]
        max_f = max(of)
        max_len = of[max_f]
        base_max = max(of0) if of0 else 0
        cap_ok = (abs(max_f - 12177) <= 5 and max_len >= 500
                  and abs(base_max - 9742) <= 5)
        results["外墙体积流量限速F≈12177（约203mm/s）"] = (
            f"PASS (combo maxF={max_f}, len={max_len:.1f}mm, "
            f"baseline maxF={base_max}, ratio={max_f / base_max:.2f})"
            if cap_ok else
            f"FAIL (combo outer={of}, baseline maxF={base_max})")

        cool = [(f, ln) for f, ln in of.items()
                if 3700 <= f <= 3800 and ln >= 5000]
        cool_ok = (len(cool) >= 2
                   and sum(ln for _f, ln in cool) / max(sum(of.values()),
                                                        1.0) > 0.9)
        results["层冷却层外墙F≈3745~3770"] = (
            "PASS (" + ", ".join(f"F{f}={ln:.1f}mm"
                                 for f, ln in sorted(cool)) + ")"
            if cool_ok else
            f"FAIL (outer={ {f: round(v, 1) for f, v in of.items()} })")

        fmax_ok = (a1["all_fmax"] <= 30000 + 1e-6
                   and abs(a1["all_fmax"] - 30000) <= 1e-6
                   and first_val(a1["echo"].get("machine_max_speed_x")) == "500")
        results["全文件F不超过30000（机器X轴500mm/s）"] = (
            f"PASS (all_fmax={a1['all_fmax']:.0f}, "
            f"machine_max_speed_x={first_val(a1['echo'].get('machine_max_speed_x'))})"
            if fmax_ok else
            f"FAIL (all_fmax={a1['all_fmax']}, "
            f"machine_max_speed_x={a1['echo'].get('machine_max_speed_x')})")

        w0 = a0["bbox"][2] - a0["bbox"][0]
        h0 = a0["bbox"][3] - a0["bbox"][1]
        w1 = a1["bbox"][2] - a1["bbox"][0]
        h1 = a1["bbox"][3] - a1["bbox"][1]
        ext_delta = abs(a1["ext_tot"] - a0["ext_tot"]) / max(
            a0["ext_tot"], 1.0)
        type_delta = {}
        for t in sorted(set(a0["type_len"]) | set(a1["type_len"])):
            l0 = a0["type_len"].get(t, 0.0)
            l1 = a1["type_len"].get(t, 0.0)
            if abs(l1 - l0) > max(1.0, l0 * 0.005):
                type_delta[t] = (round(l0, 1), round(l1, 1))
        zs = sorted(set(a0["outer_len_by_z"]) | set(a1["outer_len_by_z"]))
        zdiff = [z for z in zs
                 if abs(a0["outer_len_by_z"].get(z, 0)
                        - a1["outer_len_by_z"].get(z, 0)) > 0.01]
        path_ok = (abs(w1 - w0) <= 0.1 and abs(h1 - h0) <= 0.1
                   and a1["moves"] == a0["moves"]
                   and ext_delta <= 0.001 and not type_delta
                   and not zdiff)
        results["路径与挤出量不变"] = (
            f"PASS (bbox {w0:.2f}x{h0:.2f}->{w1:.2f}x{h1:.2f}, "
            f"moves={a1['moves']}, ext_delta={ext_delta:.3%}, "
            f"outer_z_diff={len(zdiff)})"
            if path_ok else
            f"FAIL (bbox {w0:.2f}x{h0:.2f}->{w1:.2f}x{h1:.2f}, "
            f"moves={a0['moves']}->{a1['moves']}, "
            f"ext_delta={ext_delta:.3%}, type_delta={type_delta}, "
            f"z_diff={len(zdiff)})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
