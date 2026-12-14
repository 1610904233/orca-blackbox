#!/usr/bin/env python3
# probe_263_bridge_rows.py — locate 'Bridge angle' / 'Max bridge length'
# rows across the Quality and Strength tabs (they are not in the Quality
# Bridging group on this build). diag-only, no model needed.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe263]"


def scan_tab(session, tag, max_down=42):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        print(f"{LOG} {tag}: no viewport")
        return
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    last = ""
    for i in range(max_down):
        words = pp.ocr_band(session)
        join = " ".join(w for w, *_ in words)
        low = join.lower()
        if ("bridge" in low or "max" in low or "angle" in low) and join != last:
            print(f"{LOG} {tag} scan[{i}] {join[:200]!r}")
        last = join
        # row-level print for the target words
        rows = {}
        for w, x, y, ww, hh in words:
            rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
        for key in sorted(rows):
            toks = sorted(rows[key], key=lambda t: t[1])
            txt = " ".join(t[0] for t in toks).lower()
            if ("bridge angle" in txt or "max bridge length" in txt
                    or "maximum bridge length" in txt):
                print(f"{LOG} {tag} FOUND scan[{i}] {txt!r}")
                return
        vp = pp.options_viewport(session)
        if not vp:
            break
        # moving the cursor out first closes a hover tooltip whose window
        # otherwise swallows the wheel (measured 12-14: scans stalled at the
        # Bridging/Overhangs boundary with a tooltip frame visible)
        f = pp.frect(session)
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.12)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    print(f"{LOG} {tag}: not found in {max_down} notches")


def main() -> int:
    import argparse

    import m7_common as m7
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} advanced={pp.ensure_advanced(session, want=True)}")
        print(f"{LOG} quality={pp.click_tab(session, 'Quality', 'height')}")
        time.sleep(2.0)
        scan_tab(session, "Quality")
        print(f"{LOG} strength={pp.click_tab(session, 'Strength', 'loops')}")
        time.sleep(2.0)
        scan_tab(session, "Strength")
        hit = pp.tab_button(session, "Others")
        print(f"{LOG} others_tab={hit}")
        if hit:
            pp.real_click(hit[0])
            time.sleep(2.0)
            scan_tab(session, "Others")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
