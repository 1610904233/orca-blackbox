#!/usr/bin/env python3
# probe_265_dialog_diag.py — diagnose the Material settings Cooling fan-speed
# Edit: focus owner, window tree/styles, hit-test, AttachThreadInput+SetFocus,
# message click, spin sibling, and whether a real focused edit persists on
# close/reopen. diag-only.
import ctypes
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe265diag]"
GWL_STYLE, GWL_EXSTYLE = -16, -20
WS_EX_NOACTIVATE = 0x08000000
ES_READONLY = 0x00000800
ES_NUMBER = 0x00002000


def info(h):
    from harness import winutil
    u = winutil.user32
    st = u.GetWindowLongW(h, GWL_STYLE) & 0xFFFFFFFF
    ex = u.GetWindowLongW(h, GWL_EXSTYLE) & 0xFFFFFFFF
    return (f"0x{h:x} cls={winutil.window_class(h)!r} "
            f"t={winutil.window_title(h)!r} rect={winutil.window_rect(h)} "
            f"vis={bool(u.IsWindowVisible(h))} "
            f"en={bool(u.IsWindowEnabled(h))} "
            f"style=0x{st:x} ex=0x{ex:x} "
            f"ro={bool(st & ES_READONLY)} num={bool(st & ES_NUMBER)}")


def thread_info(h):
    from harness import winutil, mix_dialog_util as mdu
    u = winutil.user32
    tid = u.GetWindowThreadProcessId(h, None)
    gi = mdu.GUITHREADINFO()
    gi.cbSize = ctypes.sizeof(mdu.GUITHREADINFO)
    ok = u.GetGUIThreadInfo(tid, ctypes.byref(gi))
    fmt = lambda x: (f"0x{x:x}" if x else None)
    return (tid, ok, dict(flags=gi.flags, active=fmt(gi.hwndActive),
                          focus=fmt(gi.hwndFocus),
                          capture=fmt(gi.hwndCapture),
                          menu=fmt(gi.hwndMenuOwner),
                          caret=fmt(gi.hwndCaret)))


def parent_chain(h):
    from harness import winutil
    u = winutil.user32
    out = []
    for _ in range(10):
        p = u.GetParent(h)
        if not p:
            break
        out.append(f"0x{p:x}:{winutil.window_class(p)}:{winutil.window_title(p)[:20]!r}")
        h = p
    return " <- ".join(out) or "(none)"


def enum_descendants(root):
    from harness import winutil
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    kids = []
    def cb(k, _l):
        kids.append(k); return True
    winutil.user32.EnumChildWindows(root, CB(cb), 0)
    return kids


def all_toplevels(pid):
    from harness import winutil
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p,
                                     ctypes.c_void_p)
    out = []
    def cb(h, _l):
        p = ctypes.c_ulong()
        winutil.user32.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid:
            out.append(h)
        return True
    winutil.user32.EnumWindows(WNDENUMPROC(cb), 0)
    return out


def attach_and_focus(dlg, target):
    from harness import winutil
    u, k = winutil.user32, winutil.kernel32
    fg = u.GetForegroundWindow()
    fg_tid = u.GetWindowThreadProcessId(fg, None) if fg else 0
    our_tid = k.GetCurrentThreadId()
    app_tid = u.GetWindowThreadProcessId(dlg, None)
    att = []
    for t in {fg_tid, app_tid}:
        if t and t != our_tid:
            if u.AttachThreadInput(our_tid, t, True):
                att.append(t)
    ok_fg = u.SetForegroundWindow(dlg)
    u.BringWindowToTop(dlg)
    u.SetFocus(target)
    time.sleep(0.4)
    print(f"{LOG} attach={att} ok_fg={bool(ok_fg)} "
          f"fg_now=0x{u.GetForegroundWindow() or 0:x} "
          f"fg_is_dlg={u.GetForegroundWindow() == dlg}")
    for t in att:
        u.AttachThreadInput(our_tid, t, False)


def strip_noactivate(hwnds):
    from harness import winutil
    u = winutil.user32
    n = 0
    for h in hwnds:
        ex = u.GetWindowLongW(h, GWL_EXSTYLE) & 0xFFFFFFFF
        if ex & WS_EX_NOACTIVATE:
            u.SetWindowLongW(h, GWL_EXSTYLE, ex & ~WS_EX_NOACTIVATE)
            n += 1
    return n


def find_edit(dlg):
    from harness import winutil
    import probe_265_cooling_ui as P
    ox, oy = winutil.client_to_screen(dlg, 0, 0)
    rows = P.rows_of(P.capture_words(dlg))
    spd_y = None
    for y, t in rows:
        low = t.lower()
        if "100" in low and "%" in low and "threshold" not in low \
                and "for" not in low:
            spd_y = y
            print(f"{LOG} speed row y={y} {t!r}")
            break
    if spd_y is None:
        return None, rows
    best = None
    for k in P.all_children(dlg):
        if winutil.window_class(k) != "Edit":
            continue
        r = winutil.window_rect(k)
        cy = (r[1] + r[3]) // 2 - oy
        if abs(cy - spd_y) <= 18:
            if best is None or r[0] < best[0][0]:
                best = (r, k)
    return best, rows


def read_rows(dlg):
    import probe_265_cooling_ui as P
    out = []
    for y, t in P.rows_of(P.capture_words(dlg)):
        low = t.lower()
        if "threshold" in low or "fan speed" in low or "%" in low \
                or "external" in low or "bridges" in low:
            out.append((y, t))
    return out


def main() -> int:
    import argparse

    import m7_common as m7
    from harness import winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session
    import probe_265_cooling_ui as P

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        dlg = P.open_dialog(session)
        print(f"{LOG} dlg={hex(dlg) if dlg else None} main=0x{session.hwnd:x}")
        if not dlg:
            return 1
        tids = {}
        for tag, h in (("main", session.hwnd), ("dlg", dlg)):
            tid, ok, ti = thread_info(h)
            tids[tag] = tid
            print(f"{LOG} thread[{tag}] tid={tid} ok={ok} {ti}")
        print(f"{LOG} main {info(session.hwnd)}")
        print(f"{LOG} dlg  {info(dlg)}")
        print(f"{LOG} fg=0x{winutil.user32.GetForegroundWindow() or 0:x} "
              f"dlg_parent={parent_chain(dlg)}")
        P.click_advanced_right(session, dlg)
        P.click_cooling_tab(session, dlg)
        P.wheel_dialog(dlg, 3, -120)
        best, rows = find_edit(dlg)
        if not best:
            print(f"{LOG} no edit found; rows={rows}")
            return 1
        r, h = best
        cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        print(f"{LOG} edit {info(h)}")
        print(f"{LOG} edit_parent_chain={parent_chain(h)}")
        # what does the OS think is under the click point?
        pt_h = winutil.window_from_screen_point(cx, cy)
        print(f"{LOG} WindowFromPoint({cx},{cy}) -> {info(pt_h)}")
        print(f"{LOG} deepest_in_dlg -> 0x"
              f"{winutil.deepest_child_at(dlg, cx, cy):x}")
        # focus owner in app thread before any action
        tid = winutil.user32.GetWindowThreadProcessId(dlg, None)
        _ok, ti = thread_info(dlg)[1:]
        fo = ti.get("focus")
        if fo:
            foh = int(fo, 16)
            print(f"{LOG} pre-focus owner {info(foh)} chain={parent_chain(foh)}")
        # dump descendants near the speed row / all special controls
        print(f"{LOG} descendants:")
        for k in enum_descendants(dlg):
            c = winutil.window_class(k)
            rr = winutil.window_rect(k)
            ccy = (rr[1] + rr[3]) // 2 - winutil.client_to_screen(dlg, 0, 0)[1]
            if c.lower() in ("msctls_updown32", "updown", "spin") \
                    or (c == "Edit") or ("spin" in c.lower()):
                print(f"{LOG}   {info(k)} cy={ccy}")
        # strip NOACTIVATE from all app top-levels, then force activation
        tops = all_toplevels(session.pid)
        n = strip_noactivate(tops)
        print(f"{LOG} stripped NOACTIVATE on {n}/{len(tops)} top-levels; "
              f"dlg ex now 0x{winutil.user32.GetWindowLongW(dlg, GWL_EXSTYLE) & 0xFFFFFFFF:x}")
        print(f"{LOG} pre-attempt value={mdu.edit_value(h)!r}")
        # attempt 1: message-level click direct to Edit
        cw, ch = winutil.window_rect(h)[2] - r[0], winutil.window_rect(h)[3] - r[1]
        lp = ((ch // 2) << 16) | ((cw // 2) & 0xFFFF)
        winutil._send_msg(h, 0x0201, 0x0001, lp)
        winutil._send_msg(h, 0x0202, 0, lp)
        time.sleep(0.5)
        _tid, _ok, ti = thread_info(dlg)
        print(f"{LOG} after msg-click focus={ti['focus']} active={ti['active']} "
              f"fg_is_dlg={winutil.user32.GetForegroundWindow() == dlg}")
        # attempt 2: AttachThreadInput + SetForegroundWindow + SetFocus(edit)
        attach_and_focus(dlg, h)
        _tid, _ok, ti = thread_info(dlg)
        print(f"{LOG} after attach-focus focus={ti['focus']} "
              f"active={ti['active']} flags={ti['flags']} "
              f"fg_is_dlg={winutil.user32.GetForegroundWindow() == dlg}")
        # if focus still not Edit, retry with real click now that dialog
        # can activate
        if ti["focus"] != f"0x{h:x}":
            winutil.user32.SetCursorPos(cx, cy)
            time.sleep(0.2)
            winutil.real_click_screen(cx, cy)
            time.sleep(0.5)
            _tid, _ok, ti = thread_info(dlg)
            print(f"{LOG} after real-click focus={ti['focus']} "
                  f"active={ti['active']} "
                  f"fg_is_dlg={winutil.user32.GetForegroundWindow() == dlg}")
        focused = ti["focus"] == f"0x{h:x}"
        if focused:
            mdu._send_keys([(0x11, False), (0x41, False), (0x41, True),
                            (0x11, True)])
            time.sleep(0.15)
            mdu._send_keys([(0x2E, False), (0x2E, True)])
            time.sleep(0.2)
            mdu._send_chars("80")
            time.sleep(0.3)
            print(f"{LOG} typed live={mdu.edit_value(h)!r}")
            # kill focus with a real click on the dialog tab/label area
            sx, sy = winutil.client_to_screen(dlg, 700, 420)
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.15)
            winutil.real_click_screen(sx, sy)
            time.sleep(0.6)
            print(f"{LOG} after kill-focus live={mdu.edit_value(h)!r}")
            P.show_values("after", dlg)
        else:
            # last resort: hard SetFocus via AttachThreadInput to app only
            print(f"{LOG} focus not achieved; trying blind WM_CHAR set + "
                  f"WM_KILLFOCUS/EN_CHANGE notify")
        winutil.close_window(dlg)
        time.sleep(1.5)
        dlg2 = P.open_dialog(session)
        print(f"{LOG} reopen=0x{dlg2:x}" if dlg2 else f"{LOG} reopen failed")
        if dlg2:
            P.click_cooling_tab(session, dlg2)
            texts = " ".join(t for _y, t in
                             P.rows_of(P.capture_words(dlg2))).lower()
            if "activation" not in texts:
                P.click_advanced_right(session, dlg2)
            P.wheel_dialog(dlg2, 3, -120)
            P.show_values("reopen", dlg2)
            winutil.close_window(dlg2)
            time.sleep(1.0)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
