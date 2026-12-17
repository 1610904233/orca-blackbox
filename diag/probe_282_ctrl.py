#!/usr/bin/env python3
# probe_282_ctrl.py — map Support page tree-support rows to echo keys
# (branch angle/diameter, adaptive layer height, wall loops, max bridge).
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

LOG = "[p282ctrl]"
TREE_KEYS = ("support_type", "tree_support_branch_angle",
             "tree_support_branch_angle_organic",
             "tree_support_branch_diameter",
             "tree_support_branch_diameter_organic",
             "tree_support_branch_diameter_angle",
             "tree_support_branch_distance",
             "tree_support_branch_distance_organic",
             "tree_support_adaptive_layer_height",
             "tree_support_wall_count", "tree_support_angle_slow",
             "tree_support_top_rate", "tree_support_tip_diameter",
             "max_bridge_length", "support_wall_count")


def rows_now(session):
    from harness import process_panel as pp
    words = pp.ocr_band(session)
    items = sorted(words, key=lambda q: q[2] + q[4] / 2)
    groups = []
    for w, x, y, ww, hh in items:
        cy = y + hh / 2
        if groups and abs(cy - groups[-1][0]) <= 9:
            groups[-1][1].append((w, x, y, ww, hh))
            toks = groups[-1][1]
            groups[-1][0] = sum(t[2] + t[4] / 2 for t in toks) / len(toks)
        else:
            groups.append([cy, [(w, x, y, ww, hh)]])
    out = []
    for cy, v in groups:
        toks = sorted(v, key=lambda q: q[1])
        out.append((int(cy), " ".join(t[0] for t in toks)))
    return out


def find_row(session, matcher, max_down=45, reset=True):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        return None, ""
    if reset:
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
    f = pp.frect(session)
    for _ in range(max_down):
        for y, txt in rows_now(session):
            if matcher(txt.lower()):
                return y, txt
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, ""


def find_row_mid(session, matcher, target_y=890):
    from harness import process_panel as pp, winutil
    y, txt = find_row(session, matcher, reset=True)
    f = pp.frect(session)
    for _ in range(16):
        if y is None or y <= target_y:
            break
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
        hit = None
        for yy, t in rows_now(session):
            if matcher(t.lower()):
                hit = (yy, t)
                break
        if hit:
            y, txt = hit
    return y, txt


def row_controls(session, y_row, tol=16):
    from harness import process_panel as pp, winutil
    f = pp.frect(session)
    out = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if not winutil.user32.IsWindowVisible(h):
            continue
        cy = (r[1] + r[3]) / 2 - f[1]
        if abs(cy - y_row) <= tol and (r[2] - r[0]) > 4:
            out.append({"text": t.strip(), "cls": c, "lx": lx, "ly": ly,
                        "w": r[2] - r[0], "h": r[3] - r[1],
                        "rect": r, "hwnd": h})
    out.sort(key=lambda z: z["lx"])
    return out


def set_float_row(session, matcher, value, tag, tol=16):
    from harness import process_panel as pp, mix_dialog_util as mdu
    y, txt = find_row_mid(session, matcher)
    print(f"{LOG} {tag} row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    rc = row_controls(session, y, tol=tol)
    for c in rc:
        val = mdu.edit_value(c['hwnd']) if c['cls'] == 'Edit' else ''
        print(f"{LOG} {tag} ctl text={c['text']!r} cls={c['cls']!r} "
              f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']} val={val!r}")
    hit = pp.option_edit_at(session, y)
    if not hit:
        for dy in (10, -10, 14, -14, 20, -20, 30, -30):
            hit = pp.option_edit_at(session, y + dy)
            if hit:
                print(f"{LOG} {tag} edit via y+{dy}")
                break
    if not hit:
        return False, None, None, txt
    r, h = hit
    old = mdu.edit_value(h)
    new = pp.real_edit_set(session, r, h, value)
    pp.neutralize_focus(session)
    print(f"{LOG} {tag} {old!r}->{new!r}")
    return bool(new and new.startswith(value)), old, new, txt


def set_checkbox(session, matcher, want, tag):
    from harness import process_panel as pp
    y, txt = find_row_mid(session, matcher, target_y=900)
    print(f"{LOG} {tag} row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    for dy in (0, 10, -10):
        cbs = pp.row_checkboxes(session, y + dy)
        if not cbs:
            continue
        r, h = cbs[0]
        before = pp.checked_state(session, r)
        state = before > pp.CHECKED_FRACTION
        if state != want:
            pp.real_click(r)
            time.sleep(1.2)
        after = pp.checked_state(session, r)
        state2 = after > pp.CHECKED_FRACTION
        print(f"{LOG} {tag} {before:.2f}->{after:.2f} state={state2}")
        return state2 == want, before, state2, txt
    return False, None, None, txt


def dump_rows(session, tag, needles, max_down=34):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        return
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    f = pp.frect(session)
    seen = set()
    for i in range(max_down):
        for y, t in rows_now(session):
            tl = t.lower()
            if any(n in tl for n in needles) and t not in seen:
                seen.add(t)
                print(f"{LOG} {tag} p{i} y={y} {t!r}")
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)


def dismiss_memory_warning(session, tag=""):
    from harness import export_util, winutil, mixing_util
    for cls, title, rect, hwnd in mixing_util.toplevel(session.pid):
        if cls == "#32770" and "memory usage warning" in (title or "").lower():
            for t, r, _ch in export_util._children_texts(hwnd):
                if "yes, continue" in t.strip().lower():
                    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
                    winutil.user32.SetCursorPos(cx, cy)
                    time.sleep(0.2)
                    winutil.real_click_screen(cx, cy)
                    time.sleep(1.2)
                    print(f"{LOG} {tag} dismissed Memory Warning")
                    return True
    return False


def export_gcode(session, path, tag):
    import m7_common as m7
    from m2_slice_chain import wait_slicing_done
    from m3_common import export_and_check, slice_and_wait
    state = m7.wait_slice_button_ready(session, timeout_s=120)
    if state == "done":
        started = m7.click_slice_again(session)
        time.sleep(8.0)
        sliced = bool(started) and wait_slicing_done(session, timeout_s=300)[0]
        time.sleep(1.5)
    else:
        sliced = slice_and_wait(session, model_arrived=True, timeout_s=300)
    dismiss_memory_warning(session, tag)
    time.sleep(0.5)
    ok, _b = export_and_check(session, path, timeout_s=120)
    if not ok and dismiss_memory_warning(session, tag + "/export"):
        time.sleep(0.8)
        ok, _b = export_and_check(session, path, timeout_s=120)
    print(f"{LOG} {tag} slice={sliced} export={ok}")
    return sliced and ok


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g = Path(args.datadir).parent / "probe282_ctrl.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_cube={m7.op_add_primitive(session, 'cube')}")
        time.sleep(1.5)
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        pp.ensure_advanced(session, want=True)
        print(f"{LOG} support_tab={pp.click_tab(session, 'Support', 'support')}")
        time.sleep(1.0)
        ok_en, b, a, txt = set_checkbox(
            session, lambda t: "enable support" in t, True, "enable")
        print(f"{LOG} enable_support={ok_en} {b}->{a}")
        time.sleep(2.0)
        dump_rows(session, "scan",
                  ("tree", "branch", "adapt", "dapt", "diam", "tip",
                   "density", "angle", "wall", "bridge", "layer height"))
        # map rows to echo keys with distinct values
        r = {}
        for tag, matcher, val, tol in (
                ("branch_angle", lambda t: "tree support branch angle" in t,
                 "41", 16),
                ("branch_diam", lambda t: "tree support branch" in t
                 and "angle" not in t and "diameter" not in t, "3", 45),
                ("pref_angle", lambda t: "preferred branch angle" in t,
                 "26", 16),
                ("diam_angle", lambda t: "branch diameter angle" in t,
                 "6", 16),
                ("density", lambda t: "branch density" in t, "31", 16),
                ("tip_diam", lambda t: "tip diameter" in t, "0.9", 16),
                ("wall_count", lambda t: "wall loops" in t, "1", 16),
                ("max_bridge", lambda t: "max bridge length" in t, "30", 16),
        ):
            ok, old, new, rtxt = set_float_row(session, matcher, val, tag,
                                               tol=tol)
            print(f"{LOG} {tag} old={old!r} new={new!r} ok={ok} "
                  f"row={rtxt!r}")
            r[tag] = (ok, old, new, rtxt)
            time.sleep(1.8)
        # try adaptive checkbox
        ok_ad, b_ad, a_ad, atxt = set_checkbox(
            session, lambda t: "adaptive" in t or "daptive" in t, True,
            "adaptive")
        print(f"{LOG} adaptive ok={ok_ad} {b_ad}->{a_ad} row={atxt!r}")
        time.sleep(2.0)
        if export_gcode(session, g, "ctrl"):
            lines = g.read_text(errors="replace").splitlines()
            echo = {}
            for l in lines:
                m = re.match(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$", l.strip())
                if m and m.group(1) not in echo:
                    echo[m.group(1)] = m.group(2).strip()
            print(f"{LOG} echo_tree="
                  f"{ {k: echo.get(k) for k in TREE_KEYS} }")
            print(f"{LOG} echo_extra_tree="
                  f"{ {k: v for k, v in echo.items() if 'tree' in k.lower()} }")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
