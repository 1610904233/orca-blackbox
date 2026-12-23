#!/usr/bin/env python3
# probe_302_calib23.py — reset buttons, slider track clicks, ctrl-click type probe.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302x]"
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
        def val_ocr(img):
            c=img[430:475,1400:1485]
            ws=mdu.ocr_words_img(c,scale=3,psm=7)
            return [w[0] for w in ws]
        def click(x,y,hold=120):
            winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
            winutil.real_click_screen(x,y,hold_ms=hold); time.sleep(0.7)
        def drag(x0,y0,x1,y1,steps=10):
            winutil.user32.SetCursorPos(x0,y0); time.sleep(0.25)
            winutil.user32.mouse_event(0x0002,0,0,0,0); time.sleep(0.1)
            for i in range(1,steps+1):
                winutil.user32.SetCursorPos(x0+(x1-x0)*i//steps, y0+(y1-y0)*i//steps)
                time.sleep(0.05)
            time.sleep(0.1); winutil.user32.mouse_event(0x0004,0,0,0,0); time.sleep(0.8)
        img=shot("probe302x_init.png"); print(f"{LOG} init gap={val_ocr(img)}")
        # reset Depth, Width, Gap icons
        click(1570,267); img=shot("probe302x_reset_depth.png"); print(f"{LOG} reset_depth gap={val_ocr(img)}")
        click(1570,295); img=shot("probe302x_reset_width.png"); print(f"{LOG} reset_width gap={val_ocr(img)}")
        click(1492,452); img=shot("probe302x_reset_gap.png"); print(f"{LOG} reset_gap gap={val_ocr(img)}")
        # wheel over slider track
        winutil.user32.SetCursorPos(1360,452); time.sleep(0.2)
        winutil.real_wheel_screen(1360,452,-1); time.sleep(0.5)
        img=shot("probe302x_wheel_track_dn.png"); print(f"{LOG} wheel_track_dn gap={val_ocr(img)}")
        winutil.real_wheel_screen(1360,452,1); time.sleep(0.5)
        img=shot("probe302x_wheel_track_up.png"); print(f"{LOG} wheel_track_up gap={val_ocr(img)}")
        # click track points
        for x in (1331,1330,1329,1332):
            click(x,452,100); img=shot(f"probe302x_track_{x}.png"); print(f"{LOG} track{x} gap={val_ocr(img)}")
        # ctrl+click gap value + WM_CHAR 8
        winutil.force_set_foreground(s.hwnd); time.sleep(0.2)
        sc=winutil.user32.MapVirtualKeyW(0x11,0)
        winutil.user32.keybd_event(0x11,sc,0,0); time.sleep(0.1)
        click(1440,453,80)
        winutil.user32.keybd_event(0x11,sc,2,0); time.sleep(0.4)
        img=shot("probe302x_ctrl_focus.png"); print(f"{LOG} ctrl_focus gap={val_ocr(img)} px={img[448,1415].tolist()}")
        canvas=winutil.deepest_child_at(s.hwnd,1440,453)
        winutil._send_msg(canvas,WM_CHAR,ord('8'),0); time.sleep(0.5)
        img=shot("probe302x_ctrl_char8.png"); print(f"{LOG} ctrl_char8 gap={val_ocr(img)} px={img[448,1415].tolist()}")
        print(f"{LOG} info={m7.object_info_text(s)[:120]!r}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
