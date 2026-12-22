#!/usr/bin/env python3
# probe_294_ps.py — scan Printer settings tabs for Timelapse controls.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p294ps]"

def main():
    import argparse
    import m7_common as m7
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import winutil, mixing_util, mix_dialog_util as mdu, export_util
    import material_settings_util as M
    from m3_common import add_common_args, boot_session
    import cv2, numpy as np
    ap=add_common_args(argparse.ArgumentParser(),default_model=None)
    args=ap.parse_args(); args.model=None
    session=boot_session(args,model=None)
    try:
        m7.ensure_maximized(session)
        time.sleep(1.0)
        winutil.force_set_foreground(session.hwnd); time.sleep(0.3)
        winutil.real_click_screen(383,158); time.sleep(2.0)
        pd=next((h for c,t,r,h in mixing_util.toplevel(session.pid) if c=='#32770' and 'printer' in (t or '').lower()),None)
        print(f"{LOG} pd={pd} rect={winutil.window_rect(pd) if pd else None}")
        if not pd: return 0
        winutil.force_set_foreground(pd); time.sleep(0.4)
        w,h,bgra=winutil.capture_window(pd)
        img=np.frombuffer(bgra,np.uint8).reshape(h,w,4)[:,:,:3].copy()
        # top strip OCR psm6
        strip=img[30:100,:]
        ws=mdu.ocr_words_img(strip,scale=3,psm=6)
        print(f"{LOG} top words={[(t,x,y+30,ww,hh) for t,x,y,ww,hh in ws]}")
        # click each unique x from words in top strip then OCR full dialog rows
        xs=[]
        for t,x,y,ww,hh in ws:
            cx=x+ww//2
            if not xs or abs(cx-xs[-1][0])>25:
                xs.append((cx,t))
        print(f"{LOG} tab x candidates={xs}")
        hits=[]
        for cx,t in xs:
            sx,sy=winutil.client_to_screen(pd,cx,65)
            winutil.user32.SetCursorPos(sx,sy); time.sleep(0.15); winutil.real_click_screen(sx,sy); time.sleep(1.2)
            words=M.capture_words(pd); rows=M.rows_of(words)
            lh=[(y,tx) for y,tx in rows if any(q in tx.lower() for q in ('lapse','time','traditional','smooth'))]
            print(f"{LOG} tab x={cx} word={t!r} rows={len(rows)} timehits={lh[:10]}")
            if lh: hits.append((t,lh))
            # scroll down and check hits
            for k in range(3):
                M.wheel_dialog(pd,3,-120); time.sleep(0.3)
                words=M.capture_words(pd); rows=M.rows_of(words)
                lh=[(y,tx) for y,tx in rows if any(q in tx.lower() for q in ('lapse','time','traditional','smooth'))]
                if lh:
                    print(f"{LOG}  scroll{k+1} timehits={lh[:10]}")
                    hits.append((t,lh))
            # scroll back to top
            M.wheel_dialog(pd,8,120); time.sleep(0.5)
        print(f"{LOG} ALL HITS={hits}")
        winutil.close_window(pd); time.sleep(1.0)
        return 0
    finally:
        session.close(); print(f"{LOG} app closed")
if __name__=="__main__": raise SystemExit(main())
