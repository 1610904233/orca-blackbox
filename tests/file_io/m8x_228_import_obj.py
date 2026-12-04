#!/usr/bin/env python3
# m8x_228_import_obj.py — 飞书基线 #228: 导入模型（OBJ，含 MTL 颜色）
# feishu: baseline#228
# 行文: 通过文件对话框导入 model.obj（MTL/贴图同目录）→ 两种颜色按面片显示
#       → 切片后按颜色生成对应耗材/换料。
# 夹具: fixtures/obj_two_color/two_color_cubes.obj + .mtl（红/蓝两个立方体）。
#
# 黑盒判定:
#   1) 文件→导入→... 的原生对话框接受 OBJ 路径，模型到达盘面；
#   2) 另存 3mf 后，3dmodel.model 的 basematerials 同时含红/蓝两种颜色，
#      且至少两个 material id 被面片引用（没有颜色记录时用视口红/蓝像素兜底）；
#   3) 切片并导出 gcode，`filament used [g]` 至少两个非零槽位（按颜色换料）。
# 任何颜色/换料证据缺失都记 FAIL；不修改产品设置来“凑绿”。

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

LOG = "[m8x228]"
ART = HERE / "artifacts"
OBJ = HERE / "fixtures" / "obj_two_color" / "two_color_cubes.obj"
P = ART / "m8x_228_obj.3mf"
G = ART / "m8x_228_obj.gcode"
# fixtures/obj_two_color/two_color_cubes.mtl: red Kd .90/.10/.10, blue .10/.10/.90
IMPORT_COLORS = {"#E61919", "#1A1DE5"}


def norm_hex(c: str) -> str:
    return c.upper()[:7]


def material_colors(path: Path):
    """(display colors, referenced material ids) from the 3mf main model."""
    with zipfile.ZipFile(path) as z:
        main = z.read("3D/3dmodel.model").decode("utf-8", "replace")
    colors = re.findall(r'displaycolor="(#[0-9A-Fa-f]{6,8})"', main)
    ids = set(re.findall(r'\bpid="(\d+)"', main))
    ids |= set(re.findall(r'\bp1="(\d+)"', main))
    return colors, ids


def project_colour_info(path: Path):
    """(filament_colour list, paint_color values from the object meshes).

    Orca's OBJ importer writes the imported colour mapping into
    project_settings.config's filament_colour array and marks painted faces
    with paint_color=N in the per-object .model (there is no basematerials
    table for this path)."""
    import json
    with zipfile.ZipFile(path) as z:
        cfg = json.loads(z.read("Metadata/project_settings.config")
                         .decode("utf-8", "replace"))
        colours = cfg.get("filament_colour") or []
        if isinstance(colours, str):
            colours = [colours]
        paint = []
        extruders = []
        for name in z.namelist():
            if name.startswith("3D/Objects/") and name.endswith(".model"):
                txt = z.read(name).decode("utf-8", "replace")
                paint += re.findall(r'paint_color="(\d+)"', txt)
        settings = z.read("Metadata/model_settings.config").decode(
            "utf-8", "replace")
        extruders = re.findall(r'key="extruder" value="(\d+)"', settings)
    return [str(c) for c in colours], paint, extruders


def rgb(hex_color: str):
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def is_red(c):
    r, g, b = rgb(c)
    return r > 150 and r > g * 1.5 and r > b * 1.5


def is_blue(c):
    r, g, b = rgb(c)
    return b > 150 and b > r * 1.5 and b > g * 1.5


def visual_red_blue(session):
    """Fallback: count red/blue pixels in the viewport crop."""
    import cv2
    import numpy as np
    from harness import anchors
    img = anchors.capture_bgr(session)
    vp = anchors.viewport_crop(img)
    b, g, r = cv2.split(vp)
    red = int(np.count_nonzero((r > 150) & (g < 90) & (b < 90)))
    blue = int(np.count_nonzero((b > 150) & (r < 90) & (g < 90)))
    return red, blue


def import_obj(session, path: Path):
    """File → Import → (OBJ/STL row) → native dialog → path → IDOK."""
    import m7_common as m7
    from harness import export_util, winutil
    for needle in ("obj", "stl"):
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


def confirm_import_dialog(session):
    """Accept the import options dialog.

    2.5.0: File→Import of a textured OBJ opens the two-step 'Import Model'
    dialog (Color Simplification → Filament Mapping & Mixing); its Next/
    Confirm buttons sit under a Shell_SystemDim overlay, so the shared
    import_util hides that overlay and clicks Next→Confirm. If no 2.5.0
    dialog shows up (2.4.2), fall back to the legacy 'Obj file Import
    color' Append→OK path."""
    from harness import import_util, mixing_util, winutil
    if import_util.accept_import_dialog(session, timeout_s=8.0):
        print(f"{LOG} 2.5.0 Import Model dialog confirmed")
        return True
    if import_util.find_import_dialog(session) is not None:
        print(f"{LOG} 2.5.0 Import Model dialog present but not confirmed")
        return False
    # --- legacy 2.4.2 path ---
    time.sleep(2.0)
    for hwnd, pid in winutil.enum_windows():
        if pid != session.pid:
            continue
        cls = winutil.window_class(hwnd)
        title = winutil.window_title(hwnd)
        if cls != "#32770" or "choose one or more" in title.lower():
            continue
        kids = mixing_util.children(hwnd)
        print(f"{LOG} import dialog title={title!r} "
              f"children={[(t, c) for t, c, _r, _h in kids]}")

        def click_label(label):
            for text, _cls, rect, _child in kids:
                if (text or "").strip().lower() == label:
                    x = (rect[0] + rect[2]) // 2
                    y = (rect[1] + rect[3]) // 2
                    winutil.msg_click_screen(x, y, root_hwnd=hwnd)
                    print(f"{LOG} import dialog clicked {text!r}")
                    return True
            return False

        # Default OK maps the two OBJ colour clusters onto the nearest existing
        # filament slots; with the seeded multi-filament profile the blue
        # cluster can land on a red slot. "Append" adds the cluster colours to
        # the filament list first, so the two face colours survive.
        if click_label("append"):
            time.sleep(1.5)
            kids = mixing_util.children(hwnd)
            print(f"{LOG} after Append: {[(t, c) for t, c, _r, _h in kids]}")
        if click_label("ok"):
            return True
        winutil.press_enter(hwnd)
        print(f"{LOG} import dialog default-Enter sent")
        return True
    print(f"{LOG} no import options dialog found")
    return False


def main() -> int:
    import argparse
    import m7_common as m7
    import m8x_188 as c188
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    P.unlink(missing_ok=True)
    G.unlink(missing_ok=True)
    session = boot_session(args, model=None)
    try:
        time.sleep(3.0)
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["empty bed at boot"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        if not import_obj(session, OBJ):
            results["File -> Import -> OBJ"] = "FAIL (import dispatch/dialog)"
            return m7.m7_verdict(results)
        confirm_import_dialog(session)

        deadline = time.monotonic() + 120
        frac = frac0
        info = ""
        while time.monotonic() < deadline:
            time.sleep(2.0)
            frac = m7.model_colored_frac(session)
            info = m7.object_info_text(session) or ""
            if frac >= 0.002 or "two_color" in info.lower():
                break
        print(f"{LOG} after import: frac={frac:.3%} info={info[:80]!r}")
        results["OBJ imports and displays"] = (
            "PASS" if frac >= 0.002 else f"FAIL (frac={frac:.3%})")
        if frac < 0.002:
            return m7.m7_verdict(results)

        if not m7.save_project_as(session, P):
            results["save project"] = "FAIL"
            return m7.m7_verdict(results)

        items, plates = c188.project_geom(P)
        names = [n for _m, n in sorted(items.values())]
        print(f"{LOG} project items={names} plates={plates}")
        results["project contains imported object(s)"] = (
            f"PASS ({names})" if items else "FAIL (no items)")

        colors, ids = material_colors(P)
        proj_colors, paint, extruders = project_colour_info(P)
        red_px, blue_px = visual_red_blue(session)
        # 2.5.0 maps the OBJ's two MTL colours onto filament slots through the
        # new Import Model dialog (Direct Filament Mapping): the imported
        # colours come out as red/blue-family values (measured #ED1C24 /
        # #1919E5, not the old exact #E61919/#1A1DE5), appended after the
        # seeded slots. Identify them by colour family, last occurrence, so a
        # pre-existing red slot in the profile cannot shadow the import.
        red_slots = [i + 1 for i, c in enumerate(proj_colors) if is_red(c)]
        blue_slots = [i + 1 for i, c in enumerate(proj_colors) if is_blue(c)]
        import_slots = (sorted({red_slots[-1], blue_slots[-1]})
                        if red_slots and blue_slots else [])
        print(f"{LOG} 3mf display={colors} project_colors={proj_colors} "
              f"material_ids={sorted(ids)} paint={paint} extruders={extruders} "
              f"red_slots={red_slots} blue_slots={blue_slots} "
              f"pixels={red_px}/{blue_px}")
        # The 2.5.0 import appends the two mapped colours as filament slots in
        # project_settings; require both colour families on the plate, and
        # later require the gcode to use their slots.
        two_colors = (len(import_slots) == 2
                      and red_px > 50 and blue_px > 50)
        results["two material colours in 3mf"] = (
            f"PASS (import_slots={import_slots}, pixels={red_px}/{blue_px})"
            if two_colors else
            f"FAIL (display={colors}, project={proj_colors}, "
            f"paint={paint}, extruders={extruders}, "
            f"red_slots={red_slots}, blue_slots={blue_slots}, "
            f"pixels={red_px}/{blue_px})")

        if not m7.op_slice(session, results, key="slice + export",
                           export_to=G):
            return m7.m7_verdict(results)

        data = G.read_bytes()
        import m8_common as m8
        used = m8.used_filaments(data)
        print(f"{LOG} used filaments={used} import slots={import_slots}")
        results["gcode uses two filament slots"] = (
            f"PASS ({used})" if len(used) >= 2 else f"FAIL ({used})")
        results["gcode uses the imported red/blue slots"] = (
            f"PASS (used={used}, import_slots={import_slots})"
            if len(import_slots) == 2 and set(import_slots) <= set(used)
            else f"FAIL (used={used}, import_slots={import_slots})")
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
