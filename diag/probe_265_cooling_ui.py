#!/usr/bin/env python3
# probe_265_cooling_ui.py — open slot '...' > Edit > Material settings >
# Cooling, locate the overhang fan fields, set threshold 10% / speed 80%,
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
        r = winutil.window_rect(h)
        if winutil.window_class(h) == "#32770" and \
                (r[2] - r[0]) > 500 and (r[3] - r[1]) > 400:
            return h
    return None


def capture_words(hwnd):
    import numpy as np
    from harness import winutil, mix_dialog_util as mdu
    w, h, bgra = winutil.capture_window(hwnd)
    img = np.frombuffer(bgra, np.uint8).reshape(h, w, 4)[:, :, :3]
    return mdu.ocr_words_img(img, scale=3)


def dialog_edits(hwnd):
    from harness import winutil
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    kids = []
    def cb(k, _l):
        kids.append(k); return True
    winutil.user32.EnumChildWindows(hwnd, CB(cb), 0)
    out = []
    for k in kids:
        if winutil.window_class(k) == "Edit" and \
                winutil.user32.IsWindowVisible(k):
            out.append((winutil.window_rect(k), k))
    return out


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


def click_advanced_toggle(session, dlg):
    from harness import winutil
    words = capture_words(dlg)
    for w, x, y, ww, hh in words:
        if w.strip().lower() == "advanced" and y < 50:
            sx, sy = winutil.client_to_screen(dlg, x + ww + 20,
                                              y + hh // 2)
            print(f"{LOG} click Advanced toggle @({sx},{sy})")
            winutil.real_click_screen(sx, sy)
            time.sleep(1.2)
            return True
    print(f"{LOG} Advanced toggle not found")
    return False


def click_cooling_tab(session, dlg):
    from harness import winutil
    words = capture_words(dlg)
    for w, x, y, ww, hh in words:
        if w.strip().lower() == "cooling":
            sx, sy = winutil.client_to_screen(dlg, x + ww // 2, y + hh // 2)
            print(f"{LOG} click Cooling tab @({sx},{sy})")
            winutil.real_click_screen(sx, sy)
            time.sleep(1.5)
            return True
    print(f"{LOG} Cooling tab not found")
    return False


def set_field(session, dlg, row_key, value):
    from harness import winutil
    words = capture_words(dlg)
    rows = rows_of(words)
    ox, oy = winutil.client_to_screen(dlg, 0, 0)
    target_y = None
    for y, txt in rows:
        low = txt.lower()
        if all(k in low for k in row_key):
            target_y = y
            print(f"{LOG} row {txt!r} y={y}")
            break
    if target_y is None:
        print(f"{LOG} row {row_key} not found; rows={rows}")
        return False
    edits = dialog_edits(dlg)
    best = None
    for er, eh in edits:
        cy = (er[1] + er[3]) // 2 - oy
        if abs(cy - target_y) <= 16:
            if best is None or er[0] < best[0][0]:
                best = (er, eh)
    if not best:
        print(f"{LOG} no edit near y={target_y}; edits="
              f"{[(e[0], e[1]) for e in edits]}")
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
    # commit: press Enter
    from harness import mix_dialog_util as mdu
    mdu._send_keys([(0x0D, False), (0x0D, True)])
    time.sleep(0.5)
    print(f"{LOG} set {row_key} -> {buf.value!r}")
    return True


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
        click_advanced_toggle(session, dlg)
        click_cooling_tab(session, dlg)
        words = capture_words(dlg)
        for y, txt in rows_of(words):
            print(f"{LOG} row y={y} {txt!r}")
        ok1 = set_field(session, dlg,
                        ("overhang", "activation", "threshold"), "10")
        ok2 = set_field(session, dlg,
                        ("external", "bridges", "fan", "speed"), "80")
        print(f"{LOG} set ok: threshold={ok1} speed={ok2}")
        # read back before closing
        for label, key in (("threshold", ("overhang", "activation", "threshold")),
                           ("speed", ("external", "bridges", "fan", "speed"))):
            words = capture_words(dlg)
            rows = rows_of(words)
            print(f"{LOG} after {label}: "
                  f"{[t for y, t in rows if 'overhang' in t.lower() or 'fan' in t.lower()]}")
        winutil.close_window(dlg)
        time.sleep(1.5)
        # reopen to confirm persistence
        dlg2 = open_dialog(session)
        print(f"{LOG} reopen dlg=0x{dlg2:x}" if dlg2 else f"{LOG} reopen failed")
        if dlg2:
            click_advanced_toggle(session, dlg2)
            click_cooling_tab(session, dlg2)
            for label, key in (("threshold", ("overhang", "activation", "threshold")),
                               ("speed", ("external", "bridges", "fan", "speed"))):
                words = capture_words(dlg2)
                rows = rows_of(words)
                print(f"{LOG} reopen {label}: "
                      f"{[t for y, t in rows if 'overhang' in t.lower() or 'fan' in t.lower()]}")
            winutil.close_window(dlg2)
            time.sleep(1.0)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
