#!/usr/bin/env python3
# probe_301_calib9.py — fresh sessions: intersection and difference volumes.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p301i]"
def hc(x,y,tag="",hold=150):
    from harness import winutil
    winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
    winutil.real_click_screen(x,y,hold_ms=hold); time.sleep(0.9)
def setup(s):
    import m7_common as m7
    import m8x_152 as c152
    import m8x_273_travel_speed_combo as c273
    import m8x_283_wipe_tower_combo as c283
    import m8x_286_flush_destination_combo as c286
    from harness import winutil
    m7.ensure_maximized(s)
    print(f"{LOG} cube={c273.add_cube(s)}"); time.sleep(1.5)
    print(f"{LOG} clone={c273.clone_once(s)}")
    cur,_=c283.read_position(s); print(f"{LOG} cur={cur}")
    print(f"{LOG} move={c283.move_x(s,135.5)}"); time.sleep(0.8)
    winutil.force_set_foreground(s.hwnd); time.sleep(0.3)
    winutil.user32.SetCursorPos(1170,527); time.sleep(0.25)
    winutil.real_right_click_screen(1170,527)
    got=c152._poll_menu_at(s,1170,527,timeout_s=3.0)
    if got:
        nested=m7.click_menu_row(s,got[0],got[1],"Subdivision",nested=True)
        if nested:
            _i,(shwnd,shmenu)=nested
            subs=[(i,l) for i,l in m7.list_menu(shmenu)]
            pick=next((p for p in subs if 'global' in p[1].lower()),None)
            if pick:
                from m7_common import _menu_item_rect
                mr=_menu_item_rect(shwnd,shmenu,pick[0]); cx,cy=(mr[0]+mr[2])//2,(mr[1]+mr[3])//2
                winutil.user32.SetCursorPos(cx,cy); time.sleep(0.3); winutil.real_click_screen(cx,cy); time.sleep(2.5)
    print(f"{LOG} subdiv info={m7.object_info_text(s)[:160]!r}")
    rows=c286.ocr_rows_band(s,550,720,x0=0,x1x=430,scale=3)
    cubes=[y for y,t in rows if 'cube' in t.lower()]; print(f"{LOG} cubes={cubes}")
    if len(cubes)>=2:
        winutil.user32.SetCursorPos(60,cubes[0]); time.sleep(0.25); winutil.real_click_screen(60,cubes[0]); time.sleep(0.4)
        winutil.user32.keybd_event(0x10,0,0,0); time.sleep(0.1)
        winutil.user32.SetCursorPos(60,cubes[1]); time.sleep(0.25); winutil.real_click_screen(60,cubes[1]); time.sleep(0.4)
        winutil.user32.keybd_event(0x10,0,2,0); time.sleep(0.4)
    winutil.force_set_foreground(s.hwnd); time.sleep(0.3)
    winutil.user32.SetCursorPos(1185,527); time.sleep(0.25)
    winutil.real_right_click_screen(1185,527)
    got=c152._poll_menu_at(s,1185,527,timeout_s=3.0)
    if got: print(f"{LOG} assemble={m7.click_menu_row(s,got[0],got[1],'Assemble')}"); time.sleep(1.5)
    print(f"{LOG} assembly info={m7.object_info_text(s)[:180]!r}")
def do_op(s,name,tabx):
    import m7_common as m7
    bx,btip=m7.find_slot(s,lambda t:"mesh boolean" in t); print(f"{LOG} {name} slot={bx}")
    if bx: m7.click_slot(s,bx); time.sleep(1.5)
    hc(tabx,135,name+"_tab")
    hc(1381,166,name+"_p1"); hc(1170,527,name+"_L")
    hc(1381,197,name+"_p2"); hc(1198,527,name+"_R")
    hc(1270,230,name+"_res"); time.sleep(3.0)
    print(f"{LOG} {name} info={m7.object_info_text(s)[:220]!r}")
def main():
    import argparse
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    for name,tabx in (("intersection",1445),("difference",1363)):
        print(f"{LOG} ==== {name} fresh session ====")
        s=boot_session(args,model=None)
        try:
            setup(s); do_op(s,name,tabx); print(f"{LOG} alive={s.alive()}")
        finally:
            s.close(); print(f"{LOG} closed {name}")
    return 0
if __name__=="__main__": raise SystemExit(main())
