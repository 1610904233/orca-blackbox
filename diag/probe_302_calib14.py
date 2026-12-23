#!/usr/bin/env python3
# probe_302_calib14.py — Count via + x2; Gap click at 1438,445 WM_CHAR 8.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302n]"
def main():
    import argparse
    import m7_common as m7
    import m8x_241_auto_orient as c241
    import m8x_273_travel_speed_combo as c273
    import m8x_296_gcode_output_combo as c296
    from harness import winutil, mix_dialog_util as mdu, mixing_util
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args(); args.model=None
    out_dir=Path(args.datadir).parent; p3=out_dir/"probe302n.3mf"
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
        # Count + twice
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        img=shot("probe302n_count.png")
        print(f"{LOG} count words={[w for w in pwords(img) if any(q in w[0].lower() for q in ('count','gap','spacing','3','10.00','mm'))]}")
        # Gap field click at y445
        winutil.user32.SetCursorPos(1438,445); time.sleep(0.25)
        winutil.real_click_screen(1438,445,hold_ms=140); time.sleep(0.8)
        probe=winutil.client_to_screen(s.hwnd,600,400)
        hwnd=winutil.deepest_child_at(s.hwnd,*probe) or s.hwnd
        print(f"{LOG} gap hwnd={hwnd}")
        for _ in range(8):
            winutil._send_msg(hwnd,0x0102,0x08,0); time.sleep(0.04)
        for ch in "8":
            winutil._send_msg(hwnd,0x0102,ord(ch),0); time.sleep(0.15)
        img=shot("probe302n_gap_edit.png")
        # click Spacing label to defocus without commit? try Enter commit
        winutil._send_msg(hwnd,0x0100,0x0D,0); time.sleep(0.1)
        winutil._send_msg(hwnd,0x0102,0x0D,0); time.sleep(1.0)
        img=shot("probe302n_gap.png")
        print(f"{LOG} gap words={[w for w in pwords(img) if any(q in w[0].lower() for q in ('count','gap','spacing','3','8.00','10.00','mm'))]}")
        # Perform cut
        winutil.user32.SetCursorPos(1300,647); time.sleep(0.25)
        winutil.real_click_screen(1300,647,hold_ms=160); time.sleep(5.0)
        img=shot("probe302n_after.png")
        print(f"{LOG} after words={[w[0] for w in m7.words(s)][:80]}")
        print(f"{LOG} info={m7.object_info_text(s)[:200]!r}")
        from m8x_286_flush_destination_combo import ocr_rows_band
        print(f"{LOG} rows={ocr_rows_band(s,550,800,x0=0,x1x=430,scale=3)}")
        print(f"{LOG} toplevels={[(c,t) for c,t,r,h in mixing_util.toplevel(s.pid) if h!=s.hwnd]}")
        print(f"{LOG} save3mf={c241.save_project(s,p3)} size={p3.stat().st_size if p3.exists() else 0}")
        print(f"{LOG} alive={s.alive()}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
