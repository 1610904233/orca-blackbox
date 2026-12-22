#!/usr/bin/env python3
# probe_294_ui4.py — try process-panel search for "timelapse".
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p294u4]"

def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import winutil, mix_dialog_util as mdu, process_panel as pp
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None)
    args=ap.parse_args(); args.model=None
    session=boot_session(args,model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} scope global={c286.click_scope(session,'Global')}")
        time.sleep(0.8)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        print(f"{LOG} others={pp.click_tab(session,'Others','skirt',timeout_s=20.0)}")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        # list clickable kids near process row right side
        f=pp.frect(session)
        print(f"{LOG} kids near process/preset row:")
        for t,c,r,h,lx,ly in pp.kids(session):
            if 450 <= ly <= 600 and lx >= 300:
                print(f"{LOG}  cls={c} text={t!r} lx={lx} ly={ly} w={r[2]-r[0]} h={r[3]-r[1]}")
        # click magnifier at approx (403,566) screen/client
        sx,sy=winutil.client_to_screen(session.hwnd,403,566)
        winutil.user32.SetCursorPos(sx,sy); time.sleep(0.2)
        winutil.real_click_screen(sx,sy); time.sleep(1.0)
        print(f"{LOG} after click search kids:")
        for t,c,r,h,lx,ly in pp.kids(session):
            if 500 <= ly <= 620 and (c=="Edit" or "search" in t.lower() or t=="" ):
                print(f"{LOG}  cls={c} text={t!r} lx={lx} ly={ly} w={r[2]-r[0]} h={r[3]-r[1]}")
        # find Edit near top of process panel
        edits=[(lx,ly,r,h) for t,c,r,h,lx,ly in pp.kids(session) if c=="Edit" and 500<=ly<=620]
        print(f"{LOG} search edits={edits}")
        if edits:
            lx,ly,r,h=edits[0]
            X,Y=winutil.client_to_screen(session.hwnd,lx+40,ly+12)
            winutil.real_click_screen(X,Y); time.sleep(0.3)
            mdu._send_chars("timelapse")
            time.sleep(1.5)
        print(f"{LOG} rows after search:")
        for y,t in c290.rows_now(session):
            print(f"{LOG}  {y}: {t!r}")
        # also screenshot
        import cv2,numpy as np
        sw,sh,buf=winutil.screen_grab()
        img=np.frombuffer(buf,np.uint8).reshape(sh,sw,4)[:,:,:3]
        cv2.imwrite(str(Path(args.datadir).parent/"p294_search.png"),img)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close(); print(f"{LOG} app closed")
if __name__=="__main__": raise SystemExit(main())
