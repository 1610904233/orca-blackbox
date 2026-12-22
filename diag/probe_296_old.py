#!/usr/bin/env python3
# probe_296_old.py — #296 reference check on 2.4.2 package: Add line number
# visibility/effect and filename_format placeholder expansion.
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p296old]"


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_273_travel_speed_combo as c273
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    import probe_296_calib as p296
    import probe_296_calib2 as p296b
    import probe_296_calib4 as p296d
    import probe_296_calib5 as p296e
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args(); args.model = None
    out_dir = Path(args.datadir).parent
    gold = out_dir / "probe296_old.gcode"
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
        ok_ln, b_ln, a_ln, t_ln = p296.set_check(
            session, lambda t: "add line number" in t or
            ("line number" in t and "line width" not in t), "linenum", True)
        print(f"{LOG} direct add_line_number={ok_ln} row={t_ln!r}")
        if not ok_ln:
            dlg = p296e.open_prefs(session)
            print(f"{LOG} prefs={dlg[:3] if dlg else None}")
            if dlg:
                dev_ok, b, a = p296e.toggle_devmode(session, dlg)
                print(f"{LOG} dev={dev_ok} {b}->{a}")
            print(f"{LOG} prepare2={c238.switch_to_prepare(session)}")
            time.sleep(1.0)
            print(f"{LOG} others2={pp.click_tab(session, 'Others', 'skirt', timeout_s=20.0)}")
            time.sleep(1.0)
            ok_ln, b_ln, a_ln, t_ln = p296.set_check(
                session, lambda t: "add line number" in t or
                ("line number" in t and "line width" not in t), "linenum2", True)
            print(f"{LOG} dev add_line_number={ok_ln} row={t_ln!r}")
        ok_lb, *_ = p296.set_check(
            session, lambda t: "label objects" in t, "label", True)
        print(f"{LOG} label={ok_lb}")
        val = "{input_filename}_{plate_name}.gcode"
        ok_fn, old_fn, new_fn, _row = p296b.set_filename_noenter(session, val)
        print(f"{LOG} filename={ok_fn} old={old_fn!r} new={new_fn!r}")
        sliced = p296d.robust_slice(session, out_dir, "old")
        print(f"{LOG} sliced={sliced}")
        if sliced:
            ok1, def1 = p296.export_observe(session, gold, "old")
            print(f"{LOG} export={ok1} default={def1!r}")
            if gold.exists():
                b1 = p296.summarize(gold, "old")
                lines = b1["lines"]
                nl = [l for l in lines if re.match(r"^\s*N\d+", l)]
                print(f"{LOG} N-prefix={len(nl)} samples={nl[:8]}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
