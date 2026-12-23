#!/usr/bin/env python3
# probe_302_calib33.py — set Depth6.28 Width25.12 Gap8 via dblclick+immediate WM_CHAR, verify preview & cut.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302ah]"
def main():
    import argparse
    import cv2, numpy as np
    import m7_common as m7
    import m8x_241_auto_orient as c241
    import m8x_273_travel_speed_combo as c273
    import m8x_296_gcode_output_combo as c296
    from harness import winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session
    WM_CHAR=0x0102; WM_KEYDOWN=0x0100
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    out_dir=Path(args.datadir).parent; p3=out_dir/"probe302ah.3mf"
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
        def pwords(img):
            ws=mdu.ocr_words_img(img[100:760,1150:1700],scale=2,psm=6)
            return [(w[0],w[1]+1150,w[2]+100) for w in ws]
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        canvas=winutil.deepest_child_at(s.hwnd,1430,453)
        def set_field(x,y,text,tag):
            winutil.force_set_foreground(s.hwnd); time.sleep(0.25)
            winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
            winutil.real_click_screen(x,y,hold_ms=70); time.sleep(0.08)
            winutil.real_click_screen(x,y,hold_ms=70)
            for ch in text:
                winutil._send_msg(canvas,WM_CHAR,ord(ch),0); time.sleep(0.05)
            time.sleep(0.5)
            img=shot(f"probe302ah_{tag}.png")
            ws=pwords(img)
            print(f"{LOG} {tag} set={text!r} vals={[w[0] for w in ws if any(q in w[0].lower() for q in ('depth','width','count','gap','spacing','warn','invalid','perform','.','28','12','8.00','25','6.'))][:40]}")
        set_field(1402,266,"6.28","depth")
        set_field(1402,294,"25.12","width")
        set_field(1430,453,"8","gap")
        img=shot("probe302ah_preview.png")
        ws=pwords(img)
        print(f"{LOG} preview words={[w[0] for w in ws if any(q in w[0].lower() for q in ('depth','width','gap','spacing','count','perform','warning','invalid','cut','8.00','25.12','6.28','40.'))]}")
        perf=next((w for w in ws if 'perform' in w[0].lower()),None)
        print(f"{LOG} perform={perf}")
        if perf:
            px=int(perf[1]+35); py=int(perf[2]+5)
            winutil.user32.SetCursorPos(px,py); time.sleep(0.2)
            winutil.real_click_screen(px,py,hold_ms=150); time.sleep(5.0)
        img=shot("probe302ah_after.png")
        print(f"{LOG} after words={[w[0] for w in pwords(img)][:60]}")
        print(f"{LOG} info={m7.object_info_text(s)[:160]!r}")
        print(f"{LOG} save3mf={c241.save_project(s,p3)} size={p3.stat().st_size if p3.exists() else 0}")
        print(f"{LOG} alive={s.alive()}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
