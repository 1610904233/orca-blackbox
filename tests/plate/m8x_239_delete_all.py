#!/usr/bin/env python3
# m8x_239_delete_all.py — 飞书基线 #239（打印板右键菜单, P1）
# feishu: baseline#239
# 行文: 盘上有 2 个及以上对象 -> 打印板空白处右键 -> 点击「删除所有」
#       -> 盘面清空；Ctrl+Z 撤销恢复
# 预期: 所有对象被删除、盘面清空；可通过 Ctrl+Z 撤销恢复
#
# 录像: artifacts/shots/m8x_239_delete_all/m8x_239_delete_all_run.mp4
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x239]"
MODEL = HERE / "fixtures" / "cube20.stl"


def open_plate_menu(session):
    """Right-click an EMPTY spot ON the plate (not the gray background).

    The shared m7.open_context_menu(bed) points are calibrated for a
    different layout (x≈490 = off the plate on 2.5.0 maximized), so they
    return the outside menu (Add Primitive/Show Labels). The plate menu with
    Select All/Delete All requires a point inside the bed grid."""
    import m7_common as m7
    from harness import topbar_util, winutil

    winutil.force_set_foreground(session.hwnd)
    for cx, cy in ((1090, 560), (1050, 600), (1000, 620),
                   (1150, 620), (1050, 650), (1100, 680)):
        sx, sy = m7.client(session, cx, cy)
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(0.3)
        winutil.real_click_screen(sx, sy)
        time.sleep(0.4)
        for _try in range(2):
            winutil.real_right_click_screen(sx, sy)
            found = None
            deadline = time.monotonic() + 4.0
            while time.monotonic() < deadline and not found:
                for m in topbar_util._enum_menu_windows(session.pid):
                    rect, hwnd = m[:4], m[4]
                    if (rect[0] - 30 <= sx <= rect[2] + 30
                            and rect[1] - 30 <= sy <= rect[3] + 30):
                        found = (hwnd, topbar_util.menu_hmenu(hwnd))
                        break
                if not found:
                    time.sleep(0.25)
            if not found:
                print(f"{LOG} plate right-click @({cx},{cy}) try{_try + 1}: no menu")
                time.sleep(0.5)
                continue
            hwnd, hmenu = found
            labels = [l for _i, l in m7.list_menu(hmenu)]
            print(f"{LOG} plate menu @({cx},{cy}) rows={labels}")
            if any("delete all" in (l or "").lower() for l in labels):
                time.sleep(1.5)   # keep the menu visible for the recording
                return hwnd, hmenu
            topbar_util.close_menu_windows(session.pid)
            m7.dismiss_menus(session)
            break
        time.sleep(0.5)
    return None


def main() -> int:
    import argparse

    import m7_common as m7
    from harness import mix_dialog_util as mdu, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=MODEL)
    args = ap.parse_args()
    results = {}
    session = boot_session(args, model=args.model)
    try:
        m7.ensure_maximized(session)

        # 1) one CLI model on the plate
        deadline = time.monotonic() + 180
        frac = 0.0
        blobs = 0
        while time.monotonic() < deadline:
            frac = m7.model_colored_frac(session)
            blobs = m7.blob_count(session)
            if frac >= 0.0015 and blobs >= 1:
                break
            time.sleep(1.5)
        print(f"{LOG} model1: frac={frac:.3%} blobs={blobs}")
        results["初始模型载入"] = (
            f"PASS (frac={frac:.3%}, blobs={blobs})"
            if frac >= 0.0015 and blobs >= 1
            else f"FAIL (frac={frac:.3%}, blobs={blobs})")
        if not results["初始模型载入"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 2) add a second object (bed menu Add Primitive, toolbar fallback).
        # The shared op_add_primitive gate is +0.1pp; the second 20mm cube in
        # this view grows only ~0.08pp (measured 0.210%->0.290%), so use the
        # blob increment as the second signal.
        frac1 = frac
        blobs_before = blobs
        added = m7.context_click_row(
            session, "bed", "cube", via="Add Primitive",
            success_fn=lambda: (m7.model_colored_frac(session)
                                > frac1 + 0.0003
                                or m7.blob_count(session) > blobs_before),
            label="add-cube2")
        if not added:
            added = m7.add_primitive_via_toolbar(session, "cube")
        time.sleep(1.5)
        frac2 = m7.model_colored_frac(session)
        blobs2 = m7.blob_count(session)
        print(f"{LOG} model2: added={added} frac={frac2:.3%} blobs={blobs2}")
        results["添加第二个对象"] = (
            f"PASS (frac {frac1:.3%}->{frac2:.3%}, blobs={blobs2})"
            if added and frac2 >= frac1 + 0.0005
            else f"FAIL (added={added}, frac {frac1:.3%}->{frac2:.3%})")
        if not results["添加第二个对象"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 3) plate empty-area right click (ON the bed grid) -> Delete All
        pre_frac = frac2
        menu = open_plate_menu(session)
        results["打印板右键菜单含 Delete All"] = (
            "PASS" if menu else "FAIL")
        deleted = False
        if menu:
            hwnd, hmenu = menu
            if m7.click_menu_row(session, hwnd, hmenu, "Delete All") is not None:
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    if m7.model_colored_frac(session) < m7.EMPTY_BED_FLOOR:
                        deleted = True
                        break
                    time.sleep(1.0)
            m7.dismiss_menus(session)
        results["右键「Delete All」清空盘面"] = (
            "PASS" if deleted else "FAIL")
        post_frac = m7.model_colored_frac(session)
        post_blobs = m7.blob_count(session)
        print(f"{LOG} after delete-all: frac={post_frac:.3%} "
              f"blobs={post_blobs}")
        results["清空后盘面为空"] = (
            f"PASS (frac={post_frac:.3%}, blobs={post_blobs})"
            if post_frac < m7.EMPTY_BED_FLOOR and post_blobs == 0
            else f"FAIL (frac={post_frac:.3%}, blobs={post_blobs})")
        if not deleted:
            return m7.m7_verdict(results)

        # 4) Ctrl+Z undo restores the objects
        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.4)
        sx, sy = m7.client(session, 600, 400)   # focus the plater canvas
        winutil.real_click_screen(sx, sy)
        time.sleep(0.6)
        # Delete All may push one undo entry per object; press Ctrl+Z until
        # the plate is back near the pre-delete fraction (max 3).
        # Focus the plater FIRST: force_set_foreground alone does not give
        # the canvas keyboard focus, and Ctrl+Z is then swallowed.
        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.4)
        sx, sy = m7.client(session, 600, 400)
        winutil.real_click_screen(sx, sy)
        time.sleep(0.6)
        undo_frac = 0.0
        undo_blobs = 0
        undos = 0
        for _ in range(3):
            undos += 1
            # Do NOT re-grant foreground here: SetForegroundWindow moves the
            # keyboard focus off the canvas and Ctrl+Z is swallowed.
            mdu._send_keys([(0x11, False), (0x5A, False), (0x5A, True),
                            (0x11, True)])
            time.sleep(2.0)
            undo_frac = m7.model_colored_frac(session)
            undo_blobs = m7.blob_count(session)
            print(f"{LOG} after undo {undos}: frac={undo_frac:.3%} "
                  f"blobs={undo_blobs}")
            if undo_frac >= pre_frac * 0.9:
                break
        results["Ctrl+Z 撤销恢复"] = (
            f"PASS ({undos}x, frac={undo_frac:.3%}, blobs={undo_blobs})"
            if undo_frac > m7.EMPTY_BED_FLOOR + 0.001 and undo_blobs >= 1
            else f"FAIL ({undos}x, frac={undo_frac:.3%}, "
                 f"blobs={undo_blobs})")
        results["恢复后接近删除前"] = (
            f"PASS ({undos}x, frac {pre_frac:.3%}->{undo_frac:.3%})"
            if undo_frac >= pre_frac * 0.9
            else f"FAIL (pre={pre_frac:.3%}, undo={undo_frac:.3%})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
