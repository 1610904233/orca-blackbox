#!/usr/bin/env python3
# probe_283_shot.py — capture Multimaterial (Prime tower) page PNGs on
# 3DBenchy with 2 filaments for human-readable UI calibration.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))
sys.path.insert(0, str(HERE / "diag"))

LOG = "[p283shot]"
ART = HERE / "artifacts"


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import probe_283_calib as c283
    from harness import process_panel as pp
    from harness.anchors import capture_bgr
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={c283.add_benchy(session)}")
        time.sleep(1.5)
        print(f"{LOG} slots={c283.ensure_two_filaments(session)}")
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        pp.ensure_advanced(session, want=True)
        print(f"{LOG} tab={pp.click_tab(session, 'Multimaterial', 'tower')}")
        time.sleep(1.0)
        import cv2
        ART.mkdir(parents=True, exist_ok=True)
        vp = pp.options_viewport(session)
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(1.0)
        cv2.imwrite(str(ART / "p283_mm_top.png"), capture_bgr(session))
        print(f"{LOG} wrote top")
        for _ in range(10):
            pp.wheel_viewport(session, vp, 1, delta=-120)
            time.sleep(0.25)
        time.sleep(0.6)
        cv2.imwrite(str(ART / "p283_mm_mid.png"), capture_bgr(session))
        print(f"{LOG} wrote mid")
        for _ in range(18):
            pp.wheel_viewport(session, vp, 1, delta=-120)
            time.sleep(0.25)
        time.sleep(0.6)
        cv2.imwrite(str(ART / "p283_mm_bot.png"), capture_bgr(session))
        print(f"{LOG} wrote bot")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
