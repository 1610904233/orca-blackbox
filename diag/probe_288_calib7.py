#!/usr/bin/env python3
# probe_288_calib7.py — search Preferences and main-window child texts for
# cadence/bias/gradient/mixed option labels.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p288g]"


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import winutil, export_util, topbar_util, mixing_util
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        c238.switch_to_prepare(session)
        time.sleep(1.0)
        # dump main window child texts matching keywords
        keys = ("cadence", "bias", "dither", "gradient", "mixed", "local-z",
                "local z", "subdiv")
        print(f"{LOG} main-window matching child texts:")
        for t, c, r, h in mixing_util.children(session.hwnd):
            tl = t.strip().lower()
            if tl and any(k in tl for k in keys):
                print(f"{LOG}  main {c} {t.strip()[:100]!r} vis={bool(winutil.user32.IsWindowVisible(h))} rect={r}")
        # open Preferences
        menu = topbar_util.open_dropdown_menu(session)
        if not menu:
            print(f"{LOG} no dropdown")
            return 0
        _rect, mhwnd, hmenu = menu
        rows = [(x[0], x[1]) for x in topbar_util.menu_items(hmenu)]
        idx = next((i for i, l in rows if "preference" in l.lower()), None)
        if idx is None:
            return 0
        mr = m7._menu_item_rect(mhwnd, hmenu, idx)
        x, y = (mr[0] + mr[2]) // 2, (mr[1] + mr[3]) // 2
        winutil.user32.SetCursorPos(x, y)
        time.sleep(0.2)
        winutil.real_click_screen(x, y)
        time.sleep(1.5)
        dlg = export_util.wait_toplevel(
            session.pid, lambda c, t, r: c == "#32770", timeout_s=8.0)
        print(f"{LOG} prefs dlg={dlg[:3] if dlg else None}")
        if dlg:
            dhwnd = dlg[3]
            print(f"{LOG} prefs child texts:")
            for t, c, r, h in mixing_util.children(dhwnd):
                tl = t.strip().lower()
                if tl and (any(k in tl for k in keys) or
                           any(k in tl for k in ("option", "setting", "color",
                                                 "filament", "display"))):
                    print(f"{LOG}  pref {c} {t.strip()[:120]!r} vis={bool(winutil.user32.IsWindowVisible(h))} rect={r}")
            # try wheel down and check again around middle/bottom static labels
            cx = (dlg[2][0] + dlg[2][2]) // 2
            cy = (dlg[2][1] + dlg[2][3]) // 2
            found = []
            for i in range(55):
                for t, c, r, h in mixing_util.children(dhwnd):
                    tl = t.strip().lower()
                    if tl and any(k in tl for k in keys) and t.strip() not in found:
                        found.append(t.strip())
                        print(f"{LOG}  pref scroll{i} {c} {t.strip()[:120]!r} vis={bool(winutil.user32.IsWindowVisible(h))}")
                winutil.user32.SetCursorPos(cx, cy)
                time.sleep(0.05)
                winutil.user32.mouse_event(0x0800, 0, 0, -120, 0)
                time.sleep(0.18)
            print(f"{LOG} pref found={found}")
            winutil.close_window(dhwnd)
            time.sleep(1.0)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
