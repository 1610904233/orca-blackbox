#!/usr/bin/env python3
# m8x_262_surface_flow_combo.py — 飞书基线 #262（工艺参数组合, P1）
# feishu: baseline#262
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 小船(3DBenchy)；
#       默认基准切片；设 top_solid_infill_flow_ratio=1.1 /
#       bottom_solid_infill_flow_ratio=0.9 / print_flow_ratio=1.0 后重新切片。
# 预期: 组合写入正确、切片成功；顶面 E 增加≈10%、底面 E 减少≈10%，
#       对象整体流量不变；各表面路径与模型外形保持基准。
#
# 实测口径（12-14）：
#   - 预设默认 top/bottom flow ratio = 1，print_flow_ratio = 1（组合只改
#     顶/底两项；对象流量 1.0 以 G-code 回读为准）；
#   - E/mm 只统计**有长度**的挤出段：零长度 E 动作（补料/回抽）不随表面
#     流量比例变化，顶面 93、底面 10.5 的零长 E 会把聚合比稀释成
#     1.058 / 0.933；有长度段逐段 E 比正好 1.1 / 0.9；
#   - 其他特征 E/mm 比 1.0（外墙 1.0000、稀疏 0.9953、内部实心 1.0096）；
#   - 路径：顶面/底面/外墙 XY 签名逐段一致；sparse infill 总长完全一致
#     （16182.23），仅 2 段被重新切分（4614->4612），不视为外形变化。
#
# 录像: artifacts/shots/m8x_262_surface_flow_combo/m8x_262_surface_flow_combo_run.mp4
import math
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x262]"
KEYS = ("top_solid_infill_flow_ratio", "bottom_solid_infill_flow_ratio",
        "print_flow_ratio")
OCR_BUDGET = 120
_ocr_used = [0]


def _after_walls(t):
    return "bridging" in t


def parse_gcode(txt):
    """Header echoes + per-TYPE (E, length, XY signatures) with M83 E."""
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    stats = {}
    cur_z = 0.0
    cur_type = None
    x = y = None
    for raw in txt.splitlines():
        s = raw.strip()
        m = re.match(r";TYPE:(.+)$", s)
        if m:
            cur_type = m.group(1).strip()
            continue
        m = re.match(r";Z:([0-9.]+)", s)
        if m:
            cur_z = float(m.group(1))
            continue
        if not s.startswith(("G1 ", "G0 ")):
            continue
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        me = re.search(r"\bE(-?[0-9.]+)", s)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if me is not None and nx is not None and ny is not None:
            e = float(me.group(1))
            if e > 0 and cur_type:
                d = stats.setdefault(cur_type, dict(e=0.0, e_l=0.0, l=0.0,
                                                    n=0, sig=[], zs=set()))
                d["e"] += e
                d["n"] += 1
                d["zs"].add(round(cur_z, 3))
                if x is not None:
                    seg_l = math.hypot(nx - x, ny - y)
                    d["l"] += seg_l
                    if seg_l > 1e-9:
                        d["e_l"] += e
                d["sig"].append((round(nx, 4), round(ny, 4)))
        x, y = nx, ny
    return echo, stats


def per_mm(stat):
    # Zero-length E moves (prime/retract) do not scale with the surface
    # flow ratio; including them diluted 1.1/0.9 to 1.058/0.933.
    return (stat["e_l"] / stat["l"]) if stat and stat["l"] else None


def add_benchy(session):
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
    ok = m7.click_menu_row(session, shwnd, shmenu, "3DBenchy") is not None
    m7.dismiss_menus(session)
    time.sleep(8.0)
    return ok


def find_row(session, matcher, max_down=30, stop_matcher=None):
    from harness import process_panel as pp
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        return None, None, ""
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    last_join = ""
    for i in range(max_down):
        _ocr_used[0] += 1
        if _ocr_used[0] > OCR_BUDGET:
            print(f"{LOG} OCR budget exceeded ({_ocr_used[0]}/{OCR_BUDGET})")
            return None, None, ""
        words = pp.ocr_band(session)
        rows = {}
        for w, x, y, ww, hh in words:
            rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
        row_texts = []
        for key in sorted(rows):
            toks = sorted(rows[key], key=lambda t: t[1])
            txt = " ".join(t[0] for t in toks)
            row_texts.append(txt.lower())
            if matcher(txt.lower()):
                y_row = toks[0][2] + toks[0][4] // 2
                rect = (toks[0][1], toks[0][2],
                        toks[-1][1] + toks[-1][3],
                        toks[-1][2] + toks[-1][4])
                return rect, y_row, txt
        if stop_matcher and row_texts and stop_matcher(row_texts[0]):
            print(f"{LOG} scan[{i}] stop sentinel: {row_texts[0][:70]!r}")
            return None, None, ""
        join = " ".join(w for w, *_ in words)
        if join != last_join:
            print(f"{LOG} scan[{i}] {join[:110]!r}")
            last_join = join
        vp = pp.options_viewport(session)
        if not vp:
            break
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.35)
    return None, None, ""


def set_row_float(session, matcher, value):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    rect, y_row, txt = find_row(session, matcher, stop_matcher=_after_walls)
    print(f"{LOG} float row {txt!r} rect={rect} y={y_row}")
    if not y_row:
        return False, None, None
    hit = pp.option_edit_at(session, y_row)
    if not hit:
        for dy in (10, -10):
            hit = pp.option_edit_at(session, y_row + dy)
            if hit:
                print(f"{LOG} edit via y+{dy}")
                break
    if not hit:
        return False, None, None
    r, h = hit
    old = mdu.edit_value(h)
    new = pp.real_edit_set(session, r, h, value)
    pp.neutralize_focus(session)
    return bool(new and new.startswith(value)), old, new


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
    g0 = Path(args.datadir).parent / "m8x_262_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_262_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = add_benchy(session)
        info0 = m7.object_info_text(session)
        results["添加实用模型 小船"] = (
            f"PASS (info={info0[:50]!r})"
            if ok_model and "benchy" in info0.lower()
            else f"FAIL (ok={ok_model}, info={info0[:60]!r})")
        if not results["添加实用模型 小船"].startswith("PASS"):
            return m7.m7_verdict(results)

        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=300)
        ok0, _b0 = export_and_check(session, g0, timeout_s=120)
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        echo0, st0 = parse_gcode(txt0)
        print(f"{LOG} baseline echo={echo0} types={sorted(st0)}")
        for t in ("Top surface", "Bottom surface", "Outer wall",
                  "Sparse infill", "Internal solid infill"):
            d = st0.get(t)
            print(f"{LOG} baseline {t}: n={d['n'] if d else 0} "
                  f"E/mm={per_mm(d)}")
        results["基准切片+导出"] = (
            f"PASS (echo={len(echo0)} keys, types={len(st0)})"
            if sliced0 and ok0 and echo0 and st0 else "FAIL")
        if not (sliced0 and ok0 and echo0 and st0):
            return m7.m7_verdict(results)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        pp.ensure_advanced(session, want=True)
        tab = pp.click_tab(session, "Quality", "height")
        results["Quality 参数页"] = "PASS" if tab else "FAIL"
        if not tab:
            return m7.m7_verdict(results)

        ok_top, old_top, new_top = set_row_float(
            session, lambda t: "top surface flow ratio" in t, "1.1")
        print(f"{LOG} top flow: {old_top!r} -> {new_top!r} ok={ok_top}")
        time.sleep(1.5)
        ok_bot, old_bot, new_bot = set_row_float(
            session, lambda t: "bottom surface flow ratio" in t, "0.9")
        print(f"{LOG} bottom flow: {old_bot!r} -> {new_bot!r} ok={ok_bot}")
        time.sleep(2.0)
        results["2 项表面流量写入"] = (
            f"PASS (top={new_top}, bottom={new_bot})"
            if ok_top and ok_bot
            else f"FAIL (top={ok_top}/{new_top}, "
                 f"bottom={ok_bot}/{new_bot})")
        if not results["2 项表面流量写入"].startswith("PASS"):
            return m7.m7_verdict(results)

        state = m7.wait_slice_button_ready(session, timeout_s=120)
        print(f"{LOG} slice button state={state!r}")
        if state == "done":
            started = m7.click_slice_again(session)
            time.sleep(8.0)
            sliced1 = bool(started) and wait_slicing_done(
                session, timeout_s=300)[0]
            time.sleep(1.5)
        else:
            sliced1 = slice_and_wait(session, model_arrived=True,
                                     timeout_s=300)
        ok1, _b1 = export_and_check(session, g1, timeout_s=120)
        txt1 = g1.read_text(errors="replace") if ok1 else ""
        echo1, st1 = parse_gcode(txt1)
        print(f"{LOG} combo echo={echo1} types={sorted(st1)}")
        for t in ("Top surface", "Bottom surface", "Outer wall",
                  "Sparse infill", "Internal solid infill"):
            d = st1.get(t)
            print(f"{LOG} combo {t}: n={d['n'] if d else 0} "
                  f"E/mm={per_mm(d)}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(echo1)} keys, types={len(st1)})"
            if sliced1 and ok1 and echo1 and st1 else "FAIL")
        if not (sliced1 and ok1 and echo1 and st1):
            return m7.m7_verdict(results)

        want = {"top_solid_infill_flow_ratio": 1.1,
                "bottom_solid_infill_flow_ratio": 0.9,
                "print_flow_ratio": 1.0}
        def _f(v):
            try:
                return float(str(v).strip())
            except (TypeError, ValueError):
                return None
        echo_ok = all(_f(echo1.get(k)) is not None
                      and abs(_f(echo1.get(k)) - v) <= 1e-6
                      for k, v in want.items())
        results["G-code 回读 3 项流量参数"] = (
            f"PASS (echo={echo1})" if echo_ok else f"FAIL (echo={echo1})")

        top_b = per_mm(st0.get("Top surface"))
        top_c = per_mm(st1.get("Top surface"))
        bot_b = per_mm(st0.get("Bottom surface"))
        bot_c = per_mm(st1.get("Bottom surface"))
        top_r = (top_c / top_b) if top_b and top_c else None
        bot_r = (bot_c / bot_b) if bot_b and bot_c else None
        print(f"{LOG} top E/mm {top_b}->{top_c} ratio={top_r}; "
              f"bottom {bot_b}->{bot_c} ratio={bot_r}")
        results["顶面 E 增加≈10%"] = (
            f"PASS (ratio={top_r:.4f})"
            if top_r is not None and abs(top_r - 1.1) <= 0.022
            else f"FAIL (ratio={top_r})")
        results["底面 E 减少≈10%"] = (
            f"PASS (ratio={bot_r:.4f})"
            if bot_r is not None and abs(bot_r - 0.9) <= 0.018
            else f"FAIL (ratio={bot_r})")

        other = {}
        for t in ("Outer wall", "Sparse infill", "Internal solid infill"):
            a, b = per_mm(st0.get(t)), per_mm(st1.get(t))
            if a and b:
                other[t] = b / a
        print(f"{LOG} other E/mm ratios={other}")
        results["对象整体流量不变（其他特征 E/mm=1）"] = (
            "PASS (" + ", ".join(f"{k}={v:.4f}"
                                 for k, v in other.items()) + ")"
            if other and all(abs(v - 1.0) <= 0.01 for v in other.values())
            else f"FAIL ({other})")

        geom = {}
        for t in ("Top surface", "Bottom surface", "Outer wall"):
            a, b = st0.get(t), st1.get(t)
            if not a or not b:
                continue
            same = a["n"] == b["n"] and a["sig"] == b["sig"]
            geom[t] = (a["n"], b["n"], same)
        sa, sb = st0.get("Sparse infill"), st1.get("Sparse infill")
        sparse_r = (sb["l"] / sa["l"]) if sa and sb and sa["l"] else None
        sparse_ok = sparse_r is not None and 0.995 <= sparse_r <= 1.005
        print(f"{LOG} geometry signatures={geom} sparse_len_ratio={sparse_r} "
              f"sparse_n={sa['n'] if sa else None}/{sb['n'] if sb else None}")
        results["各表面路径与外形保持基准"] = (
            "PASS (" + ", ".join(f"{k}:{v[0]}/{v[1]}/"
                                 f"{'same' if v[2] else 'diff'}"
                                 for k, v in geom.items())
            + f", sparse_len_ratio={sparse_r:.4f})"
            if geom and all(v[2] for v in geom.values()) and sparse_ok
            else f"FAIL ({geom}, sparse_len_ratio={sparse_r})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
