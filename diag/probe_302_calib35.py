#!/usr/bin/env python3
# probe_302_calib35.py — set Depth=6 (typed), Width≈25 (slider), Gap=8 (typed), valid preview -> Perform cut -> save3mf.
import sys, time, re
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302aj]"
def main():
    import argparse
    import cv2, numpy as np
    import m7_common as m7
    import m8x_241_auto_orient as c241
    import m8x_273_travel_speed_combo as c273
    import m8x_296_gcode_output_combo as c296
    from harness import winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session
    WM_CHAR=0x0102
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    out_dir=Path(args.datadir).parent; p3=out_dir/"probe302aj.3mf"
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
        def words(img):
            ws=mdu.ocr_words_img(img[100:760,1150:1700],scale=2,psm=6)
            return [(w[0],w[1]+1150,w[2]+100) for w in ws]
        def panel(img):
            ws=words(img); toks=[w[0] for w in ws]
            def grab(i): return toks[i:i+4]
            res={'raw':toks}
            for key in ('Depth','Width','Count','Gap','Spacing'):
                ii=[i for i,t in enumerate(toks) if t.lower().startswith(key.lower())]
                res[key]=grab(ii[0]) if ii else []
            return res,ws
        def click(x,y,hold=120,wait=0.8):
            winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
            winutil.real_click_screen(x,y,hold_ms=hold); time.sleep(wait)
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        canvas=winutil.deepest_child_at(s.hwnd,1430,453)
        def type_one(x,y,ch,tag):
            for attempt in range(4):
                winutil.force_set_foreground(s.hwnd); time.sleep(0.25)
                winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
                winutil.real_click_screen(x,y,hold_ms=70); time.sleep(0.08)
                winutil.real_click_screen(x,y,hold_ms=70)
                winutil._send_msg(canvas,WM_CHAR,ord(ch),0); time.sleep(0.5)
                img=shot(f"probe302aj_{tag}_a{attempt}.png")
                p,_=panel(img)
                print(f"{LOG} {tag} attempt{attempt} {p[tag]} all={ {k:p[k] for k in ('Depth','Width','Count','Gap','Spacing')} }")
                if any(ch in t for t in p[tag]):
                    return True,img,p
            return False,img,p
        okD,img,p=type_one(1402,266,'6','Depth')
        # Width slider click x=1347
        if not (p['Width'] and any(t.startswith('24') or t.startswith('25') for t in p['Width'])):
            click(1347,293,120,1.0)
            img=shot("probe302aj_width_slider.png"); p,ws=panel(img)
            print(f"{LOG} width_slider {p['Width']} all={ {k:p[k] for k in ('Depth','Width','Count','Gap','Spacing')} }")
        okG,img,p=type_one(1430,453,'8','Gap')
        img=shot("probe302aj_preview.png"); p,ws=panel(img)
        toks=p['raw']
        warn=[t for t in toks if 'warning' in t.lower() or 'invalid' in t.lower()]
        perf=[w for w in ws if 'perform' in w[0].lower()]
        print(f"{LOG} PREVIEW vals={ {k:p[k] for k in ('Depth','Width','Count','Gap','Spacing')} } warn={warn} perform={perf}")
        if perf and not warn:
            px=int(perf[0][1]+35); py=int(perf[0][2]+5)
            winutil.user32.SetCursorPos(px,py); time.sleep(0.2)
            winutil.real_click_screen(px,py,hold_ms=150); time.sleep(5.0)
            img=shot("probe302aj_after.png")
            print(f"{LOG} after saved, info={m7.object_info_text(s)[:180]!r}")
            print(f"{LOG} save3mf={c241.save_project(s,p3)} size={p3.stat().st_size if p3.exists() else 0}")
        else:
            print(f"{LOG} preview invalid; skip cut")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
