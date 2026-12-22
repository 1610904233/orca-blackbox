#!/usr/bin/env python3
# probe_294_oldui.py — check whether Timelapse row exists on old package UI.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p294old]"

def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None)
    args=ap.parse_args(); args.model=None
    session=boot_session(args,model=None)
    try:
        m7.ensure_maximized(session)
        c238.switch_to_prepare(session); time.sleep(1.5)
        c286.click_scope(session,'Global'); time.sleep(0.8)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        print(f"{LOG} others={pp.click_tab(session,'Others','skirt',timeout_s=20.0)}")
        time.sleep(1.0); pp.neutralize_focus(session)
        seen=[]
        for step in range(22):
            rows=c290.rows_now(session)
            for y,t in rows:
                if (y,t) not in seen: seen.append((y,t))
            if any('lapse' in t.lower() for y,t in rows):
                print(f"{LOG} FOUND {[r for r in rows if 'lapse' in r[1].lower()]}")
                break
            vp=pp.options_viewport(session)
            if not vp: break
            pp.wheel_viewport(session,vp,1,delta=-120); time.sleep(0.3)
        print(f"{LOG} rows={len(seen)} special={[r for r in seen if any(q in r[1].lower() for q in ('special mode','slicing mode','spiral','lapse','fuzzy'))]}")
        return 0
    finally:
        session.close(); print(f"{LOG} app closed")
if __name__=="__main__": raise SystemExit(main())
