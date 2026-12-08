#!/usr/bin/env python3
# m8x_236_export_gcode.py — 飞书基线 #236（文件导入导出, P0）
# feishu: baseline#236
# 行文步骤: 当前盘已切片 -> 文件→导出→导出 G-code... -> 保存并检查
# 预期: 生成 .gcode 文件，含起始/结束 G-code，无空文件，层命令连续
#
# 录像: artifacts/shots/m8x_236_export_gcode/
#       m8x_236_export_gcode_run.mp4
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x236]"
ART = HERE / "artifacts"
OUT = ART / "m8x_236_export.gcode"
MODEL = HERE / "fixtures" / "cube20.stl"


def export_gcode_menu(session, out_path: Path, timeout_s=60.0):
    """文件 -> 导出（子菜单）-> 导出 G-code... -> 保存对话框 -> 路径。"""
    import m7_common as m7
    from harness import export_util, topbar_util, winutil

    menu = topbar_util.open_file_menu(session)
    if not menu:
        return False, []
    mrect, mhwnd, mhmenu = menu
    items = m7.list_menu(mhmenu)
    print(f"{LOG} file menu: {[l for _i, l in items]}")
    idx = topbar_util.find_item(mhmenu, "export")
    if idx is None:
        m7.dismiss_menus(session)
        return False, []
    topbar_util.hover_row(mrect, len(items), idx)
    sub = topbar_util.wait_submenu(session.pid, {mhwnd}, timeout_s=5.0)
    if not sub:
        m7.dismiss_menus(session)
        return False, []
    srect, shmenu = sub[0], sub[2]
    sub_items = m7.list_menu(shmenu)
    names = [l for _i, l in sub_items]
    print(f"{LOG} export submenu: {names}")
    row = next((i for i, l in sub_items
                if "g-code" in l.lower() or "gcode" in l.lower()), None)
    if row is None:
        m7.dismiss_menus(session)
        return False, names
    cx = (srect[0] + srect[2]) // 2
    dlg = None
    for yy in topbar_util.submenu_row_candidates(srect, len(sub_items), row):
        winutil.user32.SetCursorPos(cx, yy)
        time.sleep(0.2)
        winutil.real_click_screen(cx, yy)
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            cand = m7.wait_dialog(session.pid, timeout_s=0.5)
            if cand and export_util.find_edit(cand[3]) is not None:
                dlg = cand
                break
            time.sleep(0.3)
        if dlg:
            print(f"{LOG} export dialog: {dlg[1]!r}")
            break
    if dlg is None:
        m7.dismiss_menus(session)
        return False, names
    edit = export_util.find_edit(dlg[3])
    if edit is None:
        return False, names
    winutil.select_all(edit)
    winutil.msg_text(edit, str(out_path))
    import ctypes
    ctypes.WinDLL("user32").SendMessageW(dlg[3], 0x0111, 1, 0)  # IDOK
    return export_util.wait_file(out_path, timeout_s=timeout_s), names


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

        # 1) CLI 模型载入（20mm cube 彩色占比约 0.21%，用低门 + blob 双信号）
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
        results["模型载入"] = (
            f"PASS (frac={frac:.3%}, blobs={blobs})"
            if frac >= 0.0015 and blobs >= 1
            else f"FAIL (frac={frac:.3%}, blobs={blobs})")
        if not results["模型载入"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 2) 切片
        if not m7.op_slice(session, results, key="切片完成"):
            return m7.m7_verdict(results)

        # 3) 文件 -> 导出 -> 导出 G-code...
        ART.mkdir(parents=True, exist_ok=True)
        OUT.unlink(missing_ok=True)   # 旧文件会让空跑秒过（PITFALLS 21.15）
        ok_export, names = export_gcode_menu(session, OUT)
        has_row = any("g-code" in n.lower() or "gcode" in n.lower()
                      for n in names)
        results["导出子菜单含 G-code"] = (
            f"PASS ({names})" if has_row else f"FAIL ({names})")
        size = OUT.stat().st_size if OUT.exists() else 0
        results["导出保存并生成文件"] = (
            f"PASS ({size}B)" if ok_export and size > 0
            else f"FAIL (ok={ok_export}, size={size})")
        if size <= 0:
            return m7.m7_verdict(results)

        data = OUT.read_bytes()
        results[".gcode 扩展名"] = (
            "PASS" if OUT.suffix.lower() == ".gcode" else f"FAIL ({OUT.suffix})")
        results["文件非空（>10KB）"] = (
            f"PASS ({size}B)" if size > 10240 else f"FAIL ({size}B)")

        # 4) 起始 / 结束 G-code
        start_ok = (b"; HEADER_BLOCK_START" in data
                    and b"; HEADER_BLOCK_END" in data and b"G28" in data)
        results["起始 G-code（HEADER + G28）"] = (
            "PASS" if start_ok else "FAIL (header/home marker missing)")
        # 2.5.0/Snapmaker 结束段是宏式 G-code：PRINT_END / TIMELAPSE_STOP /
        # M73 P100 R0 / EXECUTABLE_BLOCK_END（M104/M140/M84 只出现在配置块
        # 的 machine_end_gcode 模板文本里，不是实际执行段）。
        end_hits = [m for m in (b"PRINT_END", b"TIMELAPSE_STOP",
                                b"M73 P100", b"; EXECUTABLE_BLOCK_END")
                    if m in data]
        results["结束 G-code（PRINT_END/EXECUTABLE_BLOCK_END）"] = (
            f"PASS ({len(end_hits)}/4)" if len(end_hits) >= 3
            else f"FAIL ({len(end_hits)}/4)")

        # 5) 层命令连续：LAYER_CHANGE 数 == 头部 total layer number，
        #    且 ;Z: 高度序列非降
        layers = data.count(b";LAYER_CHANGE")
        mt = re.search(rb"; total layer number:\s*(\d+)", data)
        total = int(mt.group(1)) if mt else None
        zs = [float(x) for x in re.findall(rb";Z:([\d.]+)", data)]
        monotonic = bool(zs) and all(b >= a for a, b in zip(zs, zs[1:]))
        layers_ok = (layers >= 2 and total == layers
                     and len(zs) == layers and monotonic)
        detail = (f"layers={layers}, total={total}, z={len(zs)}, "
                  f"monotonic={monotonic}")
        results["层命令连续"] = (
            f"PASS ({detail}, Z {zs[0]:.2f}->{zs[-1]:.2f})"
            if layers_ok else f"FAIL ({detail})")

        # 6) 可打印元数据：总耗材用量 > 0
        mu = re.search(rb"; total filament used \[g\] = ([\d.]+)", data)
        used = float(mu.group(1)) if mu else 0.0
        results["可打印元数据（filament used）"] = (
            f"PASS ({used:.2f}g)" if used > 0
            else f"FAIL (used={mu.group(1) if mu else None})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
