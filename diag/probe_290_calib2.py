#!/usr/bin/env python3
# probe_290_calib2.py — #290 with Advanced ON: set skirt loops/height/
# distance + draft shield=enabled; slice and inspect G-code.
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

LOG = "[p290b]"
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")
KEYS = ("skirt_loops", "skirt_height", "skirt_distance", "draft_shield",
        "skirt_type", "skirt_speed", "skirt_start_angle",
        "skirt_minimum_extrusion_length", "brim_width", "brim_type",
        "brim_object_gap", "layer_height", "enable_prime_tower",
        "print_settings_id", "different_settings_to_system")


def parse_gcode(path):
    txt = path.read_text(errors="replace")
    echo_all = {}
    for l in txt.splitlines():
        m = ECHO_RE.match(l.strip())
        if m and m.group(1) not in echo_all:
            echo_all[m.group(1)] = m.group(2).strip()
    echo = {k: echo_all.get(k) for k in KEYS}
    print(f"{LOG} echo={echo}")
    cur_type = "Unknown"
    x = y = None
    layer = -1
    z = None
    type_len = defaultdict(float)
    type_layers = defaultdict(set)
    layer_types = defaultdict(lambda: defaultdict(float))
    # path segmentation for skirt/draft on layer0
    paths = defaultdict(list)
    cur_path = None
    cur_len = 0.0
    cur_key = None

    def finalize():
        nonlocal cur_path, cur_len
        if cur_path and cur_key is not None:
            xs = [q[0] for q in cur_path]
            ys = [q[1] for q in cur_path]
            closed = (abs(cur_path[0][0] - cur_path[-1][0]) < 0.8
                      and abs(cur_path[0][1] - cur_path[-1][1]) < 0.8)
            paths[cur_key].append((round(cur_len, 1), len(cur_path),
                                   closed, round(min(xs), 2),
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
        if s.startswith(";Z:"):
            try:
                z = float(s[3:].strip())
            except ValueError:
                pass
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
            layer_types[cur_type][layer] += d
            if "skirt" in low or "draft" in low:
                cur_key = (cur_type, layer)
                if cur_path is None:
                    cur_path = [(nx, ny)]
                else:
                    cur_path.append((nx, ny))
                cur_len += d
        elif cur_path is not None and cur_key is not None:
            finalize()
        x, y = nx, ny
    finalize()
    print(f"{LOG} layers={layer+1} type_totals="
          f"{ {k: round(v, 1) for k, v in sorted(type_len.items())} }")
    for typ in sorted(type_layers):
        low = typ.lower()
        if "skirt" in low or "brim" in low or "draft" in low:
            print(f"{LOG} [{typ}] layers={len(type_layers[typ])} "
                  f"first={sorted(type_layers[typ])[:6]} "
                  f"last={sorted(type_layers[typ])[-4:]} "
                  f"total={type_len[typ]:.1f}")
    for key in sorted(paths):
        ps = paths[key]
        if key[1] <= 3 or len(ps) < 20:
            print(f"{LOG} paths {key} n={len(ps)} "
                  f"lens={[p[0] for p in ps[:12]]} "
                  f"closed={sum(1 for p in ps if p[2])} "
                  f"bboxes={[(p[3],p[4],p[5],p[6]) for p in ps[:6]]}")
    m = re.search(r"^;\s*filament used \[g\]\s*=\s*(.*)$", txt, re.M)
    print(f"{LOG} used_g={m.group(1) if m else None}")
    return echo


def click_rect(rect):
    from harness import winutil
    x, y = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
    winutil.user32.SetCursorPos(x, y)
    time.sleep(0.2)
    winutil.real_click_screen(x, y)
    time.sleep(0.8)


def main():
    import argparse
    import m7_common as m7
    import m8x_286_flush_destination_combo as c286
    import m8x_238_export_gcode_gate as c238
    import m8x_279_support_filament_combo as c279
    from harness import process_panel as pp, winutil, mix_dialog_util as mdu
    from harness import mixing_util
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g1 = Path(args.datadir).parent / "probe290_g1b.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={c286.add_benchy(session)}")
        time.sleep(1.5)
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        sw = pp.advanced_switch(session)
        print(f"{LOG} adv sw={sw} on={pp.advanced_on(session)}")
        if sw:
            r = sw[0]
            cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
            winutil.user32.SetCursorPos(cx, cy)
            time.sleep(0.25)
            winutil.real_click_screen(cx, cy)
            time.sleep(1.5)
        print(f"{LOG} adv on after={pp.advanced_on(session)}")
        print(f"{LOG} tab others={pp.click_tab(session, 'Others', 'skirt')}")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        print(f"{LOG} top rows={c279.rows_now(session)}")
        for tag, matcher, val in (
                ("skirt_loops", lambda t: "skirt loops" in t, "3"),
                ("skirt_height", lambda t: "skirt height" in t, "2"),
                ("skirt_distance", lambda t: "skirt distance" in t, "5")):
            ok, old, new, rtxt = c286.set_float_row(session, matcher, val, tag)
            print(f"{LOG} {tag} ok={ok} {old!r}->{new!r} row={rtxt!r}")
        y, txt = c279.find_row(session, lambda t: "draft shield" in t,
                               max_down=20)
        print(f"{LOG} draft row y={y} txt={txt!r}")
        if y is not None:
            rc = c279.row_controls(session, y)
            for c in rc:
                print(f"{LOG} draft ctl text={c['text']!r} cls={c['cls']!r} "
                      f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']}")
            cands = [c for c in rc if c["cls"] == "wxWindowNR"
                     and c["lx"] > 200 and c["w"] <= 250]
            if cands:
                ctl = min(cands, key=lambda z: z["w"] * z["h"])
                print(f"{LOG} draft value ctl={ctl}")
                r = ctl["rect"]
                click_rect(r)
                time.sleep(0.8)
                pops = [(cl, ti, re_, hw) for cl, ti, re_, hw in
                        mixing_util.toplevel(session.pid)
                        if cl == "wxWindowNR" and ti == "panel"]
                print(f"{LOG} pops={pops}")
                if pops:
                    pr = pops[-1][2]
                    import cv2
                    import numpy as np
                    sw2, sh2, buf = winutil.screen_grab()
                    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh2, sw2, 4),
                                       cv2.COLOR_BGRA2BGR)
                    crop = img[pr[1]:pr[3], pr[0]:pr[2]]
                    ws = mdu.ocr_words_img(crop, scale=2, psm=6)
                    print(f"{LOG} popup size={(pr[2]-pr[0],pr[3]-pr[1])} words={ws}")
                    hit = next((w for w in ws if "enabled" in w[0].lower()), None)
                    if hit:
                        t, xw, yw, ww, hh = hit
                        click_rect((pr[0] + xw, pr[1] + yw,
                                    pr[0] + xw + ww, pr[1] + yw + hh))
                        time.sleep(1.0)
                    else:
                        mdu.popup_pick(session, pr, 1)
            y2, txt2 = c279.find_row(session, lambda t: "draft shield" in t,
                                     reset=False)
            print(f"{LOG} draft after y={y2} txt={txt2!r}")
        sliced = c286.slice_export(session, g1, "combo")
        print(f"{LOG} combo slice={sliced} size={g1.stat().st_size if g1.exists() else 0}")
        if g1.exists():
            parse_gcode(g1)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
