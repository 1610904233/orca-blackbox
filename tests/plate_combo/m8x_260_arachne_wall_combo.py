#!/usr/bin/env python3
# m8x_260_arachne_wall_combo.py — 飞书基线 #260（工艺参数组合, P0）
# feishu: baseline#260
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加标准模型 > 文字浮雕；
#       默认基准切片；设 wall_generator=arachne / min_bead_width=85% /
#       min_feature_size=25% / wall_distribution_count=3 /
#       wall_transition_angle=10 / wall_transition_length=100% /
#       wall_transition_filter_deviation=25% 后重新切片。
# 预期: 组合写入正确、切片成功；薄壁与变宽度墙由 Arachne 重算、外轮廓连续；
#       墙线按分布数过渡、无 0 宽线，外轮廓和总墙数不异常。
#
# 实测口径（12-11）：
#   - 模型 = Add Primitive > Text（对象名 'Embossed text'，默认文字
#     "snapmaker"，61.95×7.31×1mm），无输入对话框；
#   - Arachne 数值行只在 wall_generator=arachne 后渲染，必须先切组合再设值；
#   - 预设默认已有 5/6 个值（仅 distribution_count=1 与 generator 变化）；
#   - 组合行贴近视口底边时 popup 只剩 46px，第二行 'Arachne' 被裁切、
#     点击不提交；先向下滚 3 档把该行抬起，再开 popup（实测修复）；
#   - 长标签换行："Wall transitioning threshold / angle" 与
#     "Wall transitioning filter / margin" 需按首行短语匹配；
#   - G-code 每段挤出前有 ';WIDTH:<mm>'：用它量变宽度与 0 宽线；
#   - 实测：墙宽唯一值 3→234、最小 0.42→0.349mm（无 0 宽）；
#     闭合链 90→95、外轮廓总长比 0.982、Arachne 每层切出 6 条开放段
#     （0.3~1.1mm，属变宽度过渡），墙段 3248→3671。
#
# 录像: artifacts/shots/m8x_260_arachne_wall_combo/m8x_260_arachne_wall_combo_run.mp4
import math
import re
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x260]"
# Hard guard: the failed-path scans (6 specs x 2 attempts x 32 notches) drove
# the guest into VMEM exhaustion twice (tesseract crash -> DWM -> logoff).
# A successful run needs ~150 OCR passes; cap at 170 and fail fast.
OCR_BUDGET = 170
_ocr_used = [0]
KEYS = ("wall_generator", "min_bead_width", "min_feature_size",
        "wall_distribution_count", "wall_transition_angle",
        "wall_transition_length", "wall_transition_filter_deviation")


def _after_wall_gen(t):
    """Sentinel: the Walls and surfaces group follows the Wall generator
    group (the Arachne rows live inside the latter)."""
    return "walls and surfaces" in t


def parse_gcode(txt):
    """Header echoes + {z: [segments]} with ;WIDTH, ;TYPE, F and relative E."""
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    layers = {}
    cur_z = 0.0
    cur_type = None
    cur_width = None
    f_now = None
    x = y = None
    for raw in txt.splitlines():
        s = raw.strip()
        m = re.match(r";TYPE:(.+)$", s)
        if m:
            cur_type = m.group(1).strip()
            continue
        m = re.match(r";WIDTH:([0-9.]+)", s)
        if m:
            cur_width = float(m.group(1))
            continue
        m = re.match(r";Z:([0-9.]+)", s)
        if m:
            cur_z = float(m.group(1))
            layers.setdefault(cur_z, [])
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
        if me is not None and nx is not None and ny is not None:
            e = float(me.group(1))
            if e > 0:
                seg = dict(x0=x, y0=y, x=nx, y=ny, e=e, f=f_now,
                           t=cur_type, w=cur_width,
                           l=math.hypot(nx - x, ny - y)
                           if x is not None else 0.0)
                layers.setdefault(cur_z, []).append(seg)
        x, y = nx, ny
    return echo, layers


def wall_stats(layers):
    """Per-layer wall width/count stats + outer-wall closed chains."""
    widths = []
    outer_widths = []
    inner_widths = []
    wall_segs = 0
    outer_len = 0.0
    closed = 0
    per_layer_counts = {}
    chain_counts = {}
    chain_closure = []
    for z, segs in layers.items():
        walls = [s for s in segs
                 if s["t"] in ("Outer wall", "Inner wall") and s["w"]]
        per_layer_counts[z] = len(walls)
        wall_segs += len(walls)
        outer_len += sum(s["l"] for s in segs
                         if s["t"] == "Outer wall" and s["w"])
        for s in walls:
            widths.append(s["w"])
            if s["t"] == "Outer wall":
                outer_widths.append(s["w"])
            else:
                inner_widths.append(s["w"])
        # outer-wall chains: consecutive extrusion segments whose endpoints
        # touch (travels split chains)
        chains = []
        cur = None
        for s in segs:
            if s["t"] != "Outer wall" or not s["w"]:
                cur = None
                continue
            if cur is not None:
                px, py = cur[-1]["x"], cur[-1]["y"]
                if math.hypot(s["x0"] - px, s["y0"] - py) <= 0.05:
                    cur.append(s)
                    continue
            cur = [s]
            chains.append(cur)
        chain_counts[z] = len(chains)
        for c in chains:
            if len(c) < 2:
                continue
            gap = math.hypot(c[-1]["x"] - c[0]["x0"],
                             c[-1]["y"] - c[0]["y0"])
            length = sum(s["l"] for s in c)
            if length >= 0.5:
                chain_closure.append((z, length, gap))
                if gap <= 0.1:
                    closed += 1
    return dict(widths=widths, outer=outer_widths, inner=inner_widths,
                wall_segs=wall_segs, outer_len=outer_len, closed=closed,
                per_layer=per_layer_counts, chains=chain_counts,
                closure=chain_closure)


def add_text(session):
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
    ok = m7.click_menu_row(session, shwnd, shmenu, "Text") is not None
    m7.dismiss_menus(session)
    time.sleep(2.5)
    return ok


def find_row(session, matcher, max_down=26, stop_matcher=None):
    """OCR row hunt from the top of the options viewport (see #259)."""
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
            print(f"{LOG} OCR budget exceeded ({_ocr_used[0]}/{OCR_BUDGET})"
                  f" — aborting scan")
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
            print(f"{LOG} scan[{i}] stop sentinel at top: "
                  f"{row_texts[0][:80]!r}")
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


def find_row_in_band(session, matcher):
    """One OCR pass over the CURRENT band (no reset/scroll) — used after
    deliberately scrolling a row up from the viewport bottom."""
    from harness import process_panel as pp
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
    return None, None, ""


def set_combo_at_row(session, y_row, target, rect=None, log=LOG):
    """Open the painted combo at the row and click the popup row whose
    consecutive OCR words equal `target` (measured 12-11, see #259)."""
    import ctypes
    import numpy as np
    from harness import export_util, mix_dialog_util as mdu, winutil
    from harness import process_panel as pp
    h = None
    cur = ""
    if rect is not None:
        f = pp.frect(session)
        sx = f[0] + max(rect[0] + 180, rect[2] - 30)
        sy = f[1] + y_row
        h = winutil.window_from_screen_point(sx, sy)
        print(f"{log} value point ({sx},{sy}) hwnd={h}")
        if h and h != session.hwnd:
            buf = ctypes.create_unicode_buffer(256)
            winutil.user32.GetWindowTextW(h, buf, 256)
            cur = buf.value
        else:
            h = None
    if h:
        r = winutil.window_rect(h)
    else:
        hit = pp.option_combo_at(session, y_row)
        print(f"{log} fallback option_combo_at: {hit}")
        if not hit:
            return False, False
        r, h, cur = hit
    print(f"{log} combo hwnd=0x{h:x} rect={r} text={cur!r}")
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    winutil.msg_click_screen(cx, cy, session.hwnd)
    popup = None
    for _ in range(20):
        popup = export_util.wait_popup(session.pid, timeout_s=0.5)
        if popup:
            break
    print(f"{log} popup: {popup}")
    if not popup:
        return True, False
    pr, ph = popup[2], popup[3]
    time.sleep(0.8)
    words = []
    for _attempt in range(3):
        w, hgt, bgra = winutil.capture_window(ph)
        img = np.frombuffer(bgra, np.uint8).reshape(hgt, w, 4)[:, :, :3]
        words = mdu.ocr_words_img(img, scale=3)
        if words:
            break
        time.sleep(0.6)
    print(f"{log} popup rows: "
          f"{' | '.join(t for t, *_ in words)[:160]!r}")
    texts = [t.lower() for t, *_ in words]
    tw = target.lower().split()
    n = len(tw)
    for i in range(len(texts) - n + 1):
        if texts[i:i + n] != tw:
            continue
        toks = words[i:i + n]
        cys = [t[2] + t[4] / 2.0 for t in toks]
        if max(cys) - min(cys) > 14:
            continue
        x0 = min(t[1] for t in toks)
        x1 = max(t[1] + t[3] for t in toks)
        cy = int(sum(cys) / len(cys))
        # REAL click: a message click on this 2-row menu was accepted
        # without selecting (measured 18:0x, value stayed Classic).
        winutil.real_click_screen(pr[0] + (x0 + x1) // 2, pr[1] + cy)
        print(f"{log} popup click {target!r} at "
              f"({(x0 + x1) // 2},{cy})")
        time.sleep(1.5)
        return True, True
    print(f"{log} popup target {target!r} not found")
    return True, False


def click_process_title(session):
    """Move focus off the combo WITHOUT ESC: neutralize_focus's ESC cancels
    an in-flight combo commit (measured 12-11: Arachne reverted to Classic).
    A click on the Process title is enough to release the wheel/keys."""
    from harness import process_panel as pp
    py = pp.process_row_y(session)
    for t, c, r, h, lx, ly in pp.kids(session):
        if c == "Static" and t.strip() == "Process"                 and pp.user32.IsWindowVisible(h)                 and (py is None or abs(ly - py) <= 25):
            pp.real_click(r)
            return True
    return False


def set_wall_generator(session):
    """Select wall_generator=Arachne and verify the painted value; one
    retry. Each commit gets a long settle + tab round-trip before the next
    wheel interaction (PITFALLS 17.9)."""
    from harness import process_panel as pp
    matcher = (lambda t: "wall generator" in t
               and ("classic" in t or "arachne" in t))
    for attempt in range(2):
        rect, y, txt = find_row(session, matcher,
                                stop_matcher=_after_wall_gen)
        print(f"{LOG} wall generator row attempt{attempt}: {txt!r} "
              f"rect={rect} y={y}")
        if y and "arachne" in txt.lower():
            return True, txt
        # A combo row at the viewport bottom opens a popup that is clipped
        # to ~46px: the second row ('Arachne') is cut off and its click does
        # not commit (measured 12-11, popup image). Scroll DOWN so the row
        # moves up and the popup has full room below it.
        band = pp.view_band(session)
        if y and band and y > band[1] - 90:
            vp = pp.options_viewport(session)
            if vp:
                pp.wheel_viewport(session, vp, 3, delta=-120)
                time.sleep(1.0)
                rect, y, txt = find_row_in_band(session, matcher)
                print(f"{LOG} lifted row: {txt!r} rect={rect} y={y} "
                      f"band={pp.view_band(session)}")
        opened, clicked = (set_combo_at_row(session, y, "Arachne",
                                            rect=rect)
                           if y else (False, False))
        print(f"{LOG} wall generator -> Arachne attempt{attempt}: "
              f"opened={opened} clicked={clicked}")
        if not (rect and opened and clicked):
            continue
        time.sleep(3.0)
        click_process_title(session)
        time.sleep(8.0)
        pp.click_tab(session, "Strength", "loops")
        pp.click_tab(session, "Quality", "height")
        time.sleep(2.0)
    rect, y, txt = find_row(session, matcher, stop_matcher=_after_wall_gen)
    print(f"{LOG} wall generator final: {txt!r}")
    return bool(txt and "arachne" in txt.lower()), txt


def set_row_float(session, matcher, value, stop_matcher=None):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    for _attempt in range(1):
        rect, y_row, txt = find_row(session, matcher,
                                    stop_matcher=stop_matcher)
        print(f"{LOG} row match {txt!r} rect={rect} y={y_row}")
        if not y_row:
            continue
        hit = pp.option_edit_at(session, y_row)
        if not hit:
            # wrapped label: the first OCR line sits above the Edit center
            for dy in (10, -10):
                hit = pp.option_edit_at(session, y_row + dy)
                if hit:
                    print(f"{LOG} edit via y+{dy}")
                    break
        if not hit:
            continue
        r, h = hit
        old = mdu.edit_value(h)
        new = pp.real_edit_set(session, r, h, value)
        pp.neutralize_focus(session)
        return bool(new and new.startswith(value)), old, new
    return False, None, None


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
    g0 = Path(args.datadir).parent / "m8x_260_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_260_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = add_text(session)
        info0 = m7.object_info_text(session)
        results["添加标准模型 文字浮雕"] = (
            f"PASS (info={info0[:50]!r})"
            if ok_model and ("embossed" in info0.lower()
                             or "text" in info0.lower())
            else f"FAIL (ok={ok_model}, info={info0[:60]!r})")
        if not results["添加标准模型 文字浮雕"].startswith("PASS"):
            return m7.m7_verdict(results)

        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=180)
        ok0, _b0 = export_and_check(session, g0)
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        echo0, lay0 = parse_gcode(txt0)
        ws0 = wall_stats(lay0)
        print(f"{LOG} baseline echo={echo0} layers={len(lay0)} "
              f"wall_segs={ws0['wall_segs']} widths={len(set(ws0['widths']))}")
        print(f"{LOG} baseline wall width min/max="
              f"{min(ws0['widths']) if ws0['widths'] else None}/"
              f"{max(ws0['widths']) if ws0['widths'] else None} "
              f"chains={ws0['chains']}")
        results["基准切片+导出"] = (
            f"PASS (echo={len(echo0)} keys, layers={len(lay0)}, "
            f"wall_segs={ws0['wall_segs']})"
            if sliced0 and ok0 and echo0 and lay0 else "FAIL")
        if not (sliced0 and ok0 and echo0 and lay0):
            return m7.m7_verdict(results)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        pp.ensure_advanced(session, want=True)
        tab = pp.click_tab(session, "Quality", "height")
        results["Quality 参数页"] = "PASS" if tab else "FAIL"
        if not tab:
            return m7.m7_verdict(results)

        # wall_generator first: the Arachne rows are not rendered under
        # Classic. Commit rebuilds the page -> long settle + tab round-trip
        # before any further wheel interaction (PITFALLS 17.9 / #259).
        ok_wg, wg_txt = set_wall_generator(session)
        print(f"{LOG} wall generator committed: {ok_wg} ({wg_txt!r}) "
              f"alive={session.alive()}")
        results["wall_generator=arachne 写入"] = (
            f"PASS (row={wg_txt!r})" if ok_wg
            else f"FAIL (row={wg_txt!r})")
        if not ok_wg:
            return m7.m7_verdict(results)

        specs = [
            ("min_bead_width", lambda t: "minimum wall width" in t, "85"),
            ("min_feature_size", lambda t: "minimum feature size" in t, "25"),
            ("wall_distribution_count",
             lambda t: "wall distribution count" in t, "3"),
            ("wall_transition_angle",
             lambda t: "transitioning threshold" in t, "10"),
            ("wall_transition_length",
             lambda t: "transition length" in t, "100"),
            ("wall_transition_filter_deviation",
             lambda t: "transitioning filter" in t, "25"),
        ]
        vals = {}
        ok_all = True
        for key, matcher, val in specs:
            ok, old, new = set_row_float(session, matcher, val,
                                         stop_matcher=_after_wall_gen)
            print(f"{LOG} {key}: {old!r} -> {new!r} ok={ok}")
            vals[key] = (ok, old, new)
            ok_all = ok_all and ok
            if not ok:
                print(f"{LOG} {key} not found — aborting remaining rows")
                break
            time.sleep(2.0)
        time.sleep(3.0)
        results["6 项 Arachne 数值写入"] = (
            "PASS (" + ", ".join(f"{k}={v[2]}" for k, v in vals.items()) + ")"
            if ok_all else
            "FAIL (" + ", ".join(f"{k}={v[0]}/{v[2]}"
                                 for k, v in vals.items()) + ")")
        if not results["6 项 Arachne 数值写入"].startswith("PASS"):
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
        echo1, lay1 = parse_gcode(txt1)
        ws1 = wall_stats(lay1)
        print(f"{LOG} combo echo={echo1} layers={len(lay1)} "
              f"wall_segs={ws1['wall_segs']} widths={len(set(ws1['widths']))}")
        print(f"{LOG} combo wall width min/max="
              f"{min(ws1['widths']) if ws1['widths'] else None}/"
              f"{max(ws1['widths']) if ws1['widths'] else None} "
              f"chains={ws1['chains']}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(echo1)} keys, layers={len(lay1)}, "
            f"wall_segs={ws1['wall_segs']})"
            if sliced1 and ok1 and echo1 and lay1 else "FAIL")
        if not (sliced1 and ok1 and echo1 and lay1):
            return m7.m7_verdict(results)

        want = {"wall_generator": "arachne", "min_bead_width": "85%",
                "min_feature_size": "25%", "wall_distribution_count": "3",
                "wall_transition_angle": "10",
                "wall_transition_length": "100%",
                "wall_transition_filter_deviation": "25%"}
        echo_ok = all(echo1.get(k, "").lower() == v for k, v in want.items())
        results["G-code 回读 7 项 Arachne 参数"] = (
            f"PASS (echo={echo1})" if echo_ok else f"FAIL (echo={echo1})")

        zero = [w for w in ws1["widths"] if w <= 1e-6]
        results["无 0 宽墙线"] = (
            f"PASS (widths={len(ws1['widths'])}, min="
            f"{min(ws1['widths']) if ws1['widths'] else None})"
            if ws1["widths"] and not zero else f"FAIL (zero={len(zero)})")

        base_u = len(set(round(w, 3) for w in ws0["widths"]))
        combo_u = len(set(round(w, 3) for w in ws1["widths"]))
        base_min = min(ws0["widths"]) if ws0["widths"] else None
        combo_min = min(ws1["widths"]) if ws1["widths"] else None
        results["Arachne 变宽度墙生效"] = (
            f"PASS (unique {base_u}->{combo_u}, min {base_min}->{combo_min})"
            if combo_u > base_u and combo_min is not None and base_min
            and combo_min < base_min - 1e-3
            else f"FAIL (unique {base_u}->{combo_u}, "
                 f"min {base_min}->{combo_min})")

        # Arachne splits some outer-wall chains into open segments at
        # variable-width transitions (measured 12-11: 6 open chains/layer),
        # while the CONTOUR is preserved: total outer-wall length matches
        # the Classic baseline (1547 vs 1575 = 0.982) and the closed-chain
        # count does not drop (95 vs 90). Gate on those two facts.
        n_chains = sum(ws1["chains"].values())
        n_chains0 = sum(ws0["chains"].values())
        len_ratio = (ws1["outer_len"] / ws0["outer_len"]
                     if ws0["outer_len"] else None)
        closed_ok = (ws1["closed"] >= 0.9 * ws0["closed"]
                     and ws0["closed"] > 0)
        len_ok = len_ratio is not None and 0.9 <= len_ratio <= 1.1
        open_n = sum(1 for _z, _l, g in ws1["closure"] if g > 0.1)
        results["外轮廓连续（长度/闭合链对照基线）"] = (
            f"PASS (closed {ws0['closed']}->{ws1['closed']}, "
            f"outer_len ratio={len_ratio:.3f}, split_open={open_n})"
            if closed_ok and len_ok
            else f"FAIL (closed {ws0['closed']}->{ws1['closed']}, "
                 f"len_ratio={len_ratio}, open={open_n})")
        results["外轮廓链数不异常（对照基线）"] = (
            f"PASS (baseline={n_chains0}, combo={n_chains})"
            if n_chains0 and 0.5 * n_chains0 <= n_chains <= 2.0 * n_chains0
            else f"FAIL (baseline={n_chains0}, combo={n_chains})")
        results["总墙数不异常（对照基线）"] = (
            f"PASS (baseline={ws0['wall_segs']}, combo={ws1['wall_segs']})"
            if ws1["wall_segs"] > 0
            and 0.5 * ws0["wall_segs"] <= ws1["wall_segs"] <= 5.0 * ws0["wall_segs"]
            else f"FAIL (baseline={ws0['wall_segs']}, "
                 f"combo={ws1['wall_segs']})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
