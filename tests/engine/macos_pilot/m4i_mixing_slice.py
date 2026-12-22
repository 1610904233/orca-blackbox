#!/usr/bin/env python3
# m4i_mixing_slice.py — macOS port: Feishu #89 four-mode painted slice/export.
# feishu: baseline#89  (macOS port; corresponds to the enabled Windows
#         m4i_mixing_slice, registered in cases.MACOS_BASELINE)
# #157 (painted multi-material print/upload + device chain) is NOT claimed.
#
# Feishu #89 expected:
#   four mode schemes (Ratio/Cycle/Match/Gradient), the model painted with the
#   mix, slice, and the mixed part of the gcode matches the schemes
#   (filament order/colour/wipe tower).  Print/upload is manual on macOS.
#
# Fixture: fixtures/cube_4asa_mixing.3mf is the user's saved 0.4 project:
#   4x Generic ASA physical (1-4) + 4 mixed schemes (5-8: 50/50,
#   25/25/25/25, 65/19/15, gradient 80/20) and a painted Cube whose
#   paint_color data lives in 3D/Objects/Cube_1.model.  This is the exact
#   project that painted the model in the user's reference video.
#
# The test verifies:
#   - the project really has 4 ASA + 4 mixed definitions and paint_color data;
#   - the sidebar Color Mixing list shows the four scheme entries;
#   - the test itself erases the paint and strokes chips 5-8 on the model:
#     each stroke colour matches the selected mixed filament under the
#     measured face shading, and the viewport background is unchanged (so the
#     colour deltas are paint, not a camera rotation);
#   - slicing succeeds and the gcode header carries all four
#     mixed_filament_definitions (incl. the gradient cm3 80/20) and wipe_tower;
#   - the sliced toolpath has tool changes (physical ASA rows are the four
#     nozzles; the mixed schemes are ratios of those ASA filaments).
#
# Painting uses the user-verified wide layout (1560x918): click the model to
# select it, then the 3D-toolbar Color Painting icon (1240,90).  Without the
# model selection the icon does not open the palette.  The palette sits at
# x>=1145 and no longer covers the model; Circle is the first tool icon.  The
# window is restored to 1200x800 before slicing because slice_and_export maps
# its button by the window scale.
#
# Artifacts: artifacts/mac/pilot/m4i/{report.log,result.json,work/*.gcode,
#            *.png}.

from __future__ import annotations

import argparse
import re
import shutil
import sys
import time
import traceback
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[3]       # repo root
ENGINE = Path(__file__).resolve().parents[1]     # tests/engine
PILOTS = Path(__file__).resolve().parent         # tests/engine/macos_pilot
for path in (str(HERE), str(ENGINE), str(PILOTS)):
    if path not in sys.path:
        sys.path.insert(0, path)

from harness.platform.factory import get_driver  # noqa: E402
from harness.platform.macos import _ax_set  # noqa: E402
from harness.platform.macos_ocr import recognize_text  # noqa: E402
from mac_common import (  # noqa: E402
    ARTIFACTS, Reporter, close_app, launch_and_focus, slice_and_export,
    wait_for_model,
)
import mac_gcode  # noqa: E402
import numpy as np  # noqa: E402
import ApplicationServices as AS  # noqa: E402
import Quartz  # noqa: E402
from m8a_fit_view import _fit  # noqa: E402
from m8b_official_color import drag  # noqa: E402

OUT = ARTIFACTS / "pilot" / "m4i"
DEFAULT_MODEL = PILOTS / "fixtures" / "cube_4asa_mixing.3mf"

WIDE = (1560, 918)
NORMAL = (1200, 800)
PAINT_ICON = (1240, 90)        # 3D toolbar, wide layout
ERASE_ALL = (1251, 505)        # palette button
CIRCLE = (1177, 267)           # first tool icon; default is already Circle
CHIP_X = {1: 1168, 2: 1223, 3: 1274, 4: 1324,
          5: 1377, 6: 1429, 7: 1480, 8: 1532}
CHIP_Y = 155
STROKE_CHIPS = (5, 6, 7, 8)
STROKE_Y_FRACS = (0.40, 0.57, 0.74, 0.91)  # of the model bbox height
VIEWPORT = (880, 350, 1120, 600)           # model search box (window coords)


def resize_window(driver, app, win, width: int, height: int):
    """Set the main window to width x height at (0,30) and re-find it."""
    size = AS.AXValueCreate(AS.kAXValueCGSizeType,
                            Quartz.CGSizeMake(width, height))
    pos = AS.AXValueCreate(AS.kAXValueCGPointType,
                           Quartz.CGPointMake(0, 30))
    _ax_set(win.handle, AS.kAXSizeAttribute, size)
    _ax_set(win.handle, AS.kAXPositionAttribute, pos)
    time.sleep(1.5)
    fresh = driver.find_main_window(app.pid, timeout_s=5)
    driver.window_rect(fresh)
    return fresh


def _bgra(frame):
    return np.frombuffer(frame.data, np.uint8).reshape(
        frame.height, frame.width, 4)


def _view(frame):
    return _bgra(frame)[:, :, :3].astype(int)


def _patch(arr, x, y, half=3):
    return tuple(int(v) for v in np.median(
        arr[y - half:y + half + 1, x - half:x + half + 1].reshape(-1, 3),
        axis=0))


def _dist(a, b):
    return max(abs(int(a[i]) - int(b[i])) for i in range(3))


def model_bbox(arr):
    """Bounding box of the saturated model pixels inside the viewport."""
    x0, y0, x1, y1 = VIEWPORT
    sub = arr[y0:y1, x0:x1]
    mx = sub.max(axis=2)
    mn = sub.min(axis=2)
    mask = (mx - mn > 40) & (mx > 90)
    ys, xs = np.nonzero(mask)
    if len(xs) < 200:
        return None
    return (int(xs.min()) + x0, int(ys.min()) + y0,
            int(xs.max()) + x0, int(ys.max()) + y0)


def chip_color(arr, x, y):
    """Median BGR of the saturated disc inside one palette chip."""
    pts = []
    for dy in range(-5, 6):
        for dx in range(-5, 6):
            if dx * dx + dy * dy > 25:
                continue
            v = arr[y + dy, x + dx]
            if int(max(v)) - int(min(v)) > 25:
                pts.append(v)
    if not pts:
        return None
    return tuple(int(v) for v in np.median(np.array(pts), axis=0))


def paint_mixed_strokes(driver, win):
    """Select the model, open Color Painting, erase, stroke chips 5-8.

    Returns a dict with the measured stroke colours and palette state.  The
    wide layout keeps the palette (x>=1145) right of the model, so no camera
    pan is needed and the viewport background must stay unchanged.
    """
    res = {"bbox": None, "palette_open": False, "rows": {},
           "deltas": {}, "nearest": {}, "expected_dist": {},
           "bg_deltas": [], "chip_colors": {}}
    frame = driver.capture(win)
    bbox = model_bbox(_view(frame))
    res["bbox"] = bbox
    if bbox is None:
        return res
    x0, y0, x1, y1 = bbox
    height = max(1, y1 - y0)
    cx = (x0 + x1) // 2
    pt = (cx, int(round(y0 + 0.25 * height)))  # top face: selects the object

    driver.click(win.rect.x + pt[0], win.rect.y + pt[1])
    time.sleep(1.0)
    driver.click(win.rect.x + PAINT_ICON[0], win.rect.y + PAINT_ICON[1])
    time.sleep(2.0)
    start = driver.capture(win)
    start.save_png(OUT / "palette.png")
    text = " ".join(w.text.lower() for w in recognize_text(start))
    res["palette_open"] = ("selected filament" in text
                           and "erase all painting" in text)
    arr_start = _view(start)

    driver.click(win.rect.x + ERASE_ALL[0], win.rect.y + ERASE_ALL[1])
    time.sleep(1.2)
    driver.click(win.rect.x + CIRCLE[0], win.rect.y + CIRCLE[1])
    time.sleep(0.7)
    before = driver.capture(win)
    before.save_png(OUT / "erased.png")
    arr_before = _view(before)

    rows = [int(round(y0 + frac * height)) for frac in STROKE_Y_FRACS]
    for chip, row in zip(STROKE_CHIPS, rows):
        driver.click(win.rect.x + CHIP_X[chip], win.rect.y + CHIP_Y)
        time.sleep(0.5)
        drag(win.rect.x + x0 + 8, win.rect.y + row,
             win.rect.x + x1 - 8, win.rect.y + row, steps=16)
        time.sleep(0.4)
    after = driver.capture(win)
    after.save_png(OUT / "painted.png")
    arr_after = _view(after)

    # Chip 1 is selected in `start`, chip 8 in `after`; sample each chip in a
    # frame where it is not selected so its interior colour is unshaded.
    for chip, x in CHIP_X.items():
        c = chip_color(arr_after if chip == 1 else arr_start, x, CHIP_Y)
        if c is None:
            c = chip_color(arr_start if chip == 1 else arr_after, x, CHIP_Y)
        res["chip_colors"][chip] = c

    for (bx, by) in ((600, 200), (800, 700)):
        res["bg_deltas"].append(_dist(_patch(arr_before, bx, by),
                                      _patch(arr_after, bx, by)))

    c1 = res["chip_colors"].get(1)
    for chip, row in zip(STROKE_CHIPS, rows):
        b = _patch(arr_before, cx, row)
        a = _patch(arr_after, cx, row)
        res["rows"][chip] = (row, b, a)
        res["deltas"][chip] = _dist(b, a)
        if c1 is None:
            continue
        # Lighting factor from the unpainted base (filament 1) on this face.
        ratios = [b[i] / c1[i] for i in range(3) if c1[i] > 30]
        if not ratios:
            continue
        scale = sum(ratios) / len(ratios)
        dists = {}
        for idx, c in res["chip_colors"].items():
            if c is None:
                continue
            dists[idx] = max(abs(a[j] - c[j] * scale) for j in range(3))
        if dists:
            res["nearest"][chip] = min(dists, key=dists.get)
            res["expected_dist"][chip] = dists.get(chip)

    driver.click(win.rect.x + PAINT_ICON[0], win.rect.y + PAINT_ICON[1])
    time.sleep(1.0)
    return res


def labels(driver, win):
    return [(w.text.strip(), w.rect) for w in recognize_text(driver.capture(win))
            if w.rect.x < 330 and 520 < w.rect.y < 690
            and ("->" in w.text or "%" in w.text)]


def read_project(path: Path):
    """Return (cfg, mixed_defs, paint_color_count) from the 3MF."""
    with zipfile.ZipFile(path) as z:
        cfg = __import__("json").loads(
            z.read("Metadata/project_settings.config").decode("utf-8"))
        defs = [d for d in
                str(cfg.get("mixed_filament_definitions", "")).split(";")
                if d.strip()]
        paint = 0
        for name in z.namelist():
            if name.startswith("3D/Objects/") and name.endswith(".model"):
                paint += z.read(name).decode("utf-8", "replace").count(
                    "paint_color")
    return cfg, defs, paint


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=None)
    ap.add_argument("--datadir", default=OUT / "profile", type=Path)
    ap.add_argument("--timeout", default=150.0, type=float)
    args = ap.parse_args()

    for d in (args.datadir, OUT / "work"):
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "work").mkdir()
    model = OUT / "work" / "cube_4asa_mixing.3mf"
    shutil.copy2(DEFAULT_MODEL, model)
    gcode = OUT / "work" / "m4i_mixed.gcode"

    rep = Reporter(OUT)
    rep.log("=== m4i macOS four-mode painted slice + export (#89) ===")
    rep.log(f"datadir={args.datadir} model={model}")

    driver = None
    app = None
    win = None
    exit_code = 2
    try:
        cfg, defs, paint = read_project(model)
        fil = cfg.get("filament_settings_id") or []
        rep.check("#89 工程为 4×Generic ASA 0.4",
                  len(fil) == 4 and all("Generic ASA" in str(x) for x in fil),
                  f"filaments={fil}")
        rep.check("#89 工程含 4 个混色方案定义", len(defs) == 4,
                  f"defs={len(defs)} {defs}")
        rep.check("#89 模型已用混色方案涂色（paint_color）", paint > 0,
                  f"paint_color occurrences={paint}")

        driver = get_driver()
        rep.check("driver available", True, type(driver).__name__)
        app, win = launch_and_focus(
            driver, args.datadir, model=model,
            timeout_s=args.timeout, log_path=OUT / "app_launch.log")
        rep.check("launch", True, f"pid={app.pid} title={win.title!r}")
        ok, frame, frac, _seen = wait_for_model(
            driver, app, win, timeout_s=120.0, threshold=0.02)
        frame.save_png(OUT / "loaded.png")
        rep.check("painted project loads", ok, f"colored={frac:.4f}")
        if not ok:
            return rep.save({"stage": "load"})

        width, height = WIDE
        win = resize_window(driver, app, win, width, height)
        _fit(driver, win)
        time.sleep(1.5)
        rep.log(f"[INFO] wide window rect={win.rect.to_xywh()}")

        ents = labels(driver, win)
        texts = [t for t, _r in ents]
        rep.log(f"[INFO] Color Mixing entries={texts}")
        rep.check("#89 侧栏展示 4 个混色方案",
                  len(ents) >= 4, f"entries={texts}")
        rep.check("#89 含渐变方案（F3->F2）",
                  any("F3->F2" in t.replace(" ", "") for t in texts), f"entries={texts}")
        driver.capture(win).save_png(OUT / "entries.png")

        painted = paint_mixed_strokes(driver, win)
        rep.log(f"[INFO] paint bbox={painted['bbox']} rows={painted['rows']}")
        rep.log(f"[INFO] paint deltas={painted['deltas']} "
                f"nearest={painted['nearest']} "
                f"expected_dist={painted['expected_dist']} "
                f"bg={painted['bg_deltas']}")
        rep.check("#89 先选模型再开 Color Painting（调色板打开）",
                  painted["palette_open"], f"palette={painted['palette_open']}")
        rep.check("#89 测试自行擦除并用 chips 5-8 涂色（4 条笔迹变色）",
                  painted["bbox"] is not None
                  and all(painted["deltas"].get(chip, 0) >= 25
                          for chip in STROKE_CHIPS),
                  f"deltas={painted['deltas']}")
        rep.check("#89 每条笔迹颜色对应所选的混色耗材",
                  all(painted["nearest"].get(chip) == chip
                      and painted["expected_dist"].get(chip, 999) <= 40
                      for chip in STROKE_CHIPS),
                  f"nearest={painted['nearest']} "
                  f"dist={painted['expected_dist']}")
        rep.check("#89 涂色期间视图未被旋转（背景不变）",
                  bool(painted["bg_deltas"])
                  and all(d <= 6 for d in painted["bg_deltas"]),
                  f"bg_deltas={painted['bg_deltas']}")
        if painted["bbox"] is None:
            return rep.save({"stage": "paint"})

        # slice_and_export maps the button by window scale; restore the
        # normal layout after painting so its click lands on Slice plate.
        width, height = NORMAL
        win = resize_window(driver, app, win, width, height)
        time.sleep(1.0)

        if not slice_and_export(driver, win, rep, gcode,
                                [OUT / "work", OUT, ARTIFACTS / "pilot",
                                 HERE / "fixtures"]):
            rep.check("混色切片并导出", False, "slice/export failed")
            return rep.save({"stage": "slice"})
        rep.check("混色切片并导出", True,
                  f"size={gcode.stat().st_size}")
        data = gcode.read_bytes()
        text = gcode.read_text(errors="replace")
        tools = mac_gcode.tool_changes(data)
        used = mac_gcode.used_filaments(data)
        m = re.search(r"^; mixed_filament_definitions = (.*)$", text, re.M)
        gdefs = [d for d in (m.group(1).split(";") if m else []) if d.strip()]
        rep.log(f"[INFO] tools={tools} used={used} defs={gdefs}")
        rep.check("#89 gcode 含 4 个混色定义", len(gdefs) == 4,
                  f"defs={len(gdefs)} {gdefs}")
        rep.check("#89 gcode 含渐变 80/20 定义（cm3/r1）",
                  any("cm3" in d and "0.8000" in d for d in gdefs),
                  f"defs={gdefs}")
        rep.check("#89 gcode 含擦除塔配置",
                  "wipe_tower" in text.lower(),
                  "wipe_tower present" if "wipe_tower" in text.lower()
                  else "wipe_tower missing")
        rep.check("#50 gcode 含 >=2 种换刀指令", len(tools) >= 2,
                  f"tools={tools}")
        rep.check("#89 物理 ASA 耗材参与切片（4 行用量）",
                  re.search(r"^; filament used \[mm\] = ([0-9., ]+)$",
                            text, re.M) is not None
                  and len(re.search(r"^; filament used \[mm\] = ([0-9., ]+)$",
                                    text, re.M).group(1).split(",")) == 4,
                  "filament used rows")

        rep.check("app alive", app.alive())
        alive_before = app.alive()
        closed = close_app(driver, app, win)
        app = None
        rep.check("软件正常关闭", alive_before and closed,
                  f"alive_before={alive_before} closed={closed}")
    except Exception as exc:  # noqa: BLE001
        rep.check("unexpected", False, f"{type(exc).__name__}: {exc}")
        traceback.print_exc()
    finally:
        if app is not None:
            try:
                rep.check("close", close_app(driver, app, win))
            except Exception as exc:  # noqa: BLE001
                rep.check("close", False, f"{type(exc).__name__}: {exc}")
        exit_code = rep.save({
            "covered": ["#89"],
            "partial": ["#89 physical print/upload is manual on macOS"],
        })
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
