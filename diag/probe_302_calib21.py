#!/usr/bin/env python3
# probe_302_calib21.py — identify active window after Gap dblclick; test SendInput unicode/keybd_event with scan/WM_CHAR on active.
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
        def txt(h):
            cb=ctypes.create_unicode_buffer(256); winutil.user32.GetWindowTextW(h,cb,256); return cb.value
        def rc(h):
            r=wt.RECT(); winutil.user32.GetWindowRect(h,ctypes.byref(r)); return (r.left,r.top,r.right,r.bottom)
        def info(h):
            if not h: return None
            return (h,cls(h),txt(h),rc(h),winutil.user32.GetWindowThreadProcessId(h,None))
        def toplevels():
            out=[]
            cb=ctypes.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)(lambda h,_: (out.append(h),True)[1])
            winutil.user32.EnumWindows(cb,0)
            return [info(h) for h in out if winutil.user32.IsWindowVisible(h) and winutil.user32.GetWindowThreadProcessId(h,None)==s.pid]
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        print(f"{LOG} fg_before={info(winutil.user32.GetForegroundWindow())}")
        print(f"{LOG} tops={toplevels()}")
        def dbl(force=False):
            if force:
                print(f"{LOG} force={winutil.force_set_foreground(s.hwnd)}"); time.sleep(0.3)
            winutil.user32.SetCursorPos(1440,453); time.sleep(0.2)
            winutil.real_click_screen(1440,453,hold_ms=70); time.sleep(0.08)
            winutil.real_click_screen(1440,453,hold_ms=70); time.sleep(0.7)
        def state(tag):
            fg=winutil.user32.GetForegroundWindow()
            print(f"{LOG} {tag} fg={info(fg)} px={cv2.imread(str(out_dir/f'probe302u_{tag}.png'))[448,1415].tolist()}")
        # A: dbl (no force) + SendInput unicode '8'
        dbl(); print(f"{LOG} after_dbl_fg={info(winutil.user32.GetForegroundWindow())}")
        mdu._send_chars("8"); time.sleep(0.5); shot("A_sendinput.png"); state("A_sendinput")
        # B: dbl (force) + SendInput unicode '8'
        dbl(force=True); print(f"{LOG} after_dbl_fg_B={info(winutil.user32.GetForegroundWindow())}")
        mdu._send_chars("8"); time.sleep(0.5); shot("B_force_sendinput.png"); state("B_force_sendinput")
        # C: dbl + keybd_event with proper scan code
        dbl(); sc=winutil.user32.MapVirtualKeyW(0x38,0)
        print(f"{LOG} C scan={sc} fg={info(winutil.user32.GetForegroundWindow())}")
        winutil.user32.keybd_event(0x38,sc,0,0); time.sleep(0.05)
        winutil.user32.keybd_event(0x38,sc,2,0); time.sleep(0.5)
        shot("C_keybd_scan.png"); state("C_keybd_scan")
        # D: dbl + WM_KEYDOWN/WM_CHAR to active fg hwnd
        dbl(); fg=winutil.user32.GetForegroundWindow(); canvas=winutil.deepest_child_at(s.hwnd,1440,453)
        print(f"{LOG} D fg={info(fg)} canvas={info(canvas)}")
        winutil._send_msg(canvas,WM_KEYDOWN,0x38,0); time.sleep(0.05)
        winutil._send_msg(canvas,WM_CHAR,ord('8'),0); time.sleep(0.05)
        winutil._send_msg(canvas,WM_KEYUP,0x38,0); time.sleep(0.5)
        shot("D_keydown_char.png"); state("D_keydown_char")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
