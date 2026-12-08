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


def export_filament_zip(session, out_dir: Path):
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
                  if "filament presets" in (t or "").lower()), None)
    if label is None:
        dlog("filament presets label missing")
        return False, None, names
    lr = label[1]
    dlog(f"label={label[0]!r} rect={lr}")
    winutil.real_click_screen(lr[0] - 14, (lr[1] + lr[3]) // 2)
    time.sleep(1.0)
    kids = export_util._children_texts(dlg)
    group = next(((t, r) for t, r, _h in kids
                  if "snapmaker pla snapspeed" in (t or "").lower()), None)
    if group is not None:
        gr = group[1]
        dlog(f"group={group[0]!r} rect={gr}")
        winutil.real_click_screen(gr[0] - 15, (gr[1] + gr[3]) // 2)
        time.sleep(0.8)
    else:
        dlog("preset group row missing")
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

    kids = export_util._children_texts(folder)
    edits = [(r, h) for t, r, h in kids
             if winutil.window_class(h) == "Edit"]
    edits.sort(key=lambda x: x[0][1])
    dbg = [f"folder={folder:#x}",
           "children=" + repr([(t, winutil.window_class(h), r)
                               for t, r, h in kids]),
           "edits=" + repr([(r, h) for r, h in edits])]
    print(f"{LOG} folder edits={[(r, h) for r, h in edits]}")
    if not edits:
        (ART / "m8x_237_debug.txt").write_text("\n".join(dbg),
                                               encoding="utf-8")
        return False, None, names
    sel = next((r for t, r, _h in kids
                if "select folder" in (t or "").lower()), None)
    if sel is None:
        # Native picker controls are not always enumerated on the first pass;
        # retry before giving up, then fall back to the measured geometry.
        for _ in range(10):
            time.sleep(0.2)
            kids = export_util._children_texts(folder)
            sel = next((r for t, r, _h in kids
                        if "select folder" in (t or "").lower()), None)
            if sel is not None:
                break
    if sel is None:
        sel = (1492, 911, 1603, 937)   # measured "Select Folder" geometry
        dbg.append("Select Folder text missing; using measured geometry")
    scx, scy = (sel[0] + sel[2]) // 2, (sel[1] + sel[3]) // 2

    def _poll_new(deadline_s=20.0):
        end = time.monotonic() + deadline_s
        found = None
        while time.monotonic() < end:
            cands = []
            for d, before_set in ((out_dir, before), (ART, before_art)):
                cands += [p for p in d.glob("*")
                          if p.is_file() and p.name not in before_set
                          and p.stat().st_mtime >= t0 - 2]
            if cands:
                found = max(cands, key=lambda p: p.stat().st_mtime)
                if found.stat().st_size > 0:
                    break
            time.sleep(0.5)
        return found

    def press_combo(vk):
        winutil.user32.keybd_event(0x11, 0, 0, 0)   # Ctrl down
        time.sleep(0.05)
        winutil.user32.keybd_event(vk, 0, 0, 0)
        time.sleep(0.05)
        winutil.user32.keybd_event(vk, 0, 2, 0)
        time.sleep(0.05)
        winutil.user32.keybd_event(0x11, 0, 2, 0)   # Ctrl up
        time.sleep(0.2)

    # Attempt 0: the address-bar Edit is sometimes not enumerated; click its
    # measured position, select-all + paste the target dir, Enter, Select
    # Folder. (Measured: the bottom "Folder:" edit rejects a full path.)
    winutil.real_click_screen(1167, 480)   # address bar (938..1397 x 472..489)
    time.sleep(0.4)
    press_combo(0x41)   # Ctrl+A
    winutil.set_clipboard_text(str(out_dir))
    press_combo(0x56)   # Ctrl+V
    time.sleep(0.3)
    winutil.user32.keybd_event(0x0D, 0, 0, 0)
    time.sleep(0.08)
    winutil.user32.keybd_event(0x0D, 0, 2, 0)
    time.sleep(1.8)
    kids2 = export_util._children_texts(folder)
    sel2 = next((r for t, r, _h in kids2
                 if "select folder" in (t or "").lower()), None)
    if sel2 is None:
        sel2 = sel
    winutil.real_click_screen((sel2[0] + sel2[2]) // 2,
                              (sel2[1] + sel2[3]) // 2)
    time.sleep(2.0)
    zip_path = _poll_new(20.0)
    dbg.append(f"after click-address/paste: zip={zip_path}")
    (ART / "m8x_237_debug.txt").write_text("\n".join(dbg), encoding="utf-8")
    if zip_path is not None:
        if any(x[3] == folder for x in m7._visible_toplevels(session.pid)):
            winutil.user32.PostMessageW(folder, 0x0010, 0, 0)
        print(f"{LOG} exported zip={zip_path} size="
              f"{zip_path.stat().st_size}")
        return True, zip_path, names

    # Address-bar navigation (the top Edit) then Select Folder; the bottom
    # "Folder:" edit rejects full paths on this dialog.
    addr = edits[0][1]
    winutil.select_all(addr)
    winutil.msg_text(addr, str(out_dir))
    winutil.user32.keybd_event(0x0D, 0, 0, 0)
    time.sleep(0.08)
    winutil.user32.keybd_event(0x0D, 0, 2, 0)
    time.sleep(1.8)
    dbg.append(f"address set -> {out_dir}")
    winutil.real_click_screen(scx, scy)
    time.sleep(2.0)
    zip_path = _poll_new(20.0)
    dbg.append(f"after address+select: zip={zip_path}")
    if zip_path is None and len(edits) > 1:
        fed = edits[-1][1]
        winutil.select_all(fed)
        winutil.msg_text(fed, str(out_dir))
        time.sleep(0.6)
        winutil.real_click_screen(scx, scy)
        time.sleep(2.0)
        zip_path = _poll_new(15.0)
        dbg.append(f"after folder-edit+select: zip={zip_path}")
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


def main() -> int:
    import argparse

    import m7_common as m7
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    datadir = Path(args.datadir)
    results = {}
    bundle = None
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
            before_vals = {
                n: seeded[n][0].get("filament_max_volumetric_speed")
                for n in EXPECTED}
            ok, bundle, menu_names = export_filament_zip(session, OUT_DIR)
            results["导出对话框含 Filament presets(.zip)"] = (
                "PASS" if any("filament presets" in n.lower()
                              for n in menu_names)
                else f"FAIL ({menu_names})")
            results["配置包文件生成"] = (
                f"PASS ({bundle.name}, {bundle.stat().st_size}B)"
                if ok and bundle else "FAIL (no file)")
            if ok and bundle:
                in_bundle = bundle_presets(bundle)
                print(f"{LOG} bundle presets={sorted(in_bundle)}")
                results["配置包含 3 个预设"] = (
                    f"PASS ({len(in_bundle)})"
                    if all(n in in_bundle for n in EXPECTED)
                    else f"FAIL ({sorted(in_bundle)})")
        results["s1 app alive"] = "PASS" if session.alive() else "FAIL"
    finally:
        session.close()
        print(f"{LOG} s1 closed")
        time.sleep(3.0)

    if not (bundle and all(n in before_vals for n in EXPECTED)):
        return m7.m7_verdict(results)

    # --- delete after the app has fully exited ----------------------------
    removed = delete_user_presets(datadir)
    print(f"{LOG} removed={removed}")
    left = user_presets(datadir)
    gone = not any(n in left for n in EXPECTED)
    results["关闭后删除 seed 预设"] = (
        f"PASS ({len(removed)} files)" if gone
        else f"FAIL (still={sorted(set(left) & set(EXPECTED))})")
    if not gone:
        return m7.m7_verdict(results)

    # --- session 2: clean boot + import ----------------------------------
    patch_archiver("s2")
    session = boot_session(args, model=None, fresh=False)
    try:
        m7.ensure_maximized(session)
        time.sleep(3.0)
        at_boot = user_presets(datadir)
        absent = not any(n in at_boot for n in EXPECTED)
        results["s2 启动后预设仍缺失"] = (
            "PASS" if absent
            else f"FAIL (restored={sorted(set(at_boot) & set(EXPECTED))})")
        if not absent:
            return m7.m7_verdict(results)

        import m8x_232_import_configs as c232
        imported = c232.import_configs(session, bundle)
        results["文件→导入→导入配置"] = "PASS" if imported else "FAIL"
        if not imported:
            return m7.m7_verdict(results)
        c232.accept_import_dialog(session)

        found = {}
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            found = user_presets(datadir)
            if all(n in found for n in EXPECTED):
                break
            time.sleep(1.0)
        print(f"{LOG} restored={sorted(found)}")
        results["重新导入后 3 个预设还原"] = (
            "PASS" if all(n in found for n in EXPECTED)
            else f"FAIL (found={sorted(found)})")
        bad = {}
        for n, want in before_vals.items():
            got = found.get(n, ({}, None))[0].get(
                "filament_max_volumetric_speed")
            if got != want:
                bad[n] = (want, got)
        results["还原参数与导出前一致"] = (
            "PASS" if not bad else f"FAIL (mismatch={bad})")

        if all(n in found for n in EXPECTED):
            import m8_common as m8
            now = m8.switch_filament_preset(session, 1, "FLOW-TEST",
                                            tries=12)
            print(f"{LOG} UI switch FLOW-TEST -> {now!r}")
            results["UI 预设列表含还原的 FLOW-TEST"] = (
                f"PASS ({now})" if "FLOW-TEST" in (now or "")
                else f"FAIL ({now!r})")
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
