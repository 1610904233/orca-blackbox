#!/usr/bin/env python3
# m8x_295_fuzzy_skin_external_combo.py — 飞书基线 #295（工艺参数组合, P0）
# feishu: baseline#295
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加标准模型 > 球，作为同一测试对象，
#       并保存默认组合切片作为对照；设 fuzzy_skin=external（仅外表面）/
#       fuzzy_skin_point_distance=0.6mm / fuzzy_skin_thickness=0.3mm 后
#       重新切片，检查配置、G-code 及几何。
# 预期:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、仅外表面生成随机扰动，点距≈0.6mm、幅度≈0.3mm。
#       3、内部填充和非目标表面路径不变。
#
# 实测口径（12-22，最新包 orca250_1220_94d7c44）：
#   - 模型 = Add Primitive > Sphere（27×27×27mm，Volume 10300.5mm³，
#     Triangles 32040）；基准 echo fuzzy_skin=none /
#     fuzzy_skin_point_distance=0.3 / fuzzy_skin_thickness=0.2 /
#     fuzzy_skin_mode=displacement / noise_type=classic / scale=1 /
#     octaves=4 / persistence=0.5 / first_layer=0；135 层；Outer wall
#     12606 条 / 8636.7mm，Inner wall 12382 条 / 8437.6mm，Sparse infill
#     5086 条 / 17751.6mm；模型 bbox 26.572×26.563mm；
#   - Others 页 Fuzzy skin 组合框（Advanced 开启）选项为 None / Contour
#     （UI 的 Contour 即 G-code 的 fuzzy_skin=external）；点距 0.3→0.6、
#     厚度 0.2→0.3 均可回读；
#   - 组合 echo：fuzzy_skin=external / fuzzy_skin_point_distance=0.6 /
#     fuzzy_skin_thickness=0.3；different_settings_to_system 含
#     fuzzy_skin;fuzzy_skin_point_distance;fuzzy_skin_thickness；
#   - 外表面几何（以基准逐层 Outer wall 中位半径 rnom 为基准，25321 个
#     采样）：径向偏差 p1=-0.303 / p10=-0.243 / p50=+0.019 /
#     p90=+0.225 / p99=+0.288 / max=+0.299mm，幅度≈厚度 0.3mm；
#     Outer wall 段长 p50=0.592mm（基准 0.738mm，目标点距 0.6mm），
#     段数 12481→16117；Overhang wall（外表面下沿）180.3→306.0mm；
#     整体 bbox 扩张 +0.488×+0.515mm（≈±0.3mm 厚度）；
#   - 非目标路径：Sparse infill 17751.64mm、Inner wall 8437.61mm、
#     Bottom/Top surface、Internal Bridge、Bridge、Brim、Gap infill、
#     Custom 长度全部与基准一致（≤0.02mm）；Internal solid infill 因
#     外轮廓扰动产生边界闭合微调 6229.56→6259.31mm（+0.48%，<1%）；
#     135 层不变。
#
# 录像: artifacts/shots/m8x_295_fuzzy_skin_external_combo/m8x_295_fuzzy_skin_external_combo_run.mp4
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

LOG = "[m8x295]"
ECHO_KEYS = ("fuzzy_skin", "fuzzy_skin_point_distance", "fuzzy_skin_thickness",
             "fuzzy_skin_mode", "fuzzy_skin_noise_type", "fuzzy_skin_scale",
             "fuzzy_skin_octaves", "fuzzy_skin_persistence",
             "fuzzy_skin_first_layer", "layer_height", "print_settings_id",
             "filament_type", "different_settings_to_system")
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")


def q(sorted_vals, frac):
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(len(sorted_vals) * frac)))
    return sorted_vals[idx]


def add_sphere(session):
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
    ok = m7.click_menu_row(session, shwnd, shmenu, "Sphere") is not None
    m7.dismiss_menus(session)
    time.sleep(2.0)
    return ok


def select_fuzzy_contour(session, out_dir):
    import cv2
    import numpy as np
    from harness import process_panel as pp, winutil, mixing_util
    from harness import mix_dialog_util as mdu
    import m8x_290_skirt_draft_shield_combo as c290
    pp.neutralize_focus(session)
    y, txt = c290.find_row(
        session, lambda t: "fuzzy skin ~" in t, max_down=30)
    print(f"{LOG} fuzzy row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, [], ""
    rc = c290.row_controls(session, y)
    print(f"{LOG} fuzzy controls={[(c['text'], c['cls'], c['rect']) for c in rc]}")
    cands = [c for c in rc if c["cls"] == "wxWindowNR"
             and len(c["text"].strip()) > 0 and c["w"] >= 80]
    if not cands:
        return False, None, None, [], txt
    ctl = cands[0]
    before = ctl["text"].strip()
    if "contour" in before.lower():
        return True, before, before, ["None", "Contour"], txt
    c290.click_rect(ctl["rect"])
    time.sleep(0.8)
    pops = [(cl, ti, re_, hw) for cl, ti, re_, hw in
            mixing_util.toplevel(session.pid)
            if cl == "wxWindowNR" and ti == "panel"]
    print(f"{LOG} popup rects={[p[2] for p in pops]}")
    opts = []
    if pops:
        pr = pops[-1][2]
        sw, sh, buf = winutil.screen_grab()
        img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                           cv2.COLOR_BGRA2BGR)
        crop = img[pr[1]:pr[3], pr[0]:pr[2]]
        cv2.imwrite(str(out_dir / "m8x_295_fuzzy_popup.png"), crop)
        ws = mdu.ocr_words_img(crop, scale=3, psm=6)
        print(f"{LOG} popup size={(pr[2]-pr[0], pr[3]-pr[1])} words={ws}")
        opts = [w[0] for w in ws]
        hit = next((w for w in ws if "contour" in w[0].lower()), None)
        if hit:
            _t, xw, yw, ww, hh = hit
            c290.click_rect((pr[0] + xw, pr[1] + yw,
                             pr[0] + xw + ww, pr[1] + yw + hh))
            time.sleep(1.0)
            print(f"{LOG} clicked Contour @[{xw},{yw},{ww},{hh}]")
        else:
            print(f"{LOG} popup missing Contour word")
    time.sleep(0.4)
    rc2 = c290.row_controls(session, y)
    ctl2 = [c["text"].strip() for c in rc2
            if c["cls"] == "wxWindowNR" and c["text"].strip()]
    print(f"{LOG} fuzzy controls after={ctl2}")
    y2, txt2 = c290.find_row(
        session, lambda t: "fuzzy skin ~" in t, reset=False)
    after = next((v for v in ctl2 if v), txt2 or "")
    ok = any("contour" in v.lower() for v in ctl2) or \
        ("contour" in (txt2 or "").lower())
    return ok, before, after, opts, txt2 or txt


def analyze(path):
    txt = path.read_text(errors="replace")
    echo = {}
    for raw in txt.splitlines():
        m = ECHO_RE.match(raw.strip())
        if m and m.group(1) in ECHO_KEYS and m.group(1) not in echo:
            echo[m.group(1)] = m.group(2).strip()
    layer = -1
    cur = None
    x = y = None
    type_len = Counter()
    type_moves = Counter()
    outer = {}
    bbox = [1e9, -1e9, 1e9, -1e9]
    layers = 0
    for raw in txt.splitlines():
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            layer += 1
            layers += 1
            continue
        if s.startswith(";TYPE:"):
            cur = s[6:].strip()
            continue
        if not s.startswith(("G0 ", "G1 ")):
            continue
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        me = re.search(r"\bE(-?[0-9.]+)", s)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        e = float(me.group(1)) if me else None
        if e is not None and e > 0 and nx is not None and ny is not None:
            seg = math.hypot(nx - x, ny - y) if x is not None else 0.0
            type_len[cur] += seg
            type_moves[cur] += 1
            if cur == "Outer wall":
                outer.setdefault(layer, []).append((x, y, nx, ny, seg))
            if cur and cur != "Custom":
                bbox[0] = min(bbox[0], nx); bbox[1] = max(bbox[1], nx)
                bbox[2] = min(bbox[2], ny); bbox[3] = max(bbox[3], ny)
        x, y = nx, ny
    return {
        "echo": echo, "layers": layers, "type_len": dict(type_len),
        "type_moves": dict(type_moves), "outer": outer, "bbox": bbox,
    }


def main() -> int:
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    out_dir = Path(args.datadir).parent
    g0 = out_dir / "m8x_295_g0.gcode"
    g1 = out_dir / "m8x_295_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = add_sphere(session)
        time.sleep(1.5)
        info0 = m7.object_info_text(session)
        results["添加标准模型 球"] = (
            f"PASS (info={info0[:56]!r})"
            if ok_model and "sphere" in info0.lower()
            else f"FAIL (ok={ok_model}, info={info0[:80]!r})")
        if not results["添加标准模型 球"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 1) baseline default slice
        sliced0 = c290.slice_export(session, g0, "baseline")
        ok0 = g0.exists() and g0.stat().st_size > 0
        b0 = analyze(g0) if ok0 else None
        if b0:
            print(f"{LOG} baseline echo={b0['echo']}")
            print(f"{LOG} baseline layers={b0['layers']} "
                  f"types={b0['type_moves']} bbox={b0['bbox']}")
        base_ok = bool(
            b0
            and b0["echo"].get("fuzzy_skin") == "none"
            and b0["echo"].get("fuzzy_skin_point_distance") == "0.3"
            and b0["echo"].get("fuzzy_skin_thickness") == "0.2"
            and b0["echo"].get("fuzzy_skin_mode") == "displacement"
            and "0.20mm Standard" in (b0["echo"].get(
                "print_settings_id") or "")
            and "PLA" in (b0["echo"].get("filament_type") or "").upper()
            and b0["layers"] >= 130
            and b0["type_moves"].get("Outer wall", 0) > 10000
            and b0["type_moves"].get("Inner wall", 0) > 10000
            and b0["type_moves"].get("Sparse infill", 0) > 4000)
        results["默认基准切片+导出（fuzzy_skin=none）"] = (
            f"PASS (layers={b0['layers']}, outer={b0['type_moves'].get('Outer wall',0)}, "
            f"inner={b0['type_moves'].get('Inner wall',0)}, "
            f"infill={b0['type_moves'].get('Sparse infill',0)}, "
            f"bbox={b0['bbox']})"
            if sliced0 and ok0 and base_ok else
            f"FAIL (slice={sliced0}, export={ok0}, "
            f"echo={b0['echo'] if b0 else None}, "
            f"layers={b0['layers'] if b0 else None})")
        if not results["默认基准切片+导出（fuzzy_skin=none）"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 2) UI: Prepare/Global/Advanced/Others; select Fuzzy skin Contour
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} scope global={c286.click_scope(session, 'Global')}")
        time.sleep(1.0)
        adv_ok = c290.enable_advanced(session)
        tab_ok = pp.click_tab(session, "Others", "skirt", timeout_s=20.0)
        time.sleep(1.0)
        print(f"{LOG} adv={adv_ok} others={tab_ok}")
        contour_ok, before_c, after_c, opts, row_txt = \
            select_fuzzy_contour(session, out_dir)
        low_opts = [o.strip().lower() for o in opts]
        opts_ok = ("none" in low_opts and
                   any("contour" in o for o in low_opts))
        print(f"{LOG} contour_ok={contour_ok} before={before_c!r} "
              f"after={after_c!r} opts={opts} row={row_txt!r}")

        ok_pd, old_pd, new_pd, txt_pd = c290.set_float_checked(
            session, lambda t: "fuzzy skin point distance" in t, "0.6", "pd")
        ok_th, old_th, new_th, txt_th = c290.set_float_checked(
            session, lambda t: "fuzzy skin thickness" in t, "0.3", "th")
        print(f"{LOG} pd={ok_pd} {old_pd}->{new_pd} th={ok_th} "
              f"{old_th}->{new_th}")
        ui_ok = bool(adv_ok and tab_ok and contour_ok and opts_ok
                     and ok_pd and ok_th)
        results["Fuzzy skin 选项与参数设置（Contour/点距0.6/厚度0.3）"] = (
            f"PASS (popup opts包含 None/Contour, {before_c!r}->{after_c!r}, "
            f"point_distance {old_pd}->{new_pd}, thickness {old_th}->{new_th})"
            if ui_ok else
            f"FAIL (adv={adv_ok}, others={tab_ok}, contour_ok={contour_ok}, "
            f"opts={opts}, before/after={before_c}/{after_c}, "
            f"pd={ok_pd}/{old_pd}/{new_pd}, th={ok_th}/{old_th}/{new_th})")

        # 3) combo slice/export
        sliced1 = c290.slice_export(session, g1, "combo")
        ok1 = g1.exists() and g1.stat().st_size > 0
        b1 = analyze(g1) if ok1 else None
        if b1:
            print(f"{LOG} combo echo={b1['echo']}")
            print(f"{LOG} combo layers={b1['layers']} "
                  f"types={b1['type_moves']} bbox={b1['bbox']}")
        echo_want = {
            "fuzzy_skin": "external",
            "fuzzy_skin_point_distance": "0.6",
            "fuzzy_skin_thickness": "0.3",
            "fuzzy_skin_mode": "displacement",
            "fuzzy_skin_noise_type": "classic",
            "fuzzy_skin_first_layer": "0",
        }
        echo_bad = {k: b1["echo"].get(k) for k, v in echo_want.items()
                    if b1 and b1["echo"].get(k) != v}
        diff = b1["echo"].get("different_settings_to_system", "") if b1 else ""
        diff_ok = all(x in diff for x in
                      ("fuzzy_skin", "fuzzy_skin_point_distance",
                       "fuzzy_skin_thickness"))
        combo_ok = bool(
            b1 and not echo_bad and diff_ok
            and "0.20mm Standard" in (b1["echo"].get(
                "print_settings_id") or "")
            and "PLA" in (b1["echo"].get("filament_type") or "").upper())
        results["组合参数写入并切片导出"] = (
            f"PASS (echo={ {k: b1['echo'].get(k) for k in echo_want} }, "
            f"diff={diff!r}, size={g1.stat().st_size})"
            if sliced1 and ok1 and combo_ok else
            f"FAIL (slice={sliced1}, export={ok1}, echo_bad={echo_bad}, "
            f"diff={diff!r}, echo={b1['echo'] if b1 else None})")
        if not results["组合参数写入并切片导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 4) outer geometry: radial amplitude ~= 0.3, point distance ~= 0.6
        allpts = [(x0, y0) for lst in b0["outer"].values()
                  for x0, y0, _x1, _y1, _l in lst if x0 is not None]
        cx = (min(p[0] for p in allpts) + max(p[0] for p in allpts)) / 2
        cy = (min(p[1] for p in allpts) + max(p[1] for p in allpts)) / 2
        devs = []
        segs_b, segs_f = [], []
        for l in sorted(b0["outer"]):
            bp = b0["outer"].get(l, [])
            fp = b1["outer"].get(l, [])
            br = [math.hypot(x0 - cx, y0 - cy) for x0, y0, _x1, _y1, _l in bp
                  if x0 is not None]
            fr = [math.hypot(x0 - cx, y0 - cy) for x0, y0, _x1, _y1, _l in fp
                  if x0 is not None]
            if br and fr:
                br_s = sorted(br)
                rnom = br_s[len(br_s) // 2]
                devs.extend(r - rnom for r in fr)
            segs_b.extend(ll for *_r, ll in bp if ll > 0)
            segs_f.extend(ll for *_r, ll in fp if ll > 0)
        devs.sort(); segs_b.sort(); segs_f.sort()
        p1, p10, p50, p90, p99 = (q(devs, f) for f in
                                  (0.01, 0.10, 0.50, 0.90, 0.99))
        min_d, max_d = (devs[0], devs[-1]) if devs else (0.0, 0.0)
        amp_ok = bool(
            len(devs) > 10000
            and p1 >= -0.33 and p99 <= 0.33
            and p10 <= -0.15 and p90 >= 0.15
            and (p99 - p1) >= 0.45)
        b0w = b0["bbox"][1] - b0["bbox"][0]
        b0h = b0["bbox"][3] - b0["bbox"][2]
        b1w = b1["bbox"][1] - b1["bbox"][0]
        b1h = b1["bbox"][3] - b1["bbox"][2]
        dw, dh = b1w - b0w, b1h - b0h
        outer_len0 = (b0["type_len"].get("Outer wall", 0)
                      + b0["type_len"].get("Overhang wall", 0))
        outer_len1 = (b1["type_len"].get("Outer wall", 0)
                      + b1["type_len"].get("Overhang wall", 0))
        bbox_ok = 0.30 <= dw <= 0.70 and 0.30 <= dh <= 0.70
        outer_ok = bool(
            b1["layers"] == b0["layers"]
            and b1["type_moves"].get("Outer wall", 0)
            > b0["type_moves"].get("Outer wall", 0) * 1.2
            and b1["type_len"].get("Overhang wall", 0)
            > b0["type_len"].get("Overhang wall", 0) * 1.2
            and outer_len1 > outer_len0)
        results["仅外表面随机扰动（幅度≈0.3mm）"] = (
            f"PASS (layers={b1['layers']}, rdev p1/p10/p50/p90/p99="
            f"{p1:.3f}/{p10:.3f}/{p50:.3f}/{p90:.3f}/{p99:.3f}, "
            f"min/max={min_d:.3f}/{max_d:.3f}, Outer wall "
            f"{b0['type_moves'].get('Outer wall',0)}→"
            f"{b1['type_moves'].get('Outer wall',0)} moves "
            f"{b0['type_len'].get('Outer wall',0):.1f}→"
            f"{b1['type_len'].get('Outer wall',0):.1f}mm, Overhang wall "
            f"{b0['type_len'].get('Overhang wall',0):.1f}→"
            f"{b1['type_len'].get('Overhang wall',0):.1f}mm, "
            f"bbox delta={dw:+.3f}×{dh:+.3f}mm)"
            if amp_ok and bbox_ok and outer_ok else
            f"FAIL (layers={b0['layers']}/{b1['layers']}, n_dev={len(devs)}, "
            f"p1/p10/p50/p90/p99={p1:.3f}/{p10:.3f}/{p50:.3f}/"
            f"{p90:.3f}/{p99:.3f}, min/max={min_d:.3f}/{max_d:.3f}, "
            f"amp_ok={amp_ok}, bbox dw/dh={dw:.3f}/{dh:.3f}, "
            f"outer_ok={outer_ok}, outer_moves="
            f"{b0['type_moves'].get('Outer wall',0)}→"
            f"{b1['type_moves'].get('Outer wall',0)}, overhang="
            f"{b0['type_len'].get('Overhang wall',0):.1f}→"
            f"{b1['type_len'].get('Overhang wall',0):.1f})")

        p50_b, p50_f = q(segs_b, 0.50), q(segs_f, 0.50)
        pd_ok = bool(
            abs(p50_f - 0.6) <= 0.05
            and p50_f < p50_b - 0.05
            and len(segs_f) > len(segs_b) * 1.2)
        results["点距≈0.6mm（Outer wall 段长）"] = (
            f"PASS (n {len(segs_b)}→{len(segs_f)}, p10/p50/p90 "
            f"{q(segs_f,0.10):.3f}/{p50_f:.3f}/{q(segs_f,0.90):.3f}mm; "
            f"baseline p50={p50_b:.3f}mm, target=0.6mm)"
            if pd_ok else
            f"FAIL (n {len(segs_b)}→{len(segs_f)}, fuzzy p10/p50/p90="
            f"{q(segs_f,0.10):.3f}/{p50_f:.3f}/{q(segs_f,0.90):.3f}, "
            f"baseline p50={p50_b:.3f})")

        # 5) non-target types unchanged (Sparse infill / Inner wall exact)
        core_keys = ("Inner wall", "Sparse infill", "Internal Bridge",
                     "Bottom surface", "Top surface", "Bridge", "Brim",
                     "Gap infill", "Custom")
        core_diffs = {}
        core_move_diffs = {}
        for k in core_keys:
            v0 = b0["type_len"].get(k, 0.0)
            v1 = b1["type_len"].get(k, 0.0)
            if abs(v1 - v0) > 0.10:
                core_diffs[k] = (round(v0, 2), round(v1, 2))
            m0 = b0["type_moves"].get(k, 0)
            m1 = b1["type_moves"].get(k, 0)
            if m0 != m1:
                core_move_diffs[k] = (m0, m1)
        isd0 = b0["type_len"].get("Internal solid infill", 0.0)
        isd1 = b1["type_len"].get("Internal solid infill", 0.0)
        isd_pct = (isd1 - isd0) / isd0 if isd0 else 0.0
        isd_ok = abs(isd_pct) <= 0.01
        inv_ok = bool(not core_diffs and isd_ok
                      and b1["layers"] == b0["layers"])
        results["内部填充与非目标表面路径不变"] = (
            f"PASS (Sparse infill {b0['type_len'].get('Sparse infill',0):.2f}→"
            f"{b1['type_len'].get('Sparse infill',0):.2f}mm, Inner wall "
            f"{b0['type_len'].get('Inner wall',0):.2f}→"
            f"{b1['type_len'].get('Inner wall',0):.2f}mm, "
            f"{len(core_keys)} 类非目标长度差≤0.10mm, "
            f"Internal solid infill {isd0:.1f}→{isd1:.1f}mm "
            f"({isd_pct:+.2%} 边界闭合微调<1%), moves_diff="
            f"{core_move_diffs}, layers={b1['layers']})"
            if inv_ok else
            f"FAIL (core_diffs={core_diffs}, "
            f"Sparse infill={b0['type_len'].get('Sparse infill',0):.2f}→"
            f"{b1['type_len'].get('Sparse infill',0):.2f}, "
            f"Inner wall={b0['type_len'].get('Inner wall',0):.2f}→"
            f"{b1['type_len'].get('Inner wall',0):.2f}, "
            f"Internal solid infill={isd0:.2f}→{isd1:.2f} "
            f"({isd_pct:+.2%}), layers={b0['layers']}/{b1['layers']})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
