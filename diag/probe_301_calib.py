#!/usr/bin/env python3
# probe_301_calib.py — inspect Mesh boolean submenu on two cubes and try union.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests"))
sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p301]"

def tri_and_info(session):
    import m7_common as m7
    info=m7.object_info_text(session)
    print(f"{LOG} info={info[:220]!r}")
    return info

def main():
    import argparse
    import m7_common as m7
    import m8x_152 as c152
    import m8x_238_export_gcode_gate as c238
    import m8x_273_travel_speed_combo as c273
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import winutil, mixing_util, export_util
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None)
    args=ap.parse_args(); args.model=None
    out_dir=Path(args.datadir).parent
    g0=out_dir/"probe301_g0.gcode"
    session=boot_session(args,model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} cube={c273.add_cube(session)}")
        time.sleep(1.5)
        okc,n=c273.clone_once(session); print(f"{LOG} clone={okc} n={n}")
        info=tri_and_info(session)
        cents=m7.find_centroids(session,limit=6)
        print(f"{LOG} cents={cents}")
        pts=[p for p in cents if p[1]<850]+[(1172,521),(1100,500)]
        got=None
        for cx,cy in pts:
            winutil.force_set_foreground(session.hwnd); time.sleep(0.3)
            sx,sy=m7.client(session,cx,cy)
            winutil.user32.SetCursorPos(sx,sy); time.sleep(0.25)
            winutil.real_right_click_screen(sx,sy)
            got=c152._poll_menu_at(session,sx,sy,timeout_s=3.0)
            if not got: continue
            labels=[(i,l) for i,l in m7.list_menu(got[1])]
            print(f"{LOG} rc({cx},{cy}) labels={labels}")
            if any("clone" in l.lower() for _i,l in labels): break
            m7.dismiss_menus(session); got=None; time.sleep(0.4)
        if not got: return 0
        nested=m7.click_menu_row(session,got[0],got[1],"Mesh boolean",nested=True)
        print(f"{LOG} nested={nested[:1] if nested else nested}")
        subs=[]
        if nested:
            _i,(shwnd,shmenu)=nested
            subs=[(i,l) for i,l in m7.list_menu(shmenu)]
            print(f"{LOG} subs={subs}")
            pick=next(((i,l) for i,l in subs if l.strip()),None)
            if pick:
                from m7_common import _menu_item_rect
                mr=_menu_item_rect(shwnd,shmenu,pick[0])
                if mr:
                    cx,cy=(mr[0]+mr[2])//2,(mr[1]+mr[3])//2
                    winutil.user32.SetCursorPos(cx,cy); time.sleep(0.35)
                    winutil.real_click_screen(cx,cy); time.sleep(3.0)
                    print(f"{LOG} clicked {pick[1]!r} @({cx},{cy})")
        tops=[(c,t,r) for c,t,r,h in mixing_util.toplevel(session.pid) if h!=session.hwnd]
        print(f"{LOG} tops={tops}")
        for c,t,r,h in mixing_util.toplevel(session.pid):
            if h!=session.hwnd and c=="#32770":
                kids=[(k.strip(),rr) for k,rr,ch in export_util._children_texts(h) if k.strip()]
                print(f"{LOG} dlg {t!r} kids={kids}")
                for k,rr in kids:
                    if k.strip().lower() in ("ok","yes","apply","confirm"):
                        x,y=(rr[0]+rr[2])//2,(rr[1]+rr[3])//2
                        winutil.user32.SetCursorPos(x,y); time.sleep(0.2)
                        winutil.real_click_screen(x,y); time.sleep(1.0)
                        print(f"{LOG} clicked {k!r}"); break
        time.sleep(2.0)
        tri_and_info(session)
        cents2=m7.find_centroids(session,limit=6); print(f"{LOG} cents2={cents2}")
        sliced=c290.slice_export(session,g0,"after")
        print(f"{LOG} sliced={sliced} exists={g0.exists()} size={g0.stat().st_size if g0.exists() else 0}")
        if g0.exists():
            txt=g0.read_text(errors="replace")
            import re
            defs=[l for l in txt.splitlines() if "EXCLUDE_OBJECT_DEFINE" in l]
            print(f"{LOG} defs={len(defs)} {defs[:3]}")
            ecount=sum(1 for l in txt.splitlines() if re.match(r"^(G0|G1|G2|G3)\b",l.strip()) and re.search(r"\bE(-?[0-9.]+)",l) and float(re.search(r"\bE(-?[0-9.]+)",l).group(1))>0)
            print(f"{LOG} ext_moves={ecount}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close(); print(f"{LOG} app closed")
if __name__=="__main__": raise SystemExit(main())
