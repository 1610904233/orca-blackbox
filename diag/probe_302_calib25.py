#!/usr/bin/env python3
# probe_302_calib25.py — Count3 then click/drag Gap slider track; capture readouts.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302z]"
def main():
    import argparse
    import cv2, numpy as np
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
        winutil.user32.SetCursorPos(1383,136); time.sleep(0.2)
        winutil.real_click_screen(1383,136,hold_ms=150); time.sleep(0.8)
        winutil.user32.SetCursorPos(1390,192); time.sleep(0.2)
        winutil.real_click_screen(1390,192,hold_ms=150); time.sleep(1.5)
        def shot(name):
            sw,sh,buf=winutil.screen_grab()
            img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
            cv2.imwrite(str(out_dir/name),img)
            return img
        def panel_vals(img):
            crop=img[100:760,1150:1700]
            ws=mdu.ocr_words_img(crop,scale=2,psm=6)
            return [w[0] for w in ws]
        def click(x,y,hold=120):
            winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
            winutil.real_click_screen(x,y,hold_ms=hold); time.sleep(0.9)
        def drag(x0,y0,x1,y1,steps=12):
            winutil.user32.SetCursorPos(x0,y0); time.sleep(0.25)
            winutil.user32.mouse_event(0x0002,0,0,0,0); time.sleep(0.08)
            for i in range(1,steps+1):
                winutil.user32.SetCursorPos(x0+(x1-x0)*i//steps, y0+(y1-y0)*i//steps); time.sleep(0.05)
            time.sleep(0.08); winutil.user32.mouse_event(0x0004,0,0,0,0); time.sleep(0.8)
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        img=shot("probe302z_init.png"); print(f"{LOG} init tail={panel_vals(img)[-35:]}")
        # click track at 1331 (expect ~8 if range 0..80)
        click(1331,452,120)
        img=shot("probe302z_click1331.png"); print(f"{LOG} click1331 tail={panel_vals(img)[-35:]}")
        # reset gap (1492,452) then drag handle from 1333 to 1331
        click(1492,452,120)
        img=shot("probe302z_reset.png"); print(f"{LOG} reset tail={panel_vals(img)[-35:]}")
        drag(1333,458,1331,458,steps=8)
        img=shot("probe302z_drag2px.png"); print(f"{LOG} drag2 tail={panel_vals(img)[-35:]}")
        drag(1333,458,1310,458,steps=12)
        img=shot("probe302z_drag23px.png"); print(f"{LOG} drag23 tail={panel_vals(img)[-35:]}")
        print(f"{LOG} info={m7.object_info_text(s)[:120]!r}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
