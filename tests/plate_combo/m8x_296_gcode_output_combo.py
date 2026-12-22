#!/usr/bin/env python3
# m8x_296_gcode_output_combo.py — 飞书基线 #296（工艺参数组合, P0）
# feishu: baseline#296
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加标准模型 > 立方体，复制为 2 个
#       对象，并保存默认组合切片作为对照；设置 gcode_comments=1 /
#       gcode_add_line_number=1 / gcode_label_objects=1 /
#       filename_format={input_filename}_{plate_name}.gcode 后重新切片，
#       对照基准检查配置、G-code 与文件名。
# 预期（用户 12-22 更新）:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、G-code包含注释和对象标签；U1/Klipper 下 gcode_add_line_number=1
#          不输出 Nx 行号；默认文件名按 filename_format 模板生成
#          （Cube.gcode_）。
#       3、非注释运动指令和刀路与默认基准完全一致。
#
# 实测口径（12-22，最新包 orca250_1220_94d7c44；2.4.2 参考行为一致）：
#   - 模型 = Add Primitive > Cube + Clone（默认 1 份自动排列）→ 2 个对象；
#     默认基准 echo：gcode_comments=0 / gcode_add_line_number=0 /
#     gcode_label_objects=1 / exclude_object=1 / gcode_flavor=klipper /
#     filename_format={input_filename_base}_{filament_type[initial_tool]}_
#     {print_time}.gcode；135 层，运动指令 >19000 条且行内注释=0；
#     保存对话框默认建议文件名 Cube_PLA_<时间>；
#   - G-code output 页：Verbose G-code（gcode_comments）/ Label objects /
#     Exclude objects；Add line number（gcode_add_line_number）默认隐藏，
#     需开启顶栏菜单 Preferences > Developer mode 后才出现；
#     Filename format 为多行编辑框（设置时按 Enter 会写入换行符导致默认
#     文件名为空，需点 Process 标题失焦）；
#   - 组合回显：gcode_comments=1 / gcode_add_line_number=1 /
#     gcode_label_objects=1 / gcode_flavor=klipper /
#     filename_format={input_filename}_{plate_name}.gcode；
#     different_settings_to_system 含
#     filename_format;gcode_add_line_number;gcode_comments；
#   - 文件名：保存对话框默认建议名 = Cube.gcode_（{input_filename} 解析为
#     Cube.gcode（含扩展名）、{plate_name} 为空、末尾 .gcode 扩展名被
#     对话框隐藏；完整模板结果 Cube.gcode_.gcode）；2.4.2 同；
#   - 注释：Verbose 为命令追加行内注释，如 G1 ... E... ; perimeter、
#     G1 ... ; move to first perimeter point、G1 E-1.5 F1800 ; retract；
#     运动指令带行内注释 >14000 条；
#   - 标签：两个对象 Cube_id_0_copy_0 / Cube_id_1_copy_0 的
#     EXCLUDE_OBJECT_DEFINE/START/END 与 `; printing object Cube id:0/1 copy 0`
#     与基准一致（Label objects 默认即 1，270 条 printing object）；
#   - 行号：gcode_add_line_number=1 已写入回显和差异项，但全文 Nx 行号
#     0 行（行首/行内均 0；gcode_flavor=klipper，2.4.2 参考 G-code 同）；
#   - 非注释运动指令：去除行内注释/行号后 G0/G1/G2/G3 命令序列与基准
#     逐条一致（数量与坐标/E/F/I/J 完全一致）。
#
# 录像: artifacts/shots/m8x_296_gcode_output_combo/m8x_296_gcode_output_combo_run.mp4
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x296]"
ECHO_KEYS = ("gcode_comments", "gcode_add_line_number", "gcode_label_objects",
             "exclude_object", "reduce_infill_retraction", "filename_format",
             "gcode_flavor", "layer_height", "print_settings_id",
             "filament_type", "different_settings_to_system")
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")
MOTION_RE = re.compile(r"^(G0|G1|G2|G3)\b")


def parse_gcode(path):
    txt = path.read_text(errors="replace")
    lines = txt.splitlines()
    echo = {}
    for raw in lines:
        m = ECHO_RE.match(raw.strip())
        if m and m.group(1) in ECHO_KEYS and m.group(1) not in echo:
            echo[m.group(1)] = m.group(2).strip()
    layers = sum(1 for l in lines if l.strip() == ";LAYER_CHANGE")
    motion = []
    norm_motion = []
    n_prefix = []
    n_inline = []
    for raw in lines:
        s = raw.strip()
        code = s.split(";")[0].strip()
        if re.match(r"^\s*N\d+\b", s):
            n_prefix.append(s)
        if code and re.search(r"\bN\d+\b", code):
            n_inline.append(s)
        if MOTION_RE.match(s):
            motion.append(s)
            norm = s.split(";")[0].strip()
            norm = re.sub(r"^N\d+\s*", "", norm)
            norm_motion.append(" ".join(norm.split()))
    inline_motion = [m for m in motion if ";" in m]
    defs = [l.strip() for l in lines if l.strip().startswith("EXCLUDE_OBJECT_DEFINE")]
    starts = sum(1 for l in lines if l.strip().startswith("EXCLUDE_OBJECT_START"))
    ends = sum(1 for l in lines if l.strip().startswith("EXCLUDE_OBJECT_END"))
    print_objs = [l.strip() for l in lines if l.strip().startswith("; printing object")]
    body = "\n".join(l for l in lines if not l.startswith("; iVBOR"))
    return {
        "echo": echo, "lines": len(lines), "layers": layers,
        "motion": motion, "norm_motion": norm_motion,
        "inline_motion": inline_motion, "n_prefix": n_prefix,
        "n_inline": n_inline, "defs": defs, "starts": starts, "ends": ends,
        "print_objs": print_objs, "body": body,
    }


def export_observe(session, out_path, tag):
    from harness import export_util, winutil, mix_dialog_util as mdu
    out_path = Path(out_path)
    try:
        out_path.unlink(missing_ok=True)
    except OSError:
        pass
    export_util._dismiss_stale_prompts(session)
    mode = export_util.switch_to_export_mode(session)
    _, main = export_util.find_print_buttons(session.hwnd)
    print(f"{LOG} {tag} export mode={mode} main={main[0] if main else None}")
    if not main:
        return False, None
    export_util._click_center(session, main[1])
    dlg = export_util.wait_save_dialog(session.pid, timeout_s=8.0)
    if not dlg:
        rect = main[1]
        sx, sy = winutil.client_to_screen(
            session.hwnd, (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2)
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(0.25)
        winutil.real_click_screen(sx, sy)
        dlg = export_util.wait_save_dialog(session.pid, timeout_s=15.0)
    if not dlg:
        print(f"{LOG} {tag} NO save dialog")
        return False, None
    edit = export_util.find_edit(dlg[3])
    default = mdu.edit_value(edit) if edit else None
    print(f"{LOG} {tag} savedlg title={dlg[1]!r} default={default!r} edit={edit}")
    if edit is None:
        return False, default
    winutil.select_all(edit)
    winutil.msg_text(edit, str(out_path))
    winutil._send_msg(dlg[3], 0x0111, 1, 0)
    ok = export_util.wait_file(out_path, timeout_s=120)
    print(f"{LOG} {tag} export_ok={ok} size="
          f"{out_path.stat().st_size if out_path.exists() else 0}")
    return ok, default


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


def open_prefs(session):
    from harness import winutil, export_util, topbar_util
    from m7_common import _menu_item_rect
    winutil.force_set_foreground(session.hwnd)
    time.sleep(0.4)
    for x in (72, 70, 74, 68, 76):
        y = 20
        winutil.user32.SetCursorPos(x, y)
        time.sleep(0.2)
        winutil.real_click_screen(x, y)
        time.sleep(0.9)
        menus = topbar_util.wait_menu_popup(session.pid, timeout_s=1.5)
        if not menus:
            continue
        mt = topbar_util._menu_tuple(session, menus)
        if not mt:
            topbar_util.close_menu_windows(session.pid)
            continue
        _rect, mhwnd, hmenu = mt
        rows = [(r[0], r[1]) for r in topbar_util.menu_items(hmenu)]
        print(f"{LOG} prefs click x={x} rows={rows}")
        idx = next((i for i, l in rows if "preference" in l.lower()), None)
        if idx is not None:
            mr = _menu_item_rect(mhwnd, hmenu, idx)
            cx, cy = (mr[0] + mr[2]) // 2, (mr[1] + mr[3]) // 2
            winutil.user32.SetCursorPos(cx, cy)
            time.sleep(0.2)
            winutil.real_click_screen(cx, cy)
            time.sleep(1.5)
            return export_util.wait_toplevel(
                session.pid,
                lambda c, t, r: c == "#32770" and "pref" in (t or "").lower(),
                timeout_s=8.0)
        topbar_util.close_menu_windows(session.pid)
        time.sleep(0.5)
    return None


def toggle_devmode(session, dlg):
    from harness import winutil, export_util
    import cv2
    import numpy as np
    dhwnd, drect = dlg[3], dlg[2]

    def labels():
        return [r for t, r, ch in export_util._children_texts(dhwnd)
                if t.strip().lower() == "developer mode"]

    cx = (drect[0] + drect[2]) // 2
    cy = (drect[1] + drect[3]) // 2
    labs = []
    for i in range(90):
        labs = labels()
        if labs and any(drect[1] + 30 < (r[1] + r[3]) // 2 <
                        drect[3] - 25 for r in labs):
            print(f"{LOG} dev scroll stop i={i} labs={labs}")
            break
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.08)
        winutil.user32.mouse_event(0x0800, 0, 0, -120, 0)
        time.sleep(0.22)
    labs = labels()
    print(f"{LOG} dev labels={labs} dlg={drect}")
    if not labs:
        winutil.close_window(dhwnd)
        return False, None, None
    lab = max(labs, key=lambda r: r[0])
    px, py = lab[0] - 24, (lab[1] + lab[3]) // 2

    def box(x0, y0, x1, y1):
        sw, sh, buf = winutil.screen_grab()
        img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                           cv2.COLOR_BGRA2BGR)
        sub = img[max(0, y0):y1, max(0, x0):x1].astype(int)
        return tuple(int(v) for v in sub.mean(axis=(0, 1)))

    before = box(px - 9, py - 9, px + 9, py + 9)
    winutil.user32.SetCursorPos(px, py)
    time.sleep(0.25)
    winutil.real_click_screen(px, py)
    time.sleep(1.2)
    after = box(px - 9, py - 9, px + 9, py + 9)
    print(f"{LOG} dev click @({px},{py}) before={before} after={after} "
          f"diff={sum(before) - sum(after)} lab={lab}")
    winutil.close_window(dhwnd)
    time.sleep(1.2)
    return (sum(before) - sum(after) > 30), before, after


def set_filename_noenter(session, value):
    from harness import process_panel as pp, mix_dialog_util as mdu, winutil
    import m8x_290_skirt_draft_shield_combo as c290
    y, txt = c290.find_row(
        session, lambda t: "filename format" in t, max_down=50)
    print(f"{LOG} filename row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    rc = c290.row_controls(session, y)
    edits = [c for c in rc if c["cls"] == "Edit"]
    print(f"{LOG} filename ctrls="
          f"{[(c['text'], c['cls'], c['rect'], c['w'], c['h']) for c in rc]}")
    if not edits:
        return False, None, None, txt
    ctl = edits[0]
    hwnd, rect = ctl["hwnd"], ctl["rect"]
    old = mdu.edit_value(hwnd)
    if old == value:
        return True, old, old, txt
    x, y2 = (rect[0] + rect[2]) // 2, rect[1] + 14
    ok_focus = False
    for _ in range(4):
        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.3)
        winutil.user32.SetCursorPos(x, y2)
        time.sleep(0.15)
        winutil.real_click_screen(x, y2)
        time.sleep(0.4)
        if pp.focus_hwnd(hwnd) == hwnd:
            ok_focus = True
            break
    print(f"{LOG} filename focus={ok_focus} @({x},{y2}) rect={rect}")
    if not ok_focus:
        return False, old, None, txt
    mdu._send_keys([(0x11, False), (0x41, False), (0x41, True), (0x11, True)])
    time.sleep(0.15)
    mdu._send_keys([(0x2E, False), (0x2E, True)])
    time.sleep(0.2)
    mdu._send_chars(value)
    time.sleep(0.4)
    c290.click_process_title(session)
    time.sleep(0.8)
    new = mdu.edit_value(hwnd)
    print(f"{LOG} filename edit old={old!r} new={new!r} exact={new == value}")
    return new == value, old, new, txt


def robust_slice(session, out_dir, tag):
    import m7_common as m7
    from harness import anchors, winutil, mixing_util
    from m1_minimal_loop import capture_bgr
    from m2_slice_chain import RESOURCE, wait_slicing_done
    from m3_common import slice_and_wait
    state = m7.wait_slice_button_ready(session, timeout_s=60)
    print(f"{LOG} {tag} slice state={state!r}")
    if state == "done":
        started = m7.click_slice_again(session)
        if started:
            return wait_slicing_done(session, timeout_s=300)[0]
    ok = slice_and_wait(session, model_arrived=False, timeout_s=300)
    if ok:
        return True
    img = capture_bgr(session)
    import cv2
    cv2.imwrite(str(out_dir / f"m8x_296_{tag}_slice_fail.png"), img)
    score, l, t, r, b = anchors.match(
        img, str(RESOURCE / "slice_plate_button.png"))
    print(f"{LOG} {tag} slice fail score={score} rect={(l, t, r, b)}")
    tops = [(c, t, r, h) for c, t, r, h in mixing_util.toplevel(session.pid)]
    print(f"{LOG} {tag} toplevels={tops}")
    if score >= 0.7:
        cx, cy = (l + r) // 2, (t + b) // 2
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.25)
        winutil.real_click_screen(cx, cy)
        time.sleep(5.0)
        return wait_slicing_done(session, timeout_s=300)[0]
    return False


def main() -> int:
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_273_travel_speed_combo as c273
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session, slice_and_wait

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    out_dir = Path(args.datadir).parent
    g0 = out_dir / "m8x_296_g0.gcode"
    g1 = out_dir / "m8x_296_g1.gcode"
    target_fmt = "{input_filename}_{plate_name}.gcode"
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

        # 1) baseline default slice/export (observe default filename)
        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=240)
        ok0, def0 = export_observe(session, g0, "baseline")
        b0 = parse_gcode(g0) if g0.exists() and g0.stat().st_size else None
        if b0:
            print(f"{LOG} baseline echo={b0['echo']}")
            print(f"{LOG} baseline lines={b0['lines']} layers={b0['layers']} "
                  f"motion={len(b0['motion'])} "
                  f"inline={len(b0['inline_motion'])} defs={len(b0['defs'])} "
                  f"print_obj={len(b0['print_objs'])}")
        base_ok = bool(
            b0
            and b0["echo"].get("gcode_comments") == "0"
            and b0["echo"].get("gcode_add_line_number") == "0"
            and b0["echo"].get("gcode_label_objects") == "1"
            and b0["echo"].get("exclude_object") == "1"
            and b0["echo"].get("gcode_flavor") == "klipper"
            and "0.20mm Standard" in (b0["echo"].get(
                "print_settings_id") or "")
            and "PLA" in (b0["echo"].get("filament_type") or "").upper()
            and b0["layers"] >= 130
            and len(b0["motion"]) > 10000
            and len(b0["inline_motion"]) == 0
            and len(b0["defs"]) == 2
            and any("Cube_id_0_copy_0" in d for d in b0["defs"])
            and any("Cube_id_1_copy_0" in d for d in b0["defs"])
            and def0 and str(def0).startswith("Cube_PLA_"))
        results["默认基准切片+导出（gcode_comments=0/行号=0）"] = (
            f"PASS (default={def0!r}, layers={b0['layers']}, "
            f"motion={len(b0['motion'])}, inline_comment=0, "
            f"defs={len(b0['defs'])}, print_obj={len(b0['print_objs'])})"
            if sliced0 and ok0 and base_ok else
            f"FAIL (slice={sliced0}, export={ok0}, default={def0!r}, "
            f"echo={b0['echo'] if b0 else None}, "
            f"layers={b0['layers'] if b0 else None}, "
            f"motion={len(b0['motion']) if b0 else None}, "
            f"inline={len(b0['inline_motion']) if b0 else None}, "
            f"defs={b0['defs'] if b0 else None})")
        if not results["默认基准切片+导出（gcode_comments=0/行号=0）"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 2) UI: Prepare/Global/Advanced/Others -> verbose -> Developer mode
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} scope global={c286.click_scope(session, 'Global')}")
        time.sleep(1.0)
        adv_ok = c290.enable_advanced(session)
        tab_ok = pp.click_tab(session, "Others", "skirt", timeout_s=20.0)
        time.sleep(1.0)
        print(f"{LOG} adv={adv_ok} others={tab_ok}")
        ok_v, _bv, _av, t_v = set_check(
            session, lambda t: "verbose g-code" in t, "verbose", True)

        dlg = open_prefs(session)
        print(f"{LOG} prefs={dlg[:3] if dlg else None}")
        dev_ok, dev_b, dev_a = (False, None, None)
        if dlg:
            dev_ok, dev_b, dev_a = toggle_devmode(session, dlg)
            print(f"{LOG} dev_toggled={dev_ok} {dev_b}->{dev_a}")
        time.sleep(1.0)
        print(f"{LOG} prepare2={c238.switch_to_prepare(session)}")
        time.sleep(1.0)
        print(f"{LOG} others2={pp.click_tab(session, 'Others', 'skirt', timeout_s=20.0)}")
        time.sleep(1.0)
        ok_ln, b_ln, a_ln, t_ln = set_check(
            session, lambda t: "add line number" in t or
            ("line number" in t and "line width" not in t), "linenum", True)
        ok_v2, _b2, _a2, t_v2 = set_check(
            session, lambda t: "verbose g-code" in t, "verbose2", True)
        ok_lb, b_lb, a_lb, t_lb = set_check(
            session, lambda t: "label objects" in t, "labelobj", True)
        ok_fn, old_fn, new_fn, row_fn = set_filename_noenter(
            session, target_fmt)
        ui_ok = bool(adv_ok and tab_ok and ok_v and ok_ln
                     and ok_v2 and ok_lb and ok_fn)
        results["G-code输出页面设置（Developer mode/注释/行号/标签/文件名格式）"] = (
            f"PASS (dev_click_diff={sum(dev_b)-sum(dev_a) if dev_b else None}, "
            f"verbose={t_v!r}, add_line_number={t_ln!r}, "
            f"label={t_lb!r}, filename exact={new_fn!r})"
            if ui_ok else
            f"FAIL (adv={adv_ok}, others={tab_ok}, verbose={ok_v}/{t_v!r}, "
            f"prefs={dlg[:3] if dlg else None}, dev={dev_ok}/{dev_b}/{dev_a}, "
            f"linenum={ok_ln}/{t_ln!r}, verbose2={ok_v2}/{t_v2!r}, "
            f"label={ok_lb}/{t_lb!r}, filename={ok_fn}/{old_fn!r}->"
            f"{new_fn!r} row={row_fn!r})")
        if not ui_ok:
            return m7.m7_verdict(results)

        # 3) combo slice/export (observe default filename)
        sliced1 = robust_slice(session, out_dir, "combo")
        ok1, def1 = export_observe(session, g1, "combo")
        b1 = parse_gcode(g1) if g1.exists() and g1.stat().st_size else None
        if b1:
            print(f"{LOG} combo echo={b1['echo']}")
            print(f"{LOG} combo lines={b1['lines']} layers={b1['layers']} "
                  f"motion={len(b1['motion'])} "
                  f"inline={len(b1['inline_motion'])} defs={len(b1['defs'])} "
                  f"n_prefix={len(b1['n_prefix'])} "
                  f"n_inline={len(b1['n_inline'])}")
        echo_want = {
            "gcode_comments": "1",
            "gcode_add_line_number": "1",
            "gcode_label_objects": "1",
            "gcode_flavor": "klipper",
            "filename_format": target_fmt,
        }
        echo_bad = {k: b1["echo"].get(k) for k, v in echo_want.items()
                    if b1 and b1["echo"].get(k) != v}
        diff = b1["echo"].get("different_settings_to_system", "") if b1 else ""
        diff_ok = all(x in diff for x in
                      ("filename_format", "gcode_add_line_number",
                       "gcode_comments"))
        combo_ok = bool(
            b1 and not echo_bad and diff_ok
            and "0.20mm Standard" in (b1["echo"].get(
                "print_settings_id") or "")
            and "PLA" in (b1["echo"].get("filament_type") or "").upper())
        results["组合参数写入并切片导出"] = (
            f"PASS (echo={ {k: b1['echo'].get(k) for k in echo_want} }, "
            f"diff={diff!r}, size={g1.stat().st_size})"
            if sliced1 and ok1 and combo_ok else
            f"FAIL (slice={sliced1}, export={ok1}, echo_bad={echo_bad}, "
            f"diff={diff!r}, echo={b1['echo'] if b1 else None})")
        if not results["组合参数写入并切片导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 4) filename matches filename_format template
        fn_ok = bool(def1 == "Cube.gcode_" and def1 != def0)
        results["默认文件名匹配 filename_format 模板"] = (
            f"PASS (baseline default={def0!r}, combo default={def1!r} "
            f"[{{input_filename}}=Cube.gcode, {{plate_name}}=空, "
            f"末尾 .gcode 被对话框隐藏])"
            if fn_ok else
            f"FAIL (baseline={def0!r}, combo={def1!r}, expect='Cube.gcode_')")

        # 5) verbose comments and object labels
        cm_ok = bool(
            len(b1["inline_motion"]) > len(b0["inline_motion"]) + 1000
            and any("; perimeter" in l for l in b1["inline_motion"])
            and any("; retract" in l for l in b1["inline_motion"]))
        lb_ok = bool(
            b1["echo"].get("gcode_label_objects") == "1"
            and len(b1["defs"]) == 2
            and len(b0["defs"]) == 2
            and all(any(n in d for d in b1["defs"]) for n in
                    ("Cube_id_0_copy_0", "Cube_id_1_copy_0"))
            and "printing object Cube id:0 copy 0" in b1["body"]
            and "printing object Cube id:1 copy 0" in b1["body"]
            and len(b1["starts"]) == len(b0["starts"])
            and len(b1["ends"]) == len(b0["ends"])
            and len(b1["print_objs"]) == len(b0["print_objs"]))
        results["G-code包含注释和对象标签"] = (
            f"PASS (inline_comment {len(b0['inline_motion'])}→"
            f"{len(b1['inline_motion'])}, sample="
            f"{b1['inline_motion'][:2]}, defs={len(b1['defs'])} "
            f"Cube_id_0/1_copy_0, printing_object={len(b1['print_objs'])}, "
            f"EXCLUDE_OBJECT START/END={b1['starts']}/{b1['ends']})"
            if cm_ok and lb_ok else
            f"FAIL (comments ok={cm_ok}, inline={len(b1['inline_motion'])}, "
            f"labels ok={lb_ok}, defs={b1['defs']}, "
            f"print_obj={len(b1['print_objs'])}, "
            f"starts/ends={b1['starts']}/{b1['ends']})")

        # 6) line number setting written but U1/Klipper emits no Nx lines
        ln_set = bool(
            b1["echo"].get("gcode_add_line_number") == "1"
            and "gcode_add_line_number" in diff
            and b1["echo"].get("gcode_flavor") == "klipper")
        ln_absent = len(b1["n_prefix"]) == 0 and len(b1["n_inline"]) == 0
        results["行号设置写入但U1/Klipper不输出Nx行号"] = (
            f"PASS (echo gcode_add_line_number=1, "
            f"diff含gcode_add_line_number, gcode_flavor=klipper, "
            f"Nx行数 prefix={len(b1['n_prefix'])} inline={len(b1['n_inline'])})"
            if ln_set and ln_absent else
            f"FAIL (set={ln_set}, echo={b1['echo'].get('gcode_add_line_number')!r}, "
            f"diff={diff!r}, flavor={b1['echo'].get('gcode_flavor')!r}, "
            f"n_prefix={len(b1['n_prefix'])}, n_inline={len(b1['n_inline'])}, "
            f"samples={(b1['n_prefix'] + b1['n_inline'])[:5]})")

        # 7) non-comment motion commands/paths identical to baseline
        nm0, nm1 = b0["norm_motion"], b1["norm_motion"]
        eq = nm0 == nm1
        first_diff = None
        if not eq:
            for i, (x, y) in enumerate(zip(nm0, nm1)):
                if x != y:
                    first_diff = (i, x, y)
                    break
        results["非注释运动指令和刀路与基准一致"] = (
            f"PASS (normalized G0/G1/G2/G3 commands {len(nm0)}→{len(nm1)}, "
            f"逐条一致；行内注释/行号已剥离)"
            if eq else
            f"FAIL (len {len(nm0)}→{len(nm1)}, first_diff={first_diff}, "
            f"diffs={sum(1 for x, y in zip(nm0, nm1) if x != y)})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
