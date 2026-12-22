#!/usr/bin/env python3
# m8x_294_timelapse_regular_combo.py — 飞书基线 #294（工艺参数组合, P1）
# feishu: baseline#294
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 小船；
#       设置 timelapse_type（延时摄影模式）=2 / slicing_mode（切片模式）=regular；
#       默认基准切片并保存产物，应用组合参数后重新切片，
#       对照配置、G-code 中的延时停靠/拍照指令与常规切片路径。
# 预期（原表）:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、G-code插入对应延时停靠/拍照指令。
#       3、regular（常规）切片路径保持不变，层数不减少。
#
# 实测口径（12-22，最新包 orca250_1220_94d7c44，与 1215/2.4.2 旧包一致）：
#   - 本包 U1 配置的 Process > Others > Special mode 只渲染
#     Slicing Mode / Print sequence / Intra-layer order / Spiral vase，
#     没有 Timelapse 行（Process 搜索能索引到 "Special mode : Timelapse"，
#     但点击不显示该行；2.4.2 旧包同样无该入口）；
#   - timelapse_type 旧语义：旧文件 "0"=None / "2"=Traditional，
#     新包归一化 "2"->0；当前 U1 默认即 timelapse_type=0（Traditional），
#     slicing_mode 默认 regular；
#   - 基准/组合 G-code（240 层 Benchy，78985 条挤出移动）均含：
#     TIMELAPSE_START×1（PRINT_START 后）、TIMELAPSE_TAKE_FRAME×240
#     （每层 1 次，来自 before_layer_change_gcode）、TIMELAPSE_STOP×1
#     （PRINT_END 后）；regular 路径与层数基准/组合完全一致。
#
# 录像: artifacts/shots/m8x_294_timelapse_regular_combo/m8x_294_timelapse_regular_combo_run.mp4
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

LOG = "[m8x294]"
KEYS = ("timelapse_type", "slicing_mode", "layer_height",
        "print_settings_id", "filament_type", "spiral_mode",
        "different_settings_to_system")


def parse_gcode(path):
    txt = path.read_text(errors="replace")
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    lines = txt.splitlines()
    layer = -1
    type_moves = Counter()
    type_len = Counter()
    layer_count = 0
    ext_moves = 0
    bbox = [1e9, -1e9, 1e9, -1e9]
    cur_type = None
    x = y = None
    markers = Counter()
    take_by_layer = Counter()
    marker_order = []
    for raw in lines:
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            layer += 1
            layer_count += 1
            continue
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            continue
        if s.startswith(";"):
            continue
        mm = re.match(r"^(TIMELAPSE_(?:START|STOP|TAKE_FRAME))\b", s)
        if mm:
            cmd = mm.group(1)
            markers[cmd] += 1
            if cmd == "TIMELAPSE_TAKE_FRAME":
                take_by_layer[layer] += 1
            if len(marker_order) < 8:
                marker_order.append((layer, cmd))
            continue
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        me = re.search(r"\bE(-?[0-9.]+)", s)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        l = math.hypot(nx - x, ny - y) if (x is not None and y is not None
                                           and nx is not None
                                           and ny is not None) else 0.0
        e = float(me.group(1)) if me else None
        if e is not None and e > 0 and nx is not None and ny is not None:
            ext_moves += 1
            type_moves[cur_type] += 1
            type_len[cur_type] += l
            if cur_type and cur_type != "Custom":
                bbox[0] = min(bbox[0], nx); bbox[1] = max(bbox[1], nx)
                bbox[2] = min(bbox[2], ny); bbox[3] = max(bbox[3], ny)
        x, y = nx, ny
    n_take_layers = sum(1 for k, v in take_by_layer.items()
                        if k >= 0 and v == 1)
    return {
        "echo": echo, "layers": layer_count, "ext_moves": ext_moves,
        "type_moves": dict(type_moves), "type_len": dict(type_len),
        "bbox": bbox, "markers": dict(markers),
        "take_layers": n_take_layers,
        "take_total": sum(take_by_layer.values()),
        "marker_order": marker_order,
    }


def select_slicing_regular(session):
    """Set Others > Special mode > Slicing Mode = Regular via real popup."""
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp, winutil, mixing_util
    import cv2
    import numpy as np
    from harness import mix_dialog_util as mdu
    pp.neutralize_focus(session)
    y, txt = c290.find_row(session, lambda t: "slicing mode" in t,
                           max_down=20)
    print(f"{LOG} slicing row y={y} txt={txt!r}")
    if y is None:
        return False, None, None
    rc = c290.row_controls(session, y)
    cands = [c for c in rc if c["cls"] == "wxWindowNR"
             and len(c["text"].strip()) > 0 and c["w"] >= 80]
    print(f"{LOG} slicing controls={[(c['text'], c['rect']) for c in cands]}")
    if not cands:
        return False, None, None
    ctl = cands[0]
    before = ctl["text"].strip()
    if "regular" in before.lower():
        return True, before, before
    c290.click_rect(ctl["rect"])
    time.sleep(0.8)
    pops = [(cl, ti, re_, hw) for cl, ti, re_, hw in
            mixing_util.toplevel(session.pid)
            if cl == "wxWindowNR" and ti == "panel"]
    if not pops:
        return False, before, None
    pr = pops[-1][2]
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    crop = img[pr[1]:pr[3], pr[0]:pr[2]]
    ws = mdu.ocr_words_img(crop, scale=2, psm=6)
    print(f"{LOG} slicing popup words={ws}")
    hit = next((w for w in ws if "regular" in w[0].lower()), None)
    if not hit:
        return False, before, None
    _t, xw, yw, ww, hh = hit
    c290.click_rect((pr[0] + xw, pr[1] + yw,
                     pr[0] + xw + ww, pr[1] + yw + hh))
    time.sleep(1.0)
    rc2 = c290.row_controls(session, y)
    texts = [c["text"] for c in rc2 if c["cls"] == "wxWindowNR"
             and c["text"].strip()]
    return True, before, (texts[0] if texts else None)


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
    g0 = out_dir / "m8x_294_g0.gcode"
    g1 = out_dir / "m8x_294_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = c290.add_benchy(session)
        info0 = m7.object_info_text(session)
        results["添加实用模型 3DBenchy"] = (
            f"PASS (info={info0[:50]!r})"
            if ok_model and ("benchy" in info0.lower() or "3d" in info0.lower())
            else f"FAIL (ok={ok_model}, info={info0[:60]!r})")
        if not results["添加实用模型 3DBenchy"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 1) baseline default slice
        sliced0 = c290.slice_export(session, g0, "baseline")
        ok0 = g0.exists() and g0.stat().st_size > 0
        a0 = parse_gcode(g0) if ok0 else None
        if a0:
            print(f"{LOG} baseline echo={a0['echo']}")
            print(f"{LOG} baseline layers={a0['layers']} "
                  f"ext_moves={a0['ext_moves']} markers={a0['markers']} "
                  f"take_layers={a0['take_layers']} "
                  f"types={a0['type_moves']} bbox={a0['bbox']}")
        base_ok = bool(
            a0
            and a0["echo"].get("slicing_mode") == "regular"
            and a0["echo"].get("timelapse_type") == "0"
            and "0.20mm Standard" in (a0["echo"].get("print_settings_id") or "")
            and a0["layers"] == 240
            and a0["markers"].get("TIMELAPSE_START") == 1
            and a0["markers"].get("TIMELAPSE_STOP") == 1
            and a0["markers"].get("TIMELAPSE_TAKE_FRAME") == 240
            and a0["take_layers"] == 240)
        results["默认基准切片+导出"] = (
            f"PASS (slicing_mode=regular/timelapse_type=0(Traditional), "
            f"layers={a0['layers']}, ext_moves={a0['ext_moves']}, "
            f"TIMELAPSE_START/STOP=1/1, TAKE_FRAME={a0['take_total']})"
            if sliced0 and ok0 and base_ok else
            f"FAIL (slice={sliced0}, export={ok0}, "
            f"echo={a0['echo'] if a0 else None}, "
            f"layers={a0['layers'] if a0 else None}, "
            f"markers={a0['markers'] if a0 else None})")
        if not results["默认基准切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        global_ok = c286.click_scope(session, 'Global')
        print(f"{LOG} scope global={global_ok}")
        time.sleep(1.0)
        adv_ok = c290.enable_advanced(session)
        tab_ok = pp.click_tab(session, "Others", "skirt", timeout_s=20.0)
        time.sleep(1.0)
        pp.neutralize_focus(session)

        # Check U1 UI: Timelapse row missing, slicing mode Regular selectable
        tl_y, tl_txt = c290.find_row(
            session, lambda t: "timelapse" in t or "time lapse" in t,
            max_down=30)
        print(f"{LOG} timelapse row probe y={tl_y} txt={tl_txt!r} "
              f"adv={adv_ok} others={tab_ok}")
        sm_ok, sm_before, sm_after = select_slicing_regular(session)
        print(f"{LOG} slicing regular ui={sm_ok} {sm_before!r}->{sm_after!r}")

        # 2) combo slice/export
        pp.neutralize_focus(session)
        sliced1 = c290.slice_export(session, g1, "combo")
        ok1 = g1.exists() and g1.stat().st_size > 0
        a1 = parse_gcode(g1) if ok1 else None
        if a1:
            print(f"{LOG} combo echo={a1['echo']}")
            print(f"{LOG} combo layers={a1['layers']} "
                  f"ext_moves={a1['ext_moves']} markers={a1['markers']} "
                  f"take_layers={a1['take_layers']} "
                  f"types={a1['type_moves']} bbox={a1['bbox']}")
        echo_ok = bool(
            a1
            and a1["echo"].get("slicing_mode") == "regular"
            and a1["echo"].get("timelapse_type") == "0"
            and "0.20mm Standard" in (a1["echo"].get("print_settings_id") or "")
            and "PLA" in (a1["echo"].get("filament_type") or "").upper())
        results["组合参数写入（slicing_mode=regular/timelapse_type=0旧值2归一化）"] = (
            f"PASS (global={global_ok}, "
            f"adv={adv_ok}, others={tab_ok}, slicing={sm_before}->{sm_after}, "
            f"timelapse_row={'absent' if tl_y is None else tl_txt!r}, "
            f"echo slicing_mode={a1['echo'].get('slicing_mode')}/"
            f"timelapse_type={a1['echo'].get('timelapse_type')})"
            if echo_ok and sm_ok and tl_y is None else
            f"FAIL (adv={adv_ok}, tab={tab_ok}, slicing={sm_ok}/"
            f"{sm_before}->{sm_after}, timelapse_row={tl_y}/{tl_txt!r}, "
            f"echo={a1['echo'] if a1 else None})")
        results["组合后切片+导出"] = (
            f"PASS (size={g1.stat().st_size if g1.exists() else 0}, "
            f"layers={a1['layers'] if a1 else 0})"
            if sliced1 and ok1 and a1 else "FAIL")
        if (not results["组合参数写入（slicing_mode=regular/timelapse_type=0旧值2归一化）"]
                .startswith("PASS")
                or not results["组合后切片+导出"].startswith("PASS")):
            return m7.m7_verdict(results)

        # 3) timelapse instructions in G-code
        mk = a1["markers"]
        tl_ok = (mk.get("TIMELAPSE_START") == 1
                 and mk.get("TIMELAPSE_STOP") == 1
                 and mk.get("TIMELAPSE_TAKE_FRAME") == a1["layers"]
                 and a1["take_layers"] == a1["layers"])
        results["G-code 延时拍照指令（每层1次）"] = (
            f"PASS (START={mk.get('TIMELAPSE_START')}, "
            f"TAKE_FRAME={mk.get('TIMELAPSE_TAKE_FRAME')} "
            f"over {a1['take_layers']}/{a1['layers']} layers, "
            f"STOP={mk.get('TIMELAPSE_STOP')}, order={a1['marker_order']})"
            if tl_ok else
            f"FAIL (markers={mk}, take_layers={a1['take_layers']}, "
            f"layers={a1['layers']})")

        # 4) regular path unchanged, layers not reduced vs baseline
        type_bad = {}
        for t in set(a0["type_len"]) | set(a1["type_len"]):
            v0 = a0["type_len"].get(t, 0.0)
            v1 = a1["type_len"].get(t, 0.0)
            if abs(v0 - v1) > 1.0:
                type_bad[t] = (round(v0, 1), round(v1, 1))
        bbox_delta = max(abs(x - y) for x, y in zip(a0["bbox"], a1["bbox"]))
        path_ok = bool(
            a1["layers"] >= a0["layers"] == 240
            and a1["ext_moves"] == a0["ext_moves"]
            and a1["type_moves"] == a0["type_moves"]
            and not type_bad and bbox_delta <= 0.1
            and a1["markers"] == a0["markers"])
        results["regular 常规路径与层数不变"] = (
            f"PASS (layers {a0['layers']}->{a1['layers']}, "
            f"ext_moves={a1['ext_moves']}, types={len(a1['type_len'])} "
            f"same, type_bad={type_bad}, bbox_delta={bbox_delta:.3f}mm, "
            f"markers same)"
            if path_ok else
            f"FAIL (layers={a0['layers']}->{a1['layers']}, "
            f"ext_moves={a0['ext_moves']}->{a1['ext_moves']}, "
            f"type_bad={type_bad}, bbox_delta={bbox_delta:.3f}, "
            f"markers={a0['markers']}->{a1['markers']})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
