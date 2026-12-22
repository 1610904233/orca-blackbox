#!/usr/bin/env python3
# probe_294_prefdev.py — check Preferences options after developer mode.
import sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p294pd]"

def open_prefs(session):
    from harness import winutil, export_util, topbar_util
    from m7_common import _menu_item_rect
    menu=topbar_util.open_dropdown_menu(session)
    if not menu:
        print(f"{LOG} menu none"); return None
    _rect,mhwnd,hmenu=menu
    rows=[(x[0],x[1]) for x in topbar_util.menu_items(hmenu)]
    idx=next((i for i,l in rows if 'preference' in l.lower()),None)
    if idx is None:
        print(f"{LOG} rows={rows}"); return None
    mr=_menu_item_rect(mhwnd,hmenu,idx)
    x,y=(mr[0]+mr[2])//2,(mr[1]+mr[3])//2
    winutil.user32.SetCursorPos(x,y); time.sleep(0.2); winutil.real_click_screen(x,y); time.sleep(1.5)
    return export_util.wait_toplevel(session.pid,lambda c,t,r:c=='#32770' and 'preference' in (t or '').lower(),timeout_s=8.0)

def main():
    import argparse
    import m7_common as m7
    import m8x_283_wipe_tower_combo as c283
    from harness import winutil, export_util
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None)
    args=ap.parse_args(); args.model=None
    session=boot_session(args,model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} devmode={c283.enable_developer_mode(session)}")
        time.sleep(1.5)
        winutil.force_set_foreground(session.hwnd); time.sleep(0.3)
        dlg=open_prefs(session)
        print(f"{LOG} prefs={dlg[:3] if dlg else None}")
        if dlg:
            kids=[(t.strip(),r) for t,r,ch in export_util._children_texts(dlg[3]) if t.strip()]
            print(f"{LOG} kids={len(kids)} lapse={[k for k in kids if 'lapse' in k[0].lower()]}")
            print(f"{LOG} dev={[k for k in kids if 'develop' in k[0].lower() or 'experiment' in k[0].lower()]}")
            winutil.close_window(dlg[3]); time.sleep(1.0)
        return 0
    finally:
        session.close(); print(f"{LOG} app closed")
if __name__=="__main__": raise SystemExit(main())
