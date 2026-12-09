#!/usr/bin/env python3
# m8x_250_negative_part.py — 飞书基线 #250（模型右键菜单, P1）
# feishu: baseline#250
# 行文: 盘上有对象 A → 选中 A 右键 → 添加负零件 → 二级页面选形状/文件
#       → 切片观察该区域
# 预期: 弹出二级页面，添加负零件（以不同颜色显示），切片后该区域从主体中挖除
#
# probe_250_negpart 实证：Add Negative Part 子菜单 = Load... + 8 种形状；
# Load... 选 part.stl 后 model_settings.config 出现
# subtype="negative_part" name="part.stl"；画面里负零件为浅灰/白色小块
# （主体为青色）；切片材料量 2535.51 → 2508.62 mm（该区域被挖除）。
#
# 断言：菜单/子菜单 → 负零件登记（negative_part）→ 重切片材料量减少。
#
# 录像: artifacts/shots/m8x_250_negative_part/m8x_250_negative_part_run.mp4
import re
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x250]"
PART = HERE / "fixtures" / "part.stl"


def config_parts(path):
    z = zipfile.ZipFile(path)
    if "Metadata/model_settings.config" not in z.namelist():
        return []
    cfg = z.read("Metadata/model_settings.config").decode("utf-8", "replace")
    out = []
    for m in re.finditer(r'<part id="(\d+)"([^>]*)>(.*?)</part>', cfg, re.S):
        sub = re.search(r'subtype="([^"]+)"', m.group(2))
        name = re.search(r'key="name" value="([^"]+)"', m.group(3))
        out.append((sub.group(1) if sub else "",
                    name.group(1) if name else ""))
    return out


def filament_used_mm(path):
    txt = Path(path).read_text(errors="replace")
    m = re.search(r"; filament used \[mm\]\s*=\s*([0-9.]+)", txt)
    return float(m.group(1)) if m else None


def main() -> int:
    import argparse
    import ctypes

    import m7_common as m7
    import m8x_152 as c152
    import m8x_238_export_gcode_gate as c238
    import m8x_241_auto_orient as c241
    from harness import export_util, import_util, winutil
    from m3_common import add_common_args, boot_session, slice_and_wait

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

        m7.op_add_primitive(session, "cube")
        time.sleep(1.5)

        g0 = Path(args.datadir).parent / "m8x_250_g0.gcode"
        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=120)
        exp0 = export_util.export_gcode(session, g0)
        used0 = filament_used_mm(g0) if exp0 else None
        print(f"{LOG} baseline sliced={sliced0} exported={exp0} "
              f"used={used0}")
        results["基线切片+导出"] = (
            f"PASS (filament={used0}mm)" if sliced0 and exp0 and used0
            else f"FAIL (sliced={sliced0}, exported={exp0}, used={used0})")
        if not (sliced0 and exp0 and used0):
            return m7.m7_verdict(results)

        results["回到 Prepare 页"] = (
            "PASS" if c238.switch_to_prepare(session) else "FAIL")
        time.sleep(2.0)

        got = None
        for cx, cy in ((1173, 536), (1172, 521), (1173, 550), (1160, 530),
                       (1185, 530)):
            sx, sy = m7.client(session, cx, cy)
            winutil.force_set_foreground(session.hwnd)
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.3)
            winutil.real_click_screen(sx, sy)
            time.sleep(0.5)
            winutil.real_right_click_screen(sx, sy)
            cand = c152._poll_menu_at(session, sx, sy, timeout_s=2.5)
            if not cand:
                continue
            labels = [l for _i, l in m7.list_menu(cand[1])]
            if any("negative" in (r or "").lower() for r in labels):
                print(f"{LOG} object menu @({cx},{cy}) rows={labels[:12]}")
                got = cand
                break
            m7.dismiss_menus(session)
        results["对象右键菜单含 添加负零件"] = "PASS" if got else "FAIL"
        if not got:
            return m7.m7_verdict(results)

        sub = m7.click_menu_row(session, got[0], got[1], "Add Negative Part",
                                nested=True)
        if not sub:
            results["负零件二级子菜单"] = "FAIL (submenu did not open)"
            m7.dismiss_menus(session)
            return m7.m7_verdict(results)
        _idx, (shwnd, shmenu) = sub
        sub_rows = [l for _i, l in m7.list_menu(shmenu)]
        print(f"{LOG} Add Negative Part submenu rows={sub_rows}")
        load_row = next((r for r in sub_rows
                         if "load" in (r or "").lower()), None)
        results["负零件二级子菜单（Load.../标准形状）"] = (
            f"PASS ({sub_rows[:4]}...)" if load_row
            else f"FAIL (rows={sub_rows})")
        clicked = (m7.click_menu_row(session, shwnd, shmenu, load_row)
                   is not None) if load_row else False
        if not clicked:
            m7.dismiss_menus(session)
            results["选择 Load..."] = "FAIL"
            return m7.m7_verdict(results)
        results["选择 Load..."] = "PASS"

        dlg = m7.wait_dialog(session.pid, timeout_s=8.0)
        results["弹出文件选择对话框"] = (
            f"PASS ({dlg[1]!r})" if dlg else "FAIL (no dialog)")
        if not dlg:
            return m7.m7_verdict(results)
        edit = export_util.find_edit(dlg[3])
        if edit is None:
            results["文件名输入框"] = "FAIL"
            return m7.m7_verdict(results)
        winutil.select_all(edit)
        winutil.msg_text(edit, str(PART))
        ctypes.WinDLL("user32").SendMessageW(dlg[3], 0x0111, 1, 0)
        import_util.accept_import_dialog(session, timeout_s=6.0)
        time.sleep(3.0)
        results["选择 part.stl 作为负零件"] = "PASS"

        p1 = Path(args.datadir).parent / "m8x_250_p1.3mf"
        if not c241.save_project(session, p1):
            results["另存 P1"] = "FAIL"
            return m7.m7_verdict(results)
        parts = config_parts(p1)
        print(f"{LOG} parts={parts}")
        neg_ok = any(sub == "negative_part" and "part.stl" in name
                     for sub, name in parts)
        results["负零件登记（negative_part / part.stl）"] = (
            f"PASS ({parts})" if neg_ok else f"FAIL (parts={parts})")

        g1 = Path(args.datadir).parent / "m8x_250_g1.gcode"
        sliced1 = slice_and_wait(session, model_arrived=True, timeout_s=120)
        exp1 = export_util.export_gcode(session, g1)
        used1 = filament_used_mm(g1) if exp1 else None
        print(f"{LOG} after negative part sliced={sliced1} exported={exp1} "
              f"used={used1}")
        results["负零件后切片成功"] = (
            "PASS" if sliced1 and exp1 else
            f"FAIL (sliced={sliced1}, exported={exp1})")
        reduced = (used1 is not None and used1 < used0 * 0.999)
        results["切片材料量减少（区域被挖除）"] = (
            f"PASS ({used0} -> {used1} mm)" if reduced
            else f"FAIL ({used0} -> {used1} mm)")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
