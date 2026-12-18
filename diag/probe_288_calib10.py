#!/usr/bin/env python3
# probe_288_calib10.py — try the process preset magnifier search box and
# look for hidden mix/dither options (cadence/bias/gradient mode).
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p288j]"
ART = HERE / "artifacts"


def screen_shot(name):
    import cv2
    import numpy as np
    from harness import winutil
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    cv2.imwrite(str(ART / name), img)
    print(f"{LOG} shot {name}")


def main():
    import argparse
    import m7_common as m7
    import m8x_286_flush_destination_combo as c286
    import m8x_238_export_gcode_gate as c238
    from harness import winutil, mixing_util
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        c286.add_benchy(session)
        time.sleep(1.5)
        c286.ensure_two_filaments(session)
        time.sleep(1.0)
        c238.switch_to_prepare(session)
        time.sleep(1.0)
        # locate candidate buttons near preset row via kids
        f = winutil.window_rect(session.hwnd)
        print(f"{LOG} frect={f}")
        for t, c, r, h in mixing_util.children(session.hwnd):
            if c == "Button" and winutil.user32.IsWindowVisible(h):
                cy = (r[1] + r[3]) // 2
                cx = (r[0] + r[2]) // 2
                if 500 <= cy <= 600 and cx >= 330:
                    print(f"{LOG} btn text={t!r} rect={r}")
        # click magnifier at screen coords from screenshot
        winutil.user32.SetCursorPos(402, 538)
        time.sleep(0.2)
        winutil.real_click_screen(402, 538)
        time.sleep(1.0)
        screen_shot("p288_search1.png")
        # dump visible edits in main window
        edits = [(t, c, r) for t, c, r, h in mixing_util.children(session.hwnd)
                 if c == "Edit" and winutil.user32.IsWindowVisible(h)]
        print(f"{LOG} visible edits={edits}")
        # type cadence via real unicode keys
        from harness import mix_dialog_util as mdu
        mdu._send_chars("cadence")
        time.sleep(1.5)
        screen_shot("p288_search2.png")
        # if search results visible, dump OCR band
        try:
            import cv2
            import numpy as np
            sw, sh, buf = winutil.screen_grab()
            img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                               cv2.COLOR_BGRA2BGR)
            from harness import process_panel as pp
            # crop left panel below search
        except Exception as exc:
            print(f"{LOG} err {exc!r}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
