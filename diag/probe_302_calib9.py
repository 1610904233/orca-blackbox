#!/usr/bin/env python3
# probe_302_calib9.py — open Cut panel, set Mode=Dovetail, inspect controls.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302i]"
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
        if dlg: c296.toggle_devmode(s,dlg)
        time.sleep(1.0)
        print(f"{LOG} cube={c273.add_cube(s)}"); time.sleep(1.5)
        pt=m7.select_object_strict(s); print(f"{LOG} select={pt}")
        print(f"{LOG} scale={m7.op_gizmo_field(s,lambda t:'scale' in t,'scale',0,'555.56')}")
        time.sleep(1.0)
        winutil.user32.SetCursorPos(1218,84); time.sleep(0.2)
        winutil.real_click_screen(1218,84,hold_ms=120); time.sleep(2.0)
        # click Mode combo
        winutil.user32.SetCursorPos(1383,136); time.sleep(0.2)
        winutil.real_click_screen(1383,136,hold_ms=150); time.sleep(1.0)
        import cv2, numpy as np
        sw,sh,buf=winutil.screen_grab()
        img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
        cv2.imwrite(str(out_dir/"probe302i_mode.png"),img)
        crop=img[80:500,1150:1600]
        ws=mdu.ocr_words_img(crop,scale=2,psm=6)
        print(f"{LOG} mode popup words={[(w[0],w[1]+1150,w[2]+80,w[3],w[4]) for w in ws]}")
        # click Dovetail word if found
        hit=next((w for w in ws if 'dovetail' in w[0].lower()),None)
        print(f"{LOG} dovetail hit={hit}")
        if hit:
            x=hit[1]+1150+hit[3]//2; y=hit[2]+80+hit[4]//2
            winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
            winutil.real_click_screen(x,y,hold_ms=150); time.sleep(1.5)
            sw,sh,buf=winutil.screen_grab()
            img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
            cv2.imwrite(str(out_dir/"probe302i_dovetail.png"),img)
            crop=img[80:750,1150:1600]
            ws2=mdu.ocr_words_img(crop,scale=2,psm=6)
            print(f"{LOG} dovetail panel words={[(w[0],w[1]+1150,w[2]+80,w[3],w[4]) for w in ws2]}")
        print(f"{LOG} alive={s.alive()}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
