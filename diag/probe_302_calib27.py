#!/usr/bin/env python3
# probe_302_calib27.py — Count3 reset Depth/Width and map track clicks near Gap=8.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302ab]"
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
        def box_ocr(img,x0,x1,y0,y1):
            ws=mdu.ocr_words_img(img[y0:y1,x0:x1],scale=4,psm=7)
            return [w[0] for w in ws]
        def gap(img): return box_ocr(img,1406,1476,438,470)
        def vals(img):
            return dict(depth=box_ocr(img,1360,1440,255,285), width=box_ocr(img,1360,1440,283,313),
                        gap=gap(img), spacing=box_ocr(img,1280,1400,470,500))
        def click(x,y,hold=110):
            winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
            winutil.real_click_screen(x,y,hold_ms=hold); time.sleep(0.8)
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        img=shot("probe302ab_count3.png"); print(f"{LOG} count3={vals(img)}")
        click(1570,267); img=shot("probe302ab_reset_depth.png"); print(f"{LOG} reset_depth={vals(img)}")
        click(1570,295); img=shot("probe302ab_reset_width.png"); print(f"{LOG} reset_width={vals(img)}")
        click(1492,452); img=shot("probe302ab_reset_gap.png"); print(f"{LOG} reset_gap={vals(img)}")
        for x in (1331,1332,1333,1334,1335):
            click(1492,452); time.sleep(0.2)
            click(x,452,110)
            img=shot(f"probe302ab_click{x}.png")
            print(f"{LOG} click{x}={vals(img)}")
        print(f"{LOG} info={m7.object_info_text(s)[:120]!r}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
