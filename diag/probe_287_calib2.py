#!/usr/bin/env python3
# probe_287_calib2.py — locate 'Interface shells' row & control across tabs.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p287b]"


def dump_tab(session, tag, steps=14, step_notches=3):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        print(f"{LOG} [{tag}] no viewport")
        return []
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    f = pp.frect(session)
    all_rows = []
    for i in range(steps):
        rows = pp.ocr_band(session)
        # cluster rows like c279.rows_now
        items = sorted(rows, key=lambda q: q[2] + q[4] / 2)
        groups = []
        for w, x, y, ww, hh in items:
            cy = y + hh / 2
            if groups and abs(cy - groups[-1][0]) <= 9:
                groups[-1][1].append((w, x, y, ww, hh))
                groups[-1][0] = sum(t[2] + t[4] / 2
                                    for t in groups[-1][1]) / len(groups[-1][1])
            else:
                groups.append([cy, [(w, x, y, ww, hh)]])
        cur = []
        for cy, v in groups:
            toks = sorted(v, key=lambda q: q[1])
            cur.append((int(cy), " ".join(t[0] for t in toks)))
        for y, t in cur:
            if (y, t) not in all_rows:
                all_rows.append((y, t))
        print(f"{LOG} [{tag}][{i}] rows={cur}")
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        vp = pp.options_viewport(session)
        if not vp:
            break
        pp.wheel_viewport(session, vp, step_notches, delta=-120)
        time.sleep(0.3)
    return all_rows


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_279_support_filament_combo as c279
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} advance_on before={pp.advanced_on(session)} "
              f"switch={pp.advanced_switch(session)}")
        print(f"{LOG} ensure_adv={pp.ensure_advanced(session, want=True)} "
              f"adv_on after={pp.advanced_on(session)}")
        c279.add_autodesk(session)
        c279.ensure_two_filaments(session)
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.2)
        print(f"{LOG} ensure_adv2={pp.ensure_advanced(session, want=True)} "
              f"adv_on={pp.advanced_on(session)} "
              f"switch={pp.advanced_switch(session)}")
        tabs = [("Support", "support"), ("Others", "other"),
                ("Strength", "strength"), ("Quality", "height"),
                ("Speed", "speed"), ("Multimaterial", "tower")]
        for name, word in tabs:
            ok = pp.click_tab(session, name, word)
            print(f"{LOG} tab {name} clicked={ok}")
            if not ok:
                continue
            if name == "Support":
                c279.set_enable_support(session, True)
                time.sleep(1.0)
            rows = dump_tab(session, name,
                            steps=12 if name in ("Support",) else 9)
            hits = [(y, t) for y, t in rows
                    if "shell" in t.lower() or "shei" in t.lower()
                    or "shel" in t.lower()]
            print(f"{LOG} [{name}] shell_hits={hits}")
            if hits:
                y, txt = hits[0]
                # scroll row to middle and print controls
                y2, txt2 = c279.find_row_mid(
                    session, lambda s: ("shell" in s.lower()
                                        or "shei" in s.lower()
                                        or "shel" in s.lower()),
                    target_y=850)
                print(f"{LOG} [{name}] matched row y={y2} txt={txt2!r}")
                if y2 is not None:
                    rc = c279.row_controls(session, y2)
                    for c in rc:
                        print(f"{LOG} [{name}] ctl text={c['text']!r} "
                              f"cls={c['cls']!r} lx={c['lx']} ly={c['ly']} "
                              f"w={c['w']} h={c['h']} hwnd=0x{c['hwnd']:x}")
                    hit = pp.option_edit_at(session, y2)
                    print(f"{LOG} [{name}] edit_hit={hit} "
                          f"cbs={pp.row_checkboxes(session, y2)}")
                break
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
