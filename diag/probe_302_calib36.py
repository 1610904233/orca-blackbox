#!/usr/bin/env python3
# probe_302_calib36.py — load cut 3mf, inspect Objects tree, hide one, View menu Top/Bottom.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302ak]"
def main():
    import argparse
    import m7_common as m7
    import m8x_286_flush_destination_combo as c286
    import m3i_view_menu as vmenu
    from harness import winutil, topbar_util
    from m1_minimal_loop import capture_bgr
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None); args=ap.parse_args()
    mdl=Path(r"C:\coil\orca-blackbox\artifacts\probe302aj.3mf")
    args.model=mdl if mdl.exists() else None
    out_dir=Path(args.datadir).parent
    s=boot_session(args,model=args.model)
    try:
        m7.ensure_maximized(s)
        time.sleep(2.0)
        print(f"{LOG} model={args.model} info={m7.object_info_text(s)[:150]!r} colored={m7.model_colored_frac(s):.3f}")
        def shot(name):
            import cv2
            img=capture_bgr(s)
            cv2.imwrite(str(out_dir/name),img)
            return img
        base=shot("probe302ak_base.png")
        rows=c286.ocr_rows_band(s,500,700,x0=0,x1x=430,scale=3)
        print(f"{LOG} rows_global={rows}")
        # click Objects scope
        try:
            c286.click_scope(s,'Objects'); time.sleep(1.5)
        except Exception as e:
            print(f"{LOG} click_scope exc={e}")
        rows=c286.ocr_rows_band(s,500,700,x0=0,x1x=430,scale=3)
        print(f"{LOG} rows_objects={rows}")
        shot("probe302ak_objects.png")
        # view top then bottom
        b1=capture_bgr(s)
        try:
            ok=vmenu.switch_view(s,"Top",b1,"view-top")
            time.sleep(1.2)
            shot("probe302ak_view_top.png")
            b2=capture_bgr(s)
            ok2=vmenu.switch_view(s,"Bottom",b2,"view-bottom")
            time.sleep(1.2)
            shot("probe302ak_view_bottom.png")
            b3=capture_bgr(s)
            ok3=vmenu.switch_view(s,"Front",b3,"view-front")
            time.sleep(1.2)
            shot("probe302ak_view_front.png")
            print(f"{LOG} views top={ok} bottom={ok2} front={ok3}")
        except Exception as e:
            print(f"{LOG} view exc={e}")
        # zoom out wheel
        base=capture_bgr(s)
        winutil.user32.SetCursorPos(800,500); time.sleep(0.2)
        winutil.real_wheel_screen(800,500,-3); time.sleep(1.0)
        shot("probe302ak_zoom_out.png")
        print(f"{LOG} zoom done")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
