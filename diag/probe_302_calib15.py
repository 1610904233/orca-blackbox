#!/usr/bin/env python3
# probe_302_calib15.py — Count3 via + x2; Gap8 via real keyboard after focus.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302o]"
def main():
    import argparse
    import m7_common as m7
    import m8x_241_auto_orient as c241
    import m8x_273_travel_speed_combo as c273
    import m8x_296_gcode_output_combo as c296
    from harness import winutil, mix_dialog_util as mdu, mixing_util
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    out_dir=Path(args.datadir).parent; p3=out_dir/"probe302o.3mf"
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
        def pwords(img):
            crop=img[100:760,1150:1700]
            ws=mdu.ocr_words_img(crop,scale=2,psm=6)
            return [(w[0],w[1]+1150,w[2]+100) for w in ws]
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        # focus gap value field and use real key input
        winutil.force_set_foreground(s.hwnd); time.sleep(0.3)
        winutil.user32.SetCursorPos(1438,445); time.sleep(0.25)
        winutil.real_click_screen(1438,445,hold_ms=140); time.sleep(1.0)
        shot("probe302o_focus.png")
        mdu._send_keys([(0x11,False),(0x41,False),(0x41,True),(0x11,True)]); time.sleep(0.2)
        mdu._send_keys([(0x2E,False),(0x2E,True)]); time.sleep(0.2)
        mdu._send_chars("8"); time.sleep(0.4)
        img=shot("probe302o_typed.png")
        print(f"{LOG} typed words={[w for w in pwords(img) if any(q in w[0].lower() for q in ('gap','spacing','8','mm','warning','invalid'))]}")
        mdu._send_keys([(0x0D,False),(0x0D,True)]); time.sleep(1.2)
        img=shot("probe302o_commit.png")
        ws=pwords(img)
        print(f"{LOG} commit words={[w for w in ws if any(q in w[0].lower() for q in ('count','gap','spacing','8.00','10.00','warning','invalid','perform','cm'))]}")
        print(f"{LOG} all_low={[w[0] for w in ws[-30:]]}")
        print(f"{LOG} info={m7.object_info_text(s)[:160]!r}")
        print(f"{LOG} alive={s.alive()}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
