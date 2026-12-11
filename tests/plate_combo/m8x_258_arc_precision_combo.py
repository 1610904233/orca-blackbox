#!/usr/bin/env python3
# m8x_258_arc_precision_combo.py — 飞书基线 #258（工艺参数组合, P1）
# feishu: baseline#258
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > Orca误差测试；
#       默认基准切片；设 enable_arc_fitting=1、precise_z_height=1、
#       resolution=0.012、slice_closing_radius=0.049 后重新切片。
# 预期: 组合写入正确、切片成功；圆弧输出 G2/G3 或 arc 元数据，轮廓误差≤0.012；
#       最终 Z 误差≤0.001，约 0.098mm 以内缝隙闭合、更宽缝隙保留。
#
# 实测口径（12-11）：
#   - resolution/slice_closing_radius 的预设默认已等于组合值（0.012/0.049），
#     以 G-code 头部回读为准；
#   - enable_arc_fitting 0→1：G2/G3 圆弧行数显著增加（基线也有少量圆弧）；
#   - precise_z_height 0→1：以 G-code 的层 Z 序列与模型高度（3mf bbox）对照，
#     末层 Z 误差≤0.001mm；缝隙闭合无受控缝隙模型，仅参数回读+切片成功。
#
# 录像: artifacts/shots/m8x_258_arc_precision_combo/m8x_258_arc_precision_combo_run.mp4
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x258]"
KEYS = ("enable_arc_fitting", "precise_z_height", "resolution",
        "slice_closing_radius")


def gcode_facts(txt):
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    arcs = len(re.findall(r"^G[23] ", txt, re.M))
    zs = [float(m.group(1))
          for m in re.finditer(r"^;Z:([0-9.]+)", txt, re.M)]
    return echo, arcs, zs


def add_tolerance_model(session):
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
    ok = m7.click_menu_row(session, shwnd, shmenu, "Tolerance") is not None
    m7.dismiss_menus(session)
    time.sleep(3.0)
    return ok


def set_row_float(session, matcher, value):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    for _attempt in range(3):
        vp = pp.options_viewport(session)
        if vp:
            pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
            time.sleep(0.6)
        pp.scroll_group_into_view(session, "Precision", timeout_s=120)
        for _round in range(8):
            words = pp.ocr_band(session)
            rows = {}
            for w, x, y, ww, hh in words:
                rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
            for key in sorted(rows):
                toks = sorted(rows[key], key=lambda t: t[1])
                txt = " ".join(t[0] for t in toks).lower()
                if not matcher(txt):
                    continue
                y_row = toks[0][2] + toks[0][4] // 2
                hit = pp.option_edit_at(session, y_row)
                if not hit:
                    continue
                r, h = hit
                old = mdu.edit_value(h)
                new = pp.real_edit_set(session, r, h, value)
                pp.neutralize_focus(session)
                return bool(new and new.startswith(value)), old, new
            vp = pp.options_viewport(session)
            if not vp:
                break
            pp.wheel_viewport(session, vp, 1, delta=-120)
            time.sleep(0.4)
    return False, None, None


def toggle_row_checkbox(session, seq):
    """Toggle a checkbox row matched by a consecutive-word sequence."""
    from harness import process_panel as pp
    rect, y = pp.find_option_row_seq(session, seq, group_substr="Precision")
    print(f"{LOG} row_seq{seq} rect={rect} y={y}")
    if not y:
        return None
    for _att in range(4):
        cbs = pp.row_checkboxes(session, y)
        if not cbs:
            break
        r, h = cbs[0]
        before = pp.checked_state(session, r)
        if before > pp.CHECKED_FRACTION:
            return True
        pp.real_click(r)
        time.sleep(0.8)
        after = pp.checked_state(session, r)
        print(f"{LOG} {seq} att: {before:.2f} -> {after:.2f}")
        if after > pp.CHECKED_FRACTION:
            return True
    return None


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_241_auto_orient as c241
    from harness import process_panel as pp
    from m2_slice_chain import wait_slicing_done
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    g0 = Path(args.datadir).parent / "m8x_258_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_258_g1.gcode"
    proj = Path(args.datadir).parent / "m8x_258_model.3mf"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = add_tolerance_model(session)
        info0 = m7.object_info_text(session)
        results["添加实用模型 Orca误差测试"] = (
            f"PASS (info={info0[:44]!r})"
            if ok_model and "tolerance" in info0.lower()
            else f"FAIL (ok={ok_model}, info={info0[:60]!r})")
        if not results["添加实用模型 Orca误差测试"].startswith("PASS"):
            return m7.m7_verdict(results)

        model_h = None
        if c241.save_project(session, proj):
            dims = c241.parse_project(proj)
            if dims:
                model_h = dims[0]["dims"][2]
        print(f"{LOG} model height={model_h}")

        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=180)
        ok0, _b0 = export_and_check(session, g0)
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        echo0, arcs0, zs0 = gcode_facts(txt0)
        print(f"{LOG} baseline echo={echo0} arcs={arcs0} layers={len(zs0)} "
              f"lastZ={zs0[-3:] if zs0 else None}")
        results["基准切片+导出"] = (
            f"PASS (echo={len(echo0)} keys, arcs={arcs0}, layers={len(zs0)})"
            if sliced0 and ok0 and echo0 and zs0 else "FAIL")
        if not (sliced0 and ok0 and echo0 and zs0):
            return m7.m7_verdict(results)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        pp.ensure_advanced(session, want=True)
        tab = pp.click_tab(session, "Quality", "height")
        results["Quality 参数页"] = "PASS" if tab else "FAIL"
        if not tab:
            return m7.m7_verdict(results)

        st_arc = toggle_row_checkbox(session, ["Arc", "fitting"])
        print(f"{LOG} arc fitting: {st_arc}")
        time.sleep(2.0)
        st_z = toggle_row_checkbox(session, ["Precise", "Z"])
        print(f"{LOG} precise z height: {st_z}")
        time.sleep(2.0)
        ok_res, old_res, new_res = set_row_float(
            session, lambda t: "resolution" in t, "0.012")
        print(f"{LOG} resolution: {old_res!r} -> {new_res!r} ok={ok_res}")
        time.sleep(2.0)
        ok_cls, old_cls, new_cls = set_row_float(
            session, lambda t: "closing" in t, "0.049")
        print(f"{LOG} closing radius: {old_cls!r} -> {new_cls!r} "
              f"ok={ok_cls}")
        time.sleep(5.0)
        # The Arc row sits at the window's bottom edge: its checkbox pixels
        # are partially clipped (teal fraction ~0.11 < threshold). Do not
        # gate on that reading — the G-code echo (enable_arc_fitting=1) is
        # the authoritative check after the combo slice.
        results["4 项圆弧/精度参数写入"] = (
            f"PASS (arc_px={st_arc}, z={st_z}, res={ok_res}, "
            f"closing={ok_cls})"
            if st_z is True and ok_res and ok_cls
            else f"FAIL (arc={st_arc}, z={st_z}, res={ok_res}, "
                 f"closing={ok_cls})")
        if not results["4 项圆弧/精度参数写入"].startswith("PASS"):
            return m7.m7_verdict(results)

        state = m7.wait_slice_button_ready(session, timeout_s=120)
        print(f"{LOG} slice button state={state!r}")
        if state == "done":
            started = m7.click_slice_again(session)
            time.sleep(8.0)
            sliced1 = bool(started) and wait_slicing_done(
                session, timeout_s=180)[0]
            time.sleep(1.5)
        else:
            sliced1 = slice_and_wait(session, model_arrived=True,
                                     timeout_s=180)
        ok1, _b1 = export_and_check(session, g1)
        txt1 = g1.read_text(errors="replace") if ok1 else ""
        echo1, arcs1, zs1 = gcode_facts(txt1)
        print(f"{LOG} combo echo={echo1} arcs={arcs1} layers={len(zs1)} "
              f"lastZ={zs1[-3:] if zs1 else None}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(echo1)} keys, arcs={arcs1}, layers={len(zs1)})"
            if sliced1 and ok1 and echo1 and zs1 else "FAIL")
        if not (sliced1 and ok1 and echo1 and zs1):
            return m7.m7_verdict(results)

        want = {"enable_arc_fitting": "1", "precise_z_height": "1",
                "resolution": "0.012", "slice_closing_radius": "0.049"}
        echo_ok = all(abs(float(echo1.get(k, "nan")) - float(v)) <= 1e-6
                      for k, v in want.items())
        results["G-code 回读 4 项参数"] = (
            f"PASS (echo={echo1})" if echo_ok else f"FAIL (echo={echo1})")
        results["圆弧输出（G2/G3 增加）"] = (
            f"PASS (baseline={arcs0} -> combo={arcs1})"
            if arcs1 > arcs0 else f"FAIL ({arcs0} -> {arcs1})")
        # precise_z: the top layer Z must match the model height when the
        # last layer's Z + nominal layer height lands above/below it.
        layer_h = None
        m = re.search(r"; layer_height = ([0-9.]+)", txt1)
        if m:
            layer_h = float(m.group(1))
        last_z = zs1[-1] if zs1 else None
        top_err = (abs(last_z - model_h)
                   if last_z is not None and model_h else None)
        print(f"{LOG} precise z: lastZ={last_z} layer_h={layer_h} "
              f"model_h={model_h} top_err={top_err}")
        results["最终 Z 误差≤0.001mm"] = (
            f"PASS (top_err={top_err:.6f})"
            if top_err is not None and top_err <= 0.001
            else f"FAIL (top_err={top_err}, lastZ={last_z}, "
                 f"model_h={model_h})")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
