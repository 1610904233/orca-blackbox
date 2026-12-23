#!/usr/bin/env python3
# probe_302_calib31.py — real single-click (hold) activates BBLDragFloat input; then type immediately.
import sys, time, ctypes
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302af]"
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
        def gap_str(img):
            ws=mdu.ocr_words_img(img[438:470,1406:1476],scale=4,psm=7)
            return [w[0] for w in ws]
        gdi=ctypes.WinDLL("gdi32")
        gdi.GetPixel.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_int]
        def pxfast(x,y):
            dc=winutil.user32.GetDC(0)
            v=gdi.GetPixel(dc,x,y); winutil.user32.ReleaseDC(0,dc)
            r=v&0xff; g=(v>>8)&0xff; b=(v>>16)&0xff
            return (r,g,b)
        def click(x,y,hold=120):
            winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
            winutil.real_click_screen(x,y,hold_ms=hold); time.sleep(0.8)
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        canvas=winutil.deepest_child_at(s.hwnd,1440,453)
        sc=winutil.user32.MapVirtualKeyW(0x38,0)
        def real_click_gap(hold=140):
            click(1492,452,100)  # reset gap
            time.sleep(0.2)
            winutil.user32.SetCursorPos(1440,453); time.sleep(0.25)
            winutil.real_click_screen(1440,453,hold_ms=hold)
            time.sleep(0.35)
        def run(tag,fn,hold=140):
            real_click_gap(hold)
            p=pxfast(1415,448)
            print(f"{LOG} {tag} pre_pxfast={p}")
            fn()
            time.sleep(0.5)
            p2=pxfast(1415,448)
            img=shot(f"probe302af_{tag}.png")
            print(f"{LOG} {tag} post_px={p2} gap={gap_str(img)}")
        run("A_wmchar_lp0", lambda: winutil._send_msg(canvas,WM_CHAR,ord('8'),0))
        run("B_sendinput_unicode", lambda: mdu._send_chars("8"))
        run("C_keybd_scan", lambda: (winutil.user32.keybd_event(0x38,sc,0,0),time.sleep(0.05),winutil.user32.keybd_event(0x38,sc,2,0)))
        run("D_wmchar_enter", lambda: (winutil._send_msg(canvas,WM_CHAR,ord('8'),0),time.sleep(0.2),winutil._send_msg(canvas,WM_KEYDOWN,0x0D,0),winutil._send_msg(canvas,WM_CHAR,0x0D,0)))
        run("E_dblclick_wmchar", lambda: winutil._send_msg(canvas,WM_CHAR,ord('8'),0), hold=70)
        # check if A/B changed post-commit? print panel tail each? do one final capture
        img=shot("probe302af_final.png")
        print(f"{LOG} final gap={gap_str(img)}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
