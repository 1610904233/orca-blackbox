#!/usr/bin/env python3
# m8x_240_arrange_plate.py — 飞书基线 #240（打印板右键菜单, P1）
# feishu: baseline#240
# 行文: 盘上有 3 个互相重叠的对象 -> 打印板空白处右键 -> 自动摆放（Arrange）
# 预期: 对象被自动排布，两两不重叠、全部位于盘面边界内，无越界
#
# 录像: artifacts/shots/m8x_240_arrange_plate/m8x_240_arrange_plate_run.mp4
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x240]"
# conservative visible-plate client rect on the 1920x1032 maximized layout
PLATE = (930, 360, 1420, 720)


def _overlap(a, b):
    return not (a[2] <= b[0] or b[2] <= a[0]
                or a[3] <= b[1] or b[3] <= a[1])


def _boxes(objs):
    return [(o[2], o[3], o[4], o[5]) for o in objs]


def _overlap_count(objs):
    bs = _boxes(objs)
    n = 0
    for i in range(len(bs)):
        for j in range(i + 1, len(bs)):
            if _overlap(bs[i], bs[j]):
                n += 1
    return n


def open_plate_menu(session):
    """Right-click an empty spot ON the plate grid and return (hwnd, hmenu).

    Measured 12-09: the plate menu (Select All/Delete All/Arrange/...) only
    appears for a point inside the bed polygon; x≈490 (the shared bed points)
    is outside and yields the Add-only background menu."""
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
                print(f"{LOG} plate right-click @({cx},{cy}) try{_try + 1}: "
                      f"no menu")
                time.sleep(0.5)
                continue
            hwnd, hmenu = found
            labels = [l for _i, l in m7.list_menu(hmenu)]
            print(f"{LOG} plate menu @({cx},{cy}) rows={labels}")
            if any("arrange" in (l or "").lower() for l in labels):
                time.sleep(1.5)   # keep the menu visible for the recording
                return hwnd, hmenu
            topbar_util.close_menu_windows(session.pid)
            m7.dismiss_menus(session)
            break
        time.sleep(0.5)
    return None


def add_object(session, shape="cube"):
    import m7_common as m7
    import m8x_158 as c158

    before = m7.model_colored_frac(session)
    objs_before = len(c158.object_blobs(session))
    ok = m7.op_add_primitive(session, shape)
    if not ok:
        ok = m7.context_click_row(
            session, "bed", shape, via="Add Primitive",
            success_fn=lambda: (m7.model_colored_frac(session)
                                > before + 0.0003
                                or len(c158.object_blobs(session))
                                > objs_before),
            label=f"add-{shape}")
    if not ok:
        ok = m7.add_primitive_via_toolbar(session, shape)
    time.sleep(1.2)
    after = m7.model_colored_frac(session)
    return ok and after > before + 0.0003


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_158 as c158
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        for i in range(1, 4):
            ok = add_object(session, "cube")
            frac = m7.model_colored_frac(session)
            print(f"{LOG} add {i}: ok={ok} frac={frac:.3%}")
            results[f"添加对象 {i}"] = (
                f"PASS (frac={frac:.3%})" if ok
                else f"FAIL (frac={frac:.3%})")
            if not ok:
                return m7.m7_verdict(results)

        pre = c158.object_blobs(session)
        pre_ov = _overlap_count(pre)
        print(f"{LOG} before Arrange: objects={len(pre)} overlaps={pre_ov} "
              f"boxes={_boxes(pre)}")
        results["盘上 3 个对象（前置）"] = (
            f"PASS ({len(pre)})" if len(pre) >= 3
            else f"FAIL (objects={len(pre)})")
        results["前置存在重叠（证据）"] = (
            f"PASS ({pre_ov} pairs)" if pre_ov > 0
            else f"FAIL (no overlap, boxes={_boxes(pre)})")
        if len(pre) < 3:
            return m7.m7_verdict(results)

        menu = open_plate_menu(session)
        results["打印板右键菜单含 Arrange"] = "PASS" if menu else "FAIL"
        clicked = False
        if menu:
            hwnd, hmenu = menu
            clicked = m7.click_menu_row(
                session, hwnd, hmenu, "Arrange") is not None
            m7.dismiss_menus(session)
        results["点击 Arrange"] = "PASS" if clicked else "FAIL"
        if not clicked:
            return m7.m7_verdict(results)

        # wait for the re-layout
        post = pre
        post_ov = pre_ov
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            post = c158.object_blobs(session)
            post_ov = _overlap_count(post)
            print(f"{LOG} after Arrange: objects={len(post)} "
                  f"overlaps={post_ov} boxes={_boxes(post)}")
            if len(post) >= 3 and post_ov == 0:
                break
            time.sleep(1.0)

        results["Arrange 后 3 个对象仍在"] = (
            f"PASS ({len(post)})" if len(post) >= 3
            else f"FAIL (objects={len(post)})")
        results["Arrange 后两两不重叠"] = (
            f"PASS ({post_ov} overlapping pairs)" if post_ov == 0
            else f"FAIL ({post_ov} overlapping pairs)")
        in_bounds = all(PLATE[0] <= cx <= PLATE[2]
                        and PLATE[1] <= cy <= PLATE[3]
                        for cx, cy, *_ in post)
        results["全部位于盘面内"] = (
            "PASS" if in_bounds
            else f"FAIL (objects={[(x, y) for x, y, *_ in post]})")
        changed = _boxes(post) != _boxes(pre)
        results["布局发生变化"] = "PASS" if changed else "FAIL (identical boxes)"
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
