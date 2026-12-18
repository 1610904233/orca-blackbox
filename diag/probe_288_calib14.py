#!/usr/bin/env python3
# probe_288_calib14.py — developer mode + preset search screenshots for
# cadence/bias/gradient options.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p288n]"
ART = HERE / "artifacts"


def screen_shot(name):
    import cv2
    import numpy as np
    from harness import winutil
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    cv2.imwrite(str(ART / name), img)


def main():
    import argparse
    import m7_common as m7
    import m8x_286_flush_destination_combo as c286
    import m8x_283_wipe_tower_combo as c283
    from harness import winutil, mix_dialog_util as mdu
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
        print(f"{LOG} devmode={c283.enable_developer_mode(session)}")
        time.sleep(1.5)
        # search icon
        winutil.user32.SetCursorPos(402, 538)
        time.sleep(0.2)
        winutil.real_click_screen(402, 538)
        time.sleep(1.0)
        for idx, q in enumerate(("dithering", "cadence height", "bias",
                                 "gradient mode", "mixed filament")):
            winutil.user32.SetCursorPos(120, 535)
            time.sleep(0.15)
            winutil.real_click_screen(120, 535)
            time.sleep(0.2)
            # clear with many backspaces
            mdu._send_keys([(0x08, False), (0x08, True)] * 40)
            time.sleep(0.2)
            mdu._send_chars(q)
            time.sleep(1.5)
            name = f"p288_dev_q{idx}.png"
            screen_shot(name)
            print(f"{LOG} query={q!r} shot={name}")
            mdu._send_keys([(0x1B, False), (0x1B, True)])
            time.sleep(0.4)
            winutil.user32.SetCursorPos(402, 538)
            time.sleep(0.15)
            winutil.real_click_screen(402, 538)
            time.sleep(0.8)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
