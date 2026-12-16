#!/usr/bin/env python3
# probe_272_calib.py — calibrate #272 (Autodesk FDM Test; Speed > Overhang
# speed + bridge speed): dump rows, set 5 overhang tiers + bridge_speed=30,
# slice combo (baseline reused from m8x_264_g0.gcode) and compare F stats.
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

LOG = "[p272cal]"
KEYS = ("detect_overhang_wall", "enable_overhang_speed",
        "overhang_1_4_speed", "overhang_2_4_speed", "overhang_3_4_speed",
        "overhang_4_4_speed", "overhang_totally_speed", "bridge_speed",
        "internal_bridge_speed", "outer_wall_speed", "inner_wall_speed",
        "sparse_infill_speed", "top_surface_speed",
        "overhang_speed_classic")
OCR_BUDGET = 220
_ocr_used = [0]


def parse_gcode(txt):
    echo = {}
    for k in KEYS:
        m = re.search(rf"; {k} = ([^\n]+)", txt)
        if m:
            echo[k] = m.group(1).strip()
    f_by_type = defaultdict(Counter)
    f_len = defaultdict(lambda: defaultdict(float))
    cur_type = None
    f_now = None
    x = y = None
    for raw in txt.splitlines():
        s = raw.strip()
        m = re.match(r";TYPE:(.+)$", s)
        if m:
            cur_type = m.group(1).strip()
            continue
        if not s.startswith(("G1 ", "G0 ")):
            continue
        mf = re.search(r"\bF([0-9.]+)", s)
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
        if me is not None and float(me.group(1)) > 0 and cur_type \
                and f_now and l > 0.5:
            f_by_type[cur_type][round(f_now)] += 1
            f_len[cur_type][round(f_now)] += l
        x, y = nx, ny
    return echo, f_by_type, f_len


def summarize(txt, tag):
    echo, fbt, flen = parse_gcode(txt)
    print(f"{LOG} {tag} echo={ {k: echo.get(k) for k in KEYS} }")
    for t in sorted(flen):
        c = Counter(flen[t])
        tot = sum(c.values())
        print(f"{LOG} {tag} {t}: maxF={max(c)} "
              f"top={[(f, round(v, 1), round(v/tot, 2)) for f, v in c.most_common(6)]}")
    return echo, fbt, flen


def add_autodesk(session):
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
    ok = m7.click_menu_row(session, shwnd, shmenu,
                           "Autodesk FDM Test") is not None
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


def find_row(session, matcher, max_down=40):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = speed_viewport(session)
    if not vp:
        print(f"{LOG} no viewport")
        return None, None, ""
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    last = ""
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
        if join != last:
            print(f"{LOG} scan[{i}] {join[:120]!r}")
            last = join
        vp = speed_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, None, ""


def collect_overhang_edits(session):
    from harness import process_panel as pp
    rect, gy, txt = find_row(session, lambda t: "overhang speed" in t)
    if not gy:
        return None, []
    out = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "Edit" or not pp.user32.IsWindowVisible(h):
            continue
        w = r[2] - r[0]
        hh = r[3] - r[1]
        if not (40 <= w <= 60 and 12 <= hh <= 26):
            continue
        if not (180 <= lx <= 380):
            continue
        if ly <= gy + 8:
            continue
        out.append((ly, r, h))
    out.sort(key=lambda t: t[0])
    out = out[:5]
    print(f"{LOG} overhang group y={gy} txt={txt!r} edits={len(out)} "
          f"ys={[round(t[0]) for t in out]}")
    return gy, out


def set_overhang_speeds(session, values):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    ok_all = True
    got = {}
    for idx, val in enumerate(values):
        ok = False
        old = new = None
        for _attempt in range(2):
            gy, edits = collect_overhang_edits(session)
            if not edits or len(edits) < len(values):
                continue
            y_row, r, h = edits[idx]
            old = mdu.edit_value(h)
            new = pp.real_edit_set(session, r, h, val)
            pp.neutralize_focus(session)
            ok = bool(new and new.startswith(val))
            if ok:
                break
            time.sleep(1.0)
        print(f"{LOG} overhang speed[{idx}] {old!r} -> {new!r} ok={ok}")
        got[idx] = (ok, old, new)
        ok_all = ok_all and ok
        time.sleep(1.0)
    return ok_all, got


def set_row(session, session_matcher, value, tag):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    rect, y_row, txt = find_row(session, session_matcher)
    print(f"{LOG} {tag} row {txt!r} rect={rect} y={y_row}")
    if not y_row:
        return False, None, None
    f = pp.frect(session)
    best = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "Edit" or not pp.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        if not (40 <= w <= 140 and 12 <= hh <= 26):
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
    from harness import process_panel as pp
    from m2_slice_chain import wait_slicing_done
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)
    import m8x_266_wall_loops_thin_wall_combo as c266

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g0 = Path(args.datadir).parent / "m8x_264_g0.gcode"
    g1 = Path(args.datadir).parent / "probe272_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_model={add_autodesk(session)} "
              f"g0_exists={g0.exists()}")
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        print(f"{LOG} adv={c266.open_strength_page(session)}")
        ok_tab = pp.click_tab(session, "Speed", "first layer")
        print(f"{LOG} speed_tab={ok_tab}")
        if not ok_tab:
            return 1
        # dump bands across Speed page
        pp.neutralize_focus(session)
        vp = speed_viewport(session)
        if vp:
            pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
            time.sleep(0.8)
        for k in range(9):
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

        ok_ov, got = set_overhang_speeds(
            session, ["40", "30", "20", "10", "5"])
        print(f"{LOG} overhang speeds ok={ok_ov} got={got}")

        # find bridge speed row (not internal/overhang)
        cands = []

        def bridge_matcher(t):
            low = t.lower()
            if "bridge" in low and "internal" not in low \
                    and "overhang" not in low:
                return True
            return False
        ok_br, old_br, new_br = set_row(
            session, bridge_matcher, "30", "bridge_speed")
        print(f"{LOG} bridge_speed {old_br!r}->{new_br!r} ok={ok_br}")
        # verify enable_overhang_speed checkbox state if visible
        try:
            rect, y, txt = find_row(session, lambda t: "slow down for overhangs" in t)
            print(f"{LOG} enable_overhang row={txt!r} y={y}")
            if y:
                for dy in (0, 10, -10, 15, -15):
                    cbs = pp.row_checkboxes(session, y + dy)
                    if cbs:
                        r, _h = cbs[0]
                        print(f"{LOG} enable_overhang checkbox state="
                              f"{pp.checked_state(session, r):.2f}")
                        break
        except Exception as ex:
            print(f"{LOG} enable_overhang check err={ex!r}")
        time.sleep(2.5)
        print(f"{LOG} ui_ok ov={ok_ov} br={ok_br}")
        if not (ok_ov and ok_br):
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
            summarize(g0.read_text(errors="replace"), "base")
            summarize(g1.read_text(errors="replace"), "combo")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
