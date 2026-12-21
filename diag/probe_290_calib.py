#!/usr/bin/env python3
# probe_290_calib.py — #290 标定: 3DBenchy baseline vs skirt_loops=3,
# skirt_height=2, skirt_distance=5mm, draft_shield=enabled.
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

LOG = "[p290]"
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")
KEYS = ("skirt_loops", "skirt_height", "skirt_distance", "draft_shield",
        "skirt_type", "skirt_speed", "skirt_minimum_extrusion_length",
        "brim_width", "brim_type", "brim_object_gap", "layer_height",
        "enable_prime_tower", "print_settings_id",
        "different_settings_to_system")


def parse_gcode(path):
    txt = path.read_text(errors="replace")
    echo_all = {}
    for l in txt.splitlines():
        m = ECHO_RE.match(l.strip())
        if m and m.group(1) not in echo_all:
            echo_all[m.group(1)] = m.group(2).strip()
    echo = {k: echo_all.get(k) for k in KEYS}
    print(f"{LOG} echo={echo}")
    lines = txt.splitlines()
    cur_type = "Unknown"
    x = y = None
    layer = -1
    z = None
    type_len = defaultdict(float)
    type_layer_len = defaultdict(lambda: defaultdict(float))
    type_bbox = {}
    skirts = defaultdict(lambda: {"moves": 0, "len": 0.0,
                                  "minx": 1e9, "maxx": -1e9,
                                  "miny": 1e9, "maxy": -1e9})
    for raw in lines:
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            layer += 1
            continue
        if s.startswith(";Z:"):
            try:
                z = float(s[3:].strip())
            except ValueError:
                pass
            continue
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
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
        if e > 0 and d > 1e-6:
            type_len[cur_type] += d
            type_layer_len[cur_type][layer] += d
            low = cur_type.lower()
            if "skirt" in low or "draft" in low or "brim" in low:
                st = skirts[(cur_type, layer)]
                st["moves"] += 1
                st["len"] += d
                st["minx"] = min(st["minx"], nx)
                st["maxx"] = max(st["maxx"], nx)
                st["miny"] = min(st["miny"], ny)
                st["maxy"] = max(st["maxy"], ny)
        x, y = nx, ny
    print(f"{LOG} layers={layer+1} type_totals="
          f"{ {k: round(v, 1) for k, v in sorted(type_len.items())} }")
    for typ in sorted(type_layer_len):
        low = typ.lower()
        if "skirt" in low or "brim" in low or "draft" in low:
            dl = type_layer_len[typ]
            print(f"{LOG} [{typ}] layers={len(dl)} "
                  f"first={sorted(dl.items())[:6]} total={sum(dl.values()):.1f}")
    for k in sorted(skirts)[:12]:
        st = skirts[k]
        print(f"{LOG} geom {k} moves={st['moves']} len={st['len']:.1f} "
              f"bbox=({st['minx']:.2f},{st['miny']:.2f})-"
              f"({st['maxx']:.2f},{st['maxy']:.2f})")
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
    from harness import export_util
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g0 = Path(args.datadir).parent / "probe290_g0.gcode"
    g1 = Path(args.datadir).parent / "probe290_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={c286.add_benchy(session)}")
        time.sleep(1.5)
        # baseline slice (default)
        sliced0 = c286.slice_export(session, g0, "baseline")
        print(f"{LOG} baseline slice={sliced0} size={g0.stat().st_size if g0.exists() else 0}")
        if g0.exists():
            parse_gcode(g0)
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} tab others={pp.click_tab(session, 'Others', 'skirt')}")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        print(f"{LOG} top rows={c279.rows_now(session)}")
        # inspect and set float rows
        for tag, matcher, val in (
                ("skirt_loops", lambda t: "skirt loops" in t, "3"),
                ("skirt_height", lambda t: "skirt height" in t, "2"),
                ("skirt_distance", lambda t: "skirt distance" in t, "5")):
            y, txt = c279.find_row(session, matcher, max_down=25)
            print(f"{LOG} {tag} row y={y} txt={txt!r}")
            if y is not None:
                rc = c279.row_controls(session, y)
                for c in rc:
                    print(f"{LOG} {tag} ctl text={c['text']!r} cls={c['cls']!r} "
                          f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']}")
            ok, old, new, rtxt = c286.set_float_row(session, matcher, val, tag)
            print(f"{LOG} {tag} set ok={ok} {old!r}->{new!r} row={rtxt!r}")
        # draft shield row + combo/
        y, txt = c279.find_row(session, lambda t: "draft shield" in t,
                               max_down=25)
        print(f"{LOG} draft_shield row y={y} txt={txt!r}")
        if y is not None:
            rc = c279.row_controls(session, y)
            for c in rc:
                print(f"{LOG} draft ctl text={c['text']!r} cls={c['cls']!r} "
                      f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']}")
            # try select enabled via popup OCR
            cands = [c for c in rc if c["cls"] == "wxWindowNR"
                     and c["lx"] > 200 and c["w"] <= 250]
            if cands:
                ctl = min(cands, key=lambda z: z["w"] * z["h"])
                r = ctl["rect"]
                click_rect(r)
                time.sleep(0.8)
                pops = [(cl, ti, re, hw) for cl, ti, re, hw in
                        __import__("harness.mixing_util", fromlist=["toplevel"]).toplevel(session.pid)
                        if cl == "wxWindowNR" and ti == "panel"]
                print(f"{LOG} draft pops={pops}")
                if pops:
                    pr = pops[-1][2]
                    import cv2
                    import numpy as np
                    sw, sh, buf = winutil.screen_grab()
                    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                                       cv2.COLOR_BGRA2BGR)
                    crop = img[pr[1]:pr[3], pr[0]:pr[2]]
                    ws = mdu.ocr_words_img(crop, scale=2, psm=6)
                    print(f"{LOG} draft popup words={ws} size={(pr[2]-pr[0],pr[3]-pr[1])}")
                    hit = next((w for w in ws if "enabled" in w[0].lower()), None)
                    if hit:
                        t, x, yw, ww, hh = hit
                        click_rect((pr[0] + x, pr[1] + yw,
                                    pr[0] + x + ww, pr[1] + yw + hh))
                        time.sleep(1.0)
                    else:
                        # fallback click row 1
                        mdu.popup_pick(session, pr, 1)
            y2, txt2 = c279.find_row(session, lambda t: "draft shield" in t,
                                     reset=False)
            print(f"{LOG} draft after row y={y2} txt={txt2!r}")
        # slice combo
        sliced1 = c286.slice_export(session, g1, "combo")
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
