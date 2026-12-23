#!/usr/bin/env python3
# probe_302_calib5.py — switch Objects scope then right-click tree row menu.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302e]"
def main():
    import argparse
    import m7_common as m7
    import m8x_152 as c152
    import m8x_273_travel_speed_combo as c273
    import m8x_286_flush_destination_combo as c286
    from harness import winutil
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    s=boot_session(args,model=None)
    try:
        m7.ensure_maximized(s)
        print(f"{LOG} cube={c273.add_cube(s)}"); time.sleep(1.5)
        # click Objects scope near Process row
        winutil.real_click_screen(166,527); time.sleep(1.5)
        rows=c286.ocr_rows_band(s,550,720,x0=0,x1x=430,scale=3)
        print(f"{LOG} rows={rows}")
        cubes=[y for y,t in rows if 'cube' in t.lower()]
        y=cubes[0] if cubes else 606
        winutil.force_set_foreground(s.hwnd); time.sleep(0.3)
        winutil.user32.SetCursorPos(80,y); time.sleep(0.25)
        winutil.real_click_screen(80,y); time.sleep(0.5)
        winutil.real_right_click_screen(80,y)
        got=c152._poll_menu_at(s,80,y,timeout_s=3.0)
        labels=[(i,l) for i,l in m7.list_menu(got[1])] if got else []
        print(f"{LOG} tree menu labels={labels}")
        if got:
            hit=next(((i,l) for i,l in labels if 'cut' in l.lower() or '剪切' in l),None)
            print(f"{LOG} cut hit={hit}")
            if hit:
                nested=m7.click_menu_row(s,got[0],got[1],hit[1],nested=True)
                print(f"{LOG} nested={nested}")
                if nested:
                    _i,(shwnd,shmenu)=nested
                    print(f"{LOG} submenus={[(i,l) for i,l in m7.list_menu(shmenu)]}")
        print(f"{LOG} alive={s.alive()}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
