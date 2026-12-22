#!/usr/bin/env python3
# probe_294_ps3.py — full Basic info scroll + Advanced switch check.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p294ps3]"

def main():
    import argparse
    import m7_common as m7
    from harness import winutil, mixing_util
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
        print(f"{LOG} pd={pd}")
        if not pd: return 0
        winutil.force_set_foreground(pd); time.sleep(0.3)
        rows=M.rows_of(M.capture_words(pd))
        print(f"{LOG} top rows={rows[:10]}")
        seen=[]
        for i in range(18):
            rows=M.rows_of(M.capture_words(pd))
            for y,t in rows:
                if (y,t) not in seen: seen.append((y,t))
            hits=[(y,t) for y,t in rows if any(q in t.lower() for q in ('lapse','time','camera','enable','traditional','smooth'))]
            if hits: print(f"{LOG} step{i} hits={hits}")
            M.wheel_dialog(pd,2,-120); time.sleep(0.3)
        print(f"{LOG} all timelapse/time rows={[r for r in seen if any(q in r[1].lower() for q in ('lapse','time','camera','traditional','smooth'))]}")
        print(f"{LOG} last rows={seen[-25:]}")
        # check advanced switch words top area and click
        rows=M.rows_of(M.capture_words(pd))
        for y,t in rows[:5]:
            if 'advanced' in t.lower():
                print(f"{LOG} advanced top row {y} {t!r}")
        # click approximate switch near right of word Advanced in title row
        import material_settings_util as MS
        for w,x,y,ww,hh in MS.capture_words(pd):
            if w.strip().lower()=='advanced' and y<50:
                sx,sy=winutil.client_to_screen(pd,x+ww+20,y+hh//2)
                print(f"{LOG} click advanced @({sx},{sy})")
                winutil.real_click_screen(sx,sy); time.sleep(1.5)
                rows2=M.rows_of(M.capture_words(pd))
                print(f"{LOG} after adv top rows={rows2[:8]}")
                break
        winutil.close_window(pd); time.sleep(1.0)
        return 0
    finally:
        session.close(); print(f"{LOG} app closed")
if __name__=="__main__": raise SystemExit(main())
