#!/usr/bin/env python3
# probe_303_calib2.py — boot with cuboid_60x20x20.stl, open Cut Dovetail, inspect defaults, Count3 Gap5.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p303b]"
def main():
    import argparse
    import cv2, numpy as np
    import m7_common as m7
    import m8x_296_gcode_output_combo as c296
    from harness import winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args()
    args.model=HERE/"tests"/"models"/"cuboid_60x20x20.stl"
    out_dir=Path(args.datadir).parent
    s=boot_session(args,model=args.model)
    try:
        m7.ensure_maximized(s)
        time.sleep(1.0)
        def shot(name):
            sw,sh,buf=winutil.screen_grab()
            img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
            cv2.imwrite(str(out_dir/name),img); return img
        def pwords(img):
            ws=mdu.ocr_words_img(img[100:760,1150:1700],scale=2,psm=6)
            return [(w[0],w[1]+1150,w[2]+100) for w in ws]
        print(f"{LOG} info0={m7.object_info_text(s)[:140]!r}")
        dlg=c296.open_prefs(s)
        if dlg: c296.toggle_devmode(s,dlg)
        time.sleep(1.0)
        # select model via centroid
        pt=m7.select_object_strict(s); print(f"{LOG} select={pt}")
        # open Cut + Dovetail
        winutil.user32.SetCursorPos(1218,84); time.sleep(0.2)
        winutil.real_click_screen(1218,84,hold_ms=120); time.sleep(2.0)
        winutil.user32.SetCursorPos(1383,136); time.sleep(0.2)
        winutil.real_click_screen(1383,136,hold_ms=150); time.sleep(0.8)
        winutil.user32.SetCursorPos(1390,192); time.sleep(0.2)
        winutil.real_click_screen(1390,192,hold_ms=150); time.sleep(1.5)
        img=shot("probe303b_dovetail.png")
        ws=pwords(img)
        print(f"{LOG} panel all={[w[0] for w in ws]}")
        print(f"{LOG} info={m7.object_info_text(s)[:140]!r}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
