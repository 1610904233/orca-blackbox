#!/usr/bin/env python3
# m8x_252_export_one_stl.py — 飞书基线 #252（模型右键菜单, P1）
# feishu: baseline#252
# 行文: 盘上有对象 A → 选中 A 右键 → 导出为一个 STL → 选择路径保存
#       → 用第三方查看器打开
# 预期: 生成 .stl 文件，几何完整、非 0 字节、可被第三方打开
#
# 断言：对象菜单含 Export as one STL → 弹出保存对话框 → 文件落盘且非空 →
# 独立二进制/ASCII STL 解析器读出三角形数与包围盒（= 对象 27×27×27，
# 12 三角形），即“几何完整、可被第三方打开”。
#
# 录像: artifacts/shots/m8x_252_export_one_stl/m8x_252_export_one_stl_run.mp4
import ctypes
import struct
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x252]"


def stl_info(path):
    """(triangles, bbox_dims) parsed independently (binary, ASCII fallback)."""
    data = Path(path).read_bytes()
    if len(data) >= 84:
        n = struct.unpack_from("<I", data, 80)[0]
        if 84 + n * 50 == len(data):
            vs = []
            for i in range(n):
                off = 84 + i * 50 + 12
                vs += [struct.unpack_from("<3f", data, off + j * 12)
                       for j in range(3)]
            if vs:
                xs, ys, zs = zip(*vs)
                return n, tuple(round(max(v) - min(v), 2)
                                for v in (xs, ys, zs))
    text = data.decode("ascii", "replace")
    n = text.lower().count("facet normal")
    verts = []
    for line in text.splitlines():
        p = line.strip().split()
        if len(p) == 4 and p[0].lower() == "vertex":
            verts.append(tuple(float(x) for x in p[1:]))
    if verts:
        xs, ys, zs = zip(*verts)
        return n, tuple(round(max(v) - min(v), 2) for v in (xs, ys, zs))
    return 0, None


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_152 as c152
    import m8x_241_auto_orient as c241
    from harness import export_util, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    out = Path(args.datadir).parent / "m8x_252_one.stl"
    out.unlink(missing_ok=True)
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        m7.op_add_primitive(session, "cube")
        time.sleep(1.5)
        p0 = Path(args.datadir).parent / "m8x_252_p0.3mf"
        if not c241.save_project(session, p0):
            results["另存 P0"] = "FAIL"
            return m7.m7_verdict(results)
        dims = [i["dims"] for i in c241.parse_project(p0)]
        print(f"{LOG} object dims={dims}")
        results["盘上对象 A（27mm 立方体）"] = (
            f"PASS ({dims})" if dims == [(27.0, 27.0, 27.0)]
            else f"FAIL (dims={dims})")
        if dims != [(27.0, 27.0, 27.0)]:
            return m7.m7_verdict(results)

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
            if any("export as one stl" in (r or "").lower()
                   for r in labels):
                print(f"{LOG} object menu @({cx},{cy}) rows={labels[-8:]}")
                got = cand
                break
            m7.dismiss_menus(session)
        results["对象右键菜单含 导出为一个STL"] = (
            "PASS" if got else "FAIL")
        if not got:
            return m7.m7_verdict(results)

        idx = m7.click_menu_row(session, got[0], got[1],
                                "Export as one STL")
        m7.dismiss_menus(session)
        results["点击 导出为一个STL"] = (
            f"PASS (row={idx})" if idx is not None else "FAIL")
        if idx is None:
            return m7.m7_verdict(results)

        dlg = m7.wait_dialog(session.pid, timeout_s=10.0)
        results["弹出保存对话框"] = (
            f"PASS ({dlg[1]!r})" if dlg else "FAIL (no dialog)")
        if not dlg:
            return m7.m7_verdict(results)
        edit = export_util.find_edit(dlg[3])
        results["保存对话框含文件名输入框"] = (
            "PASS" if edit else "FAIL (no Edit)")
        if edit is None:
            return m7.m7_verdict(results)
        winutil.select_all(edit)
        winutil.msg_text(edit, str(out))
        ctypes.WinDLL("user32").SendMessageW(dlg[3], 0x0111, 1, 0)  # IDOK

        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and not (
                out.exists() and out.stat().st_size > 0):
            time.sleep(1.0)
        exists = out.exists() and out.stat().st_size > 0
        results["STL 文件生成（非 0 字节）"] = (
            f"PASS ({out.stat().st_size} B)" if exists else "FAIL")
        if not exists:
            return m7.m7_verdict(results)

        tris, bbox = stl_info(out)
        print(f"{LOG} stl triangles={tris} bbox={bbox}")
        results["第三方解析成功（独立 STL 解析器）"] = (
            f"PASS ({tris} tris)" if tris > 0 else "FAIL")
        results["几何完整（12 三角形 / 27x27x27）"] = (
            f"PASS ({tris} tris, bbox={bbox})"
            if tris == 12 and bbox == (27.0, 27.0, 27.0)
            else f"FAIL (tris={tris}, bbox={bbox})")
        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
