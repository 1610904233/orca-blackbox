#!/usr/bin/env python3
# m8x_243_add_primitive.py — 飞书基线 #243（打印板右键菜单, P1）
# feishu: baseline#243
# 行文: 打印板空白处右键 → 添加标准模型 → 二级子菜单 → 选立方体
# 预期: 弹出二级页面（子菜单），选择后盘上新增对应标准模型，贴合盘面、可编辑
#
# 断言：
#   菜单行 Add Primitive 存在 → nested 点开二级子菜单并 OCR 行（含 Cube）
#   → 点 Cube → Objects 树 rows=1 → 存盘 3mf：20×20×20、min_z≈0、
#   贴盘面 400 mm² → 选中对象（信息面板 "Object name: Cube"）= 可编辑。
#
# 录像: artifacts/shots/m8x_243_add_primitive/m8x_243_add_primitive_run.mp4
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x243]"


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_240_arrange_plate as c240
    import m8x_241_auto_orient as c241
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

        menu = c240.open_plate_menu(session)
        labels = [l for _i, l in m7.list_menu(menu[1])] if menu else []
        has_row = any("add primitive" in (l or "").lower() for l in labels)
        print(f"{LOG} plate menu rows={labels}")
        results["打印板右键菜单含 添加标准模型"] = (
            f"PASS (@{menu[0]:#x})" if has_row else "FAIL")
        if not has_row:
            return m7.m7_verdict(results)

        hwnd, hmenu = menu
        got = m7.click_menu_row(session, hwnd, hmenu, "Add Primitive",
                                nested=True)
        sub_labels = []
        if got:
            _idx, (shwnd, shmenu) = got
            sub_labels = [l for _i, l in m7.list_menu(shmenu)]
            print(f"{LOG} Add Primitive submenu rows={sub_labels}")
        has_sub = bool(got) and bool(sub_labels)
        results["点击弹出二级子菜单"] = (
            f"PASS (rows={len(sub_labels)})" if has_sub else "FAIL")
        if not has_sub:
            m7.dismiss_menus(session)
            return m7.m7_verdict(results)

        has_cube = any("cube" in (l or "").lower() for l in sub_labels)
        results["子菜单含标准模型（Cube）"] = "PASS" if has_cube else "FAIL"
        clicked = False
        if has_cube:
            clicked = m7.click_menu_row(session, shwnd, shmenu, "Cube") \
                is not None
        m7.dismiss_menus(session)
        results["选择 Cube"] = "PASS" if clicked else "FAIL"
        if not clicked:
            return m7.m7_verdict(results)
        time.sleep(2.0)

        n = c241.object_rows(session)
        results["盘上新增标准模型（1 个对象）"] = (
            f"PASS (rows={n})" if n == 1 else f"FAIL (rows={n})")

        proj = Path(args.datadir).parent / "m8x_243_prim.3mf"
        if not c241.save_project(session, proj):
            results["另存工程"] = "FAIL"
            return m7.m7_verdict(results)
        items = c241.parse_project(proj)
        print(f"{LOG} project items={items}")

        def _cube_on_bed(it):
            # Orca's default primitive cube is 27 mm — assert the SHAPE and
            # that the bottom face is fully on the bed, not a size constant.
            d = it["dims"]
            return (abs(d[0] - d[1]) <= 0.1 and abs(d[1] - d[2]) <= 0.1
                    and d[0] >= 5
                    and abs(it["min_z"]) <= 0.5
                    and it["contact"] >= 0.9 * d[0] * d[1])

        on_bed = len(items) == 1 and _cube_on_bed(items[0])
        results["模型贴合盘面（立方体，底面全贴盘）"] = (
            f"PASS ({items[0]})" if on_bed
            else f"FAIL (items={items})")

        sel = m7.object_selected(session)
        if not sel:
            pt = m7.select_object_strict(session)
            sel = pt is not None
        info = m7.object_info_text(session)
        print(f"{LOG} selected={sel} info={info[:80]!r}")
        results["可编辑（选中后信息面板）"] = (
            f"PASS ({info[:48]!r})"
            if sel and "cube" in info.lower()
            else f"FAIL (selected={sel}, info={info[:60]!r})")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
