#!/usr/bin/env python3
# probe_288_calib11.py — use the process preset search box to look up
# Dithering cadence / mixed filament bias / gradient mode options.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p288k]"


def ocr_screen_region(x0, y0, x1, y1):
    import cv2
    import numpy as np
    from harness import winutil, mix_dialog_util as mdu
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    crop = img[y0:y1, x0:x1]
    words = mdu.ocr_words_img(crop, scale=2, psm=6)
    items = sorted(words, key=lambda q: q[2] + q[4] / 2)
    groups = []
    for t, x, y, w, h in items:
        cy = y + h / 2
        if groups and abs(cy - groups[-1][0]) <= 7:
            groups[-1][1].append((t, x, y, w, h))
            groups[-1][0] = sum(q[2] + q[4] / 2
                                for q in groups[-1][1]) / len(groups[-1][1])
        else:
            groups.append([cy, [(t, x, y, w, h)]])
    rows = []
    for cy, v in groups:
        toks = sorted(v, key=lambda q: q[1])
        rows.append((y0 + int(cy), " ".join(q[0] for q in toks)))
    return rows


def main():
    import argparse
    import m7_common as m7
    import m8x_286_flush_destination_combo as c286
    import m8x_238_export_gcode_gate as c238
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
        c238.switch_to_prepare(session)
        time.sleep(1.0)
        winutil.user32.SetCursorPos(402, 538)
        time.sleep(0.2)
        winutil.real_click_screen(402, 538)
        time.sleep(1.0)
        for q in ("dithering cadence", "bias", "gradient mode",
                  "mixed filament", "cadence height"):
            mdu._send_keys([(0x11, False), (0x41, False), (0x41, True),
                            (0x11, True)])
            time.sleep(0.2)
            mdu._send_chars(q)
            time.sleep(1.5)
            rows = ocr_screen_region(0, 550, 415, 980)
            print(f"{LOG} query={q!r} rows={rows[:25]}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
