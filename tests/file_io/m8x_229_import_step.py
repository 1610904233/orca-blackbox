#!/usr/bin/env python3
# m8x_229_import_step.py — 飞书基线 #229: 导入模型（STEP，3 实体）
# feishu: baseline#229
# 行文: 文件 → 导入 → 选择 assembly.step → 观察对象列表与盘上零件数量/颜色。
# 夹具: fixtures/step_assembly/three_boxes.step（自建 3 个 box solid，Gmsh OCC 导出）。
# 判定: STEP 导入后另存 3mf，model_settings 中对象数=3 或 part 总数=3；
#       STEP 导入参数对话框用默认值接受。颜色元数据当前夹具没有，单独记录。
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

LOG = "[m8x229]"
ART = HERE / "artifacts"
STEP = HERE / "fixtures" / "step_assembly" / "three_boxes.step"
P = ART / "m8x_229_step.3mf"


def import_step(session, path: Path):
    import m7_common as m7
    from harness import export_util, winutil
    for needle in ("step", "obj", "stl"):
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


def accept_step_import(session, timeout_s=10.0):
    import m7_common as m7
    from harness import export_util, winutil
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        for cls, title, _rect, hwnd in m7._visible_toplevels(session.pid):
            if cls != "#32770" or "step file import" not in (title or "").lower():
                continue
            kids = export_util._children_texts(hwnd)
            print(f"{LOG} step dialog title={title!r} children={[t for t, _r, _h in kids]}")
            for text, rect, child in kids:
                if (text or "").strip().lower() == "ok":
                    x = (rect[0] + rect[2]) // 2
                    y = (rect[1] + rect[3]) // 2
                    winutil.msg_click_screen(x, y, root_hwnd=hwnd)
                    print(f"{LOG} step import parameters accepted")
                    return True
            winutil.press_enter(hwnd)
            return True
        time.sleep(0.5)
    print(f"{LOG} no step import parameters dialog")
    return False


def project_objects(path: Path):
    with zipfile.ZipFile(path) as z:
        cfg = z.read("Metadata/model_settings.config").decode("utf-8", "replace")
    objects = re.findall(r'<object id="(\d+)"[^>]*>(.*?)</object>', cfg, re.S)
    names = []
    parts = 0
    for _oid, body in objects:
        nm = re.search(r'<metadata key="name" value="([^"]+)"', body)
        names.append(nm.group(1) if nm else "")
        parts += len(re.findall(r"<part\b", body))
    return names, parts


def project_colours(path: Path):
    import json
    with zipfile.ZipFile(path) as z:
        cfg = json.loads(z.read("Metadata/project_settings.config")
                         .decode("utf-8", "replace"))
    vals = cfg.get("filament_colour") or []
    if isinstance(vals, str):
        vals = [vals]
    return [str(v) for v in vals]


def _rgb(hex_color: str):
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _has_colour(colours, kind):
    for c in colours:
        try:
            r, g, b = _rgb(c)
        except Exception:
            continue
        if kind == "red" and r > 150 and r > g * 1.5 and r > b * 1.5:
            return True
        if kind == "blue" and b > 150 and b > r * 1.5 and b > g * 1.5:
            return True
        if kind == "green" and g > 120 and g > r * 1.5 and g > b * 1.2:
            return True
    return False


def visual_rgb(session):
    import cv2
    import numpy as np
    from harness import anchors
    vp = anchors.viewport_crop(anchors.capture_bgr(session))
    b, g, r = cv2.split(vp)
    red = int(np.count_nonzero((r > 150) & (g < 90) & (b < 90)))
    blue = int(np.count_nonzero((b > 150) & (r < 90) & (g < 90)))
    green = int(np.count_nonzero((g > 120) & (r < 90) & (b < 120)))
    return red, blue, green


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

        if not import_step(session, STEP):
            results["File -> Import -> STEP"] = "FAIL"
            return m7.m7_verdict(results)
        accept_step_import(session)

        deadline = time.monotonic() + 150
        frac = frac0
        while time.monotonic() < deadline:
            time.sleep(2.0)
            frac = m7.model_colored_frac(session)
            if frac >= 0.002:
                break
        print(f"{LOG} after import: frac={frac:.3%}")
        results["STEP imports and displays"] = (
            "PASS" if frac >= 0.002 else f"FAIL (frac={frac:.3%})")
        if frac < 0.002:
            return m7.m7_verdict(results)

        if not m7.save_project_as(session, P):
            results["save project"] = "FAIL"
            return m7.m7_verdict(results)

        names, parts = project_objects(P)
        print(f"{LOG} objects={names} part_count={parts}")
        results["3 STEP entities imported"] = (
            f"PASS (objects={len(names)}, parts={parts})"
            if len(names) == 3 or parts == 3
            else f"FAIL (objects={names}, parts={parts})")

        colours = project_colours(P)
        red_px, blue_px, green_px = visual_rgb(session)
        print(f"{LOG} project_colours={colours} "
              f"pixels r/b/g={red_px}/{blue_px}/{green_px}")
        has = [_has_colour(colours, k) for k in ("red", "blue", "green")]
        visual = [red_px > 30, blue_px > 30, green_px > 30]
        results["STEP colours preserved (red/blue/green)"] = (
            f"PASS (project={has}, pixels={red_px}/{blue_px}/{green_px})"
            if all(h or v for h, v in zip(has, visual))
            else f"FAIL (project={has}, "
                 f"pixels={red_px}/{blue_px}/{green_px})")
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
