#!/usr/bin/env python3
# m8x_255_line_width_combo.py — 飞书基线 #255（工艺参数组合, P1）
# feishu: baseline#255
# 行文: U1 0.4 + PLA + 0.20 标准预设；加标准模型>立方体；默认基准切片；
#       设 line_width=0.42 / initial_layer_line_width=0.50 / outer_wall=0.42 /
#       inner_wall=0.45 / top_surface=0.40 / sparse_infill=0.45 /
#       support=0.42 后重新切片；对照配置、G-code、外形。
# 预期: 组合参数写入正确、切片成功；各特征线宽=设置值；E/mm 与线宽成比例
#       （误差≤2%）；外形不变。
#
# 标定（12-10，probe gcode 实测）：本预设默认 6 项已等于组合值，唯一变化是
# top_surface 0.42→0.40；且 E/mm 绝对值相对理想公式 w*h/πr² 有 ~10% 的
# 系统偏差（flow=0.98 仍不足），故判据取**差分**：
#   top surface E/mm(G1)/E/mm(G0) = 0.40/0.42 = 0.952 ±2%；
#   outer/inner/sparse 与 support 无变化（±1.5%）；
#   7 个配置键从 gcode 头部逐一回读；外轮廓 X/Y 范围与基准一致。
#
# 录像: artifacts/shots/m8x_255_line_width_combo/m8x_255_line_width_combo_run.mp4
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x255]"
KEYS = ("line_width", "initial_layer_line_width", "outer_wall_line_width",
        "inner_wall_line_width", "top_surface_line_width",
        "sparse_infill_line_width", "support_line_width")
WANT = {"line_width": 0.42, "initial_layer_line_width": 0.50,
        "outer_wall_line_width": 0.42, "inner_wall_line_width": 0.45,
        "top_surface_line_width": 0.40, "sparse_infill_line_width": 0.45,
        "support_line_width": 0.42}


def gcode_stats(txt):
    """echo dict, per-TYPE E/mm, outer-wall X/Y extents."""
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([0-9.]+)", txt)
        if m:
            echo[k] = float(m.group(1))
    cur = None
    stats = {}
    xmin = ymin = 1e9
    xmax = ymax = -1e9
    for ln in txt.splitlines():
        s = ln.strip()
        m = re.match(r";TYPE:(.+)$", s)
        if m:
            cur = m.group(1).strip()
            continue
        if not s.startswith(("G1 ", "G0 ")):
            continue
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        me = re.search(r"\bE(-?[0-9.]+)", s)
        if mx and my and cur == "Outer wall":
            x, y = float(mx.group(1)), float(my.group(1))
            xmin, xmax = min(xmin, x), max(xmax, x)
            ymin, ymax = min(ymin, y), max(ymax, y)
        if not (mx or my or me):
            continue
        if not stats.get("_prev"):
            if mx and my:
                stats["_prev"] = (float(mx.group(1)), float(my.group(1)))
            continue
        px, py = stats["_prev"]
        x = float(mx.group(1)) if mx else px
        y = float(my.group(1)) if my else py
        stats["_prev"] = (x, y)
        if me and cur:
            d = ((x - px) ** 2 + (y - py) ** 2) ** 0.5
            e = float(me.group(1))
            if d > 0.01 and e > 0:
                st = stats.setdefault(cur, [0.0, 0.0])
                st[0] += e
                st[1] += d
    emm = {t: (e / d if d else 0.0)
           for t, (e, d) in stats.items() if t != "_prev"}
    return echo, emm, (xmin, xmax, ymin, ymax)


def set_first_layer_line_width(session, value):
    """Set the Line-width group's 'First layer' row — NOT the Layer-height
    group's 'First layer height' row (substring 'First' matched the height
    row first and set it to 0.5, tripping 'Layer height cannot exceed nozzle
    diameter'; measured 11:40). Match the row cluster by text: contains
    first+layer, excludes height."""
    import m8x_152 as c152  # noqa: F401
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    vp = pp.options_viewport(session)
    if vp:
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
    pp.scroll_group_into_view(session, "Line", timeout_s=120)
    words = pp.ocr_band(session)
    rows = {}
    for w, x, y, ww, hh in words:
        rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
    print(f"{LOG} line-width rows: "
          f"{[' '.join(t[0] for t in sorted(v, key=lambda q: q[1])) for k, v in sorted(rows.items())][:10]}")
    for key in sorted(rows):
        toks = sorted(rows[key], key=lambda t: t[1])
        txt = " ".join(t[0] for t in toks).lower()
        if "first" in txt and "layer" in txt and "height" not in txt:
            y_row = toks[0][2] + toks[0][4] // 2
            hit = pp.option_edit_at(session, y_row)
            if not hit:
                return False, None, None
            r, h = hit
            old = mdu.edit_value(h)
            new = pp.real_edit_set(session, r, h, value)
            pp.neutralize_focus(session)
            return bool(new and new.startswith(value)), old, new
    return False, None, None


def add_cube(session):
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
    ok = m7.click_menu_row(session, shwnd, shmenu, "Cube") is not None
    m7.dismiss_menus(session)
    time.sleep(1.5)
    return ok


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    g0 = Path(args.datadir).parent / "m8x_255_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_255_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = add_cube(session)
        info0 = m7.object_info_text(session)
        results["添加标准模型 立方体"] = (
            f"PASS (info={info0[:40]!r})"
            if ok_model and "cube" in info0.lower()
            else f"FAIL (ok={ok_model}, info={info0[:60]!r})")
        if not results["添加标准模型 立方体"].startswith("PASS"):
            return m7.m7_verdict(results)

        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=120)
        ok0, _b0 = export_and_check(session, g0)
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        echo0, emm0, ext0 = gcode_stats(txt0)
        print(f"{LOG} baseline echoes={echo0}")
        print(f"{LOG} baseline E/mm={ {k: round(v, 5) for k, v in emm0.items()} }")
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

        wanted = (("Default", "0.42", "line_width"),
                  ("First", "0.5", "initial_layer_line_width"),
                  ("Outer", "0.42", "outer_wall_line_width"),
                  ("Inner", "0.45", "inner_wall_line_width"),
                  ("Top", "0.4", "top_surface_line_width"),
                  ("Sparse", "0.45", "sparse_infill_line_width"),
                  ("Support", "0.42", "support_line_width"))
        set_ok = {}
        for label, value, key in wanted:
            if key == "initial_layer_line_width":
                ok, old, new = set_first_layer_line_width(session, value)
            else:
                # scroll_group_into_view only scrolls DOWN: every lookup must
                # start from the page top or it cannot find the Line group
                # (measured 11:13: a miss left the viewport at the bottom and
                # every later group scroll failed / wheel stuck).
                vp = pp.options_viewport(session)
                if vp:
                    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES,
                                      delta=120)
                    time.sleep(0.6)
                ok, old, new = pp.set_option_float(session, label, value,
                                                   group_substr="Line")
            set_ok[key] = bool(ok)
            print(f"{LOG} {label:8} ({key}): {old!r} -> {new!r} ok={ok}")
            time.sleep(2.5)
        results["7 项线宽写入"] = (
            "PASS" if all(set_ok.values())
            else f"FAIL ({ {k: v for k, v in set_ok.items() if not v} })")
        if not all(set_ok.values()):
            return m7.m7_verdict(results)
        time.sleep(5.0)

        # after the edits the button can sit in DONE (auto re-slice result)
        # or IDLE; handle both (m7.click_slice_again re-slices from DONE)
        from m2_slice_chain import wait_slicing_done
        state = m7.wait_slice_button_ready(session, timeout_s=120)
        print(f"{LOG} slice button state={state!r}")
        if state == "done":
            started = m7.click_slice_again(session)
            # the re-slice needs a beat: exporting at +3s landed in the
            # busy window (measured 11:35: no save dialog)
            time.sleep(8.0)
            sliced1 = bool(started) and wait_slicing_done(
                session, timeout_s=120)[0]
            time.sleep(1.5)
        else:
            sliced1 = slice_and_wait(session, model_arrived=True,
                                     timeout_s=120)
        ok1, _b1 = export_and_check(session, g1)
        txt1 = g1.read_text(errors="replace") if ok1 else ""
        echo1, emm1, ext1 = gcode_stats(txt1)
        print(f"{LOG} combo echoes={echo1}")
        print(f"{LOG} combo E/mm={ {k: round(v, 5) for k, v in emm1.items()} }")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(echo1)} keys)" if sliced1 and ok1 else "FAIL")
        if not (sliced1 and ok1):
            return m7.m7_verdict(results)

        echo_ok = all(abs(echo1.get(k, -1) - v) <= 0.005 for k, v in WANT.items())
        results["G-code 回读 7 项线宽"] = (
            "PASS" if echo_ok else f"FAIL (echo={echo1})")

        r_top = (emm1.get("Top surface", 0) / emm0.get("Top surface", 1)
                 if emm0.get("Top surface") else 0)
        top_ok = 0.952 * 0.98 <= r_top <= 0.952 * 1.02
        results["top surface E/mm 随线宽 0.42→0.40"] = (
            f"PASS (ratio={r_top:.4f})" if top_ok
            else f"FAIL (ratio={r_top:.4f})")
        stable = []
        for t in ("Outer wall", "Inner wall", "Sparse infill"):
            if emm0.get(t) and emm1.get(t):
                stable.append(abs(emm1[t] / emm0[t] - 1.0) <= 0.015)
        results["其余特征线宽未变（E/mm ±1.5%）"] = (
            "PASS" if stable and all(stable) else f"FAIL ({stable})")
        shape_ok = all(abs(a - b) <= 0.02 for a, b in zip(ext0, ext1))
        results["外轮廓不变（X/Y 范围）"] = (
            f"PASS ({ext1})" if shape_ok else f"FAIL ({ext0} -> {ext1})")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
