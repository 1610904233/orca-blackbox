#!/usr/bin/env python3
# probe_294_ui3.py — devmode ON + advanced ON, scan Others and dialogs.
import sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))
LOG="[p294u3]"

def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_283_wipe_tower_combo as c283
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import winutil, export_util, mixing_util, process_panel as pp
    from m7_common import _menu_item_rect
    from harness import topbar_util
    from m3_common import add_common_args, boot_session
    ap=add_common_args(argparse.ArgumentParser(),default_model=None)
    args=ap.parse_args(); args.model=None
    session=boot_session(args,model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} devmode={c283.enable_developer_mode(session)}")
        time.sleep(1.5)
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.2)
        print(f"{LOG} scope global={c286.click_scope(session,'Global')}")
        time.sleep(0.8)
        winutil.force_set_foreground(session.hwnd); time.sleep(0.3)
        for i in range(3):
            st = c290.enable_advanced(session)
            print(f"{LOG} adv try{i}={st} sw={pp.advanced_on(session)}")
            if st: break
            time.sleep(0.8)
        print(f"{LOG} others={pp.click_tab(session,'Others','skirt',timeout_s=20.0)}")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        seen=[]
        for step in range(25):
            rows=c290.rows_now(session)
            for y,t in rows:
                if (y,t) not in seen: seen.append((y,t))
            if any("lapse" in t.lower() for y,t in rows):
                print(f"{LOG} FOUND timelapse row {step}: {[r for r in rows if 'lapse' in r[1].lower()]}")
                break
            vp=pp.options_viewport(session)
            if not vp: break
            pp.wheel_viewport(session,vp,1,delta=-120); time.sleep(0.3)
        print(f"{LOG} others rows={len(seen)} special={[r for r in seen if any(q in r[1].lower() for q in ('slicing mode','special mode','spiral','lapse'))]}")
        # reopen preferences after devmode
        menu=topbar_util.open_dropdown_menu(session)
        if menu:
            _r,mhwnd,hmenu=menu
            rows=[(x[0],x[1]) for x in topbar_util.menu_items(hmenu)]
            idx=next((i for i,l in rows if 'preference' in l.lower()),None)
            if idx is not None:
                mr=_menu_item_rect(mhwnd,hmenu,idx)
                x,y=(mr[0]+mr[2])//2,(mr[1]+mr[3])//2
                winutil.user32.SetCursorPos(x,y); time.sleep(0.2); winutil.real_click_screen(x,y); time.sleep(1.5)
                dlg=export_util.wait_toplevel(session.pid,lambda c,t,r:c=='#32770',timeout_s=8.0)
                print(f"{LOG} prefs={dlg[:3] if dlg else None}")
                if dlg:
                    kids=[(t.strip(),r) for t,r,ch in export_util._children_texts(dlg[3]) if t.strip()]
                    print(f"{LOG} prefs kids={len(kids)} lapse={[k for k in kids if 'lapse' in k[0].lower()]}")
                    print(f"{LOG} prefs tail={kids[-30:]}")
                    winutil.close_window(dlg[3]); time.sleep(1.0)
        # printer settings all children texts
        winutil.force_set_foreground(session.hwnd); time.sleep(0.3)
        winutil.real_click_screen(383,158); time.sleep(2.0)
        pd=next((h for c,t,r,h in mixing_util.toplevel(session.pid) if c=='#32770' and 'printer' in (t or '').lower()),None)
        print(f"{LOG} printer dlg={pd}")
        if pd:
            kids=[(t.strip(),r) for t,r,ch in export_util._children_texts(pd) if t.strip()]
            print(f"{LOG} printer kids={len(kids)} lapse={[k for k in kids if 'lapse' in k[0].lower()]}")
            winutil.close_window(pd); time.sleep(1.0)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close(); print(f"{LOG} app closed")

if __name__=='__main__':
    raise SystemExit(main())
