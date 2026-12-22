#!/usr/bin/env python3
# probe_301_calib4.py — Cube+Sphere -> Select All -> Assemble -> Mesh Boolean
# gizmo screenshot/OCR panel labels.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p301d]"
def main():
    import argparse
    import m7_common as m7
    import m8x_152 as c152
    import m8x_240_arrange_plate as c240
    import m8x_273_travel_speed_combo as c273
    import m8x_286_flush_destination_combo as c286
    import probe_295_calib as p295
    from harness import winutil, mixing_util, export_util
    from harness import mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    out_dir=Path(args.datadir).parent
    s=boot_session(args,model=None)
    try:
        m7.ensure_maximized(s)
        print(f"{LOG} cube={c273.add_cube(s)}"); time.sleep(1.5)
        print(f"{LOG} sphere={p295.add_sphere(s)}"); time.sleep(2.0)
        print(f"{LOG} info={m7.object_info_text(s)[:200]!r}")
        # select all
        menu=c240.open_plate_menu(s)
        if menu:
            print(f"{LOG} select_all_idx={m7.click_menu_row(s,menu[0],menu[1],'Select All')}")
            time.sleep(1.0)
        # right-click object and Assemble
        got=None
        for cx,cy in [(1170,527),(1172,521)]+[p for p in m7.find_centroids(s,limit=5) if p[1]<850]:
            winutil.force_set_foreground(s.hwnd); time.sleep(0.3)
            sx,sy=m7.client(s,cx,cy)
            winutil.user32.SetCursorPos(sx,sy); time.sleep(0.25)
            winutil.real_right_click_screen(sx,sy)
            got=c152._poll_menu_at(s,sx,sy,timeout_s=3.0)
            if not got: continue
            labels=[(i,l) for i,l in m7.list_menu(got[1])]
            print(f"{LOG} rc({cx},{cy}) labels={labels[:10]}")
            if any('assemble' in l.lower() for _i,l in labels): break
            m7.dismiss_menus(s); got=None; time.sleep(0.4)
        if got:
            idx=m7.click_menu_row(s,got[0],got[1],"Assemble")
            print(f"{LOG} assemble_idx={idx}")
            time.sleep(2.0)
        print(f"{LOG} rows={c286.ocr_rows_band(s,550,760,x0=0,x1x=430,scale=3)}")
        # find & click Mesh Boolean slot
        bx,btip=m7.find_slot(s,lambda t:"mesh boolean" in t)
        print(f"{LOG} slot={bx} tip={btip!r}")
        if bx:
            m7.click_slot(s,bx); time.sleep(2.0)
        # screenshot + OCR
        sw,sh,buf=winutil.screen_grab()
        import cv2, numpy as np
        img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
        cv2.imwrite(str(out_dir/"probe301d_bool.png"),img)
        crop=img[20:260,1100:1750]
        ws=mdu.ocr_words_img(crop,scale=2,psm=6)
        print(f"{LOG} panel_ocr={[(w[0],w[1]+1100,w[2]+20,w[3],w[4]) for w in ws]}")
        print(f"{LOG} app alive={s.alive()}")
        return 0
    finally:
        s.close(); print(f"{LOG} app closed")
if __name__=="__main__": raise SystemExit(main())
