#!/usr/bin/env python3
# probe_294_ui5.py — type into process search field and inspect matches.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p294u5]"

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
        c238.switch_to_prepare(session); time.sleep(1.5)
        c286.click_scope(session,'Global'); time.sleep(0.8)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        pp.click_tab(session,'Others','skirt',timeout_s=20.0); time.sleep(1.0)
        winutil.force_set_foreground(session.hwnd); time.sleep(0.3)
        # click search icon
        sx,sy=winutil.client_to_screen(session.hwnd,403,566)
        winutil.user32.SetCursorPos(sx,sy); time.sleep(0.2); winutil.real_click_screen(sx,sy); time.sleep(1.0)
        # find Edit near lx 40..60 ly 560..575
        cand=[(t,c,r,h,lx,ly) for t,c,r,h,lx,ly in pp.kids(session)
              if c=="Edit" and 35<=lx<=60 and 555<=ly<=580 and (r[2]-r[0])>200]
        print(f"{LOG} search edits={cand}")
        if not cand:
            return 0
        t,c,r,h,lx,ly=cand[0]
        # message click edit to focus then type
        rw=winutil.window_rect(h); cw,ch=rw[2]-rw[0],rw[3]-rw[1]
        lp=((ch//2)<<16)|((cw//2)&0xFFFF)
        winutil._send_msg(h,0x0201,0x0001,lp); winutil._send_msg(h,0x0202,0,lp)
        time.sleep(0.4)
        print(f"{LOG} typed_before={winutil.edit_text(h)!r}")
        mdu._send_chars("timelapse")
        time.sleep(1.5)
        print(f"{LOG} typed_after={winutil.edit_text(h)!r}")
        # click the search result row visible at ~ (120,605) client
        winutil.force_set_foreground(session.hwnd); time.sleep(0.2)
        rxx,ryy=winutil.client_to_screen(session.hwnd,120,605)
        winutil.user32.SetCursorPos(rxx,ryy); time.sleep(0.2)
        winutil.real_click_screen(rxx,ryy); time.sleep(1.5)
        print(f"{LOG} after click result rows:")
        for y,tx in c290.rows_now(session):
            print(f"{LOG} row {y}: {tx!r}")
        # dump controls near any rows containing time/lapse
        for y,tx in c290.rows_now(session):
            if 'lapse' in tx.lower() or 'time' in tx.lower():
                rc=c290.row_controls(session,y)
                print(f"{LOG} hit row {y} {tx!r} controls={[(c['text'],c['cls'],c['rect']) for c in rc]}")
        winutil.user32.SetCursorPos(*winutil.client_to_screen(session.hwnd,1000,700)); time.sleep(0.4)
        for y,tx in c290.rows_now(session):
            print(f"{LOG} rows2 {y}: {tx!r}")
        import cv2,numpy as np
        sw,sh,buf=winutil.screen_grab()
        img=np.frombuffer(buf,np.uint8).reshape(sh,sw,4)[:,:,:3]
        cv2.imwrite(str(Path(args.datadir).parent/"p294_search3.png"),img)
        return 0
    finally:
        session.close(); print(f"{LOG} app closed")
if __name__=="__main__": raise SystemExit(main())
