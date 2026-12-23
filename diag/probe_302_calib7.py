#!/usr/bin/env python3
# probe_302_calib7.py — enable Developer mode then locate Cut toolbar.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302g]"
def main():
    import argparse
    import m7_common as m7
    import m8x_273_travel_speed_combo as c273
    import m8x_296_gcode_output_combo as c296
    from harness import winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    out_dir=Path(args.datadir).parent
    s=boot_session(args,model=None)
    try:
        m7.ensure_maximized(s)
        dlg=c296.open_prefs(s)
        print(f"{LOG} prefs={dlg[:3] if dlg else None}")
        if dlg:
            print(f"{LOG} dev={c296.toggle_devmode(s,dlg)}")
        time.sleep(1.5)
        print(f"{LOG} cube={c273.add_cube(s)}"); time.sleep(1.5)
        pt=m7.select_object_strict(s); print(f"{LOG} select={pt}")
        time.sleep(0.8)
        cx,ctip=m7.find_slot(s, lambda t:"cut" in t.lower() or "dovetail" in t.lower())
        print(f"{LOG} cut slot={cx} tip={ctip!r}")
        sw,sh,buf=winutil.screen_grab()
        import cv2, numpy as np
        img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
        cv2.imwrite(str(out_dir/"probe302g.png"),img)
        if cx:
            m7.click_slot(s,cx); time.sleep(2.0)
            words=[w[0] for w in m7.words(s)]
            print(f"{LOG} cutwords={[w for w in words if any(q in w.lower() for q in ('cut','dovetail','planar','perform','mode','count','gap'))]}")
            sw,sh,buf=winutil.screen_grab()
            img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
            cv2.imwrite(str(out_dir/"probe302g_cut.png"),img)
        print(f"{LOG} alive={s.alive()}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
