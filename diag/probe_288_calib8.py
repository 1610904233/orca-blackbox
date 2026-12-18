#!/usr/bin/env python3
# probe_288_calib8.py — screenshots of Manage Mixed Filaments and entry
# options menu after a gradient mix is saved.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p288h]"
ART = HERE / "artifacts"


def click_rect(rect):
    from harness import winutil
    x, y = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
    winutil.user32.SetCursorPos(x, y)
    time.sleep(0.2)
    winutil.real_click_screen(x, y)
    time.sleep(0.8)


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
    from harness import mix_dialog_util as mdu, mixing_util, import_util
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
        import_util.hide_dim_overlays()
        dlg = mdu.open_add_mix_dialog(session)
        if dlg:
            mdu.click_tab(session, dlg, "Gradient")
            time.sleep(0.8)
            screen_shot("p288_addmix_grad.png")
            mdu.click_button(session, dlg, "OK")
            time.sleep(2.0)
        ents = mdu.mix_entry_labels(session)
        print(f"{LOG} entries={[(a, b) for a, b, _ in ents]}")
        # Manage dialog
        manage = None
        for t, c, r, h in mixing_util.children(session.hwnd):
            if t.strip().lower() == "manage":
                manage = (r, h)
                break
        if manage:
            import_util.hide_dim_overlays()
            click_rect(manage[0])
            time.sleep(1.2)
            for c, t, r, h in mixing_util.toplevel(session.pid):
                if c == "#32770" and "Manage" in t:
                    screen_shot("p288_manage.png")
                    btn = mdu.button_state(h, "Cancel")
                    if btn:
                        click_rect(btn[0])
                    break
            time.sleep(1.0)
        # entry options menu
        ents = mdu.mix_entry_labels(session)
        if ents:
            mb = mdu.entry_menu_button(session, ents[0][1])
            if mb:
                import_util.hide_dim_overlays()
                click_rect(mb[0])
                time.sleep(0.8)
                screen_shot("p288_entrymenu.png")
                mdu._send_keys([(0x1B, False), (0x1B, True)])
                time.sleep(0.5)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
