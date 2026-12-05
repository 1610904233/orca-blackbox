#!/usr/bin/env python3
# m8x_230_import_3mf_project.py — 飞书基线 #230: 导入 3MF 工程
# feishu: baseline#230
# 行文: 文件 → 导入 → project.3mf → 核对盘数、对象、打印参数是否还原。
# 夹具: fixtures/assembly_pokemon_box.3mf（8 objects / 8 parts / 3 plates）。
# 判定（2026-12-05，2.5.0 修复包）: 导入 → 另存 3mf；对象/零件/名称/extruder/
# 颜色必须还原；盘数完整保留（2.5.0 修复后 src==saved；2.4.2 的盘数减少不再
# 作为本分支预期）；filament/print 工艺配置被重映射仍属预期丢失。
# 源夹具 8 objects / 8 parts / 3 plates / 3 filament colours。
import ctypes
import json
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

LOG = "[m8x230]"
ART = HERE / "artifacts"
SRC = HERE / "fixtures" / "assembly_pokemon_box.3mf"
P = ART / "m8x_230_import.3mf"


def import_3mf(session, path: Path):
    import m7_common as m7
    from harness import export_util, winutil
    for needle in ("3mf", "step", "stl"):
        dispatched, dlg = m7.file_menu_dispatch(
            session, needle, expect_dialog=True, via="Import")
        print(f"{LOG} import dispatch needle={needle!r}: {dispatched}, "
              f"dialog={dlg and dlg[1]!r}")
        if not dispatched or not dlg:
            continue
        edit = export_util.find_edit(dlg[3])
        if edit is None:
            continue
        winutil.select_all(edit)
        winutil.msg_text(edit, str(path))
        ctypes.WinDLL("user32").SendMessageW(dlg[3], 0x0111, 1, 0)  # IDOK
        return True
    return False


def accept_import_dialog(session, timeout_s=8.0):
    import m7_common as m7
    from harness import export_util, winutil
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        for cls, title, _rect, hwnd in m7._visible_toplevels(session.pid):
            if cls != "#32770" or "choose one or more" in (title or "").lower():
                continue
            kids = export_util._children_texts(hwnd)
            print(f"{LOG} import dialog title={title!r} children={[t for t, _r, _h in kids]}")
            for text, rect, _child in kids:
                if (text or "").strip().lower() == "ok":
                    x = (rect[0] + rect[2]) // 2
                    y = (rect[1] + rect[3]) // 2
                    winutil.msg_click_screen(x, y, root_hwnd=hwnd)
                    print(f"{LOG} import dialog accepted")
                    return True
            winutil.press_enter(hwnd)
            return True
        time.sleep(0.5)
    print(f"{LOG} no import dialog")
    return False


def project_meta(path: Path):
    with zipfile.ZipFile(path) as z:
        cfg = z.read("Metadata/model_settings.config").decode("utf-8", "replace")
        ps = json.loads(z.read("Metadata/project_settings.config")
                        .decode("utf-8", "replace"))
    objs = re.findall(r'<object id="(\d+)"[^>]*>(.*?)</object>', cfg, re.S)
    names = []
    extruders = []
    parts = 0
    for _oid, body in objs:
        parts += len(re.findall(r"<part\b", body))
        nm = re.search(r'<metadata key="name" value="([^"]+)"', body)
        if nm:
            names.append(nm.group(1))
        extruders += re.findall(r'<metadata key="extruder" value="(\d+)"', body)
    plates = len(re.findall(r"<plate>", cfg))
    keys = ["filament_settings_id", "print_settings_id", "filament_colour",
            "filament_type", "printer_settings_id"]
    settings = {k: ps.get(k) for k in keys}
    return {"objects": len(objs), "parts": parts, "plates": plates,
            "names": sorted(names), "extruders": sorted(extruders),
            "settings": settings}


def main() -> int:
    import argparse
    import m7_common as m7
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    P.unlink(missing_ok=True)
    session = boot_session(args, model=None)
    try:
        time.sleep(3.0)
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["empty bed at boot"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        if not import_3mf(session, SRC):
            results["File -> Import -> 3MF"] = "FAIL"
            return m7.m7_verdict(results)
        accept_import_dialog(session)

        deadline = time.monotonic() + 180
        frac = frac0
        while time.monotonic() < deadline:
            time.sleep(2.0)
            frac = m7.model_colored_frac(session)
            if frac >= 0.002:
                break
        print(f"{LOG} after import: frac={frac:.3%}")
        results["3MF project imports and displays"] = (
            "PASS" if frac >= 0.002 else f"FAIL (frac={frac:.3%})")
        if frac < 0.002:
            return m7.m7_verdict(results)

        if not m7.save_project_as(session, P):
            results["save project"] = "FAIL"
            return m7.m7_verdict(results)

        src = project_meta(SRC)
        got = project_meta(P)
        print(f"{LOG} source={src}")
        print(f"{LOG} saved={got}")
        results["objects/parts restored"] = (
            f"PASS (src={src['objects']}/{src['parts']}, "
            f"saved={got['objects']}/{got['parts']})"
            if (src["objects"], src["parts"]) == (got["objects"], got["parts"])
            else f"FAIL (src={src}, saved={got})")
        results["object names restored"] = (
            "PASS" if src["names"] == got["names"]
            else f"FAIL (src={src['names']}, saved={got['names']})")
        results["extruder assignments restored"] = (
            "PASS" if src["extruders"] == got["extruders"]
            else f"FAIL (src={src['extruders']}, saved={got['extruders']})")
        results["colour info restored"] = (
            "PASS" if (src["settings"]["filament_colour"]
                       == got["settings"]["filament_colour"]
                       and src["settings"]["filament_type"]
                       == got["settings"]["filament_type"])
            else f"FAIL (src={src['settings']}, saved={got['settings']})")
        results["plates preserved (2.5.0)"] = (
            f"PASS (src={src['plates']}, saved={got['plates']})"
            if got["plates"] == src["plates"]
            else f"FAIL (src={src['plates']}, saved={got['plates']})")
        results["process settings lost/remapped (updated expectation)"] = (
            f"PASS (src={src['settings']}, saved={got['settings']})"
            if (src["settings"]["filament_settings_id"]
                != got["settings"]["filament_settings_id"]
                or src["settings"]["print_settings_id"]
                != got["settings"]["print_settings_id"])
            else f"FAIL (process settings unexpectedly identical: {got['settings']})")
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
