#!/usr/bin/env python3
# probe_302_calib28.py — message-level Ctrl+click + WM_KEYDOWN proper lparam, arrows.
import sys, time, ctypes
import ctypes.wintypes as wt
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302ac]"
def main():
    import argparse
    import cv2, numpy as np
    import m7_common as m7
    import m8x_273_travel_speed_combo as c273
    import m8x_296_gcode_output_combo as c296
    from harness import winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session
    WM_MOUSEMOVE=0x0200; WM_LBUTTONDOWN=0x0201; WM_LBUTTONUP=0x0202
    WM_CHAR=0x0102; WM_KEYDOWN=0x0100; WM_KEYUP=0x0101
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
        def gap_ocr(img):
            ws=mdu.ocr_words_img(img[438:470,1406:1476],scale=4,psm=7)
            return [w[0] for w in ws]
        def click(x,y,hold=110):
            winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
            winutil.real_click_screen(x,y,hold_ms=hold); time.sleep(0.8)
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        canvas=winutil.deepest_child_at(s.hwnd,1440,453)
        ox,oy=winutil.client_to_screen(canvas,0,0)
        def lp(x,y): return ((int(y)-oy)<<16)|((int(x)-ox)&0xFFFF)
        print(f"{LOG} canvas={canvas:#x} origin=({ox},{oy})")
        # 1) message-level Ctrl+click on Gap value box
        winutil._send_msg(canvas,WM_MOUSEMOVE,0x8,lp(1440,453)); time.sleep(0.1)
        winutil._send_msg(canvas,WM_LBUTTONDOWN,0x9,lp(1440,453)); time.sleep(0.12)
        winutil._send_msg(canvas,WM_LBUTTONUP,0x8,lp(1440,453)); time.sleep(0.8)
        img=shot("probe302ac_ctrlmsg_focus.png")
        print(f"{LOG} ctrlmsg_focus px={img[448,1415].tolist()} gap={gap_ocr(img)}")
        # 2) proper WM_KEYDOWN/WM_CHAR/WM_KEYUP for '8'
        sc=winutil.user32.MapVirtualKeyW(0x38,0)
        winutil._send_msg(canvas,WM_KEYDOWN,0x38,1|(sc<<16)); time.sleep(0.08)
        winutil._send_msg(canvas,WM_CHAR,ord('8'),1|(sc<<16)); time.sleep(0.08)
        winutil._send_msg(canvas,WM_KEYUP,0x38,0xC0000001|(sc<<16)); time.sleep(0.6)
        img=shot("probe302ac_ctrlmsg_typed.png")
        print(f"{LOG} ctrlmsg_typed px={img[448,1415].tolist()} gap={gap_ocr(img)}")
        # 3) double-click then proper keydown/char/up
        click(1492,452)  # reset gap
        winutil.user32.SetCursorPos(1440,453); time.sleep(0.2)
        winutil.real_click_screen(1440,453,hold_ms=70); time.sleep(0.08)
        winutil.real_click_screen(1440,453,hold_ms=70); time.sleep(0.7)
        img=shot("probe302ac_dbl_focus.png")
        print(f"{LOG} dbl_focus px={img[448,1415].tolist()} gap={gap_ocr(img)}")
        winutil._send_msg(canvas,WM_KEYDOWN,0x38,1|(sc<<16)); time.sleep(0.08)
        winutil._send_msg(canvas,WM_CHAR,ord('8'),1|(sc<<16)); time.sleep(0.08)
        winutil._send_msg(canvas,WM_KEYUP,0x38,0xC0000001|(sc<<16)); time.sleep(0.6)
        img=shot("probe302ac_dbl_typed.png")
        print(f"{LOG} dbl_typed px={img[448,1415].tolist()} gap={gap_ocr(img)}")
        # 4) arrows on focused slider handle: click knob at 1334 (8.44) then VK_LEFT with proper lparam
        click(1492,452); time.sleep(0.2)
        click(1334,452,100)
        img=shot("probe302ac_handle.png"); print(f"{LOG} handle gap={gap_ocr(img)}")
        for _ in range(5):
            winutil._send_msg(canvas,WM_KEYDOWN,0x25,0x014B0001); time.sleep(0.05)
            winutil._send_msg(canvas,WM_KEYUP,0x25,0xC14B0001); time.sleep(0.06)
        time.sleep(0.5)
        img=shot("probe302ac_arrows.png"); print(f"{LOG} arrows gap={gap_ocr(img)}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
