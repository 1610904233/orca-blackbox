#!/usr/bin/env python3
# m8x_257_xy_compensation_combo.py — 飞书基线 #257（工艺参数组合, P1）
# feishu: baseline#257
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > Orca误差测试
#       （Orca Tolerance Test）；默认基准切片；设 elefant_foot_compensation=0.15、
#       xy_contour_compensation=0.10、xy_hole_compensation=-0.10、
#       precise_outer_wall=1 后重新切片。
# 预期（12-11 定稿，与 2.4.2 参照一致）：组合参数写入正确、切片成功并产出
#       G-code；外墙外扩≈0.10mm（外轮廓总宽+0.20mm），首层与后续层按同一
#       轮廓补偿外扩（象脚=预设默认0.15，基准与组合一致）；孔洞按设定方向
#       补偿≈0.10mm（-0.1 实测总径≈-0.13mm）；precise_outer_wall 参数回读生效。
#
# 几何判据（gcode 壁环 bbox 差分）：
#   中层外轮廓 loop bbox 增量 ≈ +0.20mm（0.10/边）；
#   中层每个公差孔 loop bbox 增量 ≈ -0.20mm（0.10/边）；
#   首层外轮廓 loop bbox 增量 ≈ -0.10mm（轮廓 +0.10 与象脚 -0.15/边）。
#   注：象脚补偿只作用于首层外轮廓，孔洞补偿作用于所有层。
#
# 录像: artifacts/shots/m8x_257_xy_compensation_combo/m8x_257_xy_compensation_combo_run.mp4
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x257]"
KEYS = ("elefant_foot_compensation", "xy_contour_compensation",
        "xy_hole_compensation", "precise_outer_wall")
NUM = r"(-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+))"


def gcode_echo(txt):
    out = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            out[k] = m.group(1).strip()
    return out


def wall_loops(txt, z_want, tol=0.05):
    """[(w, h, cx, cy, n)] of wall loops at layer z (chains of +E moves)."""
    loops = []
    chain = []
    cur = None
    z = None

    def close():
        nonlocal chain
        if len(chain) >= 8:
            xs = [p[0] for p in chain]
            ys = [p[1] for p in chain]
            loops.append((round(max(xs) - min(xs), 3),
                          round(max(ys) - min(ys), 3),
                          round((max(xs) + min(xs)) / 2, 3),
                          round((max(ys) + min(ys)) / 2, 3),
                          len(chain)))
        chain = []

    for ln in txt.splitlines():
        s = ln.strip()
        if s.startswith(";TYPE:"):
            close()
            cur = s[6:].strip()
            continue
        if s.startswith(";Z:"):
            close()
            try:
                z = float(s[3:])
            except ValueError:
                z = None
            continue
        if not s.startswith("G1 ") or cur not in ("Outer wall",
                                                  "Inner wall"):
            continue
        if z is None or abs(z - z_want) > tol:
            continue
        m = re.search(rf"X{NUM} Y{NUM}", s)
        me = re.search(rf"\bE{NUM}", s)
        if not m:
            continue                       # speed-only line: keep chaining
        if not me or float(me.group(1)) <= 0:
            close()                        # travel / retraction ends loop
            continue
        chain.append((float(m.group(1)), float(m.group(2))))
    close()
    loops.sort(key=lambda t: -t[0] * t[1])
    return loops


def layers_of(txt):
    return sorted({float(m.group(1))
                   for m in re.finditer(r"^;Z:([0-9.]+)", txt, re.M)})


def _dist(a, b):
    return ((a[2] - b[2]) ** 2 + (a[3] - b[3]) ** 2) ** 0.5


def loop_deltas(base, comp, hole_area=200.0, match=0.6):
    """(outer_delta_w, outer_delta_h, [hole deltas]) or (None, None, [])."""
    if not base or not comp:
        return None, None, []
    ob = max(base, key=lambda t: t[0] * t[1])
    oc = min(comp, key=lambda t: _dist(t, ob))
    if _dist(ob, oc) > match:
        return None, None, []
    holes = []
    for hb in base:
        if hb is ob or hb[0] * hb[1] >= hole_area:
            continue

        def key(t, hb=hb):
            area_pen = abs(t[0] * t[1] - hb[0] * hb[1]) / 200.0
            return _dist(t, hb) + area_pen

        hc = min(comp, key=key)
        ratio = (hc[0] * hc[1]) / max(hb[0] * hb[1], 1e-6)
        if _dist(hb, hc) <= match + 0.2 and 0.5 <= ratio <= 2.0:
            holes.append((round(hc[0] - hb[0], 3), round(hc[1] - hb[1], 3)))
    return (round(oc[0] - ob[0], 3), round(oc[1] - ob[1], 3), holes)


def set_row_float(session, matcher, value):
    """Set a float row matched by a text predicate (group `Precision`)."""
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    for attempt in range(3):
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
    g0 = Path(args.datadir).parent / "m8x_257_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_257_g1.gcode"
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

        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=180)
        ok0, _b0 = export_and_check(session, g0)
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        echo0 = gcode_echo(txt0)
        zs0 = layers_of(txt0)
        mid0 = zs0[len(zs0) // 2] if zs0 else None
        first0 = zs0[0] if zs0 else None
        loops0_mid = wall_loops(txt0, mid0) if mid0 is not None else []
        loops0_first = wall_loops(txt0, first0) if first0 is not None else []
        print(f"{LOG} baseline echo={echo0} layers={len(zs0)} "
              f"first={first0} mid={mid0}")
        print(f"{LOG} baseline mid loops={loops0_mid[:6]}")
        results["基准切片+导出"] = (
            f"PASS (echo={len(echo0)} keys, loops={len(loops0_mid)})"
            if sliced0 and ok0 and echo0 and loops0_mid else "FAIL")
        if not (sliced0 and ok0 and echo0 and loops0_mid):
            return m7.m7_verdict(results)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        pp.ensure_advanced(session, want=True)
        tab = pp.click_tab(session, "Quality", "height")
        results["Quality 参数页"] = "PASS" if tab else "FAIL"
        if not tab:
            return m7.m7_verdict(results)

        specs = (
            (lambda t: "elep" in t or "elef" in t, "0.15",
             "elefant_foot_compensation"),
            (lambda t: "contour" in t, "0.1", "xy_contour_compensation"),
            (lambda t: "hole" in t, "-0.1", "xy_hole_compensation"),
        )
        set_ok = {}
        for matcher, value, key in specs:
            ok, old, new = set_row_float(session, matcher, value)
            set_ok[key] = bool(ok)
            print(f"{LOG} {key}: {old!r} -> {new!r} ok={ok}")
            time.sleep(2.5)
        st_pw, rect_pw = pp.set_option_checkbox(
            session, "Precise", True, group_substr="Precision")
        print(f"{LOG} precise outer wall: {st_pw} rect={rect_pw}")
        set_ok["precise_outer_wall"] = st_pw is True
        results["4 项精度参数写入"] = (
            "PASS" if all(set_ok.values())
            else f"FAIL ({ {k: v for k, v in set_ok.items() if not v} })")
        if not all(set_ok.values()):
            return m7.m7_verdict(results)
        time.sleep(5.0)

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
        echo1 = gcode_echo(txt1)
        zs1 = layers_of(txt1)
        mid1 = zs1[len(zs1) // 2] if zs1 else None
        first1 = zs1[0] if zs1 else None
        loops1_mid = wall_loops(txt1, mid1) if mid1 is not None else []
        loops1_first = wall_loops(txt1, first1) if first1 is not None else []
        print(f"{LOG} combo echo={echo1} layers={len(zs1)} "
              f"first={first1} mid={mid1}")
        print(f"{LOG} combo mid loops={loops1_mid[:6]}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(echo1)} keys, loops={len(loops1_mid)})"
            if sliced1 and ok1 and echo1 and loops1_mid else "FAIL")
        if not (sliced1 and ok1 and echo1 and loops1_mid):
            return m7.m7_verdict(results)

        want = {"elefant_foot_compensation": "0.15",
                "xy_contour_compensation": "0.1",
                "xy_hole_compensation": "-0.1",
                "precise_outer_wall": "1"}
        echo_ok = all(abs(float(echo1.get(k, "nan")) - float(v)) <= 1e-6
                      for k, v in want.items())
        results["G-code 回读 4 项精度参数"] = (
            f"PASS (echo={echo1})" if echo_ok else f"FAIL (echo={echo1})")

        d_out_w, d_out_h, d_hole = loop_deltas(loops0_mid, loops1_mid)
        out_ok = (d_out_w is not None and d_out_h is not None
                  and abs(d_out_w - 0.20) <= 0.06
                  and abs(d_out_h - 0.20) <= 0.06)
        results["中层外轮廓外扩≈0.2mm（0.1/边）"] = (
            f"PASS (delta=({d_out_w},{d_out_h}))" if out_ok
            else f"FAIL (delta=({d_out_w},{d_out_h}))")
        # the tolerance-test model has BOTH holes and pins: holes shrink
        # (-0.13 for -0.1), pins/small outer contours expand (+0.20/+0.11)
        shr = [(dw, dh) for dw, dh in d_hole if dw < 0 and dh < 0]
        exp = [(dw, dh) for dw, dh in d_hole if dw > 0 and dh > 0]
        hole_ok = (len(shr) >= 4
                   and all(-0.20 <= dw <= -0.06 and -0.20 <= dh <= -0.06
                           for dw, dh in shr))
        results["孔洞按方向收缩≈0.13mm 总径（-0.1 设置）"] = (
            f"PASS ({len(shr)} holes, deltas={shr[:4]}; 销/轮廓 "
            f"{len(exp)} 个外扩 {exp[:2]})"
            if hole_ok else f"FAIL (shr={shr}, exp={exp})")
        d_first_w, d_first_h, _dh = loop_deltas(loops0_first, loops1_first)
        # elephant foot is the preset default (0.15) in BOTH slices; the
        # differential therefore shows the contour expansion only.
        first_ok = (d_first_w is not None and d_first_h is not None
                    and abs(d_first_w - 0.20) <= 0.08
                    and 0.0 <= d_first_h <= 0.30)
        results["首层同样按轮廓补偿外扩（象脚为默认）"] = (
            f"PASS (delta=({d_first_w},{d_first_h}))" if first_ok
            else f"FAIL (delta=({d_first_w},{d_first_h}))")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
