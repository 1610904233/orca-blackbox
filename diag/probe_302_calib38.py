#!/usr/bin/env python3
# probe_302_calib38.py — test Printable hide + big right-drag orbit on loaded cut 3mf.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302am]"
def main():
    import argparse, cv2, numpy as np
    import m7_common as m7
    import m8x_286_flush_destination_combo as c286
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
        def rows():
            img=shot("p302am_tmp.png")
            ys=[]
            for y in range(560,690):
                cnt=sum(1 for x in range(298,318) if (lambda p: p[1]>100 and p[0]<160 and p[2]<200 and (p[1]>p[0]+30 or p[1]>p[2]+30))(img[y,x]))
                if cnt>=6: ys.append(y)
            gs=[]
            for y in ys:
                if gs and y-gs[-1][-1]<=2: gs[-1].append(y)
                else: gs.append([y])
            return [int(sum(g)/len(g)) for g in gs if len(g)>=8],img
        def toggle(y):
            winutil.user32.SetCursorPos(308,y); time.sleep(0.2)
            winutil.real_click_screen(308,y,hold_ms=100); time.sleep(1.2)
            img=shot("p302am_tmp2.png"); r,g,b=img[y,308]
            return r,g,b
        def rdrag(x0,y0,x1,y1,steps=20):
            winutil.force_set_foreground(s.hwnd); time.sleep(0.2)
            winutil.user32.SetCursorPos(x0,y0); time.sleep(0.2)
            winutil.user32.mouse_event(0x0008,0,0,0,0); time.sleep(0.1)
            for i in range(1,steps+1):
                winutil.user32.SetCursorPos(x0+(x1-x0)*i//steps,y0+(y1-y0)*i//steps); time.sleep(0.05)
            time.sleep(0.1); winutil.user32.mouse_event(0x0010,0,0,0,0); time.sleep(1.0)
        c286.click_scope(s,'Objects'); time.sleep(1.2)
        rs,img=rows(); print(f"{LOG} rows={rs}")
        shot("p302am_objects.png")
        if len(rs)>=2:
            ya,yb=rs[0],rs[1]
            print(f"{LOG} toggle A hide color={toggle(ya)}")
            shot("p302am_hideA_base.png")
            rdrag(800,600,800,200)
            shot("p302am_hideA_drag_up.png")
            rdrag(800,600,800,200)
            shot("p302am_hideA_drag_up2.png")
            rdrag(800,600,800,200)
            shot("p302am_hideA_drag_up3.png")
            toggle(ya); toggle(yb)
            shot("p302am_hideB_base.png")
            rdrag(800,200,800,600)
            shot("p302am_hideB_drag_down.png")
            rdrag(800,200,800,600)
            shot("p302am_hideB_drag_down2.png")
            toggle(yb)
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
