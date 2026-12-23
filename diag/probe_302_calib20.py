#!/usr/bin/env python3
# probe_302_calib20.py — inspect focus/window tree while Gap edit is active, then type via focused target.
import sys, time, ctypes
import ctypes.wintypes as wt
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE)); sys.path.insert(0,str(HERE/"tests")); sys.path.insert(0,str(HERE/"diag"))
for _g in sorted((HERE/"tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"): sys.path.insert(0,str(_g))
LOG="[p302t]"
def main():
    import argparse
    import cv2, numpy as np
    import m7_common as m7
    import m8x_273_travel_speed_combo as c273
    import m8x_296_gcode_output_combo as c296
    from harness import winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session
    WM_CHAR=0x0102; WM_KEYDOWN=0x0100; VK_RETURN=0x0D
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
            if name: cv2.imwrite(str(out_dir/name),img)
            return img
        for i in range(2):
            winutil.user32.SetCursorPos(1454,423); time.sleep(0.25)
            winutil.real_click_screen(1454,423,hold_ms=130); time.sleep(0.9)
        # FOCUS APP BEFORE DOUBLE CLICK (probe16 recipe)
        print(f"{LOG} fg0={winutil.force_set_foreground(s.hwnd)}"); time.sleep(0.3)
        winutil.user32.SetCursorPos(1440,453); time.sleep(0.25)
        winutil.real_click_screen(1440,453,hold_ms=70); time.sleep(0.08)
        winutil.real_click_screen(1440,453,hold_ms=70); time.sleep(0.8)
        img=shot("probe302t_focus.png")
        print(f"{LOG} px_focus={img[448,1415].tolist()}")
        # window tree recursively
        def cls(h):
            cb=ctypes.create_unicode_buffer(128); winutil.user32.GetClassNameW(h,cb,128); return cb.value
        def txt(h):
            cb=ctypes.create_unicode_buffer(256); winutil.user32.GetWindowTextW(h,cb,256); return cb.value
        def rc(h):
            r=wt.RECT(); winutil.user32.GetWindowRect(h,ctypes.byref(r)); return (r.left,r.top,r.right,r.bottom)
        def dump(h,depth=0,out=None):
            if out is None: out=[]
            if winutil.user32.IsWindowVisible(h):
                out.append((depth,h,cls(h),txt(h),rc(h)))
            arr=[]
            cb=ctypes.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)(lambda c,_: (arr.append(c),True)[1])
            winutil.user32.EnumChildWindows(h,cb,0)
            for c in arr:
                if winutil.user32.IsWindowVisible(c):
                    dump(c,depth+1,out)
            return out
        tree=dump(s.hwnd)
        for d,h,c,t,r in tree:
            if c.lower() in ('edit','wxwindow','scrollbar') or (r[0]<=1440<=r[2] and r[1]<=453<=r[3]):
                print(f"{LOG} child d={d} h={h} cls={c!r} text={t!r} rect={r}")
        # GUI thread focus
        fg=winutil.user32.GetForegroundWindow(); tid=winutil.user32.GetWindowThreadProcessId(fg,None)
        gi=winutil.user32.GetGUIThreadInfo
        gi.restype=wt.BOOL
        g=winutil.user32
        class GTI(ctypes.Structure):
            _fields_=[('cbSize',wt.DWORD),('flags',wt.DWORD),('hwndActive',wt.HWND),('hwndFocus',wt.HWND),('hwndCapture',wt.HWND),('hwndMenuOwner',wt.HWND),('hwndMoveSize',wt.HWND),('hwndCaret',wt.HWND),('rcCaret',wt.RECT)]
        info=GTI(); info.cbSize=ctypes.sizeof(GTI)
        ok=g.GetGUIThreadInfo(tid,ctypes.byref(info))
        print(f"{LOG} fg={fg} tid={tid} gti_ok={ok} active={info.hwndActive} focus={info.hwndFocus} caret={info.hwndCaret}")

        def wf(x,y):
            p=wt.POINT(x,y); winutil.user32.WindowFromPoint.argtypes=[wt.POINT]; winutil.user32.WindowFromPoint.restype=wt.HWND
            return winutil.user32.WindowFromPoint(p)
        at1440=wf(1440,453)
        print(f"{LOG} at_point={at1440} cls={cls(at1440)} deepest={winutil.deepest_child_at(s.hwnd,1440,453)} cls2={cls(winutil.deepest_child_at(s.hwnd,1440,453))}")

        # choose target: focused child if belongs to app else deepest canvas
        target=info.hwndFocus if info.hwndFocus else winutil.deepest_child_at(s.hwnd,1440,453)
        print(f"{LOG} target={target} cls={cls(target)}")
        for _ in range(8):
            winutil._send_msg(target,WM_CHAR,0x08,0); time.sleep(0.05)
        winutil._send_msg(target,WM_CHAR,ord('8'),0); time.sleep(0.5)
        img=shot("probe302t_typed.png")
        print(f"{LOG} px_typed={img[448,1415].tolist()}")
        # Enter
        winutil._send_msg(target,WM_KEYDOWN,VK_RETURN,0); time.sleep(0.1)
        winutil._send_msg(target,WM_CHAR,0x0D,0); time.sleep(1.0)
        shot("probe302t_commit.png")
        # OCR panel
        crop=img[100:760,1150:1700]
        ws=mdu.ocr_words_img(crop,scale=2,psm=6)
        print(f"{LOG} words={[w[0] for w in ws if any(q in w[0].lower() for q in ('gap','8','10','warning','invalid','perform','spacing','count'))]}")
        print(f"{LOG} info={m7.object_info_text(s)[:140]!r}")
        return 0
    finally:
        s.close(); print(f"{LOG} closed")
if __name__=="__main__": raise SystemExit(main())
