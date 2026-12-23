#!/usr/bin/env python3
# probe_302_calib34.py — multi-char value input methods on Width field + slider fallback.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302ai]"
def main():
    import argparse
    import cv2, numpy as np
    import m7_common as m7
    import m8x_273_travel_speed_combo as c273
    import m8x_296_gcode_output_combo as c296
    from harness import winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session
    WM_CHAR=0x0102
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
            cv2.imwrite(str(out_dir/name),img)
            return img
        def vals(img):
            ws=mdu.ocr_words_img(img[100:760,1150:1700],scale=2,psm=6)
            toks=[w[0] for w in ws]
            out={}
            for key in ('Depth','Width','Count','Gap','Spacing'):
                try:
                    i=next(i for i,t in enumerate(toks) if t.lower().startswith(key.lower()))
                    out[key]=toks[i:i+4]
                except StopIteration: out[key]=[]
            out['warn']=[t for t in toks if any(q in t.lower() for q in ('warning','invalid','perform'))]
            return out
        def click(x,y,hold=120):
            winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
            winutil.real_click_screen(x,y,hold_ms=hold); time.sleep(0.7)
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        canvas=winutil.deepest_child_at(s.hwnd,1440,453)
        def reset_width(): click(1570,295,100)
        def dbl(x,y):
            winutil.force_set_foreground(s.hwnd); time.sleep(0.2)
            winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
            winutil.real_click_screen(x,y,hold_ms=70); time.sleep(0.08)
            winutil.real_click_screen(x,y,hold_ms=70)
        def test(tag, post=False, delay=0.0, sendinput=False, text="25.12"):
            reset_width()
            winutil.user32.SetCursorPos(1402,294); time.sleep(0.2)
            # record pre
            img=shot(f"probe302ai_{tag}_pre.png")
            dbl(1402,294)
            if sendinput:
                mdu._send_chars(text)
            else:
                for ch in text:
                    if post:
                        winutil.user32.PostMessageW(canvas,WM_CHAR,ord(ch),0)
                    else:
                        winutil._send_msg(canvas,WM_CHAR,ord(ch),0)
                    if delay: time.sleep(delay)
            time.sleep(0.6)
            img=shot(f"probe302ai_{tag}.png")
            v=vals(img)
            print(f"{LOG} {tag} vals={v.get('Width')} fullwarn={v.get('warn')}")
        test("A_post_bulk",post=True,delay=0.0)
        test("B_send_bulk",post=False,delay=0.0)
        test("C_send_sleep",post=False,delay=0.05)
        test("D_sendinput",sendinput=True)
        # slider clicks for width
        for x in (1345,1346,1344):
            reset_width()
            click(x,294,120)
            img=shot(f"probe302ai_slider_{x}.png")
            print(f"{LOG} slider{x} vals={vals(img).get('Width')}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
