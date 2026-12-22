#!/usr/bin/env python3
# probe_301_calib7.py — boolean panel with hold clicks; test Union result.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p301g]"
def hc(x,y,tag=""):
    from harness import winutil
    winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
    winutil.real_click_screen(x,y,hold_ms=150); time.sleep(0.9)
    print(f"{LOG} click {tag} @({x},{y})")
def main():
    import argparse
    import m7_common as m7
    import m8x_152 as c152
    import m8x_273_travel_speed_combo as c273
    import m8x_283_wipe_tower_combo as c283
    import m8x_286_flush_destination_combo as c286
    from harness import winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    out_dir=Path(args.datadir).parent
    s=boot_session(args,model=None)
    try:
        m7.ensure_maximized(s)
        print(f"{LOG} cube={c273.add_cube(s)}"); time.sleep(1.5)
        okc,n=c273.clone_once(s); print(f"{LOG} clone={okc} n={n}")
        print(f"{LOG} move={c283.move_x(s,135.5)}"); time.sleep(1.0)
        rows=c286.ocr_rows_band(s,550,720,x0=0,x1x=430,scale=3)
        cubes=[y for y,t in rows if 'cube' in t.lower()]
        if len(cubes)>=2:
            winutil.user32.SetCursorPos(60,cubes[0]); time.sleep(0.25); winutil.real_click_screen(60,cubes[0]); time.sleep(0.5)
            winutil.user32.keybd_event(0x10,0,0,0); time.sleep(0.1)
            winutil.user32.SetCursorPos(60,cubes[1]); time.sleep(0.25); winutil.real_click_screen(60,cubes[1]); time.sleep(0.5)
            winutil.user32.keybd_event(0x10,0,2,0); time.sleep(0.5)
        winutil.force_set_foreground(s.hwnd); time.sleep(0.3)
        winutil.user32.SetCursorPos(1185,527); time.sleep(0.25)
        winutil.real_right_click_screen(1185,527)
        got=c152._poll_menu_at(s,1185,527,timeout_s=3.0)
        print(f"{LOG} got={bool(got)} labels={[(i,l) for i,l in m7.list_menu(got[1])][:4] if got else []}")
        if got:
            print(f"{LOG} assemble={m7.click_menu_row(s,got[0],got[1],'Assemble')}"); time.sleep(2.0)
        bx,btip=m7.find_slot(s,lambda t:"mesh boolean" in t)
        print(f"{LOG} slot={bx} {btip!r}")
        if bx: m7.click_slot(s,bx); time.sleep(1.5)
        import cv2, numpy as np
        def shot(name):
            sw,sh,buf=winutil.screen_grab()
            img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
            cv2.imwrite(str(out_dir/name),img); return img
        def ocrpanel(img):
            crop=img[110:260,1220:1520]
            ws=mdu.ocr_words_img(crop,scale=2,psm=6)
            return [(w[0],w[1]+1220,w[2]+110,w[3],w[4]) for w in ws]
        shot("probe301g_panel.png")
        hc(1381,166,"p1sel"); hc(1170,527,"cubeL"); time.sleep(0.5)
        img=shot("probe301g_p1.png"); print(f"{LOG} ocr_p1={ocrpanel(img)}")
        hc(1381,197,"p2sel"); hc(1198,527,"cubeR"); time.sleep(0.5)
        img=shot("probe301g_p2.png"); print(f"{LOG} ocr_p2={ocrpanel(img)}")
        # bottom button center guess from crop
        hc(1270,230,"result"); time.sleep(3.0)
        img=shot("probe301g_after.png")
        print(f"{LOG} info={m7.object_info_text(s)[:200]!r}")
        print(f"{LOG} rows={c286.ocr_rows_band(s,550,820,x0=0,x1x=430,scale=3)}")
        print(f"{LOG} alive={s.alive()}")
        return 0
    finally:
        s.close(); print(f"{LOG} app closed")
if __name__=="__main__": raise SystemExit(main())
