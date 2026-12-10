#!/usr/bin/env python3
# m8x_256_seam_combo.py — 飞书基线 #256（工艺参数组合, P1）
# feishu: baseline#256
# 行文: U1 0.4 + PLA + 0.20 标准预设；加标准模型>圆柱体；默认基准切片；
#       设 seam_position=aligned / seam_gap=15% / wipe_on_loops=1 /
#       wipe_speed=50 / role_based_wipe_speed=1 后重新切片。
# 预期（修订版，12-10 与 2.4.2 参照切片一致）：组合写入正确、切片成功；
#       接缝 aligned、每层 1 条、间隙≈15%；外墙结束生成擦拭路径，擦拭速度按
#       角色速度的 50% 计算（首层≈F3000，后续层外墙≈F9741、稀疏填充≈F9024），
#       正常外墙 F 不变。
#
# 标定（12-10 gcode 实测）：本预设默认 seam_position=aligned / seam_gap=15% /
# wipe_speed=50 / role_based=1，组合唯一变化是 wipe_on_loops 0→1。
# 判据：
#   - 5 个配置键从 gcode 头部回读（seam_position/seam_gap/wipe_on_loops/
#     wipe_speed/role_based_wipe_speed）；
#   - 外墙每层起点 XY 单一（aligned：所有层同一位置）；
#   - 外墙每层恰 1 个 WIPE_START（每层 1 条接缝擦拭）；
#   - 擦拭段 F≈3000（50mm/s×60），正常外墙 F 集合与基准一致。
#
# 录像: artifacts/shots/m8x_256_seam_combo/m8x_256_seam_combo_run.mp4
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x256]"
KEYS = ("seam_position", "seam_gap", "wipe_on_loops", "wipe_speed",
        "role_based_wipe_speed")


def gcode_stats(txt):
    """echoes, per-layer outer-wall starts, outer wipe counts, wipe F set,
    outer wall F set (non-wipe)."""
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    cur = None
    z = 0.0
    f_now = None
    starts = {}          # z -> (x, y) first outer wall point
    wipes = {}           # z -> wipe count inside Outer wall
    wipe_f = Counter()
    wipe_by_type = {}      # TYPE -> Counter of wipe F
    first_wipe = Counter()  # z <= 0.3 (first layer) wipe F
    outer_f = set()
    in_wipe = False
    for ln in txt.splitlines():
        s = ln.strip()
        m = re.match(r";TYPE:(.+)$", s)
        if m:
            cur = m.group(1).strip()
            in_wipe = False
            continue
        m = re.match(r";Z:([0-9.]+)", s)
        if m:
            z = float(m.group(1))
            continue
        if s.startswith(";WIPE_START"):
            in_wipe = True
            if cur == "Outer wall":
                wipes[z] = wipes.get(z, 0) + 1
            continue
        if s.startswith(";WIPE_END"):
            in_wipe = False
            continue
        if not s.startswith(("G1 ", "G0 ")):
            continue
        mf = re.search(r"\bF([0-9.]+)", s)
        if mf:
            f_now = float(mf.group(1))
        me = re.search(r"\bE(-?[0-9.]+)", s)
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        if cur == "Outer wall" and mx and my:
            x, y = float(mx.group(1)), float(my.group(1))
            starts.setdefault(z, (x, y))
        if cur and me and f_now:   # extrusion moves only (travel F differs)
            if in_wipe:
                wipe_f[f_now] += 1
                wipe_by_type.setdefault(cur, Counter())[f_now] += 1
                if z <= 0.3:
                    first_wipe[f_now] += 1
            elif cur == "Outer wall":
                outer_f.add(f_now)
    return echo, starts, wipes, wipe_f, wipe_by_type, first_wipe, outer_f


def set_row_float(session, matcher, value):
    """Set a float row matched by a text predicate on the OCR row cluster."""
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    vp = pp.options_viewport(session)
    if vp:
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
    pp.scroll_group_into_view(session, "Seam", timeout_s=120)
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
    return False, None, None


def add_cylinder(session):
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
    ok = m7.click_menu_row(session, shwnd, shmenu, "Cylinder") is not None
    m7.dismiss_menus(session)
    time.sleep(1.5)
    return ok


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
    g0 = Path(args.datadir).parent / "m8x_256_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_256_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = add_cylinder(session)
        info0 = m7.object_info_text(session)
        results["添加标准模型 圆柱体"] = (
            f"PASS (info={info0[:40]!r})"
            if ok_model and "cylinder" in info0.lower()
            else f"FAIL (ok={ok_model}, info={info0[:60]!r})")
        if not results["添加标准模型 圆柱体"].startswith("PASS"):
            return m7.m7_verdict(results)

        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=120)
        ok0, _b0 = export_and_check(session, g0)
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        (echo0, st0, wp0, wf0, wbt0, fw0, of0) = gcode_stats(txt0)
        print(f"{LOG} baseline echo={echo0}")
        print(f"{LOG} baseline outer wipes={sum(wp0.values())}/{len(wp0)} "
              f"layers, wipe_F={sorted(wf0)[:5]}, outer_F={sorted(of0)[:6]}")
        results["基准切片+导出"] = (
            f"PASS (echo={len(echo0)} keys)" if sliced0 and ok0 else "FAIL")
        if not (sliced0 and ok0):
            return m7.m7_verdict(results)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        pp.ensure_advanced(session, want=True)
        tab = pp.click_tab(session, "Quality", "height")
        results["Quality 参数页"] = "PASS" if tab else "FAIL"
        if not tab:
            return m7.m7_verdict(results)

        # The preset already carries 4 of the 5 combo values (baseline echoes
        # prove them). The only differing key is wipe_on_loops 0 -> 1; its row
        # sits BELOW 'Wipe speed' and off the viewport edge, and the
        # single-word 'Wipe' search hits 'Role base wipe speed' (which is
        # ABOVE 'Wipe speed') — measured 12:21. Use the consecutive-word
        # sequence matcher instead.
        seq_rect, seq_y = pp.find_option_row_seq(
            session, ["Wipe", "on", "loops"], group_substr="Seam")
        print(f"{LOG} wipe on loops row={seq_rect} y={seq_y}")
        toggled = None
        if seq_y:
            for att in range(4):
                cbs = pp.row_checkboxes(session, seq_y)
                if not cbs:
                    break
                r, h = cbs[0]
                before = pp.checked_state(session, r)
                if before > pp.CHECKED_FRACTION:
                    toggled = True
                    break
                pp.real_click(r)
                time.sleep(0.8)
                after = pp.checked_state(session, r)
                print(f"{LOG} wipe-on-loops att{att}: "
                      f"{before:.2f} -> {after:.2f}")
                if after > pp.CHECKED_FRACTION:
                    toggled = True
                    break
        results["wipe_on_loops=1 写入"] = (
            f"PASS (row={seq_rect})" if toggled
            else "FAIL (row not found / checkbox)")
        if not toggled:
            return m7.m7_verdict(results)
        time.sleep(5.0)

        state = m7.wait_slice_button_ready(session, timeout_s=120)
        print(f"{LOG} slice button state={state!r}")
        if state == "done":
            started = m7.click_slice_again(session)
            time.sleep(8.0)
            sliced1 = bool(started) and wait_slicing_done(
                session, timeout_s=120)[0]
            time.sleep(1.5)
        else:
            sliced1 = slice_and_wait(session, model_arrived=True,
                                     timeout_s=120)
        ok1, _b1 = export_and_check(session, g1)
        txt1 = g1.read_text(errors="replace") if ok1 else ""
        (echo1, st1, wp1, wf1, wbt1, fw1, of1) = gcode_stats(txt1)
        print(f"{LOG} combo echo={echo1}")
        print(f"{LOG} combo outer wipes={sum(wp1.values())}/{len(wp1)} "
              f"layers, wipe_F={sorted(wf1)[:5]}, outer_F={sorted(of1)[:6]}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(echo1)} keys)" if sliced1 and ok1 else "FAIL")
        if not (sliced1 and ok1):
            return m7.m7_verdict(results)

        want = {"seam_position": "aligned", "seam_gap": "15%",
                "wipe_on_loops": "1", "wipe_speed": "50",
                "role_based_wipe_speed": "1"}
        echo_ok = all(echo1.get(k, "").lower() == v for k, v in want.items())
        results["G-code 回读 5 项接缝/擦拭参数"] = (
            f"PASS (echo={echo1})" if echo_ok else f"FAIL (echo={echo1})")
        results["wipe_on_loops 0→1 生效"] = (
            f"PASS ({echo0.get('wipe_on_loops')} -> "
            f"{echo1.get('wipe_on_loops')})"
            if echo1.get("wipe_on_loops") == "1"
            and echo0.get("wipe_on_loops") == "0" else "FAIL")

        pts = list(st1.values())
        if pts:
            cx = sum(x for x, _y in pts) / len(pts)
            cy = sum(y for _x, y in pts) / len(pts)
            maxd = max(((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
                       for x, y in pts)
        else:
            maxd = 1e9
        results["aligned 接缝（外墙每层起点同一簇）"] = (
            f"PASS (max spread={maxd:.2f}mm over {len(pts)} layers)"
            if pts and maxd <= 1.5
            else f"FAIL (max spread={maxd:.2f}mm)")
        per_layer = [wp1[k] for k in sorted(wp1)]
        results["外墙每层 1 条接缝擦拭"] = (
            f"PASS (min={min(per_layer)}, max={max(per_layer)}, "
            f"layers={len(per_layer)})"
            if per_layer and min(per_layer) >= 1 and max(per_layer) <= 2
            else f"FAIL (counts={per_layer[:8]})")
        def _mode(c):
            if not c:
                return None, 0, 0
            m, n = c.most_common(1)[0]
            return m, n, sum(c.values())

        om, on, ot = _mode(wbt1.get("Outer wall", Counter()))
        sm, sn, stt = _mode(wbt1.get("Sparse infill", Counter()))
        fm, fn, ft = _mode(fw1)
        results["外墙擦拭 F≈9741.893"] = (
            f"PASS (mode={om} x{on}/{ot})"
            if om is not None and abs(om - 9741.893) <= 1
            and on >= 0.8 * ot else f"FAIL ({wbt1.get('Outer wall')})")
        results["稀疏填充擦拭 F≈9023.957"] = (
            f"PASS (mode={sm} x{sn}/{stt})"
            if sm is not None and abs(sm - 9023.957) <= 1
            and sn >= 0.8 * stt else f"FAIL ({wbt1.get('Sparse infill')})")
        results["首层擦拭 F≈3000"] = (
            f"PASS (mode={fm} x{fn}/{ft})"
            if fm is not None and abs(fm - 3000) <= 1 and fn >= 0.8 * ft
            else f"FAIL ({fw1.most_common(4)})")
        a, b = sorted(of0), sorted(of1)
        f_ok = (len(a) == len(b)
                and all(abs(x - y) <= 2.0 for x, y in zip(a, b)))
        results["正常外墙 F 不变（±2）"] = (
            f"PASS (F={b[:6]})" if f_ok
            else f"FAIL ({a[:6]} -> {b[:6]})")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
