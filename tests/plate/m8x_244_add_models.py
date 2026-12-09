#!/usr/bin/env python3
# m8x_244_add_models.py — 飞书基线 #244（打印板右键菜单, P1）
# feishu: baseline#244
# 行文: 打印板空白处右键 → 添加模型 → 文件对话框选 cube_20mm.stl 并打开
# 预期: 弹出文件选择对话框（格式含 STL/3MF/OBJ 等），模型导入当前盘，尺寸正确
#
# 断言：菜单行 Add Models → 真点击后弹 #32770 文件对话框（标题列出
# 3mf/stl/svg/obj/amf 格式）→ 填 cube_20mm_binary.stl → Import Model 对话框
# 收尾 → Objects 树 rows=1 → 存盘 3mf：20×20×20、min_z≈0、贴盘 400 mm²
# → 信息面板 "cube_20mm_binary.stl ... 20 x 20 x 20 mm"（尺寸正确）。
#
# 录像: artifacts/shots/m8x_244_add_models/m8x_244_add_models_run.mp4
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x244]"
CUBE20 = HERE / "fixtures" / "cube_20mm_binary.stl"


def main() -> int:
    import argparse
    import ctypes

    import m7_common as m7
    import m8x_240_arrange_plate as c240
    import m8x_241_auto_orient as c241
    from harness import export_util, import_util, winutil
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
        has_row = any("add models" in (l or "").lower() for l in labels)
        print(f"{LOG} plate menu rows={labels}")
        results["打印板右键菜单含 添加模型"] = "PASS" if has_row else "FAIL"
        if not has_row:
            return m7.m7_verdict(results)

        hwnd, hmenu = menu
        idx = m7.click_menu_row(session, hwnd, hmenu, "Add Models")
        results["点击 添加模型"] = (
            f"PASS (row={idx})" if idx is not None else "FAIL")
        if idx is None:
            m7.dismiss_menus(session)
            return m7.m7_verdict(results)

        dlg = m7.wait_dialog(session.pid, timeout_s=10.0)
        title = dlg[1] if dlg else ""
        print(f"{LOG} file dialog={title!r}")
        fmt_ok = any(k in title.lower() for k in ("stl", "3mf", "obj"))
        results["弹出文件选择对话框（含格式列表）"] = (
            f"PASS ({title!r})" if dlg and fmt_ok
            else f"FAIL (dlg={dlg and dlg[1]!r})")
        if not (dlg and fmt_ok):
            m7.dismiss_menus(session)
            return m7.m7_verdict(results)

        edit = export_util.find_edit(dlg[3])
        results["对话框含文件名输入框"] = (
            "PASS" if edit else "FAIL (no Edit)")
        if edit is None:
            m7.dismiss_menus(session)
            return m7.m7_verdict(results)
        winutil.select_all(edit)
        winutil.msg_text(edit, str(CUBE20))
        ctypes.WinDLL("user32").SendMessageW(dlg[3], 0x0111, 1, 0)  # IDOK
        import_util.accept_import_dialog(session, timeout_s=6.0)
        time.sleep(2.5)

        n = c241.object_rows(session)
        results["模型导入当前盘（1 个对象）"] = (
            f"PASS (rows={n})" if n == 1 else f"FAIL (rows={n})")

        proj = Path(args.datadir).parent / "m8x_244_cube.3mf"
        if not c241.save_project(session, proj):
            results["另存工程"] = "FAIL"
            return m7.m7_verdict(results)
        items = c241.parse_project(proj)
        print(f"{LOG} project items={items}")
        dims_ok = (len(items) == 1
                   and items[0]["dims"] == (20.0, 20.0, 20.0)
                   and abs(items[0]["min_z"]) <= 0.5
                   and items[0]["contact"] >= 0.9 * 400)
        results["尺寸正确且贴合盘面（20×20×20，400mm²）"] = (
            f"PASS ({items[0]})" if dims_ok else f"FAIL (items={items})")

        sel = m7.object_selected(session)
        if not sel:
            sel = m7.select_object_strict(session) is not None
        info = m7.object_info_text(session)
        print(f"{LOG} selected={sel} info={info[:90]!r}")
        info_ok = ("cube_20mm" in info.lower()
                   and "20 x 20" in info.lower())
        results["信息面板尺寸正确（可编辑）"] = (
            f"PASS ({info[:56]!r})"
            if sel and info_ok
            else f"FAIL (selected={sel}, info={info[:70]!r})")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
