#!/usr/bin/env python3
# probe_243_export_bundle3.py — try the "Filament presets(.zip)" export option:
# it should open a save-file dialog and write a zip of the user filament presets.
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

LOG = "[probe237c]"
OUT = HERE / "artifacts" / "probe237_filament.zip"
OUT_DIR = HERE / "artifacts" / "probe237_dir"


def main() -> int:
    import argparse

    import m7_common as m7
    from harness import export_util, topbar_util, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        time.sleep(2.0)
        menu = topbar_util.open_file_menu(session)
        if not menu:
            return 1
        mrect, mhwnd, mhmenu = menu
        items = m7.list_menu(mhmenu)
        idx = topbar_util.find_item(mhmenu, "export")
        topbar_util.hover_row(mrect, len(items), idx)
        sub = topbar_util.wait_submenu(session.pid, {mhwnd}, timeout_s=5.0)
        if not sub:
            return 1
        srect, shmenu = sub[0], sub[2]
        sub_items = m7.list_menu(shmenu)
        row = next((i for i, l in sub_items
                    if "preset" in l.lower() or "bundle" in l.lower()), None)
        cx = (srect[0] + srect[2]) // 2
        dlg = None
        for yy in topbar_util.submenu_row_candidates(srect, len(sub_items), row):
            winutil.user32.SetCursorPos(cx, yy)
            time.sleep(0.2)
            winutil.real_click_screen(cx, yy)
            time.sleep(1.5)
            for cls, title, _r, hwnd in m7._visible_toplevels(session.pid):
                if cls == "#32770" and "preset bundle" in (title or "").lower():
                    dlg = hwnd
                    break
            if dlg:
                break
        print(f"{LOG} bundle dialog={dlg}")
        if not dlg:
            return 1
        # Filament presets(.zip) radio: (903,591)-(921,609)
        winutil.real_click_screen(912, 600)
        time.sleep(1.0)
        print(f"{LOG} children after radio:")
        for text, rr, ch in export_util._children_texts(dlg):
            print(f"{LOG}   {text!r} {winutil.window_class(ch)!r} {rr}")
        # select the preset group for this export type (y=712..730 row)
        winutil.real_click_screen(797, 721)
        time.sleep(0.8)
        print(f"{LOG} children after check:")
        for text, rr, ch in export_util._children_texts(dlg):
            print(f"{LOG}   {text!r} {winutil.window_class(ch)!r} {rr}")
        ok_btn = None
        for text, rr, _ch in export_util._children_texts(dlg):
            if (text or "").strip().lower() == "ok":
                ok_btn = rr
                break
        print(f"{LOG} OK rect={ok_btn}")
        if not ok_btn:
            return 1
        winutil.real_click_screen((ok_btn[0] + ok_btn[2]) // 2,
                                  (ok_btn[1] + ok_btn[3]) // 2)
        time.sleep(2.0)
        tops = list(m7._visible_toplevels(session.pid))
        print(f"{LOG} tops after OK: {[(c, t, r) for c, t, r, _h in tops]}")
        folder = next((x for x in tops
                       if x[0] == "#32770"
                       and "choose a directory" in (x[1] or "").lower()), None)
        if folder is not None:
            print(f"{LOG} folder dialog={folder[1]!r} {folder[3]:#x}")
            for text, rr, ch in export_util._children_texts(folder[3]):
                print(f"{LOG}   FOLDER_CHILD {text!r} "
                      f"{winutil.window_class(ch)!r} {rr}")
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            edit = export_util.find_edit(folder[3])
            print(f"{LOG} folder edit={edit}")
            if edit:
                winutil.select_all(edit)
                winutil.msg_text(edit, str(OUT_DIR))
                ctypes.WinDLL("user32").SendMessageW(folder[3], 0x0111, 1, 0)
                time.sleep(3.5)
            print(f"{LOG} dir files={[p.name for p in OUT_DIR.glob('*')]}")
            # do not leave the modal picker open for session.close()
            if any(x[3] == folder[3] for x in m7._visible_toplevels(session.pid)):
                winutil.user32.PostMessageW(folder[3], 0x0010, 0, 0)
            return 0
        dlg2 = None
        for cls, title, _r, hwnd in tops:
            if hwnd in (session.hwnd, dlg):
                continue
            print(f"{LOG} TOP {cls!r} {title!r} {_r} {hwnd:#x}")
            for text, rr, ch in export_util._children_texts(hwnd):
                print(f"{LOG}   CHILD {text!r} "
                      f"{winutil.window_class(ch)!r} {rr}")
            if cls == "#32770" and export_util.find_edit(hwnd) is not None:
                dlg2 = (cls, title, hwnd)
        if not dlg2:
            print(f"{LOG} no save dialog")
            return 1
        print(f"{LOG} save dialog={dlg2[1]!r}")
        edit = export_util.find_edit(dlg2[2])
        winutil.select_all(edit)
        winutil.msg_text(edit, str(OUT))
        ctypes.WinDLL("user32").SendMessageW(dlg2[2], 0x0111, 1, 0)
        ok = export_util.wait_file(OUT, timeout_s=30.0)
        print(f"{LOG} exported={ok} size={OUT.stat().st_size if OUT.exists() else 0}")
        if OUT.exists():
            try:
                with zipfile.ZipFile(OUT) as z:
                    print(f"{LOG} zip entries={z.namelist()}")
                    for n in z.namelist():
                        if n.endswith(".json"):
                            print(f"{LOG} {n}: {z.read(n)[:200]!r}")
            except Exception as exc:                       # noqa: BLE001
                print(f"{LOG} zip error {exc!r}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
