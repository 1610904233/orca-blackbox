#!/usr/bin/env python3
# probe_295_calib.py — baseline sphere, set Fuzzy skin external /
# point_distance 0.6 / thickness 0.3 via Others, slice, analyze G-code.
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p295]"
KEYS = ("fuzzy_skin", "fuzzy_skin_point_distance", "fuzzy_skin_thickness",
        "fuzzy_skin_mode", "fuzzy_skin_noise_type", "fuzzy_skin_scale",
        "fuzzy_skin_octaves", "fuzzy_skin_persistence",
        "fuzzy_skin_first_layer", "fuzzy_skin_generator_mode",
        "layer_height", "print_settings_id", "filament_type")


def analyze(path, tag):
    txt = path.read_text(errors="replace")
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    print(f"{LOG} {tag} echo={echo} size={path.stat().st_size}")
    lines = txt.splitlines()
    layer = -1
    cur_type = None
    layer_objs = defaultdict(lambda: defaultdict(list))
    type_len = Counter()
    type_moves = Counter()
    type_layers = defaultdict(set)
    x = y = None
    bbox = [1e9, -1e9, 1e9, -1e9]
    for raw in lines:
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            layer += 1
            continue
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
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
            l = math.hypot(nx - x, ny - y) if x is not None else 0.0
            type_len[cur_type] += l
            type_moves[cur_type] += 1
            type_layers[cur_type].add(layer)
            if cur_type == "Outer wall":
                layer_objs[layer]["outer"].append((x, y, nx, ny, l))
            if cur_type and cur_type != "Custom":
                bbox[0] = min(bbox[0], nx); bbox[1] = max(bbox[1], nx)
                bbox[2] = min(bbox[2], ny); bbox[3] = max(bbox[3], ny)
        x, y = nx, ny
    print(f"{LOG} {tag} layers={layer+1} ext_moves={sum(type_moves.values())} "
          f"bbox={[round(v,3) for v in bbox]}")
    print(f"{LOG} {tag} type_len="
          f"{ {k: round(v,1) for k, v in sorted(type_len.items())} }")
    print(f"{LOG} {tag} type_moves={dict(type_moves)}")
    # outer wall geometry across layers
    outer_pts = []
    pts_by_layer = {}
    for l, d in sorted(layer_objs.items()):
        pts = []
        for x0, y0, x1, y1, ll in d["outer"]:
            if x0 is not None:
                pts.append((x0, y0))
            pts.append((x1, y1))
        pts_by_layer[l] = pts
        outer_pts.extend(pts)
    if outer_pts:
        cx = (min(p[0] for p in outer_pts) + max(p[0] for p in outer_pts)) / 2
        cy = (min(p[1] for p in outer_pts) + max(p[1] for p in outer_pts)) / 2
        radii = [math.hypot(px - cx, py - cy) for px, py in outer_pts]
        print(f"{LOG} {tag} outer center=({cx:.3f},{cy:.3f}) "
              f"radius min={min(radii):.3f} max={max(radii):.3f} "
              f"mean={sum(radii)/len(radii):.3f}")
    # per-layer sample: radius/spread, segment lengths
    seglens = []
    for l in sorted(pts_by_layer)[:8]:
        pts = pts_by_layer[l]
        if not pts:
            continue
        segs = layer_objs[l]["outer"]
        sl = [s[4] for s in segs if s[4] > 0]
        rr = [math.hypot(px - cx, py - cy) for px, py in pts] if outer_pts else []
        print(f"{LOG} {tag} L{l} outer segs={len(segs)} "
              f"len_med={sorted(sl)[len(sl)//2]:.3f} " if sl else
              f"{LOG} {tag} L{l} outer segs=0")
        if sl and rr:
            print(f"{LOG} {tag}   r=[{min(rr):.3f},{max(rr):.3f}] "
                  f"mean={sum(rr)/len(rr):.3f} "
                  f"seg_p10/p50/p90="
                  f"{sorted(sl)[max(0,int(len(sl)*0.1))]:.3f}/"
                  f"{sorted(sl)[len(sl)//2]:.3f}/"
                  f"{sorted(sl)[min(len(sl)-1,int(len(sl)*0.9))]:.3f}")
        seglens.extend(sl)
    if seglens:
        ss = sorted(seglens)
        print(f"{LOG} {tag} outer seg all n={len(ss)} "
              f"p10={ss[int(len(ss)*.1)]:.3f} p50={ss[len(ss)//2]:.3f} "
              f"p90={ss[int(len(ss)*.9)]:.3f} max={ss[-1]:.3f}")
    return {"echo": echo, "layers": layer + 1, "bbox": bbox,
            "type_len": dict(type_len), "type_moves": dict(type_moves),
            "type_layers": {k: len(v) for k, v in type_layers.items()},
            "pts_by_layer": pts_by_layer, "center": (cx, cy) if outer_pts else None,
            "outer_segs": {l: d["outer"] for l, d in layer_objs.items()}}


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


def select_fuzzy_external(session):
    from harness import process_panel as pp, winutil, mixing_util
    import m8x_290_skirt_draft_shield_combo as c290
    import cv2
    import numpy as np
    from harness import mix_dialog_util as mdu
    pp.neutralize_focus(session)
    y, txt = c290.find_row(
        session, lambda t: "fuzzy skin ~" in t or t.startswith("fuzzy skin "),
        max_down=30)
    print(f"{LOG} fuzzy row y={y} txt={txt!r}")
    if y is None:
        return False, None, None
    rc = c290.row_controls(session, y)
    print(f"{LOG} fuzzy controls="
          f"{[(c['text'], c['cls'], c['rect']) for c in rc]}")
    cands = [c for c in rc if c["cls"] == "wxWindowNR"
             and len(c["text"].strip()) > 0 and c["w"] >= 80]
    if not cands:
        return False, None, None
    ctl = cands[0]
    before = ctl["text"].strip()
    if "external" in before.lower():
        return True, before, before
    c290.click_rect(ctl["rect"])
    time.sleep(0.8)
    pops = [(cl, ti, re_, hw) for cl, ti, re_, hw in
            mixing_util.toplevel(session.pid)
            if cl == "wxWindowNR" and ti == "panel"]
    print(f"{LOG} fuzzy pops={pops}")
    if not pops:
        return False, before, None
    pr = pops[-1][2]
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    crop = img[pr[1]:pr[3], pr[0]:pr[2]]
    ws = mdu.ocr_words_img(crop, scale=2, psm=6)
    print(f"{LOG} fuzzy popup size={(pr[2]-pr[0],pr[3]-pr[1])} words={ws}")
    hit = next((w for w in ws if "external" in w[0].lower()), None)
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


def main():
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
    out_dir = Path(args.datadir).parent
    g0 = out_dir / "probe295_g0.gcode"
    g1 = out_dir / "probe295_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_sphere={add_sphere(session)}")
        info = m7.object_info_text(session)
        print(f"{LOG} info={info[:100]!r}")
        print(f"{LOG} baseline={c290.slice_export(session, g0, 'baseline')}")
        b0 = analyze(g0, "baseline") if g0.exists() else None

        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} scope global={c286.click_scope(session, 'Global')}")
        time.sleep(1.0)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        print(f"{LOG} others={pp.click_tab(session, 'Others', 'skirt', timeout_s=20.0)}")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        # dump fuzzy rows
        yf, tf = c290.find_row(session, lambda t: "fuzzy skin" in t,
                               max_down=30)
        print(f"{LOG} first fuzzy row y={yf} txt={tf!r}")
        # print nearby rows around fuzzy section
        for dy in range(-60, 260, 30):
            for yy, tt in c290.rows_now(session):
                if yf is not None and abs(yy - (yf + dy)) <= 12:
                    print(f"{LOG} fuzzy area {yy}: {tt!r}")
        print(f"{LOG} fuzzy section rows={[r for r in c290.rows_now(session) if 'fuzzy' in r[1].lower()]}")
        # select external
        ok_f, fb, fa = select_fuzzy_external(session)
        print(f"{LOG} fuzzy external ui={ok_f} {fb!r}->{fa!r}")
        # point distance
        ok_pd, old_pd, new_pd, txt_pd = c290.set_float_checked(
            session, lambda t: "fuzzy skin point distance" in t, "0.6",
            "fuzzy_point_distance")
        print(f"{LOG} point_distance ok={ok_pd} {old_pd!r}->{new_pd!r} txt={txt_pd!r}")
        # thickness
        ok_th, old_th, new_th, txt_th = c290.set_float_checked(
            session, lambda t: "fuzzy skin thickness" in t, "0.3",
            "fuzzy_thickness")
        print(f"{LOG} thickness ok={ok_th} {old_th!r}->{new_th!r} txt={txt_th!r}")

        print(f"{LOG} combo={c290.slice_export(session, g1, 'combo')}")
        b1 = analyze(g1, "combo") if g1.exists() else None
        if b0 and b1:
            # radial deviation vs baseline per-layer nominal radius
            print(f"{LOG} baseline outer types len="
                  f"{ {k: round(v,1) for k,v in b0['type_len'].items()} }")
            # compare non-outer lengths
            diffs = {}
            for k in set(b0["type_len"]) | set(b1["type_len"]):
                if k == "Outer wall":
                    continue
                v0 = b0["type_len"].get(k, 0.0)
                v1 = b1["type_len"].get(k, 0.0)
                if abs(v0 - v1) > 0.5:
                    diffs[k] = (round(v0, 2), round(v1, 2))
            print(f"{LOG} non-outer type_len diffs={diffs}")
            # per-layer baseline nominal radius and combo deviation
            cx, cy = b0["center"]
            devs = []
            seg_combo = []
            for l, pts in b1["pts_by_layer"].items():
                base_pts = b0["pts_by_layer"].get(l, [])
                if not base_pts:
                    continue
                r0 = sum(math.hypot(x - cx, y - cy) for x, y in base_pts) / len(base_pts)
                rr = [math.hypot(x - cx, y - cy) for x, y in pts]
                if rr:
                    devs.extend(r - r0 for r in rr)
                seg_combo.extend(s[4] for s in b1["outer_segs"].get(l, []) if s[4] > 0)
            if devs:
                devs_s = sorted(devs)
                print(f"{LOG} combo radial deviation n={len(devs)} "
                      f"min={devs_s[0]:.3f} p10={devs_s[int(len(devs_s)*.1)]:.3f} "
                      f"p50={devs_s[len(devs_s)//2]:.3f} "
                      f"p90={devs_s[int(len(devs_s)*.9)]:.3f} "
                      f"max={devs_s[-1]:.3f}")
            if seg_combo:
                ss = sorted(seg_combo)
                print(f"{LOG} combo outer seg n={len(ss)} "
                      f"p10={ss[int(len(ss)*.1)]:.3f} p50={ss[len(ss)//2]:.3f} "
                      f"p90={ss[int(len(ss)*.9)]:.3f}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
