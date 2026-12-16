#!/usr/bin/env python3
# probe_274_calib.py — calibrate #274 (3DBenchy; Speed > Acceleration):
# baseline slice/export, set 6 accelerations via UI, reslice and compare
# header echo + per-feature/travel acceleration commands + geometry/F.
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

LOG = "[p274cal]"
KEYS = ("default_acceleration", "initial_layer_acceleration",
        "outer_wall_acceleration", "inner_wall_acceleration",
        "bridge_acceleration", "sparse_infill_acceleration",
        "internal_solid_infill_acceleration", "top_surface_acceleration",
        "travel_acceleration", "initial_layer_travel_acceleration",
        "accel_to_decel_enable", "slow_down_for_layer_cooling",
        "outer_wall_speed", "inner_wall_speed", "sparse_infill_speed",
        "travel_speed")
OCR_BUDGET = 280
_ocr_used = [0]


def parse_echo(txt):
    out = {}
    for line in txt.splitlines():
        s = line.strip()
        for k in KEYS:
            p = f"; {k} = "
            if s.startswith(p):
                out[k] = s[len(p):].strip()
    return out


def parse_accel_gcode(txt):
    echo = parse_echo(txt)
    moves = []
    limits = Counter()
    cur_z = 0.0
    cur_type = None
    accel = None
    x = y = None
    f_now = None
    zs = set()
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
            zs.add(cur_z)
            continue
        m = re.search(r"SET_VELOCITY_LIMIT ACCEL=(\d+)"
                      r"\s+ACCEL_TO_DECEL=(\d+)", s)
        if m:
            accel = int(m.group(1))
            limits[(int(m.group(1)), int(m.group(2)))] += 1
            continue
        m = re.match(r"M204\s+S(\d+)", s)
        if m:
            accel = int(m.group(1))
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
        moves.append(dict(z=round(cur_z, 3), t=cur_type, acc=accel,
                          g=g, l=l, f=round(f_now or 0),
                          epos=epos, no_e=(me is None)))
        x, y = nx, ny
    fz = None
    for mv in moves:
        if (mv["epos"] and mv["l"] > 0.5
                and mv["t"] in ("Outer wall", "Inner wall")):
            fz = mv["z"]
            break
    if fz is None:
        fz = min(mv["z"] for mv in moves) if moves else 0.0
    ext = defaultdict(lambda: defaultdict(lambda: [0, 0.0]))
    trv = defaultdict(lambda: defaultdict(lambda: [0, 0.0]))
    arc = defaultdict(Counter)
    trv_ctx = defaultdict(Counter)
    lays = {}
    for mv in moves:
        z = mv["z"]
        fl = "first" if abs(z - fz) < 1e-6 else "other"
        is_ext = mv["epos"] and mv["l"] > 0.5
        if is_ext:
            lays.setdefault(z, []).append(
                (mv["t"], round(mv["l"], 3), mv["f"]))
            rec = ext[(fl, mv["t"])][mv["acc"]]
            rec[0] += 1
            rec[1] += mv["l"]
        elif mv["no_e"] and mv["l"] > 1e-6:
            if mv["g"] in ("G2", "G3"):
                arc[fl][mv["acc"]] += 1
            else:
                rec = trv[fl][mv["acc"]]
                rec[0] += 1
                rec[1] += mv["l"]
                trv_ctx[fl][(mv["t"], mv["acc"])] += 1
    return dict(echo=echo, ext=ext, trv=trv, arc=arc,
                trv_ctx=trv_ctx, limits=limits, lays=lays,
                zs=sorted(zs), first_z=fz)


def summarize(tag, a):
    print(f"{LOG} {tag} echo_accel="
          f"{ {k: a['echo'].get(k) for k in KEYS[:10]} }")
    print(f"{LOG} {tag} limits={a['limits'].most_common(12)}")
    for k in sorted(a["ext"], key=lambda q: (q[0], str(q[1]))):
        vals = {ac: (v[0], round(v[1], 1))
                for ac, v in sorted(a["ext"][k].items())}
        print(f"{LOG} {tag} EXT {k}: {vals}")
    for fl in ("first", "other"):
        vals = {ac: (v[0], round(v[1], 1))
                for ac, v in sorted(a["trv"][fl].items())}
        print(f"{LOG} {tag} TRAVEL {fl}: {vals}")
        print(f"{LOG} {tag} TRAVEL_CTX {fl}: "
              f"{dict(a['trv_ctx'][fl].most_common(12))}")
        print(f"{LOG} {tag} ARC {fl}: {dict(a['arc'][fl])}")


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


def find_row(session, matcher, max_down=40):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = speed_viewport(session)
    if not vp:
        print(f"{LOG} no viewport")
        return None, None, ""
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    last_join = ""
    f = pp.frect(session)
    for i in range(max_down):
        _ocr_used[0] += 1
        if _ocr_used[0] > OCR_BUDGET:
            print(f"{LOG} OCR budget exceeded ({_ocr_used[0]}/{OCR_BUDGET})")
            return None, None, ""
        words = pp.ocr_band(session)
        rows = {}
        for w, x, y, ww, hh in words:
            rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
        for key in sorted(rows):
            toks = sorted(rows[key], key=lambda t: t[1])
            txt = " ".join(t[0] for t in toks)
            if matcher(txt.lower()):
                y_row = toks[0][2] + toks[0][4] // 2
                rect = (toks[0][1], toks[0][2],
                        toks[-1][1] + toks[-1][3],
                        toks[-1][2] + toks[-1][4])
                return rect, y_row, txt
        join = " ".join(w for w, *_ in words)
        if join != last_join:
            print(f"{LOG} scan[{i}] {join[:130]!r}")
            last_join = join
        vp = speed_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, None, ""


def set_row(session, matcher, value, tag):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    rect, y_row, txt = find_row(session, matcher)
    print(f"{LOG} {tag} row {txt!r} rect={rect} y={y_row}")
    if not y_row:
        return False, None, None
    f = pp.frect(session)
    best = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "Edit" or not pp.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        if not (30 <= w <= 140 and 12 <= hh <= 26):
            continue
        cy = (r[1] + r[3]) // 2 - f[1]
        if abs(cy - y_row) <= 30 and 180 <= lx <= 340:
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
    from m2_slice_chain import wait_slicing_done
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)
    import m8x_266_wall_loops_thin_wall_combo as c266

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g0 = Path(args.datadir).parent / "probe274_g0.gcode"
    g1 = Path(args.datadir).parent / "probe274_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={add_benchy(session)}")
        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=300)
        ok0, _b0 = export_and_check(session, g0, timeout_s=120)
        print(f"{LOG} baseline slice={sliced0} export={ok0}")
        a0 = parse_accel_gcode(g0.read_text(errors="replace")) if ok0 else None
        if a0:
            summarize("base", a0)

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

        settings = [
            ("default_acceleration",
             lambda t: "normal printing" in t and "10000" in t, "3000"),
            ("outer_wall_acceleration",
             lambda t: "outer wall" in t and "5000" in t, "2000"),
            ("inner_wall_acceleration",
             lambda t: "inner wall" in t and "10000" in t, "4000"),
            ("sparse_infill_acceleration",
             lambda t: "sparse infill" in t and "100%" in t, "5000"),
            ("initial_layer_acceleration",
             lambda t: ("first layer" in t and "500" in t
                        and "infill" not in t and "travel" not in t), "500"),
            ("travel_acceleration",
             lambda t: ("travel" in t and "10000" in t
                        and "first" not in t), "8000"),
        ]
        res = {}
        for tag, matcher, val in settings:
            ok, old, new = set_row(session, matcher, val, tag)
            print(f"{LOG} {tag} {old!r}->{new!r} ok={ok}")
            res[tag] = (ok, old, new)
            time.sleep(1.5)
        ui_ok = all(v[0] for v in res.values())
        print(f"{LOG} ui_ok={ui_ok} res={res}")
        if not ui_ok:
            return 1
        time.sleep(2.0)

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
            a1 = parse_accel_gcode(g1.read_text(errors="replace"))
            summarize("combo", a1)
            diff_l = [z for z in sorted(set(a0["lays"]) | set(a1["lays"]))
                      if a0["lays"].get(z) != a1["lays"].get(z)]
            print(f"{LOG} geom/F diff layers={len(diff_l)} "
                  f"first={diff_l[:8]} total={len(a0['lays'])}/{len(a1['lays'])}")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
