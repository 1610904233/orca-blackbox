#!/usr/bin/env python3
# probe_303_calib.py — cuboid 60×20×20 via Size row, open Cut Dovetail Count3 Gap5, inspect defaults & validity.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p303a]"
def main():
    import argparse
    import cv2, numpy as np
    import m7_common as m7
    import m8x_273_travel_speed_combo as c273
    import m8x_296_gcode_output_combo as c296
    from harness import winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session
    WM_CHAR=0x0102
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    out_dir=Path(args.datadir).parent
    s=boot_session(args,model=None)
    try:
        m7.ensure_maximized(s)
        dlg=c296.open_prefs(s)
        if dlg: c296.toggle_devmode(s,dlg)
        time.sleep(1.0)
        print(f"{LOG} cube={c273.add_cube(s)}"); time.sleep(1.5)
        pt=m7.select_object_strict(s); print(f"{LOG} select={pt}")
        def shot(name):
            sw,sh,buf=winutil.screen_grab()
            img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
            cv2.imwrite(str(out_dir/name),img); return img
        def pwords(img):
            ws=mdu.ocr_words_img(img[100:760,1150:1700],scale=2,psm=6)
            return [(w[0],w[1]+1150,w[2]+100) for w in ws]
        # set Size X=60, Y=20, Z=20 via op_gizmo_field "size" row
        ok1, t1 = m7.op_gizmo_field(s, lambda t:'scale' in t,'size',0,'60')
        print(f"{LOG} sizeX={ok1}/{t1}")
        ok2, t2 = m7.op_gizmo_field(s, lambda t:'scale' in t,'size',1,'20')
        print(f"{LOG} sizeY={ok2}/{t2}")
        ok3, t3 = m7.op_gizmo_field(s, lambda t:'scale' in t,'size',2,'20')
        print(f"{LOG} sizeZ={ok3}/{t3}")
        time.sleep(1.0); print(f"{LOG} info={m7.object_info_text(s)[:140]!r}")
        # open Cut Dovetail
        winutil.user32.SetCursorPos(1218,84); time.sleep(0.2)
        winutil.real_click_screen(1218,84,hold_ms=120); time.sleep(2.0)
        winutil.user32.SetCursorPos(1383,136); time.sleep(0.2)
        winutil.real_click_screen(1383,136,hold_ms=150); time.sleep(0.8)
        winutil.user32.SetCursorPos(1390,192); time.sleep(0.2)
        winutil.real_click_screen(1390,192,hold_ms=150); time.sleep(1.5)
        img=shot("probe303a_dovetail.png")
        ws=pwords(img)
        print(f"{LOG} panel words={[w[0] for w in ws if any(q in w[0].lower() for q in ('depth','width','count','gap','spacing','warning','invalid','perform','dovetail','z:','x:','y:','cut'))]}")
        print(f"{LOG} all={[w[0] for w in ws]}")
        print(f"{LOG} info={m7.object_info_text(s)[:140]!r}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())