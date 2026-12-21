#!/usr/bin/env python3
# probe_291_calib.py — #291 calibration: 3DBenchy baseline vs
# brim_width=5, brim_object_gap=0.2, brim_type=outer_only.
import math
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p291]"
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")
KEYS = ("brim_width", "brim_object_gap", "brim_type", "brim_flow_ratio",
        "brim_ears", "brim_ears_max_angle", "skirt_loops", "skirt_distance",
        "draft_shield", "layer_height", "print_settings_id", "filament_type",
        "different_settings_to_system")


def parse_gcode(path):
    txt = path.read_text(errors="replace")
    echo_all = {}
    for raw in txt.splitlines():
        m = ECHO_RE.match(raw.strip())
        if m and m.group(1) not in echo_all:
            echo_all[m.group(1)] = m.group(2).strip()
    echo = {k: echo_all.get(k) for k in KEYS}
    print(f"{LOG} echo={echo}")
    cur_type = "Unknown"
    x = y = None
    layer = -1
    type_len = defaultdict(float)
    type_layers = defaultdict(set)
    model_bb = [1e9, -1e9, 1e9, -1e9]
    brim_bb = [1e9, -1e9, 1e9, -1e9]
    brim_l0 = []
    wall_l0 = []
    paths = defaultdict(list)
    cur_path = None
    cur_len = 0.0
    cur_key = None

    def finalize():
        nonlocal cur_path, cur_len
        if cur_path and cur_key is not None:
            xs = [q[0] for q in cur_path]
            ys = [q[1] for q in cur_path]
            paths[cur_key].append((round(cur_len, 1), round(min(xs), 2),
                                   round(max(xs), 2), round(min(ys), 2),
                                   round(max(ys), 2)))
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
            if "brim" in low:
                cur_key = (cur_type, layer)
                if cur_path is None:
                    cur_path = [(nx, ny)]
                else:
                    cur_path.append((nx, ny))
                cur_len += d
                brim_bb[0] = min(brim_bb[0], nx)
                brim_bb[1] = max(brim_bb[1], nx)
                brim_bb[2] = min(brim_bb[2], ny)
                brim_bb[3] = max(brim_bb[3], ny)
                if layer == 0:
                    brim_l0.append((nx, ny))
            elif not any(w in low for w in
                         ("skirt", "support", "prime", "custom")):
                model_bb[0] = min(model_bb[0], nx)
                model_bb[1] = max(model_bb[1], nx)
                model_bb[2] = min(model_bb[2], ny)
                model_bb[3] = max(model_bb[3], ny)
                if layer == 0 and "wall" in low:
                    wall_l0.append((nx, ny))
        elif cur_path is not None and cur_key is not None:
            finalize()
        x, y = nx, ny
    finalize()
    print(f"{LOG} layers={layer+1} type_totals="
          f"{ {k: round(v, 1) for k, v in sorted(type_len.items())} }")
    print(f"{LOG} model_bb={tuple(round(v, 2) for v in model_bb)}")
    if brim_l0:
        bx0 = min(p[0] for p in brim_l0)
        bx1 = max(p[0] for p in brim_l0)
        by0 = min(p[1] for p in brim_l0)
        by1 = max(p[1] for p in brim_l0)
        print(f"{LOG} brim_bb_layer0=({bx0:.2f},{bx1:.2f},{by0:.2f},{by1:.2f}) "
              f"model_bb_layer0=({min(p[0] for p in wall_l0):.2f},"
              f"{max(p[0] for p in wall_l0):.2f},"
              f"{min(p[1] for p in wall_l0):.2f},"
              f"{max(p[1] for p in wall_l0):.2f})")
        print(f"{LOG} brim margins vs model "
              f"L={min(p[0] for p in wall_l0)-bx0:.2f} "
              f"R={bx1-max(p[0] for p in wall_l0):.2f} "
              f"B={min(p[1] for p in wall_l0)-by0:.2f} "
              f"T={by1-max(p[1] for p in wall_l0):.2f}")
    for typ in ("Brim", "Brim ears"):
        if typ in type_layers:
            print(f"{LOG} [{typ}] layers={sorted(type_layers[typ])[:8]} "
                  f"n={len(type_layers[typ])} total={type_len[typ]:.1f}")
    for k in sorted(paths)[:6]:
        ps = paths[k]
        print(f"{LOG} paths {k} n={len(ps)} "
              f"lens={[p[0] for p in ps[:15]]} "
              f"bboxes={[(p[1],p[2],p[3],p[4]) for p in ps[:5]]}")
    m = re.search(r"^;\s*filament used \[g\]\s*=\s*(.*)$", txt, re.M)
    print(f"{LOG} used_g={m.group(1) if m else None}")
    return echo, type_len, type_layers, paths, (bx0, bx1, by0, by1) if brim_l0 else None


def select_brim_type(session):
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import mix_dialog_util as mdu, mixing_util, winutil
    y, txt = c290.find_row(session, lambda t: "brim type" in t, max_down=25)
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
    # group rows
    rows = defaultdict(list)
    for t, x, yw, ww, hh in ws:
        rows[round((yw + hh / 2) / 10)].append((x, yw, ww, hh, t))
    target_row = None
    for key in sorted(rows):
        toks = sorted(rows[key])
        line = " ".join(t[4] for t in toks).lower()
        print(f"{LOG} brim popup row y~{key*10} {line!r}")
        if "outer" in line and "only" in line.replace("_", " "):
            target_row = toks
            break
        if target_row is None and "outer" in line:
            target_row = toks
    if target_row:
        cx = pr[0] + sum(x + ww // 2 for x, yw, ww, hh, t in target_row) // len(target_row)
        cy = pr[1] + sum(yw + hh // 2 for x, yw, ww, hh, t in target_row) // len(target_row)
        c290.click_rect((cx - 3, cy - 3, cx + 3, cy + 3))
        time.sleep(1.0)
    else:
        mdu.popup_pick(session, pr, 1)
    y2, txt2 = c290.find_row(session, lambda t: "brim type" in t, reset=False)
    print(f"{LOG} brim_type after y={y2} txt={txt2!r}")
    return bool(txt2 and "outer" in txt2.lower()), before, txt2, txt2


def main():
    import argparse
    import m7_common as m7
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g0 = Path(args.datadir).parent / "probe291_g0.gcode"
    g1 = Path(args.datadir).parent / "probe291_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={c290.add_benchy(session)}")
        time.sleep(1.5)
        sliced0 = c290.slice_export(session, g0, "baseline")
        print(f"{LOG} baseline slice={sliced0} size={g0.stat().st_size if g0.exists() else 0}")
        if g0.exists():
            parse_gcode(g0)
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        print(f"{LOG} tab others={pp.click_tab(session, 'Others', 'skirt')}")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        print(f"{LOG} rows={c290.rows_now(session)}")
        for tag, matcher, val in (
                ("brim_width", lambda t: "brim width" in t, "5"),
                ("brim_object_gap", lambda t: "brim" in t and "gap" in t, "0.2")):
            ok, old, new, rtxt = c290.set_float_checked(
                session, matcher, val, tag)
            print(f"{LOG} {tag} ok={ok} {old!r}->{new!r} row={rtxt!r}")
        ok_b, before_b, after_b, tb = select_brim_type(session)
        print(f"{LOG} brim_type ok={ok_b} {before_b!r}->{after_b!r}")
        sliced1 = c290.slice_export(session, g1, "combo")
        print(f"{LOG} combo slice={sliced1} size={g1.stat().st_size if g1.exists() else 0}")
        if g1.exists():
            parse_gcode(g1)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
