#!/usr/bin/env python3
# probe_296_calib3.py — #296 part 3: enable Developer mode via Preferences,
# reveal/toggle Add line number, probe filename placeholder expansion.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p296c]"


def open_prefs_direct(session):
    from harness import winutil, export_util, topbar_util
    from m7_common import _menu_item_rect
    winutil.force_set_foreground(session.hwnd)
    time.sleep(0.4)
    menus = []
    for x, y in ((186, 21), (188, 22), (184, 20), (190, 21)):
        winutil.user32.SetCursorPos(x, y)
        time.sleep(0.25)
        winutil.real_click_screen(x, y)
        time.sleep(1.0)
        menus = topbar_util.wait_menu_popup(session.pid, timeout_s=2.0)
        print(f"{LOG} open_prefs click ({x},{y}) menus={len(menus)}")
        if menus:
            break
    if not menus:
        return None
    mt = topbar_util._menu_tuple(session, menus)
    if not mt:
        return None
    _rect, mhwnd, hmenu = mt
    rows = [(x[0], x[1]) for x in topbar_util.menu_items(hmenu)]
    print(f"{LOG} dropdown rows={rows}")
    idx = next((i for i, l in rows if "preference" in l.lower()), None)
    if idx is None:
        return None
    mr = _menu_item_rect(mhwnd, hmenu, idx)
    x, y = (mr[0] + mr[2]) // 2, (mr[1] + mr[3]) // 2
    winutil.user32.SetCursorPos(x, y)
    time.sleep(0.2)
    winutil.real_click_screen(x, y)
    time.sleep(1.5)
    return export_util.wait_toplevel(
        session.pid,
        lambda c, t, r: c == "#32770" and "preference" in (t or "").lower(),
        timeout_s=8.0)


def toggle_devmode_dialog(session, dlg):
    from harness import winutil, export_util
    dhwnd, drect = dlg[3], dlg[2]

    def labels():
        return [r for t, r, ch in export_util._children_texts(dhwnd)
                if t.strip().lower() == "developer mode"]

    cx = (drect[0] + drect[2]) // 2
    cy = (drect[1] + drect[3]) // 2
    labs = []
    for i in range(90):
        labs = labels()
        if labs and any(drect[1] + 30 < (r[1] + r[3]) // 2 <
                        drect[3] - 25 for r in labs):
            print(f"{LOG} dev scroll stop i={i} labs={labs}")
            break
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.08)
        winutil.user32.mouse_event(0x0800, 0, 0, -120, 0)
        time.sleep(0.25)
    labs = labels()
    print(f"{LOG} dev labels={labs}")
    if not labs:
        winutil.close_window(dhwnd)
        return False
    lab = max(labs, key=lambda r: r[0])
    # find checkbox: left of label (Static text), scan pixels/children
    px, py = lab[0] - 24, (lab[1] + lab[3]) // 2
    print(f"{LOG} dev click @({px},{py}) label={lab}")
    # capture before/after via screen region mean
    from harness import winutil as wu
    import cv2
    import numpy as np

    def box_mean(x0, y0, x1, y1):
        sw, sh, buf = wu.screen_grab()
        img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                           cv2.COLOR_BGRA2BGR)
        sub = img[max(0, y0):y1, max(0, x0):x1].astype(int)
        return tuple(int(v) for v in sub.mean(axis=(0, 1)))

    before = box_mean(px - 8, py - 8, px + 8, py + 8)
    winutil.user32.SetCursorPos(px, py)
    time.sleep(0.2)
    winutil.real_click_screen(px, py)
    time.sleep(1.0)
    after = box_mean(px - 8, py - 8, px + 8, py + 8)
    print(f"{LOG} dev pixel before={before} after={after} "
          f"diff={sum(before) - sum(after)}")
    winutil.close_window(dhwnd)
    time.sleep(1.2)
    return sum(before) - sum(after) > 30 or before != after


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
    from m3_common import add_common_args, boot_session, slice_and_wait

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args(); args.model = None
    out_dir = Path(args.datadir).parent
    g3 = out_dir / "probe296c_g3.gcode"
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
        dlg = open_prefs_direct(session)
        print(f"{LOG} prefs={dlg[:3] if dlg else None}")
        if dlg:
            dev_ok = toggle_devmode_dialog(session, dlg)
            print(f"{LOG} devmode_toggled={dev_ok}")
        time.sleep(1.0)
        # re-enter Others page and look for Add line number
        print(f"{LOG} prepare2={c238.switch_to_prepare(session)}")
        time.sleep(1.0)
        print(f"{LOG} others2={pp.click_tab(session, 'Others', 'skirt', timeout_s=20.0)}")
        time.sleep(1.0)
        p296b.dump_section(session, "devmode")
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
        st1 = slice_and_wait(session, model_arrived=False, timeout_s=180)
        ok1, def1 = p296.export_observe(session, g3, "combo")
        print(f"{LOG} combo slice={st1} export={ok1} default={def1!r}")
        if g3.exists():
            b1 = p296.summarize(g3, "combo")
            lines = b1["lines"]
            nlines = [l for l in lines if l.lstrip().startswith("N")]
            print(f"{LOG} N-prefixed lines={len(nlines)} samples={nlines[:8]}")
            print(f"{LOG} motion_after_N={[l.strip() for l in lines if l.strip().startswith(('N', 'G1 X')) and 'E' in l][:6]}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
