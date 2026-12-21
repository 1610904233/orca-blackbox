#!/usr/bin/env python3
# m8x_290_skirt_draft_shield_combo.py — 飞书基线 #290（工艺参数组合, P0）
# feishu: baseline#290
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 小船；
#       默认基准切片；设 skirt_loops=3 / skirt_height=2 /
#       skirt_distance=5mm / draft_shield=enabled 后重新切片。
# 预期（2.4.2 参照 290.gcode 已核对：skirt_loops=3 / skirt_height=2 /
#       skirt_distance=5 / draft_shield=enabled；Skirt 全程 240 层、
#       每层 3 圈、内圈距模型约 5.4mm）:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、开启风挡后裙边/风挡为3圈、距模型5mm，并全程包围模型
#          （240层；skirt_height=2写入但被风挡覆盖）。
#       3、模型本体路径和外形不变。
#
# 实测口径（12-21，最新包 orca250_1215_adb6e40，与用户 2.4.2 参考
#           290.gcode 的 Skirt 层数/圈数/包围盒一致）：
#   - Others 页：Skirt distance 与 Draft shield 需 Advanced 开启才显示；
#     Skirt loops/Skirt height/Skirt distance 为浮点 Edit（0->3 / 1->2 /
#     2->5），Draft shield 为自绘下拉 Disabled/Enabled（选 Enabled）；
#   - 基准 echo：skirt_loops=0 / skirt_height=1 / skirt_distance=2 /
#     draft_shield=disabled；无 Skirt 类型；used=[1]；240 层；
#   - 组合 echo：skirt_loops=3 / skirt_height=2 / skirt_distance=5 /
#     draft_shield=enabled / skirt_type=combined；切片成功；
#   - 几何：TYPE:Skirt 覆盖全部 240 层，每层 3 条同心闭合轮廓
#     （layer0 长度约 191.6/188.8/186.0mm）；模型本体 bbox
#     约 (105.71,165.29,120.71,151.29)，最内圈与模型四边间距
#     约 5.43/5.43/5.43/5.40mm（distance=5mm + 线宽偏移）；
#   - 模型主体：Outer/Inner wall、Top/Bottom surface、Gap infill、Bridge、
#     Internal Bridge、Sparse infill 长度与基线一致（±1mm），bbox 不变；
#     Internal solid infill 存在轻微切片波动（约 +219mm，<2%）。
#
# 录像: artifacts/shots/m8x_290_skirt_draft_shield_combo/m8x_290_skirt_draft_shield_combo_run.mp4
import math
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x290]"
KEYS = ("skirt_loops", "skirt_height", "skirt_distance", "draft_shield",
        "skirt_type", "skirt_speed", "skirt_start_angle",
        "skirt_minimum_extrusion_length", "brim_width", "brim_type",
        "brim_object_gap", "layer_height", "enable_prime_tower",
        "print_settings_id", "filament_settings_id", "filament_type",
        "different_settings_to_system")
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")


def first_val(v):
    return str(v or "").split(",")[0].strip()


def rows_now(session):
    from harness import process_panel as pp
    words = pp.ocr_band(session)
    items = sorted(words, key=lambda q: q[2] + q[4] / 2)
    groups = []
    for w, x, y, ww, hh in items:
        cy = y + hh / 2
        if groups and abs(cy - groups[-1][0]) <= 9:
            groups[-1][1].append((w, x, y, ww, hh))
            toks = groups[-1][1]
            groups[-1][0] = sum(t[2] + t[4] / 2 for t in toks) / len(toks)
        else:
            groups.append([cy, [(w, x, y, ww, hh)]])
    out = []
    for cy, v in groups:
        toks = sorted(v, key=lambda q: q[1])
        out.append((int(cy), " ".join(t[0] for t in toks)))
    return out


def find_row(session, matcher, max_down=45, reset=True):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        return None, ""
    if reset:
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
    f = pp.frect(session)
    for _ in range(max_down):
        for y, txt in rows_now(session):
            if matcher(txt.lower()):
                return y, txt
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, ""


def find_row_mid(session, matcher, target_y=890):
    from harness import process_panel as pp, winutil
    y, txt = find_row(session, matcher, reset=True)
    f = pp.frect(session)
    for _ in range(14):
        if y is None or y <= target_y:
            break
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
        hit = None
        for yy, t in rows_now(session):
            if matcher(t.lower()):
                hit = (yy, t)
                break
        if hit:
            y, txt = hit
        else:
            break
    return y, txt


def row_controls(session, y_row, tol=16):
    from harness import process_panel as pp, winutil
    f = pp.frect(session)
    out = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if not winutil.user32.IsWindowVisible(h):
            continue
        cy = (r[1] + r[3]) / 2 - f[1]
        if abs(cy - y_row) <= tol and (r[2] - r[0]) > 4:
            out.append({"text": t.strip(), "cls": c, "lx": lx, "ly": ly,
                        "w": r[2] - r[0], "h": r[3] - r[1],
                        "rect": r, "hwnd": h})
    out.sort(key=lambda z: z["lx"])
    return out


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


def click_rect(rect):
    from harness import winutil
    x, y = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
    winutil.user32.SetCursorPos(x, y)
    time.sleep(0.2)
    winutil.real_click_screen(x, y)
    time.sleep(0.8)


def click_process_title(session):
    from harness import process_panel as pp, winutil
    py = pp.process_row_y(session)
    for t, c, r, h, lx, ly in pp.kids(session):
        if c == "Static" and t.strip() == "Process" \
                and winutil.user32.IsWindowVisible(h) \
                and (py is None or abs(ly - py) <= 25):
            pp.real_click(r)
            return True
    return False


def enable_advanced(session):
    from harness import process_panel as pp, winutil
    st = pp.advanced_on(session)
    sw = pp.advanced_switch(session)
    print(f"{LOG} advanced switch={sw} on={st}")
    if not sw:
        return False
    if st is not None and sum(st) > 0.05:
        print(f"{LOG} advanced already on")
        return True
    r = sw[0]
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.25)
    winutil.real_click_screen(cx, cy)
    time.sleep(1.5)
    st2 = pp.advanced_on(session)
    print(f"{LOG} advanced clicked @({cx},{cy}) on={st2}")
    return bool(st2 and sum(st2) > 0.05)


def set_float_checked(session, matcher, value, tag):
    from harness import process_panel as pp, mix_dialog_util as mdu
    old = new = None
    txt = ""
    for attempt in range(3):
        y, txt = find_row_mid(session, matcher, target_y=860)
        print(f"{LOG} {tag} row y={y} txt={txt!r} attempt={attempt}")
        if y is None:
            return False, old, new, txt
        hit = pp.option_edit_at(session, y)
        if not hit:
            for dy in (10, -10, 14, -14, 20, -20):
                hit = pp.option_edit_at(session, y + dy)
                if hit:
                    break
        if not hit:
            return False, old, new, txt
        r, h = hit
        old = mdu.edit_value(h)
        if old is not None and old.strip() == value:
            print(f"{LOG} {tag} already {old!r}")
            return True, old, old, txt
        new = pp.real_edit_set(session, r, h, value)
        time.sleep(0.3)
        click_process_title(session)
        time.sleep(0.6)
        y2, txt2 = find_row(session, matcher, reset=False)
        val = None
        if y2 is not None:
            hit2 = pp.option_edit_at(session, y2)
            if not hit2:
                for dy in (10, -10, 14, -14, 20, -20):
                    hit2 = pp.option_edit_at(session, y2 + dy)
                    if hit2:
                        break
            if hit2:
                val = mdu.edit_value(hit2[1])
        print(f"{LOG} {tag} {old!r}->{new!r} readback={val!r} "
              f"row={txt2!r}")
        if val is not None and val.strip() == value:
            return True, old, val, txt2 or txt
    return False, old, new, txt


def select_enum_row(session, row_matcher, target, tag):
    from harness import process_panel as pp, mix_dialog_util as mdu
    from harness import mixing_util, winutil
    y, txt = find_row(session, row_matcher, max_down=20)
    print(f"{LOG} {tag} row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    rc = row_controls(session, y)
    for c in rc:
        print(f"{LOG} {tag} ctl text={c['text']!r} cls={c['cls']!r} "
              f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']}")
    cands = [c for c in rc if c["cls"] == "wxWindowNR"
             and len(c["text"].strip()) > 0 and c["w"] >= 80]
    if not cands:
        return False, None, None, txt
    ctl = cands[0]
    before = ctl["text"].strip()
    if target.lower() in before.lower():
        return True, before, before, txt
    r = ctl["rect"]
    click_rect(r)
    time.sleep(0.8)
    pops = [(cl, ti, re_, hw) for cl, ti, re_, hw in
            mixing_util.toplevel(session.pid)
            if cl == "wxWindowNR" and ti == "panel"]
    print(f"{LOG} {tag} pops={pops}")
    if pops:
        pr = pops[-1][2]
        import cv2
        import numpy as np
        sw2, sh2, buf = winutil.screen_grab()
        img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh2, sw2, 4),
                           cv2.COLOR_BGRA2BGR)
        crop = img[pr[1]:pr[3], pr[0]:pr[2]]
        ws = mdu.ocr_words_img(crop, scale=2, psm=6)
        print(f"{LOG} {tag} popup size={(pr[2]-pr[0],pr[3]-pr[1])} "
              f"words={ws}")
        hit = next((w for w in ws if target.lower() in w[0].lower()), None)
        if hit:
            _t, xw, yw, ww, hh = hit
            click_rect((pr[0] + xw, pr[1] + yw,
                        pr[0] + xw + ww, pr[1] + yw + hh))
            time.sleep(1.0)
        else:
            mdu.popup_pick(session, pr, 1)
    y2, txt2 = find_row(session, row_matcher, reset=False)
    print(f"{LOG} {tag} after y={y2} txt={txt2!r}")
    ok = bool(txt2 and target.lower() in txt2.lower())
    after = txt2
    return ok, before, after, txt2


def slice_export(session, path, tag):
    import m7_common as m7
    from m2_slice_chain import wait_slicing_done
    from m3_common import export_and_check, slice_and_wait
    state = m7.wait_slice_button_ready(session, timeout_s=120)
    print(f"{LOG} {tag} slice state={state!r}")
    if state == "done":
        started = m7.click_slice_again(session)
        time.sleep(8.0)
        sliced = bool(started) and wait_slicing_done(
            session, timeout_s=300)[0]
        time.sleep(1.5)
    else:
        sliced = slice_and_wait(session, model_arrived=True, timeout_s=300)
    if not sliced:
        if dismiss_memory_warning(session, tag + "/slice"):
            time.sleep(2.0)
            sliced = wait_slicing_done(session, timeout_s=300)[0]
    dismiss_memory_warning(session, tag)
    time.sleep(0.5)
    ok, _b = export_and_check(session, path, timeout_s=120)
    if not ok:
        if dismiss_memory_warning(session, tag + "/export"):
            time.sleep(0.8)
            ok, _b = export_and_check(session, path, timeout_s=120)
    print(f"{LOG} {tag} slice={sliced} export={ok} size="
          f"{path.stat().st_size if path.exists() else 0}")
    return sliced and ok


def dismiss_memory_warning(session, tag=""):
    from harness import export_util, winutil, mixing_util
    changed = False
    for attempt in range(6):
        hit = None
        for cls, title, rect, hwnd in mixing_util.toplevel(session.pid):
            if cls == "#32770" and "memory usage warning" in (title or "").lower():
                hit = (rect, hwnd)
                break
        if not hit:
            break
        rect, hwnd = hit
        kids = export_util._children_texts(hwnd)
        print(f"{LOG} {tag} memory_warning attempt={attempt} kids="
              f"{[k[0] for k in kids]}")
        target = None
        for t, r, ch in kids:
            if "yes, continue" in t.strip().lower():
                target = (r, ch)
                break
        if not target:
            break
        r, ch = target
        cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        if attempt < 2:
            winutil.user32.SetCursorPos(cx, cy)
            time.sleep(0.2)
            winutil.real_click_screen(cx, cy)
        elif attempt < 4:
            winutil.msg_click_screen(cx, cy)
        else:
            winutil.msg_click_screen(cx, cy, ch)
        time.sleep(1.0)
        changed = True
    still = any(cls == "#32770" and
                "memory usage warning" in (title or "").lower()
                for cls, title, rect, hwnd in mixing_util.toplevel(session.pid))
    print(f"{LOG} {tag} memory_warning changed={changed} still={still}")
    return changed and not still


def parse_gcode(path):
    txt = path.read_text(errors="replace")
    echo_all = {}
    for raw in txt.splitlines():
        m = ECHO_RE.match(raw.strip())
        if m and m.group(1) not in echo_all:
            echo_all[m.group(1)] = m.group(2).strip()
    echo = {k: echo_all.get(k) for k in KEYS}
    m = re.search(r"^;\s*filament used \[g\]\s*=\s*(.*)$", txt, re.M)
    used_raw = m.group(1).strip() if m else None
    used = None
    if used_raw:
        vals = [float(v) for v in re.split(r"[, ]+", used_raw) if v]
        used = [i + 1 for i, v in enumerate(vals) if v > 0]
    cur_type = "Unknown"
    x = y = None
    layer = -1
    type_len = defaultdict(float)
    type_layers = defaultdict(set)
    model_bb = [1e9, -1e9, 1e9, -1e9]
    skirt_paths = defaultdict(list)
    cur_path = None
    cur_len = 0.0
    cur_key = None

    def finalize():
        nonlocal cur_path, cur_len
        if cur_path and cur_key is not None:
            xs = [q[0] for q in cur_path]
            ys = [q[1] for q in cur_path]
            skirt_paths[cur_key[1]].append(
                (round(cur_len, 1), round(min(xs), 2), round(max(xs), 2),
                 round(min(ys), 2), round(max(ys), 2)))
        cur_path = None
        cur_len = 0.0

    for raw in txt.splitlines():
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            finalize()
            layer += 1
            continue
        if s.startswith(";TYPE:"):
            finalize()
            cur_type = s[6:].strip()
            continue
        if s.startswith(";WIPE") or s.startswith("; WIPE"):
            finalize()
            continue
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        rest = s[3:]
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        e = float(me.group(1)) if me else 0.0
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        d = math.hypot(nx - x, ny - y) if x is not None and y is not None else 0
        low = cur_type.lower()
        if e > 0 and d > 1e-6:
            type_len[cur_type] += d
            type_layers[cur_type].add(layer)
            if "skirt" in low:
                cur_key = (cur_type, layer)
                if cur_path is None:
                    cur_path = [(nx, ny)]
                else:
                    cur_path.append((nx, ny))
                cur_len += d
            elif not any(w in low for w in
                         ("brim", "support", "prime", "custom")):
                model_bb[0] = min(model_bb[0], nx)
                model_bb[1] = max(model_bb[1], nx)
                model_bb[2] = min(model_bb[2], ny)
                model_bb[3] = max(model_bb[3], ny)
        elif cur_path is not None and cur_key is not None:
            finalize()
        x, y = nx, ny
    finalize()
    return dict(echo=echo, used=used, used_raw=used_raw, layers=layer + 1,
                type_len={k: round(v, 1) for k, v in type_len.items()},
                type_layers={k: set(v) for k, v in type_layers.items()},
                model_bbox=tuple(round(v, 3) for v in model_bb),
                skirt_layers=set(skirt_paths.keys()),
                skirt_paths={k: v for k, v in skirt_paths.items()})


def main() -> int:
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    g0 = Path(args.datadir).parent / "m8x_290_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_290_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = add_benchy(session)
        info0 = m7.object_info_text(session)
        results["添加实用模型 小船"] = (
            f"PASS (info={info0[:55]!r})"
            if ok_model and "benchy" in info0.lower()
            else f"FAIL (ok={ok_model}, info={info0[:60]!r})")
        if not results["添加实用模型 小船"].startswith("PASS"):
            return m7.m7_verdict(results)

        sliced0 = slice_export(session, g0, "baseline")
        ok0 = g0.exists() and g0.stat().st_size > 0
        a0 = parse_gcode(g0) if ok0 else None
        if a0:
            print(f"{LOG} baseline echo="
                  f"{ {k: a0['echo'].get(k) for k in KEYS} }")
            print(f"{LOG} baseline used={a0['used']} layers={a0['layers']} "
                  f"bbox={a0['model_bbox']} types={a0['type_len']}")
        base_skirt = [t for t in (a0["type_len"] if a0 else {})
                      if "skirt" in t.lower()]
        base_ok = (a0 is not None
                   and first_val(a0["echo"].get("skirt_loops")) == "0"
                   and first_val(a0["echo"].get("skirt_distance")) == "2"
                   and first_val(a0["echo"].get("draft_shield"))
                   == "disabled"
                   and "0.20mm Standard" in (a0["echo"].get(
                       "print_settings_id") or "")
                   and a0["used"] == [1]
                   and a0["layers"] >= 200
                   and not base_skirt)
        results["默认基准切片+导出"] = (
            f"PASS (echo skirt_loops=0/skirt_distance=2/"
            f"draft_shield=disabled, used={a0['used']}, "
            f"layers={a0['layers']}, no_skirt={not base_skirt})"
            if sliced0 and base_ok else
            f"FAIL (slice={sliced0}, echo="
            f"{ {k: a0['echo'].get(k) for k in KEYS[:4]} if a0 else None}, "
            f"used={a0['used'] if a0 else None}, "
            f"layers={a0['layers'] if a0 else None}, skirt={base_skirt})")
        if not results["默认基准切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        adv_ok = enable_advanced(session)
        others_ok = pp.click_tab(session, "Others", "skirt")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        print(f"{LOG} others rows={rows_now(session)}")
        ok_l, old_l, new_l, txt_l = set_float_checked(
            session, lambda t: "skirt loops" in t, "3", "skirt_loops")
        ok_h, old_h, new_h, txt_h = set_float_checked(
            session, lambda t: "skirt height" in t, "2", "skirt_height")
        ok_d, old_d, new_d, txt_d = set_float_checked(
            session, lambda t: "skirt distance" in t, "5", "skirt_distance")
        ok_s, before_s, after_s, txt_s = select_enum_row(
            session, lambda t: "draft shield" in t, "enabled",
            "draft_shield")
        ui_ok = bool(adv_ok and others_ok and ok_l and ok_h and ok_d
                     and ok_s)
        results["裙边/风挡参数写入（3圈/2层/5mm/风挡开启）"] = (
            f"PASS (adv={adv_ok}, loops={old_l}->{new_l}, "
            f"height={old_h}->{new_h}, distance={old_d}->{new_d}, "
            f"shield={before_s}->{after_s})"
            if ui_ok else
            f"FAIL (adv={adv_ok}, tab={others_ok}, loops={ok_l}/{old_l}->"
            f"{new_l}, height={ok_h}/{old_h}->{new_h}, "
            f"distance={ok_d}/{old_d}->{new_d}, "
            f"shield={ok_s}/{before_s}->{after_s})")
        if not ui_ok:
            return m7.m7_verdict(results)

        sliced1 = slice_export(session, g1, "combo")
        ok1 = g1.exists() and g1.stat().st_size > 0
        a1 = parse_gcode(g1) if ok1 else None
        if a1:
            print(f"{LOG} combo echo="
                  f"{ {k: a1['echo'].get(k) for k in KEYS} }")
            print(f"{LOG} combo used={a1['used']} layers={a1['layers']} "
                  f"bbox={a1['model_bbox']} types={a1['type_len']}")
            print(f"{LOG} combo skirt layers={len(a1['skirt_layers'])} "
                  f"layer0_paths={a1['skirt_paths'].get(0)}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(a1['echo']) if a1 else 0} keys, "
            f"size={g1.stat().st_size if g1.exists() else 0})"
            if sliced1 and ok1 and a1 and a1["echo"] else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        want = {"skirt_loops": "3", "skirt_height": "2",
                "skirt_distance": "5", "draft_shield": "enabled",
                "skirt_type": "combined"}
        echo_bad = {k: first_val(a1["echo"].get(k))
                    for k, v in want.items()
                    if first_val(a1["echo"].get(k)).lower() != v}
        preset = a1["echo"].get("print_settings_id") or ""
        preset_ok = "0.20mm Standard" in preset
        fil_ok = "PLA" in (a1["echo"].get("filament_type") or "").upper()
        used_ok = a1["used"] == [1]
        results["G-code 回读组合参数"] = (
            f"PASS (echo={ {k: first_val(a1['echo'].get(k)) for k in want} }, "
            f"preset_ok={preset_ok}, used={a1['used']})"
            if not echo_bad and preset_ok and fil_ok and used_ok else
            f"FAIL (bad={echo_bad}, preset={preset!r}, "
            f"filament_type={a1['echo'].get('filament_type')!r}, "
            f"used={a1['used']})")

        skirt_layers = len(a1["skirt_layers"])
        path_counts = sorted({len(v) for v in a1["skirt_paths"].values()})
        mb = a1["model_bbox"]
        layer0_raw = a1["skirt_paths"].get(0) or []
        # innermost loop = smallest bbox width
        inner = min(layer0_raw,
                    key=lambda p: (p[2] - p[1]) * (p[4] - p[3])) \
            if layer0_raw else None
        gaps = None
        geom_ok = False
        if inner is not None:
            _ln, minx, maxx, miny, maxy = inner
            gaps = (round(mb[0] - minx, 2), round(maxx - mb[1], 2),
                    round(mb[2] - miny, 2), round(maxy - mb[3], 2))
            geom_ok = (skirt_layers == a1["layers"]
                       and path_counts == [3]
                       and all(4.5 <= g <= 6.3 for g in gaps)
                       and max(gaps) - min(gaps) <= 0.5)
        results["裙边3圈与距模型5mm"] = (
            f"PASS (skirt_layers={skirt_layers}/{a1['layers']}, "
            f"loops={path_counts}, inner_gaps={gaps}, "
            f"loop_lens={[p[0] for p in layer0_raw]})"
            if geom_ok else
            f"FAIL (skirt_layers={skirt_layers}, total={a1['layers']}, "
            f"path_counts={path_counts}, mb={mb}, "
            f"layer0={layer0_raw})")

        # draft shield encloses full model on every layer
        outer = max(layer0_raw,
                    key=lambda p: (p[2] - p[1]) * (p[4] - p[3])) \
            if layer0_raw else None
        enc_ok = False
        ogaps = None
        if outer is not None:
            _ln, minx, maxx, miny, maxy = outer
            ogaps = (round(mb[0] - minx, 2), round(maxx - mb[1], 2),
                     round(mb[2] - miny, 2), round(maxy - mb[3], 2))
            enc_ok = (skirt_layers == a1["layers"]
                      and all(g > 4.5 for g in ogaps))
        results["风挡包围全部模型"] = (
            f"PASS (skirt on all {skirt_layers} layers, "
            f"outer_gaps={ogaps})"
            if enc_ok else
            f"FAIL (skirt_layers={skirt_layers}, total={a1['layers']}, "
            f"outer={outer}, ogaps={ogaps})")

        shell_types = ("Outer wall", "Inner wall", "Gap infill",
                       "Top surface", "Bottom surface", "Overhang wall",
                       "Bridge", "Internal Bridge", "Sparse infill",
                       "Custom")
        shell_bad = {}
        for t in shell_types:
            v0 = a0["type_len"].get(t, 0.0)
            v1 = a1["type_len"].get(t, 0.0)
            if abs(v0 - v1) > 1.0:
                shell_bad[t] = (round(v0, 1), round(v1, 1))
        model_len0 = sum(v for t, v in a0["type_len"].items()
                         if "skirt" not in t.lower())
        model_len1 = sum(v for t, v in a1["type_len"].items()
                         if "skirt" not in t.lower())
        ratio = (model_len1 / model_len0) if model_len0 else 0.0
        bbox_delta = max(abs(x - y) for x, y in
                         zip(a0["model_bbox"], a1["model_bbox"]))
        model_ok = (not shell_bad
                    and abs(ratio - 1.0) <= 0.02
                    and bbox_delta <= 0.1
                    and a0["layers"] == a1["layers"]
                    and a1["used"] == [1])
        results["模型本体路径与外形不变"] = (
            f"PASS (shell_types={len(shell_types)} unchanged, "
            f"len_ratio={ratio:.4f}, bbox_delta={bbox_delta:.3f}mm, "
            f"layers={a1['layers']})"
            if model_ok else
            f"FAIL (shell_bad={shell_bad}, ratio={ratio:.4f}, "
            f"bbox0={a0['model_bbox']}, bbox1={a1['model_bbox']}, "
            f"layers={a0['layers']}/{a1['layers']}, used={a1['used']})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
