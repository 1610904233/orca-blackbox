#!/usr/bin/env python3
# probe_302_calib3.py — activate Cut gizmo: select object, foreground, C key.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302c]"
def main():
    import argparse
    import m7_common as m7
    import m8x_273_travel_speed_combo as c273
    from harness import winutil
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    out_dir=Path(args.datadir).parent
    s=boot_session(args,model=None)
    try:
        m7.ensure_maximized(s)
        print(f"{LOG} cube={c273.add_cube(s)}"); time.sleep(1.5)
        pt=m7.select_object_strict(s); print(f"{LOG} select={pt}")
        winutil.force_set_foreground(s.hwnd); time.sleep(0.5)
        # click object with real click to ensure canvas focus
        sx,sy=m7.client(s,pt[0],pt[1]); winutil.user32.SetCursorPos(sx,sy); time.sleep(0.2)
        winutil.real_click_screen(sx,sy,hold_ms=120); time.sleep(0.8)
        winutil.force_set_foreground(s.hwnd); time.sleep(0.4)
        winutil.user32.SetCursorPos(sx,sy); time.sleep(0.2)
        winutil.user32.keybd_event(0x43,0,0,0); time.sleep(0.1); winutil.user32.keybd_event(0x43,0,2,0); time.sleep(2.0)
        words=[w[0] for w in m7.words(s)]
        print(f"{LOG} words_after_C={words[:80]}")
        hits=[w for w in words if any(q in w.lower() for q in ('cut','dovetail','perform','planar','connector'))]
        print(f"{LOG} cutwords={hits}")
        sw,sh,buf=winutil.screen_grab()
        import cv2, numpy as np
        img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
        cv2.imwrite(str(out_dir/"probe302c_cut.png"),img)
        print(f"{LOG} wrote probe302c_cut.png alive={s.alive()}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
