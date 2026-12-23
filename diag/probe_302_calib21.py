#!/usr/bin/env python3
# probe_302_calib21.py — test input channels on focused Gap field.
import sys, time, ctypes
import ctypes.wintypes as wt
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302u]"
def main():
    import argparse
    import cv2, numpy as np
    import m7_common as m7
    import m8x_273_travel_speed_combo as c273
    import m8x_296_gcode_output_combo as c296
    from harness import winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session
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
        def cls(h):
            cb=ctypes.create_unicode_buffer(128); winutil.user32.GetClassNameW(h,cb,128); return cb.value
        def rc(h):
            r=wt.RECT(); winutil.user32.GetWindowRect(h,ctypes.byref(r)); return (r.left,r.top,r.right,r.bottom)
        def pinfo(h):
            return (h,cls(h),rc(h)) if h else None
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        print(f"{LOG} fg_before={pinfo(winutil.user32.GetForegroundWindow())}")
        def dbl(force=False):
            if force:
                print(f"{LOG} force={winutil.force_set_foreground(s.hwnd)}"); time.sleep(0.3)
            winutil.user32.SetCursorPos(1440,453); time.sleep(0.2)
            winutil.real_click_screen(1440,453,hold_ms=70); time.sleep(0.08)
            winutil.real_click_screen(1440,453,hold_ms=70); time.sleep(0.7)
        def snap(tag):
            img=shot(f"probe302w_{tag}.png")
            px=img[448,1415].tolist()
            crop=img[438:472,1405:1480]
            ws=mdu.ocr_words_img(crop,scale=4,psm=6)
            print(f"{LOG} {tag} px={px} gap={[w[0] for w in ws]} fg={pinfo(winutil.user32.GetForegroundWindow())}")
        # A: SendInput unicode immediately after dbl
        dbl(); mdu._send_chars("8"); time.sleep(0.5); snap("A_sendinput")
        # B: keybd_event with scan code
        dbl(); sc=winutil.user32.MapVirtualKeyW(0x38,0); print(f"{LOG} B scan={sc}")
        winutil.user32.keybd_event(0x38,sc,0,0); time.sleep(0.05)
        winutil.user32.keybd_event(0x38,sc,2,0); time.sleep(0.5); snap("B_keybd_scan")
        # C: keybd_event scan=0 (recipe5)
        dbl(); winutil.user32.keybd_event(0x38,0,0,0); time.sleep(0.05)
        winutil.user32.keybd_event(0x38,0,2,0); time.sleep(0.5); snap("C_keybd_scan0")
        # D: WM_KEYDOWN+WM_CHAR+WM_KEYUP to canvas
        dbl(); canvas=winutil.deepest_child_at(s.hwnd,1440,453)
        print(f"{LOG} D canvas={pinfo(canvas)}")
        winutil._send_msg(canvas,WM_KEYDOWN,0x38,0); time.sleep(0.05)
        winutil._send_msg(canvas,WM_CHAR,ord('8'),0); time.sleep(0.05)
        winutil._send_msg(canvas,WM_KEYUP,0x38,0); time.sleep(0.5); snap("D_keydown_char")
        # E: dbl + Ctrl+A + paste via SendInput
        dbl(); winutil.set_clipboard_text("8")
        mdu._send_keys([(0x11,False),(0x41,False),(0x41,True),(0x11,True)]); time.sleep(0.15)
        mdu._send_keys([(0x11,False),(0x56,False),(0x56,True),(0x11,True)]); time.sleep(0.5); snap("E_ctrla_paste")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
