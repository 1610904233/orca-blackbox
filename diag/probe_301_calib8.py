#!/usr/bin/env python3
# probe_301_calib8.py — subdivide one cube, boolean union/intersection/difference
# with undo between operations.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p301h]"

def hc(x,y,tag="",hold=150):
    from harness import winutil
    winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
    winutil.real_click_screen(x,y,hold_ms=hold); time.sleep(0.9)
    print(f"{LOG} click {tag} @({x},{y})")

def main():
    import argparse
    import m7_common as m7
    import m8x_152 as c152
    import m8x_273_travel_speed_combo as c273
    import m8x_283_wipe_tower_combo as c283
    import m8x_286_flush_destination_combo as c286
    from harness import winutil, mixing_util
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    out_dir=Path(args.datadir).parent
    s=boot_session(args,model=None)
    try:
        m7.ensure_maximized(s)
        print(f"{LOG} cube={c273.add_cube(s)}"); time.sleep(1.5)
        okc,n=c273.clone_once(s); print(f"{LOG} clone={okc} n={n}")
        print(f"{LOG} move={c283.move_x(s,135.5)}"); time.sleep(1.0)
        print(f"{LOG} info_after_move={m7.object_info_text(s)[:180]!r}")
        # subdivide left cube: right click 1170,527
        winutil.force_set_foreground(s.hwnd); time.sleep(0.3)
        winutil.user32.SetCursorPos(1170,527); time.sleep(0.25)
        winutil.real_right_click_screen(1170,527)
        got=c152._poll_menu_at(s,1170,527,timeout_s=3.0)
        print(f"{LOG} rc subdiv labels={[(i,l) for i,l in m7.list_menu(got[1])][:7] if got else None}")
        if got and any('subdiv' in l.lower() for _i,l in m7.list_menu(got[1])):
            nested=m7.click_menu_row(s,got[0],got[1],"Subdivision",nested=True)
            print(f"{LOG} nested={nested[:1] if nested else nested}")
            if nested:
                _i,(shwnd,shmenu)=nested
                subs=[(i,l) for i,l in m7.list_menu(shmenu)]; print(f"{LOG} subs={subs}")
                pick=next((p for p in subs if 'global subdivision' in p[1].lower()),None)
                if pick:
                    from m7_common import _menu_item_rect
                    mr=_menu_item_rect(shwnd,shmenu,pick[0])
                    if mr:
                        cx,cy=(mr[0]+mr[2])//2,(mr[1]+mr[3])//2
                        winutil.user32.SetCursorPos(cx,cy); time.sleep(0.35)
                        winutil.real_click_screen(cx,cy); time.sleep(3.0)
                        print(f"{LOG} clicked {pick[1]} @({cx},{cy})")
        time.sleep(2.0)
        print(f"{LOG} info_after_subdiv={m7.object_info_text(s)[:200]!r}")
        # select both objects via tree shift-click
        rows=c286.ocr_rows_band(s,550,720,x0=0,x1x=430,scale=3); print(f"{LOG} rows={rows}")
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
        print(f"{LOG} rc assemble labels={[(i,l) for i,l in m7.list_menu(got[1])][:5] if got else None}")
        if got:
            print(f"{LOG} assemble={m7.click_menu_row(s,got[0],got[1],'Assemble')}"); time.sleep(2.0)
        print(f"{LOG} info_assembly={m7.object_info_text(s)[:200]!r}")
        # boolean function
        def do_op(name, tab_x):
            bx,btip=m7.find_slot(s,lambda t:"mesh boolean" in t); print(f"{LOG} {name} slot={bx}")
            if bx: m7.click_slot(s,bx); time.sleep(1.5)
            hc(tab_x,135,f"{name}_tab")
            hc(1381,166,f"{name}_p1sel"); hc(1170,527,f"{name}_cubeL"); time.sleep(0.4)
            hc(1381,197,f"{name}_p2sel"); hc(1198,527,f"{name}_cubeR"); time.sleep(0.4)
            hc(1270,230,f"{name}_result"); time.sleep(3.0)
            info=m7.object_info_text(s); print(f"{LOG} {name} info={info[:220]!r}")
            print(f"{LOG} {name} rows={c286.ocr_rows_band(s,550,800,x0=0,x1x=430,scale=3)}")
            return info
        info_u=do_op("union", 1287)
        # undo ctrl+z
        winutil.user32.keybd_event(0x11,0,0,0); time.sleep(0.1)
        winutil.user32.keybd_event(0x5A,0,0,0); time.sleep(0.1)
        winutil.user32.keybd_event(0x5A,0,2,0); time.sleep(0.1)
        winutil.user32.keybd_event(0x11,0,2,0); time.sleep(2.0)
        print(f"{LOG} after_undo={m7.object_info_text(s)[:200]!r} rows={c286.ocr_rows_band(s,550,800,x0=0,x1x=430,scale=3)}")
        info_i=do_op("intersection", 1445)
        # undo
        winutil.user32.keybd_event(0x11,0,0,0); time.sleep(0.1)
        winutil.user32.keybd_event(0x5A,0,0,0); time.sleep(0.1)
        winutil.user32.keybd_event(0x5A,0,2,0); time.sleep(0.1)
        winutil.user32.keybd_event(0x11,0,2,0); time.sleep(2.0)
        print(f"{LOG} after_undo2={m7.object_info_text(s)[:200]!r} rows={c286.ocr_rows_band(s,550,800,x0=0,x1x=430,scale=3)}")
        info_d=do_op("difference", 1363)
        print(f"{LOG} alive={s.alive()}")
        return 0
    finally:
        s.close(); print(f"{LOG} app closed")
if __name__=="__main__": raise SystemExit(main())
