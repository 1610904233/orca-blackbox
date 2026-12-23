#!/usr/bin/env python3
# probe_302_calib30.py — ensure Gap input active then test exact WM_CHAR lParam0 (m7 recipe) + others.
import sys, time, ctypes
import ctypes.wintypes as wt
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302ae]"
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
        def px(img): return img[448,1415].tolist()
        def gap_str(img):
            ws=mdu.ocr_words_img(img[438:470,1406:1476],scale=4,psm=7)
            return [w[0] for w in ws]
        def click(x,y,hold=110):
            winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
            winutil.real_click_screen(x,y,hold_ms=hold); time.sleep(0.8)
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        canvas=winutil.deepest_child_at(s.hwnd,1440,453)
        probe=winutil.client_to_screen(s.hwnd,600,400)
        canvas600=winutil.deepest_child_at(s.hwnd,*probe) or s.hwnd
        parent=winutil.user32.GetParent(canvas)
        ox,oy=winutil.client_to_screen(canvas,0,0)
        def lp(x,y): return ((int(y)-oy)<<16)|((int(x)-ox)&0xFFFF)
        sc=winutil.user32.MapVirtualKeyW(0x38,0)
        print(f"{LOG} canvas={canvas:#x} canvas600={canvas600:#x} parent={parent:#x} hwnd={s.hwnd:#x} probe={probe}")
        def activate():
            # reset gap then message ctrl+click until selected (px teal)
            for attempt in range(4):
                click(1492,452,100)
                time.sleep(0.2)
                winutil._send_msg(canvas,WM_MOUSEMOVE,0x8,lp(1440,453)); time.sleep(0.1)
                winutil._send_msg(canvas,WM_LBUTTONDOWN,0x9,lp(1440,453)); time.sleep(0.12)
                winutil._send_msg(canvas,WM_LBUTTONUP,0x8,lp(1440,453)); time.sleep(0.7)
                img=shot(f"probe302ae_try{attempt}.png")
                print(f"{LOG} activate try{attempt} px={px(img)} gap={gap_str(img)}")
                if px(img)[0] < 240:
                    return True
            # fallback real double click
            click(1492,452,100); time.sleep(0.2)
            winutil.user32.SetCursorPos(1440,453); time.sleep(0.2)
            winutil.real_click_screen(1440,453,hold_ms=70); time.sleep(0.08)
            winutil.real_click_screen(1440,453,hold_ms=70); time.sleep(0.7)
            img=shot("probe302ae_trydbl.png")
            print(f"{LOG} activate dbl px={px(img)} gap={gap_str(img)}")
            return px(img)[0] < 240
        def run(tag,fn):
            ok=activate()
            img=shot(f"probe302ae_{tag}_focus.png")
            pre=px(img)
            print(f"{LOG} {tag} active={ok} pre={pre} gap={gap_str(img)}")
            if not ok:
                print(f"{LOG} {tag} SKIP inactive")
                return
            try:
                fn()
            except Exception as e:
                print(f"{LOG} {tag} exc={e}")
            time.sleep(0.6)
            img=shot(f"probe302ae_{tag}.png")
            print(f"{LOG} {tag} post px={px(img)} gap={gap_str(img)}")
        run("A_wmchar_lp0_canvas", lambda: winutil._send_msg(canvas,WM_CHAR,ord('8'),0))
        run("A2_wmchar_lp0_canvas600", lambda: winutil._send_msg(canvas600,WM_CHAR,ord('8'),0))
        run("B_wmchar_lp1_canvas", lambda: winutil._send_msg(canvas,WM_CHAR,ord('8'),1))
        run("C_keydown_nopchar", lambda: winutil._send_msg(canvas,WM_KEYDOWN,0x38,1|(sc<<16)))
        run("D_fullkey", lambda: (winutil._send_msg(canvas,WM_KEYDOWN,0x38,1|(sc<<16)), time.sleep(0.04), winutil._send_msg(canvas,WM_CHAR,ord('8'),1|(sc<<16)), winutil._send_msg(canvas,WM_KEYUP,0x38,0xC0000001|(sc<<16))))
        run("E_sendinput_unicode", lambda: mdu._send_chars("8"))
        run("F_sendinput_vk", lambda: (winutil.user32.keybd_event(0x38,sc,0,0), time.sleep(0.05), winutil.user32.keybd_event(0x38,sc,2,0)))
        run("G_sendinput_vk0", lambda: (winutil.user32.keybd_event(0x38,0,0,0), time.sleep(0.05), winutil.user32.keybd_event(0x38,0,2,0)))
        run("H_postmessage_lp0", lambda: winutil.user32.PostMessageW(canvas,WM_CHAR,ord('8'),0))
        run("I_sendinput_scancode", lambda: (winutil.user32.keybd_event(0,sc,0,0), time.sleep(0.05), winutil.user32.keybd_event(0,sc,2,0)))
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
