#!/usr/bin/env python3
# probe_302_calib13.py — set Count via + button twice; set Gap via double-click field.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302m]"
def main():
    import argparse
    import m7_common as m7
    import m8x_273_travel_speed_combo as c273
    import m8x_296_gcode_output_combo as c296
    from harness import winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session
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
        import cv2, numpy as np
        def shot(name):
            sw,sh,buf=winutil.screen_grab()
            img=cv2.cvtColor(np.frombuffer(buf,np.uint8).reshape(sh,sw,4),cv2.COLOR_BGRA2BGR)
            cv2.imwrite(str(out_dir/name),img); return img
        def pwords(img):
            crop=img[100:760,1150:1700]
            ws=mdu.ocr_words_img(crop,scale=2,psm=6)
            return [(w[0],w[1]+1150,w[2]+100) for w in ws]
        print(f"{LOG} before={[w for w in pwords(shot('probe302m_before.png')) if any(q in w[0].lower() for q in ('count','gap','spacing','1','10.00','68.60'))]}")
        # click + twice at ~1454,423
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        img=shot("probe302m_count.png")
        print(f"{LOG} after plus2={[w for w in pwords(img) if any(q in w[0].lower() for q in ('count','gap','spacing','1','3','10.00','mm'))]}")
        # double click gap field
        for i in range(2):
            winutil.user32.SetCursorPos(1445,454); time.sleep(0.12)
            winutil.real_click_screen(1445,454,hold_ms=80); time.sleep(0.1)
        time.sleep(0.6)
        mdu._send_keys([(0x11,False),(0x41,False),(0x41,True),(0x11,True)]); time.sleep(0.15)
        mdu._send_keys([(0x2E,False),(0x2E,True)]); time.sleep(0.15)
        mdu._send_chars("8"); time.sleep(0.2)
        mdu._send_keys([(0x0D,False),(0x0D,True)]); time.sleep(1.0)
        img=shot("probe302m_gap.png")
        print(f"{LOG} after gap={[w for w in pwords(img) if any(q in w[0].lower() for q in ('count','gap','spacing','3','8.00','mm'))]}")
        print(f"{LOG} info_alive={m7.object_info_text(s)[:120]!r}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
