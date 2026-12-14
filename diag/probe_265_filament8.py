#!/usr/bin/env python3
# probe_265_filament8.py — after clicking the slot-1 side button dump the
# whole-screen OCR and visible panel controls; also OCR the filament-preset
# dropdown panel rows.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe265h]"


def main() -> int:
    import argparse
    import numpy as np
    import cv2

    import m7_common as m7
    from harness import process_panel as pp, winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        main_hwnd = session.hwnd
        # 1) slot side button
        sx, sy = m7.client(session, 198, 431)
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(0.3)
        winutil.real_click_screen(sx, sy)
        time.sleep(3.0)
        words = m7.words(session)
        hits = [w[0] for w in words
                if any(k in w[0].lower() for k in
                       ("cool", "filament", "fan", "temp", "overhang",
                        "flow", "advance"))]
        print(f"{LOG} after side-btn hit words={hits[:40]}")
        print(f"{LOG} first words={[w[0] for w in words[:40]]}")
        cnt = 0
        for t, c, r, h, lx, ly in pp.kids(session):
            if not winutil.user32.IsWindowVisible(h):
                continue
            if ly < 500:
                continue
            if c in ("Static", "Edit", "ComboBox") or \
                    (c == "wxWindowNR" and t.strip()):
                print(f"{LOG} ctrl {c!r} t={t!r} rect={r} lx={lx} ly={ly}")
                cnt += 1
                if cnt >= 60:
                    break
        # 2) slot value dropdown
        sx, sy = m7.client(session, 100, 424)
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(0.3)
        winutil.real_click_screen(sx, sy)
        time.sleep(2.0)
        for h, p in winutil.enum_windows():
            if p != session.pid or h == main_hwnd:
                continue
            if not winutil.user32.IsWindowVisible(h):
                continue
            r = winutil.window_rect(h)
            cls = winutil.window_class(h)
            w, hh = r[2] - r[0], r[3] - r[1]
            if w < 50 or hh < 50:
                continue
            print(f"{LOG} popup hwnd=0x{h:x} cls={cls!r} rect={r} {w}x{hh}")
            try:
                cw, ch, bgra = winutil.capture_window(h)
                img = np.frombuffer(bgra, np.uint8).reshape(ch, cw, 4)[:, :, :3]
                cv2.imwrite(r"C:\coil\filament_popup.png", img)
                ws = mdu.ocr_words_img(img, scale=3)
                print(f"{LOG} popup words={[w[0] for w in ws][:50]}")
                for t, x, y, ww, wh in ws[:30]:
                    print(f"{LOG}  pw {t!r} ({x},{y},{ww},{wh})")
            except Exception as ex:
                print(f"{LOG} popup err={ex!r}")
        m7.dismiss_menus(session)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
