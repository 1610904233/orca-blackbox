#!/usr/bin/env python3
# probe_265_cooling_ui.py — open slot '...' > Edit > Material settings,
# switch Advanced ON + Cooling, set overhang threshold 10% / fan speed 80%,
# close, reopen and read back. diag-only.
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


def dialog_edits(hwnd):
    from harness import winutil
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    kids = []
    def cb(k, _l):
        kids.append(k); return True
    winutil.user32.EnumChildWindows(hwnd, CB(cb), 0)
    return [(winutil.window_rect(k), k) for k in kids
            if winutil.window_class(k) == "Edit"
            and winutil.user32.IsWindowVisible(k)]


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


def set_field(session, dlg, pred, value):
    from harness import winutil, mix_dialog_util as mdu
    words = capture_words(dlg)
    rows = rows_of(words)
    ox, oy = winutil.client_to_screen(dlg, 0, 0)
    target_y = None
    for y, txt in rows:
        if pred(txt.lower()):
            target_y = y
            print(f"{LOG} row {txt!r} y={y}")
            break
    if target_y is None:
        print(f"{LOG} pred not found; rows={rows}")
        return False
    edits = dialog_edits(dlg)
    best = None
    for er, eh in edits:
        cy = (er[1] + er[3]) // 2 - oy
        if abs(cy - target_y) <= 18:
            if best is None or er[0] < best[0][0]:
                best = (er, eh)
    if not best:
        print(f"{LOG} no edit near y={target_y}")
        return False
    er, eh = best
    cx, cy = (er[0] + er[2]) // 2, (er[1] + er[3]) // 2
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.2)
    winutil.real_click_screen(cx, cy)
    time.sleep(0.3)
    winutil.select_all(eh)
    winutil.msg_text(eh, str(value))
    time.sleep(0.3)
    buf = ctypes.create_unicode_buffer(64)
    winutil.user32.GetWindowTextW(eh, buf, 64)
    mdu._send_keys([(0x0D, False), (0x0D, True)])
    time.sleep(0.5)
    print(f"{LOG} set -> {buf.value!r}")
    return True


def show_values(tag, dlg):
    for y, txt in rows_of(capture_words(dlg)):
        low = txt.lower()
        if ("activation" in low or "threshold" in low
                or "fan speed" in low or "external" in low
                or "bridges" in low):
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
        show_values("before", dlg)
        ok1 = set_field(
            session, dlg,
            lambda t: "threshold" in t and "%" in t
            and "fan speed" not in t and "layer" not in t, "10")
        wheel_dialog(dlg, 3, -120)
        show_values("scrolled", dlg)
        ok2 = set_field(
            session, dlg,
            lambda t: "fan speed" in t and "%" in t
            and ("external" in t or "bridges" in t), "80")
        print(f"{LOG} set ok: threshold={ok1} speed={ok2}")
        show_values("after", dlg)
        winutil.close_window(dlg)
        time.sleep(1.5)
        dlg2 = open_dialog(session)
        print(f"{LOG} reopen=0x{dlg2:x}" if dlg2 else f"{LOG} reopen failed")
        if dlg2:
            click_cooling_tab(session, dlg2)
            texts = " ".join(t for _y, t in rows_of(capture_words(dlg2))).lower()
            if "activation" not in texts:
                click_advanced_right(session, dlg2)
            show_values("reopen", dlg2)
            winutil.close_window(dlg2)
            time.sleep(1.0)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
