#!/usr/bin/env python3
# probe_302_calib29.py — Ctrl-msg activate edit; inspect focus; try input channels to focused window/canvas/parent.
import sys, time, ctypes
import ctypes.wintypes as wt
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302ad]"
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
    WM_IME_CHAR=0x0286; WM_UNICHAR=0x0109; WM_KEYDOWN_MSG=0x0100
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
        def focus_info():
            fg=winutil.user32.GetForegroundWindow()
            tid=winutil.user32.GetWindowThreadProcessId(fg,None)
            class GTI(ctypes.Structure):
                _fields_=[('cbSize',wt.DWORD),('flags',wt.DWORD),('hwndActive',wt.HWND),('hwndFocus',wt.HWND),('hwndCapture',wt.HWND),('hwndMenuOwner',wt.HWND),('hwndMoveSize',wt.HWND),('hwndCaret',wt.HWND),('rcCaret',wt.RECT)]
            g=GTI(); g.cbSize=ctypes.sizeof(GTI)
            ok=winutil.user32.GetGUIThreadInfo(tid,ctypes.byref(g))
            info={}
            for k in ('fg','active','focus','caret'):
                h={'fg':fg,'active':g.hwndActive,'focus':g.hwndFocus,'caret':g.hwndCaret}[k]
                info[k]=(h,cls(h)) if h else (h,None)
            return ok,info
        def click(x,y,hold=110):
            winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
            winutil.real_click_screen(x,y,hold_ms=hold); time.sleep(0.8)
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        canvas=winutil.deepest_child_at(s.hwnd,1440,453)
        parent=winutil.user32.GetParent(canvas)
        ox,oy=winutil.client_to_screen(canvas,0,0)
        def lp(x,y): return ((int(y)-oy)<<16)|((int(x)-ox)&0xFFFF)
        print(f"{LOG} canvas={canvas:#x} {cls(canvas)} parent={parent:#x} {cls(parent)} hwnd={s.hwnd:#x} {cls(s.hwnd)}")
        def activate():
            click(1492,452,100)  # reset gap
            time.sleep(0.2)
            winutil._send_msg(canvas,WM_MOUSEMOVE,0x8,lp(1440,453)); time.sleep(0.08)
            winutil._send_msg(canvas,WM_LBUTTONDOWN,0x9,lp(1440,453)); time.sleep(0.1)
            winutil._send_msg(canvas,WM_LBUTTONUP,0x8,lp(1440,453)); time.sleep(0.7)
        def gap_str(img):
            ws=mdu.ocr_words_img(img[438:470,1406:1476],scale=4,psm=7)
            return [w[0] for w in ws]
        # activate once + focus info
        activate()
        img=shot("probe302ad_focus.png")
        print(f"{LOG} activate px={img[448,1415].tolist()} gap={gap_str(img)} focus={focus_info()}")
        sc=winutil.user32.MapVirtualKeyW(0x38,0)
        tests=[
            ('A_wmchar_canvas', lambda hf: winutil._send_msg(canvas,WM_CHAR,ord('8'),1)),
            ('B_imechar_canvas', lambda hf: winutil._send_msg(canvas,WM_IME_CHAR,ord('8'),0)),
            ('C_unichar_canvas', lambda hf: winutil._send_msg(canvas,WM_UNICHAR,ord('8'),0)),
            ('D_keydown_char', lambda hf: (winutil._send_msg(canvas,WM_KEYDOWN,0x38,1|(sc<<16)), time.sleep(0.05), winutil._send_msg(canvas,WM_CHAR,ord('8'),1|(sc<<16)), winutil._send_msg(canvas,WM_KEYUP,0x38,0xC0000001|(sc<<16)))),
            ('E_wmchar_focus', lambda hf: winutil._send_msg(hf,WM_CHAR,ord('8'),1)),
            ('F_wmchar_parent', lambda hf: winutil._send_msg(parent,WM_CHAR,ord('8'),1)),
            ('G_wmchar_frame', lambda hf: winutil._send_msg(s.hwnd,WM_CHAR,ord('8'),1)),
            ('H_post_char', lambda hf: winutil.user32.PostMessageW(canvas,WM_CHAR,ord('8'),1)),
            ('I_sendinput_unicode', lambda hf: mdu._send_chars('8')),
        ]
        for tag,fn in tests:
            activate()
            img=shot(f"probe302ad_{tag}_focus.png")
            ok,fi=focus_info()
            hf=fi['focus'][0]
            print(f"{LOG} {tag} pre px={img[448,1415].tolist()} focus={fi['focus']}")
            try:
                fn(hf)
            except Exception as e:
                print(f"{LOG} {tag} exc={e}")
            time.sleep(0.6)
            img=shot(f"probe302ad_{tag}.png")
            print(f"{LOG} {tag} post px={img[448,1415].tolist()} gap={gap_str(img)}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
