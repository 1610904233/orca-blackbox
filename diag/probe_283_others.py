#!/usr/bin/env python3
# probe_283_others.py — screenshot Others tab to locate wipe tower
# no_sparse_layers / other tower controls.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p283oth]"
ART = HERE / "artifacts"


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp, winutil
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
        # list tab buttons
        tabs = []
        for name in ("Others", "Other", "Advanced", "Multimaterial"):
            hit = pp.tab_button(session, name)
            print(f"{LOG} tab {name}: {hit}")
            if hit:
                tabs.append((name, hit))
        target = next((x for x in tabs if x[0].startswith("Other")), None)
        if not target and tabs:
            target = tabs[0]
        if target:
            name, (r, h) = target
            pp.real_click(r)
            time.sleep(1.5)
            print(f"{LOG} clicked tab {name}")
        vp = pp.options_viewport(session)
        print(f"{LOG} vp={vp}")
        if vp:
            pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
            time.sleep(0.8)
        ART.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(ART / "p283oth_top.png"), capture_bgr(session))
        print(f"{LOG} wrote top")
        for tag, notches in (("mid", 8), ("bot", 16)):
            if vp:
                for _ in range(notches):
                    pp.wheel_viewport(session, vp, 1, delta=-120)
                    time.sleep(0.2)
                time.sleep(0.5)
            cv2.imwrite(str(ART / f"p283oth_{tag}.png"), capture_bgr(session))
            print(f"{LOG} wrote {tag}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
