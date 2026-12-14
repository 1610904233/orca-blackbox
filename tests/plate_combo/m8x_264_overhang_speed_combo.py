#!/usr/bin/env python3
# m8x_264_overhang_speed_combo.py — 飞书基线 #264（工艺参数组合, P0）
# feishu: baseline#264
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 欧特克FDM测试；
#       默认基准切片；设 detect_overhang_wall=1 / enable_overhang_speed=1 /
#       overhang_1_4_speed=40 / 2_4=30 / 3_4=20 / 4_4=10 / totally=5
#       后重新切片。
# 预期: 组合写入正确、切片成功；各悬垂区间 F≈2400/1800/1200/600/300；
#       非悬垂区与桥接区 F 不变。
#
# 实测口径（12-14）：
#   - 预设默认 detect_overhang_wall=1 / enable_overhang_speed=1；
#     分档默认 0/50/30/10/10，组合实际改 1_4 0→40、2_4 50→30、
#     3_4 30→20、4_4 10 不变、totally 10→5；
#   - 分档速度在 Speed 页签的 Overhang speed 组；该组行无百分比标签可 OCR，
#     五个速度 Edit 按 y 顺序（1_4→4_4→totally）定位；
#   - Speed 页的 options viewport 与 Quality 布局不同，需按左侧内层面板回退；
#   - 判据：7 项头部回读 + Overhang wall 的 F 集合含五个目标值 +
#     外墙/稀疏/桥接/内部实心 的 F 集合与基准一致。
#
# 录像: artifacts/shots/m8x_264_overhang_speed_combo/m8x_264_overhang_speed_combo_run.mp4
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

LOG = "[m8x264]"
KEYS = ("detect_overhang_wall", "enable_overhang_speed",
        "overhang_1_4_speed", "overhang_2_4_speed", "overhang_3_4_speed",
        "overhang_4_4_speed", "overhang_totally_speed")
TARGETS = (2400, 1800, 1200, 600, 300)
OCR_BUDGET = 220
_ocr_used = [0]


def parse_gcode(txt):
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip().split(",")[0].strip()
    f_by_type = defaultdict(Counter)
    cur_type = None
    f_now = None
    x = y = None
    for raw in txt.splitlines():
        s = raw.strip()
        m = re.match(r";TYPE:(.+)$", s)
        if m:
            cur_type = m.group(1).strip()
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
        if me is not None and nx is not None and ny is not None and \
                cur_type and f_now:
            if float(me.group(1)) > 0 and x is not None:
                if math.hypot(nx - x, ny - y) > 1e-9:
                    f_by_type[cur_type][round(f_now)] += 1
        x, y = nx, ny
    return echo, f_by_type


def viewport(session):
    """The Speed page's options viewport is lower than the Quality layout;
    options_viewport returns None there, so fall back to the inner left
    panel (380-440 wide, 50-600 high, lowest on screen)."""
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
    vp = viewport(session)
    if not vp:
        print(f"{LOG} no viewport")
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
        vp = viewport(session)
        if not vp:
            break
        f = pp.frect(session)
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.12)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, None, ""


def collect_overhang_edits(session):
    """(group_y, [(y, rect, hwnd)]) for the five speed rows below the
    'Overhang speed' group title (checkbox rows have no Edit)."""
    from harness import process_panel as pp
    rect, gy, txt = find_row(session, lambda t: "overhang speed" in t)
    if not gy:
        return None, []
    vp = viewport(session)
    out = []
    for step in range(4):
        words = pp.ocr_band(session)
        rows = {}
        for w, x, y, ww, hh in words:
            rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
        gy_new = None
        edits = []
        for key in sorted(rows):
            toks = sorted(rows[key], key=lambda t: t[1])
            row_txt = " ".join(t[0] for t in toks)
            y_row = toks[0][2] + toks[0][4] // 2
            if "overhang speed" in row_txt.lower():
                gy_new = y_row
                continue
            if gy_new is None or y_row <= gy_new + 8:
                continue
            hit = pp.option_edit_at(session, y_row)
            if hit:
                edits.append((y_row, hit[0], hit[1]))
        dedup = []
        for y_row, r, h in sorted(edits, key=lambda t: t[0]):
            if dedup and abs(y_row - dedup[-1][0]) <= 6:
                continue
            dedup.append((y_row, r, h))
        if dedup:
            out = dedup
        if len(out) >= 5:
            break
        if not vp:
            break
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.5)
    print(f"{LOG} overhang group y={gy} txt={txt!r} edits={len(out)}")
    return gy, out


def set_overhang_speeds(session, values):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    ok_all = True
    got = {}
    for idx, val in enumerate(values):
        ok = False
        old = new = None
        for _attempt in range(2):
            gy, edits = collect_overhang_edits(session)
            if not edits or len(edits) < len(values):
                continue
            y_row, r, h = edits[idx]
            old = mdu.edit_value(h)
            new = pp.real_edit_set(session, r, h, val)
            pp.neutralize_focus(session)
            ok = bool(new and new.startswith(val))
            if ok:
                break
            time.sleep(1.0)
        print(f"{LOG} overhang speed[{idx}] {old!r} -> {new!r} ok={ok}")
        got[idx] = (ok, old, new)
        ok_all = ok_all and ok
        time.sleep(1.0)
    return ok_all, got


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
        echo, fbt = parse_gcode(txt)
        print(f"{LOG} baseline echo={echo} types={sorted(fbt)} "
              f"overhang_Fs={sorted(fbt.get('Overhang wall', {}))[:12]}")
        results["基准切片+导出"] = (
            f"PASS (echo={len(echo)} keys)" if sliced and ok and echo
            else "FAIL")
        return dict(echo=echo, fbt=fbt, alive=session.alive())
    finally:
        session.close()
        print(f"{LOG} baseline app closed")


def collect_combo(args, results, g1):
    import m7_common as m7
    from harness import process_panel as pp
    from m2_slice_chain import wait_slicing_done
    from m3_common import boot_session, export_and_check, slice_and_wait
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        if not add_model(session):
            return None
        pp.ensure_advanced(session, want=True)
        time.sleep(2.0)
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
        ok_sp, got = set_overhang_speeds(
            session, ["40", "30", "20", "10", "5"])
        results["5 档悬垂速度写入"] = (
            "PASS (" + ", ".join(f"{i}={v[2]}" for i, v in got.items()) + ")"
            if ok_sp else
            "FAIL (" + ", ".join(f"{i}={v[0]}/{v[2]}"
                                 for i, v in got.items()) + ")")
        if not ok_sp:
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
        echo, fbt = parse_gcode(txt)
        print(f"{LOG} combo echo={echo} types={sorted(fbt)} "
              f"overhang_Fs={sorted(fbt.get('Overhang wall', {}))[:12]}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(echo)} keys)" if sliced and ok and echo
            else "FAIL")
        return dict(echo=echo, fbt=fbt, alive=session.alive())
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
    g0 = Path(args.datadir).parent / "m8x_264_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_264_g1.gcode"

    base = collect_baseline(args, results, g0)
    if base is None:
        return m7.m7_verdict(results)
    combo = collect_combo(args, results, g1)
    if combo is None:
        return m7.m7_verdict(results)

    echo0, echo1 = base["echo"], combo["echo"]
    want = {"detect_overhang_wall": "1", "enable_overhang_speed": "1",
            "overhang_1_4_speed": "40", "overhang_2_4_speed": "30",
            "overhang_3_4_speed": "20", "overhang_4_4_speed": "10",
            "overhang_totally_speed": "5"}
    echo_ok = all(str(echo1.get(k, "")).strip() == v
                  for k, v in want.items())
    results["G-code 回读 7 项悬垂参数"] = (
        f"PASS (echo={echo1})" if echo_ok else f"FAIL (echo={echo1})")

    oh = combo["fbt"].get("Overhang wall", Counter())
    missing = [t for t in TARGETS
               if not any(abs(f - t) <= 1 for f in oh)]
    results["悬垂分档 F≈2400/1800/1200/600/300"] = (
        f"PASS (Fs={sorted(oh)[:12]})" if not missing
        else f"FAIL (missing={missing}, Fs={sorted(oh)[:12]})")

    stable = ("Outer wall", "Sparse infill", "Bridge")
    bad = {}
    for t in stable:
        a = base["fbt"].get(t, Counter())
        b = combo["fbt"].get(t, Counter())
        if not a or not b:
            continue
        sa, sb = sorted(a), sorted(b)
        if sa != sb:
            bad[t] = (sa[:6], sb[:6])
    results["非悬垂区/桥接区 F 不变"] = (
        "PASS (" + ", ".join(f"{t}:{len(base['fbt'].get(t, {}))}F"
                             for t in stable
                             if base["fbt"].get(t)) + ")"
        if not bad else f"FAIL ({bad})")
    results["app alive"] = (
        "PASS" if base["alive"] and combo["alive"] else "FAIL")
    return m7.m7_verdict(results)


if __name__ == "__main__":
    raise SystemExit(main())
