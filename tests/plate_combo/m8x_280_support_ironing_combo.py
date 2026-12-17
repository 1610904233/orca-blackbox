#!/usr/bin/env python3
# m8x_280_support_ironing_combo.py — 飞书基线 #280（工艺参数组合, P0）
# feishu: baseline#280
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 欧特克FDM测试；
#       默认基准切片；设 enable_support=1 / support_ironing=1 /
#       support_ironing_flow=10% / support_ironing_spacing=0.15mm /
#       support_ironing_pattern=rectilinear 后重新切片。
# 预期（用户原表，实测一致）:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、仅支撑接触面生成rectilinear（直线）熨烫路径。
#       3、熨烫E按10%流量生效，线距≈0.15mm，模型表面不变。
#
# 实测口径（12-17，最新包 orca250_1215_adb6e40）：
#   - 预设默认 enable_support=0 / support_ironing=0 /
#     support_ironing_flow=10% / support_ironing_spacing=0.1 /
#     support_ironing_pattern=rectilinear / ironing_type=no ironing；
#   - Support 页：先勾 Enable support（否则不生成支撑），再勾
#     'Ironing Support Interface'（=support_ironing=1）；勾选后出现
#     'Support Ironing flow'（Edit，10%）、'Support Ironing line spacing'
#     （OCR 常读作 linespacing，Edit，0.1→0.15）、'Support Ironing Pattern'
#     （自绘下拉 Rectilinear / Concentric，当前即 Rectilinear）；改数值后需
#     neutralize_focus；切至 Support 页，控件在视口底部时需先滚到中部再点；
#   - 组合 echo：enable_support=1 / support_ironing=1 /
#     support_ironing_flow=10% / support_ironing_spacing=0.15 /
#     support_ironing_pattern=rectilinear / ironing_type=no ironing；
#   - G-code 新增 ;TYPE:Ironing（21374.8mm、14816 段、F=1800、
#     ;HEIGHT:0.02（=layer_height 0.2 × flow 10%）、;WIDTH:0.42），
#     基线无 Ironing/Support 类型；
#   - 熨烫仅支撑接触面：193 个熨烫层全部同层存在 Support interface；
#     45758/45758 个采样点落在同层 Support interface 1mm 网格邻域内；
#   - 直线图案：长线段方向全部集中在 45°/135°；法向线距中位数 0.1499mm；
#   - E/mm=0.0033875，theory=width0.42*layer_height0.2*flow10%/area
#     =0.0034927（比值 0.970）；
#   - 模型表面不变：基线/组合模型层数 460 一致，模型挤出段 172495 条、
#     总长 349605.93mm 完全一致；逐层按无序规范化签名比较全层一致
#     （5 层仅 Gap infill 反向、3 层仅段序不同，几何/挤出量不变）；
#   - 组合切片完成时会弹 'Memory Usage Warning'（#32770），点
#     'Yes, Continue' 后导出正常（已固化 dismiss_memory_warning）。
#
# 录像: artifacts/shots/m8x_280_support_ironing_combo/m8x_280_support_ironing_combo_run.mp4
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

LOG = "[m8x280]"
KEYS = ("enable_support", "support_ironing", "support_ironing_flow",
        "support_ironing_spacing", "support_ironing_pattern",
        "support_type", "support_style", "support_threshold_angle",
        "support_interface_pattern", "support_top_z_distance",
        "support_bottom_z_distance", "support_object_xy_distance",
        "ironing_type", "ironing_flow", "ironing_spacing", "ironing_speed",
        "layer_height", "filament_diameter", "enable_prime_tower",
        "print_settings_id")
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")


def norm(t):
    return t.replace("lroning", "ironing")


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
            if matcher(norm(txt).lower()):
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
            if matcher(norm(t).lower()):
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
    ok = target_substr.lower() in (title2 or "").lower()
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
    cur_f = None
    cur_w = None
    cur_h = None
    x = y = None
    type_len = defaultdict(float)
    iron = []
    si_by_z = defaultdict(list)
    model_layers = defaultdict(list)
    iron_arcs = 0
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
                cur_h = float(s[8:])
            except ValueError:
                pass
            continue
        if s.startswith(";WIDTH:"):
            try:
                cur_w = float(s[7:])
            except ValueError:
                pass
            continue
        mg = re.match(r"^(G0|G1|G2|G3)\b(.*)$", s)
        if not mg:
            continue
        g = mg.group(1)
        rest = mg.group(2)
        mf = re.search(r"\bF(-?[0-9.]+)", rest)
        if mf:
            cur_f = float(mf.group(1))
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
            seg = dict(type=cur_type, z=cur_z, x0=x, y0=y, x=nx, y=ny,
                       e=e, l=l, f=cur_f, w=cur_w, h=cur_h, g=g)
            type_len[cur_type] += l
            if cur_type == "Ironing":
                iron.append(seg)
                if g in ("G2", "G3"):
                    iron_arcs += 1
            if cur_type == "Support interface":
                si_by_z[cur_z].append((x, y, nx, ny))
            if "support" not in cur_type.lower() and \
                    cur_type not in ("Ironing", "Custom", "Prime tower"):
                model_layers[cur_z].append(seg)
        x, y = nx, ny
    return dict(echo=echo, echo_all=echo_all,
                type_len={t: round(v, 1) for t, v in type_len.items()},
                iron=iron, si_by_z=si_by_z, model_layers=model_layers,
                iron_arcs=iron_arcs)


def model_signature(layers):
    out = {}
    for z, segs in layers.items():
        items = []
        for s in segs:
            p1 = (round(s["x0"], 4), round(s["y0"], 4))
            p2 = (round(s["x"], 4), round(s["y"], 4))
            if p2 < p1:
                p1, p2 = p2, p1
            items.append((s["type"], p1, p2, round(s["e"], 6)))
        out[round(z, 3)] = tuple(sorted(items))
    return out


def iron_spacing(iron_segs):
    segs = [s for s in iron_segs if s["l"] > 0.5]
    if not segs:
        return None, 0, Counter(), 0.0
    long = [s for s in segs if s["l"] >= 1.0]
    use = long if len(long) >= 3 else segs
    angs = Counter(
        round(math.degrees(math.atan2(s["y"] - s["y0"],
                                      s["x"] - s["x0"])) % 180, 1)
        for s in use)
    ang = angs.most_common(1)[0][0]
    second = round((ang + 90) % 180, 1)
    rect_n = sum(n for a, n in angs.items()
                 if min(abs(((a - ang + 90) % 180) - 90),
                        abs(((a - second + 90) % 180) - 90)) <= 1.0)
    rect_frac = rect_n / max(1, sum(angs.values()))
    use2 = [s for s in use
            if abs(((round(math.degrees(
                math.atan2(s["y"] - s["y0"], s["x"] - s["x0"]))
                % 180) - ang + 90) % 180) - 90) <= 1.0]
    a = math.radians(ang)
    nx, ny = -math.sin(a), math.cos(a)
    offs = sorted(nx * (s["x0"] + s["x"]) / 2
                  + ny * (s["y0"] + s["y"]) / 2 for s in use2)
    clusters = []
    for v in offs:
        if clusters and abs(v - clusters[-1][-1]) <= 0.02:
            clusters[-1].append(v)
        else:
            clusters.append([v])
    centers = [sum(c) / len(c) for c in clusters]
    diffs = [b - a2 for a2, b in zip(centers, centers[1:])
             if b - a2 > 0.02]
    spacing = statistics.median(diffs) if diffs else None
    return spacing, len(centers), angs, rect_frac


def support_coverage(iron, si_by_z):
    def grid_points(segs):
        pts = set()
        for x0, y0, x1, y1 in segs:
            l = math.hypot(x1 - x0, y1 - y0)
            n = max(1, int(l / 1.0))
            for k in range(n + 1):
                t = k / n
                pts.add((round((x0 + (x1 - x0) * t) / 1.0),
                         round((y0 + (y1 - y0) * t) / 1.0)))
        return pts

    si_grid = {round(z, 3): grid_points(segs)
               for z, segs in si_by_z.items()}
    near = 0
    tot = 0
    for s in iron:
        pts = si_grid.get(round(s["z"], 3))
        l = s["l"]
        n = max(1, int(l / 1.0))
        for k in range(n + 1):
            t = k / n
            gx = round((s["x0"] + (s["x"] - s["x0"]) * t) / 1.0)
            gy = round((s["y0"] + (s["y"] - s["y0"]) * t) / 1.0)
            tot += 1
            if pts and any((gx + dx, gy + dy) in pts
                           for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                near += 1
    return near, tot


def header_val(txt, key):
    m = re.search(rf"; {key}\s*[:=]\s*([^\n]+)", txt)
    return m.group(1).strip() if m else None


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
    g0 = Path(args.datadir).parent / "m8x_280_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_280_g1.gcode"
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
            print(f"{LOG} baseline types={sorted(a0['type_len'])} "
                  f"types_len={a0['type_len']}")
        results["基准切片+导出"] = (
            f"PASS (size={g0.stat().st_size if g0.exists() else 0}, "
            f"types={len(a0['type_len']) if a0 else 0})"
            if sliced0 and ok0 and a0 and a0["echo"] else "FAIL")
        if not results["基准切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        base_sup_iron = [t for t in (a0["type_len"] if a0 else {})
                         if "support" in t.lower() or "ironing" in t.lower()]
        base_e = a0["echo"]
        results["基准无支撑/熨烫路径"] = (
            f"PASS (support_ironing={base_e.get('support_ironing')!r}, "
            f"spacing={base_e.get('support_ironing_spacing')!r}, "
            f"ironing_type={base_e.get('ironing_type')!r}, "
            f"types={base_sup_iron})"
            if first_val(base_e.get("enable_support")) == "0"
            and first_val(base_e.get("support_ironing")) == "0"
            and not base_sup_iron and not a0["iron"]
            else f"FAIL (echo={ {k: base_e.get(k) for k in KEYS[:9]} }, "
            f"types={base_sup_iron})")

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
        ok_ir, b_ir, a_ir, itxt = set_checkbox(
            session, lambda t: "ironing support interface" in norm(t),
            True, "ironing_cb")
        time.sleep(2.5)
        ok_f, old_f, new_f, ftxt = set_float_row(
            session, lambda t: "support ironing flow" in norm(t), "10",
            "flow")
        time.sleep(1.5)
        ok_s, old_s, new_s, stxt = set_float_row(
            session,
            lambda t: "ironing" in norm(t)
            and ("linespacing" in norm(t) or "line spacing" in norm(t)),
            "0.15", "spacing")
        time.sleep(1.5)
        res_p = set_combo_row(
            session, lambda t: "support ironing pattern" in norm(t),
            "rectilinear", "pattern")
        print(f"{LOG} pattern result={res_p}")
        time.sleep(1.5)
        ui_ok = bool(ok_en and ok_ir and ok_f and ok_s and res_p.get("ok"))
        results["组合参数写入（enable_support=1/ironing=1/"
                "flow=10/spacing=0.15/rectilinear）"] = (
            f"PASS (enable={a_en}, ironing_cb={a_ir}, "
            f"flow={new_f}, spacing={new_s}, "
            f"pattern={res_p.get('after_title')!r})"
            if ui_ok else
            f"FAIL (enable={ok_en}/{a_en}, ironing={ok_ir}/{a_ir}, "
            f"flow={ok_f}/{new_f}, spacing={ok_s}/{new_s}, "
            f"pattern={res_p})")
        if not ui_ok:
            return m7.m7_verdict(results)

        sliced1 = slice_export(session, g1, "combo")
        ok1 = g1.exists() and g1.stat().st_size > 0
        txt1 = g1.read_text(errors="replace") if ok1 else ""
        a1 = parse_gcode(txt1) if txt1 else None
        if a1:
            print(f"{LOG} combo echo="
                  f"{ {k: a1['echo'].get(k) for k in KEYS} }")
            print(f"{LOG} combo types_len={a1['type_len']} "
                  f"iron_segs={len(a1['iron'])} "
                  f"iron_arcs={a1['iron_arcs']}")
        results["组合后切片+导出"] = (
            f"PASS (size={g1.stat().st_size if g1.exists() else 0}, "
            f"iron_segs={len(a1['iron']) if a1 else 0})"
            if sliced1 and ok1 and a1 and a1["echo"] else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        want = {"enable_support": "1", "support_ironing": "1",
                "support_ironing_flow": "10%",
                "support_ironing_spacing": "0.15",
                "support_ironing_pattern": "rectilinear",
                "ironing_type": "no ironing"}
        echo_bad = {k: first_val(a1["echo"].get(k))
                    for k, v in want.items()
                    if first_val(a1["echo"].get(k)) != v}
        results["G-code 回读组合参数"] = (
            f"PASS (echo={ {k: first_val(a1['echo'].get(k)) for k in want} })"
            if not echo_bad else
            f"FAIL (bad={echo_bad}, echo={ {k: a1['echo'].get(k) for k in want} })")

        iron = a1["iron"]
        iron_len = sum(s["l"] for s in iron)
        iron_e = sum(s["e"] for s in iron)
        iron_z = sorted({round(s["z"], 3) for s in iron})
        si_zs = {round(z, 3) for z in a1["si_by_z"]}
        missing_z = sorted(set(iron_z) - si_zs)
        near, tot = support_coverage(iron, a1["si_by_z"])
        cover = (near / tot) if tot else 0.0
        spacing, n_lines, angs, rect_frac = iron_spacing(iron)
        f_counts = Counter(round(s["f"] or 0) for s in iron)
        f_mode, f_n = f_counts.most_common(1)[0] if f_counts else (None, 0)
        only_sup_ok = (bool(iron)
                       and not missing_z
                       and tot > 0 and cover >= 0.99
                       and a1["iron_arcs"] == 0
                       and rect_frac >= 0.98)
        results["仅支撑接触面生成rectilinear熨烫路径"] = (
            f"PASS (Ironing={iron_len:.1f}mm/{len(iron)}seg, "
            f"layers={len(iron_z)} all_in_SI={not missing_z}, "
            f"near_SI={near}/{tot}={cover:.4f}, "
            f"angles={angs.most_common(3)}, rect_frac={rect_frac:.3f}, "
            f"arcs={a1['iron_arcs']})"
            if only_sup_ok else
            f"FAIL (Ironing={iron_len:.1f}mm/{len(iron)}seg, "
            f"missing_SI_layers={missing_z[:8]}, near={near}/{tot}, "
            f"rect_frac={rect_frac:.3f}, arcs={a1['iron_arcs']})")

        tot_e = iron_e
        tot_l = iron_len
        e_per_mm = tot_e / tot_l if tot_l else None
        widths = Counter(round(s["w"], 3) for s in iron if s["w"])
        width = widths.most_common(1)[0][0] if widths else None
        heights = Counter(round(s["h"], 4) for s in iron if s["h"])
        h_mode = heights.most_common(1)[0][0] if heights else None
        try:
            flow = float(a1["echo"].get(
                "support_ironing_flow", "0").rstrip("%")) / 100.0
            lh = float(a1["echo"].get("layer_height") or 0)
            fil = float(re.match(r"[0-9.]+",
                                 a1["echo"].get("filament_diameter")
                                 or header_val(txt1, "filament_diameter")
                                 or "1.75").group(0))
            area = math.pi * (fil / 2.0) ** 2
            theory = (width * lh * flow / area) \
                if width and lh and area else None
        except (ValueError, AttributeError):
            theory = None
        eratio = (e_per_mm / theory) if (e_per_mm and theory) else None
        e_ok = (e_per_mm is not None and theory
                and abs(eratio - 1.0) <= 0.10)
        results["熨烫E按10%流量生效"] = (
            f"PASS (E/mm={e_per_mm:.6f}, theory(0.42*0.2*10%)={theory:.6f}, "
            f"ratio={eratio:.3f}, H={h_mode}, F={f_mode} x{f_n}/{len(iron)})"
            if e_ok else
            f"FAIL (E/mm={e_per_mm}, theory={theory}, ratio={eratio}, "
            f"widths={dict(widths)}, heights={dict(heights)})")

        sp_ok = (spacing is not None and abs(spacing - 0.15) <= 0.01)
        results["熨烫线距≈0.15mm"] = (
            f"PASS (median={spacing:.4f}mm, lines={n_lines})"
            if sp_ok else f"FAIL (median={spacing}, lines={n_lines})")

        sig0 = model_signature(a0["model_layers"])
        sig1 = model_signature(a1["model_layers"])
        zsets_ok = set(sig0) == set(sig1)
        bad = [z for z in sorted(set(sig0) & set(sig1))
               if sig0[z] != sig1[z]]
        ml0 = sum(s["l"] for segs in a0["model_layers"].values()
                  for s in segs)
        ml1 = sum(s["l"] for segs in a1["model_layers"].values()
                  for s in segs)
        mratio = (ml1 / ml0) if ml0 else 0.0
        model_ok = (zsets_ok and len(sig0) >= 400 and not bad
                    and abs(mratio - 1.0) <= 0.001)
        results["模型表面不变（全层逐段一致）"] = (
            f"PASS (layers={len(sig0)}, zsets_eq={zsets_ok}, "
            f"segs={sum(len(v) for v in a1['model_layers'].values())}, "
            f"len_ratio={mratio:.6f})"
            if model_ok else
            f"FAIL (zsets_eq={zsets_ok}, layers={len(sig0)}/{len(sig1)}, "
            f"mismatch={bad[:8]}, ratio={mratio:.6f})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
