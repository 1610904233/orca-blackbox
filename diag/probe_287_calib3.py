#!/usr/bin/env python3
# probe_287_calib3.py — advanced ON, dump Support rows until bottom, find
# 'Interface shells' and its control type.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p287c]"


def ocr_rows(session):
    from harness import process_panel as pp
    items = sorted(pp.ocr_band(session), key=lambda q: q[2] + q[4] / 2)
    groups = []
    for w, x, y, ww, hh in items:
        cy = y + hh / 2
        if groups and abs(cy - groups[-1][0]) <= 9:
            groups[-1][1].append((w, x, y, ww, hh))
            groups[-1][0] = sum(t[2] + t[4] / 2
                                for t in groups[-1][1]) / len(groups[-1][1])
        else:
            groups.append([cy, [(w, x, y, ww, hh)]])
    out = []
    for cy, v in groups:
        toks = sorted(v, key=lambda q: q[1])
        out.append((int(cy), " ".join(t[0] for t in toks)))
    return out


def scan_tab(session, tag, max_steps=28):
    from harness import process_panel as pp
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        print(f"{LOG} [{tag}] no viewport")
        return []
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    seen = {}
    stable = 0
    prev_sig = None
    for i in range(max_steps):
        rows = ocr_rows(session)
        sig = tuple(t for _y, t in rows)
        for y, t in rows:
            seen.setdefault(t, []).append((i, y))
        print(f"{LOG} [{tag}][{i}] n={len(rows)} rows={rows}")
        if sig == prev_sig:
            stable += 1
        else:
            stable = 0
        prev_sig = sig
        if stable >= 3:
            break
        vp = pp.options_viewport(session)
        if not vp:
            break
        pp.wheel_viewport(session, vp, 2, delta=-120)
        time.sleep(0.3)
    return list(seen.keys())


def click_advanced(session):
    from harness import process_panel as pp
    sw = pp.advanced_switch(session)
    print(f"{LOG} advanced switch={sw}")
    if not sw:
        return False
    r = sw[0]
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    from harness import winutil
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.2)
    winutil.real_click_screen(cx, cy)
    time.sleep(1.5)
    print(f"{LOG} advanced clicked @({cx},{cy}) on={pp.advanced_on(session)}")
    return True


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
        print(f"{LOG} initial adv_on={pp.advanced_on(session)} "
              f"switch={pp.advanced_switch(session)}")
        c279.add_autodesk(session)
        c279.ensure_two_filaments(session)
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        click_advanced(session)
        print(f"{LOG} click Support={pp.click_tab(session, 'Support', 'support')}")
        time.sleep(1.0)
        c279.set_enable_support(session, True)
        time.sleep(1.0)
        rows = scan_tab(session, "Support")
        # check whether advanced rows visible
        has_top = any("top interface layers" in r.lower() for r in rows)
        print(f"{LOG} Support has_top_interface_layers={has_top}")
        if not has_top:
            click_advanced(session)
            time.sleep(1.0)
            rows = scan_tab(session, "Support2")
            has_top = any("top interface layers" in r.lower() for r in rows)
            print(f"{LOG} Support2 has_top_interface_layers={has_top}")
        hits = [(r, seen_y) for r, seen_y in []]
        shell_rows = []
        for r in rows:
            rl = r.lower()
            if ("shell" in rl or "shei" in rl or "shel" in rl) \
                    and "top/bottom shells" not in rl:
                shell_rows.append(r)
        print(f"{LOG} Support shell_rows={shell_rows}")
        # locate row with fuzzy matcher using c279.find_row_mid and dump ctl
        if shell_rows:
            m = lambda s: (("shell" in s or "shei" in s or "shel" in s)
                           and "top/bottom" not in s)
            y2, txt2 = c279.find_row_mid(session, m, target_y=850)
            print(f"{LOG} matched row y={y2} txt={txt2!r}")
            if y2 is not None:
                rc = c279.row_controls(session, y2)
                for c in rc:
                    print(f"{LOG} ctl text={c['text']!r} cls={c['cls']!r} "
                          f"lx={c['lx']} ly={c['ly']} w={c['w']} "
                          f"h={c['h']} hwnd=0x{c['hwnd']:x}")
                print(f"{LOG} edit_at={pp.option_edit_at(session, y2)}")
                print(f"{LOG} cbs={pp.row_checkboxes(session, y2)}")
        else:
            # scan other tabs
            for name, word in (("Others", "skirt"),
                               ("Strength", "wall loops"),
                               ("Multimaterial", "tower")):
                ok = pp.click_tab(session, name, word)
                print(f"{LOG} tab {name} clicked={ok}")
                if not ok:
                    continue
                rs = scan_tab(session, name, max_steps=14)
                sh = [r for r in rs if "shell" in r.lower()
                      or "shei" in r.lower() or "shel" in r.lower()]
                print(f"{LOG} [{name}] shell_rows={sh}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
