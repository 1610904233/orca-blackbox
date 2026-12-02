#!/usr/bin/env python3
# m8x_233_export_merged_stl.py — 飞书基线 #233: 导出 STL（合并）
# feishu: baseline#233
# 行文: 文件 → 导出 → 导出所有对象为单个 STL → 保存 → 第三方查看器可打开。
# 夹具: cube20.stl + prism12.stl（两个独立模型，导入同一盘后合并导出）。
# 判定: STL 存在且可解析；三角形数 = 两个源 STL 三角形数之和；包围盒非零。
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

LOG = "[m8x233]"
ART = HERE / "artifacts"
CUBE = HERE / "fixtures" / "cube20.stl"
PRISM = HERE / "fixtures" / "prism12.stl"
OUT = ART / "m8x_233_merged.stl"


def import_stl(session, path: Path):
    import m7_common as m7
    from harness import export_util, winutil
    dispatched, dlg = m7.file_menu_dispatch(
        session, "stl", expect_dialog=True, via="Import")
    print(f"{LOG} import {path.name}: dispatch={dispatched}, "
          f"dialog={dlg and dlg[1]!r}")
    if not dispatched or not dlg:
        return False
    edit = export_util.find_edit(dlg[3])
    if edit is None:
        return False
    winutil.select_all(edit)
    winutil.msg_text(edit, str(path))
    ctypes.WinDLL("user32").SendMessageW(dlg[3], 0x0111, 1, 0)  # IDOK
    return True


def stl_info(path: Path):
    """(triangles, (minx,miny,minz), (maxx,maxy,maxz)) for binary/ASCII STL."""
    data = path.read_bytes()
    tris = []
    if len(data) >= 84:
        n = struct.unpack_from("<I", data, 80)[0]
        if 84 + n * 50 == len(data):
            for i in range(n):
                off = 84 + i * 50 + 12
                vs = [struct.unpack_from("<3f", data, off + j * 12)
                      for j in range(3)]
                tris.extend(vs)
            if tris:
                xs, ys, zs = zip(*tris)
                return n, (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))
    # ASCII fallback
    text = data.decode("ascii", "replace")
    n = text.lower().count("facet normal")
    verts = []
    for line in text.splitlines():
        p = line.strip().split()
        if len(p) == 4 and p[0].lower() == "vertex":
            verts.append(tuple(float(x) for x in p[1:]))
    if verts:
        xs, ys, zs = zip(*verts)
        return n, (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))
    return 0, None, None


def main() -> int:
    import argparse
    import m7_common as m7
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    OUT.unlink(missing_ok=True)
    session = boot_session(args, model=None)
    try:
        time.sleep(3.0)
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["empty bed at boot"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        for path in (CUBE, PRISM):
            if not import_stl(session, path):
                results[f"import {path.name}"] = "FAIL"
                return m7.m7_verdict(results)
            time.sleep(1.5)
        time.sleep(3.0)
        frac = m7.model_colored_frac(session)
        print(f"{LOG} after imports frac={frac:.3%}")
        results["two models on plate"] = (
            "PASS" if frac >= 0.002 else f"FAIL (frac={frac:.3%})")

        dispatched, dlg = m7.file_menu_dispatch(
            session, "one STL", expect_dialog=True, via="Export")
        print(f"{LOG} export dispatch={dispatched}, dialog={dlg and dlg[1]!r}")
        results["Export all objects as one STL dispatches"] = (
            "PASS" if dispatched else "FAIL")
        if not dispatched or not dlg:
            return m7.m7_verdict(results)
        from harness import export_util, winutil
        edit = export_util.find_edit(dlg[3])
        if edit is None:
            results["save dialog edit"] = "FAIL"
            return m7.m7_verdict(results)
        winutil.select_all(edit)
        winutil.msg_text(edit, str(OUT))
        ctypes.WinDLL("user32").SendMessageW(dlg[3], 0x0111, 1, 0)  # IDOK

        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and not OUT.exists():
            time.sleep(1.0)
        results["merged STL written"] = (
            f"PASS ({OUT.stat().st_size} B)" if OUT.exists() else "FAIL")
        if not OUT.exists():
            return m7.m7_verdict(results)

        src_tris = stl_info(CUBE)[0] + stl_info(PRISM)[0]
        out_tris, bmin, bmax = stl_info(OUT)
        print(f"{LOG} source_tris={src_tris} out_tris={out_tris} "
              f"bbox={bmin}..{bmax}")
        results["STL is parseable"] = (
            "PASS" if out_tris > 0 and bmin is not None else "FAIL")
        results["merged triangle count"] = (
            f"PASS (src={src_tris}, out={out_tris})"
            if out_tris == src_tris else
            f"FAIL (src={src_tris}, out={out_tris})")
        if bmin and bmax:
            dims = tuple(round(bmax[i] - bmin[i], 3) for i in range(3))
            results["merged bbox non-zero"] = (
                f"PASS (dims={dims})" if all(d > 0 for d in dims) else f"FAIL ({dims})")
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
