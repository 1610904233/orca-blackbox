#!/usr/bin/env python3
# m8x_234_export_plate_sliced.py — 飞书基线 #234: 导出切片文件（当前盘）
# feishu: baseline#234
# 行文: 文件 → 导出 → 导出当前盘切片文件（Ctrl+G）→ 保存 → 检查 .gcode.3mf。
# 判定: zip 内含 Metadata/plate_1.gcode（非空、含层/G-code）和 plate_1 预览图。
import ctypes
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x234]"
ART = HERE / "artifacts"
CUBE = HERE / "fixtures" / "cube20.stl"
OUT = ART / "m8x_234_plate.gcode.3mf"


def main() -> int:
    import argparse
    import m7_common as m7
    from harness import export_util, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=CUBE)
    args = ap.parse_args()
    results = {}
    OUT.unlink(missing_ok=True)
    session = boot_session(args, model=args.model)
    try:
        deadline = time.monotonic() + 120
        frac = 0.0
        info = ""
        while time.monotonic() < deadline:
            frac = m7.model_colored_frac(session)
            info = m7.object_info_text(session) or ""
            if frac >= 0.0015 or "cube20" in info.lower():
                break
            time.sleep(1.0)
        print(f"{LOG} model frac={frac:.3%} info={info[:60]!r}")
        results["model on plate"] = (
            f"PASS (frac={frac:.3%}, info={info[:40]!r})"
            if (frac >= 0.0015 or "cube20" in info.lower())
            else f"FAIL (frac={frac:.3%}, info={info[:40]!r})")
        if not (frac >= 0.0015 or "cube20" in info.lower()):
            return m7.m7_verdict(results)

        if not m7.op_slice(session, results, key="slice completes"):
            return m7.m7_verdict(results)

        dispatched, dlg = m7.file_menu_dispatch(
            session, "Export plate sliced file", expect_dialog=True, via="Export")
        print(f"{LOG} export dispatch={dispatched}, dialog={dlg and dlg[1]!r}")
        results["Export plate sliced file dispatches"] = (
            "PASS" if dispatched else "FAIL")
        if not dispatched or not dlg:
            return m7.m7_verdict(results)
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
        results["gcode.3mf written"] = (
            f"PASS ({OUT.stat().st_size} B)" if OUT.exists() else "FAIL")
        if not OUT.exists():
            return m7.m7_verdict(results)

        with zipfile.ZipFile(OUT) as z:
            names = z.namelist()
            gname = next((n for n in names if n.endswith(".gcode")), None)
            preview = next((n for n in names if "plate_1" in n and n.lower().endswith((".png", ".jpg"))), None)
            print(f"{LOG} zip names={names} gcode={gname} preview={preview}")
            gcode = z.read(gname) if gname else b""
        results["embedded G-code present"] = (
            f"PASS ({len(gcode)} B)" if gname and len(gcode) > 1000 else
            f"FAIL (gcode={gname}, bytes={len(gcode)})")
        results["G-code has layer/G1 commands"] = (
            "PASS" if (b"G1 " in gcode and b"; CONFIG_BLOCK_START" in gcode)
            else "FAIL (gcode content incomplete)")
        results["preview image present"] = (
            "PASS" if preview else f"FAIL (names={names})")
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
