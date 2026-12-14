#!/usr/bin/env python3
# probe_265_cooling_ui.py — Material settings > Advanced + Cooling:
# threshold is an enum combo (50% -> 10%), fan speed is an Edit (100 -> 80).
# diag-only; closes, reopens, reads back.
import ctypes
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe265cool]"


def open_dialog(session):
    import m7_common as m7
    from harness import process_panel as pp, winutil, topbar_util
    main_hwnd = session.hwnd
    target = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c == "Button" and not t.strip() and 180 <= lx <= 210 \
                and 410 <= ly <= 430:
            target = r
            break
    if not target:
        return None
    cx, cy = (target[0] + target[2]) // 2, (target[1] + target[3]) // 2
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.3)
    winutil.real_click_screen(cx, cy)
    time.sleep(1.0)
    menus = topbar_util.wait_menu_popup(session.pid, timeout_s=3.0)
    if not menus:
        return None
    hwnd = menus[0][4]
    hmenu = topbar_util.menu_hmenu(hwnd)
    if m7.click_menu_row(session, hwnd, hmenu, "Edit") is None:
        return None
    time.sleep(2.5)
    for h, p in winutil.enum_windows():
        if p != session.pid or h == main_hwnd:
            continue
        if not winutil.user32.IsWindowVisible(h):
            continue
        if winutil.window_title(h).strip().lower() == "material settings":
            return h
    return None


def capture_words(hwnd):
    import numpy as np
    from harness import winutil, mix_dialog_util as mdu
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
    from harness import winutil
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    kids = []
    def cb(k, _l):
        kids.append(k); return True
    winutil.user32.EnumChildWindows(hwnd, CB(cb), 0)
    return [k for k in kids if winutil.user32.IsWindowVisible(k)]


def click_advanced_right(session, dlg):
    from harness import winutil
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
    from harness import winutil
    for w, x, y, ww, hh in capture_words(dlg):
        if w.strip().lower() == "cooling":
            sx, sy = winutil.client_to_screen(dlg, x + ww // 2, y + hh // 2)
            print(f"{LOG} click Cooling @({sx},{sy})")
            winutil.real_click_screen(sx, sy)
            time.sleep(1.5)
            return True
    return False


def wheel_dialog(dlg, notches=3, delta=-120):
    from harness import winutil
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


def dump_area(dlg, tag, y0=280, y1=430):
    from harness import winutil
    ox, oy = winutil.client_to_screen(dlg, 0, 0)
    for k in all_children(dlg):
        c = winutil.window_class(k)
        t = winutil.window_title(k)
        r = winutil.window_rect(k)
        ly = (r[1] + r[3]) // 2 - oy
        if y0 <= ly <= y1 and c in ("Edit", "ComboBox", "wxWindowNR",
                                    "Button"):
            print(f"{LOG} {tag} ctrl {c!r} t={t!r} rect={r} cy={ly}")


def set_edit_near(dlg, row_y, value):
    from harness import winutil, mix_dialog_util as mdu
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
    if not best:
        print(f"{LOG} no edit at y={row_y}")
        return False
    r, h = best
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    winutil.force_set_foreground(dlg)
    time.sleep(0.3)
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.2)
    winutil.real_click_screen(cx, cy)
    time.sleep(0.5)
    VK_CONTROL, VK_A, VK_DELETE, VK_RETURN = 0x11, 0x41, 0x2E, 0x0D
    mdu._send_keys([(VK_CONTROL, False), (VK_A, False), (VK_A, True),
                    (VK_CONTROL, True)])
    time.sleep(0.15)
    mdu._send_keys([(VK_DELETE, False), (VK_DELETE, True)])
    time.sleep(0.2)
    mdu._send_chars(str(value))
    time.sleep(0.3)
    mdu._send_keys([(VK_RETURN, False), (VK_RETURN, True)])
    time.sleep(0.6)
    live = mdu.edit_value(h)
    print(f"{LOG} edit -> {live!r}")
    return bool(live and live.strip().startswith(str(value)))


def set_threshold_combo(session, dlg, row_y, target="10"):
    import numpy as np
    from harness import winutil, mix_dialog_util as mdu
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
        print(f"{LOG} no combo lower at y={row_y}")
        return False
    r, k, c, txt = cand
    if c == "ComboBox":
        buf = ctypes.create_unicode_buffer(target)
        idx = winutil.user32.SendMessageW(
            k, 0x014C, 0xFFFFFFFF, ctypes.cast(buf, ctypes.c_void_p))  # CB_FINDSTRING
        print(f"{LOG} CB_FINDSTRING {target} -> {idx}")
        if idx < 0:
            return False
        winutil.user32.SendMessageW(k, 0x014E, idx, None)  # CB_SETCURSEL
        parent = winutil.user32.GetParent(k)
        cid = winutil.user32.GetDlgCtrlID(k)
        if parent and cid:
            winutil.user32.SendMessageW(parent, 0x0111,
                                        ((cid & 0xFFFF) << 16) | 1, k)
        time.sleep(0.5)
        return True
    # custom/painted combo: click, OCR popup, click the target row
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
        print(f"{LOG} screen popup words="
              f"{[(t, x, y) for t, x, y, ww, wh in words]}")
        for t, x, y, ww, wh in words:
            if t.strip().rstrip("%") == target:
                winutil.real_click_screen(pr[0] + x + ww // 2,
                                          pr[1] + y + wh // 2)
                time.sleep(0.8)
                txt2 = winutil.window_title(k)
                print(f"{LOG} clicked {t!r} -> combo text={txt2!r}")
                if target in str(txt2):
                    return True
    except Exception as ex:
        print(f"{LOG} screen grab/ocr err={ex!r}")
    print(f"{LOG} target {target} not found in popup")
    winutil.user32.keybd_event(0x1B, 0, 0, 0)
    winutil.user32.keybd_event(0x1B, 0, 2, 0)
    return False


def show_values(tag, dlg):
    for y, txt in rows_of(capture_words(dlg)):
        low = txt.lower()
        if ("activation" in low or "threshold" in low
                or "fan speed" in low or "external" in low
                or "bridges" in low or "%" in low):
            print(f"{LOG} {tag} y={y} {txt!r}")


def main() -> int:
    import argparse

    import m7_common as m7
    from harness import winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        dlg = open_dialog(session)
        print(f"{LOG} dlg=0x{dlg:x}" if dlg else f"{LOG} no dialog")
        if not dlg:
            return 1
        click_advanced_right(session, dlg)
        click_cooling_tab(session, dlg)
        wheel_dialog(dlg, 3, -120)
        show_values("scrolled", dlg)
        dump_area(dlg, "area")
        # threshold row: value row with 50%
        thr_y = None
        for y, txt in rows_of(capture_words(dlg)):
            low = txt.lower()
            if "threshold" in low and "%" in low:
                thr_y = y
                break
        spd_y = None
        for y, txt in rows_of(capture_words(dlg)):
            low = txt.lower()
            if "%" in low and "100" in low and "threshold" not in low                     and "for" not in low:
                spd_y = y
                break
        print(f"{LOG} thr_y={thr_y} spd_y={spd_y}")
        ok1 = set_threshold_combo(session, dlg, thr_y, "10") if thr_y else False
        ok2 = set_edit_near(dlg, spd_y, 80) if spd_y else False
        print(f"{LOG} set ok: thr={ok1} spd={ok2}")
        show_values("after", dlg)
        winutil.close_window(dlg)
        time.sleep(1.5)
        dlg2 = open_dialog(session)
        print(f"{LOG} reopen=0x{dlg2:x}" if dlg2 else f"{LOG} reopen failed")
        if dlg2:
            click_cooling_tab(session, dlg2)
            texts = " ".join(t for _y, t in
                             rows_of(capture_words(dlg2))).lower()
            if "activation" not in texts:
                click_advanced_right(session, dlg2)
            wheel_dialog(dlg2, 3, -120)
            show_values("reopen", dlg2)
            winutil.close_window(dlg2)
            time.sleep(1.0)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
