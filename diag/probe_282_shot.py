#!/usr/bin/env python3
# probe_282_shot.py — cube + Support page + enable support: capture PNGs of
# the Support page tree section (bottom) for human-readable UI calibration.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p282shot]"
ART = HERE / "artifacts"


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_263_bridge_quality_combo as c263
    from harness import process_panel as pp, winutil
    from harness.anchors import capture_bgr
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_cube={m7.op_add_primitive(session, 'cube')}")
        time.sleep(1.5)
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        pp.ensure_advanced(session, want=True)
        print(f"{LOG} support_tab={pp.click_tab(session, 'Support', 'support')}")
        time.sleep(1.0)
        # enable support via OCR once
        rect, y, txt = c263.find_row(
            session, lambda t: "enable support" in t)
        print(f"{LOG} enable row y={y} txt={txt!r}")
        if y:
            for dy in (0, 10, -10):
                cbs = pp.row_checkboxes(session, y + dy)
                if cbs:
                    r, h = cbs[0]
                    if pp.checked_state(session, r) <= pp.CHECKED_FRACTION:
                        pp.real_click(r)
                        time.sleep(1.2)
                    print(f"{LOG} enable state={pp.checked_state(session, r):.2f}")
                    break
        time.sleep(2.0)
        ART.mkdir(parents=True, exist_ok=True)
        import cv2
        vp = pp.options_viewport(session)
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(1.0)
        img = capture_bgr(session)
        cv2.imwrite(str(ART / "p282_support_top.png"), img)
        print(f"{LOG} wrote p282_support_top.png")
        # scroll down ~9 notches then capture
        for step in range(9):
            pp.wheel_viewport(session, vp, 1, delta=-120)
            time.sleep(0.25)
        time.sleep(0.6)
        cv2.imwrite(str(ART / "p282_support_mid.png"), capture_bgr(session))
        print(f"{LOG} wrote p282_support_mid.png")
        for step in range(12):
            pp.wheel_viewport(session, vp, 1, delta=-120)
            time.sleep(0.25)
        time.sleep(0.6)
        cv2.imwrite(str(ART / "p282_support_bot.png"), capture_bgr(session))
        print(f"{LOG} wrote p282_support_bot.png")
        # crop left sidebar 0..430, y 560..1032 for readability
        img = capture_bgr(session)
        cv2.imwrite(str(ART / "p282_support_bot_crop.png"),
                    img[540:img.shape[0], 0:430])
        print(f"{LOG} wrote crop")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
