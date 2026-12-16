#!/usr/bin/env python3
# probe_271_calib.py — calibrate #271 (3DBenchy; Speed > Other layers):
# set outer_wall_speed=100 / inner_wall_speed=150 / sparse_infill_speed=200 /
# top_surface_speed=120 / small_perimeter_threshold=10 /
# small_perimeter_speed=50, slice combo (baseline reused from
# m8x_262_g0.gcode) and analyze per-type F + small perimeter loops. diag-only.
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

LOG = "[p271cal]"
WANT_KEYS = ("outer_wall_speed", "inner_wall_speed", "sparse_infill_speed",
             "top_surface_speed", "small_perimeter_threshold",
             "small_perimeter_speed", "travel_speed",
             "internal_solid_infill_speed", "gap_infill_speed",
             "bridge_speed", "internal_bridge_speed")
OCR_BUDGET = 130
_ocr_used = [0]


def parse_gcode(txt):
    echo = {}
    for k in WANT_KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    layers = defaultdict(list)
    cur_z = 0.0
    cur_type = None
    f_now = None
    x = y = None
    for raw in txt.splitlines():
        s = raw.strip()
        m = re.match(r";TYPE:(.+)$", s)
        if m:
            cur_type = m.group(1).strip()
            continue
        m = re.match(r";Z:([0-9.]+)", s)
        if m:
            cur_z = float(m.group(1))
            continue
        if not s.startswith(("G0 ", "G1 ")):
            continue
        mf = re.search(r"\bF(-?[0-9.]+)", s)
        if mf:
            f_now = float(mf.group(1))
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        me = re.search(r"\bE(-?[0-9.]+)", s)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y) if x is not None else 0.0
        ext = me is not None and float(me.group(1)) > 0
        layers[cur_z].append(dict(x0=x, y0=y, x=nx, y=ny, l=l,
                                  t=cur_type if ext else "TRAVEL",
                                  f=round(f_now or 0)))
        x, y = nx, ny
    return echo, layers


def type_f_hist(layers, min_len=0.3, zmin=0.0):
    out = defaultdict(Counter)
    for z, segs in layers.items():
        if z < zmin - 1e-6:
            continue
        for s in segs:
            if s["l"] >= min_len:
                out[s["t"]][s["f"]] += s["l"]
    return out


def dominant(hist, t):
    c = hist.get(t, Counter())
    tot = sum(c.values())
    if not c:
        return None, 0.0
    f, ln = c.most_common(1)[0]
    return f, ln / tot if tot else 0.0


def wall_chains(segs, fmin=None, max_f=None, types=("Outer wall",
                                                    "Inner wall")):
    """Endpoint-connected wall chains (consecutive order, travel breaks)."""
    chains = []
    cur = []
    for s in segs:
        if s["t"] not in types:
            cur = []
            continue
        if s["l"] <= 1e-6:
            continue
        ok = True
        if cur and math.hypot(s["x0"] - cur[-1]["x"],
                              s["y0"] - cur[-1]["y"]) > 0.05:
            ok = False
        if fmin is not None and s["f"] < fmin:
            ok = False
        if max_f is not None and s["f"] > max_f:
            ok = False
        if not ok:
            if cur:
                chains.append(cur)
            cur = []
        cur.append(s)
    if cur:
        chains.append(cur)
    return chains


def analyze(txt):
    echo, layers = parse_gcode(txt)
    # exclude first layer from speed histogram (initial layer speeds)
    hist = type_f_hist(layers, min_len=0.5, zmin=0.3)
    dom = {t: dominant(hist, t) for t in
           ("Outer wall", "Inner wall", "Sparse infill", "Top surface",
            "Overhang wall", "Internal solid infill", "Gap infill",
            "Bridge", "Internal Bridge", "Bottom surface",
            "Internal Bridge", "TRAVEL")}
    # wall chains with F==3000 on non-first layers
    low_chains = []
    for z, segs in layers.items():
        if z < 0.3:
            continue
        for c in wall_chains(segs, fmin=2990, max_f=3010):
            L = sum(s["l"] for s in c)
            low_chains.append((round(z, 2), round(L, 2), len(c),
                               c[0]["t"]))
    # all wall chain lengths for F>3010 (normal)
    norm_lens = []
    for z, segs in layers.items():
        if z < 0.3:
            continue
        for c in wall_chains(segs):
            L = sum(s["l"] for s in c)
            if c and abs(c[0]["f"] - 3000) > 10:
                norm_lens.append(L)
    return dict(echo=echo, nlayers=len(layers),
                type_len=Counter({t: sum(s["l"] for segs in layers.values()
                                         for s in segs if s["t"] == t)
                                  for t in ("Outer wall", "Inner wall",
                                            "Sparse infill", "Top surface",
                                            "Overhang wall", "Bridge",
                                            "Internal Bridge",
                                            "Internal solid infill",
                                            "Gap infill", "Bottom surface")}),
                hist={t: dict(c.most_common(5)) for t, c in hist.items()},
                dom=dom, low_chains=low_chains,
                norm_wall_len_max=max(norm_lens) if norm_lens else 0,
                norm_wall_n=len(norm_lens))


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


def find_row(session, matcher, max_down=26):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = speed_viewport(session)
    if not vp:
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


def edit_near_row(session, y_row, tol=30):
    from harness import process_panel as pp
    f = pp.frect(session)
    best = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "Edit" or not pp.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        if not (40 <= w <= 140 and 12 <= hh <= 26):
            continue
        cy = (r[1] + r[3]) // 2 - f[1]
        if abs(cy - y_row) <= tol and 180 <= lx <= 340:
            if best is None or abs(cy - y_row) < best[0]:
                best = (abs(cy - y_row), r, h)
    return (best[1], best[2]) if best else (None, None)


def set_row(session, matcher, value, tag):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    rect, y_row, txt = find_row(session, matcher)
    print(f"{LOG} {tag} row {txt!r} rect={rect} y={y_row}")
    if not y_row:
        return False, None, None
    r, h = edit_near_row(session, y_row)
    if not h:
        print(f"{LOG} {tag} no edit near y={y_row}")
        return False, None, None
    old = mdu.edit_value(h)
    new = pp.real_edit_set(session, r, h, value)
    pp.neutralize_focus(session)
    return bool(new and new.startswith(value)), old, new


def set_small_threshold(session, value="10"):
    """'Small perimeters threshold' wraps over 2 OCR lines (Small perimeters
    / 0 / threshold) — find the threshold word near a small/perimeter word
    and pick the nearby Edit currently showing 0."""
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = speed_viewport(session)
    if not vp:
        return False, None, None
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    f = pp.frect(session)
    for i in range(26):
        _ocr_used[0] += 1
        if _ocr_used[0] > OCR_BUDGET:
            print(f"{LOG} OCR budget exceeded")
            return False, None, None
        words = pp.ocr_band(session)
        ths = [(w, x, y + hh // 2) for w, x, y, ww, hh in words
               if "threshold" in w.lower()]
        smalls = [(w, x, y + hh // 2) for w, x, y, ww, hh in words
                  if "small" in w.lower() or "perim" in w.lower()]
        hit = None
        for tw, tx, ty in ths:
            for sw, sx, sy in smalls:
                if abs(ty - sy) <= 35:
                    hit = ((ty + sy) // 2, tw, sw, ty, sy)
                    break
            if hit:
                break
        if hit:
            y_mid = hit[0]
            print(f"{LOG} threshold words hit={hit}")
            cands = []
            for t, c, r, h, lx, ly in pp.kids(session):
                if c != "Edit" or not pp.user32.IsWindowVisible(h):
                    continue
                w, hh = r[2] - r[0], r[3] - r[1]
                if not (40 <= w <= 140 and 12 <= hh <= 26):
                    continue
                cy = (r[1] + r[3]) // 2 - f[1]
                if 180 <= lx <= 340 and abs(cy - y_mid) <= 35:
                    val = mdu.edit_value(h)
                    cands.append((abs(cy - y_mid),
                                  (val == "0"), r, h, val))
                    print(f"{LOG}   cand cy={cy} val={val!r} r={r}")
            if not cands:
                break
            cands.sort(key=lambda q: (not q[1], q[0]))
            _d, _z, r, h, old = cands[0]
            new = pp.real_edit_set(session, r, h, value)
            pp.neutralize_focus(session)
            print(f"{LOG} small_perimeter_threshold {old!r}->{new!r}")
            return bool(new and new.startswith(value)), old, new
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    print(f"{LOG} small_perimeter_threshold not found")
    return False, None, None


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
    g0 = Path(args.datadir).parent / "m8x_262_g0.gcode"
    g1 = Path(args.datadir).parent / "probe271_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={add_benchy(session)} "
              f"base_g0={g0.exists()}")
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        print(f"{LOG} adv={c266.open_strength_page(session)}")
        tab = pp.click_tab(session, "Speed", "first layer")
        print(f"{LOG} speed_tab={tab}")
        if not tab:
            return 1
        # dump bands across Speed page (rows y + text)
        pp.neutralize_focus(session)
        vp = speed_viewport(session)
        print(f"{LOG} speed_vp={vp}")
        if vp:
            pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
            time.sleep(0.8)
        for k in range(7):
            words = pp.ocr_band(session)
            rows = {}
            for w, x, y, ww, hh in words:
                rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
            out = []
            for _key, v in sorted(rows.items()):
                toks = sorted(v, key=lambda q: q[1])
                out.append((toks[0][2] + toks[0][4] // 2,
                            " ".join(t[0] for t in toks)))
            print(f"{LOG} band[{k}]={out}")
            if vp:
                pp.wheel_viewport(session, vp, 2, delta=-120)
                time.sleep(0.45)

        sets = [
            ("outer_wall_speed", lambda t: "outer wall" in t, "100"),
            ("inner_wall_speed", lambda t: "inner wall" in t, "150"),
            ("sparse_infill_speed", lambda t: "sparse infill" in t, "200"),
            ("top_surface_speed", lambda t: "top surface" in t, "120"),
            ("small_perimeter_speed",
             lambda t: "small perimeter" in t and "threshold" not in t,
             "50"),
        ]
        res = {}
        for tag, matcher, val in sets:
            ok, old, new = set_row(session, matcher, val, tag)
            print(f"{LOG} {tag} {old!r}->{new!r} ok={ok}")
            res[tag] = (ok, old, new)
            time.sleep(1.5)
        ok, old, new = set_small_threshold(session, "10")
        print(f"{LOG} small_perimeter_threshold {old!r}->{new!r} ok={ok}")
        res["small_perimeter_threshold"] = (ok, old, new)
        time.sleep(1.5)
        print(f"{LOG} ui_ok={all(v[0] for v in res.values())} res={res}")
        if not all(v[0] for v in res.values()):
            return 1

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
        ok1, _ = export_and_check(session, g1, timeout_s=120)
        print(f"{LOG} combo slice={sliced1} export={ok1}")
        if ok1:
            a0 = analyze(g0.read_text(errors="replace"))
            a1 = analyze(g1.read_text(errors="replace"))
            print(f"{LOG} base echo={a0['echo']}")
            print(f"{LOG} combo echo={a1['echo']}")
            print(f"{LOG} base dom={a0['dom']}")
            print(f"{LOG} combo dom={a1['dom']}")
            print(f"{LOG} base hist="
                  f"{ {k: v for k, v in a0['hist'].items() if k in ('Outer wall', 'Inner wall', 'Sparse infill', 'Top surface')} }")
            print(f"{LOG} combo hist="
                  f"{ {k: v for k, v in a1['hist'].items() if k in ('Outer wall', 'Inner wall', 'Sparse infill', 'Top surface')} }")
            print(f"{LOG} combo low_chains(F3000) n={len(a1['low_chains'])} "
                  f"sample={a1['low_chains'][:20]}")
            print(f"{LOG} combo norm_wall_n={a1['norm_wall_n']} "
                  f"max_len={a1['norm_wall_len_max']:.2f}")
            # other feature hist diffs
            for t in ("Overhang wall", "Internal solid infill", "Gap infill",
                      "Bridge", "Internal Bridge", "Bottom surface"):
                if a0["hist"].get(t) != a1["hist"].get(t):
                    print(f"{LOG} OTHER DIFF {t}: {a0['hist'].get(t)} -> "
                          f"{a1['hist'].get(t)}")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
