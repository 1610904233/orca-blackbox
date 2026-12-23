#!/usr/bin/env python3
# probe_302_calib37.py — test camera right-drag orbit and keyboard view keys on cut 3mf.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302al]"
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
        m7.ensure_maximized(s)
        time.sleep(2.0)
        print(f"{LOG} model={args.model} info={m7.object_info_text(s)[:120]!r}")
        def shot(name):
            sw,sh,buf=winutil.screen_grab()
            img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
            cv2.imwrite(str(out_dir/name),img); return img
        def diff(a,b):
            return float(np.abs(a.astype(int)-b.astype(int)).mean())
        base=shot("probe302al_base.png")
        def rdrag(x0,y0,x1,y1,steps=12):
            winutil.force_set_foreground(s.hwnd); time.sleep(0.2)
            winutil.user32.SetCursorPos(x0,y0); time.sleep(0.2)
            winutil.user32.mouse_event(0x0008,0,0,0,0); time.sleep(0.1)
            for i in range(1,steps+1):
                winutil.user32.SetCursorPos(x0+(x1-x0)*i//steps,y0+(y1-y0)*i//steps); time.sleep(0.06)
            time.sleep(0.1); winutil.user32.mouse_event(0x0010,0,0,0,0); time.sleep(1.0)
        rdrag(800,500,950,500)
        img1=shot("probe302al_rdrag_h.png"); print(f"{LOG} rdrag_h diff={diff(base,img1):.2f}")
        rdrag(800,450,800,650)
        img2=shot("probe302al_rdrag_v.png"); print(f"{LOG} rdrag_v diff={diff(img1,img2):.2f}")
        # try key '2' via keybd_event after clicking viewport blank
        winutil.user32.SetCursorPos(750,500); time.sleep(0.2)
        winutil.real_click_screen(750,500,hold_ms=100); time.sleep(0.5)
        sc=winutil.user32.MapVirtualKeyW(0x32,0)
        winutil.user32.keybd_event(0x32,sc,0,0); time.sleep(0.08); winutil.user32.keybd_event(0x32,sc,2,0); time.sleep(1.2)
        img3=shot("probe302al_key2.png"); print(f"{LOG} key2 diff={diff(img2,img3):.2f}")
        # try key '3' via canvas WM_CHAR/WM_KEYDOWN
        canvas=winutil.deepest_child_at(s.hwnd,800,400)
        winutil._send_msg(canvas,0x0100,0x33,0); time.sleep(0.05)
        winutil._send_msg(canvas,0x0102,ord('3'),0); time.sleep(1.0)
        img4=shot("probe302al_key3.png"); print(f"{LOG} key3 diff={diff(img3,img4):.2f}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
