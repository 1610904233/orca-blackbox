#!/usr/bin/env python3
# m8x_292_by_object_collision_combo.py — 飞书基线 #292（工艺参数组合, P0）
# feishu: baseline#292
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加立方体，复制为2个对象并调整
#       间距，保存默认组合切片作为对照；设置 print_sequence=by object /
#       extruder_clearance_radius=20mm / extruder_clearance_height_to_rod=30mm
#       后重新切片，并检查间距不足时的碰撞拦截。
# 预期:
#       1、非法或冲突配置被明确拒绝/纠正，不静默输出G-code；合法场景切片成功。
#       2、间距充足时按对象逐个打印，工具头避让生效。
#       3、间距不足时报告碰撞风险并阻止输出G-code。
#
# 实测口径（12-21，最新包 orca250_1215_adb6e40）：
#   - Add Primitive > Cube，右键 Clone 1 份得到 2 个对象（选中克隆体
#     X=121.0）；Move Position X=121.0->40.0，两立方体 bbox 间隙
#     83.42mm（充足间距）；
#   - 基准（默认）：echo print_sequence=by layer / radius=72.5 /
#     height_rod=27.5 / height_lid=140 / dist_rod=60；135 层，两对象
#     每层均出现（multi_obj_layers=135，EXCLUDE 块=270），各 6068 步；
#   - 组合写入：Prepare > Global > Advanced ON > Others，Special mode
#     的 Print sequence 下拉需把面板滚到 y~796（否则弹层贴底被截断且
#     tooltip 遮挡）；弹层两行 By layer / By object，点第二行左侧文字
#     选中 By object；Printer settings 铅笔 -> Basic information 页
#     滚到 Extruder Clearance（Radius 72.5 / Height to rod 27.5 /
#     Height to lid 140）；点击滚动区字段会触发 wx 自动滚动，字段应
#     用直接 HWND 消息点击聚焦后键入并 Enter 提交：radius=20、
#     height_to_rod=30；
#   - 合法组合（间距83.42mm）切片成功：echo print_sequence='by object' /
#     radius=20 / height_rod=30 / height_lid=140；270 层，逐件打印
#     （multi_obj_layers=0，EXCLUDE 块=2）：对象A 层0..134、对象B
#     层135..269，各 135 层 6068 步，路径/挤出量与基准逐对象一致，
#     bbox 间隙 83.42mm 不变；
#   - 间距不足（Move X 回到 121.0，bbox 间隙2.42mm）：右下角报红色
#     Error "Cube is too close to others, and collisions may be caused"
#     及黄色 Warning "Printing by object with caution. This function may
#     cause the print head to collide with printed parts during switching."；
#     Slice plate 按钮置灰（模板匹配 0.666 <0.85，click_slice_start 返回
#     False），Export 无保存对话框、不产出 G-code。
#
# 录像: artifacts/shots/m8x_292_by_object_collision_combo/m8x_292_by_object_collision_combo_run.mp4
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x292]"
KEYS = ("print_sequence", "extruder_clearance_radius",
        "extruder_clearance_height_to_rod",
        "extruder_clearance_height_to_lid",
        "extruder_clearance_dist_to_rod", "print_settings_id",
        "filament_type", "layer_height",
        "different_settings_to_system")
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")


def first_val(v):
    return str(v or "").split(",")[0].strip()


def parse_gcode(path):
    txt = path.read_text(errors="replace")
    echo_all = {}
    for raw in txt.splitlines():
        m = ECHO_RE.match(raw.strip())
        if m and m.group(1) not in echo_all:
            echo_all[m.group(1)] = m.group(2).strip()
    echo = {k: echo_all.get(k) for k in KEYS}
    m = re.search(r"^;\s*filament used \[g\]\s*=\s*(.*)$", txt, re.M)
    used = None
    if m:
        vals = [float(v) for v in re.split(r"[, ]+", m.group(1).strip()) if v]
        used = [i + 1 for i, v in enumerate(vals) if v > 0]

    cur_obj = "?"
    layer = -1
    layer_objs = defaultdict(list)
    objs = {}
    x = y = None
    for raw in txt.splitlines():
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            layer += 1
            continue
        mo = re.search(r"EXCLUDE_OBJECT_START NAME=([^\s]+)", s)
        if mo:
            cur_obj = mo.group(1)
            objs.setdefault(cur_obj, {
                "layers": set(), "moves": 0, "path": 0.0,
                "bbox": [1e9, -1e9, 1e9, -1e9]})
            objs[cur_obj]["layers"].add(layer)
            if cur_obj not in layer_objs[layer]:
                layer_objs[layer].append(cur_obj)
            continue
        if s.startswith("EXCLUDE_OBJECT_END"):
            cur_obj = "?"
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
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        if e > 0 and cur_obj in objs:
            b = objs[cur_obj]
            b["moves"] += 1
            if x is not None and y is not None:
                b["path"] += ((nx - x) ** 2 + (ny - y) ** 2) ** 0.5
            bb = b["bbox"]
            bb[0] = min(bb[0], nx); bb[1] = max(bb[1], nx)
            bb[2] = min(bb[2], ny); bb[3] = max(bb[3], ny)
        x, y = nx, ny
    seq = []
    for l in sorted(layer_objs):
        for o in layer_objs[l]:
            if not seq or seq[-1] != o:
                seq.append(o)
    return {
        "echo": echo, "used": used, "layers": layer + 1,
        "objects": objs, "layer_objs": layer_objs,
        "multi_obj_layers": sum(1 for v in layer_objs.values()
                                if len(v) > 1),
        "blocks": len(seq), "seq": seq,
    }


def crop_screen(rect):
    import cv2
    import numpy as np
    from harness import winutil
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    l, t, r, b = rect
    l = max(0, min(sw - 1, l)); r = max(l + 1, min(sw, r))
    t = max(0, min(sh - 1, t)); b = max(t + 1, min(sh, b))
    return img[t:b, l:r]


def dialog_dump(pd, tag):
    from harness import mix_dialog_util as mdu, winutil
    import material_settings_util as M
    words = M.capture_words(pd)
    rows = M.rows_of(words)
    print(f"{LOG} {tag} rows={len(rows)}")
    for y, t in rows:
        if any(q in t.lower() for q in ("clearance", "radius", "rod", "lid")):
            print(f"{LOG} {tag} y={y} {t!r}")
    ox, oy = winutil.client_to_screen(pd, 0, 0)
    edits = []
    for k in M.all_children(pd):
        if winutil.window_class(k) != "Edit":
            continue
        r = winutil.window_rect(k)
        val = mdu.edit_value(k)
        edits.append(((r[1] + r[3]) // 2 - oy, (r[0] + r[2]) // 2 - ox,
                      val, k, r))
    edits.sort()
    print(f"{LOG} {tag} edits={[(y, x, v) for y, x, v, k, r in edits]}")
    return rows, edits


def wheel_at(x, y, notches, delta=-120):
    import ctypes
    from harness import winutil
    winutil.user32.SetCursorPos(x, y)
    time.sleep(0.2)
    for _ in range(notches):
        ev = winutil._INPUT()
        ev.type = 0
        ev.value.dx = 0
        ev.value.dy = 0
        ev.value.mouseData = delta & 0xFFFFFFFF
        ev.value.dwFlags = 0x0800
        winutil.user32.SendInput(1, ctypes.byref(ev),
                                 ctypes.sizeof(winutil._INPUT))
        time.sleep(0.12)
    time.sleep(0.5)


def focus_edit_msg(pd, k, tag):
    from harness import winutil
    import material_settings_util as M
    rw = winutil.window_rect(k)
    cw, ch = rw[2] - rw[0], rw[3] - rw[1]
    lp = ((ch // 2) << 16) | ((cw // 2) & 0xFFFF)
    for attempt in range(2):
        winutil._send_msg(k, 0x0201, 0x0001, lp)
        winutil._send_msg(k, 0x0202, 0, lp)
        time.sleep(0.5)
        if M._focus_of(pd) == k:
            break
        if attempt == 0:
            M.strip_noactivate(pd)
    if M._focus_of(pd) != k:
        M._attach_focus(pd, k)
    focused = M._focus_of(pd) == k
    print(f"{LOG} {tag} msgfocus={focused} fg_dlg="
          f"{winutil.user32.GetForegroundWindow() == pd}")
    return focused


def set_edit_msg(pd, k, value, tag):
    from harness import mix_dialog_util as mdu
    old = mdu.edit_value(k)
    focus_edit_msg(pd, k, tag)
    mdu._send_keys([(0x11, False), (0x41, False), (0x41, True),
                    (0x11, True)])
    time.sleep(0.15)
    mdu._send_keys([(0x2E, False), (0x2E, True)])
    time.sleep(0.2)
    mdu._send_chars(str(value))
    time.sleep(0.4)
    mdu._send_keys([(0x0D, False), (0x0D, True)])
    time.sleep(0.9)
    live = mdu.edit_value(k)
    print(f"{LOG} {tag} old={old!r} live={live!r} "
          f"ok={live.strip() == str(value)}")
    return old, live.strip(), live.strip() == str(value)


def select_by_object(session):
    from harness import process_panel as pp, winutil, mixing_util
    import m8x_290_skirt_draft_shield_combo as c290
    y, txt = c290.find_row(session, lambda t: "print sequence" in t,
                           max_down=30)
    print(f"{LOG} ps row initial y={y} txt={txt!r}")
    for _step in range(10):
        vp = pp.options_viewport(session)
        if not vp:
            break
        rows = c290.rows_now(session)
        hit = next(((yy, tt) for yy, tt in rows
                    if "print sequence" in tt.lower()), None)
        if hit and hit[0] <= 800:
            y, txt = hit
            break
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.4)
        pp.neutralize_focus(session)
    print(f"{LOG} ps row moved y={y} txt={txt!r}")
    rc = c290.row_controls(session, y) if y is not None else []
    cands = [c for c in rc if c["cls"] == "wxWindowNR"
             and len(c["text"].strip()) > 0 and c["w"] >= 80]
    print(f"{LOG} ps cands={[(c['text'], c['rect']) for c in cands]}")
    if not cands:
        return False, None, None
    before = cands[0]["text"]
    if "object" in before.lower():
        return True, before, before
    c290.click_rect(cands[0]["rect"])
    time.sleep(0.8)
    winutil.user32.SetCursorPos(1000, 700)
    time.sleep(0.8)
    pops = [(cl, ti, re_, hw) for cl, ti, re_, hw in
            mixing_util.toplevel(session.pid)
            if cl == "wxWindowNR" and ti == "panel"]
    print(f"{LOG} pops={pops}")
    if pops:
        pr = pops[-1][2]
        lx = pr[0] + 30
        ly = pr[1] + int((pr[3] - pr[1]) * 0.78)
        winutil.real_click_screen(lx, ly)
        time.sleep(1.0)
        print(f"{LOG} clicked popup row2 @({lx},{ly})")
    pp.neutralize_focus(session)
    winutil.user32.SetCursorPos(1000, 700)
    time.sleep(0.5)
    rc2 = c290.row_controls(session, y)
    texts = [c["text"] for c in rc2 if c["cls"] == "wxWindowNR"
             and len(c["text"].strip()) > 0 and c["w"] >= 80]
    print(f"{LOG} ps rc after={[(c['text'], c['rect']) for c in rc2]} "
          f"texts={texts}")
    after = texts[0] if texts else ""
    return any("object" in t.lower() for t in texts), before, after


def set_clearance_fields(session):
    from harness import winutil, mixing_util
    pd = next((h for c, t, r, h in mixing_util.toplevel(session.pid)
               if c == "#32770" and "printer" in (t or "").lower()), None)
    print(f"{LOG} printer dialog={pd}")
    if not pd:
        return False, {}
    winutil.force_set_foreground(pd)
    time.sleep(0.4)
    dl, dt, dr, db = winutil.window_rect(pd)
    rows, edits = dialog_dump(pd, "basic0")
    def find_edit(row_y, edits_now):
        return next(((k, r) for ey, ex, v, k, r in edits_now
                     if abs(ey - row_y) <= 20), None)
    def ensure_visible(rows_now, edits_now, word, tag):
        for step in range(14):
            hit = next(((y, t) for y, t in rows_now
                        if word in t.lower()
                        and "distance" not in t.lower()), None)
            if hit:
                before = find_edit(hit[0], edits_now)
                if before:
                    return rows_now, edits_now, hit[0], before
            wheel_at(dl + 60, dt + 180, 1, -120)
            rows_now, edits_now = dialog_dump(pd, f"{tag}{step+1}")
        return rows_now, edits_now, None, None
    info = {}
    rows, edits, rad_y, tr = ensure_visible(rows, edits, "radius", "scroll_r")
    print(f"{LOG} rad_y={rad_y} k={tr[0] if tr else None}")
    if tr:
        o, v, ok = set_edit_msg(pd, tr[0], "20", "radius")
        info.update(radius_old=o, radius_new=v, radius_ok=ok)
    time.sleep(0.5)
    rows, edits = dialog_dump(pd, "after_radius")
    rows, edits, rod_y, tr = ensure_visible(rows, edits, "rod", "scroll_h")
    print(f"{LOG} rod_y={rod_y} k={tr[0] if tr else None}")
    if tr:
        o, v, ok = set_edit_msg(pd, tr[0], "30", "height_rod")
        info.update(rod_old=o, rod_new=v, rod_ok=ok)
    time.sleep(0.5)
    rows, edits = dialog_dump(pd, "after_rod")
    print(f"{LOG} final_edits={[(y, v) for y, x, v, k, r in edits]}")
    winutil.close_window(pd)
    time.sleep(1.0)
    return bool(info.get("radius_ok") and info.get("rod_ok")), info


def toast_texts(out_dir):
    import cv2
    import numpy as np
    from harness import winutil, mix_dialog_util as mdu
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    cv2.imwrite(str(out_dir / "m8x_292_collision_toast.png"), img)
    raw_crop = img[750:970, 1450:1915]
    raw = mdu.ocr_words_img(raw_crop, scale=3, psm=6)
    red_crop = img[780:860, 1520:1915]
    red_raw = mdu.ocr_words_img(red_crop, scale=4, psm=6)
    gray = cv2.cvtColor(red_crop, cv2.COLOR_BGR2GRAY)
    inv = cv2.cvtColor(255 - gray, cv2.COLOR_GRAY2BGR)
    red_inv = mdu.ocr_words_img(inv, scale=4, psm=6)
    print(f"{LOG} toast raw={raw}")
    print(f"{LOG} toast red_raw={red_raw}")
    print(f"{LOG} toast red_inv={red_inv}")
    texts = (" ".join(w[0] for w in raw) + " " +
             " ".join(w[0] for w in red_raw) + " " +
             " ".join(w[0] for w in red_inv))
    return texts


def main() -> int:
    import argparse
    import m7_common as m7
    from harness import anchors, process_panel as pp, winutil
    from m1_minimal_loop import capture_bgr
    from m2_slice_chain import RESOURCE, click_slice_start
    import m8x_238_export_gcode_gate as c238
    import m8x_273_travel_speed_combo as c273
    import m8x_283_wipe_tower_combo as c283
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    out_dir = Path(args.datadir).parent
    g0 = out_dir / "m8x_292_g0.gcode"
    g1 = out_dir / "m8x_292_g1.gcode"
    g_block = out_dir / "m8x_292_blocked.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_cube = c273.add_cube(session)
        time.sleep(1.0)
        ok_clone, n_obj = c273.clone_once(session)
        results["添加立方体并复制为2个对象"] = (
            f"PASS (cube={ok_cube}, clone={ok_clone}, objects={n_obj})"
            if ok_cube and ok_clone and n_obj == 2
            else f"FAIL (cube={ok_cube}, clone={ok_clone}, objects={n_obj})")
        if not results["添加立方体并复制为2个对象"].startswith("PASS"):
            return m7.m7_verdict(results)

        cur_pos, boxes = c283.read_position(session)
        print(f"{LOG} position before move cur={cur_pos} boxes={boxes}")
        ok_mv, cur_mv = c283.move_x(session, 40.0)
        results["调整间距为充足"] = (
            f"PASS (Move X {cur_pos}->{cur_mv}, 目标40.0mm)"
            if ok_mv and cur_mv is not None and abs(cur_mv - 40.0) <= 0.6
            else f"FAIL (before={cur_pos}, ok={ok_mv}, after={cur_mv})")
        if not results["调整间距为充足"].startswith("PASS"):
            return m7.m7_verdict(results)

        # Baseline default slice at legal spacing
        sliced0 = c290.slice_export(session, g0, "baseline")
        ok0 = g0.exists() and g0.stat().st_size > 0
        a0 = parse_gcode(g0) if ok0 else None
        if a0:
            print(f"{LOG} baseline echo={a0['echo']} used={a0['used']} "
                  f"layers={a0['layers']} multi={a0['multi_obj_layers']} "
                  f"blocks={a0['blocks']} seq={a0['seq']} objs={a0['objects']}")
        def obj_gap(a):
            keys = sorted(a["objects"])
            if len(keys) != 2:
                return None
            oa, ob = a["objects"][keys[0]]["bbox"], a["objects"][keys[1]]["bbox"]
            dx = max(oa[0] - ob[1], ob[0] - oa[1], 0.0)
            dy = max(oa[2] - ob[3], ob[2] - oa[3], 0.0)
            return dx, dy
        gap0 = obj_gap(a0) if a0 else None
        base_ok = bool(
            a0
            and first_val(a0["echo"].get("print_sequence")) == "by layer"
            and first_val(a0["echo"].get("extruder_clearance_radius")) == "72.5"
            and first_val(a0["echo"].get(
                "extruder_clearance_height_to_rod")) == "27.5"
            and first_val(a0["echo"].get(
                "extruder_clearance_height_to_lid")) == "140"
            and "0.20mm Standard" in (a0["echo"].get("print_settings_id") or "")
            and "PLA" in (a0["echo"].get("filament_type") or "").upper()
            and a0["used"] == [1]
            and a0["layers"] == 135
            and a0["multi_obj_layers"] == 135
            and a0["blocks"] == 270
            and len(a0["objects"]) == 2
            and gap0 is not None and abs(gap0[0] - 83.42) <= 0.1
            and all(len(o["layers"]) == 135 and o["moves"] == 6068
                    for o in a0["objects"].values()))
        results["默认基准切片+导出（By layer）"] = (
            f"PASS (echo ps=by layer/radius=72.5/height_rod=27.5, "
            f"layers={a0['layers']}, multi_obj_layers="
            f"{a0['multi_obj_layers']}, blocks={a0['blocks']}, "
            f"gap={gap0[0]:.2f}mm, objs="
            f"{ {k: (len(v['layers']), v['moves']) for k, v in a0['objects'].items()} })"
            if sliced0 and base_ok else
            f"FAIL (slice={sliced0}, echo="
            f"{ {k: a0['echo'].get(k) for k in KEYS[:4]} if a0 else None}, "
            f"layers={a0['layers'] if a0 else None}, "
            f"multi={a0['multi_obj_layers'] if a0 else None}, "
            f"blocks={a0['blocks'] if a0 else None}, gap={gap0}, "
            f"objs={a0['objects'] if a0 else None})")
        if not results["默认基准切片+导出（By layer）"].startswith("PASS"):
            return m7.m7_verdict(results)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        global_ok = c286.click_scope(session, "Global")
        time.sleep(1.0)
        adv_ok = c290.enable_advanced(session)
        others_ok = pp.click_tab(session, "Others", "skirt")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        print(f"{LOG} advance rows={c290.rows_now(session)}")
        ps_ok, ps_before, ps_after = select_by_object(session)

        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.3)
        winutil.real_click_screen(383, 158)
        time.sleep(2.0)
        clr_ok, clr_info = set_clearance_fields(session)
        print(f"{LOG} clearance ok={clr_ok} info={clr_info}")

        # Legal combo slice
        pp.neutralize_focus(session)
        sliced1 = c290.slice_export(session, g1, "combo")
        ok1 = g1.exists() and g1.stat().st_size > 0
        a1 = parse_gcode(g1) if ok1 else None
        if a1:
            print(f"{LOG} combo echo={a1['echo']} used={a1['used']} "
                  f"layers={a1['layers']} multi={a1['multi_obj_layers']} "
                  f"blocks={a1['blocks']} seq={a1['seq']} objs={a1['objects']}")

        echo_want = {
            "print_sequence": "by object",
            "extruder_clearance_radius": "20",
            "extruder_clearance_height_to_rod": "30",
            "extruder_clearance_height_to_lid": "140",
        }
        echo_bad = ({k: first_val(a1["echo"].get(k)) for k, v in echo_want.items()
                     if first_val(a1["echo"].get(k)) != v} if a1 else {})
        preset = a1["echo"].get("print_settings_id") if a1 else None
        preset_ok = "0.20mm Standard" in (preset or "")
        fil_ok = "PLA" in ((a1["echo"].get("filament_type") or "")
                           if a1 else "").upper()
        used_ok = bool(a1 and a1["used"] == [1])
        ui_ok = bool(global_ok and adv_ok and others_ok and ps_ok and clr_ok)
        param_ok = bool(ui_ok and not echo_bad and preset_ok and fil_ok
                        and used_ok)
        results["组合参数写入（print_sequence=by object/"
                "radius=20/height_to_rod=30）"] = (
            f"PASS (global={global_ok}, adv={adv_ok}, others={others_ok}, "
            f"ps={ps_before}->{ps_after}, radius="
            f"{clr_info.get('radius_old')}->{clr_info.get('radius_new')}, "
            f"rod={clr_info.get('rod_old')}->{clr_info.get('rod_new')}, "
            f"echo ps={first_val(a1['echo'].get('print_sequence'))}/"
            f"radius={first_val(a1['echo'].get('extruder_clearance_radius'))}/"
            f"height_rod={first_val(a1['echo'].get('extruder_clearance_height_to_rod'))})"
            if param_ok else
            f"FAIL (global={global_ok}, adv={adv_ok}, tab={others_ok}, "
            f"ps={ps_ok}/{ps_before}->{ps_after}, clr={clr_ok}/{clr_info}, "
            f"echo_bad={echo_bad}, preset={preset!r}, "
            f"filament_type={(a1['echo'].get('filament_type') if a1 else None)!r}, "
            f"used={(a1['used'] if a1 else None)})")
        results["组合后切片+导出（间距充足）"] = (
            f"PASS (echo={len(a1['echo']) if a1 else 0} keys, "
            f"size={g1.stat().st_size if g1.exists() else 0})"
            if sliced1 and ok1 and a1 and a1["echo"] else "FAIL")
        if (not results["组合参数写入（print_sequence=by object/"
                         "radius=20/height_to_rod=30）"].startswith("PASS")
                or not results["组合后切片+导出（间距充足）"].startswith("PASS")):
            return m7.m7_verdict(results)

        gap1 = obj_gap(a1)
        seq_ok = False
        if a1 and len(a1["objects"]) == 2:
            ranges = []
            for k in a1["seq"]:
                ls = a1["objects"][k]["layers"]
                ranges.append((k, min(ls), max(ls), len(ls)))
            seq_ok = bool(
                a1["blocks"] == 2 and len(a1["seq"]) == 2
                and a1["multi_obj_layers"] == 0
                and a1["layers"] == 270
                and len(ranges) == 2
                and {r[1:3] for r in ranges} == {(0, 134), (135, 269)}
                and all(r[3] == 135 for r in ranges))
        else:
            ranges = []
        results["间距充足时按对象逐个打印且工具头避让生效"] = (
            f"PASS (echo by object/radius=20/height_rod=30, "
            f"layers={a1['layers']}, objects sequential blocks={a1['blocks']}, "
            f"multi_obj_layers={a1['multi_obj_layers']}, ranges="
            f"{[(r[0], r[1], r[2], r[3]) for r in ranges]}, "
            f"gap={gap1[0]:.2f}mm)"
            if seq_ok and gap1 is not None and abs(gap1[0] - 83.42) <= 0.1
            else f"FAIL (blocks={a1['blocks']}, seq={a1['seq']}, "
                 f"multi={a1['multi_obj_layers']}, layers={a1['layers']}, "
                 f"ranges={ranges}, gap={gap1})")

        # Object geometry unchanged (path length/moves per object)
        geom_bad = {}
        if a0 and a1 and len(a0["objects"]) == 2 and len(a1["objects"]) == 2:
            for k in sorted(a0["objects"]):
                if k not in a1["objects"]:
                    geom_bad[k] = "missing"
                    continue
                o0, o1 = a0["objects"][k], a1["objects"][k]
                if o0["moves"] != o1["moves"]:
                    geom_bad[k] = f"moves {o0['moves']}->{o1['moves']}"
                elif abs(o0["path"] - o1["path"]) > 1.0:
                    geom_bad[k] = (f"path {o0['path']:.1f}->"
                                   f"{o1['path']:.1f}")
                else:
                    bb0, bb1 = o0["bbox"], o1["bbox"]
                    if max(abs(x - y) for x, y in zip(bb0, bb1)) > 0.1:
                        geom_bad[k] = f"bbox {bb0}->{bb1}"
        else:
            geom_bad["objects"] = "parse"
        results["模型本体路径与外形不变"] = (
            f"PASS (2 objects moves=6068 each unchanged, "
            f"path_lengths={[round(o['path'], 1) for o in a1['objects'].values()]}, "
            f"bboxes unchanged)"
            if not geom_bad else f"FAIL ({geom_bad})")

        if (not results["间距充足时按对象逐个打印且工具头避让生效"]
                .startswith("PASS")):
            return m7.m7_verdict(results)

        # Insufficient spacing: move clone back to X=121 (bbox gap 2.42mm)
        print(f"{LOG} switch prepare2={c238.switch_to_prepare(session)}")
        time.sleep(1.2)
        print(f"{LOG} position before back={c283.read_position(session)[0]}")
        ok_mv2, cur_mv2 = c283.move_x(session, 121.0)
        print(f"{LOG} move-back ok={ok_mv2} cur={cur_mv2}")
        time.sleep(1.2)
        texts = toast_texts(out_dir)
        low = texts.lower()
        risk_ok = ("collide" in low or "collision" in low) and (
            "too close" in low or "caution" in low or "collision" in low)
        score_idle, _, _, _, _ = anchors.match(
            capture_bgr(session),
            str(RESOURCE / "slice_plate_button.png"))
        score_done, _, _, _, _ = anchors.match(
            capture_bgr(session),
            str(RESOURCE / "slice_button_done.png"))
        slice_started = click_slice_start(session, attempts=1)
        from m3_common import export_and_check
        if g_block.exists():
            g_block.unlink()
        exp_ok, _b = export_and_check(session, g_block, timeout_s=10)
        blocked_ok = (not slice_started) and (not exp_ok) and not g_block.exists()
        results["间距不足时报告碰撞风险并阻止输出G-code"] = (
            f"PASS (gap=2.42mm, toast risk_ok={risk_ok}, "
            f"slice_btn_idle={score_idle:.3f}/done={score_done:.3f}, "
            f"slice_started={slice_started}, export_ok={exp_ok}, "
            f"gcode_exists={g_block.exists()})"
            if risk_ok and blocked_ok else
            f"FAIL (move_back={ok_mv2}/{cur_mv2}, risk_ok={risk_ok}, "
            f"slice_btn={score_idle:.3f}/{score_done:.3f}, "
            f"slice_started={slice_started}, export_ok={exp_ok}, "
            f"gcode_exists={g_block.exists()}, toast={low[:400]!r})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
