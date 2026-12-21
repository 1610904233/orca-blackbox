#!/usr/bin/env python3
# probe_293_m8b_pick.py — inspect new-build filament picker rows/scroll
# and official color popup for slot2 in the mixed fixture.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p293]"


def main():
    import argparse
    import m7_common as m7
    import m8_common as m8
    from harness import winutil, export_util
    from m3_common import MIXED_3MF, add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=MIXED_3MF)
    args = ap.parse_args()
    session = boot_session(args, model=args.model)
    try:
        m7.ensure_maximized(session)
        slots = m8.wait_slots(session)
        print(f"{LOG} slots={[(s['slot'], (s['combo'] or [None])[0]) for s in slots]}")
        pop, ch, how = m8._picker_open(session, 2)
        print(f"{LOG} picker open pop={pop} ch={hex(ch) if ch else None} how={how!r}")
        time.sleep(1.0)
        panes = m8._picker_panes(session)
        for p in panes:
            print(f"{LOG} pane rect={p['rect']} vendor={p['is_vendor']} "
                  f"rows={[(y, t) for y, t, x in p['rows']]}")
        filt = m8._filament_pane(session, panes)
        if filt:
            r = filt["rect"]
            cx, cy = r[0] + 60, (r[1] + r[3]) // 2
            for _ in range(24):
                winutil.real_wheel_screen(cx, cy, 3)
                time.sleep(0.05)
            time.sleep(0.4)
            rows = m8._screen_ocr_rows(r)
            print(f"{LOG} TOP rows={[(y, t, x) for y, t, x in rows]}")
            for i in range(14):
                winutil.real_wheel_screen(cx, cy, -1)
                time.sleep(0.3)
                rows = m8._screen_ocr_rows(r)
                print(f"{LOG} step{i+1} rows={[(y, t, x) for y, t, x in rows]}")
                if any("silk" in t.lower() for _y, t, _x in rows):
                    print(f"{LOG} FOUND SILK step={i+1}")
                    sw, sh, buf = winutil.screen_grab()
                    import cv2
                    import numpy as np
                    img = np.frombuffer(buf, np.uint8).reshape(sh, sw, 4)[:, :, :3]
                    cv2.imwrite(str(Path(args.datadir).parent / "p293_picker_silk.png"), img)
                    # click it for verification
                    y, t, x = next((y, t, x) for y, t, x in rows
                                   if "silk" in t.lower())
                    m8._row_click(session, max(20, x) + 55, y)
                    time.sleep(1.5)
                    print(f"{LOG} clicked row {t!r} y={y} combo now="
                          f"{m8.combo_text(ch)!r}")
                    break
        winutil.user32.keybd_event(0x1B, 0, 0, 0)
        winutil.user32.keybd_event(0x1B, 0, 2, 0)
        time.sleep(0.7)
        print(f"{LOG} after close slot2="
              f"{[(s['slot'], (s['combo'] or [None])[0]) for s in m8.wait_slots(session) if s['slot']==2]}")
        dlg = m8.click_color_picker(session, slot=2)
        print(f"{LOG} official popup dlg={dlg[:3] if dlg else None}")
        if dlg:
            kids = export_util._children_texts(dlg[3])
            print(f"{LOG} official kids={[(t.strip(), r) for t, r, _h in kids]}")
            print(f"{LOG} popup colour={m8.popup_colour_texts(dlg)}")
            m8.close_dialog_by_button(dlg, "Cancel")
            time.sleep(0.8)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
