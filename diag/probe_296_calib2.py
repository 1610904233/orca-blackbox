#!/usr/bin/env python3
# probe_296_calib2.py — #296 calibration part 2: inspect full G-code output
# rows (normal + developer mode), set filename_format without newline, find
# Add line number, slice combo with verbose + line numbers and observe default
# filename / G-code line numbers.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p296b]"


def dump_section(session, tag):
    from harness import process_panel as pp, winutil
    import m8x_290_skirt_draft_shield_combo as c290
    pp.neutralize_focus(session)
    y, txt = c290.find_row(session, lambda t: "g-code output" in t, max_down=50)
    print(f"{LOG} {tag} section y={y} txt={txt!r}")
    if y is None:
        return
    vp = pp.options_viewport(session)
    seen = set()
    for step in range(12):
        rows = c290.rows_now(session)
        print(f"{LOG} {tag} step{step} rows={rows}")
        if step >= 7:
            break
        vp = pp.options_viewport(session)
        if not vp:
            break
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.35)


def set_filename_noenter(session, value):
    from harness import process_panel as pp, mix_dialog_util as mdu, winutil
    import m8x_290_skirt_draft_shield_combo as c290
    y, txt = c290.find_row(
        session, lambda t: "filename format" in t, max_down=50)
    print(f"{LOG} filename row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    rc = c290.row_controls(session, y)
    print(f"{LOG} filename ctrls="
          f"{[(c['text'], c['cls'], c['rect'], c['w'], c['h']) for c in rc]}")
    edits = [c for c in rc if c["cls"] == "Edit"]
    if not edits:
        return False, None, None, txt
    ctl = edits[0]
    hwnd, rect = ctl["hwnd"], ctl["rect"]
    old = mdu.edit_value(hwnd)
    x, y2 = (rect[0] + rect[2]) // 2, rect[1] + 14
    ok_focus = False
    for _ in range(4):
        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.3)
        winutil.user32.SetCursorPos(x, y2)
        time.sleep(0.15)
        winutil.real_click_screen(x, y2)
        time.sleep(0.4)
        if pp.focus_hwnd(hwnd) == hwnd:
            ok_focus = True
            break
    print(f"{LOG} filename focus={ok_focus} @({x},{y2}) rect={rect}")
    if not ok_focus:
        return False, old, None, txt
    mdu._send_keys([(0x11, False), (0x41, False), (0x41, True), (0x11, True)])
    time.sleep(0.15)
    mdu._send_keys([(0x2E, False), (0x2E, True)])
    time.sleep(0.2)
    mdu._send_chars(value)
    time.sleep(0.4)
    # defocus by clicking Process title (no Enter -> no newline in multiline edit)
    c290.click_process_title(session)
    time.sleep(0.8)
    new = mdu.edit_value(hwnd)
    print(f"{LOG} filename edit old={old!r} new={new!r} "
          f"exact={new == value}")
    return new == value, old, new, txt


def toggle_row(session, matcher, tag, want=True):
    import probe_296_calib as p
    return p.set_check(session, matcher, tag, want)


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_273_travel_speed_combo as c273
    import m8x_283_wipe_tower_combo as c283
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    import probe_296_calib as p296
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session, slice_and_wait

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args(); args.model = None
    out_dir = Path(args.datadir).parent
    g2 = out_dir / "probe296b_g2.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        ok_cube = c273.add_cube(session)
        time.sleep(1.5)
        ok_clone, n_obj = c273.clone_once(session)
        print(f"{LOG} add_cube={ok_cube} clone={ok_clone} n_obj={n_obj}")
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} scope global={c286.click_scope(session, 'Global')}")
        time.sleep(1.0)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        print(f"{LOG} others={pp.click_tab(session, 'Others', 'skirt', timeout_s=20.0)}")
        time.sleep(1.0)
        dump_section(session, "normal-top")

        ok_v, b_v, a_v, t_v = toggle_row(
            session, lambda t: "verbose g-code" in t, "verbose", True)
        print(f"{LOG} verbose={ok_v} {b_v}->{a_v} row={t_v!r}")
        time.sleep(1.0)
        dump_section(session, "after-verbose")
        ok_ln, b_ln, a_ln, t_ln = toggle_row(
            session, lambda t: "add line number" in t or
            ("line number" in t and "line width" not in t), "linenum", True)
        print(f"{LOG} normal add_line_number={ok_ln} row={t_ln!r}")

        # enable developer mode and check again
        print(f"{LOG} devmode={c283.enable_developer_mode(session)}")
        time.sleep(1.2)
        print(f"{LOG} prepare2={c238.switch_to_prepare(session)}")
        time.sleep(1.0)
        print(f"{LOG} others2={pp.click_tab(session, 'Others', 'skirt', timeout_s=20.0)}")
        time.sleep(1.0)
        dump_section(session, "devmode")
        ok_ln2, b_ln2, a_ln2, t_ln2 = toggle_row(
            session, lambda t: "add line number" in t or
            ("line number" in t and "line width" not in t), "linenum2", True)
        print(f"{LOG} devmode add_line_number={ok_ln2} "
              f"{b_ln2}->{a_ln2} row={t_ln2!r}")

        # ensure verbose still on after devmode/tab switch
        ok_v2, b_v2, a_v2, t_v2 = toggle_row(
            session, lambda t: "verbose g-code" in t, "verbose2", True)
        print(f"{LOG} verbose2={ok_v2} {b_v2}->{a_v2} row={t_v2!r}")
        ok_fn, old_fn, new_fn, row_fn = set_filename_noenter(
            session, "{input_filename}_{plate_name}.gcode")
        print(f"{LOG} filename={ok_fn} old={old_fn!r} new={new_fn!r} "
              f"row={row_fn!r}")

        st1 = slice_and_wait(session, model_arrived=False, timeout_s=180)
        ok1, def1 = p296.export_observe(session, g2, "combo")
        print(f"{LOG} combo slice={st1} export={ok1} default={def1!r}")
        if g2.exists():
            b1 = p296.summarize(g2, "combo")
            lines = b1["lines"]
            nlines = [l for l in lines if l.lstrip().startswith("N")]
            print(f"{LOG} N-prefixed lines={len(nlines)} samples={nlines[:8]}")
            # show lines after header with line number/comment
            motion_samples = []
            for l in lines:
                s = l.strip()
                if s.startswith("G1 X") and "E" in s:
                    motion_samples.append(s)
                if len(motion_samples) >= 4:
                    break
            print(f"{LOG} combo motion samples={motion_samples}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
