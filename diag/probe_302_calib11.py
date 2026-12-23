#!/usr/bin/env python3
# probe_302_calib11.py — set Dovetail Count=3 Gap=8, preview, Perform cut, save.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302k]"
def set_field(x,y,text):
    from harness import winutil, mix_dialog_util as mdu
    winutil.force_set_foreground(winutil.user32.GetForegroundWindow())
    winutil.user32.SetCursorPos(x,y); time.sleep(0.25)
    winutil.real_click_screen(x,y,hold_ms=140); time.sleep(0.5)
    mdu._send_keys([(0x11,False),(0x41,False),(0x41,True),(0x11,True)]); time.sleep(0.15)
    mdu._send_keys([(0x2E,False),(0x2E,True)]); time.sleep(0.15)
    mdu._send_chars(text); time.sleep(0.2)
    mdu._send_keys([(0x0D,False),(0x0D,True)]); time.sleep(0.8)
def main():
    import argparse
    import m7_common as m7
    import m8x_241_auto_orient as c241
    import m8x_273_travel_speed_combo as c273
    import m8x_296_gcode_output_combo as c296
    from harness import winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    out_dir=Path(args.datadir).parent
    p3mf=out_dir/"probe302k.3mf"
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
        import cv2, numpy as np
        def shot(name):
            sw,sh,buf=winutil.screen_grab()
            img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
            cv2.imwrite(str(out_dir/name),img); return img
        def panel_words(img):
            crop=img[100:760,1150:1700]
            ws=mdu.ocr_words_img(crop,scale=2,psm=6)
            return [(w[0],w[1]+1150,w[2]+100,w[3],w[4]) for w in ws]
        print(f"{LOG} set count")
        set_field(1365,422,"3")
        img=shot("probe302k_count.png")
        print(f"{LOG} after count words={[w for w in panel_words(img) if any(q in w[0].lower() for q in ('count','gap','spacing','1','3','10.00','mm'))]}")
        print(f"{LOG} set gap")
        set_field(1445,452,"8")
        img=shot("probe302k_gap.png")
        print(f"{LOG} after gap words={[w for w in panel_words(img) if any(q in w[0].lower() for q in ('count','gap','spacing','3','8.00','mm'))]}")
        shot("probe302k_preview.png")
        # perform cut
        winutil.user32.SetCursorPos(1290,648); time.sleep(0.25)
        winutil.real_click_screen(1290,648,hold_ms=160); time.sleep(4.0)
        img=shot("probe302k_after.png")
        print(f"{LOG} after cut words={[w[0] for w in m7.words(s)][:120]}")
        print(f"{LOG} info={m7.object_info_text(s)[:200]!r}")
        from harness import mixing_util
        print(f"{LOG} toplevels={[(c,t) for c,t,r,h in mixing_util.toplevel(s.pid) if h!=s.hwnd]}")
        print(f"{LOG} save3mf={c241.save_project(s,p3mf)} exists={p3mf.exists()} size={p3mf.stat().st_size if p3mf.exists() else 0}")
        print(f"{LOG} alive={s.alive()}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
