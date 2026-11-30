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
#   - slicing succeeds and the gcode header carries all four
#     mixed_filament_definitions (incl. the gradient cm3 80/20) and wipe_tower;
#   - the sliced toolpath has tool changes (physical ASA rows are the four
#     nozzles; the mixed schemes are ratios of those ASA filaments).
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
from harness.platform.macos_ocr import recognize_text  # noqa: E402
from mac_common import (  # noqa: E402
    ARTIFACTS, Reporter, close_app, launch_and_focus, slice_and_export,
    wait_for_model,
)
import mac_gcode  # noqa: E402
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import Quartz  # noqa: E402
from harness.platform.base import Rect  # noqa: E402
from m8a_fit_view import _fit  # noqa: E402
from m8b_official_color import drag  # noqa: E402

OUT = ARTIFACTS / "pilot" / "m4i"
DEFAULT_MODEL = PILOTS / "fixtures" / "cube_4asa_mixing.3mf"


def right_drag(x0, y0, x1, y1, steps=16):
    src = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)

    def post(kind, x, y):
        Quartz.CGEventPost(
            Quartz.kCGHIDEventTap,
            Quartz.CGEventCreateMouseEvent(
                src, kind, Quartz.CGPointMake(x, y),
                Quartz.kCGMouseButtonRight))

    post(Quartz.kCGEventMouseMoved, x0, y0)
    time.sleep(0.1)
    post(Quartz.kCGEventRightMouseDown, x0, y0)
    time.sleep(0.1)
    for i in range(1, steps + 1):
        post(Quartz.kCGEventRightMouseDragged,
             x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps)
        time.sleep(0.03)
    post(Quartz.kCGEventRightMouseUp, x1, y1)
    time.sleep(0.3)


def cyan_blob(frame):
    arr = np.frombuffer(frame.data, np.uint8).reshape(
        frame.height, frame.width, 4)
    b = arr[:, :, 0].astype(int)
    g = arr[:, :, 1].astype(int)
    r = arr[:, :, 2].astype(int)
    mask = ((b > 180) & (g > 120) & (g < 230) & (r < 80)).astype(np.uint8)
    view = np.zeros_like(mask)
    view[120:640, 460:880] = mask[120:640, 460:880]
    n, _lab, stats, cents = cv2.connectedComponentsWithStats(view, 8)
    best = None
    for i in range(1, n):
        area = int(stats[i, cv2.CC_STAT_AREA])
        if area < 150:
            continue
        cx, cy = float(cents[i][0]), float(cents[i][1])
        if best is None or cx > best[0]:
            best = (cx, cy, area)
    return best


def frame_diff(a, b, rect: Rect, threshold: int = 30) -> float:
    n = changed = 0
    for y in range(int(rect.y), int(rect.bottom), 2):
        for x in range(int(rect.x), int(rect.right), 2):
            if y >= a.height or x >= a.width or y >= b.height or x >= b.width:
                continue
            i = (y * a.width + x) * 4
            d = max(abs(a.data[i + c] - b.data[i + c]) for c in range(3))
            n += 1
            if d > threshold:
                changed += 1
    return changed / max(1, n)


def paint_mixed_strokes(driver, win):
    """Fit, pan the cube left of the palette, erase, paint chips 5-8.

    The Cube project's paint palette opens at x~785; the model at the plate
    centre would be covered.  A right-drag pans the camera left first.  Then
    the default Circle brush is used (no tool icon click, which would select
    Height Range) and the mixed chips 5-8 are stroked across the front face.
    """
    _fit(driver, win)
    time.sleep(1.2)
    right_drag(win.rect.x + 700, win.rect.y + 400,
               win.rect.x + 500, win.rect.y + 400)
    time.sleep(0.8)
    blob = cyan_blob(driver.capture(win))
    if blob is None:
        return None
    pt = (int(blob[0]), int(blob[1]))
    driver.click(win.rect.x + pt[0], win.rect.y + pt[1])
    time.sleep(0.8)
    driver.click(win.rect.x + 996, win.rect.y + 90)
    time.sleep(2.0)
    driver.click(win.rect.x + 875, win.rect.y + 492)   # Erase all painting
    time.sleep(1.2)
    before = driver.capture(win)
    for chip_x, dy in ((1016, -12), (1067, -4), (1118, 4), (1169, 12)):
        driver.click(win.rect.x + chip_x, win.rect.y + 145)
        time.sleep(0.5)
        y = pt[1] + dy
        drag(win.rect.x + pt[0] - 10, win.rect.y + y,
             win.rect.x + pt[0] + 10, win.rect.y + y, steps=12)
        time.sleep(0.4)
    after = driver.capture(win)
    after.save_png(OUT / "painted.png")
    changed = frame_diff(before, after,
                         Rect(pt[0] - 30, pt[1] - 30, 60, 60))
    driver.click(win.rect.x + 996, win.rect.y + 90)
    time.sleep(1.0)
    return pt, changed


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

        ents = labels(driver, win)
        texts = [t for t, _r in ents]
        rep.log(f"[INFO] Color Mixing entries={texts}")
        rep.check("#89 侧栏展示 4 个混色方案",
                  len(ents) >= 4, f"entries={texts}")
        rep.check("#89 含渐变方案（F3->F2）",
                  any("F3->F2" in t for t in texts), f"entries={texts}")
        driver.capture(win).save_png(OUT / "entries.png")

        painted = paint_mixed_strokes(driver, win)
        rep.log(f"[INFO] paint strokes={painted}")
        rep.check("#89 测试执行混色涂色（chips 5-8 拖拽）",
                  painted is not None and painted[1] > 0.05,
                  f"changed={painted[1]:.4f}" if painted else "no model")
        if painted is None:
            return rep.save({"stage": "paint"})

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
