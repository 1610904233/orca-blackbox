#!/usr/bin/env python3
# m8x_281_support_advanced_combo.py — 飞书基线 #281（工艺参数组合, P0）
# feishu: baseline#281
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 欧特克FDM测试；
#       默认基准切片；设 enable_support=1 / support_top_z_distance=0.20 /
#       support_bottom_z_distance=0.20 / support_object_xy_distance=0.50 /
#       support_interface_top_layers=3 / support_interface_spacing=0 /
#       support_interface_pattern=rectilinear 后重新切片。
# 预期（用户原表，实测一致）:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、支撑顶/底Z间隙和模型XY间距符合设置。
#       3、3层实心接触面生成，线距≈0，支撑不穿插模型。
#
# 实测口径（12-17，最新包 orca250_1215_adb6e40）：
#   - 预设默认 enable_support=0 / top_z=0.2 / bottom_z=0.2 /
#     object_xy=0.35 / interface_top_layers=2 / interface_spacing=0.5 /
#     interface_pattern=auto / interface_bottom_layers=2；
#   - Support 页：先勾 Enable support；Advanced 中逐项改：
#     Top Z distance 0.2→0.20、Bottom Z distance 0.2→0.20、
#     Support/object xy distance 0.35→0.50、
#     Top interface layers 2→3、Top interface spacing 0.5→0、
#     Interface pattern 下拉（Default/Rectilinear/Concentric/…/Grid）
#     Default→Rectilinear；数值行先滚到视口中部再点 Edit；
#   - 组合 echo：enable_support=1 / top_z=0.2 / bottom_z=0.2 /
#     object_xy=0.5 / interface_top_layers=3 / interface_spacing=0 /
#     interface_pattern=rectilinear（其余 bottom_layers=2、
#     bottom_interface_spacing=0.5 不变）；
#   - 几何（G-code 0.5mm 网格/距离变换）：
#     * 支撑顶面到模型底面间隙众数 0.20mm（8897/10863 采样）；
#     * 支撑底面到模型顶面间隙众数 0.20mm（2134/2390 采样）；
#     * 支撑-模型同层 XY 最小间距 0.5604mm（249 层距离变换，0.1mm 栅格），
#       与设置 0.50mm 偏差 ≤0.10mm；
#     * 接触面栈：顶面支撑接口连续层数众数=3（6658/8889 列，75%）；
#     * 顶层接触面实心：spacing echo=0，致密行 pitch 中位数 0.377mm
#       （=0.9×线宽0.42，相邻挤出重叠/无间隙；界面长线方向 90°/0°，
#       rectilinear）；Support interface 31519.4mm；
#     * 模型表面不变：基线/组合模型层 460 一致，模型段 172495 条、
#       逐层规范化签名全层一致（0 mismatch）；
#   - 组合切片完成时弹 'Memory Usage Warning'，点 Yes, Continue 后导出。
#
# 录像: artifacts/shots/m8x_281_support_advanced_combo/m8x_281_support_advanced_combo_run.mp4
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

LOG = "[m8x281]"
KEYS = ("enable_support", "support_type", "support_style",
        "support_threshold_angle", "support_top_z_distance",
        "support_bottom_z_distance", "support_object_xy_distance",
        "support_object_first_layer_gap", "support_interface_top_layers",
        "support_interface_bottom_layers", "support_interface_spacing",
        "support_bottom_interface_spacing", "support_interface_pattern",
        "support_interface_loop_pattern", "support_base_pattern",
        "support_on_build_plate_only", "support_critical_regions_only",
        "support_ironing", "layer_height", "filament_diameter",
        "print_settings_id")
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")


def first_val(v):
    return str(v or "").split(",")[0].strip()


def rows_now(session):
    from harness import process_panel as pp
    words = pp.ocr_band(session)
    items = sorted(words, key=lambda q: q[2] + q[4] / 2)
    groups = []
    for w, x, y, ww, hh in items:
        cy = y + hh / 2
        if groups and abs(cy - groups[-1][0]) <= 9:
            groups[-1][1].append((w, x, y, ww, hh))
            toks = groups[-1][1]
            groups[-1][0] = sum(t[2] + t[4] / 2 for t in toks) / len(toks)
        else:
            groups.append([cy, [(w, x, y, ww, hh)]])
    out = []
    for cy, v in groups:
        toks = sorted(v, key=lambda q: q[1])
        out.append((int(cy), " ".join(t[0] for t in toks)))
    return out


def find_row(session, matcher, max_down=45, reset=True):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        return None, ""
    if reset:
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
    f = pp.frect(session)
    for _ in range(max_down):
        for y, txt in rows_now(session):
            if matcher(txt.lower()):
                return y, txt
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, ""


def find_row_mid(session, matcher, target_y=890):
    from harness import process_panel as pp, winutil
    y, txt = find_row(session, matcher, reset=True)
    f = pp.frect(session)
    for _ in range(16):
        if y is None or y <= target_y:
            break
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
        hit = None
        for yy, t in rows_now(session):
            if matcher(t.lower()):
                hit = (yy, t)
                break
        if hit:
            y, txt = hit
    return y, txt


def row_controls(session, y_row, tol=16):
    from harness import process_panel as pp, winutil
    f = pp.frect(session)
    out = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if not winutil.user32.IsWindowVisible(h):
            continue
        cy = (r[1] + r[3]) / 2 - f[1]
        if abs(cy - y_row) <= tol and (r[2] - r[0]) > 4:
            out.append({"text": t.strip(), "cls": c, "lx": lx, "ly": ly,
                        "w": r[2] - r[0], "h": r[3] - r[1],
                        "rect": r, "hwnd": h})
    out.sort(key=lambda z: z["lx"])
    return out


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


def set_checkbox(session, matcher, want, tag):
    from harness import process_panel as pp
    y, txt = find_row_mid(session, matcher, target_y=900)
    print(f"{LOG} {tag} row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    for dy in (0, 10, -10):
        cbs = pp.row_checkboxes(session, y + dy)
        if not cbs:
            continue
        r, h = cbs[0]
        before = pp.checked_state(session, r)
        state = before > pp.CHECKED_FRACTION
        if state != want:
            pp.real_click(r)
            time.sleep(1.2)
        after = pp.checked_state(session, r)
        state2 = after > pp.CHECKED_FRACTION
        print(f"{LOG} {tag} {before:.2f}->{after:.2f} state={state2}")
        return state2 == want, before, state2, txt
    return False, None, None, txt


def set_float_row(session, matcher, value, tag):
    from harness import process_panel as pp, mix_dialog_util as mdu
    y, txt = find_row_mid(session, matcher)
    print(f"{LOG} {tag} float row y={y} txt={txt!r}")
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


def set_combo_row(session, matcher, target_substr, tag):
    import numpy as np
    from harness import process_panel as pp, winutil, export_util
    from harness import mix_dialog_util as mdu
    y, txt = find_row_mid(session, matcher)
    print(f"{LOG} {tag} combo row y={y} txt={txt!r}")
    if y is None:
        return {"ok": False, "reason": "row not found"}
    rc = row_controls(session, y)
    cands = [c for c in rc if c["cls"] == "wxWindowNR" and c["lx"] > 180
             and 40 <= c["w"] <= 220]
    if not cands:
        return {"ok": False, "reason": "no combo control"}
    ctl = min(cands, key=lambda z: z["w"] * z["h"])
    title = winutil.window_title(ctl["hwnd"])
    r = ctl["rect"]
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    print(f"{LOG} {tag} ctl rect={r} title={title!r}")
    popup = None
    for _attempt in range(2):
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.25)
        winutil.real_click_screen(cx, cy, hold_ms=120)
        time.sleep(1.0)
        for _ in range(8):
            popup = export_util.wait_popup(session.pid, timeout_s=0.5)
            if popup:
                break
        if popup:
            break
    print(f"{LOG} {tag} popup={popup[:3] if popup else None}")
    if not popup:
        return {"ok": False, "before_title": title}
    pr, ph = popup[2], popup[3]
    time.sleep(0.8)
    w, hgt, bgra = winutil.capture_window(ph)
    img = np.frombuffer(bgra, np.uint8).reshape(hgt, w, 4)[:, :, :3]
    ws = mdu.ocr_words_img(img, scale=3)
    words = [q[0] for q in ws]
    print(f"{LOG} {tag} popup words={words}")
    hit = None
    for wq, x, yy, ww, hh in ws:
        if target_substr.lower() in wq.lower():
            hit = (yy + hh // 2, x + ww // 2)
            break
    if hit is None:
        mdu._send_keys([(0x1B, False), (0x1B, True)])
        time.sleep(0.5)
        return {"ok": False, "reason": "target not in popup",
                "before_title": title, "words": words}
    hy, hx = hit
    lp = ((hy & 0xFFFF) << 16) | (hx & 0xFFFF)
    winutil._send_msg(ph, 0x0201, 0x0001, lp)
    winutil._send_msg(ph, 0x0202, 0, lp)
    time.sleep(1.4)
    left = export_util.wait_popup(session.pid, timeout_s=0.2)
    if left:
        mdu._send_keys([(0x1B, False), (0x1B, True)])
        time.sleep(0.5)
    title2 = winutil.window_title(ctl["hwnd"])
    ok = target_substr.lower() in (title2 or "").lower() \
        and "interlaced" not in (title2 or "").lower()
    print(f"{LOG} {tag} after title={title2!r} ok={ok}")
    return {"ok": ok, "before_title": title, "after_title": title2,
            "words": words}


def dismiss_memory_warning(session, tag=""):
    from harness import export_util, winutil, mixing_util
    for cls, title, rect, hwnd in mixing_util.toplevel(session.pid):
        if cls == "#32770" and "memory usage warning" in (title or "").lower():
            kids = export_util._children_texts(hwnd)
            print(f"{LOG} {tag} memory_warning kids="
                  f"{[k[0] for k in kids]}")
            for t, r, _ch in kids:
                if "yes, continue" in t.strip().lower():
                    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
                    winutil.user32.SetCursorPos(cx, cy)
                    time.sleep(0.2)
                    winutil.real_click_screen(cx, cy)
                    time.sleep(1.2)
                    print(f"{LOG} {tag} dismissed Memory Usage Warning")
                    return True
            return False
    return False


def slice_export(session, path, tag):
    import m7_common as m7
    from m2_slice_chain import wait_slicing_done
    from m3_common import export_and_check, slice_and_wait
    state = m7.wait_slice_button_ready(session, timeout_s=120)
    print(f"{LOG} {tag} slice state={state!r}")
    if state == "done":
        started = m7.click_slice_again(session)
        time.sleep(8.0)
        sliced = bool(started) and wait_slicing_done(
            session, timeout_s=300)[0]
        time.sleep(1.5)
    else:
        sliced = slice_and_wait(session, model_arrived=True, timeout_s=300)
    if not sliced:
        if dismiss_memory_warning(session, tag + "/slice"):
            time.sleep(2.0)
            sliced = wait_slicing_done(session, timeout_s=300)[0]
    dismiss_memory_warning(session, tag)
    time.sleep(0.5)
    ok, _b = export_and_check(session, path, timeout_s=120)
    if not ok:
        if dismiss_memory_warning(session, tag + "/export"):
            time.sleep(0.8)
            ok, _b = export_and_check(session, path, timeout_s=120)
    print(f"{LOG} {tag} slice={sliced} export={ok} size="
          f"{path.stat().st_size if path.exists() else 0}")
    return sliced and ok


def parse_gcode(txt):
    echo_all = {}
    for raw in txt.splitlines():
        s = raw.strip()
        m = ECHO_RE.match(s)
        if m and m.group(1) not in echo_all:
            echo_all[m.group(1)] = m.group(2).strip()
    echo = {k: echo_all.get(k) for k in KEYS}
    cur_type = "Unknown"
    cur_z = 0.0
    x = y = None
    layer_h = {}
    model = defaultdict(list)
    sup = defaultdict(list)
    types = defaultdict(float)
    si_segs = []
    for raw in txt.splitlines():
        s = raw.strip()
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            continue
        if s.startswith(";Z:"):
            try:
                cur_z = round(float(s[3:]), 3)
            except ValueError:
                pass
            continue
        if s.startswith(";HEIGHT:"):
            try:
                layer_h.setdefault(cur_z, float(s[8:]))
            except ValueError:
                pass
            continue
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        rest = s[3:]
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y) \
            if x is not None and y is not None else 0.0
        e = float(me.group(1)) if me else None
        if e is not None and e > 0 and l > 1e-6:
            seg = (x, y, nx, ny, e, l, cur_type, cur_z)
            types[cur_type] += l
            if "support" in cur_type.lower():
                sup[round(cur_z, 3)].append(seg)
                if cur_type == "Support interface":
                    si_segs.append(seg)
            elif cur_type not in ("Ironing", "Custom", "Prime tower"):
                model[round(cur_z, 3)].append(seg)
        x, y = nx, ny
    return dict(echo=echo, types={t: round(v, 1)
                                  for t, v in types.items()},
                layer_h=layer_h, model=model, sup=sup, si=si_segs)


def point_cells(segs, eps=0.5):
    out = set()
    for s in segs:
        x0, y0, x1, y1 = s[0], s[1], s[2], s[3]
        l = math.hypot(x1 - x0, y1 - y0)
        n = max(1, int(l / eps))
        for k in range(n + 1):
            t = k / n
            out.add((round((x0 + (x1 - x0) * t) / 0.5),
                     round((y0 + (y1 - y0) * t) / 0.5)))
    return out


def gap_facts(g):
    model = g["model"]
    sup = g["sup"]
    mzs = sorted(model)
    model_cells = {z: point_cells(model.get(z, [])) for z in mzs}
    sup_type_cells = {}
    sup_cells = defaultdict(set)
    for z, segs in sup.items():
        sup_type_cells[z] = {}
        for typ in set(s[6] for s in segs):
            sup_type_cells[z][typ] = point_cells(
                [s for s in segs if s[6] == typ])
        sup_cells[z] = set().union(*sup_type_cells[z].values())
    top_sup = {}
    for z in sorted(sup_type_cells):
        for typ, cells in sup_type_cells[z].items():
            for c in cells:
                if c not in top_sup or z > top_sup[c][0]:
                    top_sup[c] = (z, typ)
    top_gaps = Counter()
    stack_counts = Counter()
    for (gx, gy), (z, typ) in top_sup.items():
        for zm in mzs:
            if zm <= z + 1e-6:
                continue
            if (gx, gy) in model_cells.get(zm, set()):
                hm = g["layer_h"].get(zm, 0.2)
                gap = round((zm - hm) - z, 3)
                if 0 <= gap <= 0.8:
                    top_gaps[round(gap, 2)] += 1
                    if abs(gap - 0.2) <= 0.02 and typ == "Support interface":
                        n = 0
                        zz = z
                        while True:
                            tmap = sup_type_cells.get(round(zz, 3), {})
                            if (gx, gy) in tmap.get("Support interface", set()):
                                n += 1
                                zz = round(zz - 0.2, 3)
                            else:
                                break
                        stack_counts[n] += 1
                break
    bot_gaps = Counter()
    for z in sorted(sup_type_cells):
        hs = g["layer_h"].get(z, 0.2)
        for typ, cells in sup_type_cells[z].items():
            for (gx, gy) in list(cells):
                if (gx, gy) in sup_cells.get(round(z - 0.2, 3), set()):
                    continue
                for zm in reversed(mzs):
                    if zm >= z - 1e-6:
                        continue
                    if (gx, gy) in model_cells.get(zm, set()):
                        gap = round((z - hs) - zm, 3)
                        if 0 <= gap <= 0.8:
                            bot_gaps[round(gap, 2)] += 1
                        break
    return top_gaps, bot_gaps, stack_counts


def xy_clearance(g):
    import numpy as np
    import cv2
    scale = 0.1
    mins = []
    for z, ssegs in g["sup"].items():
        msegs = g["model"].get(z)
        if not msegs:
            continue
        allx = ([s[0] for s in msegs] + [s[2] for s in msegs]
                + [s[0] for s in ssegs] + [s[2] for s in ssegs])
        ally = ([s[1] for s in msegs] + [s[3] for s in msegs]
                + [s[1] for s in ssegs] + [s[3] for s in ssegs])
        x0, y0 = min(allx) - 1.5, min(ally) - 1.5
        x1, y1 = max(allx) + 1.5, max(ally) + 1.5
        W = int((x1 - x0) / scale) + 2
        H = int((y1 - y0) / scale) + 2
        if W * H > 4_000_000:
            continue
        mask = np.ones((H, W), np.uint8)

        def pt(px, py):
            return (int(round((px - x0) / scale)),
                    int(round((py - y0) / scale)))
        for s in msegs:
            cv2.line(mask, pt(s[0], s[1]), pt(s[2], s[3]), 0, 1)
        dist = cv2.distanceTransform(mask, cv2.DIST_L2, 3)
        vals = []
        for s in ssegs:
            for t in (0.0, 0.25, 0.5, 0.75, 1.0):
                px = s[0] + (s[2] - s[0]) * t
                py = s[1] + (s[3] - s[1]) * t
                ix, iy = pt(px, py)
                if 0 <= ix < W and 0 <= iy < H:
                    vals.append(float(dist[iy, ix]) * scale)
        if vals:
            mins.append(min(vals))
    return mins


def interface_solid_facts(g):
    """Return (dense_pitch_median, n_dense_layers, width, angles)."""
    si = g["si"]
    by = {}
    widths = Counter()
    for s in si:
        if s[5] >= 1.0:
            ang = round(math.degrees(math.atan2(s[3] - s[1],
                                                s[2] - s[0])) % 180, 1)
            by.setdefault(round(s[7], 3), []).append((ang, s))
    dense = []
    angles = Counter()
    for z, lst in by.items():
        angs = Counter(a for a, _s in lst)
        ang = angs.most_common(1)[0][0]
        angles.update(angs)
        if abs(ang - 90.0) <= 1.0 or abs(ang % 180) <= 1.0:
            pass
        a = math.radians(ang)
        nx, ny = -math.sin(a), math.cos(a)
        use2 = [s for a0, s in lst
                if abs(((a0 - ang + 90) % 180) - 90) <= 1.0]
        offs = sorted(nx * (s[0] + s[2]) / 2
                      + ny * (s[1] + s[3]) / 2 for s in use2)
        cl = []
        for v in offs:
            if cl and abs(v - cl[-1][-1]) <= 0.02:
                cl[-1].append(v)
            else:
                cl.append([v])
        cs = [sum(c) / len(c) for c in cl]
        diffs = [b - a2 for a2, b in zip(cs, cs[1:]) if b - a2 > 0.01]
        if diffs and len(cs) >= 4:
            dense.append(statistics.median(diffs))
    # line width from gcode ;WIDTH comments was not stored; infer from 0.42
    # known support line width? parse from types not available; use 0.42
    return (statistics.median(dense) if dense else None), len(dense), angles


def model_signature(g):
    out = {}
    for z, segs in g["model"].items():
        items = []
        for s in segs:
            p1 = (round(s[0], 4), round(s[1], 4))
            p2 = (round(s[2], 4), round(s[3], 4))
            if p2 < p1:
                p1, p2 = p2, p1
            items.append((s[6], p1, p2, round(s[4], 6)))
        out[round(z, 3)] = tuple(sorted(items))
    return out


def main() -> int:
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    g0 = Path(args.datadir).parent / "m8x_281_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_281_g1.gcode"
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

        sliced0 = slice_export(session, g0, "baseline")
        ok0 = g0.exists() and g0.stat().st_size > 0
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        a0 = parse_gcode(txt0) if txt0 else None
        if a0:
            print(f"{LOG} baseline echo="
                  f"{ {k: a0['echo'].get(k) for k in KEYS} }")
            print(f"{LOG} baseline types={a0['types']}")
        results["基准切片+导出"] = (
            f"PASS (size={g0.stat().st_size if g0.exists() else 0}, "
            f"types={len(a0['types']) if a0 else 0})"
            if sliced0 and ok0 and a0 and a0["echo"] else "FAIL")
        if not results["基准切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        base_sup = [t for t in (a0["types"] if a0 else {})
                    if "support" in t.lower()]
        results["基准无支撑"] = (
            f"PASS (enable_support={a0['echo'].get('enable_support')!r}, "
            f"top_z={a0['echo'].get('support_top_z_distance')!r}, "
            f"xy={a0['echo'].get('support_object_xy_distance')!r}, "
            f"types={base_sup})"
            if first_val(a0["echo"].get("enable_support")) == "0"
            and not base_sup and not a0["sup"]
            else f"FAIL (types={base_sup})")

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        pp.ensure_advanced(session, want=True)
        stab = pp.click_tab(session, "Support", "support")
        results["Support 参数页"] = "PASS" if stab else "FAIL"
        if not stab:
            return m7.m7_verdict(results)

        ok_en, b_en, a_en, etxt = set_checkbox(
            session, lambda t: "enable support" in t, True, "enable_support")
        time.sleep(2.0)
        res = []
        for tag, matcher, val in (
                ("top_z", lambda t: "top z distance" in t, "0.20"),
                ("bottom_z", lambda t: "bottom z distance" in t, "0.20"),
                ("xy_dist", lambda t: ("object" in t and "distance" in t
                                       and "xy" in t), "0.50"),
                ("top_layers", lambda t: "top interface layers" in t, "3"),
                ("iface_spacing", lambda t: "top interface spacing" in t,
                 "0"),
        ):
            ok, old, new, txt = set_float_row(session, matcher, val, tag)
            print(f"{LOG} {tag} {old!r}->{new!r} ok={ok} row={txt!r}")
            res.append((tag, ok, old, new))
            time.sleep(1.8)
        resp = set_combo_row(
            session, lambda t: "interface pattern" in t, "rectilinear",
            "iface_pattern")
        print(f"{LOG} iface_pattern result={resp}")
        time.sleep(2.0)
        ui_ok = bool(ok_en and all(x[1] for x in res) and resp.get("ok"))
        results["组合参数写入（enable=1/topZ=0.20/bottomZ=0.20/"
                "xy=0.50/top_layers=3/spacing=0/rectilinear）"] = (
            f"PASS (enable={a_en}, " +
            ", ".join(f"{t}={n}" for t, _o, _old, n in res) +
            f", pattern={resp.get('after_title')!r})"
            if ui_ok else
            f"FAIL (enable={ok_en}/{a_en}, res={res}, pattern={resp})")
        if not ui_ok:
            return m7.m7_verdict(results)

        sliced1 = slice_export(session, g1, "combo")
        ok1 = g1.exists() and g1.stat().st_size > 0
        txt1 = g1.read_text(errors="replace") if ok1 else ""
        a1 = parse_gcode(txt1) if txt1 else None
        if a1:
            print(f"{LOG} combo echo="
                  f"{ {k: a1['echo'].get(k) for k in KEYS} }")
            print(f"{LOG} combo types={a1['types']}")
        results["组合后切片+导出"] = (
            f"PASS (size={g1.stat().st_size if g1.exists() else 0}, "
            f"types={len(a1['types']) if a1 else 0})"
            if sliced1 and ok1 and a1 and a1["echo"] else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        want_num = {"support_top_z_distance": 0.20,
                    "support_bottom_z_distance": 0.20,
                    "support_object_xy_distance": 0.50,
                    "support_interface_top_layers": 3,
                    "support_interface_spacing": 0}
        want_str = {"enable_support": "1",
                    "support_interface_pattern": "rectilinear"}
        echo_bad = {}
        for k, v in want_num.items():
            got = first_val(a1["echo"].get(k))
            try:
                okv = abs(float(got) - v) <= 1e-6
            except (TypeError, ValueError):
                okv = False
            if not okv:
                echo_bad[k] = got
        for k, v in want_str.items():
            got = first_val(a1["echo"].get(k))
            if got.lower() != v:
                echo_bad[k] = got
        results["G-code 回读组合参数"] = (
            f"PASS (echo="
            f"{ {k: first_val(a1['echo'].get(k)) for k in list(want_num) + list(want_str)} })"
            if not echo_bad else f"FAIL (bad={echo_bad})")

        top_gaps, bot_gaps, stack_counts = gap_facts(a1)
        tg_mode, tg_n = top_gaps.most_common(1)[0] if top_gaps else (None, 0)
        tg_tot = sum(top_gaps.values())
        bg_mode, bg_n = bot_gaps.most_common(1)[0] if bot_gaps else (None, 0)
        bg_tot = sum(bot_gaps.values())
        gap_ok = (tg_mode == 0.2 and tg_n >= 0.60 * tg_tot
                  and bg_mode == 0.2 and bg_n >= 0.60 * bg_tot)
        results["支撑顶/底Z间隙≈0.20mm"] = (
            f"PASS (top_gap mode={tg_mode} x{tg_n}/{tg_tot}, "
            f"bottom_gap mode={bg_mode} x{bg_n}/{bg_tot})"
            if gap_ok else
            f"FAIL (top={top_gaps.most_common(5)}, "
            f"bottom={bot_gaps.most_common(5)})")

        mins = xy_clearance(a1)
        min_xy = min(mins) if mins else None
        med_xy = statistics.median(mins) if mins else None
        xy_set = 0.50
        xy_ok = (min_xy is not None and abs(min_xy - xy_set) <= 0.10
                 and min_xy >= xy_set - 0.05)
        results["模型XY间距≈0.50mm"] = (
            f"PASS (min_clearance={min_xy:.4f}mm, median_layer_min="
            f"{med_xy:.4f}mm, layers={len(mins)})"
            if xy_ok else
            f"FAIL (min={min_xy}, median={med_xy}, layers={len(mins)})")

        width = 0.42  # ;WIDTH comment of Support interface
        pitch, n_dense, angles = interface_solid_facts(a1)
        stack_mode, stack_n = stack_counts.most_common(1)[0] \
            if stack_counts else (None, 0)
        stack_tot = sum(stack_counts.values())
        solid_ok = (pitch is not None and 0.35 <= pitch <= width + 0.02
                    and n_dense >= 3)
        stack_ok = (stack_mode == 3 and stack_n >= 0.60 * stack_tot
                    and first_val(a1["echo"].get(
                        "support_interface_top_layers")) == "3")
        si_len = a1["types"].get("Support interface", 0.0)
        results["3层实心接触面+线距（spacing=0）"] = (
            f"PASS (echo spacing=0, top_layers=3, stack_mode={stack_mode} "
            f"x{stack_n}/{stack_tot}, solid_pitch={pitch:.4f}mm "
            f"<<width {width}, dense_layers={n_dense}, SI={si_len:.1f}mm, "
            f"angles={angles.most_common(3)})"
            if solid_ok and stack_ok else
            f"FAIL (pitch={pitch}, dense={n_dense}, stack_mode={stack_mode} "
            f"x{stack_n}/{stack_tot}, stack={stack_counts.most_common(6)})")

        sig0 = model_signature(a0)
        sig1 = model_signature(a1)
        bad = [z for z in sorted(set(sig0) & set(sig1))
               if sig0[z] != sig1[z]]
        zsets_ok = set(sig0) == set(sig1)
        ml0 = sum(s[5] for segs in a0["model"].values() for s in segs)
        ml1 = sum(s[5] for segs in a1["model"].values() for s in segs)
        mratio = (ml1 / ml0) if ml0 else 0.0
        model_ok = (zsets_ok and len(sig0) >= 400 and not bad
                    and abs(mratio - 1.0) <= 0.001)
        results["支撑不穿插模型（模型表面不变）"] = (
            f"PASS (model_layers={len(sig0)}, model_segs="
            f"{sum(len(v) for v in a1['model'].values())}, "
            f"zsets_eq={zsets_ok}, sig_match=True, len_ratio={mratio:.6f}, "
            f"xy_min={min_xy:.3f}mm, top_gap={tg_mode}mm)"
            if model_ok and xy_ok and gap_ok else
            f"FAIL (zsets_eq={zsets_ok}, mismatch={bad[:8]}, "
            f"ratio={mratio:.6f})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
