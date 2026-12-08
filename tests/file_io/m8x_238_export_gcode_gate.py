#!/usr/bin/env python3
# m8x_238_export_gcode_gate.py — 飞书基线 #238（文件导入导出, P1）
# feishu: baseline#238
# 行文: 盘上有模型但未切片 -> 看导出菜单中切片类条目 -> 切片后再看
# 预期: 切片导出类条目置灰；切片完成后恢复可用
#
# 录像: artifacts/shots/m8x_238_export_gcode_gate/
#       m8x_238_export_gcode_gate_run.mp4
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x238]"
MODEL = HERE / "fixtures" / "cube20.stl"
MF_GRAYED = 0x00000001
MF_DISABLED = 0x00000002
TARGETS = ("export plate sliced file", "export all plate sliced file", "g-code")


def open_export_menu(session):
    """Open File -> Export and return (submenu_rect, hmenu)."""
    import m7_common as m7
    from harness import topbar_util

    menu = topbar_util.open_file_menu(session)
    if not menu:
        print(f"{LOG} file menu did not open")
        return None
    rect, hwnd, hm = menu
    items = topbar_util.menu_items(hm)
    idx = topbar_util.find_item(hm, "export")
    if idx is None:
        print(f"{LOG} no Export row: {[l for _i, l, _s in items]}")
        topbar_util.close_menu_windows(session.pid)
        return None
    topbar_util.hover_row(rect, len(items), idx)
    sub = topbar_util.wait_submenu(session.pid, {hwnd}, timeout_s=5.0)
    if not sub:
        print(f"{LOG} Export submenu did not open")
        topbar_util.close_menu_windows(session.pid)
        return None
    return sub[0], sub[2]


def export_states(session):
    """{label: state_flags} of the Export submenu, then close it."""
    import m7_common as m7
    from harness import topbar_util

    sm = open_export_menu(session)
    if not sm:
        return None
    _rect, hmenu = sm
    rows = topbar_util.menu_items(hmenu)
    print(f"{LOG} export rows: {[(l, hex(st)) for _i, l, st in rows]}")
    time.sleep(1.5)   # keep the File->Export submenu visible for the video
    out = {l: st for _i, l, st in rows if l.strip()}
    topbar_util.close_menu_windows(session.pid)
    m7.dismiss_menus(session)
    time.sleep(0.5)
    return out


def topbar_export_dropdown(session, tag):
    """Open the topbar print/export dropdown and inspect the Export row.

    This is the UI action the recording must show: click the arrow left of
    the main Print/Export button, keep the SidePopup visible, and read the
    Export row's enabled state (plus the main button's)."""
    from harness import export_util, winutil

    opt, main = export_util.find_print_buttons(session.hwnd)
    info = {"popup": None, "rows": [], "export_enabled": None,
            "main_enabled": None, "main_text": main[0] if main else None}
    print(f"{LOG} {tag} topbar opt={opt and opt[1]} "
          f"main={main and (main[0], main[1])}")
    if not opt:
        return info
    export_util._click_center(session, opt[1])
    popup = export_util.wait_popup(session.pid, timeout_s=4.0)
    info["popup"] = popup[2] if popup else None
    if popup:
        rows = export_util._children_texts(popup[3])
        info["rows"] = [(t, r, h) for t, r, h in rows]
        print(f"{LOG} {tag} topbar popup rows: "
              f"{[(t, r) for t, r, _h in rows]}")
        time.sleep(2.5)   # keep the dropdown visible for the recording
        erow = next(((t, r, h) for t, r, h in rows
                     if "export" in (t or "").lower()), None)
        if erow:
            info["export_row"] = erow
            info["export_enabled"] = bool(
                winutil.user32.IsWindowEnabled(erow[2]))
        if main:
            info["main_enabled"] = bool(
                winutil.user32.IsWindowEnabled(main[2]))
        print(f"{LOG} {tag} export_enabled={info['export_enabled']} "
              f"main_enabled={info['main_enabled']}")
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
    return info


def switch_to_prepare(session):
    """Slicing switches the app to Preview; the topbar File offsets only
    work on Prepare. Click the frame's Prepare tab (same recipe as m8x_217)."""
    from harness import export_util, winutil
    for t, r, h in export_util._children_texts(session.hwnd):
        if t.strip().lower() == "prepare":
            cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
            winutil.real_click_screen(cx, cy)
            time.sleep(2.0)
            print(f"{LOG} switched to Prepare @({cx},{cy})")
            return True
    print(f"{LOG} Prepare tab not found")
    return False


def state_for(rows, needle):
    for label, st in rows.items():
        if needle in label.lower():
            return label, st
    return None, None


def main() -> int:
    import argparse

    import m7_common as m7
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=MODEL)
    args = ap.parse_args()
    results = {}
    session = boot_session(args, model=args.model)
    try:
        m7.ensure_maximized(session)

        # model must be on the plate but NOT sliced
        deadline = time.monotonic() + 180
        frac = 0.0
        blobs = 0
        while time.monotonic() < deadline:
            frac = m7.model_colored_frac(session)
            blobs = m7.blob_count(session)
            if frac >= 0.0015 and blobs >= 1:
                break
            time.sleep(1.5)
        print(f"{LOG} model arrival: frac={frac:.3%} blobs={blobs}")
        results["模型载入（未切片）"] = (
            f"PASS (frac={frac:.3%}, blobs={blobs})"
            if frac >= 0.0015 and blobs >= 1
            else f"FAIL (frac={frac:.3%}, blobs={blobs})")
        if not results["模型载入（未切片）"].startswith("PASS"):
            return m7.m7_verdict(results)

        pre_top = topbar_export_dropdown(session, "pre")
        results["未切片：顶栏 Export 下拉可打开"] = (
            "PASS" if pre_top["popup"] else "FAIL")
        results["未切片：顶栏 Export 项灰置"] = (
            "PASS (row/main disabled)"
            if (pre_top.get("export_enabled") is False
                or pre_top.get("main_enabled") is False)
            else f"FAIL (export_enabled={pre_top.get('export_enabled')}, "
                 f"main_enabled={pre_top.get('main_enabled')}, "
                 f"rows={[(t) for t, _r, _h in pre_top['rows']]})")

        before = export_states(session)
        results["导出菜单可打开"] = "PASS" if before else "FAIL"
        if not before:
            return m7.m7_verdict(results)
        grayed = {}
        missing = []
        for needle in TARGETS:
            label, st = state_for(before, needle)
            if st is None:
                missing.append(needle)
                continue
            grayed[label] = bool(st & (MF_GRAYED | MF_DISABLED))
        print(f"{LOG} pre-slice grayed={grayed}")
        results["未切片：切片导出条目置灰"] = (
            "PASS (" + ", ".join(f"{k}:{'grayed' if v else 'enabled'}"
                                 for k, v in grayed.items()) + ")"
            if not missing and all(grayed.values())
            else f"FAIL (grayed={grayed}, missing={missing})")

        # slice
        if not m7.op_slice(session, results, key="切片完成"):
            return m7.m7_verdict(results)

        prep_ok = switch_to_prepare(session)
        results["切片后切回 Prepare"] = "PASS" if prep_ok else "FAIL"
        if not prep_ok:
            return m7.m7_verdict(results)

        post_top = topbar_export_dropdown(session, "post")
        results["切片后：顶栏 Export 下拉可打开"] = (
            "PASS" if post_top["popup"] else "FAIL")
        results["切片后：顶栏 Export 项可用"] = (
            "PASS (row/main enabled)"
            if (post_top.get("export_enabled") is True
                and post_top.get("main_enabled") is True)
            else f"FAIL (export_enabled={post_top.get('export_enabled')}, "
                 f"main_enabled={post_top.get('main_enabled')}, "
                 f"rows={[(t) for t, _r, _h in post_top['rows']]})")

        after = export_states(session)
        results["切片后导出菜单可打开"] = "PASS" if after else "FAIL"
        if not after:
            return m7.m7_verdict(results)
        enabled = {}
        missing = []
        for needle in TARGETS:
            label, st = state_for(after, needle)
            if st is None:
                missing.append(needle)
                continue
            enabled[label] = not bool(st & (MF_GRAYED | MF_DISABLED))
        print(f"{LOG} post-slice enabled={enabled}")
        results["切片后：切片导出条目恢复可用"] = (
            "PASS (" + ", ".join(f"{k}:{'enabled' if v else 'grayed'}"
                                 for k, v in enabled.items()) + ")"
            if not missing and all(enabled.values())
            else f"FAIL (enabled={enabled}, missing={missing})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
