#!/usr/bin/env python3
# import_util.py — 2.5.0 "Import Model" dialog (texture / OBJ multi-color).
#
# 2.5.0 replaces the old per-format import prompts with one two-step dialog:
#   1) Color Simplification (Color Count / Smooth Level / Gap Area -> Next)
#   2) Filament Mapping & Mixing (filament rows / CMYW -> Confirm)
# The final button sits at the bottom-right and changes text Next -> Confirm.
#
# Measured 12-04 on the 2.5.0 fix build: while the dialog is open a full-screen
# `Shell_SystemDim` window (class, another process, WS_EX_LAYERED|WS_EX_TOPMOST)
# sits ABOVE it and swallows every synthetic click, so real and message clicks
# on Next/Confirm did nothing. We hide that overlay right before clicking; the
# dialog then responds normally (verified: OBJ imports, object info appears).
import time

from . import export_util, winutil

IMPORT_DIALOG_TITLE = "import model"
DIM_CLASS = "Shell_SystemDim"


def find_import_dialog(session, timeout_s: float = 0.0):
    """The visible native 'Import Model' #32770 of the app, or None."""
    deadline = time.monotonic() + timeout_s
    while True:
        for hwnd, pid in winutil.enum_windows():
            if pid != session.pid:
                continue
            try:
                if not winutil.user32.IsWindowVisible(hwnd):
                    continue
                if (winutil.window_class(hwnd) == "#32770"
                        and IMPORT_DIALOG_TITLE
                        in (winutil.window_title(hwnd) or "").lower()):
                    return hwnd
            except Exception:
                continue
        if time.monotonic() >= deadline:
            return None
        time.sleep(0.3)


def hide_dim_overlays() -> int:
    """Hide every visible Shell_SystemDim overlay (input blocker), returns n.

    It is NOT the app's window (different pid, layered + topmost, covers the
    whole screen); making the dialog topmost does not lift it above this
    overlay, so hiding is the only reliable route for synthetic input."""
    n = 0
    for hwnd, _pid in winutil.enum_windows():
        try:
            if (winutil.window_class(hwnd) == DIM_CLASS
                    and winutil.user32.IsWindowVisible(hwnd)):
                winutil.user32.ShowWindow(hwnd, 0)  # SW_HIDE
                n += 1
        except Exception:
            pass
    return n


def _bottom_right_button(dlg):
    """(label, rect, hwnd) of the rightmost bottom-bar button (Next/Confirm).

    The same control carries Next on step 1 and Confirm on step 2. Hidden
    step labels ('Confirm'/'Previous Step'/'Reset') live at x~573 and are
    deliberately excluded; Skip Matching sits at x~1002, left of this one."""
    best = None
    for t, r, h in export_util._children_texts(dlg):
        txt = (t or "").strip()
        if not txt:
            continue
        if r[0] > 1100 and r[1] > 820:
            if best is None or r[0] > best[1][0]:
                best = (txt, r, h)
    return best


def accept_import_dialog(session, timeout_s: float = 4.0,
                         hold_ms: int = 120,
                         close_timeout_s: float = 20.0) -> bool:
    """Complete the 2.5.0 Import Model dialog (Next -> Confirm).

    Returns False when no dialog appears within timeout_s (legacy formats /
    2.4.2 flows) or when it could not be closed. Callers on 2.5.0 should
    treat False as "no color-conversion dialog" only if the model itself
    also fails to arrive."""
    dlg = find_import_dialog(session, timeout_s=timeout_s)
    if dlg is None:
        return False
    print(f"[import_util] Import Model dialog {dlg:#x}")
    deadline = time.monotonic() + close_timeout_s
    for attempt in range(1, 4):
        hidden = hide_dim_overlays()
        if hidden:
            print(f"[import_util] hid Shell_SystemDim x{hidden}")
        btn = _bottom_right_button(dlg)
        if btn is None:
            print("[import_util] no bottom-right button on Import Model")
            return False
        label, rect, _h = btn
        x, y = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
        print(f"[import_util] click {label!r} at ({x},{y}) attempt={attempt}")
        winutil.real_click_screen(x, y, hold_ms=hold_ms)
        time.sleep(1.2)
        dlg = find_import_dialog(session)
        if dlg is None:
            print("[import_util] Import Model dialog closed")
            return True
        print(f"[import_util] still open; right button="
              f"{_bottom_right_button(dlg)}")
        if time.monotonic() >= deadline:
            break
    return find_import_dialog(session) is None
