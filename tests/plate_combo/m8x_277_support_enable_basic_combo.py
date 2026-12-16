#!/usr/bin/env python3
# m8x_277_support_enable_basic_combo.py — 飞书基线 #277（工艺参数组合, P0）
# feishu: baseline#277
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 欧特克FDM测试；
#       默认基准切片；设 enable_support=1 / support_threshold_angle=45 /
#       support_type=normal(auto) / support_on_build_plate_only=0 /
#       support_critical_regions_only=0 后重新切片。
# 预期（用户原表，与实测一致）:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、超过45°的悬垂生成支撑，结构为normal(auto)（普通自动）。
#       3、允许支撑从模型表面起枝，完整覆盖关键和非关键悬垂。
#
# 实测口径（12-16，最新包 orca250_1215_adb6e40）：
#   - 模型 = Add Handy models > Autodesk FDM Test；预设默认
#     enable_support=0 / support_threshold_angle=30 /
#     support_type=tree(auto)（0.20 Standard 覆盖 common 的 normal(auto)）/
#     support_on_build_plate_only=0 / support_critical_regions_only=0；
#   - Support 页：Enable support 复选框 ON 后渲染完整支持项；Type 下拉
#     是自绘 wxWindowNR（标题即当前值），弹窗行顺序 Normal(auto) /
#     Tree(auto) / Normal(manual) / Tree(manual)，点击 Normal(auto) 行
#     用直接投递到弹窗 HWND 的 WM_LBUTTONDOWN/UP（弹窗为顶层窗口，
#     msg_click_screen 带主窗口 root 无法命中）；切到 normal(auto) 后
#     'Support critical regions only' 行隐藏（值仍为默认 0），因此在
#     Tree(auto) 状态下先把 on_build_plate_only / critical_regions_only
#     确认为 0 再切换类型；Threshold angle 30→45；
#   - 组合 echo：enable_support=1 / support_threshold_angle=45 /
#     support_type=normal(auto) / support_style=default /
#     support_on_build_plate_only=0 / support_critical_regions_only=0；
#   - 组合 G-code 支撑：Support 204206.3mm + Support interface 39133.5mm
#     + Support transition 6009.4mm = 249349.2mm，249 层（z 0.25..49.85）；
#   - 悬垂覆盖：模型 Overhang wall 47 层共 1601.8mm；同一层或下方
#     1~2 层内 2mm 半径存在支撑的悬垂采样长度 1598.7mm（99.8%）；
#   - 模型表面起枝：支撑层中「下层 2mm 内无支撑、但存在模型」的新起
#     支撑采样点 387 个（9 个不同高度层，首起 1.45mm），对应
#     support_on_build_plate_only=0；
#   - 基线 support=0（无支撑）。
#
# 录像: artifacts/shots/m8x_277_support_enable_basic_combo/m8x_277_support_enable_basic_combo_run.mp4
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

LOG = "[m8x277]"
KEYS = ("enable_support", "support_threshold_angle", "support_type",
        "support_style", "support_on_build_plate_only",
        "support_critical_regions_only", "support_top_z_distance",
        "support_bottom_z_distance", "support_object_xy_distance",
        "detect_overhang_wall")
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


def parse_gcode(txt):
    echo = parse_echo(txt)
    cur_type = None
    cur_z = 0.0
    x = y = None
    type_len = defaultdict(float)
    type_layers = defaultdict(set)
    support_layers = defaultdict(list)
    model_layers = defaultdict(list)
    overhangs = defaultdict(list)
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
        if not s.startswith(("G1 ", "G0 ")):
            continue
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        me = re.search(r"\bE(-?[0-9.]+)", s)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if not (me and float(me.group(1)) > 0
                and nx is not None and ny is not None and x is not None):
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y)
        if not cur_type or l <= 1e-6:
            x, y = nx, ny
            continue
        z = round(cur_z, 3)
        type_len[cur_type] += l
        type_layers[cur_type].add(z)
        seg = (x, y, nx, ny)
        if "support" in cur_type.lower():
            support_layers[z].append(seg)
        else:
            model_layers[z].append(seg)
            if cur_type == "Overhang wall":
                overhangs[z].append(seg)
        x, y = nx, ny
    return dict(echo=echo, type_len=dict(type_len),
                type_layers={k: sorted(v) for k, v in type_layers.items()},
                support_layers=support_layers, model_layers=model_layers,
                overhangs=overhangs)


def sample_seg_grid(segs, step=1.0):
    pts = set()
    for x0, y0, x1, y1 in segs:
        l = math.hypot(x1 - x0, y1 - y0)
        n = max(1, int(l / step))
        for i in range(n + 1):
            t = i / n
            x = x0 + (x1 - x0) * t
            y = y0 + (y1 - y0) * t
            pts.add((round(x), round(y)))
    return pts


def near(pts, x, y, rad=2):
    xi, yi = round(x), round(y)
    for dx in range(-rad, rad + 1):
        for dy in range(-rad, rad + 1):
            if (xi + dx, yi + dy) in pts:
                return True
    return False


def support_facts(g):
    sl = g["support_layers"]
    zs = sorted(sl)
    sup_types = {t: round(g["type_len"][t], 1) for t in g["type_len"]
                 if "support" in t.lower()}
    sup_len = sum(g["type_len"].get(t, 0) for t in g["type_len"]
                  if "support" in t.lower())
    grids = {z: sample_seg_grid(segs) for z, segs in sl.items()}
    model_grids = {z: sample_seg_grid(segs, 1.5)
                   for z, segs in g["model_layers"].items()}
    starts = []
    starts_on_model = 0
    zs_all = sorted(set(grids) | set(model_grids))
    for z in zs:
        prevs = [q for q in zs_all if q < z - 1e-6]
        pz = prevs[-1] if prevs else None
        if pz is None:
            continue
        prev_sup = grids.get(pz, set())
        prev_mod = model_grids.get(pz, set())
        cnt = 0
        for x, y in grids[z]:
            if (not near(prev_sup, x, y, 2)
                    and near(prev_mod, x, y, 2)):
                cnt += 1
        if cnt:
            starts.append((z, cnt))
        starts_on_model += cnt
    oh_total = 0.0
    oh_hit = 0.0
    for z in sorted(g["overhangs"]):
        sgrids = []
        for zz in (z, round(z - 0.2, 3), round(z - 0.4, 3)):
            if zz in grids:
                sgrids.append(grids[zz])
        for x0, y0, x1, y1 in g["overhangs"][z]:
            l = math.hypot(x1 - x0, y1 - y0)
            oh_total += l
            n = max(1, int(l / 1.0))
            hit = 0
            for i in range(n + 1):
                t = i / n
                x = x0 + (x1 - x0) * t
                y = y0 + (y1 - y0) * t
                if any(near(sg, x, y, 2) for sg in sgrids):
                    hit += 1
            oh_hit += l * hit / (n + 1)
    return dict(sup_types=sup_types, sup_len=sup_len,
                layers=len(zs), zmin=min(zs) if zs else None,
                zmax=max(zs) if zs else None,
                starts=starts[:12], n_starts=len(starts),
                starts_on_model=starts_on_model,
                oh_layers=len(g["overhangs"]), oh_total=oh_total,
                oh_hit=oh_hit)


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


def find_row(session, matcher, max_down=36):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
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
            print(f"{LOG} scan[{i}] {join[:110]!r}")
            last_join = join
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.12)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, None, ""


def set_checkbox(session, matcher, want):
    from harness import process_panel as pp
    rect, y, txt = find_row(session, matcher)
    print(f"{LOG} checkbox row {txt!r} y={y} want={want}")
    if not y:
        return False, None, None, txt
    for dy in (0, 10, -10):
        cbs = pp.row_checkboxes(session, y + dy)
        if not cbs:
            continue
        r, h = cbs[0]
        before = pp.checked_state(session, r)
        state = before > pp.CHECKED_FRACTION
        if state == want:
            return True, before, state, txt
        pp.real_click(r)
        time.sleep(0.8)
        after = pp.checked_state(session, r)
        state2 = after > pp.CHECKED_FRACTION
        print(f"{LOG} {txt!r} {before:.2f}->{after:.2f}")
        if state2 == want:
            return True, before, state2, txt
    return False, None, None, txt


def set_float_row(session, matcher, value):
    from harness import process_panel as pp, mix_dialog_util as mdu
    rect, y_row, txt = find_row(session, matcher)
    print(f"{LOG} float row {txt!r} y={y_row}")
    if not y_row:
        return False, None, None
    hit = pp.option_edit_at(session, y_row)
    if not hit:
        for dy in (10, -10, 14, -14):
            hit = pp.option_edit_at(session, y_row + dy)
            if hit:
                break
    if not hit:
        return False, None, None
    r, h = hit
    old = mdu.edit_value(h)
    new = pp.real_edit_set(session, r, h, value)
    pp.neutralize_focus(session)
    return bool(new and new.startswith(value)), old, new


def choose_normal_auto(session):
    from harness import process_panel as pp, winutil, export_util
    from harness import mix_dialog_util as mdu
    import numpy as np
    f = pp.frect(session)
    winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
    time.sleep(0.8)
    word, y_row = pp.find_option_row(session, "Tree")
    if not word:
        return False, None
    px, py = f[0] + (word[0] + word[2]) // 2, f[1] + y_row
    best = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if not pp.user32.IsWindowVisible(h):
            continue
        if r[0] <= px < r[2] and r[1] <= py < r[3]:
            area = (r[2] - r[0]) * (r[3] - r[1])
            if best is None or area < best[0]:
                best = (area, r, h, c, t)
    print(f"{LOG} type combo ctl={best}")
    if not best:
        return False, None
    r, ch = best[1], best[2]
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    print(f"{LOG} type combo initial={winutil.window_title(ch)!r}")
    for attempt in range(3):
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.2)
        winutil.real_click_screen(cx, cy, hold_ms=120)
        time.sleep(1.0)
        popup = None
        for _ in range(8):
            popup = export_util.wait_popup(session.pid, timeout_s=0.5)
            if popup:
                break
        print(f"{LOG} type popup a{attempt}={popup}")
        if not popup:
            return False, winutil.window_title(ch)
        pr, ph = popup[2], popup[3]
        time.sleep(0.7)
        w, hgt, bgra = winutil.capture_window(ph)
        img = np.frombuffer(bgra, np.uint8).reshape(hgt, w, 4)[:, :, :3]
        words = mdu.ocr_words_img(img, scale=3)
        hit = None
        for wd, x, y, ww, hh in words:
            if "normal" in wd.lower():
                ymid = y + hh // 2
                same = [q for q in words
                        if abs((q[2] + q[4] // 2) - ymid) <= 8
                        and "normal" in (q[0] + " " + wd).lower()]
                x0 = min(q[1] for q in same)
                x1 = max(q[1] + q[3] for q in same)
                txt = " ".join(q[0] for q in sorted(same, key=lambda q: q[1]))
                if "auto" in txt.lower() or hit is None:
                    hit = (ymid, (x0 + x1) // 2, txt)
                if "auto" in txt.lower():
                    break
        print(f"{LOG} type normal hit={hit}")
        if hit is None:
            return False, winutil.window_title(ch)
        hy, hx, htxt = hit
        if attempt == 0:
            lp = ((hy & 0xFFFF) << 16) | (hx & 0xFFFF)
            winutil._send_msg(ph, 0x0201, 0x0001, lp)
            winutil._send_msg(ph, 0x0202, 0, lp)
        elif attempt == 1:
            sx, sy = pr[0] + hx, pr[1] + hy
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.25)
            winutil.real_click_screen(sx, sy, hold_ms=150)
        else:
            sx, sy = pr[0] + hx, pr[1] + hy
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.25)
            winutil.msg_click_screen(sx, sy)
        time.sleep(1.2)
        title = winutil.window_title(ch)
        print(f"{LOG} type title after a{attempt} {htxt!r} = {title!r}")
        if "normal" in title.lower():
            return True, title
        left = export_util.wait_popup(session.pid, timeout_s=0.2)
        if left:
            mdu._send_keys([(0x1B, False), (0x1B, True)])
            time.sleep(0.5)
    return False, winutil.window_title(ch)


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
    g0 = Path(args.datadir).parent / "m8x_277_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_277_g1.gcode"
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
        a0 = parse_gcode(txt0) if txt0 else None
        f0 = support_facts(a0) if a0 else None
        if a0:
            print(f"{LOG} baseline echo="
                  f"{ {k: first_val(a0['echo'].get(k)) for k in KEYS} }")
            print(f"{LOG} baseline facts sup={f0['sup_len']:.1f} "
                  f"layers={f0['layers']} oh={f0['oh_total']:.1f}")
        results["基准切片+导出"] = (
            f"PASS (echo={len(a0['echo']) if a0 else 0} keys, "
            f"support={f0['sup_len']:.1f})"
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

        ures = {}
        ok_en, before_en, state_en, _txt = set_checkbox(
            session, lambda t: "enable support" in t, True)
        ures["enable_support"] = (ok_en, before_en, state_en)
        print(f"{LOG} enable_support ok={ok_en} {before_en}->{state_en}")
        time.sleep(2.5)
        # confirm both checkboxes off while still under Tree(auto) where
        # critical_regions_only is visible
        ok_bp, before_bp, state_bp, _txt = set_checkbox(
            session, lambda t: "on build plate only" in t, False)
        ures["support_on_build_plate_only"] = (ok_bp, before_bp, state_bp)
        print(f"{LOG} on_build_plate_only ok={ok_bp} "
              f"{before_bp}->{state_bp}")
        time.sleep(1.0)
        ok_cr, before_cr, state_cr, _txt = set_checkbox(
            session, lambda t: "critical regions only" in t, False)
        print(f"{LOG} critical_regions_only ok={ok_cr} "
              f"{before_cr}->{state_cr}")
        ures["support_critical_regions_only"] = (ok_cr, before_cr, state_cr)
        time.sleep(1.0)
        ok_ang, old_ang, new_ang = set_float_row(
            session, lambda t: "threshold angle" in t, "45")
        ures["support_threshold_angle"] = (ok_ang, old_ang, new_ang)
        print(f"{LOG} threshold_angle {old_ang!r}->{new_ang!r} ok={ok_ang}")
        time.sleep(1.5)
        ok_ty, cur_ty = choose_normal_auto(session)
        ures["support_type"] = (ok_ty, "Tree (auto)", cur_ty)
        print(f"{LOG} support_type ok={ok_ty} now={cur_ty!r}")
        time.sleep(1.5)
        all_ui = (ok_en and ok_bp and ok_cr and ok_ang and ok_ty)
        results["5 项支撑参数写入"] = (
            f"PASS (enable=1, threshold={new_ang}, type={cur_ty}, "
            f"on_build_plate_only=0, critical_regions_only=0)"
            if all_ui else
            f"FAIL ({ures})")
        if not all_ui:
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
        f1 = support_facts(a1) if a1 else None
        if a1:
            print(f"{LOG} combo echo="
                  f"{ {k: first_val(a1['echo'].get(k)) for k in KEYS} }")
            print(f"{LOG} combo facts sup={f1['sup_len']:.1f} "
                  f"layers={f1['layers']} z={f1['zmin']}..{f1['zmax']} "
                  f"types={f1['sup_types']} n_starts={f1['n_starts']} "
                  f"on_model={f1['starts_on_model']} "
                  f"oh={f1['oh_hit']:.1f}/{f1['oh_total']:.1f}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(a1['echo']) if a1 else 0} keys)"
            if sliced1 and ok1 and a1 and a1["echo"] and f1
            else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        want = {"enable_support": "1",
                "support_threshold_angle": "45",
                "support_type": "normal(auto)",
                "support_style": "default",
                "support_on_build_plate_only": "0",
                "support_critical_regions_only": "0"}
        echo_bad = {k: first_val(a1["echo"].get(k))
                    for k, v in want.items()
                    if first_val(a1["echo"].get(k)) != v}
        results["G-code 回读 5 项支撑参数"] = (
            f"PASS (echo={ {k: first_val(a1['echo'].get(k)) for k in want} })"
            if not echo_bad else
            f"FAIL (bad={echo_bad}, echo={ {k: a1['echo'].get(k) for k in want} })")

        sup_ok = (f0["sup_len"] == 0 and f1["sup_len"] > 50000
                  and f1["layers"] >= 100
                  and f1["sup_types"].get("Support", 0) > 50000
                  and f1["sup_types"].get("Support interface", 0) > 0)
        results["超过45°悬垂生成normal(auto)支撑"] = (
            f"PASS (support {f0['sup_len']:.1f}->{f1['sup_len']:.1f}, "
            f"layers={f1['layers']}, types={f1['sup_types']})"
            if sup_ok else
            f"FAIL (base={f0['sup_len']:.1f}, combo={f1['sup_len']:.1f}, "
            f"layers={f1['layers']}, types={f1['sup_types']})")

        cov = (f1["oh_hit"] / f1["oh_total"]) if f1["oh_total"] else 0.0
        cov_ok = (f1["oh_total"] > 1000 and cov >= 0.95
                  and f1["oh_layers"] >= 20)
        results["悬垂覆盖（关键与非关键）"] = (
            f"PASS ({f1['oh_hit']:.1f}/{f1['oh_total']:.1f}mm "
            f"= {cov:.1%}, overhang_layers={f1['oh_layers']})"
            if cov_ok else
            f"FAIL ({f1['oh_hit']:.1f}/{f1['oh_total']:.1f}mm = {cov:.1%})")

        on_model_ok = (f1["n_starts"] >= 3
                       and f1["starts_on_model"] >= 50
                       and first_val(a1["echo"].get(
                           "support_on_build_plate_only")) == "0")
        results["允许支撑从模型表面起枝"] = (
            f"PASS (new_support_points_on_model={f1['starts_on_model']}, "
            f"start_layers={f1['n_starts']}, first={f1['starts'][:4]})"
            if on_model_ok else
            f"FAIL (on_model={f1['starts_on_model']}, "
            f"n_starts={f1['n_starts']}, starts={f1['starts'][:5]})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
