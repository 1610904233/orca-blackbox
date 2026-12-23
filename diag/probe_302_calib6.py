#!/usr/bin/env python3
# probe_302_calib6.py — scale cube to 150^3, check Cut toolbar/gizmo.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302f]"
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
        ok,txt=m7.op_gizmo_field(s, lambda t:"scale" in t, "scale", 0, "555.56")
        print(f"{LOG} scale ok={ok} txt={txt!r} info={m7.object_info_text(s)[:200]!r}")
        time.sleep(1.0)
        cx,ctip=m7.find_slot(s, lambda t:"cut" in t.lower() or "dovetail" in t.lower())
        print(f"{LOG} cut slot={cx} tip={ctip!r}")
        if cx:
            m7.click_slot(s,cx); time.sleep(2.0)
            words=[w[0] for w in m7.words(s)]
            print(f"{LOG} cut words={words[:120]}")
            sw,sh,buf=winutil.screen_grab()
            import cv2, numpy as np
            img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
            cv2.imwrite(str(out_dir/"probe302f_cut.png"),img)
            print(f"{LOG} wrote probe302f_cut.png")
        print(f"{LOG} alive={s.alive()}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
