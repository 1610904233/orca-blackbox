#!/usr/bin/env python3
# probe_302_calib18.py — set Gap=8 via single click + WM_CHAR to deepest canvas child (m7 recipe).
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302r]"
def main():
    import argparse
    import cv2, numpy as np
    import m7_common as m7
    import m8x_273_travel_speed_combo as c273
    import m8x_296_gcode_output_combo as c296
    from harness import winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session
    WM_CHAR=0x0102; WM_KEYDOWN=0x0100; VK_RETURN=0x0D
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
            cv2.imwrite(str(out_dir/name),img); return img
        def pwords(img):
            crop=img[100:760,1150:1700]
            ws=mdu.ocr_words_img(crop,scale=2,psm=6)
            return [(w[0],w[1]+1150,w[2]+100) for w in ws]
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        # deepest canvas child (same recipe as m7.type_into_field)
        probe=winutil.client_to_screen(s.hwnd,600,400)
        hwnd=winutil.deepest_child_at(s.hwnd,*probe) or s.hwnd
        print(f"{LOG} probe={probe} canvas_hwnd={hwnd}")
        # single click Gap field center, then clear+type via WM_CHAR to canvas
        winutil.user32.SetCursorPos(1440,453); time.sleep(0.25)
        winutil.real_click_screen(1440,453); time.sleep(0.8)
        for _ in range(8):
            winutil._send_msg(hwnd,WM_CHAR,0x08,0); time.sleep(0.05)
        for ch in "8":
            winutil._send_msg(hwnd,WM_CHAR,ord(ch),0); time.sleep(0.15)
        shot("probe302r_typed.png")
        winutil._send_msg(hwnd,WM_CHAR,0x0D,0); time.sleep(0.15)
        winutil._send_msg(hwnd,WM_KEYDOWN,VK_RETURN,0); time.sleep(0.15)
        time.sleep(1.2)
        img=shot("probe302r_commit.png")
        ws=pwords(img)
        print(f"{LOG} words={[w for w in ws if any(q in w[0].lower() for q in ('count','gap','spacing','8','10.00','warning','invalid','perform'))]}")
        print(f"{LOG} tail={[w[0] for w in ws[-35:]]}")
        print(f"{LOG} info={m7.object_info_text(s)[:140]!r}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
