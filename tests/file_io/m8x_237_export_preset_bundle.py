#!/usr/bin/env python3
# m8x_237_export_preset_bundle.py — 飞书基线 #237（文件导入导出, P1）
# feishu: baseline#237
# 行文: 导出所选预设为配置包(.zip) -> 文件→导入→导入配置... -> 参数还原一致
# 预期: 生成配置包文件；重新导入后预设参数与导出前一致
#
# 两段会话（app 退出时会把用户预设写回，必须在关闭后删除）：
#   s1 导出 Filament presets.zip -> 关闭
#   删除 user/default/filament 下的 3 个 seed 预设 + user_backup*
#   s2 fresh=False 启动（不重新 seed 用户预设）-> 确认预设缺失 -> 导入 zip
#   -> 3 个预设与参数还原
# 两段录屏合并为：
#   artifacts/shots/m8x_237_export_preset_bundle/
#   m8x_237_export_preset_bundle_run.mp4
import ctypes
import json
import shutil
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x237]"
ART = HERE / "artifacts"
OUT_DIR = ART / "m8x_237_export"
EXPECTED = {
    "Snapmaker PLA SnapSpeed @U1 - FLOW-TEST": ["40", "40"],
    "Snapmaker PLA SnapSpeed @U1 - HF-TEST": ["20", "30"],
    "Snapmaker PLA SnapSpeed @U1 - STD-TEST": ["30", "40"],
}
PROCESS_EXPECTED = {
    "0.20mm Standard @Snapmaker U1 (0.4 nozzle) - HF-TEST": ["50", "60"],
    "0.20mm Standard @Snapmaker U1 (0.4 nozzle) - STD-TEST": ["60", "50"],
    "0.24mm Standard @Snapmaker U1 (0.4 nozzle) - FLOW-TEST": ["60"],
}
MACHINE_NAME = "m8x_237_printer"
MACHINE_HEIGHT = "270.06"


def user_presets(datadir: Path):
    """Only the user preset directory (system presets are hundreds of files
    and would mask a missing user preset)."""
    out = {}
    d = datadir / "user" / "default" / "filament"
    if not d.exists():
        return out
    for p in d.glob("*.json"):
        try:
            data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            continue
        if data.get("name"):
            out[data["name"]] = (data, p)
    return out


def user_process_presets(datadir: Path):
    out = {}
    d = datadir / "user" / "default" / "process"
    if not d.exists():
        return out
    for p in d.glob("*.json"):
        try:
            data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            continue
        if data.get("name"):
            out[data["name"]] = (data, p)
    return out


def user_machine_presets(datadir: Path):
    out = {}
    d = datadir / "user" / "default" / "machine"
    if not d.exists():
        return out
    for p in d.glob("*.json"):
        try:
            data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            continue
        if data.get("name"):
            out[data["name"]] = (data, p)
    return out


def delete_user_presets(datadir: Path):
    d = datadir / "user" / "default" / "filament"
    removed = []
    for name in EXPECTED:
        for ext in (".json", ".info"):
            p = d / (name + ext)
            try:
                if p.exists():
                    p.unlink()
                    removed.append(p.name)
            except OSError as exc:
                print(f"{LOG} remove {p} failed: {exc!r}")
    dp = datadir / "user" / "default" / "process"
    for name in PROCESS_EXPECTED:
        for ext in (".json", ".info"):
            p = dp / (name + ext)
            try:
                if p.exists():
                    p.unlink()
                    removed.append(p.name)
            except OSError as exc:
                print(f"{LOG} remove {p} failed: {exc!r}")
    dm = datadir / "user" / "default" / "machine"
    for name in (MACHINE_NAME,):
        for ext in (".json", ".info"):
            p = dm / (name + ext)
            try:
                if p.exists():
                    p.unlink()
                    removed.append(p.name)
            except OSError as exc:
                print(f"{LOG} remove {p} failed: {exc!r}")
    # The app keeps a version-upgrade backup; restore-on-start would undo the
    # deletion if it survives.
    for b in datadir.glob("user_backup*"):
        shutil.rmtree(b, ignore_errors=True)
        print(f"{LOG} removed backup dir {b}")
    return removed


def patch_archiver(tag: str):
    from harness import shot_archive
    orig = getattr(shot_archive, "_orig_start", shot_archive.start_archiver)
    shot_archive._orig_start = orig

    def named(session, name, interval=3.0, out_root=None):
        return orig(session, f"{name}_{tag}", interval=interval,
                    out_root=out_root)

    shot_archive.start_archiver = named


def merge_videos(stem: str):
    """Concat the two session mp4s into the case's single recording."""
    import cv2
    base = ART / "shots"
    paths = [base / f"{stem}_s1" / f"{stem}_s1_run.mp4",
             base / f"{stem}_s2" / f"{stem}_s2_run.mp4"]
    out_dir = base / stem
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{stem}_run.mp4"
    writer = None
    frames = 0
    for p in paths:
        if not p.exists():
            continue
        cap = cv2.VideoCapture(str(p))
        if not cap.isOpened():
            continue
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if writer is None:
                h, w = frame.shape[:2]
                writer = cv2.VideoWriter(
                    str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), 5.0,
                    (w, h))
            writer.write(frame)
            frames += 1
        cap.release()
    if writer is not None:
        writer.release()
    print(f"{LOG} merged video {out_path} frames={frames}")
    return out_path if out_path.exists() and out_path.stat().st_size > 0 \
        else None


def open_export_dialog(session):
    import m7_common as m7
    from harness import topbar_util, winutil

    menu = topbar_util.open_file_menu(session)
    if not menu:
        return None
    mrect, mhwnd, mhmenu = menu
    items = m7.list_menu(mhmenu)
    idx = topbar_util.find_item(mhmenu, "export")
    if idx is None:
        m7.dismiss_menus(session)
        return None
    topbar_util.hover_row(mrect, len(items), idx)
    sub = topbar_util.wait_submenu(session.pid, {mhwnd}, timeout_s=5.0)
    if not sub:
        m7.dismiss_menus(session)
        return None
    srect, shmenu = sub[0], sub[2]
    sub_items = m7.list_menu(shmenu)
    row = next((i for i, l in sub_items
                if "preset" in l.lower() or "bundle" in l.lower()), None)
    if row is None:
        m7.dismiss_menus(session)
        return None
    cx = (srect[0] + srect[2]) // 2
    for yy in topbar_util.submenu_row_candidates(srect, len(sub_items), row):
        winutil.user32.SetCursorPos(cx, yy)
        time.sleep(0.2)
        winutil.real_click_screen(cx, yy)
        time.sleep(1.2)
        for cls, title, _r, hwnd in m7._visible_toplevels(session.pid):
            if cls == "#32770" and "preset bundle" in (title or "").lower():
                return hwnd
    return None


def export_filament_zip(session, out_dir: Path,
                        type_label="Filament presets(.zip)",
                        select_all=True):
    import m7_common as m7
    from harness import export_util, winutil

    out_dir.mkdir(parents=True, exist_ok=True)
    before = {p.name for p in out_dir.glob("*") if p.is_file()}
    before_art = {p.name for p in ART.glob("*") if p.is_file()}
    t0 = time.time()
    debug_path = ART / "m8x_237_debug.txt"
    debug_path.write_text("", encoding="utf-8")

    def dlog(msg):
        with open(debug_path, "a", encoding="utf-8") as f:
            f.write(str(msg) + "\n")

    dlog(f"start out_dir={out_dir}")
    dlg = open_export_dialog(session)
    if not dlg:
        dlog("no export dialog")
        return False, None, []
    dlog(f"dialog={dlg:#x}")

    kids = export_util._children_texts(dlg)
    names = [t for t, _r, _h in kids if t]
    dlog(f"dialog texts={names}")
    label = next(((t, r) for t, r, _h in kids
                  if type_label.lower() in (t or "").lower()), None)
    if label is None:
        dlog(f"{type_label} label missing")
        return False, None, names
    lr = label[1]
    dlog(f"label={label[0]!r} rect={lr}")
    winutil.real_click_screen(lr[0] - 14, (lr[1] + lr[3]) // 2)
    time.sleep(1.0)
    kids = export_util._children_texts(dlg)
    # Every preset row carries an owner-drawn checkbox (~18px) below the
    # radio block. Select all of them (filament/process) or just the first
    # (printer) to keep the export small.
    boxes = [r for t, r, h in kids
             if winutil.window_class(h) == "Button"
             and 15 <= (r[2] - r[0]) <= 22 and r[1] >= 700]
    dlog(f"preset checkboxes={boxes}")
    for r in (boxes if select_all else boxes[:1]):
        winutil.real_click_screen((r[0] + r[2]) // 2,
                                  (r[1] + r[3]) // 2)
        time.sleep(0.5)
    kids = export_util._children_texts(dlg)
    okb = next((r for t, r, _h in kids if (t or "").strip().lower() == "ok"),
               None)
    if okb is None:
        dlog("OK button missing")
        return False, None, names
    dlog(f"OK rect={okb}")
    winutil.real_click_screen((okb[0] + okb[2]) // 2, (okb[1] + okb[3]) // 2)
    time.sleep(1.5)

    for cls, title, _r, hwnd in m7._visible_toplevels(session.pid):
        if cls == "#32770" and "info" in (title or "").lower():
            for text, rr, ch in export_util._children_texts(hwnd):
                if (text or "").strip().lower() == "yes":
                    winutil.real_click_screen((rr[0] + rr[2]) // 2,
                                              (rr[1] + rr[3]) // 2)
                    time.sleep(1.0)
                    break
    dlog("info prompt handled (if any)")

    folder = None
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        for cls, title, _r, hwnd in m7._visible_toplevels(session.pid):
            if cls == "#32770" and "choose a directory" in (title or "").lower():
                folder = hwnd
                break
        if folder:
            break
        time.sleep(0.5)
    if not folder:
        dlog("no Choose a directory dialog")
        return False, None, names
    dlog(f"folder dialog={folder:#x}")

    finfo = None
    for _ in range(10):
        finfo = next(((r, h) for c, t, r, h
                      in m7._visible_toplevels(session.pid)
                      if c == "#32770"
                      and "choose a directory" in (t or "").lower()), None)
        if finfo:
            break
        time.sleep(0.2)
    if not finfo:
        (ART / "m8x_237_debug.txt").write_text(
            "folder dialog vanished before geometry\n", encoding="utf-8")
        return False, None, names
    rect, folder = finfo
    dl, dt, dr, db = rect
    # Measured relative geometry of the standard "Choose a directory" picker:
    # address bar centre (41.6%, 10.7%), Select Folder centre (81.1%, 93.0%).
    ax = dl + int((dr - dl) * 0.416)
    ay = dt + int((db - dt) * 0.107)
    sx = dl + int((dr - dl) * 0.811)
    sy = dt + int((db - dt) * 0.930)
    dbg = [f"folder={folder:#x} rect={rect} addr=({ax},{ay}) "
           f"select=({sx},{sy})"]
    # Ctrl+L focuses the address bar in the standard IFileDialog; paste the
    # target directory, Enter to navigate, then Select Folder. The click-only
    # path is kept as a fallback for dialogs where Ctrl+L is a no-op.
    def _combo(vk):
        winutil.user32.keybd_event(0x11, 0, 0, 0)
        time.sleep(0.05)
        winutil.user32.keybd_event(vk, 0, 0, 0)
        time.sleep(0.05)
        winutil.user32.keybd_event(vk, 0, 2, 0)
        time.sleep(0.05)
        winutil.user32.keybd_event(0x11, 0, 2, 0)
        time.sleep(0.2)

    def _navigate_via_address():
        _combo(0x4C)   # Ctrl+L
        time.sleep(0.4)
        _combo(0x41)   # Ctrl+A
        winutil.set_clipboard_text(str(out_dir))
        _combo(0x56)   # Ctrl+V
        time.sleep(0.3)
        winutil.user32.keybd_event(0x0D, 0, 0, 0)
        time.sleep(0.08)
        winutil.user32.keybd_event(0x0D, 0, 2, 0)
        time.sleep(1.8)

    def _poll_new(seconds):
        end = time.monotonic() + seconds
        found = None
        while time.monotonic() < end:
            cands = []
            for d, before_set in ((out_dir, before), (ART, before_art)):
                cands += [p2 for p2 in d.glob("*")
                          if p2.is_file()
                          and p2.suffix.lower() in (
                              ".zip", ".orca_filament", ".orca_printer")
                          and p2.stat().st_mtime >= t0 - 2]
            if cands:
                found = max(cands, key=lambda p2: p2.stat().st_mtime)
                if found.stat().st_size > 0:
                    break
            time.sleep(0.5)
        return found

    winutil.force_set_foreground(folder)
    time.sleep(0.3)
    winutil.real_click_with_foreground(folder, ax, ay)
    time.sleep(0.3)
    _navigate_via_address()
    winutil.real_click_with_foreground(folder, sx, sy)
    time.sleep(2.0)
    zip_path = _poll_new(20.0)
    dbg.append(f"after ctrl+L: zip={zip_path}")
    if zip_path is None:
        winutil.real_click_with_foreground(folder, ax, ay)
        time.sleep(0.4)
        _navigate_via_address()
        winutil.real_click_with_foreground(folder, sx, sy)
        time.sleep(2.0)
        zip_path = _poll_new(15.0)
        dbg.append(f"after address-click: zip={zip_path}")
    dbg.append(f"fast path zip={zip_path}")
    if any(x[3] == folder for x in m7._visible_toplevels(session.pid)):
        winutil.user32.PostMessageW(folder, 0x0010, 0, 0)
    (ART / "m8x_237_debug.txt").write_text("\n".join(dbg), encoding="utf-8")
    print(f"{LOG} exported zip={zip_path} size="
          f"{zip_path.stat().st_size if zip_path else 0}")
    return zip_path is not None, zip_path, names


def bundle_presets(path: Path):
    out = {}
    try:
        with zipfile.ZipFile(path) as z:
            for n in z.namelist():
                if not n.endswith(".json"):
                    continue
                try:
                    data = json.loads(z.read(n).decode("utf-8",
                                                       errors="replace"))
                except Exception:
                    continue
                if isinstance(data, dict) and data.get("name"):
                    out[data["name"]] = data
    except zipfile.BadZipFile:
        return out
    return out


def bundle_json_dicts(path: Path):
    out = []
    try:
        with zipfile.ZipFile(path) as z:
            for n in z.namelist():
                if not n.endswith(".json"):
                    continue
                try:
                    data = json.loads(z.read(n).decode("utf-8",
                                                       errors="replace"))
                except Exception:
                    continue
                if isinstance(data, dict):
                    out.append((n, data))
    except zipfile.BadZipFile:
        pass
    return out


def create_user_printer_preset(session, datadir: Path):
    """Change Printable height (machine value) and save it as a USER printer
    preset via the Printer settings dialog's "Save current Machine" floppy.

    Measured 12-08 on the 1920x1032 maximized window:
      pencil (383,158) -> #32770 'Printer settings'
      Printable height Edit ~ (872,347); save icon (1184,272)
      Save preset dialog -> name + User Preset + OK.
    """
    import m5g_preset_manage as m5g
    from harness import mix_dialog_util as mdu
    from harness import mixing_util, winutil

    winutil.real_click_screen(383, 158)
    time.sleep(1.5)
    dlg = next((h for c, t, r, h in mixing_util.toplevel(session.pid)
                if c == "#32770"
                and "printer settings" in (t or "").lower()), None)
    if not dlg:
        print(f"{LOG} printer settings dialog not found")
        return None
    winutil.force_set_foreground(dlg)
    time.sleep(0.3)
    # Printable height -> 250.00
    winutil.real_click_with_foreground(dlg, 867, 379)
    time.sleep(0.3)
    mdu._send_keys([(0x11, False), (0x41, False), (0x41, True),
                    (0x11, True)])
    mdu._send_keys([(0x2E, False), (0x2E, True)])
    time.sleep(0.2)
    mdu._send_chars(MACHINE_HEIGHT)
    time.sleep(0.3)
    mdu._send_keys([(0x0D, False), (0x0D, True)])
    time.sleep(1.0)
    # Save current Machine (floppy in the settings dialog top bar). The
    # dialog title is "Save Machine as" (manual video 12-08), not "Save
    # preset" — accept ANY newly appeared #32770.
    from harness import process_panel as pp
    known = pp.top_dialog_set(session)
    winutil.real_click_with_foreground(dlg, 1184, 272)
    time.sleep(1.2)
    sdlg, stitle = m5g.wait_new_dialog(session, known)
    print(f"{LOG} save dialog title={stitle!r} hwnd={sdlg}")
    if not sdlg:
        print(f"{LOG} save machine dialog not found")
        return None
    er, eh = m5g.dialog_edit(sdlg)
    if not eh:
        print(f"{LOG} save preset name edit not found")
        return None
    winutil.force_set_foreground(sdlg)
    m5g.real_click(er)
    time.sleep(0.3)
    mdu._send_keys([(0x11, False), (0x41, False), (0x41, True),
                    (0x11, True)])
    mdu._send_keys([(0x2E, False), (0x2E, True)])
    time.sleep(0.2)
    mdu._send_chars(MACHINE_NAME)
    time.sleep(0.4)
    rr, _rh = m5g.dialog_child_exact(sdlg, "User Preset")
    if rr:
        m5g.real_click(rr)
        time.sleep(0.5)
    okr, _okh = m5g.dialog_child_exact(sdlg, "OK")
    if not okr:
        print(f"{LOG} save preset OK not found")
        return None
    m5g.real_click(okr)
    time.sleep(2.0)
    # Close the Printer settings dialog (Cancel or ESC).
    cancel = next(((t, r) for t, c, r, h in mixing_util.children(dlg)
                   if (t or "").strip().lower() == "cancel"), None)
    if cancel:
        m5g.real_click(cancel[1])
    else:
        winutil.user32.keybd_event(0x1B, 0, 0, 0)
        time.sleep(0.08)
        winutil.user32.keybd_event(0x1B, 0, 2, 0)
    time.sleep(1.0)
    mp = datadir / "user" / "default" / "machine" / f"{MACHINE_NAME}.json"
    if not mp.exists():
        print(f"{LOG} machine preset json missing: {mp}")
        return None
    data = json.loads(mp.read_text(encoding="utf-8", errors="replace"))
    print(f"{LOG} machine preset={MACHINE_NAME} keys={sorted(data)}")
    print(f"{LOG} machine json={json.dumps(data, ensure_ascii=False)[:400]}")
    return data


def _popup_ocr(session, hwnd, rect=None):
    import numpy as np
    from harness import mix_dialog_util as mdu, winutil
    text, words = "", []
    try:
        w, h, bgra = winutil.capture_window(hwnd)
        img = np.frombuffer(bgra, np.uint8).reshape(h, w, 4)[:, :, :3]
        try:
            words = mdu.ocr_words_img(img, scale=3, psm=6)
        except TypeError:
            words = mdu.ocr_words_img(img, scale=3)
        text = " ".join(w[0] for w in words)
    except Exception as exc:                               # noqa: BLE001
        print(f"{LOG} popup capture failed: {exc!r}")
    if not text.strip() and rect:
        # SectionedCombo popups (printer preset picker) can render to a
        # layered/transparent window that PrintWindow captures blank.
        try:
            from harness import shot_archive
            img = shot_archive._screen_bgr()
            if img is not None:
                x0, y0, x1, y1 = rect
                x0 = max(0, x0); y0 = max(0, y0)
                x1 = min(img.shape[1], x1); y1 = min(img.shape[0], y1)
                crop = img[y0:y1, x0:x1]
                try:
                    words = mdu.ocr_words_img(crop, scale=3, psm=6)
                except TypeError:
                    words = mdu.ocr_words_img(crop, scale=3)
                text = " ".join(w[0] for w in words)
                print(f"{LOG} screen popup OCR: {text[:200]!r}")
        except Exception as exc:                           # noqa: BLE001
            print(f"{LOG} screen popup OCR failed: {exc!r}")
    return text, words


def open_process_popup(session):
    from harness import mixing_util, process_panel as pp, winutil
    r, ch, _txt = pp.find_process_preset_combo(session)
    if not ch:
        return None, None
    known = {h for c, t, pr, h in mixing_util.toplevel(session.pid)}
    print(f"{LOG} process combo={r, ch}")
    winutil.msg_click_screen((r[0] + r[2]) // 2, (r[1] + r[3]) // 2,
                             session.hwnd)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        for c, t, pr, h in mixing_util.toplevel(session.pid):
            if c == "wxWindowNR" and t == "panel" and h not in known:
                return (pr, h), ch
        time.sleep(0.2)
    return None, ch


def _find_printer_combo(session):
    import m4h_mixing_templates as m4h
    from harness import winutil
    cands = []
    for t, c, r, h, lx, ly in m4h.kids(session):
        if c != "wxWindowNR" or not t.strip() or "@" in t or t == "panel":
            continue
        if not winutil.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        if not (120 <= w <= 340 and 18 <= hh <= 40):
            continue
        if lx > 440 or not (100 <= ly <= 220):   # left sidebar printer row
            continue
        cands.append((t.strip(), r, h))
    cands.sort(key=lambda x: x[1][1])
    return cands[0] if cands else None


def open_printer_popup(session):
    import m4h_mixing_templates as m4h
    pr = _find_printer_combo(session)
    print(f"{LOG} printer combo={pr and (pr[0], pr[1])}")
    if not pr:
        return None, None
    _txt, r, ch = pr
    pop = m4h.open_combo_popup(session, r)
    print(f"{LOG} printer popup={pop}")
    return pop, ch


def _process_user_rows(text):
    if "User presets" not in text:
        return 0
    seg = text.split("User presets", 1)[1].split("System presets", 1)[0]
    return sum(1 for tok in seg.split() if tok[:1].isdigit())


def _reset_focus(session):
    from harness import winutil
    import m7_common as m7
    winutil.force_set_foreground(session.hwnd)
    for _ in range(3):
        winutil.user32.keybd_event(0x1B, 0, 0, 0)
        time.sleep(0.08)
        winutil.user32.keybd_event(0x1B, 0, 2, 0)
        time.sleep(0.25)
    m7.dismiss_menus(session)
    time.sleep(0.8)


def close_popup(session):
    from harness import winutil
    for _ in range(2):
        winutil.user32.keybd_event(0x1B, 0, 0, 0)
        time.sleep(0.08)
        winutil.user32.keybd_event(0x1B, 0, 2, 0)
        time.sleep(0.3)
    try:
        import m7_common as m7
        m7.dismiss_menus(session)
    except Exception:
        pass


def main() -> int:
    import argparse

    import m7_common as m7
    from harness import winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    datadir = Path(args.datadir)
    results = {}
    bundle = None
    bundle_process = None
    bundle_printer = None
    before_vals = {}

    # --- session 1: export ------------------------------------------------
    patch_archiver("s1")
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        time.sleep(2.0)
        frac0 = m7.model_colored_frac(session)
        results["s1 空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")
        seeded = user_presets(datadir)
        missing = [n for n in EXPECTED if n not in seeded]
        results["导出前用户预设存在"] = (
            f"PASS ({len(EXPECTED)} presets)" if not missing
            else f"FAIL (missing={missing})")
        if not missing:
            machine = create_user_printer_preset(session, datadir)
            results["用户机器预设（Printable height=270.06）"] = (
                f"PASS ({MACHINE_NAME})" if machine else "FAIL")
            if not machine:
                results["s1 app alive"] = (
                    "PASS" if session.alive() else "FAIL")
                return m7.m7_verdict(results)
            before_vals = {
                n: seeded[n][0].get("filament_max_volumetric_speed")
                for n in EXPECTED}
            ok, bundle, menu_names = export_filament_zip(
                session, OUT_DIR / "filament", "Filament presets(.zip)")
            results["导出对话框含 Filament presets(.zip)"] = (
                "PASS" if any("filament presets" in n.lower()
                              for n in menu_names)
                else f"FAIL ({menu_names})")
            results["耗材配置包生成"] = (
                f"PASS ({bundle.name}, {bundle.stat().st_size}B)"
                if ok and bundle else "FAIL (no file)")
            if ok and bundle:
                in_bundle = bundle_presets(bundle)
                print(f"{LOG} filament bundle presets={sorted(in_bundle)}")
                results["耗材配置包含 3 个预设"] = (
                    f"PASS ({len(in_bundle)})"
                    if all(n in in_bundle for n in EXPECTED)
                    else f"FAIL ({sorted(in_bundle)})")

            ok_p, bundle_process, names_p = export_filament_zip(
                session, OUT_DIR / "process", "Process presets(.zip)")
            results["导出对话框含 Process presets(.zip)"] = (
                "PASS" if any("process presets" in n.lower()
                              for n in names_p)
                else f"FAIL ({names_p})")
            results["工艺配置包生成"] = (
                f"PASS ({bundle_process.name}, "
                f"{bundle_process.stat().st_size}B)"
                if ok_p and bundle_process else "FAIL (no file)")
            if ok_p and bundle_process:
                in_p = bundle_presets(bundle_process)
                print(f"{LOG} process bundle presets={sorted(in_p)}")
                p_names = all(n in in_p for n in PROCESS_EXPECTED)
                p_vals = all(
                    in_p.get(n, {}).get("initial_layer_speed") == v
                    for n, v in PROCESS_EXPECTED.items())
                results["工艺配置包含 3 个预设/参数"] = (
                    f"PASS ({len(in_p)})" if p_names and p_vals
                    else f"FAIL (names={sorted(in_p)}, vals_ok={p_vals})")

            ok_r, bundle_printer, names_r = export_filament_zip(
                session, OUT_DIR / "printer", "Printer presets(.zip)",
                select_all=False)
            results["导出对话框含 Printer presets(.zip)"] = (
                "PASS" if any("printer presets" in n.lower()
                              for n in names_r)
                else f"FAIL ({names_r})")
            results["机器配置包生成"] = (
                f"PASS ({bundle_printer.name}, "
                f"{bundle_printer.stat().st_size}B)"
                if ok_r and bundle_printer else "FAIL (no file)")
            if ok_r and bundle_printer:
                entries = [(n, d) for n, d in
                           bundle_json_dicts(bundle_printer)
                           if d.get("name") or d.get("printer_model")]
                enames = sorted(str(d.get("name") or d.get("printer_model"))
                                for _n, d in entries)
                hit = next(((n, d) for n, d in entries
                            if d.get("name") == MACHINE_NAME), None)
                blob = json.dumps(hit[1]) if hit else ""
                print(f"{LOG} printer bundle entries={enames}")
                print(f"{LOG} machine preset in bundle={blob[:300]!r}")
                results["机器配置包含用户打印机预设/数值"] = (
                    f"PASS ({MACHINE_NAME}, {MACHINE_HEIGHT}mm)" if hit and MACHINE_HEIGHT in blob
                    else f"FAIL (entries={enames})")
        results["s1 app alive"] = "PASS" if session.alive() else "FAIL"
    finally:
        session.close()
        print(f"{LOG} s1 closed")
        time.sleep(3.0)

    if not (bundle and bundle_process and bundle_printer
            and all(n in before_vals for n in EXPECTED)):
        return m7.m7_verdict(results)

    # --- delete after the app has fully exited ----------------------------
    removed = delete_user_presets(datadir)
    print(f"{LOG} removed={removed}")
    left_f = user_presets(datadir)
    left_p = user_process_presets(datadir)
    left_m = user_machine_presets(datadir)
    gone_f = not any(n in left_f for n in EXPECTED)
    gone_p = not any(n in left_p for n in PROCESS_EXPECTED)
    gone_m = MACHINE_NAME not in left_m
    results["关闭后删除 seed 预设（耗材+工艺+机器）"] = (
        f"PASS ({len(removed)} files)" if gone_f and gone_p and gone_m
        else f"FAIL (filament={sorted(set(left_f) & set(EXPECTED))}, "
             f"process={sorted(set(left_p) & set(PROCESS_EXPECTED))}, "
             f"machine={sorted(set(left_m) & {MACHINE_NAME})})")
    if not (gone_f and gone_p and gone_m):
        return m7.m7_verdict(results)

    # --- session 2: clean boot + import ----------------------------------
    patch_archiver("s2")
    session = boot_session(args, model=None, fresh=False)
    try:
        m7.ensure_maximized(session)
        time.sleep(3.0)
        at_boot_f = user_presets(datadir)
        at_boot_p = user_process_presets(datadir)
        at_boot_m = user_machine_presets(datadir)
        absent_f = not any(n in at_boot_f for n in EXPECTED)
        absent_p = not any(n in at_boot_p for n in PROCESS_EXPECTED)
        absent_m = MACHINE_NAME not in at_boot_m
        absent = absent_f and absent_p and absent_m
        results["s2 启动后预设仍缺失（耗材+工艺+机器）"] = (
            "PASS" if absent
            else f"FAIL (filament={sorted(set(at_boot_f) & set(EXPECTED))}, "
                 f"process={sorted(set(at_boot_p) & set(PROCESS_EXPECTED))}, "
                 f"machine={sorted(set(at_boot_m) & {MACHINE_NAME})})")
        if not absent:
            return m7.m7_verdict(results)

        # UI evidence for the recording: the picker is scanned end-to-end and
        # FLOW-TEST must be absent after the file deletion. This is the visual
        # counterpart of the datadir check above.
        import m8_common as m8
        pre_ui = m8.switch_filament_preset(session, 1, "FLOW-TEST", tries=2)
        print(f"{LOG} pre-import picker scan -> {pre_ui!r}")
        if not pre_ui:
            results["s2 导入前 UI 下拉无 FLOW-TEST"] = (
                "FAIL (picker/combo not found)")
        elif "FLOW-TEST" in pre_ui:
            results["s2 导入前 UI 下拉无 FLOW-TEST"] = (
                f"FAIL (found {pre_ui!r})")
        else:
            results["s2 导入前 UI 下拉无 FLOW-TEST"] = (
                f"PASS (picker scanned, current={pre_ui!r})")
        for _ in range(2):
            winutil.user32.keybd_event(0x1B, 0, 0, 0)
            time.sleep(0.08)
            winutil.user32.keybd_event(0x1B, 0, 2, 0)
            time.sleep(0.3)
        m7.dismiss_menus(session)
        time.sleep(1.0)

        # Same UI evidence for the process and machine preset dropdowns.
        _reset_focus(session)
        pop, _ch = open_process_popup(session)
        ptext = _popup_ocr(session, pop[1], pop[0])[0] if pop else ""
        print(f"{LOG} pre-import process popup: {ptext[:300]!r}")
        proc_rows = _process_user_rows(ptext)
        print(f"{LOG} pre-import process user rows={proc_rows}")
        absent_proc = bool(pop) and bool(ptext.strip()) and proc_rows == 0
        results["s2 导入前 UI 工艺下拉无 HF/STD/FLOW-TEST"] = (
            "PASS (User presets empty)" if absent_proc
            else f"FAIL (popup={ptext[:120]!r}, rows={proc_rows})")
        close_popup(session)
        _reset_focus(session)
        pop, _ch = open_printer_popup(session)
        rtext = _popup_ocr(session, pop[1], pop[0])[0] if pop else ""
        print(f"{LOG} pre-import printer popup: {rtext[:300]!r}")
        absent_prn = (bool(pop) and bool(rtext.strip())
                      and MACHINE_NAME not in rtext)
        results["s2 导入前 UI 机器下拉无 m8x_237_printer"] = (
            "PASS (popup scanned)" if absent_prn
            else f"FAIL (popup={rtext[:120]!r})")
        close_popup(session)

        import m8x_232_import_configs as c232
        imported = c232.import_configs(session, bundle)
        if imported:
            c232.accept_import_dialog(session)
        imported_p = c232.import_configs(session, bundle_process)
        if imported_p:
            c232.accept_import_dialog(session)
        imported_r = c232.import_configs(session, bundle_printer)
        if imported_r:
            c232.accept_import_dialog(session)
        results["文件→导入→导入配置（耗材/工艺/机器）"] = (
            "PASS" if imported and imported_p and imported_r
            else f"FAIL (filament={imported}, process={imported_p}, "
                 f"machine={imported_r})")
        if not (imported and imported_p and imported_r):
            return m7.m7_verdict(results)

        found_f = {}
        found_p = {}
        found_m = {}
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            found_f = user_presets(datadir)
            found_p = user_process_presets(datadir)
            found_m = user_machine_presets(datadir)
            if (all(n in found_f for n in EXPECTED)
                    and all(n in found_p for n in PROCESS_EXPECTED)
                    and MACHINE_NAME in found_m):
                break
            time.sleep(1.0)
        print(f"{LOG} restored filament={sorted(found_f)}")
        print(f"{LOG} restored process={sorted(found_p)}")
        print(f"{LOG} restored machine={sorted(found_m)}")
        results["重新导入后耗材预设还原"] = (
            "PASS" if all(n in found_f for n in EXPECTED)
            else f"FAIL (found={sorted(found_f)})")
        results["重新导入后工艺预设还原"] = (
            "PASS" if all(n in found_p for n in PROCESS_EXPECTED)
            else f"FAIL (found={sorted(found_p)})")
        results["重新导入后机器预设还原"] = (
            "PASS" if MACHINE_NAME in found_m
            else f"FAIL (found={sorted(found_m)})")
        mdata = found_m.get(MACHINE_NAME, ({}, None))[0]
        results["机器预设参数还原（printable_height）"] = (
            f"PASS ({mdata.get('printable_height')})"
            if str(mdata.get("printable_height")) == MACHINE_HEIGHT
            else f"FAIL ({mdata.get('printable_height')!r})")
        bad_f = {}
        for n, want in before_vals.items():
            got = found_f.get(n, ({}, None))[0].get(
                "filament_max_volumetric_speed")
            if got != want:
                bad_f[n] = (want, got)
        bad_p = {}
        for n, want in PROCESS_EXPECTED.items():
            got = found_p.get(n, ({}, None))[0].get("initial_layer_speed")
            # The import normalises a one-slot value to the two flow slots
            # (['60'] -> ['60','60']); the leading values are the contract.
            if isinstance(got, list) and isinstance(want, list):
                ok = got[:len(want)] == want
            else:
                ok = got == want
            if not ok:
                bad_p[n] = (want, got)
        results["耗材/工艺还原参数一致"] = (
            "PASS" if not bad_f and not bad_p
            else f"FAIL (filament={bad_f}, process={bad_p})")

        if all(n in found_f for n in EXPECTED):
            _reset_focus(session)
            now = m8.switch_filament_preset(session, 1, "FLOW-TEST",
                                            tries=20)
            print(f"{LOG} UI switch FLOW-TEST -> {now!r}")
            results["UI 预设列表含还原的 FLOW-TEST"] = (
                f"PASS ({now})" if "FLOW-TEST" in (now or "")
                else f"FAIL ({now!r})")
        _reset_focus(session)
        pop, _ch = open_process_popup(session)
        ptext = _popup_ocr(session, pop[1], pop[0])[0] if pop else ""
        print(f"{LOG} post-import process popup: {ptext[:400]!r}")
        proc_rows = _process_user_rows(ptext)
        hit_proc = proc_rows >= 3
        print(f"{LOG} post-import process user rows={proc_rows}")
        results["s2 导入后 UI 工艺下拉含 HF/STD/FLOW-TEST"] = (
            f"PASS ({proc_rows} User presets)" if hit_proc
            else f"FAIL (popup={ptext[:160]!r}, rows={proc_rows})")
        close_popup(session)
        _reset_focus(session)
        pop, _ch = open_printer_popup(session)
        rtext = _popup_ocr(session, pop[1], pop[0])[0] if pop else ""
        print(f"{LOG} post-import printer popup: {rtext[:400]!r}")
        hit_prn = MACHINE_NAME in rtext
        results["s2 导入后 UI 机器下拉含 m8x_237_printer"] = (
            "PASS (popup scanned)" if hit_prn
            else f"FAIL (popup={rtext[:160]!r})")
        close_popup(session)
        results["s2 app alive"] = "PASS" if session.alive() else "FAIL"
    finally:
        session.close()
        print(f"{LOG} s2 closed")
        time.sleep(3.0)

    # --- merge the two session videos ------------------------------------
    stem = Path(sys.argv[0]).stem
    merged = merge_videos(stem)
    results["两段录屏合并"] = (
        f"PASS ({merged.name}, {merged.stat().st_size}B)" if merged
        else "FAIL (no merged mp4)")
    return m7.m7_verdict(results)


if __name__ == "__main__":
    raise SystemExit(main())
