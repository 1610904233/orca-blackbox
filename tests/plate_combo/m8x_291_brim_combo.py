#!/usr/bin/env python3
# m8x_291_brim_combo.py — 飞书基线 #291（工艺参数组合, P0）
# feishu: baseline#291
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 小船；
#       默认基准切片；设 brim_width=5mm / brim_object_gap=0.2mm /
#       brim_type=outer_only 后重新切片。
# 预期:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、仅外墙生成5mm Brim，与模型间隙≈0.2mm。
#       3、内孔无Brim，Brim连续附着且不进入模型内部。
#
# 实测口径（12-21，最新包 orca250_1215_adb6e40）：
#   - 基准 echo：brim_width=5 / brim_object_gap=0.1 / brim_type=auto_brim；
#     3DBenchy 默认无 Brim 类型；used=[1]；240 层；不含 Skirt；
#   - Others 页需 Advanced 开启才显示 Brim-object gap；Brim width=5
#     （默认已5，回读5），Brim-object gap 0.1->0.2，Brim type 自绘下拉
#     Auto / Mouse ear / Painted brim / Outer brim only / Inner brim only /
#     Outer and inner brim / No brim（选 Outer brim only）；
#   - 组合 echo：brim_width=5 / brim_object_gap=0.2 / brim_type=outer_only；
#     different_settings_to_system 含 brim_object_gap;brim_type；
#   - 几何：TYPE:Brim 仅第0层，10 条同心闭合轮廓（外→内 bbox 宽
#     47.9→39.9mm，线间距≈0.45mm），弧长 123.7→99.0mm；
#     最内圈到主外形轮廓中心线距离≈0.67mm（gap 0.2 + 两侧半线宽），
#     最外圈≈4.70mm；各圈首尾闭合缝≤0.63mm；
#   - 模型第0层主外轮廓 bbox 38.4×15.4mm，另有 9 个内部小轮廓；
#     Brim 10 圈全部包住主轮廓，内孔处无 Brim 环；
#   - 模型主体类型长度与基准一致（±1mm），bbox 不变，240 层不变。
#
# 录像: artifacts/shots/m8x_291_brim_combo/m8x_291_brim_combo_run.mp4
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

LOG = "[m8x291]"
KEYS = ("brim_width", "brim_object_gap", "brim_type", "brim_flow_ratio",
        "brim_ears", "brim_ears_max_angle", "skirt_loops", "skirt_distance",
        "draft_shield", "layer_height", "print_settings_id", "filament_type",
        "different_settings_to_system")
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")


def first_val(v):
    return str(v or "").split(",")[0].strip()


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
    layer0 = defaultdict(list)
    cur_path = None

    def finalize():
        nonlocal cur_path
        if cur_path and layer == 0:
            layer0[cur_type].append(cur_path)
        cur_path = None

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
            if layer == 0 and "brim" not in low:
                if cur_path is None:
                    cur_path = [(nx, ny)]
                else:
                    cur_path.append((nx, ny))
            elif layer == 0:
                if cur_path is None:
                    cur_path = [(nx, ny)]
                else:
                    cur_path.append((nx, ny))
            if not any(w in low for w in
                       ("brim", "skirt", "support", "prime", "custom")):
                model_bb[0] = min(model_bb[0], nx)
                model_bb[1] = max(model_bb[1], nx)
                model_bb[2] = min(model_bb[2], ny)
                model_bb[3] = max(model_bb[3], ny)
        elif cur_path is not None:
            finalize()
        x, y = nx, ny
    finalize()

    def path_info(pts):
        xs = [q[0] for q in pts]
        ys = [q[1] for q in pts]
        length = sum(math.hypot(pts[i + 1][0] - pts[i][0],
                                pts[i + 1][1] - pts[i][1])
                     for i in range(len(pts) - 1))
        gap = math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1])
        return dict(pts=pts, len=length, gap=gap,
                    bbox=(min(xs), max(xs), min(ys), max(ys)))

    brim_raw = layer0.get("Brim", [])
    brim = [path_info(p) for p in brim_raw]
    brim.sort(key=lambda z: -(z["bbox"][1] - z["bbox"][0]))
    ow_raw = layer0.get("Outer wall", [])
    ow = [path_info(p) for p in ow_raw]
    ow.sort(key=lambda z: -(z["bbox"][1] - z["bbox"][0]) *
            (z["bbox"][3] - z["bbox"][2]))
    main_ow = ow[0] if ow else None
    inner_contours = ow[1:] if len(ow) > 1 else []

    def dist_seg(px, py, ax, ay, bx, by):
        vx, vy = bx - ax, by - ay
        wx, wy = px - ax, py - ay
        c1 = vx * wx + vy * wy
        c2 = vx * vx + vy * vy
        if c2 <= 0:
            return math.hypot(px - ax, py - ay)
        t = max(0.0, min(1.0, c1 / c2))
        return math.hypot(px - (ax + t * vx), py - (ay + t * vy))

    def min_centerline_distance(loop, target):
        if not loop or not target:
            return None
        best = 1e9
        tgt = target["pts"]
        # sample loop points for speed (every point enough at this size)
        for px, py in loop["pts"]:
            for j in range(len(tgt) - 1):
                d = dist_seg(px, py, tgt[j][0], tgt[j][1],
                             tgt[j + 1][0], tgt[j + 1][1])
                if d < best:
                    best = d
        return best

    if brim and main_ow:
        for b in brim:
            b["dist_to_main"] = min_centerline_distance(b, main_ow)
    return dict(echo=echo, used=used, used_raw=used_raw, layers=layer + 1,
                type_len={k: round(v, 1) for k, v in type_len.items()},
                type_layers={k: set(v) for k, v in type_layers.items()},
                model_bbox=tuple(round(v, 3) for v in model_bb),
                brim=brim, main_ow=main_ow,
                inner_contours=inner_contours)


def select_brim_type(session, target="outer"):
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import mix_dialog_util as mdu, mixing_util, winutil
    matcher = lambda t: "brim type" in t
    y, txt = c290.find_row(session, matcher, max_down=25)
    print(f"{LOG} brim_type row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    rc = c290.row_controls(session, y)
    for c in rc:
        print(f"{LOG} brim_type ctl text={c['text']!r} cls={c['cls']!r} "
              f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']}")
    cands = [c for c in rc if c["cls"] == "wxWindowNR"
             and len(c["text"].strip()) > 0 and c["w"] >= 80]
    if not cands:
        return False, None, None, txt
    ctl = cands[0]
    before = ctl["text"].strip()
    c290.click_rect(ctl["rect"])
    time.sleep(0.8)
    pops = [(cl, ti, re_, hw) for cl, ti, re_, hw in
            mixing_util.toplevel(session.pid)
            if cl == "wxWindowNR" and ti == "panel"]
    print(f"{LOG} brim_type pops={pops}")
    if not pops:
        return False, before, None, txt
    pr = pops[-1][2]
    import cv2
    import numpy as np
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    crop = img[pr[1]:pr[3], pr[0]:pr[2]]
    ws = mdu.ocr_words_img(crop, scale=2, psm=6)
    print(f"{LOG} brim popup size={(pr[2]-pr[0],pr[3]-pr[1])} words={ws}")
    rows = defaultdict(list)
    for t, x, yw, ww, hh in ws:
        rows[round((yw + hh / 2) / 10)].append((x, yw, ww, hh, t))
    chosen = None
    for key in sorted(rows):
        toks = sorted(rows[key])
        line = " ".join(t[4] for t in toks).lower()
        print(f"{LOG} brim popup row y~{key*10} {line!r}")
        if "outer" in line and "only" in line.replace("_", " "):
            chosen = toks
            break
    if chosen is None:
        for key in sorted(rows):
            toks = sorted(rows[key])
            line = " ".join(t[4] for t in toks).lower()
            if "outer" in line and "inner" not in line:
                chosen = toks
                break
    if chosen:
        cx = pr[0] + sum(x + ww // 2
                         for x, yw, ww, hh, t in chosen) // len(chosen)
        cy = pr[1] + sum(yw + hh // 2
                         for x, yw, ww, hh, t in chosen) // len(chosen)
        c290.click_rect((cx - 3, cy - 3, cx + 3, cy + 3))
        time.sleep(1.0)
    else:
        mdu.popup_pick(session, pr, 1)
    # read back row control text
    val = None
    for reset in (False, True):
        y2, txt2 = c290.find_row(session, matcher, reset=reset)
        if y2 is not None:
            rc2 = c290.row_controls(session, y2)
            vals = [c["text"].strip() for c in rc2
                    if c["cls"] == "wxWindowNR" and c["text"].strip()]
            if vals:
                val = vals[0]
                break
    print(f"{LOG} brim_type after value={val!r}")
    ok = bool(chosen is not None
              and (val is None or "outer" in val.lower()))
    return ok, before, val, val


def main() -> int:
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    g0 = Path(args.datadir).parent / "m8x_291_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_291_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = c290.add_benchy(session)
        info0 = m7.object_info_text(session)
        results["添加实用模型 小船"] = (
            f"PASS (info={info0[:55]!r})"
            if ok_model and "benchy" in info0.lower()
            else f"FAIL (ok={ok_model}, info={info0[:60]!r})")
        if not results["添加实用模型 小船"].startswith("PASS"):
            return m7.m7_verdict(results)

        sliced0 = c290.slice_export(session, g0, "baseline")
        ok0 = g0.exists() and g0.stat().st_size > 0
        a0 = parse_gcode(g0) if ok0 else None
        if a0:
            print(f"{LOG} baseline echo="
                  f"{ {k: a0['echo'].get(k) for k in KEYS} }")
            print(f"{LOG} baseline used={a0['used']} layers={a0['layers']} "
                  f"bbox={a0['model_bbox']} types={a0['type_len']}")
        base_brim = [t for t in (a0["type_len"] if a0 else {})
                     if "brim" in t.lower()]
        base_ok = (a0 is not None
                   and first_val(a0["echo"].get("brim_width")) == "5"
                   and first_val(a0["echo"].get("brim_object_gap")) == "0.1"
                   and first_val(a0["echo"].get("brim_type"))
                   == "auto_brim"
                   and "0.20mm Standard" in (a0["echo"].get(
                       "print_settings_id") or "")
                   and a0["used"] == [1]
                   and a0["layers"] >= 200
                   and not base_brim)
        results["默认基准切片+导出"] = (
            f"PASS (echo brim_width=5/brim_object_gap=0.1/"
            f"brim_type=auto_brim, used={a0['used']}, "
            f"layers={a0['layers']}, no_brim={not base_brim})"
            if sliced0 and base_ok else
            f"FAIL (slice={sliced0}, echo="
            f"{ {k: a0['echo'].get(k) for k in KEYS[:3]} if a0 else None}, "
            f"used={a0['used'] if a0 else None}, "
            f"layers={a0['layers'] if a0 else None}, brim={base_brim})")
        if not results["默认基准切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        adv_ok = c290.enable_advanced(session)
        others_ok = pp.click_tab(session, "Others", "skirt")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        print(f"{LOG} others rows={c290.rows_now(session)}")
        ok_w, old_w, new_w, txt_w = c290.set_float_checked(
            session, lambda t: "brim width" in t, "5", "brim_width")
        ok_g, old_g, new_g, txt_g = c290.set_float_checked(
            session, lambda t: "brim" in t and "gap" in t, "0.2",
            "brim_object_gap")
        ok_t, before_t, after_t, txt_t = select_brim_type(session)
        print(f"{LOG} brim_type result ok={ok_t} "
              f"{before_t!r}->{after_t!r}")

        sliced1 = c290.slice_export(session, g1, "combo")
        ok1 = g1.exists() and g1.stat().st_size > 0
        a1 = parse_gcode(g1) if ok1 else None
        if a1:
            print(f"{LOG} combo echo="
                  f"{ {k: a1['echo'].get(k) for k in KEYS} }")
            print(f"{LOG} combo used={a1['used']} layers={a1['layers']} "
                  f"bbox={a1['model_bbox']} types={a1['type_len']}")
            print(f"{LOG} combo brim n={len(a1['brim'])} "
                  f"lens={[round(b['len'], 1) for b in a1['brim']]} "
                  f"gaps={[round(b['gap'], 2) for b in a1['brim']]} "
                  f"dists={[round(b.get('dist_to_main', -1), 2) for b in a1['brim']]}")
            print(f"{LOG} combo main_ow={a1['main_ow']['bbox'] if a1['main_ow'] else None} "
                  f"inner_contours={len(a1['inner_contours'])}")

        ui_ok = bool(adv_ok and others_ok and ok_w and ok_g and ok_t)
        echo_want = {"brim_width": "5", "brim_object_gap": "0.2",
                     "brim_type": "outer_only"}
        echo_bad = {k: first_val(a1["echo"].get(k)) for k, v in
                    echo_want.items()
                    if first_val(a1["echo"].get(k)) != v} if a1 else {}
        preset = a1["echo"].get("print_settings_id") if a1 else None
        preset_ok = "0.20mm Standard" in (preset or "")
        fil_ok = "PLA" in ((a1["echo"].get("filament_type") or "")
                           if a1 else "").upper()
        used_ok = bool(a1 and a1["used"] == [1])
        results["组合参数写入（brim_width=5/brim_object_gap=0.2/"
                "brim_type=outer_only）"] = (
            f"PASS (adv={adv_ok}, width={old_w}->{new_w}, "
            f"gap={old_g}->{new_g}, type={before_t}->{after_t})"
            if ui_ok and not echo_bad and preset_ok and fil_ok and used_ok
            else f"FAIL (adv={adv_ok}, tab={others_ok}, "
                 f"width={ok_w}/{old_w}->{new_w}, "
                 f"gap={ok_g}/{old_g}->{new_g}, "
                 f"type={ok_t}/{before_t}->{after_t}, "
                 f"echo_bad={echo_bad}, preset={preset!r}, "
                 f"filament_type={(a1['echo'].get('filament_type') if a1 else None)!r}, "
                 f"used={(a1['used'] if a1 else None)})")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(a1['echo']) if a1 else 0} keys, "
            f"size={g1.stat().st_size if g1.exists() else 0})"
            if sliced1 and ok1 and a1 and a1["echo"] else "FAIL")
        if (not results["组合参数写入（brim_width=5/brim_object_gap=0.2/"
                         "brim_type=outer_only）"].startswith("PASS")
                or not results["组合后切片+导出"].startswith("PASS")):
            return m7.m7_verdict(results)

        brim = a1["brim"]
        main_ow = a1["main_ow"]
        brim_ok = False
        if brim and main_ow:
            mbb = main_ow["bbox"]
            # innermost = last (sorted descending by width)
            inner = min(brim, key=lambda b: b["bbox"][1] - b["bbox"][0])
            outer = max(brim, key=lambda b: b["bbox"][1] - b["bbox"][0])
            # all loops enclose the main outer contour (no hole loops)
            enclose_all = all(
                b["bbox"][0] < mbb[0] and b["bbox"][1] > mbb[1]
                and b["bbox"][2] < mbb[2] and b["bbox"][3] > mbb[3]
                for b in brim)
            closed_ok = all(b["gap"] <= 1.0 for b in brim)
            dist_in = inner.get("dist_to_main")
            dist_out = outer.get("dist_to_main")
            brim_ok = (a1["type_layers"].get("Brim") == {0}
                       and len(brim) == 10
                       and enclose_all and closed_ok
                       and dist_in is not None
                       and 0.5 <= dist_in <= 0.9
                       and dist_out is not None
                       and 4.3 <= dist_out <= 5.2
                       and len(a1["inner_contours"]) >= 1)
            results["仅外墙生成5mm Brim且间隙≈0.2mm"] = (
                f"PASS (brim_loops={len(brim)}, layers="
                f"{sorted(a1['type_layers'].get('Brim', []))}, "
                f"inner_centerline_dist={dist_in:.3f}mm, "
                f"outer_centerline_dist={dist_out:.3f}mm, "
                f"closure_max={max(b['gap'] for b in brim):.2f}mm, "
                f"lens={[round(b['len'], 1) for b in brim]})"
                if brim_ok else
                f"FAIL (n={len(brim)}, layers="
                f"{sorted(a1['type_layers'].get('Brim', []))}, "
                f"enclose={enclose_all}, closed={closed_ok}, "
                f"dist_in={dist_in}, dist_out={dist_out}, "
                f"lens={[round(b['len'], 1) for b in brim]})")
            results["内孔无Brim/Brim连续附着不进入模型"] = (
                f"PASS (inner_contours={len(a1['inner_contours'])}, "
                f"brim_loops={len(brim)} all enclose main outer wall, "
                f"max_closure_gap={max(b['gap'] for b in brim):.2f}mm)"
                if enclose_all and closed_ok else
                f"FAIL (inner_contours={len(a1['inner_contours'])}, "
                f"enclose={enclose_all}, closed={closed_ok}, "
                f"brim_bboxes={[tuple(round(v, 2) for v in b['bbox']) for b in brim]})")
        else:
            results["仅外墙生成5mm Brim且间隙≈0.2mm"] = (
                f"FAIL (brim={len(brim)}, main_ow={bool(main_ow)})")
            results["内孔无Brim/Brim连续附着不进入模型"] = "FAIL (no brim)"

        model_len0 = sum(v for t, v in a0["type_len"].items()
                         if "brim" not in t.lower())
        model_len1 = sum(v for t, v in a1["type_len"].items()
                         if "brim" not in t.lower())
        ratio = (model_len1 / model_len0) if model_len0 else 0.0
        type_bad = {}
        for t in set(a0["type_len"]) | set(a1["type_len"]):
            if "brim" in t.lower():
                continue
            v0 = a0["type_len"].get(t, 0.0)
            v1 = a1["type_len"].get(t, 0.0)
            if abs(v0 - v1) > 1.0:
                type_bad[t] = (round(v0, 1), round(v1, 1))
        bbox_delta = max(abs(x - y) for x, y in
                         zip(a0["model_bbox"], a1["model_bbox"]))
        model_ok = (not type_bad and abs(ratio - 1.0) <= 0.02
                    and bbox_delta <= 0.1
                    and a0["layers"] == a1["layers"]
                    and a1["used"] == [1])
        results["模型本体路径与外形不变"] = (
            f"PASS (model_types={len(a0['type_len'])} unchanged, "
            f"len_ratio={ratio:.4f}, bbox_delta={bbox_delta:.3f}mm, "
            f"layers={a1['layers']})"
            if model_ok else
            f"FAIL (type_bad={type_bad}, ratio={ratio:.4f}, "
            f"bbox0={a0['model_bbox']}, bbox1={a1['model_bbox']}, "
            f"layers={a0['layers']}/{a1['layers']}, used={a1['used']})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
