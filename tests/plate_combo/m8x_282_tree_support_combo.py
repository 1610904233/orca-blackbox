#!/usr/bin/env python3
# m8x_282_tree_support_combo.py — 飞书基线 #282（工艺参数组合, P1）
# feishu: baseline#282
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > Stanford Bunny；
#       默认基准切片；设 enable_support=1 / support_type=tree(auto) /
#       tree_support_branch_angle_organic=40 / tree_support_branch_diameter=2mm /
#       tree_support_adaptive_layer_height=1 / tree_support_wall_count=1 /
#       max_bridge_length=30mm 后重新切片。
# 预期（用户 12-17 依 2.4.2 参照 G-code 更新）:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、树状支撑分支角度40°（tree_support_branch_angle_organic=40）、
#          分支直径2mm，分支连续。
#       3、支撑层高自适应（与模型层高0.2mm一致），max_bridge_length=30mm
#          写入且支撑正常生成（模型无>30mm桥段）。
#
# 实测口径（12-17，最新包 orca250_1215_adb6e40，与用户 2.4.2 参考
#           282.gcode 一致）：
#   - 模型 = Add Handy models > Stanford Bunny（Orca Stanford Bunny
#     120x92x118mm）；预设默认 enable_support=0 / support_type=tree(auto) /
#     tree_support_branch_angle=45 / _organic=45 / branch_diameter=2 /
#     adaptive_layer_height=1 / wall_count=0 / max_bridge_length=0；
#   - Support 页：先勾 Enable support；Type 默认 Tree (auto)；
#     Tree support branch angle 45→40 写入 tree_support_branch_angle_organic=40
#     （tree_support_branch_angle 保持45，2.4.2 同样如此）；Support wall loops
#     0→1 写 tree_support_wall_count=1；Max bridge length 0→30 写
#     max_bridge_length=30；Tree support branch diameter 默认2、adaptive
#     layer height 默认1（UI 无独立行，保持默认；页面 Independent support
#     layer height 是另一个键 independent_support_layer_height=0）；
#   - 组合 echo：enable_support=1 / support_type=tree(auto) /
#     tree_support_branch_angle_organic=40 / tree_support_branch_angle=45 /
#     tree_support_branch_diameter=2 / tree_support_adaptive_layer_height=1 /
#     tree_support_wall_count=1 / max_bridge_length=30；
#   - 支撑 495 层 z0.25..99.05，层间距全 0.2，层高 0.2/0.25 与模型层一致
#     （495/495 支撑层 z 均在模型层 z 集内）；Support 58982.0mm +
#     Support interface 9237.6mm；跨层支持连续性 111318/111419=99.91%；
#   - 模型 Bridge/Internal Bridge 最大段 16.63mm（<30mm，n>30=0），
#     2.4.2 参考同为 16.63mm；组合切片产生完整树状支撑；
#   - 组合切片后弹 Memory Usage Warning，点 Yes, Continue 后导出。
#
# 录像: artifacts/shots/m8x_282_tree_support_combo/m8x_282_tree_support_combo_run.mp4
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

LOG = "[m8x282]"
KEYS = ("enable_support", "support_type", "support_style",
        "support_threshold_angle", "support_top_z_distance",
        "support_bottom_z_distance", "support_object_xy_distance",
        "tree_support_branch_angle", "tree_support_branch_angle_organic",
        "tree_support_branch_diameter",
        "tree_support_branch_diameter_organic",
        "tree_support_branch_diameter_angle",
        "tree_support_branch_distance",
        "tree_support_branch_distance_organic",
        "tree_support_adaptive_layer_height", "tree_support_wall_count",
        "tree_support_angle_slow", "tree_support_top_rate",
        "tree_support_tip_diameter", "max_bridge_length",
        "independent_support_layer_height", "support_interface_top_layers",
        "support_interface_spacing", "support_interface_pattern",
        "support_ironing", "layer_height", "print_settings_id")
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


def add_bunny(session):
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
                           "Stanford Bunny") is not None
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
    lines = txt.splitlines()
    cur_type = "Unknown"
    cur_z = 0.0
    cur_h = None
    x = y = None
    types = defaultdict(float)
    sup = defaultdict(list)
    model_z = set()
    layer_h = {}
    sup_heights = Counter()
    bridges = []
    for raw in lines:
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
                layer_h[cur_z] = cur_h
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
            z = round(cur_z, 3)
            types[cur_type] += l
            if "support" in cur_type.lower():
                sup[z].append((x, y, nx, ny))
                sup_heights[round(cur_h or 0, 3)] += 1
            elif cur_type not in ("Ironing", "Custom", "Prime tower"):
                model_z.add(z)
                if cur_type in ("Bridge", "Internal Bridge"):
                    bridges.append(l)
        x, y = nx, ny
    # support continuity upwards between consecutive 0.2mm layers
    def grid(segs, step=0.5):
        pts = set()
        for x0, y0, x1, y1 in segs:
            ln = math.hypot(x1 - x0, y1 - y0)
            n = max(1, int(ln / step))
            for k in range(n + 1):
                t = k / n
                pts.add((round((x0 + (x1 - x0) * t) / step),
                         round((y0 + (y1 - y0) * t) / step)))
        return pts

    sup_grid = {z: grid(segs) for z, segs in sup.items()}
    zs = sorted(sup_grid)
    same = tot = 0
    deltas = Counter()
    for a, b in zip(zs, zs[1:]):
        deltas[round(b - a, 3)] += 1
        if abs((b - a) - 0.2) > 1e-3:
            continue
        lower = sup_grid[a]
        for gx, gy in sup_grid[b]:
            tot += 1
            if any((gx + dx, gy + dy) in lower
                   for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                same += 1
    return dict(echo=echo, echo_all=echo_all,
                types={t: round(v, 1) for t, v in types.items()},
                sup=sup, sup_layers=zs, sup_heights=sup_heights,
                continuity=(same / tot if tot else None),
                continuity_n=(same, tot), sup_deltas=deltas,
                bridges=bridges, bridge_max=(max(bridges) if bridges else 0.0),
                bridge_n_gt30=sum(1 for b in bridges if b > 30.0),
                model_z=sorted(model_z), layer_h=layer_h)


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
    g0 = Path(args.datadir).parent / "m8x_282_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_282_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = add_bunny(session)
        info0 = m7.object_info_text(session)
        results["添加实用模型 斯坦福兔子"] = (
            f"PASS (info={info0[:55]!r})"
            if ok_model and ("stanford" in info0.lower()
                             or "bunny" in info0.lower())
            else f"FAIL (ok={ok_model}, info={info0[:60]!r})")
        if not results["添加实用模型 斯坦福兔子"].startswith("PASS"):
            return m7.m7_verdict(results)

        sliced0 = slice_export(session, g0, "baseline")
        ok0 = g0.exists() and g0.stat().st_size > 0
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        a0 = parse_gcode(txt0) if txt0 else None
        if a0:
            print(f"{LOG} baseline echo="
                  f"{ {k: a0['echo'].get(k) for k in KEYS} }")
            print(f"{LOG} baseline types={a0['types']}")
            print(f"{LOG} baseline bridge_max={a0['bridge_max']:.2f} "
                  f"n_gt30={a0['bridge_n_gt30']}")
        base_sup = [t for t in (a0["types"] if a0 else {})
                    if "support" in t.lower()]
        results["基准切片+导出"] = (
            f"PASS (size={g0.stat().st_size if g0.exists() else 0}, "
            f"types={len(a0['types']) if a0 else 0}, 无支撑={not base_sup})"
            if sliced0 and ok0 and a0 and a0["echo"]
            and first_val(a0["echo"].get("enable_support")) == "0"
            and not base_sup else "FAIL")
        if not results["基准切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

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
        ok_ang, old_ang, new_ang, atxt = set_float_row(
            session, lambda t: "tree support branch angle" in t, "40",
            "branch_angle")
        time.sleep(1.8)
        ok_w, old_w, new_w, wtxt = set_float_row(
            session, lambda t: "wall loops" in t, "1", "wall_count")
        time.sleep(1.8)
        ok_mb, old_mb, new_mb, mbtxt = set_float_row(
            session, lambda t: "max bridge length" in t, "30",
            "max_bridge_length")
        time.sleep(2.0)
        ui_ok = bool(ok_en and ok_ang and ok_w and ok_mb)
        results["组合参数写入（enable=1/type=tree(auto)/angle=40/"
                "wall_count=1/max_bridge=30；diameter=2/adaptive=1默认）"] = (
            f"PASS (enable={a_en}, angle={new_ang}, wall={new_w}, "
            f"max_bridge={new_mb}; type=tree(auto)/diameter=2/"
            f"adaptive=1 默认值经 echo 确认)"
            if ui_ok else
            f"FAIL (enable={ok_en}/{a_en}, angle={ok_ang}/{old_ang}->{new_ang}, "
            f"wall={ok_w}/{old_w}->{new_w}, "
            f"bridge={ok_mb}/{old_mb}->{new_mb})")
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
            print(f"{LOG} combo sup_layers={len(a1['sup_layers'])} "
                  f"z={a1['sup_layers'][:2] if a1['sup_layers'] else []}.."
                  f"{a1['sup_layers'][-2:] if a1['sup_layers'] else []} "
                  f"continuity={a1['continuity']} "
                  f"({a1['continuity_n']}) "
                  f"heights={a1['sup_heights']} "
                  f"deltas={a1['sup_deltas']} "
                  f"bridge_max={a1['bridge_max']:.2f}")
        results["组合后切片+导出"] = (
            f"PASS (size={g1.stat().st_size if g1.exists() else 0}, "
            f"types={len(a1['types']) if a1 else 0})"
            if sliced1 and ok1 and a1 and a1["echo"] else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        want_num = {
            "enable_support": 1,
            "tree_support_branch_angle_organic": 40,
            "tree_support_branch_diameter": 2,
            "tree_support_branch_diameter_organic": 2,
            "tree_support_adaptive_layer_height": 1,
            "tree_support_wall_count": 1,
            "max_bridge_length": 30,
        }
        echo_bad = {}
        for k, v in want_num.items():
            got = first_val(a1["echo"].get(k))
            try:
                okv = abs(float(got) - v) <= 1e-6
            except (TypeError, ValueError):
                okv = False
            if not okv:
                echo_bad[k] = got
        if first_val(a1["echo"].get("support_type")) != "tree(auto)":
            echo_bad["support_type"] = first_val(
                a1["echo"].get("support_type"))
        results["G-code 回读组合参数"] = (
            f"PASS (echo="
            f"{ {k: first_val(a1['echo'].get(k)) for k in list(want_num) + ['support_type']} }, "
            f"branch_angle={first_val(a1['echo'].get('tree_support_branch_angle'))})"
            if not echo_bad else f"FAIL (bad={echo_bad})")

        sup_len = (a1["types"].get("Support", 0.0)
                   + a1["types"].get("Support interface", 0.0))
        cont = a1["continuity"]
        branch_ok = (not echo_bad
                     and abs(float(first_val(
                         a1["echo"].get("tree_support_branch_angle_organic")))
                         - 40) <= 1e-6
                     and abs(float(first_val(
                         a1["echo"].get("tree_support_branch_diameter")))
                         - 2) <= 1e-6
                     and sup_len > 10000 and len(a1["sup_layers"]) >= 100
                     and cont is not None and cont >= 0.99)
        results["树状支撑分支角度40/直径2+分支连续"] = (
            f"PASS (echo branch_angle_organic=40/branch_diameter=2, "
            f"Support={sup_len:.1f}mm, layers={len(a1['sup_layers'])}, "
            f"continuity={cont:.4f} ({a1['continuity_n'][0]}/"
            f"{a1['continuity_n'][1]}))"
            if branch_ok else
            f"FAIL (echo_bad={echo_bad}, sup_len={sup_len}, "
            f"layers={len(a1['sup_layers'])}, cont={cont})")

        sup_z = set(round(z, 3) for z in a1["sup_layers"])
        model_z = set(round(z, 3) for z in a1["model_z"])
        z_in_model = len(sup_z & model_z)
        model_heights = set(round(h, 3) for h in a1["layer_h"].values())
        sup_heights_keys = set(round(h, 3) for h in a1["sup_heights"])
        heights_ok = bool(sup_heights_keys) \
            and sup_heights_keys.issubset(model_heights)
        deltas_ok = (set(a1["sup_deltas"].keys()) == {0.2}
                     and all(v > 0 for v in a1["sup_deltas"].values()))
        adaptive_ok = (
            first_val(a1["echo"].get(
                "tree_support_adaptive_layer_height")) == "1"
            and len(a1["sup_layers"]) >= 100
            and z_in_model == len(sup_z) and heights_ok and deltas_ok)
        results["支撑层高自适应（与模型层高0.2mm一致）"] = (
            f"PASS (echo adaptive=1, layers={len(a1['sup_layers'])}, "
            f"z_in_model={z_in_model}/{len(sup_z)}, "
            f"sup_heights={sorted(sup_heights_keys)}, "
            f"model_heights={sorted(model_heights)}, deltas={dict(a1['sup_deltas'])})"
            if adaptive_ok else
            f"FAIL (echo={first_val(a1['echo'].get('tree_support_adaptive_layer_height'))}, "
            f"z_in_model={z_in_model}/{len(sup_z)}, heights={sup_heights_keys}, "
            f"model_heights={model_heights}, deltas={dict(a1['sup_deltas'])})")

        mb_ok = (first_val(a1["echo"].get("max_bridge_length")) == "30"
                 and a1["bridge_max"] <= 30.0
                 and sup_len > 10000)
        results["max_bridge_length=30mm（模型桥段≤16.63mm，支撑正常生成）"] = (
            f"PASS (echo max_bridge_length=30, bridge_max="
            f"{a1['bridge_max']:.2f}mm, n>30={a1['bridge_n_gt30']}, "
            f"Support={sup_len:.1f}mm/{len(a1['sup_layers'])}layers)"
            if mb_ok else
            f"FAIL (echo={first_val(a1['echo'].get('max_bridge_length'))}, "
            f"bridge_max={a1['bridge_max']:.2f}, n>30={a1['bridge_n_gt30']}, "
            f"sup_len={sup_len})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
