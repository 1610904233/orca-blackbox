#!/usr/bin/env python3
# probe_296_calib4.py — #296 part 4: discover dropdown menu, enable
# Developer mode, toggle Add line number, probe filename placeholders with
# robust slice + dialog diagnostics.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p296d]"


def find_prefs_dialog(session):
    from harness import winutil, export_util, topbar_util
    from m7_common import _menu_item_rect
    winutil.force_set_foreground(session.hwnd)
    time.sleep(0.4)
    for x in list(range(48, 116, 6)) + [125, 140]:
        y = 20
        winutil.user32.SetCursorPos(x, y)
        time.sleep(0.2)
        winutil.real_click_screen(x, y)
        time.sleep(0.9)
        menus = topbar_util.wait_menu_popup(session.pid, timeout_s=1.5)
        if not menus:
            continue
        mt = topbar_util._menu_tuple(session, menus)
        if not mt:
            topbar_util.close_menu_windows(session.pid)
            continue
        _rect, mhwnd, hmenu = mt
        rows = [(r[0], r[1]) for r in topbar_util.menu_items(hmenu)]
        print(f"{LOG} click x={x} menu rows={rows}")
        idx = next((i for i, l in rows if "preference" in l.lower()), None)
        if idx is not None:
            mr = _menu_item_rect(mhwnd, hmenu, idx)
            cx, cy = (mr[0] + mr[2]) // 2, (mr[1] + mr[3]) // 2
            winutil.user32.SetCursorPos(cx, cy)
            time.sleep(0.2)
            winutil.real_click_screen(cx, cy)
            time.sleep(1.5)
            return export_util.wait_toplevel(
                session.pid,
                lambda c, t, r: c == "#32770" and "pref" in (t or "").lower(),
                timeout_s=8.0)
        topbar_util.close_menu_windows(session.pid)
        time.sleep(0.5)
    return None


def toggle_devmode_dialog(session, dlg):
    from harness import winutil, export_util
    dhwnd, drect = dlg[3], dlg[2]

    def labels():
        return [(r, t) for t, r, ch in export_util._children_texts(dhwnd)
                if t.strip().lower() == "developer mode"]

    cx = (drect[0] + drect[2]) // 2
    cy = (drect[1] + drect[3]) // 2
    labs = []
    for i in range(90):
        labs = labels()
        if labs and any(drect[1] + 30 < (r[1] + r[3]) // 2 <
                        drect[3] - 25 for r, _t in labs):
            print(f"{LOG} dev scroll stop i={i} labs={labs}")
            break
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.08)
        winutil.user32.mouse_event(0x0800, 0, 0, -120, 0)
        time.sleep(0.22)
    labs = labels()
    print(f"{LOG} dev labels={labs} dlg_rect={drect}")
    if not labs:
        winutil.close_window(dhwnd)
        return False
    # inspect all child controls around label
    kids = [(t.strip(), r, ch) for t, r, ch in export_util._children_texts(dhwnd)
            if t.strip()]
    for t, r, ch in kids:
        if "develop" in t.lower() or (r[1] >= drect[1] and
                                      abs((r[1] + r[3]) // 2 - labs[0][0][1]) < 50):
            print(f"{LOG} dev kid {t!r} r={r} hwnd={ch}")
    lab_r = labs[0][0]
    # checkbox sits left of label within ~40px
    px, py = lab_r[0] - 22, (lab_r[1] + lab_r[3]) // 2
    from harness import winutil as wu
    sw, sh, buf = wu.screen_grab()
    import struct
    # use winutil capture? save screenshot via PIL not available guest; skip
    print(f"{LOG} dev click @({px},{py}) lab={lab_r}")
    winutil.user32.SetCursorPos(px, py)
    time.sleep(0.25)
    winutil.real_click_screen(px, py)
    time.sleep(1.0)
    # check if a confirmation/restart dialog appeared
    from harness import mixing_util
    tops = [(c, t, r) for c, t, r, h in mixing_util.toplevel(session.pid)
            if h != session.hwnd and h != dhwnd]
    print(f"{LOG} dev after-click toplevels={tops}")
    winutil.close_window(dhwnd)
    time.sleep(1.2)
    return True


def robust_slice(session, out_dir, tag):
    import m7_common as m7
    from harness import anchors, winutil, mixing_util
    from m1_minimal_loop import capture_bgr
    from m2_slice_chain import RESOURCE, wait_slicing_done
    from m3_common import slice_and_wait
    state = m7.wait_slice_button_ready(session, timeout_s=60)
    print(f"{LOG} {tag} slice state={state!r}")
    if state == "done":
        print(f"{LOG} {tag} already sliced; clicking again")
        started = m7.click_slice_again(session)
        if started:
            return wait_slicing_done(session, timeout_s=240)[0]
    ok = slice_and_wait(session, model_arrived=False, timeout_s=240)
    if ok:
        return True
    img = capture_bgr(session)
    import cv2
    cv2.imwrite(str(out_dir / f"probe296d_{tag}_slice_fail.png"), img)
    score, l, t, r, b = anchors.match(
        img, str(RESOURCE / "slice_plate_button.png"))
    print(f"{LOG} {tag} slice fail score={score} rect={(l, t, r, b)}")
    tops = [(c, t, r, h) for c, t, r, h in mixing_util.toplevel(session.pid)]
    print(f"{LOG} {tag} toplevels={tops}")
    if score >= 0.7:
        cx, cy = (l + r) // 2, (t + b) // 2
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.25)
        winutil.real_click_screen(cx, cy)
        time.sleep(5.0)
        tops2 = [(c, t, r, h) for c, t, r, h in mixing_util.toplevel(session.pid)]
        print(f"{LOG} {tag} after real click tops={tops2}")
        done = wait_slicing_done(session, timeout_s=240)[0]
        print(f"{LOG} {tag} real click done={done}")
        return done
    return False


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_273_travel_speed_combo as c273
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    import probe_296_calib as p296
    import probe_296_calib2 as p296b
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args(); args.model = None
    out_dir = Path(args.datadir).parent
    g4 = out_dir / "probe296d_g4.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        ok_cube = c273.add_cube(session)
        time.sleep(1.5)
        ok_clone, n_obj = c273.clone_once(session)
        print(f"{LOG} add_cube={ok_cube} clone={ok_clone} n_obj={n_obj}")
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.2)
        print(f"{LOG} scope global={c286.click_scope(session, 'Global')}")
        time.sleep(1.0)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        print(f"{LOG} others={pp.click_tab(session, 'Others', 'skirt', timeout_s=20.0)}")
        time.sleep(1.0)
        ok_v, *_ = p296.set_check(
            session, lambda t: "verbose g-code" in t, "verbose", True)
        print(f"{LOG} verbose={ok_v}")
        dlg = find_prefs_dialog(session)
        print(f"{LOG} prefs={dlg[:3] if dlg else None}")
        if dlg:
            print(f"{LOG} dev_toggle={toggle_devmode_dialog(session, dlg)}")
        time.sleep(1.0)
        print(f"{LOG} prepare2={c238.switch_to_prepare(session)}")
        time.sleep(1.0)
        print(f"{LOG} others2={pp.click_tab(session, 'Others', 'skirt', timeout_s=20.0)}")
        time.sleep(1.0)
        ok_ln, b_ln, a_ln, t_ln = p296.set_check(
            session, lambda t: "add line number" in t or
            ("line number" in t and "line width" not in t), "linenum", True)
        print(f"{LOG} add_line_number={ok_ln} {b_ln}->{a_ln} row={t_ln!r}")
        ok_v2, *_ = p296.set_check(
            session, lambda t: "verbose g-code" in t, "verbose2", True)
        print(f"{LOG} verbose2={ok_v2}")
        val = "A-{input_filename}-B-{input_filename_base}-C-{plate_name}-D.gcode"
        ok_fn, old_fn, new_fn, _row = p296b.set_filename_noenter(session, val)
        print(f"{LOG} filename={ok_fn} old={old_fn!r} new={new_fn!r}")
        sliced = robust_slice(session, out_dir, "combo")
        print(f"{LOG} sliced={sliced}")
        if sliced:
            ok1, def1 = p296.export_observe(session, g4, "combo")
            print(f"{LOG} export={ok1} default={def1!r}")
            if g4.exists():
                b1 = p296.summarize(g4, "combo")
                lines = b1["lines"]
                nlines = [l for l in lines if l.lstrip().startswith("N")]
                print(f"{LOG} N-prefix={len(nlines)} samples={nlines[:8]}")
                ms = [l.strip() for l in lines
                      if re.match(r"^N\d*\s*G1 .*E", l.strip())][:4]
                print(f"{LOG} N motion samples={ms}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    import re
    raise SystemExit(main())
