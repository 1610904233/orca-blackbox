#!/usr/bin/env python3
# probe_294_ps2.py — scan Printer settings tabs including Machine G-code/Multimaterial.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p294ps2]"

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
        for label,x in [("Basic",98),("Machine",240),("Multimaterial",345),("Extruder1",425),("Extruder2",495),("Extruder3",565),("Extruder4",635),("Motion",690)]:
            sx,sy=winutil.client_to_screen(pd,x,65)
            winutil.user32.SetCursorPos(sx,sy); time.sleep(0.15); winutil.real_click_screen(sx,sy); time.sleep(1.0)
            words=M.capture_words(pd); rows=M.rows_of(words)
            head=rows[:6]
            hits=[(y,tx) for y,tx in rows if any(q in tx.lower() for q in ('lapse','time','traditional','smooth','slicing'))]
            print(f"{LOG} click {label} x={x} rows={len(rows)} head={head[:3]} hits={hits[:10]}")
            # scroll to bottom checking
            for k in range(4):
                M.wheel_dialog(pd,3,-120); time.sleep(0.3)
                rows=M.rows_of(M.capture_words(pd))
                hits=[(y,tx) for y,tx in rows if any(q in tx.lower() for q in ('lapse','time','traditional','smooth','slicing'))]
                if hits:
                    print(f"{LOG}  scroll{k+1} hits={hits[:10]}")
            M.wheel_dialog(pd,10,120); time.sleep(0.4)
        winutil.close_window(pd); time.sleep(1.0)
        return 0
    finally:
        session.close(); print(f"{LOG} app closed")
if __name__=="__main__": raise SystemExit(main())
