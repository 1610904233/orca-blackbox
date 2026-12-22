#!/usr/bin/env python3
# m8x_297_exclude_object_retract_combo.py — 飞书基线 #297（工艺参数组合, P1）
# feishu: baseline#297
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加标准模型 > 立方体，复制为 2 个
#       对象，保存默认基准切片；设置 exclude_object=1 /
#       reduce_infill_retraction=1，并在 Objects 面板取消第 1 个 Cube 的
#       Printable（可打印）勾选排除该对象；先设 reduce_infill_retraction=0
#       切片留对照，再恢复组合参数（exclude_object=1 / reduce=1 / 1 对象
#       可打印）重新切片检查。
# 预期（用户 12-22 更新）:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、被排除对象无打印路径，保留对象路径完整。
#       3、与关闭填充回抽相比，开启后填充区回抽减少，外墙和支撑回抽不变。
#
# 实测口径（12-22，最新包 orca250_1220_94d7c44；2.4.2 参考行为一致）：
#   - 默认基准（2 Cube，默认 exclude_object=1 / reduce_infill_retraction=1
#     ——2.5.0 与 2.4.2 默认均已为 1，故回显与默认一致、差异项可能为空）：
#     135 层；EXCLUDE_OBJECT_DEFINE=2（Cube_id_0_copy_0/id_1_copy_0）；
#     两对象各 6068 条挤出 / 76,390.7mm，bbox 分别 [136.71,163.29,
#     122.71,149.29] 与 [107.71,134.29,122.71,149.29]；printing object
#     2×135；回抽总数 1363（Outer wall 540 / Sparse infill 762 /
#     Internal solid infill 38 / Bottom 8 / Top 4 / Internal Bridge 8 /
#     Custom 3）；
#   - Objects 面板（Prepare > Process 行 Global/Objects 切到 Objects）：
#     Plate 1 下两个 Cube 行右侧有绿色对勾 Printable 图标（数字 1 左侧），
#     点击第 1 个 Cube 的勾取消可打印；切片后 G-code 695,881→384,130 字节，
#     EXCLUDE_OBJECT_DEFINE=1，仅保留 1 个对象（6068 条挤出 /
#     76,390.7mm，bbox 与基准保留对象一致），printing object 仅 1×135；
#   - 回抽对比（同 1 个保留对象）：reduce=0 总回抽约 1100，Sparse infill
#     762、Internal solid infill 57、Outer wall 270；reduce=1 总回抽约
#     682，Sparse infill 381、Internal solid infill 19、Outer wall 270；
#     Bottom/Top surface、Internal Bridge、Custom 回抽数不变，支撑默认
#     未开启（0 不变）；2.5.0 两对象 0→1 对照总回抽 2201→1363
#     （Sparse 1524→762、Internal solid 114→38、Outer wall 540 不变），
#     2.4.2 单对象 reduce=1 参考 682 条与 2.5.0 半量一致。
#
# 录像: artifacts/shots/m8x_297_exclude_object_retract_combo/m8x_297_exclude_object_retract_combo_run.mp4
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

LOG = "[m8x297]"
ECHO_KEYS = ("exclude_object", "reduce_infill_retraction", "gcode_flavor",
             "gcode_label_objects", "gcode_comments", "print_sequence",
             "sparse_infill_density", "enable_support", "support_type",
             "layer_height", "print_settings_id", "filament_type",
             "different_settings_to_system")
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")


def parse_gcode(path):
    txt = path.read_text(errors="replace")
    lines = txt.splitlines()
    echo = {}
    for raw in lines:
        m = ECHO_RE.match(raw.strip())
        if m and m.group(1) in ECHO_KEYS and m.group(1) not in echo:
            echo[m.group(1)] = m.group(2).strip()
    layers = 0
    cur_type = "?"
    cur_obj = None
    layer = -1
    objs = {}
    print_objs = Counter()
    starts = ends = defines = 0
    define_names = []
    retract_by_type = Counter()
    retract_len_by_type = defaultdict(float)
    wipe_by_type = Counter()
    x = y = None
    for raw in lines:
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            layers += 1
            layer += 1
            continue
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            continue
        if s == ";WIPE_START":
            wipe_by_type[cur_type] += 1
            continue
        if s.startswith("EXCLUDE_OBJECT_DEFINE"):
            defines += 1
            m = re.search(r"NAME=([^\s]+)", s)
            if m:
                define_names.append(m.group(1))
            continue
        m = re.search(r"EXCLUDE_OBJECT_START NAME=([^\s;]+)", s)
        if m:
            cur_obj = m.group(1)
            starts += 1
            objs.setdefault(cur_obj, {
                "ext": 0, "len": 0.0, "bbox": [1e9, -1e9, 1e9, -1e9],
                "layers": set()})
            continue
        if s.startswith("; printing object "):
            key = s[len("; printing object "):].strip()
            print_objs[key] += 1
            continue
        if "EXCLUDE_OBJECT_END" in s:
            ends += 1
            cur_obj = None
            continue
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        rest = s[3:]
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        e = float(me.group(1)) if me else 0.0
        if e < 0:
            retract_by_type[cur_type] += 1
            retract_len_by_type[cur_type] += -e
        elif e > 0 and nx is not None and ny is not None:
            if cur_obj in objs:
                b = objs[cur_obj]
                seg = math.hypot(nx - x, ny - y) if x is not None else 0.0
                b["ext"] += 1
                b["len"] += seg
                b["bbox"][0] = min(b["bbox"][0], nx)
                b["bbox"][1] = max(b["bbox"][1], nx)
                b["bbox"][2] = min(b["bbox"][2], ny)
                b["bbox"][3] = max(b["bbox"][3], ny)
                b["layers"].add(layer)
        x, y = nx, ny
    retract_total = sum(retract_by_type.values())
    support_retract = sum(v for k, v in retract_by_type.items()
                          if "support" in k.lower())
    infill_retract = sum(v for k, v in retract_by_type.items()
                         if "infill" in k.lower())
    return {
        "echo": echo, "lines": len(lines), "layers": layers,
        "defines": defines, "define_names": define_names,
        "starts": starts, "ends": ends, "objs": objs,
        "print_objs": dict(print_objs),
        "retract_total": retract_total,
        "retract_by_type": dict(retract_by_type),
        "retract_len_by_type": {k: round(v, 3) for k, v in
                                retract_len_by_type.items()},
        "wipe_by_type": dict(wipe_by_type),
        "support_retract": support_retract,
        "infill_retract": infill_retract,
    }


def set_check(session, matcher, tag, want=True):
    from harness import process_panel as pp
    import m8x_290_skirt_draft_shield_combo as c290
    y, txt = c290.find_row(session, matcher, max_down=50)
    print(f"{LOG} {tag} row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    cbs = pp.row_checkboxes(session, y)
    if not cbs:
        for dy in (10, -10, 14, -14):
            cbs = pp.row_checkboxes(session, y + dy)
            if cbs:
                print(f"{LOG} {tag} checkbox via dy={dy}")
                break
    if not cbs:
        print(f"{LOG} {tag} no checkbox row={txt!r}")
        return False, None, None, txt
    r, h = cbs[0]
    before = pp.checked_state(session, r)
    state = before > pp.CHECKED_FRACTION
    if state != want:
        pp.real_click(r)
        time.sleep(1.2)
    after = pp.checked_state(session, r)
    state2 = after > pp.CHECKED_FRACTION
    print(f"{LOG} {tag} checked {before:.2f}->{after:.2f} state={state2}")
    return state2 == want, before, state2, txt


def sample_color(session, x, y, r=6):
    from harness import winutil
    import cv2
    import numpy as np
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    sub = img[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1].astype(int)
    return tuple(int(v) for v in sub.mean(axis=(0, 1)))


def ensure_objects_tree(session):
    import m8x_286_flush_destination_combo as c286
    from harness import winutil
    rows = c286.ocr_rows_band(session, 550, 720, x0=0, x1x=430, scale=3)
    print(f"{LOG} tree rows initial={rows}")
    if not any("cube" in t.lower() for _y, t in rows):
        c286.click_scope(session, "Objects")
        time.sleep(1.5)
        rows = c286.ocr_rows_band(session, 550, 720, x0=0, x1x=430, scale=3)
        print(f"{LOG} tree rows after click_scope={rows}")
    if not any("cube" in t.lower() for _y, t in rows):
        winutil.user32.SetCursorPos(167, 527)
        time.sleep(0.25)
        winutil.real_click_screen(167, 527)
        time.sleep(1.5)
        rows = c286.ocr_rows_band(session, 550, 720, x0=0, x1x=430, scale=3)
        print(f"{LOG} tree rows after coord click={rows}")
    return rows


def exclude_first_cube(session):
    rows = ensure_objects_tree(session)
    cube_rows = [y for y, t in rows if "cube" in t.lower()]
    if not cube_rows:
        return False, None, rows, None, None
    y_row = cube_rows[0]
    x_icon = 325
    before = sample_color(session, x_icon, y_row)
    from harness import winutil
    winutil.user32.SetCursorPos(x_icon, y_row)
    time.sleep(0.3)
    winutil.real_click_screen(x_icon, y_row)
    time.sleep(1.5)
    after = sample_color(session, x_icon, y_row)
    rows2 = ensure_objects_tree(session)
    print(f"{LOG} exclude click @({x_icon},{y_row}) color {before}->{after} "
          f"diff={sum(before)-sum(after)} rows={rows2}")
    return True, y_row, rows2, before, after


def main() -> int:
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_273_travel_speed_combo as c273
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    out_dir = Path(args.datadir).parent
    g0 = out_dir / "m8x_297_g0.gcode"
    g_off = out_dir / "m8x_297_red0.gcode"
    g1 = out_dir / "m8x_297_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_cube = c273.add_cube(session)
        time.sleep(1.5)
        info0 = m7.object_info_text(session)
        ok_clone, n_obj = c273.clone_once(session)
        model_ok = bool(ok_cube and ok_clone and n_obj == 2
                        and "cube" in info0.lower())
        results["添加标准模型 立方体并复制为2个对象"] = (
            f"PASS (info={info0[:48]!r}, objects={n_obj})"
            if model_ok else
            f"FAIL (cube={ok_cube}, clone={ok_clone}, n_obj={n_obj}, "
            f"info={info0[:60]!r})")
        if not results["添加标准模型 立方体并复制为2个对象"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 1) baseline default slice/export (2 objects, default 1/1)
        sliced0 = c290.slice_export(session, g0, "baseline")
        ok0 = g0.exists() and g0.stat().st_size > 0
        b0 = parse_gcode(g0) if ok0 else None
        if b0:
            print(f"{LOG} baseline echo={b0['echo']}")
            print(f"{LOG} baseline lines={b0['lines']} layers={b0['layers']} "
                  f"defines={b0['defines']} names={b0['define_names']} "
                  f"starts/ends={b0['starts']}/{b0['ends']} "
                  f"objs={b0['objs']}")
            print(f"{LOG} baseline retract={b0['retract_total']} "
                  f"by_type={b0['retract_by_type']} "
                  f"wise={b0['wipe_by_type']}")
        base_ok = bool(
            b0
            and b0["echo"].get("exclude_object") == "1"
            and b0["echo"].get("reduce_infill_retraction") == "1"
            and b0["echo"].get("gcode_flavor") == "klipper"
            and "0.20mm Standard" in (b0["echo"].get(
                "print_settings_id") or "")
            and "PLA" in (b0["echo"].get("filament_type") or "").upper()
            and b0["layers"] == 135
            and b0["defines"] == 2
            and len(b0["objs"]) == 2
            and all(v["ext"] > 5000 for v in b0["objs"].values())
            and all(len(v["layers"]) >= 130 for v in b0["objs"].values())
            and b0["support_retract"] == 0)
        results["默认基准切片+导出（2对象/exclude_object=1/reduce=1）"] = (
            f"PASS (layers={b0['layers']}, defs={b0['defines']}, "
            f"objs={ {k: (v['ext'], round(v['len'],1)) for k,v in b0['objs'].items()} }, "
            f"retract={b0['retract_total']}, support_retract=0)"
            if sliced0 and ok0 and base_ok else
            f"FAIL (slice={sliced0}, export={ok0}, "
            f"echo={b0['echo'] if b0 else None}, "
            f"layers={b0['layers'] if b0 else None}, "
            f"defs={b0['defines'] if b0 else None}, "
            f"objs={b0['objs'] if b0 else None}, "
            f"support_retract={b0['support_retract'] if b0 else None})")
        if not results["默认基准切片+导出（2对象/exclude_object=1/reduce=1）"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 2) UI: Prepare / Objects tree -> uncheck Printable of first Cube
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        ex_ok, ex_row, rows_after, c_before, c_after = exclude_first_cube(session)
        results["Objects面板取消第1个Cube Printable（排除对象）"] = (
            f"PASS (row_y={ex_row}, click @(325,{ex_row}), "
            f"color {c_before}->{c_after}, rows={rows_after})"
            if ex_ok else
            f"FAIL (rows={rows_after})")
        if not ex_ok:
            return m7.m7_verdict(results)

        # 3) Global/Others: verify G-code output checkboxes; reduce=0 control
        scope_ok = c286.click_scope(session, "Global")
        time.sleep(1.0)
        adv_ok = c290.enable_advanced(session)
        tab_ok = pp.click_tab(session, "Others", "skirt", timeout_s=20.0)
        time.sleep(1.0)
        ok_ex_keep, exb, exa, ex_txt = set_check(
            session, lambda t: "exclude objects" in t, "exclude_keep", True)
        ok_red1, r1b, r1a, r1_txt = set_check(
            session, lambda t: "reduce infill retraction" in t,
            "reduce_keep1", True)
        ok_off, off_b, off_a, off_txt = set_check(
            session, lambda t: "reduce infill retraction" in t,
            "reduce_off", False)
        sliced_off = c290.slice_export(session, g_off, "red0")
        ok_goff = g_off.exists() and g_off.stat().st_size > 0
        a_off = parse_gcode(g_off) if ok_goff else None
        if a_off:
            print(f"{LOG} red0 echo={a_off['echo']} "
                  f"retract={a_off['retract_total']} "
                  f"by_type={a_off['retract_by_type']}")
            print(f"{LOG} red0 objs={a_off['objs']} "
                  f"defs={a_off['defines']} starts/ends="
                  f"{a_off['starts']}/{a_off['ends']}")
        ok_on, on_b, on_a, on_txt = set_check(
            session, lambda t: "reduce infill retraction" in t,
            "reduce_on", True)
        ui_ok = bool(scope_ok and adv_ok and tab_ok and ok_ex_keep
                     and ok_red1 and ok_off and ok_on)
        off_ok = bool(a_off
                      and a_off["echo"].get("exclude_object") == "1"
                      and a_off["echo"].get("reduce_infill_retraction") == "0"
                      and a_off["echo"].get("gcode_flavor") == "klipper"
                      and a_off["defines"] == 1)
        results["G-code输出设置（exclude=1；reduce=0对照切片+导出）"] = (
            f"PASS (scope={scope_ok}, exclude row checked={exa}, "
            f"reduce {r1b:.2f}->{off_b:.2f}->{on_a:.2f}, "
            f"red0 echo exclude=1/reduce=0, defs=1, "
            f"retract={a_off['retract_total']})"
            if ui_ok and sliced_off and ok_goff and off_ok else
            f"FAIL (scope={scope_ok}, adv={adv_ok}, others={tab_ok}, "
            f"ex_keep={ok_ex_keep}/{ex_txt!r}, red1={ok_red1}, "
            f"off={ok_off}/{off_txt!r}, on={ok_on}/{on_txt!r}, "
            f"slice_off={sliced_off}, export_off={ok_goff}, "
            f"echo={a_off['echo'] if a_off else None}, "
            f"defs={a_off['defines'] if a_off else None})")
        if not results["G-code输出设置（exclude=1；reduce=0对照切片+导出）"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 4) combo: reduce=1, exclude_object=1, 1 printable object
        sliced1 = c290.slice_export(session, g1, "combo")
        ok1 = g1.exists() and g1.stat().st_size > 0
        a1 = parse_gcode(g1) if ok1 else None
        if a1:
            print(f"{LOG} combo echo={a1['echo']}")
            print(f"{LOG} combo lines={a1['lines']} layers={a1['layers']} "
                  f"defines={a1['defines']} names={a1['define_names']} "
                  f"starts/ends={a1['starts']}/{a1['ends']} "
                  f"objs={a1['objs']}")
            print(f"{LOG} combo retract={a1['retract_total']} "
                  f"by_type={a1['retract_by_type']} "
                  f"wipe={a1['wipe_by_type']}")
        combo_echo_ok = bool(
            a1
            and a1["echo"].get("exclude_object") == "1"
            and a1["echo"].get("reduce_infill_retraction") == "1"
            and a1["echo"].get("gcode_flavor") == "klipper"
            and "0.20mm Standard" in (a1["echo"].get(
                "print_settings_id") or "")
            and "PLA" in (a1["echo"].get("filament_type") or "").upper())
        results["组合参数（exclude=1/reduce=1/1对象）切片+导出"] = (
            f"PASS (echo exclude_object=1/reduce=1/klipper, "
            f"diff={a1['echo'].get('different_settings_to_system')!r}, "
            f"size={g1.stat().st_size}, lines={a1['lines']})"
            if sliced1 and ok1 and combo_echo_ok else
            f"FAIL (slice={sliced1}, export={ok1}, "
            f"echo={a1['echo'] if a1 else None})")
        if not results["组合参数（exclude=1/reduce=1/1对象）切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 5) excluded object has no path; retained object path complete
        retained = None
        if a1 and len(a1["objs"]) == 1:
            retained = next(iter(a1["objs"].items()))
        base_match = None
        if retained and b0:
            for name, info in b0["objs"].items():
                # 同一对象几何以 bbox/路径长度/层数为主；微小 gap 分段数随
                # 切片轮次可有少量波动（实测 6062 vs 6044，路径长差 1.2mm）
                if (abs(info["ext"] - retained[1]["ext"])
                        <= max(60, int(info["ext"] * 0.02))
                        and abs(info["len"] - retained[1]["len"]) <= 5.0
                        and all(abs(x - y) <= 0.05 for x, y in
                                zip(info["bbox"], retained[1]["bbox"]))):
                    base_match = (name, info)
                    break
        ex_ok = bool(
            a1 and b0
            and a1["defines"] == 1 and len(a1["define_names"]) == 1
            and len(a1["objs"]) == 1
            and len(a1["print_objs"]) == 1
            and all(v == 135 for v in a1["print_objs"].values())
            and a1["starts"] == a1["ends"] == 135
            and b0["starts"] == b0["ends"] == 270
            and retained is not None
            and base_match is not None
            and retained[1]["ext"] > 5000
            and len(retained[1]["layers"]) >= 130)
        results["被排除对象无打印路径，保留对象路径完整"] = (
            f"PASS (defines {b0['defines']}→{a1['defines']}, "
            f"print_objects {len(b0['print_objs'])}→{len(a1['print_objs'])}"
            f"(135层), starts/ends {b0['starts']}/{b0['ends']}→"
            f"{a1['starts']}/{a1['ends']}, retained={retained[0]} "
            f"{retained[1]['ext']}挤出/{retained[1]['len']:.1f}mm "
            f"bbox={[round(v,2) for v in retained[1]['bbox']]} "
            f"≈ 基准 {base_match[0]!r} "
            f"({base_match[1]['ext']}挤出/{base_match[1]['len']:.1f}mm))"
            if ex_ok else
            f"FAIL (defs={a1['defines'] if a1 else None}, "
            f"names={a1['define_names'] if a1 else None}, "
            f"objs={ {k: (v['ext'], round(v['len'],1), [round(z,2) for z in v['bbox']]) for k,v in (a1['objs'].items() if a1 else [])} }, "
            f"print_objs={a1['print_objs'] if a1 else None}, "
            f"starts/ends={a1['starts'] if a1 else None}/"
            f"{a1['ends'] if a1 else None}, "
            f"base_match={base_match[0] if base_match else None}, "
            f"retained_layers={len(retained[1]['layers']) if retained else None})")

        # 6) reduce retractions: infill decreases, wall/support unchanged
        infill_ok = False
        wall_ok = False
        off_types = a_off["retract_by_type"] if a_off else {}
        com_types = a1["retract_by_type"] if a1 else {}
        if a_off and a1:
            wall_keys = ("Outer wall", "Bottom surface", "Top surface",
                         "Internal Bridge", "Bridge", "Custom",
                         "Overhang wall")
            wall_diff = {k: (off_types.get(k, 0), com_types.get(k, 0))
                         for k in set(wall_keys) | set(off_types) | set(com_types)
                         if k not in ("Sparse infill", "Internal solid infill")
                         and off_types.get(k, 0) != com_types.get(k, 0)}
            off_wipe = a_off["wipe_by_type"]
            com_wipe = a1["wipe_by_type"]
            wipe_outer_ok = off_wipe.get("Outer wall", 0) == \
                com_wipe.get("Outer wall", 0)
            infill_ok = bool(
                a_off["retract_total"] > a1["retract_total"] + 100
                and off_types.get("Sparse infill", 0)
                > com_types.get("Sparse infill", 0)
                and com_types.get("Sparse infill", 0)
                <= off_types.get("Sparse infill", 0) * 0.65
                and off_types.get("Internal solid infill", 0)
                > com_types.get("Internal solid infill", 0)
                and com_types.get("Internal solid infill", 0)
                <= off_types.get("Internal solid infill", 0) * 0.6
                and a1["infill_retract"] < a_off["infill_retract"])
            wall_ok = bool(
                not wall_diff and wipe_outer_ok
                and a_off["support_retract"] == 0
                and a1["support_retract"] == 0
                and a_off["echo"].get("enable_support", "0") == "0")
            results["填充区回抽减少，外墙和支撑回抽不变"] = (
                f"PASS (total {a_off['retract_total']}→"
                f"{a1['retract_total']}, Sparse infill "
                f"{off_types.get('Sparse infill',0)}→"
                f"{com_types.get('Sparse infill',0)}, Internal solid "
                f"{off_types.get('Internal solid infill',0)}→"
                f"{com_types.get('Internal solid infill',0)}, "
                f"Outer wall {off_types.get('Outer wall',0)}→"
                f"{com_types.get('Outer wall',0)} 不变, non-infill diffs="
                f"{wall_diff}, wipe_outer="
                f"{off_wipe.get('Outer wall',0)}→"
                f"{com_wipe.get('Outer wall',0)}, support_retract="
                f"{a_off['support_retract']}→{a1['support_retract']})"
                if infill_ok and wall_ok else
                f"FAIL (infill_ok={infill_ok}, wall_ok={wall_ok}, "
                f"total {a_off['retract_total']}→{a1['retract_total']}, "
                f"off_types={off_types}, com_types={com_types}, "
                f"wall_diff={wall_diff}, wipe_outer_ok={wipe_outer_ok}, "
                f"support={a_off['support_retract']}→"
                f"{a1['support_retract']})")
        else:
            results["填充区回抽减少，外墙和支撑回抽不变"] = "FAIL (missing gcode)"

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
