#!/usr/bin/env python3
# m8x_231_import_zip.py — 飞书基线 #231: 导入 ZIP 压缩包（批量）
# feishu: baseline#231
# 行文: 文件 → 导入 → 导入 ZIP 压缩包… → 选择 zip → 3 个模型全部载入。
# 夹具: fixtures/zip_batch/three_models.zip（cube20.stl + prusa.stl + prism12.stl）。
# 判定: 导入后另存 3mf；对象数=3 或 part 总数=3；对象名包含三个源文件名 stem，
#       不出现乱码/缺件。颜色/盘数不是本用例要求。
import ctypes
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

LOG = "[m8x231]"
ART = HERE / "artifacts"
ZIP = HERE / "fixtures" / "zip_batch" / "three_models.zip"
P = ART / "m8x_231_zip.3mf"
EXPECTED = ("cube20", "prusa", "prism12")


def import_zip(session, path: Path):
    import m7_common as m7
    from harness import export_util, winutil
    for needle in ("zip", "3mf", "stl"):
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

    def click(hwnd, kids, label):
        for text, rect, _child in kids:
            if (text or "").strip().lower() == label:
                x = (rect[0] + rect[2]) // 2
                y = (rect[1] + rect[3]) // 2
                winutil.msg_click_screen(x, y, root_hwnd=hwnd)
                print(f"{LOG} clicked {text!r}")
                return True
        return False

    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        for cls, title, _rect, hwnd in m7._visible_toplevels(session.pid):
            if cls != "#32770" or "choose one or more" in (title or "").lower():
                continue
            kids = export_util._children_texts(hwnd)
            print(f"{LOG} import dialog title={title!r} "
                  f"children={[t for t, _r, _h in kids]}")
            if "archive preview" in (title or "").lower():
                click(hwnd, kids, "all")
                time.sleep(0.6)
                if click(hwnd, kids, "open"):
                    return True
                continue
            if click(hwnd, kids, "ok"):
                return True
            winutil.press_enter(hwnd)
            return True
        time.sleep(0.5)
    print(f"{LOG} no import dialog")
    return False


def project_meta(path: Path):
    with zipfile.ZipFile(path) as z:
        cfg = z.read("Metadata/model_settings.config").decode("utf-8", "replace")
    objs = re.findall(r'<object id="(\d+)"[^>]*>(.*?)</object>', cfg, re.S)
    names = []
    parts = 0
    for _oid, body in objs:
        parts += len(re.findall(r"<part\b", body))
        nm = re.search(r'<metadata key="name" value="([^"]+)"', body)
        if nm:
            names.append(nm.group(1))
    return names, parts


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

        if not import_zip(session, ZIP):
            results["File -> Import -> ZIP"] = "FAIL"
            return m7.m7_verdict(results)
        accept_import_dialog(session)

        deadline = time.monotonic() + 150
        frac = frac0
        while time.monotonic() < deadline:
            time.sleep(2.0)
            frac = m7.model_colored_frac(session)
            if frac >= 0.002:
                break
        print(f"{LOG} after import: frac={frac:.3%}")
        results["ZIP imports and displays"] = (
            "PASS" if frac >= 0.002 else f"FAIL (frac={frac:.3%})")
        if frac < 0.002:
            return m7.m7_verdict(results)

        if not m7.save_project_as(session, P):
            results["save project"] = "FAIL"
            return m7.m7_verdict(results)

        names, parts = project_meta(P)
        joined = " ".join(names).lower()
        missing = [s for s in EXPECTED if s not in joined]
        print(f"{LOG} objects={names} parts={parts} missing={missing}")
        results["3 models loaded from ZIP"] = (
            f"PASS (objects={names}, parts={parts})"
            if len(names) >= 3 or parts >= 3
            else f"FAIL (objects={names}, parts={parts})")
        results["all three source names present (no garbling)"] = (
            "PASS" if not missing else f"FAIL (missing={missing}, names={names})")
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
