#!/usr/bin/env python3
# probe_301_calib5.py — move cube overlap, Assemble, Mesh Boolean panel,
# select parts Union, inspect result.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p301e]"
def main():
    import argparse
    import m7_common as m7
    import m8x_152 as c152
    import m8x_240_arrange_plate as c240
    import m8x_273_travel_speed_combo as c273
    import m8x_283_wipe_tower_combo as c283
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    out_dir=Path(args.datadir).parent; g0=out_dir/"probe301e_g0.gcode"
    s=boot_session(args,model=None)
    try:
        m7.ensure_maximized(s)
        print(f"{LOG} cube={c273.add_cube(s)}"); time.sleep(1.5)
        okc,n=c273.clone_once(s); print(f"{LOG} clone={okc} n={n}")
        cur,boxes=c283.read_position(s)
        print(f"{LOG} pos cur={cur} boxes={boxes}")
        if cur is not None:
            print(f"{LOG} move_x={c283.move_x(s,135.5)}")
        time.sleep(1.0)
        # slice once to check overlap centers
        print(f"{LOG} slice={c290.slice_export(s,g0,'ov')}")
        if g0.exists():
            for l in g0.read_text(errors='replace').splitlines():
                if "EXCLUDE_OBJECT_DEFINE" in l: print(f"{LOG} DEF {l.strip()[:190]}")
        # select all -> right-click -> Assemble
        menu=c240.open_plate_menu(s)
        if menu: print(f"{LOG} selall={m7.click_menu_row(s,menu[0],menu[1],'Select All')}")
        time.sleep(1.0)
        got=None
        for cx,cy in [(1170,527),(1172,521),(1140,527),(1200,527)]:
            winutil.force_set_foreground(s.hwnd); time.sleep(0.3)
            sx,sy=m7.client(s,cx,cy)
            winutil.user32.SetCursorPos(sx,sy); time.sleep(0.25)
            winutil.real_right_click_screen(sx,sy)
            got=c152._poll_menu_at(s,sx,sy,timeout_s=3.0)
            if not got: continue
            labels=[(i,l) for i,l in m7.list_menu(got[1])]
            print(f"{LOG} rc({cx},{cy}) labels={labels[:6]}")
            if any('assemble' in l.lower() for _i,l in labels): break
            m7.dismiss_menus(s); got=None; time.sleep(0.4)
        if got:
            print(f"{LOG} assemble={m7.click_menu_row(s,got[0],got[1],'Assemble')}")
            time.sleep(2.0)
        print(f"{LOG} rows={c286.ocr_rows_band(s,500,760,x0=0,x1x=430,scale=3)}")
        bx,btip=m7.find_slot(s,lambda t:"mesh boolean" in t)
        print(f"{LOG} slot={bx} {btip!r}")
        if bx: m7.click_slot(s,bx); time.sleep(1.5)
        # screenshot helper
        import cv2, numpy as np
        def shot(name):
            sw,sh,buf=winutil.screen_grab()
            img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
            cv2.imwrite(str(out_dir/name),img)
            return img
        shot("probe301e_panel.png")
        # Part1 select -> click left cube guess
        winutil.real_click_screen(1381,166); time.sleep(1.0)
        winutil.real_click_screen(1148,527); time.sleep(1.0)
        shot("probe301e_p1.png")
        # Part2 select -> click right cube guess
        winutil.real_click_screen(1381,197); time.sleep(1.0)
        winutil.real_click_screen(1192,527); time.sleep(1.0)
        img=shot("probe301e_p2.png")
        crop=img[110:260,1220:1520]
        ws=mdu.ocr_words_img(crop,scale=2,psm=6)
        print(f"{LOG} panel_ocr={[(w[0],w[1]+1220,w[2]+110,w[3],w[4]) for w in ws]}")
        # try click bottom button approx (1275,230)
        winutil.real_click_screen(1275,230); time.sleep(3.0)
        img2=shot("probe301e_after.png")
        print(f"{LOG} info={m7.object_info_text(s)[:200]!r}")
        print(f"{LOG} rows2={c286.ocr_rows_band(s,500,800,x0=0,x1x=430,scale=3)}")
        print(f"{LOG} app alive={s.alive()}")
        return 0
    finally:
        s.close(); print(f"{LOG} app closed")
if __name__=="__main__": raise SystemExit(main())
