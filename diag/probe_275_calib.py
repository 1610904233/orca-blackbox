#!/usr/bin/env python3
# probe_275_calib.py — calibrate #275 (Cylinder; Speed > Jerk(XY)):
# baseline slice/export, set 6 jerk values via UI (full-panel OCR because the
# jerk rows sit below the fixed 700-800 OCR band at max scroll), reslice and
# compare header echo, G-code commands, geometry/F.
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

LOG = "[p275cal]"
KEYS = ("default_jerk", "initial_layer_jerk", "outer_wall_jerk",
        "inner_wall_jerk", "infill_jerk", "top_surface_jerk",
        "travel_jerk", "first_layer_travel_jerk",
        "machine_max_jerk_x", "machine_max_jerk_y", "machine_max_jerk_z",
        "default_acceleration", "initial_layer_acceleration",
        "outer_wall_acceleration", "inner_wall_acceleration",
        "sparse_infill_acceleration", "travel_acceleration",
        "outer_wall_speed", "inner_wall_speed", "sparse_infill_speed",
        "travel_speed")
OCR_BUDGET = 300
_ocr_used = [0]


def parse_echo(txt):
    out = {}
    for line in txt.splitlines():
        s = line.strip()
        for k in KEYS:
            pref = f"; {k} = "
            if s.startswith(pref):
                out[k] = s[len(pref):].strip()
    return out


def parse_gcode(txt):
    echo = parse_echo(txt)
    body_jerk = []
    limits = Counter()
    m204 = Counter()
    cur_z = 0.0
    cur_type = None
    x = y = None
    f_now = None
    ext = defaultdict(lambda: defaultdict(lambda: [0, 0.0]))
    trv = defaultdict(Counter)
    type_len = defaultdict(float)
    type_flen = defaultdict(lambda: defaultdict(float))
    bbox = [1e9, 1e9, -1e9, -1e9]
    nlayers = set()
    ext_tot = 0.0
    moves_count = 0
    for raw in txt.splitlines():
        s = raw.strip()
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            continue
        if s.startswith(";Z:"):
            try:
                cur_z = float(s[3:])
            except ValueError:
                pass
            continue
        low = s.lower()
        if not s.startswith(";") and ("jerk" in low or "m205" in low
                                      or "square_corner" in low
                                      or "scv" in low):
            body_jerk.append(s[:120])
        m = re.match(r"M204\s+S(\d+)", s)
        if m:
            m204[int(m.group(1))] += 1
            continue
        m = re.search(r"SET_VELOCITY_LIMIT ACCEL=(\d+)"
                      r"\s+ACCEL_TO_DECEL=(\d+)", s)
        if m:
            limits[(int(m.group(1)), int(m.group(2)))] += 1
            continue
        mg = re.match(r"(G0|G1|G2|G3)\b(.*)$", s)
        if not mg:
            continue
        g = mg.group(1)
        rest = mg.group(2)
        mf = re.search(r"\bF(-?[0-9.]+)", rest)
        if mf:
            f_now = float(mf.group(1))
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y) if x is not None else 0.0
        epos = me is not None and float(me.group(1)) > 0
        moves_count += 1
        if epos and l > 0.5:
            z = round(cur_z, 3)
            nlayers.add(z)
            type_len[cur_type] += l
            type_flen[cur_type][round(f_now or 0)] += l
            ext_tot += l
            if cur_type != "Custom":
                bbox[0] = min(bbox[0], x, nx)
                bbox[1] = min(bbox[1], y, ny)
                bbox[2] = max(bbox[2], x, nx)
                bbox[3] = max(bbox[3], y, ny)
            fl = "first" if z < 0.3 else "other"
            rec = ext[(fl, cur_type)][round(f_now or 0)]
            rec[0] += 1
            rec[1] += l
        elif me is None and l > 0.5:
            fl = "first" if round(cur_z, 3) < 0.3 else "other"
            trv[fl][round(f_now or 0)] += 1
        x, y = nx, ny
    type_dom = {t: max(d.items(), key=lambda kv: kv[1])[0]
                for t, d in type_flen.items() if type_len[t] > 50}
    return dict(echo=echo, body_jerk=body_jerk, limits=limits,
                m204=m204, ext=ext, trv=trv, type_len=dict(type_len),
                type_dom=type_dom, bbox=bbox, nlayers=len(nlayers),
                zmax=max(nlayers) if nlayers else 0.0,
                ext_tot=ext_tot, moves_count=moves_count)


def add_cylinder(session):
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
    ok = m7.click_menu_row(session, shwnd, shmenu, "Cylinder") is not None
    m7.dismiss_menus(session)
    time.sleep(2.0)
    return ok


def open_speed_page(session):
    from harness import process_panel as pp
    for attempt in range(3):
        tab = pp.click_tab(session, "Speed", "first layer")
        print(f"{LOG} Speed tab attempt{attempt}={tab}")
        if tab:
            return True
        time.sleep(1.5)
    return False


def speed_viewport(session):
    from harness import process_panel as pp
    vp = pp.options_viewport(session)
    if vp:
        return vp
    cands = [(r, h) for t, c, r, h, lx, ly in pp.kids(session)
             if c == "wxWindowNR" and t.strip() == "panel"
             and 380 <= (r[2] - r[0]) <= 440
             and 50 <= (r[3] - r[1]) <= 600 and lx < 430]
    return max(cands, key=lambda rh: rh[0][1]) if cands else None


def full_rows(session, y0=650, y1=1045):
    from harness import process_panel as pp, mix_dialog_util as mdu
    from harness.anchors import capture_bgr
    img = capture_bgr(session)
    crop = img[y0:y1, 0:430]
    out = []
    for psm in (6, 11):
        words = mdu.ocr_words_img(crop, scale=3, psm=psm)
        rows = {}
        for w, x, y, ww, hh in words:
            rows.setdefault(round((y + y0) / 8), []).append(
                (w, x, y + y0, ww, hh))
        for _key, v in sorted(rows.items()):
            toks = sorted(v, key=lambda q: q[1])
            out.append((toks[0][2] + toks[0][4] // 2,
                        " ".join(t[0] for t in toks)))
    return out


def set_y(session, y_row, value, tag):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    f = pp.frect(session)
    best = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "Edit" or not pp.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        if not (30 <= w <= 140 and 12 <= hh <= 26):
            continue
        cy = (r[1] + r[3]) // 2 - f[1]
        if abs(cy - y_row) <= 25 and 180 <= lx <= 340:
            if best is None or abs(cy - y_row) < best[0]:
                best = (abs(cy - y_row), r, h)
    if not best:
        print(f"{LOG} {tag} no edit near y={y_row}")
        return False, None, None
    r, h = best[1], best[2]
    old = mdu.edit_value(h)
    new = pp.real_edit_set(session, r, h, value)
    pp.neutralize_focus(session)
    return bool(new and new.startswith(value)), old, new


def main() -> int:
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp
    from m2_slice_chain import wait_slicing_done
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)
    import m8x_266_wall_loops_thin_wall_combo as c266

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g0 = Path(args.datadir).parent / "probe275_g0.gcode"
    g1 = Path(args.datadir).parent / "probe275_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_cyl={add_cylinder(session)}")
        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=300)
        ok0, _b0 = export_and_check(session, g0, timeout_s=120)
        print(f"{LOG} baseline slice={sliced0} export={ok0}")
        a0 = parse_gcode(g0.read_text(errors="replace")) if ok0 else None
        if a0:
            print(f"{LOG} base echo="
                  f"{ {k: a0['echo'].get(k) for k in KEYS[:10]} }")
            print(f"{LOG} base body_jerk={a0['body_jerk']} "
                  f"m204={dict(a0['m204'])} limits={a0['limits'].most_common(8)}")
            print(f"{LOG} base geom layers={a0['nlayers']} zmax={a0['zmax']:.2f} "
                  f"bbox={[round(v, 2) for v in a0['bbox']]} "
                  f"ext={a0['ext_tot']:.1f} moves={a0['moves_count']} "
                  f"dom={a0['type_dom']}")
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        ok_adv = False
        try:
            ok_adv = c266.open_strength_page(session)
        except Exception as ex:
            print(f"{LOG} open_strength err={ex!r}")
        ok_speed = open_speed_page(session)
        print(f"{LOG} adv={ok_adv} speed_tab={ok_speed}")
        if not ok_speed:
            return 1
        pp.neutralize_focus(session)
        vp = speed_viewport(session)
        print(f"{LOG} vp={vp}")
        if vp:
            pp.wheel_viewport(session, vp, 40, delta=-120)
            time.sleep(0.8)
        rows = full_rows(session)
        print(f"{LOG} bottom rows={rows}")
        wanted = [
            ("default_jerk", lambda t: t.startswith("default 0"), "8"),
            ("outer_wall_jerk",
             lambda t: "outer wall 9" in t, "5"),
            ("inner_wall_jerk",
             lambda t: "inner wall 9" in t, "6"),
            ("infill_jerk",
             lambda t: t.startswith("infill 9"), "9"),
            ("initial_layer_jerk",
             lambda t: ("first layer 9" in t and "travel" not in t), "4"),
            ("travel_jerk",
             lambda t: ("travel 12" in t and "first" not in t), "10"),
        ]
        res = {}
        for tag, matcher, val in wanted:
            hit = next(((y, txt) for y, txt in rows
                        if matcher(txt.lower())), None)
            print(f"{LOG} {tag} hit={hit}")
            if not hit:
                res[tag] = (False, None, None)
                continue
            ok, old, new = set_y(session, hit[0], val, tag)
            print(f"{LOG} {tag} {old!r}->{new!r} ok={ok} row={hit[1]!r}")
            res[tag] = (ok, old, new)
            time.sleep(1.5)
        print(f"{LOG} ui_ok={all(v[0] for v in res.values())} res={res}")
        if not all(v[0] for v in res.values()):
            return 1
        time.sleep(2.5)
        state = m7.wait_slice_button_ready(session, timeout_s=120)
        print(f"{LOG} slice button state={state!r}")
        if state == "done":
            started = m7.click_slice_again(session)
            time.sleep(8.0)
            sliced1 = bool(started) and wait_slicing_done(
                session, timeout_s=300)[0]
            time.sleep(1.5)
        else:
            sliced1 = slice_and_wait(session, model_arrived=True,
                                     timeout_s=300)
        ok1, _b1 = export_and_check(session, g1, timeout_s=120)
        print(f"{LOG} combo slice={sliced1} export={ok1}")
        if ok1 and a0:
            a1 = parse_gcode(g1.read_text(errors="replace"))
            print(f"{LOG} combo echo="
                  f"{ {k: a1['echo'].get(k) for k in KEYS[:10]} }")
            print(f"{LOG} combo body_jerk={a1['body_jerk']} "
                  f"m204={dict(a1['m204'])} limits={a1['limits'].most_common(10)}")
            print(f"{LOG} combo geom layers={a1['nlayers']} zmax={a1['zmax']:.2f} "
                  f"bbox={[round(v, 2) for v in a1['bbox']]} "
                  f"ext={a1['ext_tot']:.1f} moves={a1['moves_count']} "
                  f"dom={a1['type_dom']}")
            for t in sorted(set(a0["type_len"]) | set(a1["type_len"])):
                print(f"{LOG} typelen {t}: "
                      f"{a0['type_len'].get(t, 0):.1f}->{a1['type_len'].get(t, 0):.1f} "
                      f"domF {a0['type_dom'].get(t)}->{a1['type_dom'].get(t)}")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
