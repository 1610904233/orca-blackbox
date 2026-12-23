#!/usr/bin/env python3
# probe_302_calib32.py — force foreground, click Gap, immediately type (no screenshot in between).
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302ag]"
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
        def gap_str(img):
            ws=mdu.ocr_words_img(img[438:470,1406:1476],scale=4,psm=7)
            return [w[0] for w in ws]
        def click(x,y,hold=120):
            winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
            winutil.real_click_screen(x,y,hold_ms=hold); time.sleep(0.8)
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        canvas=winutil.deepest_child_at(s.hwnd,1440,453)
        sc=winutil.user32.MapVirtualKeyW(0x38,0)
        def prep():
            click(1492,452,100)
            print(f"{LOG} fgok={winutil.force_set_foreground(s.hwnd)}")
            time.sleep(0.3)
        def single(hold=150):
            winutil.user32.SetCursorPos(1430,453); time.sleep(0.2)
            winutil.real_click_screen(1430,453,hold_ms=hold)
        def dbl(hold=70):
            winutil.user32.SetCursorPos(1430,453); time.sleep(0.2)
            winutil.real_click_screen(1430,453,hold_ms=hold); time.sleep(0.08)
            winutil.real_click_screen(1430,453,hold_ms=hold)
        def run(tag,clickfn,typefn):
            prep()
            clickfn()
            typefn()
            time.sleep(0.5)
            img=shot(f"probe302ag_{tag}.png")
            print(f"{LOG} {tag} px={img[448,1415].tolist()} gap={gap_str(img)} words_tail={[w for w in mdu.ocr_words_img(img[400:520,1200:1550],scale=2,psm=6)] if False else ''}")
        run("A_single_wmchar", single, lambda: winutil._send_msg(canvas,WM_CHAR,ord('8'),0))
        run("B_single_sendinput", single, lambda: mdu._send_chars("8"))
        run("C_single_keybd", single, lambda: (winutil.user32.keybd_event(0x38,sc,0,0),time.sleep(0.05),winutil.user32.keybd_event(0x38,sc,2,0)))
        run("D_dbl_wmchar", dbl, lambda: winutil._send_msg(canvas,WM_CHAR,ord('8'),0))
        run("E_dbl_sendinput", dbl, lambda: mdu._send_chars("8"))
        run("F_dbl_keybd", dbl, lambda: (winutil.user32.keybd_event(0x38,sc,0,0),time.sleep(0.05),winutil.user32.keybd_event(0x38,sc,2,0)))
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
