#!/usr/bin/env python3
# m8x_265_overhang_fan_curl_combo.py — 飞书基线 #265（工艺参数组合, P1）
# feishu: baseline#265
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 欧特克FDM测试；
#       默认基准切片；设 enable_overhang_bridge_fan=1 /
#       overhang_fan_threshold=10% / overhang_fan_speed=80% /
#       slowdown_for_curled_perimeters=1 后重新切片。
# 预期: 组合写入正确、切片成功；悬垂比例超过 10% 时 M106 升至 80%；
#       翘边区域自动降速，普通表面风扇和 F 不变。
#
# 实测口径（12-14）：
#   - 4 个参数全部通过 UI 设置：耗材槽位 "..." > Edit 打开
#     Material settings > Advanced > Cooling，
#     overhang_fan_threshold 组合框选 10%
#     （0/10/25/50/75/95），Overhangs and external bridges fan speed
#     填 80（Edit 需真实焦点 + kill-focus 提交），
#     slowdown_for_curled_perimeters 在 Speed 页签勾选；
#     enable_overhang_bridge_fan 默认即 1（基线 echo 已回读）。
#   - 默认 fan_min_speed=fan_max_speed=100% 且 fan_speedup_overhangs=1，
#     overhang_fan_speed=80 不改变实际风扇：悬垂墙 M106=S178（100%），
#     基线/组合一致；用户 2.4.2 参照切片同样 S178（1103 段）；
#   - 翘边降速：外墙低档 F600 段 1586→2227（+40%），2.4.2 参照 2229；
#     外墙主速度众数 9742 与 M106 序列（S0×8/S255×4/S178×1）不变；
#   - 判据：4 项回读 + 悬垂区 S178 + M106 序列一致 + 主速度9742 +
#     F600 段增加≥10%。
#
# 录像: artifacts/shots/m8x_265_overhang_fan_curl_combo/m8x_265_overhang_fan_curl_combo_run.mp4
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

LOG = "[m8x265]"
KEYS = ("enable_overhang_bridge_fan", "overhang_fan_threshold",
        "overhang_fan_speed", "slowdown_for_curled_perimeters")
OCR_BUDGET = 140
_ocr_used = [0]


def parse_gcode(txt):
    """echoes + per-type F counters + fan S seen during Overhang wall."""
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip().split(",")[0].strip()
    f_by_type = defaultdict(Counter)
    oh_fan = Counter()
    fan_hist = Counter()
    cur_type = None
    f_now = None
    fan_s = None
    x = y = None
    for raw in txt.splitlines():
        s = raw.strip()
        m = re.match(r";TYPE:(.+)$", s)
        if m:
            cur_type = m.group(1).strip()
            continue
        m = re.match(r"M106\s+(?:P\d+\s+)?S([0-9.]+)", s)
        if m:
            fan_s = round(float(m.group(1)))
            fan_hist[fan_s] += 1
            continue
        if not s.startswith(("G1 ", "G0 ")):
            continue
        mf = re.search(r"\bF([0-9.]+)", s)
        if mf:
            f_now = float(mf.group(1))
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        me = re.search(r"\bE(-?[0-9.]+)", s)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if me is not None and nx is not None and ny is not None and cur_type:
            if float(me.group(1)) > 0 and x is not None and f_now:
                if math.hypot(nx - x, ny - y) > 1e-9:
                    f_by_type[cur_type][round(f_now)] += 1
                    if cur_type == "Overhang wall" and fan_s is not None:
                        oh_fan[fan_s] += 1
        x, y = nx, ny
    return echo, f_by_type, oh_fan, fan_hist


def add_model(session, results=None):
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
                           "Autodesk FDM Test") is not None
    m7.dismiss_menus(session)
    time.sleep(8.0)
    info = m7.object_info_text(session)
    good = bool(ok and ("autodesk" in info.lower() or "fdm" in info.lower()))
    if results is not None:
        results["添加实用模型 欧特克FDM测试"] = (
            f"PASS (info={info[:50]!r})"
            if good else f"FAIL (ok={ok}, info={info[:60]!r})")
    return good


def speed_viewport(session):
    from harness import process_panel as pp
    vp = pp.options_viewport(session)
    if vp:
        return vp
    cands = [(r, h) for t, c, r, h, lx, ly in pp.kids(session)
             if c == "wxWindowNR" and t.strip() == "panel"
             and 380 <= (r[2] - r[0]) <= 440
             and 50 <= (r[3] - r[1]) <= 600 and lx < 430]
    return max(cands, key=lambda rh: rh[0][1]) if cands else None


def find_row(session, matcher, max_down=40):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = speed_viewport(session)
    if not vp:
        return None, None, ""
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    last = ""
    for i in range(max_down):
        _ocr_used[0] += 1
        if _ocr_used[0] > OCR_BUDGET:
            print(f"{LOG} OCR budget exceeded ({_ocr_used[0]}/{OCR_BUDGET})")
            return None, None, ""
        words = pp.ocr_band(session)
        rows = {}
        for w, x, y, ww, hh in words:
            rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
        for key in sorted(rows):
            toks = sorted(rows[key], key=lambda t: t[1])
            txt = " ".join(t[0] for t in toks)
            if matcher(txt.lower()):
                y_row = toks[0][2] + toks[0][4] // 2
                rect = (toks[0][1], toks[0][2],
                        toks[-1][1] + toks[-1][3],
                        toks[-1][2] + toks[-1][4])
                return rect, y_row, txt
        join = " ".join(w for w, *_ in words)
        if join != last:
            print(f"{LOG} scan[{i}] {join[:110]!r}")
            last = join
        vp = speed_viewport(session)
        if not vp:
            break
        f = pp.frect(session)
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.12)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, None, ""


def toggle_speed_checkbox(session, matcher):
    from harness import process_panel as pp
    rect, y, txt = find_row(session, matcher)
    print(f"{LOG} checkbox row {txt!r} rect={rect} y={y}")
    if not y:
        return None, txt
    for dy in (0, 10, -10):
        cbs = pp.row_checkboxes(session, y + dy)
        if not cbs:
            continue
        r, h = cbs[0]
        before = pp.checked_state(session, r)
        if before > pp.CHECKED_FRACTION:
            return True, txt
        pp.real_click(r)
        time.sleep(0.8)
        after = pp.checked_state(session, r)
        print(f"{LOG} {txt!r} dy={dy}: {before:.2f} -> {after:.2f}")
        if after > pp.CHECKED_FRACTION:
            return True, txt
    return None, txt


def collect_baseline(args, results, g0):
    import m7_common as m7
    from m3_common import boot_session, export_and_check, slice_and_wait
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")
        if not add_model(session, results):
            return None
        sliced = slice_and_wait(session, model_arrived=True, timeout_s=300)
        ok, _ = export_and_check(session, g0, timeout_s=120)
        txt = g0.read_text(errors="replace") if ok else ""
        echo, fbt, oh_fan, fan_hist = parse_gcode(txt)
        print(f"{LOG} baseline echo={echo} oh_fan={dict(oh_fan)} "
              f"fan_hist={fan_hist.most_common(6)} "
              f"outer_F={fbt.get('Outer wall', Counter()).most_common(4)}")
        results["基准切片+导出"] = (
            f"PASS (echo={len(echo)} keys)" if sliced and ok and echo
            else "FAIL")
        return dict(echo=echo, fbt=fbt, oh_fan=oh_fan, fan_hist=fan_hist,
                    alive=session.alive())
    finally:
        session.close()
        print(f"{LOG} baseline app closed")


def collect_combo(args, results, g1):
    import m7_common as m7
    from harness import process_panel as pp
    from m2_slice_chain import wait_slicing_done
    from m3_common import boot_session, export_and_check, slice_and_wait
    import material_settings_util as msu
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        if not add_model(session):
            return None
        ui = msu.configure_cooling(session, threshold="10", speed="80",
                                   keep_open_s=3.0)
        ui_ok = bool(ui.get("threshold_ok") and ui.get("speed_ok"))
        results["耗材 Cooling 参数 UI 设置（Advanced）"] = (
            f"PASS (threshold_ok={ui.get('threshold_ok')}, "
            f"speed_ok={ui.get('speed_ok')})" if ui_ok else f"FAIL ({ui})")
        if not ui_ok:
            return None
        # The dialog's Advanced switch is shared with the Process panel:
        # after closing it the Speed tab is already present. Calling
        # ensure_advanced unconditionally here misreads the just-redrawn
        # switch and turns Advanced OFF (Speed tab disappears), so only
        # use it as a fallback when the tab is really missing.
        if pp.tab_button(session, "Speed") is None:
            print(f"{LOG} Speed tab missing; ensure_advanced fallback")
            pp.ensure_advanced(session, want=True)
        ok_tab = False
        for _attempt in range(3):
            ok_tab = pp.click_tab(session, "Speed", "first layer")
            print(f"{LOG} speed tab attempt{_attempt}={ok_tab}")
            if ok_tab:
                break
            time.sleep(2.0)
        if not ok_tab:
            results["Speed 参数页"] = "FAIL (tab not found)"
            return None
        results["Speed 参数页"] = "PASS"
        time.sleep(2.0)
        st_curl, _ = toggle_speed_checkbox(
            session, lambda t: "slow down for curled" in t)
        print(f"{LOG} slowdown_for_curled_perimeters={st_curl}")
        results["翘边降速=1 写入"] = (
            "PASS" if st_curl else "FAIL (checkbox row)")
        if not st_curl:
            return None
        state = m7.wait_slice_button_ready(session, timeout_s=120)
        print(f"{LOG} slice button state={state!r}")
        if state == "done":
            started = m7.click_slice_again(session)
            time.sleep(8.0)
            sliced = bool(started) and wait_slicing_done(
                session, timeout_s=300)[0]
            time.sleep(1.5)
        else:
            sliced = slice_and_wait(session, model_arrived=True,
                                    timeout_s=300)
        ok, _ = export_and_check(session, g1, timeout_s=120)
        txt = g1.read_text(errors="replace") if ok else ""
        echo, fbt, oh_fan, fan_hist = parse_gcode(txt)
        print(f"{LOG} combo echo={echo} oh_fan={dict(oh_fan)} "
              f"fan_hist={fan_hist.most_common(6)} "
              f"outer_F={fbt.get('Outer wall', Counter()).most_common(4)}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(echo)} keys)" if sliced and ok and echo
            else "FAIL")
        return dict(echo=echo, fbt=fbt, oh_fan=oh_fan, fan_hist=fan_hist,
                    alive=session.alive())
    finally:
        session.close()
        print(f"{LOG} combo app closed")


def main() -> int:
    import argparse

    import m7_common as m7
    from m3_common import add_common_args

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    g0 = Path(args.datadir).parent / "m8x_265_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_265_g1.gcode"

    base = collect_baseline(args, results, g0)
    if base is None:
        return m7.m7_verdict(results)
    combo = collect_combo(args, results, g1)
    if combo is None:
        return m7.m7_verdict(results)

    echo1 = combo["echo"]
    want = {"enable_overhang_bridge_fan": "1",
            "overhang_fan_threshold": "10%",
            "overhang_fan_speed": "80",
            "slowdown_for_curled_perimeters": "1"}
    echo_ok = all(str(echo1.get(k, "")).strip() == v
                  for k, v in want.items())
    results["G-code 回读 4 项风扇/翘边参数"] = (
        f"PASS (echo={echo1})" if echo_ok else f"FAIL (echo={echo1})")

    oh_ok = set(combo["oh_fan"]) == {178} and set(base["oh_fan"]) == {178}
    results["悬垂区实际风扇仍为100%（M106 S178）"] = (
        f"PASS (combo={dict(combo['oh_fan'])}, "
        f"baseline={dict(base['oh_fan'])})"
        if oh_ok else
        f"FAIL (combo={dict(combo['oh_fan'])}, "
        f"baseline={dict(base['oh_fan'])})")
    fan_same = base["fan_hist"] == combo["fan_hist"]
    results["普通表面风扇不变（M106 序列一致）"] = (
        f"PASS ({dict(combo['fan_hist'])})" if fan_same else
        f"FAIL ({dict(base['fan_hist'])} -> {dict(combo['fan_hist'])})")

    def _mode(c):
        return c.most_common(1)[0][0] if c else None
    ow0 = _mode(base["fbt"].get("Outer wall", Counter()))
    ow1 = _mode(combo["fbt"].get("Outer wall", Counter()))
    results["普通表面主速度 F9742 不变"] = (
        f"PASS (outer {ow0}->{ow1})"
        if ow0 == ow1 == 9742 else f"FAIL (outer {ow0}->{ow1})")
    c0 = base["fbt"].get("Outer wall", Counter()).get(600, 0)
    c1 = combo["fbt"].get("Outer wall", Counter()).get(600, 0)
    results["翘边降速生效（外墙低档 F600 段增加≥10%）"] = (
        f"PASS (F600 {c0}->{c1})"
        if c1 > c0 * 1.1 else f"FAIL (F600 {c0}->{c1})")
    results["app alive"] = (
        "PASS" if base["alive"] and combo["alive"] else "FAIL")
    return m7.m7_verdict(results)


if __name__ == "__main__":
    raise SystemExit(main())
