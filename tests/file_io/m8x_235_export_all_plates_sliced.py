#!/usr/bin/env python3
# m8x_235_export_all_plates_sliced.py — 飞书基线 #235: 导出切片文件（所有盘）
# feishu: baseline#235
# 行文: 文件 → 导出 → 导出所有盘切片文件… → 每个盘各生成切片文件，均含有效 G-code。
# 夹具: fixtures/assembly_pokemon_box.3mf（3 plates / 8 objects）。
# 装载门: 该工程内嵌预设触发模态 'Snapmaker Orca information'（同 #230 导入时
#         的装载门；launcher 的 BLOCKER_TITLES 不含该标题），不点 OK 则模型
#         永不进场——空床下 Slice all 会秒回绿勾，导出项保持灰置。
# 完成门: 'Export all plate sliced file' 只有在全部盘切片完成后才启用
#         （GetMenuState 去掉 MF_GRAYED|MF_DISABLED）。这是产品自己的完成
#         信号；slice_button_done 模板在 'Slice all' 模式下是假阳性（0.896）。
# 判定: 全部盘切片（导出项启用）；导出 .gcode.3mf 中 plate_N.gcode 数量 = 源盘数，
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
MF_GRAYED = 0x00000001
MF_DISABLED = 0x00000002


def source_plates(path: Path) -> int:
    with zipfile.ZipFile(path) as z:
        cfg = z.read("Metadata/model_settings.config").decode("utf-8", "replace")
    return cfg.count("<plate>")  # <plate>...<plate> pairs; no self-closing form here


def dismiss_load_blockers_once(session) -> int:
    """Click OK on every visible #32770 of the app; returns how many were hit.

    The project's embedded presets raise a modal 'Snapmaker Orca information'
    dialog that gates the model load (the same gate #230 measured on import:
    the bed stays empty until OK). The launcher's titled sweep covers update /
    preset-pack prompts only, so this title survives it. The force-upgrade
    dialog must never be clicked (any button closes the app)."""
    import m7_common as m7
    from harness import export_util, winutil
    hit = 0
    for cls, title, _rect, hwnd in m7._visible_toplevels(session.pid):
        if cls != "#32770":
            continue
        low = (title or "").lower()
        if "needs an update" in low or "save" in low:
            continue
        kids = export_util._children_texts(hwnd)
        print(f"{LOG} load dialog title={title!r} "
              f"children={[t for t, _r, _h in kids]}")
        clicked = False
        for text, rect, _child in kids:
            if (text or "").strip().lower() == "ok":
                winutil.msg_click_screen((rect[0] + rect[2]) // 2,
                                         (rect[1] + rect[3]) // 2,
                                         root_hwnd=hwnd)
                clicked = True
                break
        if not clicked:
            winutil.press_enter(hwnd)
        hit += 1
        time.sleep(1.5)
    return hit


def wait_model_after_blockers(session, timeout_s=180):
    """(ok, frac): model arrival while sweeping load-blocker dialogs.

    Interleaves dismissal with the colored-fraction detector because the
    dialog can stay up for as long as nobody clicks it; wait_model_loaded
    alone would time out on an empty bed every run."""
    from m2_slice_chain import wait_model_loaded
    t0 = time.monotonic()
    frac = 0.0
    next_log = 0.0
    while time.monotonic() - t0 < timeout_s:
        dismiss_load_blockers_once(session)
        ok, frac = wait_model_loaded(session, timeout_s=4)
        if ok:
            return True, frac
        el = time.monotonic() - t0
        if el >= next_log:
            print(f"{LOG} model wait t={el:.0f}s frac={frac:.3%}")
            next_log = el + 10.0
        time.sleep(1.0)
    return False, frac


def export_row_state(session):
    """(state_flags, item_id, label) of the all-plates export row, or None.

    Reads the HMENU tree of the open File>Export popup — no hover needed
    (probe_242_submenu), and closes the menu right after."""
    from harness import topbar_util
    menu = topbar_util.open_file_menu(session)
    if not menu:
        return None
    try:
        _rect, _hwnd, hmenu = menu
        exp_idx = topbar_util.find_item(hmenu, "Export")
        if exp_idx is None:
            return None
        _eid, sub = topbar_util.item_info(hmenu, exp_idx)
        if not sub:
            return None
        rows = topbar_util.menu_items(sub)
        row_idx = topbar_util.find_item(sub, "Export all plate sliced file")
        if row_idx is None:
            return None
        item_id, _sub = topbar_util.item_info(sub, row_idx)
        return rows[row_idx][2], item_id, rows[row_idx][1]
    finally:
        topbar_util.close_menu_windows(session.pid)


def wait_export_all_enabled(session, timeout_s=1200):
    """(elapsed_s, item_id) once the all-plates export row is enabled.

    The row's enabled state IS the product's "every plate sliced" signal:
    it stays grayed while the slice-all job runs (measured #235 first run:
    every Export row had MF_GRAYED set at t=13s) and clears afterwards.
    Uses WM_COMMAND-style reads only, so the disabled row can never be
    clicked by accident."""
    t0 = time.monotonic()
    last = None
    while time.monotonic() - t0 < timeout_s:
        row = export_row_state(session)
        el = time.monotonic() - t0
        if row is None:
            print(f"{LOG} gate t={el:.0f}s export row not readable")
        else:
            state, item_id, label = row
            blocked = bool(state & (MF_GRAYED | MF_DISABLED))
            if (blocked, item_id) != last:
                print(f"{LOG} gate t={el:.1f}s state=0x{state:x} "
                      f"blocked={blocked} id={item_id} label={label!r}")
                last = (blocked, item_id)
            if not blocked:
                return el, item_id
        time.sleep(5.0)
    return None, None


def export_all_sliced(session, out_path: Path):
    """Dispatch the all-plates export (WM_COMMAND — #234's proven route for
    the sibling row) and return the save dialog; one retry for transients."""
    import m7_common as m7
    out_path.unlink(missing_ok=True)
    dlg = None
    for attempt in (1, 2):
        dispatched, dlg = m7.file_menu_dispatch(
            session, "Export all plate sliced file", expect_dialog=True,
            via="Export")
        print(f"{LOG} export dispatch#{attempt}={dispatched}, "
              f"dialog={dlg and dlg[1]!r}")
        if dispatched and dlg:
            return dlg
        time.sleep(2.0)
    return None


def wait_file_stable(path: Path, timeout_s=180, stable_s=2.0) -> bool:
    """File exists and its size stopped growing (multi-plate writes take
    longer than #234's single plate)."""
    deadline = time.monotonic() + timeout_s
    last_size = -1
    stable_since = None
    while time.monotonic() < deadline:
        try:
            size = path.stat().st_size
        except OSError:
            size = -1
        now = time.monotonic()
        if size > 0 and size == last_size:
            stable_since = stable_since or now
            if now - stable_since >= stable_s:
                return True
        else:
            stable_since = None
        last_size = size
        time.sleep(1.0)
    return path.exists() and path.stat().st_size > 0


def main() -> int:
    import argparse
    from m3_common import add_common_args, boot_session
    from m3f_multi_plate import switch_to_slice_all
    from harness import export_util, winutil

    ap = add_common_args(argparse.ArgumentParser(), default_model=SRC)
    args = ap.parse_args()
    results = {}
    OUT.unlink(missing_ok=True)
    session = boot_session(args, model=args.model)
    try:
        ok_model, frac = wait_model_after_blockers(session, timeout_s=180)
        print(f"{LOG} model arrival={ok_model} frac={frac:.3%}")
        results["multi-plate project loads"] = (
            f"PASS (frac={frac:.3%})" if ok_model else
            f"FAIL (empty bed / load dialog not cleared, frac={frac:.3%})")
        if not ok_model:
            return __import__("m3_common").verdict(results)

        ok_all = switch_to_slice_all(session)
        print(f"{LOG} switch_to_slice_all={ok_all}")
        results["slice-all mode selected"] = "PASS" if ok_all else "FAIL"
        if not ok_all:
            return __import__("m3_common").verdict(results)

        _opt, main = export_util.find_slice_buttons(session.hwnd)
        if not main:
            results["slice-all button found"] = "FAIL"
            return __import__("m3_common").verdict(results)
        print(f"{LOG} slice button={main[0]!r} rect={main[1]}")
        winutil.msg_click_screen((main[1][0] + main[1][2]) // 2,
                                 (main[1][1] + main[1][3]) // 2,
                                 session.hwnd)
        time.sleep(3.0)

        elapsed, item_id = wait_export_all_enabled(session, timeout_s=1200)
        print(f"{LOG} export row enabled={elapsed is not None} "
              f"after={elapsed if elapsed is None else round(elapsed, 1)}s "
              f"id={item_id}")
        results["slice all completes"] = (
            f"PASS (export row enabled after {elapsed:.0f}s)"
            if elapsed is not None else
            "FAIL (export row stayed disabled — some plate not sliced)")
        if elapsed is None:
            return __import__("m3_common").verdict(results)
        time.sleep(2.0)  # let the last plate's result settle before export

        dlg = export_all_sliced(session, OUT)
        results["export all plate sliced file"] = "PASS" if dlg else "FAIL"
        if not dlg:
            return __import__("m3_common").verdict(results)

        edit = export_util.find_edit(dlg[3])
        if edit is None:
            results["save dialog edit"] = "FAIL"
            return __import__("m3_common").verdict(results)
        winutil.select_all(edit)
        winutil.msg_text(edit, str(OUT))
        import ctypes
        ctypes.WinDLL("user32").SendMessageW(dlg[3], 0x0111, 1, 0)  # IDOK

        ok_file = wait_file_stable(OUT)
        results["gcode.3mf written"] = (
            f"PASS ({OUT.stat().st_size} B)" if ok_file and OUT.exists()
            else "FAIL")
        if not ok_file or not OUT.exists():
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
