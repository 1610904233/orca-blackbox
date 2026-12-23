#!/usr/bin/env python3
# probe_302_calib39.py — find how to view Cube_A cut face: keys or modest right-drag.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302an]"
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
        def diff(a,b): return float(np.abs(a.astype(int)-b.astype(int)).mean())
        c286.click_scope(s,'Objects'); time.sleep(1.2)
        img=shot("p302an_0.png")
        # detect rows
        ys=[]
        for y in range(560,690):
            cnt=sum(1 for x in range(298,318) if (lambda p:p[1]>100 and p[0]<160 and p[2]<200 and (p[1]>p[0]+30 or p[1]>p[2]+30))(img[y,x]))
            if cnt>=6: ys.append(y)
        gs=[]
        for y in ys:
            if gs and y-gs[-1][-1]<=2: gs[-1].append(y)
            else: gs.append([y])
        rows=[int(sum(g)/len(g)) for g in gs if len(g)>=8]
        print(f"{LOG} rows={rows}")
        def toggle(y):
            winutil.user32.SetCursorPos(308,y); time.sleep(0.2)
            winutil.real_click_screen(308,y,hold_ms=100); time.sleep(1.2)
        if len(rows)<2: return 0
        ya,yb=rows[0],rows[1]
        # show A, hide B
        toggle(ya)  # A hidden currently? wait both checked initially; toggle A -> hidden
        toggle(ya)  # show A again (no-op? toggled twice)
        # actually ensure A on B off: check pixels
        img=shot("p302an_1.png")
        def green(y):
            r,g,b=img[y,308]; return g>100 and r<160
        # let's just toggle B off
        toggle(yb)
        img=shot("p302an_A_base.png")
        print(f"{LOG} A_base greenA={green(ya)} greenB={green(yb)}")
        # key '2' via keybd_event after clicking viewport blank
        winutil.force_set_foreground(s.hwnd); time.sleep(0.2)
        winutil.user32.SetCursorPos(750,500); time.sleep(0.2)
        winutil.real_click_screen(750,500,hold_ms=100); time.sleep(0.5)
        sc=winutil.user32.MapVirtualKeyW(0x32,0)
        winutil.user32.keybd_event(0x32,sc,0,0); time.sleep(0.08); winutil.user32.keybd_event(0x32,sc,2,0); time.sleep(1.2)
        img1=shot("p302an_key2.png"); print(f"{LOG} key2 diff={diff(img,img1):.2f}")
        # WM_KEYDOWN to canvas at 800,450
        canvas=winutil.deepest_child_at(s.hwnd,800,450)
        for vk in (0x32,0x31,0x33):
            winutil._send_msg(canvas,0x0100,vk,1|(winutil.user32.MapVirtualKeyW(vk,0)<<16)); time.sleep(0.05)
            winutil._send_msg(canvas,0x0101,vk,0xC0000001|(winutil.user32.MapVirtualKeyW(vk,0)<<16)); time.sleep(1.0)
            im=shot(f"p302an_wmkey_{vk:x}.png"); print(f"{LOG} wmkey {vk:x} diff={diff(img,im):.2f}")
        # right drag down 150 from center
        def rdrag(x0,y0,x1,y1,steps=16):
            winutil.force_set_foreground(s.hwnd); time.sleep(0.2)
            winutil.user32.SetCursorPos(x0,y0); time.sleep(0.2)
            winutil.user32.mouse_event(0x0008,0,0,0,0); time.sleep(0.1)
            for i in range(1,steps+1):
                winutil.user32.SetCursorPos(x0+(x1-x0)*i//steps,y0+(y1-y0)*i//steps); time.sleep(0.05)
            time.sleep(0.1); winutil.user32.mouse_event(0x0010,0,0,0,0); time.sleep(1.0)
        rdrag(800,450,800,600)
        im2=shot("p302an_rdrag_down150.png"); print(f"{LOG} rdrag_down150")
        rdrag(800,450,800,600)
        im3=shot("p302an_rdrag_down300.png")
        rdrag(800,450,950,450)
        im4=shot("p302an_rdrag_yaw.png")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
