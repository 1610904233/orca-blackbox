#!/usr/bin/env python3
# m8x_254_layer_height_combo.py — 飞书基线 #254（工艺参数组合, P1）
# feishu: baseline#254
# 行文: U1 0.4 + PLA + 0.20 标准预设；加标准模型>球；默认组合切片作对照；
#       设 initial_layer_print_height=0.25 / layer_height=0.20 后重新切片；
#       对照基准检查配置、预览、G-code。
# 预期: 组合参数写入正确、切片成功；首层 Z=0.25，第 2 层起按 0.20 递增；
#       层数、总高度和后续层 Z 步进与默认基准一致。
#
# 通道（m5e 模板）：Add Primitive 子菜单 → Sphere；ensure_advanced +
# click_tab(Quality)；float_edits_in_view 前两个浮点框 = Layer height /
# First layer height（标签是绘制的，按位置消歧）；slice_and_wait +
# export_and_check；gcode `;Z:` 层标记 + 头部 total layer number/max_z_height。
#
# 录像: artifacts/shots/m8x_254_layer_height_combo/m8x_254_layer_height_combo_run.mp4
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x254]"


def gcode_layers(txt):
    """(z_list, total_layers, max_z_height, echo dict)."""
    zs = [float(z) for z in re.findall(r"^;Z:([0-9.]+)", txt, re.M)]
    total = re.search(r"; total layer number: (\d+)", txt)
    maxz = re.search(r"; max_z_height: ([0-9.]+)", txt)
    echo = {}
    for key in ("layer_height", "initial_layer_print_height"):
        m = re.search(rf"; {key} = ([0-9.]+)", txt)
        if m:
            echo[key] = float(m.group(1))
    return zs, int(total.group(1)) if total else None, \
        float(maxz.group(1)) if maxz else None, echo


def back_to_global(session):
    """The Objects sub-tab has no Quality strip; click the 'Global' pill.
    Both pills are self-drawn (no child text) -> locate by OCR."""
    import m8x_152 as c152
    import m7_common as m7
    from harness import export_util, winutil
    rows = export_util._children_texts(session.hwnd)
    proc = next(((t, r) for t, r, h in rows if t.strip() == "Process"), None)
    if not proc:
        print(f"{LOG} Process label missing")
        return False
    y0, y1 = proc[1][1] - 8, proc[1][3] + 8
    band = c152._ocr_band(session, y0, y1, scale=3)
    w = next((w for w in band if w[0].lower() == "global"), None)
    if not w:
        print(f"{LOG} Global not in tab OCR {[(x[0], x[1]) for x in band]}")
        return False
    x, y = w[1] + w[3] // 2, w[2] + w[4] // 2
    winutil.real_click_screen(x, y)
    time.sleep(1.5)
    print(f"{LOG} back to Process->Global @({x},{y})")
    return True


def add_sphere(session):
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
    rows = [l for _i, l in m7.list_menu(shmenu)]
    print(f"{LOG} Add Primitive submenu rows={rows}")
    ok = m7.click_menu_row(session, shwnd, shmenu, "Sphere") is not None
    m7.dismiss_menus(session)
    time.sleep(1.5)
    return ok


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_241_auto_orient as c241
    from harness import process_panel as pp
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    g0 = Path(args.datadir).parent / "m8x_254_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_254_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = add_sphere(session)
        info0 = m7.object_info_text(session)
        print(f"{LOG} sphere info={info0[:90]!r}")
        results["添加标准模型 球"] = (
            f"PASS (info={info0[:40]!r})"
            if ok_model and "sphere" in info0.lower()
            else f"FAIL (ok={ok_model}, info={info0[:60]!r})")
        if not (ok_model and "sphere" in info0.lower()):
            return m7.m7_verdict(results)

        # baseline slice with the default preset
        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=120)
        ok0, bytes0 = export_and_check(session, g0)
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        zs0, total0, maxz0, echo0 = gcode_layers(txt0)
        print(f"{LOG} baseline: sliced={sliced0} exported={ok0} "
              f"z={zs0[:4]} total={total0} maxz={maxz0} echo={echo0}")
        results["基准切片+导出"] = (
            f"PASS (layers={total0}, maxz={maxz0})"
            if sliced0 and ok0 and total0 else "FAIL")
        if not (sliced0 and ok0 and total0):
            return m7.m7_verdict(results)

        # slicing switched the app to Preview; param edits live on Prepare
        import m8x_238_export_gcode_gate as c238
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)

        # object_rows left the panel on Process->Objects; the Quality page
        # lives under Process->Global
        back_to_global(session)
        pp.ensure_advanced(session, want=True)
        tab = pp.click_tab(session, "Quality", "height")
        eds = pp.float_edits_in_view(session) if tab else []
        print(f"{LOG} quality floats={[(e[2], e[0]) for e in eds[:3]]}")
        ok_lh = ok_fl = False
        if len(eds) >= 2:
            new_lh = pp.real_edit_set(session, eds[0][0], eds[0][1], "0.2")
            pp.neutralize_focus(session)
            time.sleep(2.0)
            ok_lh = bool(new_lh and new_lh.startswith("0.2"))
            new_fl = pp.real_edit_set(session, eds[1][0], eds[1][1], "0.25")
            pp.neutralize_focus(session)
            time.sleep(2.0)
            ok_fl = bool(new_fl and new_fl.startswith("0.25"))
            print(f"{LOG} layer height -> {new_lh!r} first layer -> {new_fl!r}")
        results["组合参数写入（layer=0.2 / first=0.25）"] = (
            "PASS" if ok_lh and ok_fl
            else f"FAIL (layer={ok_lh}, first={ok_fl}, floats={len(eds)})")
        if not (ok_lh and ok_fl):
            return m7.m7_verdict(results)
        time.sleep(5.0)   # config-change rebuild settle (m5e precedent)

        # the combo values equal the preset defaults -> the slice result is
        # still valid and the button sits in its DONE rendering; the idle
        # template click would be rejected. Click the DONE template instead
        # (m7.click_slice_again re-slices).
        from m2_slice_chain import wait_slicing_done
        state = m7.wait_slice_button_ready(session, timeout_s=90)
        print(f"{LOG} slice button state={state!r}")
        if state == "done":
            started = m7.click_slice_again(session)
            time.sleep(3.0)
            sliced1 = bool(started) and wait_slicing_done(
                session, timeout_s=120)[0]
        else:
            sliced1 = slice_and_wait(session, model_arrived=True,
                                     timeout_s=120)
        ok1, bytes1 = export_and_check(session, g1)
        txt1 = g1.read_text(errors="replace") if ok1 else ""
        zs1, total1, maxz1, echo1 = gcode_layers(txt1)
        print(f"{LOG} combo: sliced={sliced1} exported={ok1} "
              f"z={zs1[:4]} total={total1} maxz={maxz1} echo={echo1}")
        results["组合后切片+导出"] = (
            f"PASS (layers={total1}, maxz={maxz1})"
            if sliced1 and ok1 and total1 else "FAIL")
        if not (sliced1 and ok1 and total1):
            return m7.m7_verdict(results)

        first_ok = bool(zs1) and abs(zs1[0] - 0.25) <= 0.005
        results["首层 Z=0.25"] = (
            f"PASS (z0={zs1[0] if zs1 else None})" if first_ok
            else f"FAIL (z0={zs1[0] if zs1 else None})")
        deltas = [round(zs1[i + 1] - zs1[i], 3)
                  for i in range(min(len(zs1) - 1, 20))]
        steps_ok = bool(deltas) and all(abs(d - 0.2) <= 0.001 for d in deltas)
        results["第2层起步进 0.2"] = (
            f"PASS (deltas={deltas[:5]})" if steps_ok
            else f"FAIL (deltas={deltas[:8]})")
        same = (total1 == total0 and maxz1 is not None and maxz0 is not None
                and abs(maxz1 - maxz0) <= 0.01)
        results["层数/总高度与基准一致"] = (
            f"PASS ({total0}/{maxz0} -> {total1}/{maxz1})" if same
            else f"FAIL ({total0}/{maxz0} -> {total1}/{maxz1})")
        results["G-code 回读参数"] = (
            f"PASS (echo={echo1})" if echo1.get("layer_height") == 0.2
            and echo1.get("initial_layer_print_height") == 0.25
            else f"FAIL (echo={echo1})")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
