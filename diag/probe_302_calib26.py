#!/usr/bin/env python3
# probe_302_calib26.py — Count3: wheel over slider, 1px drag, arrow keys, Count typing, SendKeys.
import sys, time, subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302aa]"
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
        def gap_ocr(img):
            out={}
            for tag,(y0,y1,x0,x1,s,p) in {
                'box':(438,470,1406,1475,4,7),
                'row':(436,472,1320,1500,3,7),
                'full':(100,760,1150,1700,2,6),
            }.items():
                c=img[y0:y1,x0:x1]
                ws=mdu.ocr_words_img(c,scale=s,psm=p)
                out[tag]=[w[0] for w in ws]
            return out
        def click(x,y,hold=120):
            winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
            winutil.real_click_screen(x,y,hold_ms=hold); time.sleep(0.8)
        def drag(x0,y0,x1,y1,steps=1):
            winutil.user32.SetCursorPos(x0,y0); time.sleep(0.25)
            winutil.user32.mouse_event(0x0002,0,0,0,0); time.sleep(0.08)
            for i in range(1,steps+1):
                winutil.user32.SetCursorPos(x0+(x1-x0)*i//steps, y0+(y1-y0)*i//steps); time.sleep(0.08)
            time.sleep(0.08); winutil.user32.mouse_event(0x0004,0,0,0,0); time.sleep(0.8)
        def reset_gap():
            click(1492,452,100)
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        img=shot("probe302aa_init.png")
        print(f"{LOG} init ocr={gap_ocr(img)}")
        # 1) wheel over slider knob/track
        winutil.user32.SetCursorPos(1333,452); time.sleep(0.2)
        winutil.real_wheel_screen(1333,452,-1); time.sleep(0.5)
        img=shot("probe302aa_wheel_knob.png"); print(f"{LOG} wheel_knob_dn ocr={gap_ocr(img)}")
        winutil.real_wheel_screen(1333,452,1); time.sleep(0.5)
        img=shot("probe302aa_wheel_knob_up.png"); print(f"{LOG} wheel_knob_up ocr={gap_ocr(img)}")
        # 2) drag knob 1px left
        reset_gap()
        drag(1333,458,1332,458,steps=1)
        img=shot("probe302aa_drag1L.png"); print(f"{LOG} drag1L ocr={gap_ocr(img)}")
        reset_gap()
        drag(1333,458,1334,458,steps=1)
        img=shot("probe302aa_drag1R.png"); print(f"{LOG} drag1R ocr={gap_ocr(img)}")
        # 3) arrow keys after clicking knob
        reset_gap(); click(1333,455,80)
        canvas=winutil.deepest_child_at(s.hwnd,1440,453)
        for _ in range(4):
            winutil._send_msg(canvas,WM_KEYDOWN,0x25,0); time.sleep(0.05)
            winutil._send_msg(canvas,WM_KEYUP,0x25,0); time.sleep(0.08)
        time.sleep(0.4)
        img=shot("probe302aa_arrows.png"); print(f"{LOG} arrows ocr={gap_ocr(img)}")
        # 4) Count field double click + WM_CHAR 4
        reset_gap()
        winutil.user32.SetCursorPos(1365,423); time.sleep(0.2)
        winutil.real_click_screen(1365,423,hold_ms=70); time.sleep(0.08)
        winutil.real_click_screen(1365,423,hold_ms=70); time.sleep(0.7)
        for _ in range(4):
            winutil._send_msg(canvas,WM_CHAR,0x08,0); time.sleep(0.05)
        winutil._send_msg(canvas,WM_CHAR,ord('2'),0); time.sleep(0.4)
        img=shot("probe302aa_count_type.png"); print(f"{LOG} count_type ocr={gap_ocr(img)}")
        # 5) PowerShell SendKeys '8' after dblclick gap
        reset_gap()
        winutil.user32.SetCursorPos(1440,453); time.sleep(0.2)
        winutil.real_click_screen(1440,453,hold_ms=70); time.sleep(0.08)
        winutil.real_click_screen(1440,453,hold_ms=70); time.sleep(0.7)
        try:
            r=subprocess.run(["powershell","-NoProfile","-Command",
                "Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.SendKeys]::SendWait('8')"],
                capture_output=True,text=True,timeout=15)
            print(f"{LOG} sendkeys rc={r.returncode} err={r.stderr[:120]!r}")
        except Exception as e:
            print(f"{LOG} sendkeys exc={e}")
        time.sleep(0.6)
        img=shot("probe302aa_sendkeys.png"); print(f"{LOG} sendkeys ocr={gap_ocr(img)}")
        print(f"{LOG} info={m7.object_info_text(s)[:120]!r}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
