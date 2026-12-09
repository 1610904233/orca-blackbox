#!/usr/bin/env python3
# m8x_248_delete.py — 飞书基线 #248（模型右键菜单, P1）
# feishu: baseline#248
# 行文: 盘上有对象 A → 选中 A 右键 → 删除 → 观察盘面与对象列表
# 预期: 对象 A 被删除，无残留、无报错；可 Ctrl+Z 撤销
#
# 断言：对象菜单含 Delete → 点击后 Objects 树 rows=0、存盘 3mf 无任何
# build item（无残留）、无错误弹窗 → 画布聚焦 + Ctrl+Z → 树 rows=1、
# 存盘 3mf 恢复 1 个对象且 12 元变换与删除前逐位一致。
#
# 录像: artifacts/shots/m8x_248_delete/m8x_248_delete_run.mp4
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x248]"


def sig(m):
    return tuple(round(v, 3) for v in m)


def open_delete_menu(session):
    import m7_common as m7
    import m8x_152 as c152
    from harness import winutil

    winutil.force_set_foreground(session.hwnd)
    for cx, cy in ((1173, 536), (1172, 521), (1173, 550), (1160, 530),
                   (1185, 530), (1150, 545), (1195, 545)):
        sx, sy = m7.client(session, cx, cy)
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(0.3)
        winutil.real_click_screen(sx, sy)
        time.sleep(0.5)
        winutil.real_right_click_screen(sx, sy)
        got = c152._poll_menu_at(session, sx, sy, timeout_s=2.5)
        if not got:
            continue
        rows = [l for _i, l in m7.list_menu(got[1])]
        if any("delete" in (r or "").lower() for r in rows):
            print(f"{LOG} object menu @({cx},{cy}) rows={rows[:12]} ...")
            return got
        print(f"{LOG} @({cx},{cy}) non-object menu {rows[:4]}")
        m7.dismiss_menus(session)
    return None


def ctrl_z():
    from harness import mix_dialog_util as mdu
    mdu._send_keys([(0x11, False), (0x5A, False), (0x5A, True),
                    (0x11, True)])


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_188 as c188
    import m8x_241_auto_orient as c241
    from harness import winutil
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

        ok = m7.op_add_primitive(session, "cube")
        time.sleep(1.5)
        results["盘上添加对象 A（Cube）"] = "PASS" if ok else "FAIL"
        if not ok:
            return m7.m7_verdict(results)

        p0 = Path(args.datadir).parent / "m8x_248_p0.3mf"
        if not c241.save_project(session, p0):
            results["另存 P0"] = "FAIL"
            return m7.m7_verdict(results)
        items0, _plates0 = c188.project_geom(p0)
        print(f"{LOG} P0 items={ {k: v[1] for k, v in items0.items()} }")
        results["P0 基线（1 个对象）"] = (
            f"PASS (items={sorted(items0)})" if len(items0) == 1
            else f"FAIL (items={sorted(items0)})")
        if len(items0) != 1:
            return m7.m7_verdict(results)
        a_id = next(iter(items0))

        menu = open_delete_menu(session)
        results["对象右键菜单含 删除"] = "PASS" if menu else "FAIL"
        if not menu:
            return m7.m7_verdict(results)
        idx = m7.click_menu_row(session, menu[0], menu[1], "Delete")
        m7.dismiss_menus(session)
        results["点击 删除"] = (
            f"PASS (row={idx})" if idx is not None else "FAIL")
        if idx is None:
            return m7.m7_verdict(results)
        time.sleep(2.0)

        rows1 = c241.object_rows(session)
        results["删除后对象列表无残留（rows=0）"] = (
            f"PASS (rows={rows1})" if rows1 == 0 else f"FAIL (rows={rows1})")
        dlg = m7.wait_dialog(session.pid, timeout_s=1.5)
        results["无报错弹窗"] = (
            "PASS (no dialog)" if not dlg else f"FAIL ({dlg[1]!r})")
        p1 = Path(args.datadir).parent / "m8x_248_p1.3mf"
        if not c241.save_project(session, p1):
            results["另存 P1"] = "FAIL"
            return m7.m7_verdict(results)
        items1, _plates1 = c188.project_geom(p1)
        print(f"{LOG} P1 items={sorted(items1)}")
        results["删除后工程无对象定义（items=0）"] = (
            f"PASS (items={sorted(items1)})" if len(items1) == 0
            else f"FAIL (items={sorted(items1)})")

        # Ctrl+Z: focus the plater canvas first (foreground alone does not
        # move keyboard focus; measured 09-2x in m8x_239)
        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.4)
        sx, sy = m7.client(session, 600, 400)
        winutil.real_click_screen(sx, sy)
        time.sleep(0.6)
        undos = 0
        rows2 = 0
        for _ in range(3):
            undos += 1
            ctrl_z()
            time.sleep(2.0)
            rows2 = c241.object_rows(session)
            print(f"{LOG} after undo {undos}: rows={rows2}")
            if rows2 >= 1:
                break
        results["Ctrl+Z 撤销恢复（1 个对象）"] = (
            f"PASS ({undos}x, rows={rows2})" if rows2 == 1
            else f"FAIL (rows={rows2})")

        p2 = Path(args.datadir).parent / "m8x_248_p2.3mf"
        if not c241.save_project(session, p2):
            results["另存 P2"] = "FAIL"
            return m7.m7_verdict(results)
        items2, _plates2 = c188.project_geom(p2)
        print(f"{LOG} P2 items={ {k: v[1] for k, v in items2.items()} }")
        restored = (len(items2) == 1
                    and next(iter(items2.values()))[1] == items0[a_id][1]
                    and sig(next(iter(items2.values()))[0])
                    == sig(items0[a_id][0]))
        results["撤销后 A 变换一致"] = "PASS" if restored else "FAIL"
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
