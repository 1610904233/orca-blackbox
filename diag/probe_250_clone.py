#!/usr/bin/env python3
# probe_250_clone.py — structure probe for Feishu #245 (模型右键「克隆」).
# Boot empty -> Add Primitive cube -> object right-click -> Clone -> dump the
# dialog's top-level windows/children/OCR so the case can drive it.
import ctypes
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p250clone]"


def top_windows(pid):
    import ctypes.wintypes as wt
    from harness import winutil
    user32 = winutil.user32
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p,
                                     ctypes.c_void_p)
    out = []

    def cb(h, _lp):
        tid = wt.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(tid))
        if tid.value != pid or not user32.IsWindowVisible(h):
            return True
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(h, cls, 64)
        txt = ctypes.create_unicode_buffer(160)
        user32.GetWindowTextW(h, txt, 160)
        rc = wt.RECT()
        user32.GetWindowRect(h, ctypes.byref(rc))
        out.append((h, cls.value, txt.value,
                    (rc.left, rc.top, rc.right, rc.bottom)))
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return out


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_152 as c152
    from harness import export_util
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} empty frac={m7.model_colored_frac(session):.3%}")
        m7.op_add_primitive(session, "cube")
        time.sleep(2.0)
        pt = m7.select_object_strict(session)
        print(f"{LOG} object select point={pt}")
        if not pt:
            return 1
        from harness import winutil
        sx, sy = m7.client(session, pt[0], pt[1])
        winutil.force_set_foreground(session.hwnd)
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(0.3)
        winutil.real_click_screen(sx, sy)
        time.sleep(0.6)
        winutil.real_right_click_screen(sx, sy)
        got = c152._poll_menu_at(session, sx, sy, timeout_s=4.0)
        if not got:
            print(f"{LOG} no object menu")
            return 1
        hwnd, hmenu = got
        rows = [l for _i, l in m7.list_menu(hmenu)]
        print(f"{LOG} object menu rows={rows}")
        idx = m7.click_menu_row(session, hwnd, hmenu, "Clone")
        print(f"{LOG} clone row idx={idx}")
        if idx is None:
            m7.dismiss_menus(session)
            return 1
        time.sleep(2.5)
        for h, cls, title, rect in top_windows(session.pid):
            print(f"{LOG} TOP hwnd={h:#x} cls={cls!r} title={title!r} "
                  f"rect={rect}")
            try:
                kids = export_util._children_texts(h)
            except Exception as exc:  # noqa: BLE001
                print(f"{LOG}   children ERR {exc}")
                continue
            for t, r, k in kids:
                if t.strip():
                    print(f"{LOG}   child {t!r} {r}")
        # OCR each small non-main window (likely the clone dialog)
        import numpy as np
        from harness import mix_dialog_util as mdu, winutil
        for h, cls, title, rect in top_windows(session.pid):
            if h == session.hwnd:
                continue
            w = rect[2] - rect[0]
            hh = rect[3] - rect[1]
            if 150 <= w <= 900 and 80 <= hh <= 700:
                try:
                    cap = winutil.capture_window(h)
                except Exception as exc:  # noqa: BLE001
                    print(f"{LOG} capture {h:#x} ERR {exc}")
                    continue
                if not cap:
                    continue
                cw, ch, bgra = cap
                img = np.frombuffer(bgra, np.uint8).reshape(
                    ch, cw, 4)[:, :, :3]
                words = mdu.ocr_words_img(img, scale=2, psm=6)
                print(f"{LOG} OCR {title!r} {cw}x{ch}: "
                      f"{[w0 for w0, *_ in words]}")
        # close the modal dialog before the session closes
        for h, cls, title, rect in top_windows(session.pid):
            if h != session.hwnd and (rect[2] - rect[0]) < 900:
                winutil.user32.PostMessageW(h, 0x0010, 0, 0)  # WM_CLOSE
        time.sleep(1.0)
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
