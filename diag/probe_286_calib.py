#!/usr/bin/env python3
# probe_286_calib.py — #286 flush destination/volume calibration:
# painted 2-color Benchy; baseline vs Flush into infill/support + Objects
# scope Flush into this object + prime_volume=40.
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p286]"
KEYS = ("flush_into_infill", "flush_into_objects", "flush_into_support",
        "prime_volume", "enable_prime_tower", "prime_tower_width",
        "wipe_tower_wall_type", "enable_support", "support_filament",
        "support_interface_filament", "wipe_tower_filament",
        "filament_settings_id", "filament_type", "layer_height")


def parse_stats(txt):
    echo_all = {}
    for raw in txt.splitlines():
        s = raw.strip()
        m = re.match(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$", s)
        if m and m.group(1) not in echo_all:
            echo_all[m.group(1)] = m.group(2).strip()
    echo = {k: echo_all.get(k) for k in KEYS}
    lines = txt.splitlines()
    cur_type = "Unknown"
    cur_tool = None
    sec = ""
    first_lc = None
    x = y = None
    type_tool = defaultdict(lambda: defaultdict(float))
    type_len = defaultdict(float)
    tower_sec = defaultdict(lambda: defaultdict(float))
    tower_vol = defaultdict(float)
    tool_seq = []
    cp_tc = 0
    wipe_start = wipe_end = 0
    for i, raw in enumerate(lines):
        s = raw.strip()
        if first_lc is None and s == ";LAYER_CHANGE":
            first_lc = i
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            if cur_type != "Prime tower":
                sec = ""
            continue
        if s == "; WIPE_TOWER_START":
            wipe_start += 1
        if s == "; WIPE_TOWER_END":
            wipe_end += 1
        if s == "; CP TOOLCHANGE WIPE":
            cp_tc += 1
        if cur_type == "Prime tower":
            if s.startswith("; CP TOOLCHANGE WIPE"):
                sec = "purge"; continue
            if s.startswith("; CP TOOLCHANGE END"):
                sec = "aftertc"; continue
            if s.startswith("; WIPE_TOWER_START"):
                sec = "wall" if sec in ("aftertc", "") else "pre"; continue
            if s.startswith("; WIPE_TOWER_END"):
                sec = "done"; continue
        mt = re.match(r"^T(\d+)\b", s)
        if mt:
            cur_tool = int(mt.group(1))
            tool_seq.append((i, cur_tool))
            continue
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        rest = s[3:]
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y) \
            if x is not None and y is not None else 0
        e = float(me.group(1)) if me else 0.0
        if e > 0 and l > 1e-6:
            kt = cur_tool if cur_tool is not None else -1
            type_len[cur_type] += l
            type_tool[cur_type][kt] += l
            if cur_type == "Prime tower":
                tower_sec[sec][kt] += l
                tower_vol[(sec, kt)] += e * 2.40528
        x, y = nx, ny
    post = [(i, t) for i, t in tool_seq
            if first_lc is not None and i > first_lc]
    used_raw = None
    m = re.search(r"^;\s*filament used \[g\]\s*=\s*(.*)$", txt, re.M)
    if m:
        used_raw = m.group(1).strip()
    used = None
    if used_raw:
        vals = [float(v) for v in re.split(r"[, ]+", used_raw) if v]
        used = [i + 1 for i, v in enumerate(vals) if v > 0]
    return dict(echo=echo, type_tool={t: dict(v) for t, v in type_tool.items()},
                type_len={t: round(v, 1) for t, v in type_len.items()},
                tower_sec={k: dict(v) for k, v in tower_sec.items()},
                tower_vol={str(k): round(v, 2) for k, v in tower_vol.items()},
                post_n=len(post), used=used, used_raw=used_raw,
                cp_tc=cp_tc, wipe_start=wipe_start, wipe_end=wipe_end)


def report(tag, path):
    txt = path.read_text(errors="replace")
    a = parse_stats(txt)
    print(f"{LOG} {tag} echo={a['echo']}")
    print(f"{LOG} {tag} used={a['used']} raw={a['used_raw']!r} "
          f"post={a['post_n']} cp_tc={a['cp_tc']} "
          f"wipe={a['wipe_start']}/{a['wipe_end']}")
    print(f"{LOG} {tag} type_tools="
          f"{ {t: {str(k): round(v,1) for k,v in sorted(d.items())} for t,d in sorted(a['type_tool'].items())} }")
    print(f"{LOG} {tag} tower_sec="
          f"{ {str(k): {str(t): round(v,1) for t,v in sorted(d.items())} for k,d in sorted(a['tower_sec'].items())} }")
    print(f"{LOG} {tag} tower_vol={a['tower_vol']}")
    return a


def _ocr_band(session, y0, y1, x0=0, x1=430, scale=3):
    from harness import mix_dialog_util as mdu
    from harness.anchors import capture_bgr
    img = capture_bgr(session)
    crop = img[y0:y1, x0:x1]
    if crop.size == 0:
        return []
    return [(w[0], w[1] + x0, w[2] + y0, w[3], w[4])
            for w in mdu.ocr_words_img(crop, scale=scale)]


def click_scope(session, label):
    from harness import export_util, winutil
    rows = export_util._children_texts(session.hwnd)
    proc = next(((t, r) for t, r, h in rows if t.strip() == "Process"), None)
    if not proc:
        return False
    y0, y1 = proc[1][1] - 8, proc[1][3] + 8
    band = _ocr_band(session, y0, y1, scale=3)
    w = next((w for w in band if w[0].lower().startswith(label.lower())),
             None)
    print(f"{LOG} scope OCR band={[(q[0], q[1], q[2]) for q in band]}")
    if not w:
        return False
    cx, cy = w[1] + w[3] // 2, w[2] + w[4] // 2
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.3)
    winutil.real_click_screen(cx, cy)
    time.sleep(1.5)
    print(f"{LOG} clicked scope {label} @({cx},{cy})")
    return True


def select_object_row(session):
    import m7_common as m7
    from harness import export_util, winutil
    words = _ocr_band(session, 560, 850)
    print(f"{LOG} objects rows OCR={[(w[0], w[1], w[2]) for w in words][:30]}")
    row = next((w for w in words if "benchy" in w[0].lower()), None)
    if not row:
        plate = next((w for w in words if w[0].lower() == "plate"), None)
        if plate:
            px, py = plate[1] + plate[3] // 2, plate[2] + plate[4] // 2
            winutil.real_click_screen(px, py)
            time.sleep(1.2)
            words = _ocr_band(session, 560, 850)
            row = next((w for w in words if "benchy" in w[0].lower()), None)
    if not row:
        return None
    rx, ry = row[1] + row[3] // 2, row[2] + row[4] // 2
    winutil.user32.SetCursorPos(rx, ry)
    time.sleep(0.25)
    winutil.real_click_screen(rx, ry)
    time.sleep(1.2)
    print(f"{LOG} clicked object row {row[0]!r} @({rx},{ry}) "
          f"selected={m7.object_selected(session)}")
    return (rx, ry)


def main():
    import argparse
    import m7_common as m7
    import m8x_193
    import m8x_283_wipe_tower_combo as t283
    import m8x_285_ooze_prevention_combo as t285
    import m8x_238_export_gcode_gate as c238
    import probe_283_calib as c283
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session
    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    w = Path(args.datadir).parent
    g0 = w / "probe286_g0.gcode"
    g1 = w / "probe286_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={t283.add_benchy(session)}")
        time.sleep(1.5)
        info = m7.object_info_text(session)
        print(f"{LOG} info={info[:120]!r}")
        slots = t285.ensure_two_filaments(session)
        print(f"{LOG} slots={slots}")
        pt = m7.select_object_strict(session)
        pal_ok, px = m8x_193.open_paint_gizmo(session) if pt else (False, None)
        print(f"{LOG} selected={pt} pal_ok={pal_ok}")
        if not pal_ok:
            return 1
        tiles = m8x_193.palette_tile_points(session)
        target = (174, 193, 0)
        best = None
        for tpt in tiles:
            col = m8x_193.region_rgb(session, tpt, r=3)
            d = m8x_193.rgb_dist(col, target) if col else 1e9
            print(f"{LOG} tile {tpt} rgb={col} d={d:.1f}")
            if best is None or d < best[1]:
                best = (tpt, d)
        blob = m8x_193.blob_at(session, pt)
        print(f"{LOG} blob={blob} best={best}")
        if best:
            t283.paint_serpentine(session, blob, best[0])
        m8x_193.close_paint_gizmo(session, px)
        time.sleep(1.0)
        if c283.slice_export(session, g0, "baseline"):
            base = report("baseline", g0)
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        pp.ensure_advanced(session, want=True)
        print(f"{LOG} mm_tab={pp.click_tab(session, 'Multimaterial', 'tower')}")
        time.sleep(1.0)
        c283.dump_rows_matching(
            session, "flush_global",
            ("flush", "prime volume", "infill", "support"),
            max_down=35)
        ok_if, b_if, a_if, t_if = c283.set_checkbox(
            session, lambda t: "flush" in t and "infill" in t, True,
            "flush_into_infill")
        print(f"{LOG} flush_into_infill ok={ok_if} {b_if}->{a_if} "
              f"row={t_if!r}")
        time.sleep(1.0)
        ok_sp, b_sp, a_sp, t_sp = c283.set_checkbox(
            session, lambda t: "flush" in t and "support" in t, True,
            "flush_into_support")
        print(f"{LOG} flush_into_support ok={ok_sp} {b_sp}->{a_sp} "
              f"row={t_sp!r}")
        time.sleep(1.0)
        ok_pv, old_pv, new_pv, pvtxt = c283.set_float_row(
            session, lambda t: "prime volume" in t, "40", "prime_volume")
        print(f"{LOG} prime_volume {old_pv!r}->{new_pv!r} ok={ok_pv} "
              f"row={pvtxt!r}")
        time.sleep(1.0)
        click_scope(session, "Objects")
        sel = select_object_row(session)
        print(f"{LOG} selected row={sel}")
        time.sleep(1.0)
        try:
            print(f"{LOG} obj mm_tab="
                  f"{pp.click_tab(session, 'Multimaterial', 'tower')}")
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} obj tab err {exc!r}")
        time.sleep(1.0)
        c283.dump_rows_matching(
            session, "flush_objects",
            ("flush", "prime volume", "infill", "support", "object"),
            max_down=35)
        ok_ob, b_ob, a_ob, t_ob = c283.set_checkbox(
            session, lambda t: "flush" in t and "this object" in t, True,
            "flush_into_objects")
        print(f"{LOG} flush_into_objects ok={ok_ob} {b_ob}->{a_ob} "
              f"row={t_ob!r}")
        time.sleep(1.0)
        try:
            from harness.anchors import capture_bgr
            import cv2
            cv2.imwrite(str(HERE / "artifacts" / "p286_flush.png"),
                        capture_bgr(session))
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} shot err {exc!r}")
        if c283.slice_export(session, g1, "combo"):
            report("combo", g1)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
