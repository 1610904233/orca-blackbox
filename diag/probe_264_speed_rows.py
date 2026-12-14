#!/usr/bin/env python3
# probe_264_speed_rows.py — list the Speed tab's overhang-speed rows/labels
# (the per-band labels are not in the i18n dump). diag-only, no model.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe264]"


def main() -> int:
    import argparse

    import m7_common as m7
    from harness import process_panel as pp, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} advanced={pp.ensure_advanced(session, want=True)}")
        print(f"{LOG} speed_tab={pp.click_tab(session, 'Speed', 'first layer')}")
        time.sleep(2.0)
        vp = pp.options_viewport(session)
        if not vp:
            cands = [(r, h) for t, c, r, h, lx, ly in pp.kids(session)
                     if c == "wxWindowNR" and t.strip() == "panel"
                     and 380 <= (r[2] - r[0]) <= 440
                     and (r[3] - r[1]) >= 50 and lx < 430]
            vp = max(cands, key=lambda rh: rh[0][3] - rh[0][1]) if cands else None
            print(f"{LOG} fallback viewport={vp}")
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
        last = ""
        for i in range(45):
            words = pp.ocr_band(session)
            join = " ".join(w for w, *_ in words)
            low = join.lower()
            if ("overhang" in low or "speed" in low) and join != last:
                print(f"{LOG} scan[{i}] {join[:220]!r}")
            last = join
            rows = {}
            for w, x, y, ww, hh in words:
                rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
            for key in sorted(rows):
                toks = sorted(rows[key], key=lambda t: t[1])
                txt = " ".join(t[0] for t in toks)
                if "overhang" in txt.lower():
                    print(f"{LOG} ROW scan[{i}] {txt!r}")
            vp = pp.options_viewport(session)
            if not vp:
                cands = [(r, h) for t, c, r, h, lx, ly in pp.kids(session)
                         if c == "wxWindowNR" and t.strip() == "panel"
                         and 380 <= (r[2] - r[0]) <= 440
                         and (r[3] - r[1]) >= 50 and lx < 430]
                vp = (max(cands, key=lambda rh: rh[0][3] - rh[0][1])
                      if cands else None)
            if not vp:
                break
            f = pp.frect(session)
            winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
            time.sleep(0.12)
            pp.wheel_viewport(session, vp, 1, delta=-120)
            time.sleep(0.3)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
