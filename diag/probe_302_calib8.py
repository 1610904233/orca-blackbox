#!/usr/bin/env python3
# probe_302_calib8.py — dev mode + scale 150 + click Cut slot x1218.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302h]"
def main():
    import argparse
    import m7_common as m7
    import m8x_273_travel_speed_combo as c273
    import m8x_296_gcode_output_combo as c296
    from harness import winutil
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    out_dir=Path(args.datadir).parent
    s=boot_session(args,model=None)
    try:
        m7.ensure_maximized(s)
        dlg=c296.open_prefs(s); print(f"{LOG} prefs={bool(dlg)}")
        if dlg: print(f"{LOG} dev={c296.toggle_devmode(s,dlg)}")
        time.sleep(1.0)
        print(f"{LOG} cube={c273.add_cube(s)}"); time.sleep(1.5)
        pt=m7.select_object_strict(s); print(f"{LOG} select={pt}")
        ok,txt=m7.op_gizmo_field(s, lambda t:"scale" in t, "scale", 0, "555.56")
        print(f"{LOG} scale={ok}/{txt} info={m7.object_info_text(s)[:180]!r}")
        time.sleep(1.0)
        # click Cut slot at x1218 (dev-mode layout)
        winutil.user32.SetCursorPos(1218,84); time.sleep(0.2)
        winutil.real_click_screen(1218,84,hold_ms=120); time.sleep(2.0)
        words=[w[0] for w in m7.words(s)]
        print(f"{LOG} words_cut={[w for w in words if any(q in w.lower() for q in ('cut','dovetail','planar','perform','模式','count','gap','depth','width'))]}")
        sw,sh,buf=winutil.screen_grab()
        import cv2, numpy as np
        img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
        cv2.imwrite(str(out_dir/"probe302h_cut.png"),img)
        print(f"{LOG} wrote probe302h_cut.png alive={s.alive()}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
