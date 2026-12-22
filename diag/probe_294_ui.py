#!/usr/bin/env python3
# probe_294_ui.py — find timelapse_type UI/preference in 2.5.0 build.
import sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))
LOG = "[p294u]"

def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import winutil, export_util, topbar_util, process_panel as pp
    from m7_common import _menu_item_rect
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args(); args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        # open Preferences via topbar dropdown
        menu = topbar_util.open_dropdown_menu(session)
        print(f"{LOG} menu={menu[:3] if menu else None}")
        if not menu:
            return 0
        _rect, mhwnd, hmenu = menu
        rows = [(x[0], x[1]) for x in topbar_util.menu_items(hmenu)]
        print(f"{LOG} menu_rows={rows}")
        idx = next((i for i, l in rows if "preference" in l.lower()), None)
        if idx is None:
            return 0
        mr = _menu_item_rect(mhwnd, hmenu, idx)
        x, y = (mr[0] + mr[2]) // 2, (mr[1] + mr[3]) // 2
        winutil.user32.SetCursorPos(x, y); time.sleep(0.2)
        winutil.real_click_screen(x, y); time.sleep(1.5)
        dlg = export_util.wait_toplevel(session.pid, lambda c, t, r: c == "#32770", timeout_s=8.0)
        print(f"{LOG} prefs={dlg[:3] if dlg else None}")
        if not dlg:
            return 0
        hwnd, rect = dlg[3], dlg[2]
        def dump(tag):
            kids = [(t.strip(), r) for t, r, ch in export_util._children_texts(hwnd) if t.strip()]
            hits = [k for k in kids if "timelapse" in k[0].lower() or "time lapse" in k[0].lower()]
            print(f"{LOG} {tag} kids={len(kids)} hits={hits}")
            if tag == "init":
                print(f"{LOG} {tag} sample={kids[:60]}")
            return kids
        dump("init")
        cx, cy = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
        winutil.user32.SetCursorPos(cx, cy)
        for i in range(30):
            winutil.user32.mouse_event(0x0800, 0, 0, -120, 0)
            time.sleep(0.15)
            kids = dump(f"s{i+1}")
            if any("timelapse" in k[0].lower() for k in kids):
                break
        winutil.close_window(hwnd); time.sleep(1.0)
        # Prepare -> Others dump rows after maybe devmode? just inspect
        m7.ensure_maximized(session)
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        print(f"{LOG} others={pp.click_tab(session, 'Others', 'skirt', timeout_s=20.0)}")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        found = []
        for step in range(16):
            rows = c290.rows_now(session)
            for y, t in rows:
                if "lapse" in t.lower() or "time" in t.lower():
                    found.append((y, t))
            vp = pp.options_viewport(session)
            if not vp:
                break
            pp.wheel_viewport(session, vp, 1, delta=-120)
            time.sleep(0.3)
        print(f"{LOG} others timelapse/time rows={found}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")

if __name__ == "__main__":
    raise SystemExit(main())
