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

        # 3) plate empty-area right click -> Delete All
        pre_frac = frac2
        deleted = m7.context_click_row(
            session, "bed", "Delete All",
            success_fn=lambda: m7.model_colored_frac(session)
            < m7.EMPTY_BED_FLOOR,
            label="bed-delete-all")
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
        mdu._send_keys([(0x11, False), (0x5A, False), (0x5A, True),
                        (0x11, True)])
        time.sleep(2.5)
        undo_frac = m7.model_colored_frac(session)
        undo_blobs = m7.blob_count(session)
        print(f"{LOG} after undo: frac={undo_frac:.3%} "
              f"blobs={undo_blobs}")
        results["Ctrl+Z 撤销恢复"] = (
            f"PASS (frac={undo_frac:.3%}, blobs={undo_blobs})"
            if undo_frac > m7.EMPTY_BED_FLOOR + 0.001 and undo_blobs >= 1
            else f"FAIL (frac={undo_frac:.3%}, blobs={undo_blobs})")
        results["恢复后接近删除前"] = (
            f"PASS (frac {pre_frac:.3%}->{undo_frac:.3%})"
            if undo_frac >= pre_frac * 0.8
            else f"FAIL (pre={pre_frac:.3%}, undo={undo_frac:.3%})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
