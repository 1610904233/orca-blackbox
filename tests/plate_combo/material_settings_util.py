#!/usr/bin/env python3
# material_settings_util.py — drive the filament slot's "..." -> Edit ->
# #32770 "Material settings" dialog through the real UI. Calibrated 12-14
# on 2.5.0 (U1 0.4 / Generic PLA):
#   - "..." is an empty-text Button on the filament slot row (sidebar local
#     ~(190,419)); native wxMenu (#32768) row "Edit" opens the dialog;
#   - OCR coords are dialog CLIENT coords -> winutil.client_to_screen(dlg);
#   - Advanced switch sits 20px right of the OCR word "Advanced" (y<50);
#   - Advanced > Cooling: "Overhang cooling activation threshold" is an enum
#     combo (0/10/25/50/75/95, window text like '50%'); its popup renders
#     empty in PrintWindow, so OCR a PIL ImageGrab of the popup rect;
#   - "Overhangs and external bridges fan speed" is a native Edit whose
#     change only commits through a REAL focus + kill-focus cycle: a
#     message-level WM_LBUTTONDOWN/UP sent to the Edit gives it keyboard
#     focus (real clicks were swallowed while the frame was demoted), real
#     typing updates it, and a real click on a blank dialog area fires
#     wxEVT_KILL_FOCUS which writes the value back to the preset override.
import ctypes
import re
import time

LOG = "[matset]"


def _winutil():
    from harness import winutil
    return winutil


def _mdu():
    from harness import mix_dialog_util as mdu
    return mdu


def strip_noactivate(pid):
    """Remove WS_EX_NOACTIVATE from the app's visible top-level windows
    (the launcher demotes the main frame; a freshly shown modal dialog is
    already activatable, so this is a no-op there)."""
    winutil = _winutil()
    n = 0
    for h, p in winutil.enum_windows():
        if p != pid:
            continue
        ex = winutil.user32.GetWindowLongW(h, -20) & 0xFFFFFFFF
        if ex & 0x08000000:
            winutil.user32.SetWindowLongW(h, -20, ex & ~0x08000000)
            n += 1
    return n


def capture_words(hwnd):
    import numpy as np
    winutil = _winutil()
    mdu = _mdu()
    w, h, bgra = winutil.capture_window(hwnd)
    img = np.frombuffer(bgra, np.uint8).reshape(h, w, 4)[:, :, :3]
    return mdu.ocr_words_img(img, scale=3)


def rows_of(words):
    rows = {}
    for w, x, y, ww, hh in words:
        rows.setdefault(round(y / 10), []).append((w, x, y, ww, hh))
    out = []
    for key in sorted(rows):
        toks = sorted(rows[key], key=lambda t: t[1])
        out.append((toks[0][2] + toks[0][4] // 2,
                    " ".join(t[0] for t in toks)))
    return out


def all_children(hwnd):
    winutil = _winutil()
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    kids = []

    def cb(k, _l):
        kids.append(k)
        return True
    winutil.user32.EnumChildWindows(hwnd, CB(cb), 0)
    return [k for k in kids if winutil.user32.IsWindowVisible(k)]


def _focus_of(hwnd):
    winutil = _winutil()
    mdu = _mdu()
    gi = mdu.GUITHREADINFO()
    gi.cbSize = ctypes.sizeof(mdu.GUITHREADINFO)
    tid = winutil.user32.GetWindowThreadProcessId(hwnd, None)
    winutil.user32.GetGUIThreadInfo(tid, ctypes.byref(gi))
    return gi.hwndFocus or 0


def _attach_focus(dlg, target):
    winutil = _winutil()
    u, k = winutil.user32, winutil.kernel32
    fg = u.GetForegroundWindow()
    fg_tid = u.GetWindowThreadProcessId(fg, None) if fg else 0
    our_tid = k.GetCurrentThreadId()
    app_tid = u.GetWindowThreadProcessId(dlg, None)
    att = []
    for t in {fg_tid, app_tid}:
        if t and t != our_tid and u.AttachThreadInput(our_tid, t, True):
            att.append(t)
    u.SetForegroundWindow(dlg)
    u.BringWindowToTop(dlg)
    u.SetFocus(target)
    time.sleep(0.4)
    for t in att:
        u.AttachThreadInput(our_tid, t, False)


def open_dialog(session):
    """Open Material settings via the slot "..." -> Edit menu. Returns hwnd
    or None."""
    import m7_common as m7
    winutil = _winutil()
    from harness import process_panel as pp, topbar_util
    main_hwnd = session.hwnd
    target = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c == "Button" and not t.strip() and 180 <= lx <= 210 \
                and 410 <= ly <= 430:
            target = r
            break
    if not target:
        print(f"{LOG} slot '...' button not found")
        return None
    cx, cy = (target[0] + target[2]) // 2, (target[1] + target[3]) // 2
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.3)
    winutil.real_click_screen(cx, cy)
    time.sleep(1.0)
    menus = topbar_util.wait_menu_popup(session.pid, timeout_s=3.0)
    if not menus:
        print(f"{LOG} slot menu did not open")
        return None
    hwnd = menus[0][4]
    hmenu = topbar_util.menu_hmenu(hwnd)
    if m7.click_menu_row(session, hwnd, hmenu, "Edit") is None:
        print(f"{LOG} menu row Edit not clicked")
        return None
    time.sleep(2.5)
    for h, p in winutil.enum_windows():
        if p != session.pid or h == main_hwnd:
            continue
        if not winutil.user32.IsWindowVisible(h):
            continue
        if winutil.window_title(h).strip().lower() == "material settings":
            print(f"{LOG} dialog open hwnd=0x{h:x}")
            return h
    print(f"{LOG} Material settings dialog not found")
    return None


def click_advanced_right(session, dlg):
    winutil = _winutil()
    for w, x, y, ww, hh in capture_words(dlg):
        if w.strip().lower() == "advanced" and y < 50:
            sx, sy = winutil.client_to_screen(dlg, x + ww + 20,
                                              y + hh // 2)
            print(f"{LOG} click Advanced @({sx},{sy})")
            winutil.real_click_screen(sx, sy)
            time.sleep(1.5)
            return True
    return False


def click_cooling_tab(session, dlg):
    winutil = _winutil()
    for w, x, y, ww, hh in capture_words(dlg):
        if w.strip().lower() == "cooling":
            sx, sy = winutil.client_to_screen(dlg, x + ww // 2, y + hh // 2)
            print(f"{LOG} click Cooling @({sx},{sy})")
            winutil.real_click_screen(sx, sy)
            time.sleep(1.5)
            return True
    return False


def wheel_dialog(dlg, notches=3, delta=-120):
    winutil = _winutil()
    r = winutil.window_rect(dlg)
    cx, cy = (r[0] + r[2]) // 2, r[1] + (r[3] - r[1]) * 2 // 3
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.2)
    for _ in range(notches):
        ev = winutil._INPUT()
        ev.type = 0
        ev.value.dx = 0
        ev.value.dy = 0
        ev.value.mouseData = delta & 0xFFFFFFFF
        ev.value.dwFlags = 0x0800
        winutil.user32.SendInput(1, ctypes.byref(ev),
                                 ctypes.sizeof(winutil._INPUT))
        time.sleep(0.1)
    time.sleep(0.6)


def cooling_rows(dlg):
    return rows_of(capture_words(dlg))


def find_cooling_rows(dlg):
    """Locate the threshold combo and speed edit rows.

    Newer builds wrap the labels over 2-3 OCR rows (e.g. "Overhang cooling
    activation" / "50%" / "threshold"), so matching a single combined row
    fails; anchor the percentage/value row to the nearby label block instead,
    keeping the old single-row path as fallback."""
    rows = cooling_rows(dlg)
    thr_y = spd_y = None
    pct_rows = [(y, txt) for y, txt in rows if "%" in txt]
    label_ys = [y for y, txt in rows if "activation" in txt.lower()]
    if not label_ys:
        label_ys = [y for y, txt in rows
                    if "threshold" in txt.lower() and "cooling" in txt.lower()]
    if label_ys:
        cands = [(y, txt) for y, txt in pct_rows
                 if "for" not in txt.lower()
                 and min(abs(y - ly) for ly in label_ys) <= 24]
        if cands:
            thr_y = min(cands,
                        key=lambda yt: min(abs(yt[0] - ly) for ly in label_ys))[0]
    if thr_y is None:
        for y, txt in rows:
            low = txt.lower()
            if "threshold" in low and "%" in low:
                thr_y = y
                break
    speed_label_ys = [y for y, txt in rows
                      if ("external" in txt.lower()
                          and ("overhang" in txt.lower()
                               or "bridge" in txt.lower()))
                      or "bridges fan speed" in txt.lower()]
    if speed_label_ys:
        lo, hi = min(speed_label_ys) - 16, max(speed_label_ys) + 16
        num_rows = [(y, txt) for y, txt in rows
                    if lo <= y <= hi and re.search(r"\d", txt)
                    and "threshold" not in txt.lower()
                    and "for" not in txt.lower()]
        if num_rows:
            mid = (min(speed_label_ys) + max(speed_label_ys)) / 2
            spd_y = min(num_rows, key=lambda yt: abs(yt[0] - mid))[0]
    if spd_y is None:
        for y, txt in rows:
            low = txt.lower()
            if "100" in low and "%" in low                     and "threshold" not in low and "for" not in low:
                spd_y = y
                break
    return thr_y, spd_y, rows


def show_cooling_values(tag, dlg):
    for y, txt in cooling_rows(dlg):
        low = txt.lower()
        if ("activation" in low or "threshold" in low
                or "fan speed" in low or "external" in low
                or "bridges" in low or "%" in low):
            print(f"{LOG} {tag} y={y} {txt!r}")


def set_threshold_combo(session, dlg, row_y, target="10"):
    winutil = _winutil()
    mdu = _mdu()
    ox, oy = winutil.client_to_screen(dlg, 0, 0)
    cand = None
    for k in all_children(dlg):
        c = winutil.window_class(k)
        if c not in ("ComboBox", "wxWindowNR", "Button"):
            continue
        r = winutil.window_rect(k)
        cy = (r[1] + r[3]) // 2 - oy
        if abs(cy - row_y) <= 20 and 50 <= (r[2] - r[0]) <= 200:
            cand = (r, k, c, winutil.window_title(k))
            print(f"{LOG} combo cand {c!r} t={cand[3]!r} rect={r} cy={cy}")
            if c == "ComboBox":
                break
    if not cand:
        print(f"{LOG} no combo at y={row_y}")
        return False
    r, k, c, txt = cand
    if c == "ComboBox":
        buf = ctypes.create_unicode_buffer(target)
        idx = winutil.user32.SendMessageW(
            k, 0x014C, 0xFFFFFFFF, ctypes.cast(buf, ctypes.c_void_p))
        print(f"{LOG} CB_FINDSTRING {target} -> {idx}")
        if idx < 0:
            return False
        winutil.user32.SendMessageW(k, 0x014E, idx, None)
        parent = winutil.user32.GetParent(k)
        cid = winutil.user32.GetDlgCtrlID(k)
        if parent and cid:
            winutil.user32.SendMessageW(parent, 0x0111,
                                        ((cid & 0xFFFF) << 16) | 1, k)
        time.sleep(0.5)
        return target in str(winutil.window_title(k))
    # custom/painted combo: click, OCR the popup rect, click the target row
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.2)
    winutil.real_click_screen(cx, cy)
    time.sleep(1.0)
    from harness import export_util
    popup = None
    for _ in range(15):
        popup = export_util.wait_popup(session.pid, timeout_s=0.5)
        if popup:
            break
    print(f"{LOG} threshold popup={popup}")
    if not popup:
        return False
    pr = popup[2]
    time.sleep(0.5)
    try:
        from PIL import ImageGrab
        import numpy as np
        shot = ImageGrab.grab(bbox=(pr[0], pr[1], pr[2], pr[3]))
        arr = np.array(shot)[:, :, ::-1].copy()
        words = mdu.ocr_words_img(arr, scale=3)
        print(f"{LOG} popup words="
              f"{[(t, x, y) for t, x, y, ww, wh in words]}")
        for t, x, y, ww, wh in words:
            if t.strip().rstrip("%") == target:
                winutil.real_click_screen(pr[0] + x + ww // 2,
                                          pr[1] + y + wh // 2)
                time.sleep(1.2)
                txt2 = winutil.window_title(k)
                print(f"{LOG} clicked {t!r} -> combo text={txt2!r}")
                if target in str(txt2):
                    return True
    except Exception as ex:
        print(f"{LOG} popup grab/ocr err={ex!r}")
    print(f"{LOG} target {target} not found in popup")
    winutil.user32.keybd_event(0x1B, 0, 0, 0)
    winutil.user32.keybd_event(0x1B, 0, 2, 0)
    return False


def _find_edit_at_row(dlg, row_y):
    winutil = _winutil()
    ox, oy = winutil.client_to_screen(dlg, 0, 0)
    best = None
    for k in all_children(dlg):
        if winutil.window_class(k) != "Edit":
            continue
        r = winutil.window_rect(k)
        cy = (r[1] + r[3]) // 2 - oy
        if abs(cy - row_y) <= 18:
            if best is None or r[0] < best[0][0]:
                best = (r, k)
    return best


def set_speed_edit(session, dlg, row_y, value):
    winutil = _winutil()
    mdu = _mdu()
    best = _find_edit_at_row(dlg, row_y)
    if not best:
        print(f"{LOG} no Edit at y={row_y}")
        return False
    r, h = best
    print(f"{LOG} edit hwnd=0x{h:x} rect={r} before="
          f"{mdu.edit_value(h)!r}")
    # 1) message-level click directly to the Edit gives it keyboard focus
    rw = winutil.window_rect(h)
    cw, ch = rw[2] - rw[0], rw[3] - rw[1]
    lp = ((ch // 2) << 16) | ((cw // 2) & 0xFFFF)
    winutil._send_msg(h, 0x0201, 0x0001, lp)
    winutil._send_msg(h, 0x0202, 0, lp)
    time.sleep(0.5)
    if _focus_of(dlg) != h:
        n = strip_noactivate(session.pid)
        print(f"{LOG} focus={hex(_focus_of(dlg))} != edit; stripped "
              f"NOACTIVATE on {n} top-levels, retry")
        winutil._send_msg(h, 0x0201, 0x0001, lp)
        winutil._send_msg(h, 0x0202, 0, lp)
        time.sleep(0.5)
    if _focus_of(dlg) != h:
        _attach_focus(dlg, h)
    focused = _focus_of(dlg) == h
    print(f"{LOG} edit focus={focused} fg_is_dlg="
          f"{winutil.user32.GetForegroundWindow() == dlg}")
    if not focused:
        return False
    # 2) real keyboard input: select all, delete, unicode-type value
    mdu._send_keys([(0x11, False), (0x41, False), (0x41, True),
                    (0x11, True)])
    time.sleep(0.15)
    mdu._send_keys([(0x2E, False), (0x2E, True)])
    time.sleep(0.2)
    mdu._send_chars(str(value))
    time.sleep(0.4)
    live = mdu.edit_value(h)
    print(f"{LOG} typed live={live!r}")
    # 3) real click on a blank spot inside the dialog: fires KILL_FOCUS,
    #    which commits the wx text value into the filament override
    sx, sy = winutil.client_to_screen(dlg, 700, 420)
    winutil.user32.SetCursorPos(sx, sy)
    time.sleep(0.15)
    winutil.real_click_screen(sx, sy)
    time.sleep(1.0)
    live = mdu.edit_value(h)
    print(f"{LOG} after kill-focus live={live!r}")
    return bool(live and live.strip() == str(value))


def configure_cooling(session, threshold="10", speed="80", keep_open_s=1.5):
    """Open the dialog, set threshold + speed on Advanced > Cooling and
    close it. Returns dict(opened, threshold_ok, speed_ok, rows)."""
    winutil = _winutil()
    dlg = open_dialog(session)
    if not dlg:
        return {"opened": False, "threshold_ok": False, "speed_ok": False}
    try:
        click_advanced_right(session, dlg)
        click_cooling_tab(session, dlg)
        wheel_dialog(dlg, 3, -120)
        show_cooling_values("before", dlg)
        thr_y, spd_y, rows = find_cooling_rows(dlg)
        print(f"{LOG} rows thr_y={thr_y} spd_y={spd_y}")
        thr_ok = set_threshold_combo(session, dlg, thr_y, threshold) \
            if thr_y else False
        time.sleep(1.0)
        spd_ok = set_speed_edit(session, dlg, spd_y, speed) \
            if spd_y else False
        time.sleep(keep_open_s)
        show_cooling_values("after", dlg)
        print(f"{LOG} set ok: threshold={thr_ok} speed={spd_ok}")
        # let the recording capture the final dialog values, then close
        winutil.close_window(dlg)
        time.sleep(1.5)
        return {"opened": True, "threshold_ok": thr_ok, "speed_ok": spd_ok,
                "rows": rows}
    except Exception:
        try:
            winutil.close_window(dlg)
        except Exception:
            pass
        raise
