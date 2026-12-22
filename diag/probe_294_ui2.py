#!/usr/bin/env python3
# probe_294_ui2.py — devmode + others rows + printer settings scan for timelapse.
import sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))
LOG = "[p294u2]"

def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_283_wipe_tower_combo as c283
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import winutil, export_util, mixing_util, process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args(); args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} devmode={c283.enable_developer_mode(session)}")
        time.sleep(1.5)
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.0)
        print(f"{LOG} scope global={c286.click_scope(session, 'Global')}")
        time.sleep(0.8)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        print(f"{LOG} others={pp.click_tab(session, 'Others', 'skirt', timeout_s=20.0)}")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        allrows=[]
        for step in range(22):
            rows = c290.rows_now(session)
            for y,t in rows:
                if (y,t) not in allrows: allrows.append((y,t))
            if any("timelapse" in t.lower() or "time lapse" in t.lower() for y,t in rows):
                break
            vp=pp.options_viewport(session)
            if not vp: break
            pp.wheel_viewport(session, vp, 1, delta=-120)
            time.sleep(0.3)
        print(f"{LOG} others rows count={len(allrows)}")
        for y,t in allrows:
            if any(q in t.lower() for q in ("lapse","special mode","slicing mode","spiral","enable timelapse","timelapse")):
                print(f"{LOG}  row {y}: {t!r}")
        # also search for keyword via other tabs? open Printer settings and scan tabs OCR
        winutil.force_set_foreground(session.hwnd); time.sleep(0.3)
        winutil.real_click_screen(383, 158); time.sleep(2.0)
        pd = next((h for c,t,r,h in mixing_util.toplevel(session.pid)
                   if c=="#32770" and "printer" in (t or "").lower()), None)
        print(f"{LOG} printer dlg={pd} rect={winutil.window_rect(pd) if pd else None}")
        if pd:
            # scan top tab labels / initial page OCR
            import material_settings_util as M
            words = M.capture_words(pd)
            rows = M.rows_of(words)
            print(f"{LOG} printer top={rows[:8]}")
            hits=[r for r in rows if "lapse" in r[1].lower() or "time" in r[1].lower()]
            print(f"{LOG} printer initial time hits={hits}")
            winutil.close_window(pd); time.sleep(1.0)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")

if __name__ == "__main__":
    raise SystemExit(main())
