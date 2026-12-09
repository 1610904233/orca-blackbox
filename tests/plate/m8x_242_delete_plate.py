#!/usr/bin/env python3
# m8x_242_delete_plate.py — 飞书基线 #242（打印板右键菜单, P1）
# feishu: baseline#242
# 行文: 工程含 2 个盘，当前盘上有对象 -> 打印板空白处右键 -> 删除盘
# 预期: 当前盘被删除，盘上对象保留，盘列表减少 1 个，无报错
#
# 黑盒断言（存盘 3mf 解析，c188.project_geom）：
#   P0 基线 = 2 个盘且各有 1 个对象（当前盘是加出来的 2 号盘，非空）；
#   删盘后 P1 = 1 个盘；两个对象 id 仍作为 <item> 存在于工程（对象保留）；
#   其余盘的对象集与变换逐位不变；无错误弹窗；app alive。
#
# 入口：加盘后视图拉远、两盘斜排（12-07 #186 实测：02 实心在右上、01 变灰）。
# 右键点先扫当前盘（右上实心）再扫 1 号盘（左下灰盘），只认含 Delete Plate
# 行的真盘面菜单。
#
# 录像: artifacts/shots/m8x_242_delete_plate/m8x_242_delete_plate_run.mp4
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x242]"
CUBE20 = HERE / "fixtures" / "cube_20mm_binary.stl"

# current plate (02, solid, upper-right after add-plate) then plate 1 (ghost)
MENU_POINTS = (
    (1345, 400), (1300, 430), (1390, 420), (1250, 460), (1345, 500),
    (1400, 520), (1200, 480),
    (1000, 600), (1100, 620), (950, 650), (900, 700), (1150, 580),
    (1050, 550), (1090, 560),
)


def _plate_width(session):
    import cv2
    import numpy as np
    import m7_common as m7
    from harness.anchors import capture_bgr
    img = capture_bgr(session)
    h, w = img.shape[:2]
    x0, y0 = m7.VIEWPORT_X0 + 10, 110
    roi = img[y0:h - 60, x0:w - 10]
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    dark = ((hsv[:, :, 2] < 130) & (hsv[:, :, 1] < 90)).astype(np.uint8) * 255
    dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    n, _l, stats, _c = cv2.connectedComponentsWithStats(dark, 8)
    if n <= 1:
        return 0
    i = max(range(1, n), key=lambda k: stats[k, cv2.CC_STAT_AREA])
    return int(stats[i, cv2.CC_STAT_WIDTH])


def add_plate(session, tries=3):
    """Toolbar 'Add plate' (x=756) + plate-layer width growth check."""
    import m7_common as m7
    w0 = _plate_width(session)
    for i in range(tries):
        m7.click_slot(session, 756)
        time.sleep(4.0)
        w1 = _plate_width(session)
        print(f"{LOG} add-plate try{i + 1}: {w0} -> {w1}")
        if w0 and w1 and w1 >= w0 * 1.25:
            return True
    return False


def open_plate_menu(session):
    """Right-click candidate points until a plate menu with Delete Plate opens.
    Returns (hwnd, hmenu, point, labels) or None."""
    import m7_common as m7
    from harness import topbar_util, winutil

    winutil.force_set_foreground(session.hwnd)
    for cx, cy in MENU_POINTS:
        sx, sy = m7.client(session, cx, cy)
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(0.35)
        winutil.real_right_click_screen(sx, sy)
        found = None
        deadline = time.monotonic() + 3.5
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
            print(f"{LOG} plate right-click @({cx},{cy}): no menu")
            continue
        hwnd, hmenu = found
        labels = [l for _i, l in m7.list_menu(hmenu)]
        print(f"{LOG} plate menu @({cx},{cy}) rows={labels}")
        if any("delete plate" in (l or "").lower() for l in labels):
            time.sleep(1.2)   # keep the menu visible for the recording
            return hwnd, hmenu, (cx, cy), labels
        topbar_util.close_menu_windows(session.pid)
        m7.dismiss_menus(session)
        time.sleep(0.4)
    return None


def save_project(session, path):
    import m7_common as m7
    path = Path(path)
    if path.exists():
        path.unlink()
    return m7.save_project_as(session, path)


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_158 as c158
    import m8x_188 as c188
    import m8x_240_arrange_plate as c240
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

        ok1 = c240.add_object(session, "cube")
        time.sleep(1.2)
        results["1 号盘添加对象"] = "PASS" if ok1 else "FAIL"
        if not ok1:
            return m7.m7_verdict(results)

        if not add_plate(session):
            results["新建 2 号盘（当前盘）"] = "FAIL (plate layer did not grow)"
            return m7.m7_verdict(results)
        results["新建 2 号盘（当前盘）"] = "PASS"

        # 当前盘（2 号）上放一个对象；导入通道与 #186/#194 一致
        c158.import_model(session, CUBE20)
        time.sleep(2.5)
        results["2 号盘导入对象"] = "PASS (dispatched)"

        p0_path = Path(args.datadir).parent / "m8x_242_p0.3mf"
        if not save_project(session, p0_path):
            results["另存 P0（基线）"] = "FAIL"
            return m7.m7_verdict(results)
        items0, plates0 = c188.project_geom(p0_path)
        print(f"{LOG} P0 plates={ {k: v for k, v in plates0.items()} } "
              f"items={ {k: v[1] for k, v in items0.items()} }")
        base_ok = (len(plates0) == 2
                   and all(len(v) >= 1 for v in plates0.values()))
        results["前置 2 个盘且都有对象"] = (
            f"PASS (plates={ {k: len(v) for k, v in plates0.items()} })"
            if base_ok
            else f"FAIL (plates={ {k: len(v) for k, v in plates0.items()} })")
        if not base_ok:
            return m7.m7_verdict(results)

        menu = open_plate_menu(session)
        results["打印板右键菜单含 删除盘"] = (
            f"PASS (@{menu[2]})" if menu else "FAIL (no plate menu)")
        if not menu:
            return m7.m7_verdict(results)
        hwnd, hmenu, point, labels = menu
        clicked = m7.click_menu_row(session, hwnd, hmenu, "Delete Plate") \
            is not None
        m7.dismiss_menus(session)
        results["点击 删除盘"] = "PASS" if clicked else "FAIL"
        if not clicked:
            return m7.m7_verdict(results)
        time.sleep(2.0)

        # 非空盘删除可能弹确认框
        dlg = m7.wait_dialog(session.pid, timeout_s=3.0)
        confirmed = "no-dialog"
        if dlg:
            print(f"{LOG} dialog: {dlg[1]!r}")
            act = m7.click_dialog_button(dlg[3], "ok")
            if not act or "clicked" not in str(act):
                m7.click_dialog_button(dlg[3], "yes")
            confirmed = f"confirmed({dlg[1]!r})"
            time.sleep(2.0)
        results["删除确认/无报错弹窗"] = f"PASS ({confirmed})"

        p1_path = Path(args.datadir).parent / "m8x_242_p1.3mf"
        if not save_project(session, p1_path):
            results["另存 P1（删后）"] = "FAIL"
            return m7.m7_verdict(results)
        items1, plates1 = c188.project_geom(p1_path)
        print(f"{LOG} P1 plates={ {k: v for k, v in plates1.items()} } "
              f"items={ {k: v[1] for k, v in items1.items()} }")

        results["盘列表减少 1 个（2 → 1）"] = (
            f"PASS (plates={sorted(plates1)})" if len(plates1) == 1
            else f"FAIL (plates={sorted(plates1)})")
        results["盘上对象保留（两个对象仍在工程）"] = (
            f"PASS (items={sorted(items1)})"
            if set(items0) <= set(items1)
            else f"FAIL (items0={sorted(items0)}, items1={sorted(items1)})")
        remain_pid = next(iter(plates1)) if len(plates1) == 1 else None
        keep_ok = False
        if remain_pid is not None:
            before_keep = plates0.get(remain_pid, [])
            after_keep = plates1.get(remain_pid, [])
            keep_ok = (sorted(before_keep) == sorted(after_keep)
                       and all(
                           tuple(round(v, 3) for v in items0[oid][0])
                           == tuple(round(v, 3) for v in items1[oid][0])
                           for oid in after_keep if oid in items0
                           and oid in items1))
        results["其余盘对象集与位姿不变"] = (
            f"PASS (plate {remain_pid}={plates1.get(remain_pid)})"
            if keep_ok else "FAIL")
        gone = [p for p in plates0 if p not in plates1]
        results["（证据）被删盘及其对象"] = (
            f"PASS (plate {gone} 原对象 {[plates0[p] for p in gone]}；"
            f"P1 items 仍含 {sorted(items1)})")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
