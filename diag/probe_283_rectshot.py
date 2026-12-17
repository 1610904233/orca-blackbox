#!/usr/bin/env python3
# probe_283_rectshot.py — Multimaterial page top screenshot with
# Wall type=Rectangle to check for No sparse layers (beta) row.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p283rs]"
ART = HERE / "artifacts"


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import probe_283_calib as c283
    from harness import process_panel as pp
    from harness.anchors import capture_bgr
    from m3_common import add_common_args, boot_session
    import cv2

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_cube={m7.op_add_primitive(session, 'cube')}")
        time.sleep(1.2)
        c238.switch_to_prepare(session)
        time.sleep(1.2)
        pp.ensure_advanced(session, want=True)
        print(f"{LOG} tab={pp.click_tab(session, 'Multimaterial', 'tower')}")
        time.sleep(0.8)
        r = c283.set_combo_row(
            session, lambda t: "wall type" in t, "rectangle",
            "wall_rect")
        print(f"{LOG} rect={r}")
        time.sleep(1.5)
        vp = pp.options_viewport(session)
        if vp:
            pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
            time.sleep(0.8)
        ART.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(ART / "p283_rect_top.png"), capture_bgr(session))
        print(f"{LOG} wrote rect top")
        # dump visible rows
        for y, t in c283.rows_now(session):
            print(f"{LOG} row y={y} {t!r}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
