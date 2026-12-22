#!/usr/bin/env python3
# probe_297_calib2.py — inspect Objects scope rows/icons (printable toggle).
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p297b]"


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_273_travel_speed_combo as c273
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import export_util, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args(); args.model = None
    out_dir = Path(args.datadir).parent
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        ok_cube = c273.add_cube(session)
        time.sleep(1.5)
        ok_clone, n_obj = c273.clone_once(session)
        print(f"{LOG} add_cube={ok_cube} clone={ok_clone} n_obj={n_obj}")
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.2)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        sc = c286.click_scope(session, "Objects")
        print(f"{LOG} scope Objects={sc}")
        time.sleep(2.0)
        rows = c286.ocr_rows_band(session, 430, 850, x0=0, x1x=430, scale=3)
        print(f"{LOG} rows={rows}")
        kids = [(t.strip(), r, c) for t, r, c in
                export_util._children_texts(session.hwnd)
                if r[0] < 430 and 400 < r[1] < 900 and (t.strip() or c == "Button")]
        print(f"{LOG} kids={kids[:80]}")
        sw, sh, buf = winutil.screen_grab()
        import cv2
        import numpy as np
        img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                           cv2.COLOR_BGRA2BGR)
        cv2.imwrite(str(out_dir / "probe297_objects.png"), img)
        print(f"{LOG} wrote probe297_objects.png")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
