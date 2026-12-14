#!/usr/bin/env python3
# probe_265_speed_edit.py — isolate setting the overhang fan speed Edit in
# the Material settings dialog (message-level vs real typing), verify live
# readback and persistence after close/reopen. diag-only.
import ctypes
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe265spd]"


def main() -> int:
    import argparse

    import m7_common as m7
    from harness import winutil, mix_dialog_util as mdu
    from harness.process_panel import focus_hwnd
    from m3_common import add_common_args, boot_session
    import probe_265_cooling_ui as P

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        dlg = P.open_dialog(session)
        print(f"{LOG} dlg={hex(dlg) if dlg else None}")
        if not dlg:
            return 1
        P.click_advanced_right(session, dlg)
        P.click_cooling_tab(session, dlg)
        P.wheel_dialog(dlg, 3, -120)
        ox, oy = winutil.client_to_screen(dlg, 0, 0)
        rows = P.rows_of(P.capture_words(dlg))
        spd_y = None
        for y, t in rows:
            low = t.lower()
            if "100" in low and "%" in low and "threshold" not in low \
                    and "for" not in low:
                spd_y = y
                print(f"{LOG} speed row y={y} {t!r}")
                break
        target = None
        for k in P.all_children(dlg):
            if winutil.window_class(k) != "Edit":
                continue
            r = winutil.window_rect(k)
            cy = (r[1] + r[3]) // 2 - oy
            if spd_y is not None and abs(cy - spd_y) <= 18:
                target = (r, k)
                break
        print(f"{LOG} edit={target}")
        if not target:
            return 1
        r, h = target
        print(f"{LOG} before edit_value={mdu.edit_value(h)!r}")
        cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        # dump Button texts (OK/Cancel?)
        for k in P.all_children(dlg):
            if winutil.window_class(k) == "Button":
                tt = winutil.window_title(k)
                if tt.strip():
                    print(f"{LOG} btn {tt!r} rect={winutil.window_rect(k)}")
        # attempt 1: real click with focus verification + real keys
        winutil.force_set_foreground(dlg)
        time.sleep(0.4)
        for _ in range(4):
            winutil.user32.SetCursorPos(cx, cy)
            time.sleep(0.15)
            winutil.real_click_screen(cx, cy)
            time.sleep(0.5)
            fh = focus_hwnd(h)
            print(f"{LOG} focus={hex(fh) if fh else None} target={hex(h)}")
            if fh == h:
                break
        mdu._send_keys([(0x11, False), (0x41, False), (0x41, True),
                        (0x11, True)])
        time.sleep(0.15)
        mdu._send_keys([(0x2E, False), (0x2E, True)])
        time.sleep(0.2)
        mdu._send_chars("80")
        time.sleep(0.3)
        print(f"{LOG} after real typing={mdu.edit_value(h)!r}")
        mdu._send_keys([(0x09, False), (0x09, True)])  # Tab
        time.sleep(0.5)
        print(f"{LOG} after Tab={mdu.edit_value(h)!r}")
        mdu._send_keys([(0x0D, False), (0x0D, True)])  # Enter
        time.sleep(0.5)
        print(f"{LOG} after Enter={mdu.edit_value(h)!r}")
        # attempt 2: message-level EM_SETSEL + WM_CHAR
        winutil._send_msg(h, 0x00B1, 0, -1)
        time.sleep(0.2)
        winutil.msg_text(h, "80")
        time.sleep(0.3)
        print(f"{LOG} after msg set={mdu.edit_value(h)!r}")
        winutil._send_msg(h, 0x0100, 0x0D, 0)
        winutil._send_msg(h, 0x0101, 0x0D, 0)
        time.sleep(0.5)
        print(f"{LOG} after msg enter={mdu.edit_value(h)!r}")
        # real click the threshold combo to move focus off the Edit (fires
        # the wx text/kill-focus event), then ESC the popup
        winutil.real_click_screen(880, 550)
        time.sleep(0.6)
        mdu._send_keys([(0x1B, False), (0x1B, True)])
        time.sleep(0.5)
        print(f"{LOG} after focus-out={mdu.edit_value(h)!r}")
        P.show_values("after", dlg)
        winutil.close_window(dlg)
        time.sleep(1.5)
        dlg2 = P.open_dialog(session)
        print(f"{LOG} reopen={hex(dlg2) if dlg2 else None}")
        if dlg2:
            P.click_cooling_tab(session, dlg2)
            texts = " ".join(t for _y, t in
                             P.rows_of(P.capture_words(dlg2))).lower()
            if "activation" not in texts:
                P.click_advanced_right(session, dlg2)
            P.wheel_dialog(dlg2, 3, -120)
            P.show_values("reopen", dlg2)
            winutil.close_window(dlg2)
            time.sleep(1.0)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
