#!/usr/bin/env python3
# m8x_293_spiral_vase_single_wall_combo.py — 飞书基线 #293（工艺参数组合, P0）
# feishu: baseline#293
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加标准模型 > 圆柱体，作为单墙测试
#       对象，并保存默认组合切片作为对照；设置 spiral_mode=1 / seam_position=nearest
#       后重新切片，并检查多墙/多对象限制。
# 预期:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、单墙模型生成连续上升Z路径，无常规层接缝。
#       3、多墙或多对象模型明确限制，不输出不安全螺旋G-code。
#
# 实测口径（12-21，最新包 orca250_1220_94d7c44）：
#   - 模型 = Add Primitive > Cylinder（27×27×27mm，默认 wall_loops=2 /
#     top_shell_layers=5 / sparse_infill_density=15% / seam_position=aligned）；
#     基准切片：135 层，常规分层（无任何带 Z 的挤出移动），含 Inner wall /
#     Sparse infill，wipe=272、retract=1100；
#   - 默认 2 墙点 Spiral vase：弹 #32770 `Snapmaker Orca info` 明确限制
#     （"Spiral mode only works when wall loops is 1, support is disabled,
#     top shell layers is 0, sparse infill density is 0 and timelapse type is
#     traditional. Change these settings automatically?"，按钮 Yes/No）；
#     点 No 取消启用；再次点击仍弹同对话框；点 Yes 自动纠正并启用；
#   - 组合 echo：spiral_mode=1 / wall_loops=1 / top_shell_layers=0 /
#     sparse_infill_density=0% / enable_support=0 / seam_position=nearest /
#     timelapse_type=0；different_settings 含 spiral_mode;wall_loops;
#     top_shell_layers;sparse_infill_density;seam_position；
#   - 螺旋 G-code：136 层；L3..L134（132 层）全部为 Outer wall 连续螺旋，
#     每一条挤出移动同时带 X/Y/Z/E（14944/14944），Z 在层内与跨层连续
#     非递减（14943/14943 对，z 0.651→27.05），体内 wipe=0、retract=0；
#     全文件 wipe=25、retract=64（集中底部/收尾），无 Inner wall / Sparse
#     infill / Internal Bridge；模型 XY bbox 与基准一致；
#   - 多对象限制：合法螺旋切片后再添加第二个圆柱体，立即报错
#     `Please select "By object" print sequence to print multiple objects in
#     spiral vase mode.`（红色 Error toast），Slice plate 按钮置灰，导出
#     无保存对话框、不产出 G-code。
#
# 录像: artifacts/shots/m8x_293_spiral_vase_single_wall_combo/m8x_293_spiral_vase_single_wall_combo_run.mp4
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

LOG = "[m8x293]"
ECHO_KEYS = ("spiral_mode", "seam_position", "wall_loops", "top_shell_layers",
             "sparse_infill_density", "enable_support", "timelapse_type",
             "layer_height", "print_settings_id", "filament_type",
             "different_settings_to_system")


def parse_gcode(path):
    txt = path.read_text(errors="replace")
    echo = {}
    for k in ECHO_KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    lines = txt.splitlines()
    layer = -1
    cur_type = None
    cur_z = 0.0
    x = y = None
    type_moves = Counter()
    layer_ext = defaultdict(int)
    layer_zext = defaultdict(int)
    layer_wipe = defaultdict(int)
    layer_retract = defaultdict(int)
    ext_with_z = 0
    xyz_ext = 0
    wipe_total = 0
    retract_total = 0
    ext_z_vals = set()
    outer_z = []
    bbox = [1e9, -1e9, 1e9, -1e9]
    for raw in lines:
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            layer += 1
            continue
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            continue
        if s.startswith(";WIPE_START"):
            layer_wipe[layer] += 1
            wipe_total += 1
            continue
        if not s.startswith(("G0 ", "G1 ")):
            continue
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        me = re.search(r"\bE(-?[0-9.]+)", s)
        mz = re.search(r"\bZ(-?[0-9.]+)", s)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if mz:
            cur_z = float(mz.group(1))
        e = float(me.group(1)) if me else None
        if e is not None and e < 0:
            layer_retract[layer] += 1
            retract_total += 1
        elif e is not None and e > 0 and nx is not None and ny is not None:
            type_moves[cur_type] += 1
            layer_ext[layer] += 1
            if cur_type and cur_type != "Custom":
                bbox[0] = min(bbox[0], nx); bbox[1] = max(bbox[1], nx)
                bbox[2] = min(bbox[2], ny); bbox[3] = max(bbox[3], ny)
            if mz:
                ext_with_z += 1
                layer_zext[layer] += 1
                ext_z_vals.add(round(cur_z, 4))
                if mx and my:
                    xyz_ext += 1
                if cur_type == "Outer wall":
                    outer_z.append(round(cur_z, 4))
        x, y = nx, ny
    layers = max(layer + 1, 0)
    body_layers = sorted(l for l in layer_ext if layer_zext[l] > 0)
    nondec = sum(1 for a, b in zip(outer_z, outer_z[1:]) if b >= a - 1e-6)
    return {
        "echo": echo, "layers": layers, "type_moves": dict(type_moves),
        "layer_ext": dict(layer_ext), "layer_zext": dict(layer_zext),
        "layer_wipe": dict(layer_wipe),
        "layer_retract": dict(layer_retract),
        "ext_with_z": ext_with_z, "xyz_ext": xyz_ext,
        "wipe_total": wipe_total, "retract_total": retract_total,
        "ext_z_unique": len(ext_z_vals),
        "outer_z": outer_z, "outer_z_nondec": nondec,
        "body_layers": body_layers, "bbox": bbox,
        "body_ext": sum(layer_ext[l] for l in body_layers),
        "body_zext": sum(layer_zext[l] for l in body_layers),
        "body_wipe": sum(layer_wipe[l] for l in body_layers),
        "body_retract": sum(layer_retract[l] for l in body_layers),
        "body_all_z": bool(body_layers) and all(
            layer_zext[l] == layer_ext[l] for l in body_layers),
        "wipe_body_max": max((layer_wipe[l] for l in body_layers), default=0),
        "retract_body_max": max((layer_retract[l] for l in body_layers), default=0),
    }


def wait_info_dialog(session, timeout_s=7.0):
    from harness import mixing_util
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        for c, t, r, h in mixing_util.toplevel(session.pid):
            if c == "#32770" and h != session.hwnd and "printer" not in (t or "").lower():
                return h, t, r
        time.sleep(0.2)
    return None


def dialog_kids(h):
    from harness import export_util
    return [(t.strip(), r) for t, r, _h in export_util._children_texts(h)
            if t.strip()]


def screen_rect_text(rect):
    import cv2
    import numpy as np
    from harness import winutil, mix_dialog_util as mdu
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    l, t, r, b = [int(v) for v in rect]
    crop = img[max(0, t):b, max(0, l):r]
    ws = mdu.ocr_words_img(crop, scale=3, psm=6)
    return " ".join(w[0] for w in ws), ws


def click_dialog_button(h, label):
    from harness import winutil
    for t, r in dialog_kids(h):
        if t.lower() == label.lower():
            cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
            winutil.user32.SetCursorPos(cx, cy)
            time.sleep(0.25)
            winutil.real_click_screen(cx, cy)
            time.sleep(1.2)
            return True
    return False


def click_spiral_box(session):
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    y, txt = c290.find_row_mid(session, lambda t: "spiral vase" in t,
                               target_y=860)
    print(f"{LOG} spiral row y={y} txt={txt!r}")
    if y is None:
        return False, None
    cbs = pp.row_checkboxes(session, y)
    if not cbs:
        print(f"{LOG} no spiral checkbox rect")
        return False, None
    r, h = cbs[0]
    pp.real_click(r)
    time.sleep(1.2)
    dlg = wait_info_dialog(session)
    print(f"{LOG} spiral click dialog={dlg}")
    return True, dlg


def select_seam_nearest(session):
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp, winutil, mixing_util
    import cv2
    import numpy as np
    from harness import mix_dialog_util as mdu
    print(f"{LOG} quality tab={pp.click_tab(session, 'Quality', 'height', timeout_s=20.0)}")
    time.sleep(1.0)
    pp.neutralize_focus(session)
    y, txt = c290.find_row(session, lambda t: "seam position" in t, max_down=40)
    print(f"{LOG} seam row y={y} txt={txt!r}")
    if y is None:
        return False, None
    rc = c290.row_controls(session, y)
    cands = [c for c in rc if c["cls"] == "wxWindowNR"
             and len(c["text"].strip()) > 0 and c["w"] >= 80]
    if not cands:
        print(f"{LOG} seam controls empty: {rc}")
        return False, None
    ctl = cands[0]
    before = ctl["text"].strip()
    if "nearest" in before.lower():
        return True, before
    c290.click_rect(ctl["rect"])
    time.sleep(0.8)
    pops = [(cl, ti, re_, hw) for cl, ti, re_, hw in
            mixing_util.toplevel(session.pid)
            if cl == "wxWindowNR" and ti == "panel"]
    print(f"{LOG} seam pops={pops}")
    if not pops:
        return False, before
    pr = pops[-1][2]
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    crop = img[pr[1]:pr[3], pr[0]:pr[2]]
    ws = mdu.ocr_words_img(crop, scale=2, psm=6)
    print(f"{LOG} seam popup words={ws}")
    hit = next((w for w in ws if "nearest" in w[0].lower()), None)
    if not hit:
        return False, before
    _t, xw, yw, ww, hh = hit
    c290.click_rect((pr[0] + xw, pr[1] + yw,
                     pr[0] + xw + ww, pr[1] + yw + hh))
    time.sleep(1.0)
    return True, before


def toast_texts(session, out_dir):
    import cv2
    import numpy as np
    from harness import winutil, mix_dialog_util as mdu
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    cv2.imwrite(str(out_dir / "m8x_293_multi_error.png"), img)
    raw_crop = img[700:1020, 1450:1915]
    raw = mdu.ocr_words_img(raw_crop, scale=3, psm=6)
    red_crop = img[680:820, 1500:1915]
    gray = cv2.cvtColor(red_crop, cv2.COLOR_BGR2GRAY)
    inv = cv2.cvtColor(255 - gray, cv2.COLOR_GRAY2BGR)
    red_inv = mdu.ocr_words_img(inv, scale=4, psm=6)
    print(f"{LOG} toast raw={raw}")
    print(f"{LOG} toast red_inv={red_inv}")
    return (" ".join(w[0] for w in raw) + " " +
            " ".join(w[0] for w in red_inv))


def main() -> int:
    import argparse
    import m7_common as m7
    from harness import process_panel as pp, winutil
    from m2_slice_chain import click_slice_start, wait_slicing_done
    import m8x_238_export_gcode_gate as c238
    import m8x_256_seam_combo as c256
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    out_dir = Path(args.datadir).parent
    g0 = out_dir / "m8x_293_g0.gcode"
    g1 = out_dir / "m8x_293_g1.gcode"
    g_block = out_dir / "m8x_293_blocked.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = c256.add_cylinder(session)
        time.sleep(1.5)
        info0 = m7.object_info_text(session)
        results["添加标准模型 圆柱体"] = (
            f"PASS (info={info0[:48]!r})"
            if ok_model and "cylinder" in info0.lower()
            else f"FAIL (ok={ok_model}, info={info0[:60]!r})")
        if not results["添加标准模型 圆柱体"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 1) baseline default slice
        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=180)
        ok0, _ = export_and_check(session, g0, timeout_s=120)
        a0 = parse_gcode(g0) if ok0 and g0.exists() else None
        if a0:
            print(f"{LOG} baseline echo={a0['echo']}")
            print(f"{LOG} baseline layers={a0['layers']} "
                  f"z_ext={a0['ext_with_z']} types={a0['type_moves']} "
                  f"wipe={a0['wipe_total']} retract={a0['retract_total']} "
                  f"bbox={a0['bbox']}")
        base_ok = bool(
            a0
            and a0["echo"].get("spiral_mode") == "0"
            and a0["echo"].get("seam_position") == "aligned"
            and a0["echo"].get("wall_loops") == "2"
            and a0["echo"].get("top_shell_layers") == "5"
            and a0["echo"].get("sparse_infill_density") == "15%"
            and "0.20mm Standard" in (a0["echo"].get("print_settings_id") or "")
            and a0["layers"] >= 130
            and a0["ext_with_z"] == 0
            and a0["type_moves"].get("Inner wall", 0) > 0
            and a0["type_moves"].get("Sparse infill", 0) > 0
            and a0["wipe_total"] > 100)
        results["默认基准切片+导出（常规分层）"] = (
            f"PASS (spiral_mode=0/wall_loops=2/top_shell=5/density=15%, "
            f"layers={a0['layers']}, z_ext={a0['ext_with_z']}, "
            f"inner={a0['type_moves'].get('Inner wall',0)}, "
            f"wipe={a0['wipe_total']})"
            if sliced0 and ok0 and base_ok else
            f"FAIL (slice={sliced0}, export={ok0}, "
            f"echo={a0['echo'] if a0 else None}, "
            f"layers={a0['layers'] if a0 else None}, "
            f"z_ext={a0['ext_with_z'] if a0 else None})")
        if not results["默认基准切片+导出（常规分层）"].startswith("PASS"):
            return m7.m7_verdict(results)

        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} scope global={c286.click_scope(session, 'Global')}")
        time.sleep(1.0)
        adv_ok = c290.enable_advanced(session)
        tab_ok = pp.click_tab(session, "Others", "skirt", timeout_s=20.0)
        time.sleep(1.0)
        print(f"{LOG} adv={adv_ok} others={tab_ok}")

        # 2) multi-wall default: click Spiral -> explicit info dialog; No cancels
        click_ok1, dlg1 = click_spiral_box(session)
        dlg1_ok = False
        dlg_text = ""
        if isinstance(dlg1, tuple):
            h1, t1, r1 = dlg1
            kids1 = dialog_kids(h1)
            dlg_text, ws = screen_rect_text(r1)
            labels1 = [t.lower() for t, _r in kids1]
            print(f"{LOG} dialog1 title={t1!r} kids={kids1} text={dlg_text!r}")
            dlg1_ok = (t1 == "Snapmaker Orca info"
                       and "yes" in labels1 and "no" in labels1
                       and "spiral" in dlg_text.lower()
                       and ("wall loop" in dlg_text.lower()))
            no_ok = click_dialog_button(h1, "No")
            time.sleep(1.0)
            still = wait_info_dialog(session, timeout_s=1.0)
            print(f"{LOG} clicked No={no_ok} dialog_still={still}")
            # second click must prompt again (spiral stayed disabled)
            click_ok2, dlg2 = click_spiral_box(session)
        else:
            click_ok2, dlg2 = False, None
        results["多墙模型限制提示（Spiral vase 仅支持单墙，No 取消）"] = (
            f"PASS (dialog='Snapmaker Orca info', Yes/No buttons, "
            f"text={dlg_text[:90]!r}, No closed dialog, re-click prompted again)"
            if dlg1_ok and isinstance(dlg2, tuple)
            else f"FAIL (click={click_ok1}, dlg={dlg1}, "
                 f"text={dlg_text[:120]!r}, second={dlg2})")

        # 3) click Yes -> auto-correct settings + enable spiral
        yes_ok = False
        if isinstance(dlg2, tuple):
            h2, t2, r2 = dlg2
            text2, _ws2 = screen_rect_text(r2)
            print(f"{LOG} dialog2 title={t2!r} text={text2!r} kids={dialog_kids(h2)}")
            yes_ok = click_dialog_button(h2, "Yes")
            time.sleep(1.5)
            print(f"{LOG} clicked Yes={yes_ok} dialog_after={wait_info_dialog(session, timeout_s=1.0)}")

        # 4) seam_position nearest
        seam_ok, seam_before = False, None
        if yes_ok:
            seam_ok, seam_before = select_seam_nearest(session)
        print(f"{LOG} seam UI seam_ok={seam_ok} before={seam_before!r}")

        # 5) combo slice/export
        pp.neutralize_focus(session)
        state = m7.wait_slice_button_ready(session, timeout_s=30)
        print(f"{LOG} combo slice state={state!r}")
        sliced1 = c290.slice_export(session, g1, "combo")
        ok1 = g1.exists() and g1.stat().st_size > 0
        a1 = parse_gcode(g1) if ok1 else None
        if a1:
            print(f"{LOG} combo echo={a1['echo']}")
            print(f"{LOG} combo layers={a1['layers']} z_ext={a1['ext_with_z']} "
                  f"xyz={a1['xyz_ext']} unique_z={a1['ext_z_unique']} "
                  f"body={a1['body_layers'][:2]}..{a1['body_layers'][-2:] if a1['body_layers'] else []} "
                  f"body_ext={a1['body_ext']} body_wipe={a1['body_wipe']} "
                  f"body_retract={a1['body_retract']} "
                  f"outer_nondec={a1['outer_z_nondec']}/{max(0,len(a1['outer_z'])-1)} "
                  f"types={a1['type_moves']} wipe={a1['wipe_total']} "
                  f"retract={a1['retract_total']} bbox={a1['bbox']}")
        echo_want = {
            "spiral_mode": "1", "wall_loops": "1",
            "top_shell_layers": "0", "sparse_infill_density": "0%",
            "enable_support": "0", "seam_position": "nearest",
        }
        echo_bad = {k: a1["echo"].get(k) for k, v in echo_want.items()
                    if a1 and a1["echo"].get(k) != v}
        diff = a1["echo"].get("different_settings_to_system", "") if a1 else ""
        diff_ok = all(x in diff for x in
                      ("spiral_mode", "wall_loops", "top_shell_layers",
                       "sparse_infill_density", "seam_position"))
        combo_ok = bool(a1 and not echo_bad and diff_ok
                        and "0.20mm Standard" in (a1["echo"].get(
                            "print_settings_id") or "")
                        and "PLA" in (a1["echo"].get("filament_type") or "").upper())
        results["组合参数写入（spiral_mode=1/seam_position=nearest/自动单墙）"] = (
            f"PASS (echo={ {k: a1['echo'].get(k) for k in echo_want} }, "
            f"diff={diff!r})"
            if combo_ok else
            f"FAIL (adv={adv_ok}, others={tab_ok}, yes={yes_ok}, "
            f"seam_ui={seam_ok}/{seam_before}, echo_bad={echo_bad}, "
            f"diff={diff!r}, echo={a1['echo'] if a1 else None})")
        results["组合后切片+导出"] = (
            f"PASS (size={g1.stat().st_size if g1.exists() else 0}, "
            f"layers={a1['layers'] if a1 else 0})"
            if sliced1 and ok1 and a1 else "FAIL")
        if (not results["组合参数写入（spiral_mode=1/seam_position=nearest/自动单墙）"]
                .startswith("PASS")
                or not results["组合后切片+导出"].startswith("PASS")):
            return m7.m7_verdict(results)

        # 6) spiral geometry: continuous rising Z, no regular seams, single wall
        body = a1["body_layers"]
        outer_z = a1["outer_z"]
        z_rise = (outer_z[-1] - outer_z[0]) if outer_z else 0.0
        nondec_pcs = a1["outer_z_nondec"]
        pairs = max(0, len(outer_z) - 1)
        spiral_ok = bool(
            a1["layers"] >= 130
            and len(body) >= 120
            and a1["body_all_z"]
            and a1["ext_with_z"] >= 10000
            and a1["xyz_ext"] == a1["ext_with_z"]
            and a1["ext_z_unique"] > 10000
            and a1["body_wipe"] == 0 and a1["body_retract"] == 0
            and a1["body_ext"] == a1["body_zext"]
            and pairs > 10000 and nondec_pcs == pairs
            and z_rise >= 25.0
            and a1["wipe_total"] < a0["wipe_total"] * 0.3
            and a1["retract_total"] < a0["retract_total"] * 0.3
            and a1["type_moves"].get("Inner wall", 0) == 0
            and a1["type_moves"].get("Sparse infill", 0) == 0
            and a1["type_moves"].get("Internal Bridge", 0) == 0)
        results["连续上升Z路径（无常规层接缝）"] = (
            f"PASS (layers={a1['layers']}, body={len(body)} layers "
            f"{body[0]}..{body[-1]}, xyz_ext={a1['xyz_ext']}/"
            f"{a1['ext_with_z']}, unique_z={a1['ext_z_unique']}, "
            f"monotonic={nondec_pcs}/{pairs}, z {outer_z[0] if outer_z else None}"
            f"→{outer_z[-1] if outer_z else None}, body_wipe/ret=0, "
            f"wipe {a0['wipe_total']}->{a1['wipe_total']}, "
            f"retract {a0['retract_total']}->{a1['retract_total']})"
            if spiral_ok else
            f"FAIL (layers={a1['layers']}, body={len(body)}, "
            f"all_z={a1['body_all_z']}, ext_with_z={a1['ext_with_z']}, "
            f"xyz={a1['xyz_ext']}, unique_z={a1['ext_z_unique']}, "
            f"mono={nondec_pcs}/{pairs}, rise={z_rise:.2f}, "
            f"body_wipe={a1['body_wipe']}, body_ret={a1['body_retract']}, "
            f"wipe={a1['wipe_total']}, retract={a1['retract_total']}, "
            f"types={a1['type_moves']})")
        bbox_delta = max(abs(x - y) for x, y in zip(a0["bbox"], a1["bbox"]))
        single_ok = (a1["type_moves"].get("Inner wall", 0) == 0
                     and a1["type_moves"].get("Sparse infill", 0) == 0
                     and bbox_delta <= 0.15)
        results["单墙与模型外形不变"] = (
            f"PASS (Inner wall=0, Sparse infill=0, "
            f"bbox_delta={bbox_delta:.3f}mm, outer_moves="
            f"{a1['type_moves'].get('Outer wall',0)})"
            if single_ok else
            f"FAIL (types={a1['type_moves']}, bbox0={a0['bbox']}, "
            f"bbox1={a1['bbox']}, delta={bbox_delta:.3f})")

        if not results["连续上升Z路径（无常规层接缝）"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 7) multi-object restriction: add second cylinder -> error toast + blocked
        print(f"{LOG} prepare2={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        ok_c2 = c256.add_cylinder(session)
        time.sleep(2.0)
        print(f"{LOG} add second cylinder={ok_c2}")
        texts = toast_texts(session, out_dir)
        low = texts.lower()
        toast_ok = bool("spiral" in low and "vase" in low
                        and ("by object" in low or "multiple objects" in low
                             or "print sequence" in low))
        from harness import anchors
        from m1_minimal_loop import capture_bgr
        from m2_slice_chain import RESOURCE
        img = capture_bgr(session)
        i_s, _, _, _, _ = anchors.match(img, str(RESOURCE / "slice_plate_button.png"))
        d_s, _, _, _, _ = anchors.match(img, str(RESOURCE / "slice_button_done.png"))
        slice_started = click_slice_start(session, attempts=1)
        if g_block.exists():
            g_block.unlink()
        exp_ok, _b = export_and_check(session, g_block, timeout_s=10)
        blocked_ok = (not slice_started) and (not exp_ok) and not g_block.exists()
        results["多对象模型明确限制并阻止输出G-code"] = (
            f"PASS (toast_ok={toast_ok}, slice_btn idle={i_s:.3f}/"
            f"done={d_s:.3f}, slice_started={slice_started}, "
            f"export_ok={exp_ok}, gcode_exists={g_block.exists()})"
            if toast_ok and blocked_ok else
            f"FAIL (add2={ok_c2}, toast_ok={toast_ok}, toast={low[:300]!r}, "
            f"slice_btn={i_s:.3f}/{d_s:.3f}, started={slice_started}, "
            f"export={exp_ok}, gcode={g_block.exists()})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
