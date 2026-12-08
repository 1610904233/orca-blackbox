#!/usr/bin/env python3
# probe_243_export_bundle2.py — continue: pick Filament bundle, OK, dump the
# save dialog, write the bundle, list its zip contents. Not a baseline case.
import ctypes
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe237b]"
OUT = HERE / "artifacts" / "probe237_bundle.orca_filament"


def open_bundle_dialog(session):
    import m7_common as m7
    from harness import topbar_util, winutil

    menu = topbar_util.open_file_menu(session)
    if not menu:
        return None
    mrect, mhwnd, mhmenu = menu
    items = m7.list_menu(mhmenu)
    idx = topbar_util.find_item(mhmenu, "export")
    topbar_util.hover_row(mrect, len(items), idx)
    sub = topbar_util.wait_submenu(session.pid, {mhwnd}, timeout_s=5.0)
    if not sub:
        return None
    srect, shmenu = sub[0], sub[2]
    sub_items = m7.list_menu(shmenu)
    row = next((i for i, l in sub_items
                if "preset" in l.lower() or "bundle" in l.lower()), None)
    if row is None:
        return None
    cx = (srect[0] + srect[2]) // 2
    for yy in topbar_util.submenu_row_candidates(srect, len(sub_items), row):
        winutil.user32.SetCursorPos(cx, yy)
        time.sleep(0.2)
        winutil.real_click_screen(cx, yy)
        time.sleep(1.5)
        for cls, title, _r, hwnd in m7._visible_toplevels(session.pid):
            if cls == "#32770" and "preset bundle" in (title or "").lower():
                return hwnd
    return None


def main() -> int:
    import argparse

    import cv2
    import numpy as np

    import m7_common as m7
    from harness import export_util, mix_dialog_util as mdu, winutil
    from m3_common import add_common_args, boot_session

    def snap(hwnd, name):
        try:
            w, h, bgra = winutil.capture_window(hwnd)
            img = np.frombuffer(bgra, np.uint8).reshape(h, w, 4)[:, :, :3]
            p = HERE / "artifacts" / name
            cv2.imwrite(str(p), img)
            print(f"{LOG} snap {p} {w}x{h}")
        except Exception as exc:                           # noqa: BLE001
            print(f"{LOG} snap error {exc!r}")

    def words_of(hwnd):
        try:
            w, h, bgra = winutil.capture_window(hwnd)
            img = np.frombuffer(bgra, np.uint8).reshape(h, w, 4)[:, :, :3]
            ws = mdu.ocr_words_img(img, scale=3)
            return " ".join(x[0] for x in ws)
        except Exception:                                  # noqa: BLE001
            return ""

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        time.sleep(2.0)
        dlg = open_bundle_dialog(session)
        print(f"{LOG} bundle dialog={dlg}")
        if not dlg:
            return 1
        # Filament bundle radio: child rect (903,506)-(921,524)
        winutil.real_click_screen(912, 515)
        time.sleep(1.0)
        snap(dlg, "probe237_bundle_after_radio.png")
        for text, rr, ch in export_util._children_texts(dlg):
            print(f"{LOG}   RADIO_CHILD {text!r} "
                  f"{winutil.window_class(ch)!r} {rr}")
        # The bundle dialog lists selectable presets; without a checked row OK
        # only raises an Info prompt. Check the visible preset row first.
        winutil.real_click_screen(797, 710)
        time.sleep(0.8)
        snap(dlg, "probe237_bundle_after_check.png")
        for text, rr, ch in export_util._children_texts(dlg):
            print(f"{LOG}   CHECK_CHILD {text!r} "
                  f"{winutil.window_class(ch)!r} {rr}")
        # Selecting a type RESIZES the dialog and moves OK/Cancel; re-read
        # the current button rect instead of reusing the pre-click coords.
        ok_btn = None
        for text, rr, _ch in export_util._children_texts(dlg):
            if (text or "").strip().lower() == "ok":
                ok_btn = rr
                break
        print(f"{LOG} OK rect after radio={ok_btn}")
        if ok_btn is None:
            return 1
        winutil.real_click_screen((ok_btn[0] + ok_btn[2]) // 2,
                                  (ok_btn[1] + ok_btn[3]) // 2)
        time.sleep(2.0)
        tops = list(m7._visible_toplevels(session.pid))
        print(f"{LOG} tops after OK: {[(c, t, r) for c, t, r, _h in tops]}")
        for cls, title, rect, hwnd in tops:
            if cls == "#32770" and "info" in (title or "").lower():
                snap(hwnd, "probe237_info.png")
                print(f"{LOG} info words={words_of(hwnd)!r}")
                for text, rr, ch in export_util._children_texts(hwnd):
                    print(f"{LOG}   INFO_CHILD {text!r} "
                          f"{winutil.window_class(ch)!r} {rr}")
                    if (text or "").strip().lower() == "yes":
                        winutil.real_click_screen((rr[0] + rr[2]) // 2,
                                                  (rr[1] + rr[3]) // 2)
                        print(f"{LOG} clicked Yes")
                        break
                time.sleep(1.5)
        save = None
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            for cls, title, _r, hwnd in m7._visible_toplevels(session.pid):
                if hwnd == session.hwnd or hwnd == dlg or cls != "#32770":
                    continue
                if export_util.find_edit(hwnd) is not None:
                    save = (cls, title, hwnd)
                    break
            if save:
                break
            time.sleep(0.5)
        print(f"{LOG} save dialog={save}")
        if not save:
            for cls, title, rect, hwnd in m7._visible_toplevels(session.pid):
                print(f"{LOG} TOP {cls!r} {title!r} {rect} {hwnd:#x}")
                for text, rr, ch in export_util._children_texts(hwnd):
                    print(f"{LOG}   CHILD {text!r} {winutil.window_class(ch)!r} {rr}")
            return 1
        edit = export_util.find_edit(save[2])
        winutil.select_all(edit)
        winutil.msg_text(edit, str(OUT))
        ctypes.WinDLL("user32").SendMessageW(save[2], 0x0111, 1, 0)
        ok = export_util.wait_file(OUT, timeout_s=30.0)
        print(f"{LOG} exported={ok} exists={OUT.exists()} "
              f"size={OUT.stat().st_size if OUT.exists() else 0}")
        if OUT.exists():
            try:
                with zipfile.ZipFile(OUT) as z:
                    names = z.namelist()
                    print(f"{LOG} zip entries={len(names)}")
                    for n in names[:20]:
                        print(f"{LOG}   {n}")
                    for n in names:
                        if n.endswith(".json") and "bundle_structure" not in n:
                            raw = z.read(n)
                            print(f"{LOG}   json {n} bytes={len(raw)}")
                            print(f"{LOG}     {raw[:300]!r}")
            except Exception as exc:                       # noqa: BLE001
                print(f"{LOG} zip error {exc!r}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
