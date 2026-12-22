#!/usr/bin/env python3
# probe_294_ps4.py — Printer settings with Advanced ON: full Basic scroll + all tabs scan.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p294ps4]"

def wheel_at(x,y,notches,delta=-120):
    import ctypes
    from harness import winutil
    winutil.user32.SetCursorPos(x,y); time.sleep(0.15)
    for _ in range(notches):
        ev=winutil._INPUT(); ev.type=0; ev.value.dx=0; ev.value.dy=0
        ev.value.mouseData=delta & 0xFFFFFFFF; ev.value.dwFlags=0x0800
        winutil.user32.SendInput(1,ctypes.byref(ev),ctypes.sizeof(winutil._INPUT))
        time.sleep(0.08)
    time.sleep(0.4)

def main():
    import argparse
    import m7_common as m7
    from harness import winutil, mixing_util, mix_dialog_util as mdu
    import material_settings_util as M
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None)
    args=ap.parse_args(); args.model=None
    session=boot_session(args,model=None)
    try:
        m7.ensure_maximized(session); time.sleep(0.8)
        winutil.force_set_foreground(session.hwnd); time.sleep(0.2)
        winutil.real_click_screen(383,158); time.sleep(2.0)
        pd=next((h for c,t,r,h in mixing_util.toplevel(session.pid) if c=='#32770' and 'printer' in (t or '').lower()),None)
        print(f"{LOG} pd={pd} rect={winutil.window_rect(pd) if pd else None}")
        if not pd: return 0
        winutil.force_set_foreground(pd); time.sleep(0.3)
        # click Advanced switch near OCR word
        for w,x,y,ww,hh in M.capture_words(pd):
            if w.strip().lower()=='advanced' and y<50:
                sx,sy=winutil.client_to_screen(pd,x+ww+20,y+hh//2)
                winutil.user32.SetCursorPos(sx,sy); time.sleep(0.2)
                winutil.real_click_screen(sx,sy); time.sleep(1.5)
                print(f"{LOG} clicked adv @({sx},{sy}) word={w!r}")
                break
        rows0=M.rows_of(M.capture_words(pd))
        print(f"{LOG} after adv top={rows0[:4]}")
        dl,dt,dr,db=winutil.window_rect(pd)
        def scan(tag):
            allr=[]; hits=[]
            for i in range(14):
                rows=M.rows_of(M.capture_words(pd))
                for y,t in rows:
                    if (y,t) not in allr: allr.append((y,t))
                for y,t in rows:
                    if any(q in t.lower() for q in ('lapse','time','traditional','smooth','enable')):
                        if (y,t) not in hits: hits.append((y,t))
                wheel_at(dl+60,dt+180,2,-120)
            print(f"{LOG} {tag} rows={len(allr)} hits={hits[:30]}")
            print(f"{LOG} {tag} last={allr[-12:]}")
            wheel_at(dl+60,dt+180,15,120)
            return allr,hits
        scan("Basic")
        # click tabs by top words psm6
        import cv2,numpy as np
        w,h,bgra=winutil.capture_window(pd)
        img=np.frombuffer(bgra,np.uint8).reshape(h,w,4)[:,:,:3].copy()
        ws=mdu.ocr_words_img(img[30:100,:],scale=3,psm=6)
        print(f"{LOG} tab words={[(t,x,y+30,ww,hh) for t,x,y,ww,hh in ws]}")
        # choose click xs for any tab keywords
        seen_x=[]
        for t,x,y,ww,hh in ws:
            if any(q in t.lower() for q in ('machine','multimaterial','extruder','motion','g-code')):
                cx=x+ww//2
                if not any(abs(cx-sx)<30 for sx in seen_x):
                    seen_x.append(cx)
                    sx,sy=winutil.client_to_screen(pd,cx,62)
                    winutil.user32.SetCursorPos(sx,sy); time.sleep(0.15); winutil.real_click_screen(sx,sy); time.sleep(1.0)
                    print(f"{LOG} clicked tab word {t!r} x={cx}")
                    scan(f"tab_{t}")
        winutil.close_window(pd); time.sleep(1.0)
        return 0
    finally:
        session.close(); print(f"{LOG} app closed")
if __name__=="__main__": raise SystemExit(main())
