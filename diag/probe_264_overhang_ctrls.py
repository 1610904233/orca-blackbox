#!/usr/bin/env python3
# probe_264_overhang_ctrls.py — dump the Overhang speed group's OCR rows and
# real child controls (class/text/rect) to locate the five value controls.
# diag-only, no model.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe264c]"


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_264_overhang_speed_combo as c264
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    c264.LOG = LOG
    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        pp.ensure_advanced(session, want=True)
        print(f"{LOG} speed={pp.click_tab(session, 'Speed', 'first layer')}")
        time.sleep(2.0)
        rect, gy, txt = c264.find_row(
            session, lambda t: "overhang speed" in t)
        print(f"{LOG} group txt={txt!r} gy={gy} rect={rect}")
        words = pp.ocr_band(session)
        rows = {}
        for w, x, y, ww, hh in words:
            rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
        for key in sorted(rows):
            toks = sorted(rows[key], key=lambda t: t[1])
            y_row = toks[0][2] + toks[0][4] // 2
            if gy is None or y_row >= gy - 10:
                print(f"{LOG} OCR y={y_row} "
                      f"{' '.join(t[0] for t in toks)!r}")
        for t, c, r, h, lx, ly in pp.kids(session):
            if gy is None or (gy - 20 <= ly <= gy + 280):
                if c in ("Edit", "ComboBox", "Button", "wxSpinCtrl"):
                    print(f"{LOG} CTRL {c} text={t!r} rect={r} ly={ly}")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
