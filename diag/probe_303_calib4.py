#!/usr/bin/env python3
# probe_303_calib4.py — cuboid + Dovetail Count3 Gap5, detect X/Y/Z grabbers, drag offsets, observe validity.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p303d]"
def main():
    import argparse
    import cv2, numpy as np
    import m7_common as m7
    import m8x_296_gcode_output_combo as c296
    from harness import winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session
    WM_CHAR=0x0102
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args()
    args.model=HERE/"tests"/"models"/"cuboid_60x20x20.stl"
    out_dir=Path(args.datadir).parent
    s=boot_session(args,model=args.model)
    try:
        m7.ensure_maximized(s); time.sleep(1.0)
        def shot(name):
            sw,sh,buf=winutil.screen_grab()
            img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
            cv2.imwrite(str(out_dir/name),img); return img
        def pwords(img):
            ws=mdu.ocr_words_img(img[100:760,1150:1700],scale=2,psm=6)
            return [(w[0],w[1]+1150,w[2]+100) for w in ws]
        dlg=c296.open_prefs(s)
        if dlg: c296.toggle_devmode(s,dlg)
        time.sleep(1.0)
        pt=m7.select_object_strict(s); print(f"{LOG} select={pt}")
        winutil.user32.SetCursorPos(1218,84); time.sleep(0.2)
        winutil.real_click_screen(1218,84,hold_ms=120); time.sleep(2.0)
        winutil.user32.SetCursorPos(1383,136); time.sleep(0.2)
        winutil.real_click_screen(1383,136,hold_ms=150); time.sleep(0.8)
        winutil.user32.SetCursorPos(1390,192); time.sleep(0.2)
        winutil.real_click_screen(1390,192,hold_ms=150); time.sleep(1.5)
        # Count -> 3 via plus x2
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        # Gap -> 5 via double-click + WM_CHAR immediate
        canvas=winutil.deepest_child_at(s.hwnd,1430,453)
        winutil.force_set_foreground(s.hwnd); time.sleep(0.25)
        winutil.user32.SetCursorPos(1430,453); time.sleep(0.2)
        winutil.real_click_screen(1430,453,hold_ms=70); time.sleep(0.08)
        winutil.real_click_screen(1430,453,hold_ms=70)
        winutil._send_msg(canvas,WM_CHAR,ord('5'),0); time.sleep(0.5)
        img=shot("probe303d_panel.png")
        ws=pwords(img)
        print(f"{LOG} panel words={[w[0] for w in ws if any(q in w[0].lower() for q in ('depth','width','count','gap','spacing','warning','invalid','perform','dovetail','z:','x:','y:'))]}")
        print(f"{LOG} all={[w[0] for w in ws][:60]}")
        def grabber(axis):
            low = {'x':(80,0,0),'y':(0,80,0),'z':(0,0,80)}[axis]
            high= {'x':(255,110,110),'y':(110,255,110),'z':(110,110,255)}[axis]
            img2=shot("probe303d_tmp.png")
            mask=cv2.inRange(img2,low,high)
            cnts,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
            if not cnts: return None
            c=max(cnts,key=cv2.contourArea); M=cv2.moments(c)
            if M['m00']<10: return None
            return (int(M['m10']/M['m00']), int(M['m01']/M['m00']))
        def drag(pt,dx,dy,steps=16):
            x0,y0=pt; x1,y1=x0+dx,y0+dy
            winutil.force_set_foreground(s.hwnd); time.sleep(0.2)
            winutil.user32.SetCursorPos(x0,y0); time.sleep(0.2)
            winutil.user32.mouse_event(0x0002,0,0,0,0); time.sleep(0.1)
            for i in range(1,steps+1):
                winutil.user32.SetCursorPos(x0+(x1-x0)*i//steps,y0+(y1-y0)*i//steps); time.sleep(0.05)
            time.sleep(0.1); winutil.user32.mouse_event(0x0004,0,0,0,0); time.sleep(1.0)
        def valid(img):
            ws=pwords(img); toks=[w[0].lower() for w in ws]
            warn=any('warning' in t or 'invalid' in t for t in toks)
            perf=any('perform' in t for t in toks)
            return (not warn), perf, warn
        for ax in ('x','y','z'):
            g=grabber(ax)
            print(f"{LOG} {ax} grabber={g}")
        # X drag +10
        gx=grabber('x')
        if gx:
            drag(gx,10,0)
            img=shot("probe303d_x_offset.png")
            v,w,wn=valid(img)
            print(f"{LOG} after X+10 valid={v} perf={w} warn={wn} grabber_before={gx}")
            drag(gx,10,0)  # not necessarily back; try again
        gy=grabber('y')
        if gy:
            drag(gy,0,8)
            img=shot("probe303d_y_offset.png")
            v,w,wn=valid(img)
            print(f"{LOG} after Y+8 valid={v} perf={w} warn={wn} grabber_before={gy}")
        gz=grabber('z')
        if gz:
            drag(gz,0,-8)
            img=shot("probe303d_z_offset.png")
            v,w,wn=valid(img)
            print(f"{LOG} after Z-8 valid={v} perf={w} warn={wn} grabber_before={gz}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
