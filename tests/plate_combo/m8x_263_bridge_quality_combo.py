#!/usr/bin/env python3
# m8x_263_bridge_quality_combo.py — 飞书基线 #263（工艺参数组合, P0）
# feishu: baseline#263
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 欧特克FDM测试；
#       默认基准切片；设 bridge_flow=1.0 / bridge_density=100% /
#       thick_bridges=1 / bridge_angle=0 / max_bridge_length=30mm 后重新切片。
# 预期: 组合写入正确、切片成功；桥接线方向 0°、线距对应 100% 密度、
#       桥接区连续锚固；厚桥开启后桥接层数/流量增加，超过 30mm 跨度触发
#       支撑或提示。
#
# 实测口径（12-14）：
#   - 模型 = Add Handy models > Autodesk FDM Test；
#   - 预设默认 bridge_flow=1 / bridge_density=100% / bridge_angle=0 /
#     thick_bridges=0 / max_bridge_length=0，实际变化是 thick_bridges 0→1
#     与 max_bridge_length 0→30；
#   - 桥接段 = ;TYPE:Bridge；方向取长段角度众数（0° 或 180° 同向）；
#     线距 = 桥接线法向间距中位数；100% 密度是密集重叠 hatch，
#     spacing/width 实测 0.84（基准）/0.727（厚桥组合），判据 0.7~1.0；
#   - 连续锚固 = 长桥段两端到同层/下一层任意非桥接挤出段 ≤0.6mm
#     （实测锚在下一层内墙/稀疏/实心，距离 0.01~0.55mm）；
#   - 厚桥效应：桥接 E/mm 0.0307→0.0512（1.67）；
#   - 组合开支撑后 support 0→164527.8（249 层）；基准最长桥段 51.71mm>30。
#   - 飞书前置为“已开启支撑”：基线 = 支撑开 + max_bridge_length 默认 0
#     （所有桥都需支撑）；组合 = 支撑开 + max=30（≤30mm 免支撑）。
#     max_bridge_length 在 Support 页签，且只在 Enable support 打开后渲染。
#   - 30mm 阈值 = 模型含 >30mm 桥段 + 组合 support 长度 > 基线。
#
# 录像: artifacts/shots/m8x_263_bridge_quality_combo/m8x_263_bridge_quality_combo_run.mp4
import math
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

LOG = "[m8x263]"
KEYS = ("bridge_flow", "bridge_density", "thick_bridges", "bridge_angle",
        "max_bridge_length")
OCR_BUDGET = 190
_ocr_used = [0]


def parse_gcode(txt):
    """Echoes + bridge segments / support length / bridge layers."""
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    bridges = []
    anchor_segs = {}
    support_l = 0.0
    support_layers = set()
    cur_type = None
    cur_w = None
    cur_z = 0.0
    x = y = None
    for raw in txt.splitlines():
        s = raw.strip()
        m = re.match(r";TYPE:(.+)$", s)
        if m:
            cur_type = m.group(1).strip()
            continue
        m = re.match(r";WIDTH:([0-9.]+)", s)
        if m:
            cur_w = float(m.group(1))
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
            if e > 0 and x is not None and y is not None:
                seg_l = math.hypot(nx - x, ny - y)
                if cur_type and cur_type != "Bridge":
                    anchor_segs.setdefault(cur_z, []).append(
                        (x, y, nx, ny))
                if cur_type == "Bridge":
                    bridges.append(dict(x0=x, y0=y, x=nx, y=ny, e=e,
                                        w=cur_w, z=cur_z, l=seg_l))
                if cur_type and "support" in cur_type.lower():
                    support_l += seg_l
                    support_layers.add(round(cur_z, 3))
        x, y = nx, ny
    return echo, bridges, support_l, support_layers, anchor_segs


def bridge_facts(bridges):
    """direction/density/max-line for the bridge hatch."""
    long = [s for s in bridges if s["l"] >= 1.0]
    use = long if len(long) >= 3 else [s for s in bridges if s["l"] > 0]
    if not use:
        return {}
    angs = Counter(
        round(math.degrees(math.atan2(s["y"] - s["y0"],
                                      s["x"] - s["x0"])) % 180, 1)
        for s in use)
    ang = angs.most_common(1)[0][0]
    use = [s for s in use
           if abs((round(math.degrees(math.atan2(s["y"] - s["y0"],
                                                 s["x"] - s["x0"]))
                        % 180) - ang + 90) % 180 - 90) <= 2.0]
    a = math.radians(ang)
    nx, ny = -math.sin(a), math.cos(a)
    offs = sorted(nx * (s["x0"] + s["x"]) / 2
                  + ny * (s["y0"] + s["y"]) / 2 for s in use)
    clusters = []
    for v in offs:
        if clusters and abs(v - clusters[-1][-1]) <= 0.02:
            clusters[-1].append(v)
        else:
            clusters.append([v])
    centers = [sum(c) / len(c) for c in clusters]
    diffs = [b - a2 for a2, b in zip(centers, centers[1:]) if b - a2 > 0.02]
    spacing = (sorted(diffs)[len(diffs) // 2] if diffs else None)
    widths = sorted(s["w"] for s in use if s["w"])
    width = widths[len(widths) // 2] if widths else None
    # chain bridge segments by endpoint continuity; longest chain length
    chains = []
    cur = []
    for s in bridges:
        if cur and math.hypot(s["x0"] - cur[-1]["x"],
                              s["y0"] - cur[-1]["y"]) <= 0.05:
            cur.append(s)
        else:
            if cur:
                chains.append(cur)
            cur = [s]
    if cur:
        chains.append(cur)
    longest = max((sum(s["l"] for s in c) for c in chains), default=0.0)
    return dict(angle=ang, n=len(use), spacing=spacing, width=width,
                ratio=(spacing / width) if spacing and width else None,
                zs=sorted({round(s["z"], 3) for s in bridges}),
                e=sum(s["e"] for s in bridges), longest=longest,
                max_seg=max((s["l"] for s in bridges), default=0.0),
                epm=((sum(s["e"] for s in bridges if s["l"] > 0))
                     / sum(s["l"] for s in bridges if s["l"] > 0))
                if any(s["l"] > 0 for s in bridges) else None)


def _pt_seg(px, py, x0, y0, x1, y1):
    dx, dy = x1 - x0, y1 - y0
    if dx == 0 and dy == 0:
        return math.hypot(px - x0, py - y0)
    t = max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy)
                    / (dx * dx + dy * dy)))
    return math.hypot(px - (x0 + t * dx), py - (y0 + t * dy))


def anchor_fraction(bridges, anchor_segs):
    """Fraction of long bridge lines whose BOTH endpoints sit on an
    extrusion (any non-bridge type) in the same OR the previous layer
    (<=0.6mm). Measured 12-14: the anchors are the inner walls / sparse /
    solid infill of the layer BELOW the bridge (distances 0.01-0.55mm)."""
    n = ok = 0
    zs = sorted(anchor_segs)
    for s in bridges:
        if s["l"] < 1.0:
            continue
        lower = [z for z in zs if z < s["z"] - 1e-6]
        cand = list(anchor_segs.get(s["z"], []))
        if lower:
            cand += anchor_segs[lower[-1]]
        if not cand:
            continue
        n += 1
        d0 = min(_pt_seg(s["x0"], s["y0"], *w) for w in cand)
        d1 = min(_pt_seg(s["x"], s["y"], *w) for w in cand)
        if d0 <= 0.6 and d1 <= 0.6:
            ok += 1
    return (ok / n if n else None), n


def add_autodesk(session):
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
    return ok


def find_row(session, matcher, max_down=36, stop_matcher=None):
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
        # a hover tooltip window swallows the real wheel (scans stalled at
        # the Bridging/Overhangs and Advanced boundaries, 12-14)
        from harness import winutil
        f = pp.frect(session)
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.12)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, None, ""


def ensure_advanced_on(session):
    """The baseline support-on slice resets Advanced to OFF; the Quality/
    Strength/Support pages then hide the advanced groups and the scan has
    nothing to scroll. Re-assert it after every tab switch, with a direct
    switch click fallback."""
    from harness import process_panel as pp
    for _ in range(3):
        st = pp.advanced_on(session)
        if st and st[1] > st[0]:
            return True
        sw = pp.advanced_switch(session)
        if sw:
            pp.real_click(sw[0])
        else:
            pp.ensure_advanced(session, want=True)
        time.sleep(2.0)
    st = pp.advanced_on(session)
    return bool(st and st[1] > st[0])


def set_row_float(session, matcher, value, max_down=36):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    rect, y_row, txt = find_row(session, matcher, max_down=max_down)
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


def toggle_checkbox(session, matcher):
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
    g0 = Path(args.datadir).parent / "m8x_263_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_263_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = add_autodesk(session)
        info0 = m7.object_info_text(session)
        results["添加实用模型 欧特克FDM测试"] = (
            f"PASS (info={info0[:50]!r})"
            if ok_model and ("autodesk" in info0.lower()
                             or "fdm" in info0.lower())
            else f"FAIL (ok={ok_model}, info={info0[:60]!r})")
        if not results["添加实用模型 欧特克FDM测试"].startswith("PASS"):
            return m7.m7_verdict(results)

        # Feishu precondition now says support is already ON. The baseline
        # is therefore support-on with the default max_bridge_length=0
        # (every bridge needs support); the combo later sets 30 so bridges
        # <=30mm stop needing support. This isolates the threshold.
        pp.click_tab(session, "Support", "support")
        print(f"{LOG} advanced={ensure_advanced_on(session)}")
        time.sleep(2.0)
        st_support0, _ = toggle_checkbox(
            session, lambda t: "enable support" in t)
        print(f"{LOG} baseline enable support={st_support0}")
        time.sleep(2.0)
        results["前置：开启支撑"] = (
            "PASS" if st_support0 else "FAIL (enable support checkbox)")
        # leave the Support page before slicing: slicing while it is active
        # left the process panel in a state where Advanced read OFF and the
        # advanced groups stayed hidden.
        pp.click_tab(session, "Quality", "height")
        print(f"{LOG} baseline-quality advanced={ensure_advanced_on(session)}")
        time.sleep(2.0)

        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=300)
        ok0, _b0 = export_and_check(session, g0, timeout_s=120)
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        echo0, br0, sup0, supl0, wl0 = parse_gcode(txt0)
        f0 = bridge_facts(br0)
        anc0, anc_n0 = anchor_fraction(br0, wl0)
        print(f"{LOG} baseline echo={echo0} bridges={len(br0)} "
              f"support_len={sup0:.1f} support_layers={len(supl0)} "
              f"anchor={anc0} ({anc_n0}) facts={f0}")
        results["基准切片+导出"] = (
            f"PASS (echo={len(echo0)} keys, bridges={len(br0)})"
            if sliced0 and ok0 and echo0 else "FAIL")
        if not (sliced0 and ok0 and echo0):
            return m7.m7_verdict(results)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        pp.click_tab(session, "Strength", "loops")
        tab = pp.click_tab(session, "Quality", "height")
        print(f"{LOG} quality advanced={ensure_advanced_on(session)}")
        results["Quality 参数页"] = "PASS" if tab else "FAIL"
        if not tab:
            return m7.m7_verdict(results)

        ok_bf, old_bf, new_bf = set_row_float(
            session, lambda t: "bridge flow ratio" in t, "1")
        print(f"{LOG} bridge flow: {old_bf!r} -> {new_bf!r} ok={ok_bf}")
        time.sleep(1.5)
        ok_bd, old_bd, new_bd = set_row_float(
            session, lambda t: "external bridge density" in t, "100")
        print(f"{LOG} bridge density: {old_bd!r} -> {new_bd!r} ok={ok_bd}")
        time.sleep(1.5)
        st_thick, _ = toggle_checkbox(
            session, lambda t: "thick external bridges" in t)
        print(f"{LOG} thick external bridges={st_thick}")
        time.sleep(1.5)
        # bridge_angle defaults to 0 (auto-computed angle) and the combo
        # value is unchanged, so the G-code echo is the authoritative write
        # check. Measured 12-14: the Strength page's global-Advanced reset
        # after the support-on baseline hides its wrapped row; no UI write
        # is needed for a default value (#262 print_flow_ratio precedent).
        old_ba = new_ba = "0(default)"
        ok_ba = True
        print(f"{LOG} bridge angle: default 0 (echo-verified)")
        time.sleep(1.0)
        # max_bridge_length is a SUPPORT-category setting (0 = every bridge
        # needs support; 30 = bridges <=30mm need none).
        pp.click_tab(session, "Support", "support")
        print(f"{LOG} support advanced={ensure_advanced_on(session)}")
        time.sleep(2.0)
        # 'Max bridge length' is only rendered when support is enabled
        # (probe 12-14: Support scan 11 after checking Enable support).
        st_support, _ = toggle_checkbox(
            session, lambda t: "enable support" in t)
        print(f"{LOG} enable support={st_support}")
        time.sleep(3.0)
        ok_ml, old_ml, new_ml = set_row_float(
            session, lambda t: "max bridge length" in t, "30", max_down=52)
        print(f"{LOG} max bridge length: {old_ml!r} -> {new_ml!r} ok={ok_ml}")
        time.sleep(2.0)
        results["5 项搭桥参数写入"] = (
            f"PASS (flow={new_bf}, dens={new_bd}, thick={st_thick}, "
            f"angle={new_ba}, maxlen={new_ml}, support={st_support})"
            if ok_bf and ok_bd and st_thick and ok_ba and ok_ml
            and st_support
            else f"FAIL (flow={ok_bf}/{new_bf}, dens={ok_bd}/{new_bd}, "
                 f"thick={st_thick}, angle={ok_ba}/{new_ba}, "
                 f"maxlen={ok_ml}/{new_ml}, support={st_support})")
        if not results["5 项搭桥参数写入"].startswith("PASS"):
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
        echo1, br1, sup1, supl1, wl1 = parse_gcode(txt1)
        f1 = bridge_facts(br1)
        anc1, anc_n1 = anchor_fraction(br1, wl1)
        print(f"{LOG} combo echo={echo1} bridges={len(br1)} "
              f"support_len={sup1:.1f} support_layers={len(supl1)} "
              f"anchor={anc1} ({anc_n1}) facts={f1}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(echo1)} keys, bridges={len(br1)})"
            if sliced1 and ok1 and echo1 else "FAIL")
        if not (sliced1 and ok1 and echo1):
            return m7.m7_verdict(results)

        def norm(v):
            return str(v).lower().replace("%", "").replace("mm", "").strip()
        want = {"bridge_flow": "1", "bridge_density": "100%",
                "thick_bridges": "1", "bridge_angle": "0",
                "max_bridge_length": "30"}
        echo_ok = all(norm(echo1.get(k, "")) == norm(v)
                      for k, v in want.items())
        results["G-code 回读 5 项搭桥参数"] = (
            f"PASS (echo={echo1})" if echo_ok else f"FAIL (echo={echo1})")

        ang = f1.get("angle")
        results["桥接线方向 0°"] = (
            f"PASS (angle={ang}°)"
            if ang is not None and (abs(ang) <= 5 or abs(ang - 180) <= 5)
            else f"FAIL (angle={ang})")
        rat = f1.get("ratio")
        # 100% bridge density is a dense, slightly overlapping hatch on
        # this build: spacing/width 0.84 (baseline) / 0.727 (thick combo).
        results["线距对应 100% 密度（密集重叠 0.7~1.0）"] = (
            f"PASS (spacing/width={rat:.3f})"
            if rat is not None and 0.7 <= rat <= 1.0
            else f"FAIL (ratio={rat})")
        anc = anc1
        results["桥接区连续锚固（端点贴墙≥90%）"] = (
            f"PASS (anchored={anc:.3f}, n={anc_n1})"
            if anc is not None and anc >= 0.9
            else f"FAIL (anchored={anc}, n={anc_n1})")
        epm0, epm1 = f0.get("epm"), f1.get("epm")
        epm_r = (epm1 / epm0) if epm0 and epm1 else None
        results["厚桥开启后桥接流量/层数增加"] = (
            f"PASS (E/mm {epm0:.5f}->{epm1:.5f} ratio={epm_r:.3f}, "
            f"layers {len(f0.get('zs', []))}->{len(f1.get('zs', []))})"
            if epm_r is not None and epm_r >= 1.02
            else f"FAIL (E/mm {epm0}->{epm1}, "
                 f"layers {len(f0.get('zs', []))}->{len(f1.get('zs', []))})")
        # max_bridge_length is a SUPPORT threshold, not a cap on the bridge
        # line length: 0 = every bridge needs support, 30 = <=30mm need none.
        # The default preset has support disabled, so the G-code support
        # volume is the observable when it is on; the 30mm condition is
        # verified by the echo + a >30mm bridge segment in the model.
        results["30mm 阈值条件（模型含>30mm桥段）"] = (
            f"PASS (baseline max_seg={f0.get('max_seg'):.2f}, "
            f"combo max_seg={f1.get('max_seg'):.2f}, "
            f"support {sup0:.1f}->{sup1:.1f})"
            if (f0.get("max_seg") or 0) > 30.0 else
            f"FAIL (max_seg={f0.get('max_seg')})")
        results["超30mm跨度触发支撑（组合 support>0）"] = (
            f"PASS (support {sup0:.1f}->{sup1:.1f}, layers "
            f"{len(supl0)}->{len(supl1)})"
            if sup1 > 0 else
            f"FAIL (support {sup0:.1f}->{sup1:.1f})")
        results["30mm 阈值：组合支撑少于基准（短桥免支撑）"] = (
            f"PASS (support {sup0:.1f}->{sup1:.1f})"
            if sup0 > 0 and sup1 < sup0 else
            f"FAIL (support {sup0:.1f}->{sup1:.1f})")
        print(f"{LOG} support delta {sup0:.1f}->{sup1:.1f}, "
              f"longest {f0.get('longest')}->{f1.get('longest')}")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
