#!/usr/bin/env python3
# probe_283_ctrl.py — capture Prime tower rows after Wall type Cone/Rectangle
# to locate Cone angle / No sparse layers controls.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p283ctrl]"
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
        print(f"{LOG} add_benchy={c283.add_benchy(session)}")
        time.sleep(1.5)
        print(f"{LOG} slots={c283.ensure_two_filaments(session)}")
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        pp.ensure_advanced(session, want=True)
        print(f"{LOG} tab={pp.click_tab(session, 'Multimaterial', 'tower')}")
        time.sleep(1.0)
        ART.mkdir(parents=True, exist_ok=True)
        vp = pp.options_viewport(session)
        # scroll so Wall type row visible near bottom (same as s6)
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
        for _ in range(6):
            pp.wheel_viewport(session, vp, 1, delta=-120)
            time.sleep(0.25)
        time.sleep(0.5)
        for target, fname in (("cone", "p283ctrl_cone.png"),
                              ("rectangle", "p283ctrl_rect.png"),
                              ("rib", "p283ctrl_rib.png")):
            r = c283.set_combo_row(
                session, lambda t: "wall type" in t, target,
                f"wall_{target}")
            print(f"{LOG} wall_type -> {target}: {r}")
            time.sleep(1.5)
            # return viewport to same scroll (combo rebuild may reset)
            pp2 = pp.options_viewport(session)
            if pp2:
                pp.wheel_viewport(session, pp2, pp.RESET_WHEEL_NOTCHES,
                                  delta=120)
                time.sleep(0.6)
                for _ in range(6):
                    pp.wheel_viewport(session, pp2, 1, delta=-120)
                    time.sleep(0.25)
                time.sleep(0.4)
            cv2.imwrite(str(ART / fname), capture_bgr(session))
            print(f"{LOG} wrote {fname}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
