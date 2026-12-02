#!/usr/bin/env python3
# m8x_232_import_configs.py — 飞书基线 #232: 导入配置
# feishu: baseline#232
# 行文: 文件 → 导入 → 导入配置… → 选择配置包 → 3 个预设出现在对应列表且参数正确。
# 夹具: fixtures/config_bundle/three_filament_presets.orca_filament
#       （3 个改名后的 filament 预设 A/B/C，避免与 seed 同名；含 bundle_structure.json）。
# 判定: 导入后 datadir/user/**/filament/*.json 出现 3 个预设名，
#       且 filament_max_volumetric_speed 与 bundle 内值一致。
import ctypes
import json
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x232]"
ART = HERE / "artifacts"
BUNDLE = HERE / "fixtures" / "config_bundle" / "three_filament_presets.orca_filament"
EXPECTED = {
    "Snapmaker PLA SnapSpeed @U1 - FLOW-TEST - 232-A": ["40", "40"],
    "Snapmaker PLA SnapSpeed @U1 - HF-TEST - 232-B": ["20", "30"],
    "Snapmaker PLA SnapSpeed @U1 - STD-TEST - 232-C": ["30", "40"],
}


def import_configs(session, path: Path):
    import m7_common as m7
    from harness import export_util, winutil
    for needle in ("configs", "config", "preset"):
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
            print(f"{LOG} import dialog title={title!r} "
                  f"children={[(t, winutil.window_class(h)) for t, _r, h in kids]}")
            for label in ("ok", "import", "confirm", "yes", "确定", "导入"):
                for text, rect, _h in kids:
                    if (text or "").strip().lower() == label:
                        x = (rect[0] + rect[2]) // 2
                        y = (rect[1] + rect[3]) // 2
                        winutil.msg_click_screen(x, y, root_hwnd=hwnd)
                        print(f"{LOG} import dialog accepted via {text!r}")
                        return True
            winutil.press_enter(hwnd)
            return True
        time.sleep(0.5)
    print(f"{LOG} no import dialog")
    return False


def find_presets(datadir: Path):
    found = {}
    for p in datadir.rglob("filament/*.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            continue
        name = d.get("name")
        if name:
            found[name] = d
    return found


def main() -> int:
    import argparse
    import m7_common as m7
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    datadir = Path(args.datadir)
    results = {}
    session = boot_session(args, model=None)
    try:
        time.sleep(3.0)
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["empty bed at boot"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        if not import_configs(session, BUNDLE):
            results["File -> Import -> Import Configs"] = "FAIL"
            return m7.m7_verdict(results)
        accept_import_dialog(session)

        found = {}
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            found = find_presets(datadir)
            if all(n in found for n in EXPECTED):
                break
            time.sleep(1.0)
        print(f"{LOG} preset names={sorted(found.keys())}")
        missing = [n for n in EXPECTED if n not in found]
        results["3 presets imported"] = (
            f"PASS (found={len(found)})" if not missing
            else f"FAIL (missing={missing}, found={sorted(found)})")
        bad = {}
        for name, maxvol in EXPECTED.items():
            got = found.get(name, {}).get("filament_max_volumetric_speed")
            if got != maxvol:
                bad[name] = got
        results["preset parameters correct"] = (
            "PASS" if not bad else f"FAIL (mismatches={bad})")

        # UI evidence for the recording: open the filament preset picker and
        # actually switch the slot to each imported preset; the combo text is
        # the visible proof that the three names reached the dropdown.
        accept_import_dialog(session, timeout_s=3.0)
        import m8_common as m8
        for suffix in ("232-A", "232-B", "232-C"):
            now = m8.switch_filament_preset(session, 1, suffix, tries=12)
            print(f"{LOG} UI switch {suffix!r} -> {now!r}")
            results[f"UI preset list contains {suffix}"] = (
                f"PASS ({now})" if suffix in (now or "")
                else f"FAIL ({now!r})")
            time.sleep(1.2)
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
