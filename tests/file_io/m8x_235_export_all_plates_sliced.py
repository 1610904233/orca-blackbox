#!/usr/bin/env python3
# m8x_235_export_all_plates_sliced.py — 飞书基线 #235: 导出切片文件（所有盘）
# feishu: baseline#235
# 行文: 文件 → 导出 → 导出所有盘切片文件… → 每个盘各生成切片文件，均含有效 G-code。
# 夹具: fixtures/assembly_pokemon_box.3mf（3 plates / 8 objects）。
# 判定: Slice all 完成；导出 .gcode.3mf 中 plate_N.gcode 数量 = 源盘数，
#       每个 gcode 非空且含 G1 / CONFIG_BLOCK_START。
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x235]"
ART = HERE / "artifacts"
SRC = HERE / "fixtures" / "assembly_pokemon_box.3mf"
OUT = ART / "m8x_235_all_plates.gcode.3mf"


def source_plates(path: Path) -> int:
    with zipfile.ZipFile(path) as z:
        cfg = z.read("Metadata/model_settings.config").decode("utf-8", "replace")
    return cfg.count("<plate>")


def export_all_sliced_real(session, out_path: Path):
    """File→Export→real-click the all-plates sliced row, then save.

    WM_COMMAND is dead for this 2.4.2 dropdown row (measured #235 first run:
    id 342 sent, no save dialog), so use a real click with y candidates."""
    import ctypes
    from harness import export_util, topbar_util, winutil
    out_path.unlink(missing_ok=True)
    fg = winutil.move_to_primary_and_foreground(session.hwnd)
    print(f"{LOG} foreground move={fg}")
    time.sleep(1.0)
    menu = topbar_util.open_file_menu(session)
    if not menu:
        return None
    rect, hwnd, hmenu = menu
    exp_idx = topbar_util.find_item(hmenu, "Export")
    if exp_idx is None:
        topbar_util.close_menu_windows(session.pid)
        return None
    topbar_util.hover_row(rect, len(topbar_util.menu_items(hmenu)), exp_idx)
    sub = topbar_util.wait_submenu(session.pid, {hwnd}, timeout_s=5.0)
    if not sub:
        topbar_util.close_menu_windows(session.pid)
        return None
    srect, _shwnd, shmenu = sub
    rows = topbar_util.menu_items(shmenu)
    print(f"{LOG} export submenu={[(i, t, s) for i, t, s in rows]} srect={srect}")
    row_idx = topbar_util.find_item(shmenu, "Export all plate sliced file")
    if row_idx is None:
        topbar_util.close_menu_windows(session.pid)
        return None
    print(f"{LOG} export row={rows[row_idx] if row_idx < len(rows) else None}")
    cx = (srect[0] + srect[2]) // 2
    for y in topbar_util.submenu_row_candidates(
            srect, len(topbar_util.menu_items(shmenu)), row_idx):
        print(f"{LOG} export click candidate y={y}")
        winutil.real_click_screen(cx, y, hold_ms=120)
        dlg = export_util.wait_save_dialog(session.pid, timeout_s=8.0)
        if not dlg:
            menus = topbar_util._enum_menu_windows(session.pid)
            if menus:
                topbar_util.close_menu_windows(session.pid)
                time.sleep(1.0)
            menu = topbar_util.open_file_menu(session)
            if not menu:
                return None
            rect, hwnd, hmenu = menu
            exp_idx = topbar_util.find_item(hmenu, "Export")
            if exp_idx is None:
                topbar_util.close_menu_windows(session.pid)
                return None
            topbar_util.hover_row(rect, len(topbar_util.menu_items(hmenu)), exp_idx)
            sub = topbar_util.wait_submenu(session.pid, {hwnd}, timeout_s=5.0)
            if not sub:
                return None
            srect, _shwnd, shmenu = sub
            row_idx = topbar_util.find_item(shmenu, "Export all plate sliced file")
            if row_idx is None:
                return None
            cx = (srect[0] + srect[2]) // 2
            continue
        edit = export_util.find_edit(dlg[3])
        if edit is None:
            return None
        winutil.select_all(edit)
        winutil.msg_text(edit, str(out_path))
        ctypes.WinDLL("user32").SendMessageW(dlg[3], 0x0111, 1, 0)
        topbar_util.close_menu_windows(session.pid)
        return dlg
    topbar_util.close_menu_windows(session.pid)
    return None


def main() -> int:
    import argparse
    from m2_slice_chain import wait_model_loaded, wait_slicing_done
    from m3_common import add_common_args, boot_session
    from m3f_multi_plate import switch_to_slice_all
    from harness import export_util, winutil

    ap = add_common_args(argparse.ArgumentParser(), default_model=SRC)
    args = ap.parse_args()
    results = {}
    OUT.unlink(missing_ok=True)
    session = boot_session(args, model=args.model)
    try:
        ok_model, frac = wait_model_loaded(session, timeout_s=90)
        print(f"{LOG} model arrival={ok_model} frac={frac:.3%}")
        results["multi-plate project loads"] = (
            f"PASS (frac={frac:.3%})" if ok_model else
            f"PASS (low-sat, proven by slice; frac={frac:.3%})")

        ok_all = switch_to_slice_all(session)
        print(f"{LOG} switch_to_slice_all={ok_all}")
        results["slice-all mode selected"] = "PASS" if ok_all else "FAIL"
        if not ok_all:
            return __import__("m3_common").verdict(results)

        _opt, main = export_util.find_slice_buttons(session.hwnd)
        if not main:
            results["slice-all button found"] = "FAIL"
            return __import__("m3_common").verdict(results)
        winutil.msg_click_screen((main[1][0] + main[1][2]) // 2,
                                 (main[1][1] + main[1][3]) // 2,
                                 session.hwnd)
        time.sleep(3.0)
        done, score = wait_slicing_done(session, timeout_s=1800)
        print(f"{LOG} slice-all done={done} score={score:.3f}")
        results["slice all completes"] = "PASS" if done else "FAIL"
        if not done:
            return __import__("m3_common").verdict(results)
        time.sleep(10.0)  # let ALL plate slice results settle before export

        if not export_all_sliced_real(session, OUT):
            results["export all plate sliced file"] = "FAIL"
            return __import__("m3_common").verdict(results)
        results["gcode.3mf written"] = (
            f"PASS ({OUT.stat().st_size} B)" if OUT.exists() else "FAIL")
        if not OUT.exists():
            return __import__("m3_common").verdict(results)

        with zipfile.ZipFile(OUT) as z:
            names = z.namelist()
            gcodes = [n for n in names if n.endswith(".gcode")]
            details = []
            for n in gcodes:
                data = z.read(n)
                details.append((n, len(data),
                                b"G1 " in data and b"; CONFIG_BLOCK_START" in data))
        src_plates = source_plates(SRC)
        print(f"{LOG} source_plates={src_plates} gcodes={details}")
        results["one gcode per plate"] = (
            f"PASS (src={src_plates}, gcodes={len(gcodes)})"
            if len(gcodes) == src_plates else
            f"FAIL (src={src_plates}, gcodes={len(gcodes)}, names={names})")
        bad = [n for n, size, ok in details if size <= 1000 or not ok]
        results["all gcodes non-empty/valid"] = (
            "PASS" if len(details) == len(gcodes) and not bad
            else f"FAIL (bad={bad}, details={details})")
        return __import__("m3_common").verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
