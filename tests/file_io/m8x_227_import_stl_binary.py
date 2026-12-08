#!/usr/bin/env python3
# m8x_227_import_stl_binary.py — 飞书基线 #227（文件导入导出, P0）
# feishu: baseline#227
# 行文步骤: 文件 -> 导入 -> 导入 3MF/STL/STEP/SVG/OBJ/AMF... -> 选择二进制
#           20mm 立方体 STL -> 观察盘区与右侧对象列表
# 预期: 1) 文件选择框出现，格式支持 STL
#       2) 模型出现在盘上，尺寸 20×20×20mm
#       3) 对象列表新增 1 个对象，可选中/平移/旋转
#
# 录像: artifacts/shots/m8x_227_import_stl_binary/
#       m8x_227_import_stl_binary_run.mp4
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x227]"
STL = HERE / "fixtures" / "cube_20mm_binary.stl"


def main() -> int:
    import argparse
    import ctypes

    import m7_common as m7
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

        # 1) 文件 -> 导入 -> 导入 3MF/STL/... -> 原生打开对话框
        dispatched, dlg = m7.file_menu_dispatch(
            session, "stl", expect_dialog=True, via="Import")
        print(f"{LOG} import dispatch={dispatched} dialog={dlg and dlg[1]!r}")
        results["文件→导入菜单分发"] = "PASS" if dispatched else "FAIL"
        results["文件选择框弹出"] = (
            f"PASS ({dlg[1]!r})" if dlg else "FAIL")
        if not (dispatched and dlg):
            return m7.m7_verdict(results)

        # 原生对话框的筛选器文案不一定作为子控件文本暴露；有 STL 字样就留证。
        texts = [t for t, _r, _h in export_util._children_texts(dlg[3])]
        stl_filter = [t for t in texts if "stl" in (t or "").lower()]
        print(f"{LOG} dialog texts with stl: {stl_filter}")

        edit = export_util.find_edit(dlg[3])
        results["文件名输入框"] = "PASS" if edit else "FAIL"
        if edit is None:
            return m7.m7_verdict(results)
        winutil.select_all(edit)
        winutil.msg_text(edit, str(STL))
        ctypes.WinDLL("user32").SendMessageW(dlg[3], 0x0111, 1, 0)  # IDOK

        # 2) 2.5.0 的两步 Import Model 对话框（Color Simplification Next ->
        #    Filament Mapping Confirm）；没有该对话框的旧流程也继续。
        im_dlg = import_util.find_import_dialog(session, timeout_s=8.0)
        if im_dlg is None:
            results["Import Model 对话框"] = "PASS (无该对话框，旧流程)"
        else:
            im_ok = import_util.accept_import_dialog(session, timeout_s=1.0)
            results["Import Model 对话框"] = (
                "PASS (Next→Confirm)" if im_ok else "FAIL (未关闭)")

        # 3) 对象列表：Process -> Objects 标签页出现模型行并选中
        import m8x_152 as c152
        row = None
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            row = c152.objects_tab_select(session)
            if row:
                break
            time.sleep(2.0)
        print(f"{LOG} objects tab row={row}")
        results["对象列表新增 1 个对象"] = (
            f"PASS (row @{row})" if row else "FAIL (no object row)")

        info = m7.object_info_text(session)
        print(f"{LOG} object info: {info[:140]!r}")
        name_ok = "cube_20mm_binary" in (info or "").lower()
        results["模型导入并显示"] = (
            f"PASS ({info[:50]!r})" if name_ok
            else f"FAIL ({info[:90]!r})")
        m = re.search(
            r"Size[:\s]*([\d.]+)\s*[x×]\s*([\d.]+)\s*[x×]\s*([\d.]+)",
            info or "", re.I)
        size_ok = bool(m) and all(
            abs(float(x) - 20.0) <= 0.5 for x in m.groups())
        results["尺寸 20×20×20mm"] = (
            f"PASS ({m.group(0)})" if size_ok else f"FAIL ({info[:90]!r})")

        results["可选中（object-info 面板）"] = (
            "PASS" if m7.object_selected(session) else "FAIL")

        # 4) 可平移：Move X=120（保持在 270mm 盘内；X=5 会把 20mm 立方体
        #    推到盘边，触发 "laid over plate boundaries" 错误并阻塞后续操作）
        ok_m, txt_m = m7.op_gizmo_field(
            session, lambda t: "move" in t, "position", 0, "120")
        print(f"{LOG} move X=120 ok={ok_m} read={txt_m!r}")
        results["可平移（Move X=120 回读）"] = (
            f"PASS (read={txt_m!r})"
            if ok_m and str(txt_m).startswith("120")
            else f"FAIL (read={txt_m!r})")

        # 5) 可旋转：打开 Rotate 面板，确认 relative/absolute 两行 X/Y/Z
        #    字段齐全（对象已选中，gizmo 箭头 + 面板在录屏中可见）。2.5.0
        #    上第三列 Z 的 OCR 会整列丢失，角度输入的专项验证由
        #    m8x_156/m8x_191 覆盖；本条只验导入对象的旋转能力入口。
        rx, _rtip = m7.find_slot(session, lambda t: "rotate" in t)
        if rx is not None:
            m7.click_slot(session, rx)
            time.sleep(1.2)
        boxes = m7.gizmo_row_boxes(session, "rotate")
        print(f"{LOG} rotate boxes={boxes}")
        results["可旋转（Rotate 面板 X/Y/Z 字段）"] = (
            f"PASS ({len(boxes)} cells)" if len(boxes) >= 6
            else f"FAIL (boxes={boxes})")

        # 6) 盘上只有这 1 个对象（对象形状 blob；gizmo 面板已关）
        import m8x_158 as c158
        objs = c158.object_blobs(session)
        print(f"{LOG} object blobs={objs}")
        results["盘上 1 个模型"] = (
            f"PASS ({len(objs)} blob)" if len(objs) == 1
            else f"FAIL (blobs={objs})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
