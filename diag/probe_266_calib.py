#!/usr/bin/env python3
# probe_266_calib.py — calibrate #266 (wall_loops=4 + detect_thin_wall=1 on
# 3DBenchy): drive the Strength page UI, slice baseline + combo, export and
# print structural G-code stats (wall chain loops, closure, widths, bbox).
# diag-only.
import math
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p266cal]"
KEYS = ("wall_loops", "detect_thin_wall", "wall_generator",
        "detect_overhang_wall", "inner_wall_line_width",
        "outer_wall_line_width")


def parse_gcode(txt):
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    layers = {}
    cur_z = 0.0
    cur_type = None
    cur_w = None
    x = y = None
    layers[0.0] = []
    for raw in txt.splitlines():
        s = raw.strip()
        m = re.match(r";TYPE:(.+)$", s)
        if m:
            cur_type = m.group(1).strip()
            continue
        m = re.match(r";WIDTH:([0-9.]+)", s)
        if m:
            cur_w = float(m.group(1))
            continue
        m = re.match(r";Z:([0-9.]+)", s)
        if m:
            cur_z = float(m.group(1))
            layers.setdefault(cur_z, [])
            continue
        if not s.startswith(("G0 ", "G1 ")):
            continue
        mx = re.search(r"\bX(-?[0-9.]+)", s)
        my = re.search(r"\bY(-?[0-9.]+)", s)
        me = re.search(r"\bE(-?[0-9.]+)", s)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        ev = layers.setdefault(cur_z, [])
        if me is not None and float(me.group(1)) > 0:
            seg = dict(x0=x, y0=y, x=nx, y=ny, e=float(me.group(1)),
                       t=cur_type, w=cur_w,
                       l=math.hypot(nx - x, ny - y) if x is not None else 0.0)
            ev.append(("ext", seg))
        else:
            ev.append(("move",))
        x, y = nx, ny
    return echo, layers


def chains_of(events, types, touch=0.05):
    """Consecutive extrusion chains of `types` (travel/other types break)."""
    chains = []
    cur = None
    for ev in events:
        if ev[0] != "ext":
            cur = None
            continue
        s = ev[1]
        if s["t"] not in types:
            cur = None
            continue
        if cur is not None and math.hypot(s["x0"] - cur[-1]["x"],
                                         s["y0"] - cur[-1]["y"]) <= touch:
            cur.append(s)
        else:
            cur = [s]
            chains.append(cur)
    return chains


def closure(chains, cl_tol=0.1, min_len=0.5):
    tot = closed = 0
    gaps = []
    for c in chains:
        length = sum(s["l"] for s in c)
        if length < min_len:
            continue
        tot += 1
        gap = math.hypot(c[-1]["x"] - c[0]["x0"], c[-1]["y"] - c[0]["y0"])
        gaps.append(gap)
        if gap <= cl_tol:
            closed += 1
    return tot, closed, gaps


def analyze(txt):
    echo, layers = parse_gcode(txt)
    type_len = Counter()
    type_n = Counter()
    widths = Counter()
    wall_widths = {"Outer wall": Counter(), "Inner wall": Counter()}
    bbox = [1e9, 1e9, -1e9, -1e9]
    obox = [1e9, 1e9, -1e9, -1e9]
    outer_chains_tot = inner_chains_tot = 0
    outer_closed = inner_closed = 0
    outer_chains_per_layer = []
    inner_chains_per_layer = []
    zmax = 0.0
    for z, ev in sorted(layers.items()):
        for kind, *rest in ev:
            if kind != "ext":
                continue
            s = rest[0]
            if not s["t"]:
                continue
            type_len[s["t"]] += s["l"]
            type_n[s["t"]] += 1
            widths[round(s["w"] or -1, 3)] += 1
            if s["w"] is not None and s["t"] in wall_widths:
                wall_widths[s["t"]][round(s["w"], 3)] += 1
            if s["l"] > 0:
                bbox[0] = min(bbox[0], s["x0"], s["x"])
                bbox[1] = min(bbox[1], s["y0"], s["y"])
                bbox[2] = max(bbox[2], s["x0"], s["x"])
                bbox[3] = max(bbox[3], s["y0"], s["y"])
                if s["t"] == "Outer wall":
                    obox[0] = min(obox[0], s["x0"], s["x"])
                    obox[1] = min(obox[1], s["y0"], s["y"])
                    obox[2] = max(obox[2], s["x0"], s["x"])
                    obox[3] = max(obox[3], s["y0"], s["y"])
        zmax = max(zmax, z)
        oc = chains_of(ev, {"Outer wall"})
        ic = chains_of(ev, {"Inner wall"})
        ot, ocl, _ = closure(oc)
        it, icl, _ = closure(ic)
        outer_chains_tot += ot
        inner_chains_tot += it
        outer_closed += ocl
        inner_closed += icl
        if ot or it:
            outer_chains_per_layer.append((z, len(oc), ot, ocl))
            inner_chains_per_layer.append((z, len(ic), it, icl))
    return dict(
        echo=echo, layers=len(layers), zmax=zmax,
        type_len=type_len, type_n=type_n, widths=widths,
        wall_widths=wall_widths, bbox=bbox, obox=obox,
        outer_tot=outer_chains_tot, outer_closed=outer_closed,
        inner_tot=inner_chains_tot, inner_closed=inner_closed,
        outer_per=outer_chains_per_layer, inner_per=inner_chains_per_layer)


def dump_stats(tag, a):
    print(f"{LOG} {tag} echo={a['echo']} layers={a['layers']} zmax={a['zmax']}")
    print(f"{LOG} {tag} bbox={a['bbox']} outer_bbox={a['obox']}")
    print(f"{LOG} {tag} types(len)="
          f"{[(t, round(v, 1), a['type_n'][t]) for t, v in a['type_len'].most_common()]}")
    print(f"{LOG} {tag} widths="
          f"{[(w, n) for w, n in a['widths'].most_common(14)]}")
    for t in ("Outer wall", "Inner wall"):
        print(f"{LOG} {tag} {t} widths="
              f"{a['wall_widths'][t].most_common(10)}")
    print(f"{LOG} {tag} closure outer={a['outer_closed']}/{a['outer_tot']} "
          f"inner={a['inner_closed']}/{a['inner_tot']}")
    # histogram of closed wall chains per layer
    ic = Counter(c for _z, _n, tot, _cl in a['inner_per'] if tot)
    oc = Counter(c for _z, _n, tot, _cl in a['outer_per'] if tot)
    print(f"{LOG} {tag} outer chains/layer hist={oc.most_common(8)}")
    print(f"{LOG} {tag} inner chains/layer hist={ic.most_common(12)}")
    # sample mid layers
    for z in (0.2, 0.4, 5.0, 10.0, 20.0, 30.0, 40.0):
        o = next((x for x in a['outer_per'] if abs(x[0] - z) < 0.11), None)
        i = next((x for x in a['inner_per'] if abs(x[0] - z) < 0.11), None)
        if o or i:
            print(f"{LOG} {tag} z={z} outer={o} inner={i}")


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


def find_row(session, matcher, max_down=30, stop_matcher=None):
    from harness import process_panel as pp
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        return None, None, ""
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    last_join = ""
    for i in range(max_down):
        words = pp.ocr_band(session)
        rows = {}
        for w, x, y, ww, hh in words:
            rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
        row_texts = []
        for key in sorted(rows):
            toks = sorted(rows[key], key=lambda t: t[1])
            txt = " ".join(t[0] for t in toks)
            row_texts.append(txt.lower())
            if matcher(txt.lower()):
                y_row = toks[0][2] + toks[0][4] // 2
                rect = (toks[0][1], toks[0][2],
                        toks[-1][1] + toks[-1][3],
                        toks[-1][2] + toks[-1][4])
                return rect, y_row, txt
        if stop_matcher and row_texts and stop_matcher(row_texts[0]):
            print(f"{LOG} scan[{i}] stop sentinel: {row_texts[0][:70]!r}")
            return None, None, ""
        join = " ".join(w for w, *_ in words)
        if join != last_join:
            print(f"{LOG} scan[{i}] {join[:120]!r}")
            last_join = join
        vp = pp.options_viewport(session)
        if not vp:
            break
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.35)
    return None, None, ""


def set_row_float(session, matcher, value):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    rect, y_row, txt = find_row(session, matcher)
    print(f"{LOG} float row {txt!r} rect={rect} y={y_row}")
    if not y_row:
        return False, None, None
    hit = pp.option_edit_at(session, y_row)
    if not hit:
        for dy in (10, -10):
            hit = pp.option_edit_at(session, y_row + dy)
            if hit:
                print(f"{LOG} edit via y+{dy}")
                break
    if not hit:
        return False, None, None
    r, h = hit
    old = mdu.edit_value(h)
    new = pp.real_edit_set(session, r, h, value)
    pp.neutralize_focus(session)
    return bool(new and new.startswith(value)), old, new


def toggle_checkbox(session, matcher):
    from harness import process_panel as pp
    rect, y, txt = find_row(session, matcher)
    print(f"{LOG} checkbox row {txt!r} rect={rect} y={y}")
    if not y:
        return None, txt
    for dy in (0, 10, -10, 15, -15):
        cbs = pp.row_checkboxes(session, y + dy)
        if not cbs:
            continue
        r, h = cbs[0]
        before = pp.checked_state(session, r)
        print(f"{LOG} cb dy={dy} rect={r} before={before:.2f}")
        if before > pp.CHECKED_FRACTION:
            return True, txt
        pp.real_click(r)
        time.sleep(0.8)
        after = pp.checked_state(session, r)
        print(f"{LOG} {txt!r} dy={dy}: {before:.2f} -> {after:.2f}")
        if after > pp.CHECKED_FRACTION:
            return True, txt
    # dump candidate controls around row for diagnosis
    f = pp.frect(session)
    for t, c, r, h, lx, ly in pp.kids(session):
        if c in ("Button", "Edit", "ComboBox") and pp.user32.IsWindowVisible(h):
            cy = (r[1] + r[3]) // 2 - f[1]
            if abs(cy - y) <= 25:
                print(f"{LOG}   kid near row: {c!r} t={t!r} rect={r} "
                      f"local=({lx},{ly})")
    return None, txt


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp
    from m2_slice_chain import wait_slicing_done
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g0 = Path(args.datadir).parent / "probe266_g0.gcode"
    g1 = Path(args.datadir).parent / "probe266_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        ok_model = add_benchy(session)
        info0 = m7.object_info_text(session)
        print(f"{LOG} model={ok_model} info={info0[:80]!r}")
        if not (ok_model and "benchy" in info0.lower()):
            return 1
        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=300)
        ok0, _b0 = export_and_check(session, g0, timeout_s=120)
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        a0 = analyze(txt0) if txt0 else None
        print(f"{LOG} baseline slice={sliced0} export={ok0}")
        if a0:
            dump_stats("base", a0)
        if not (sliced0 and ok0 and a0):
            return 1

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        print(f"{LOG} ensure_advanced={pp.ensure_advanced(session, want=True)}")
        tab = pp.click_tab(session, "Strength", "loop")
        print(f"{LOG} Strength tab={tab}")
        if not tab:
            return 1
        # print rows from current band directly
        words = pp.ocr_band(session)
        rows = {}
        for w, x, y, ww, hh in words:
            rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
        for key in sorted(rows)[:12]:
            toks = sorted(rows[key], key=lambda t: t[1])
            print(f"{LOG} row y={toks[0][2] + toks[0][4] // 2} "
                  f"{' '.join(t[0] for t in toks)!r}")

        ok_loops, old_l, new_l = set_row_float(
            session, lambda t: "wall loops" in t, "4")
        print(f"{LOG} wall_loops {old_l!r} -> {new_l!r} ok={ok_loops}")
        time.sleep(1.5)
        st_thin, txt_thin = toggle_checkbox(
            session, lambda t: "thin wall" in t or "thin walls" in t)
        print(f"{LOG} detect_thin_wall={st_thin} row={txt_thin!r}")
        time.sleep(2.5)
        okay = bool(ok_loops and st_thin)
        print(f"{LOG} UI set okay={okay}")
        if not okay:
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
        ok1, _b1 = export_and_check(session, g1, timeout_s=120)
        txt1 = g1.read_text(errors="replace") if ok1 else ""
        a1 = analyze(txt1) if txt1 else None
        print(f"{LOG} combo slice={sliced1} export={ok1}")
        if a1:
            dump_stats("combo", a1)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
