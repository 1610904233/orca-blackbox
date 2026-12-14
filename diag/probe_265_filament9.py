#!/usr/bin/env python3
# probe_265_filament9.py — click the 'Filament Management' label/button and
# inspect the opened dialog (looking for the filament settings / cooling).
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe265i]"


def main() -> int:
    import argparse
    import numpy as np

    import m7_common as m7
    from harness import process_panel as pp, winutil, mix_dialog_util as mdu, export_util
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        main_hwnd = session.hwnd
        for tag, lx, ly in (("filament-mgmt-text", 80, 344),
                            ("filament-mgmt-icon", 20, 344)):
            sx, sy = m7.client(session, lx, ly)
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.3)
            winutil.real_click_screen(sx, sy)
            time.sleep(2.5)
            new = [w for w in ((h, winutil.window_class(h),
                                winutil.window_title(h), winutil.window_rect(h))
                               for h, p in winutil.enum_windows()
                               if p == session.pid and h != main_hwnd
                               and winutil.user32.IsWindowVisible(h))
                   if (w[3][2] - w[3][0]) > 150 and (w[3][3] - w[3][1]) > 100]
            print(f"{LOG} {tag} ({lx},{ly}) new={new}")
            for h, c, t, r in new:
                try:
                    texts = [x[0] for x in export_util._children_texts(h)]
                    print(f"{LOG}  {t!r} texts={texts[:80]}")
                except Exception as ex:
                    print(f"{LOG}  texts err={ex!r}")
                try:
                    cw, ch, bgra = winutil.capture_window(h)
                    img = np.frombuffer(bgra, np.uint8).reshape(ch, cw, 4)[:, :, :3]
                    ws = mdu.ocr_words_img(img, scale=3)
                    print(f"{LOG}  OCR={[w[0] for w in ws][:80]}")
                except Exception as ex:
                    print(f"{LOG}  OCR err={ex!r}")
                winutil.close_window(h)
                time.sleep(1.0)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
