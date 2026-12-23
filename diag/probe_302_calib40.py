#!/usr/bin/env python3
# probe_302_calib40.py — Arrange parts apart + Ctrl+2 bottom view test on cut 3mf.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302ao]"
def main():
    import argparse, cv2, numpy as np
    import m7_common as m7
    from harness import winutil
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args()
    mdl=Path(r"C:\coil\orca-blackbox\artifacts\m8x_302_cut_dovetail.3mf")
    args.model=mdl if mdl.exists() else None
    out_dir=Path(args.datadir).parent
    s=boot_session(args,model=args.model)
    try:
        m7.ensure_maximized(s); time.sleep(1.5)
        def shot(name):
            sw,sh,buf=winutil.screen_grab()
            img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
            cv2.imwrite(str(out_dir/name),img); return img
        def click_vp():
            winutil.force_set_foreground(s.hwnd); time.sleep(0.2)
            winutil.user32.SetCursorPos(700,700); time.sleep(0.2)
            winutil.real_click_screen(700,700,hold_ms=100); time.sleep(0.5)
        def key(vk):
            winutil.user32.keybd_event(vk,0,0,0); time.sleep(0.06)
            winutil.user32.keybd_event(vk,0,2,0); time.sleep(0.2)
        click_vp()
        img0=shot("p302ao_base.png")
        key(0x41); print(f"{LOG} pressed A")
        time.sleep(4.0)
        img1=shot("p302ao_arranged.png")
        print(f"{LOG} arranged diff={float(np.abs(img1.astype(int)-img0.astype(int)).mean()):.2f}")
        # Ctrl+2 bottom
        winutil.force_set_foreground(s.hwnd); time.sleep(0.2)
        winutil.user32.SetCursorPos(700,700); time.sleep(0.2)
        winutil.real_click_screen(700,700,hold_ms=100); time.sleep(0.3)
        winutil.user32.keybd_event(0x11,0,0,0); time.sleep(0.06)
        winutil.user32.keybd_event(0x32,0,0,0); time.sleep(0.06)
        winutil.user32.keybd_event(0x32,0,2,0); time.sleep(0.06)
        winutil.user32.keybd_event(0x11,0,2,0); time.sleep(1.5)
        img2=shot("p302ao_ctrl2_bottom.png")
        print(f"{LOG} ctrl2 diff={float(np.abs(img2.astype(int)-img1.astype(int)).mean()):.2f}")
        # Ctrl+1 top
        winutil.user32.keybd_event(0x11,0,0,0); time.sleep(0.06)
        winutil.user32.keybd_event(0x31,0,0,0); time.sleep(0.06)
        winutil.user32.keybd_event(0x31,0,2,0); time.sleep(0.06)
        winutil.user32.keybd_event(0x11,0,2,0); time.sleep(1.5)
        img3=shot("p302ao_ctrl1_top.png")
        print(f"{LOG} ctrl1 diff={float(np.abs(img3.astype(int)-img2.astype(int)).mean()):.2f}")
        # Ctrl+3 front
        winutil.user32.keybd_event(0x11,0,0,0); time.sleep(0.06)
        winutil.user32.keybd_event(0x33,0,0,0); time.sleep(0.06)
        winutil.user32.keybd_event(0x33,0,2,0); time.sleep(0.06)
        winutil.user32.keybd_event(0x11,0,2,0); time.sleep(1.5)
        img4=shot("p302ao_ctrl3_front.png")
        print(f"{LOG} ctrl3 diff={float(np.abs(img4.astype(int)-img3.astype(int)).mean()):.2f}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
