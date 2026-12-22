#!/usr/bin/env python3
# m4e_mixing_paint.py — macOS port: Feishu #39 Color Painting palette and
# mixed-chip painting.
# feishu: baseline#39  (表1 record rec27nP0h5gTzo; the macOS status table has
#         no #39 record, so this case is delivered against 表1 #39)
#
# Feishu #39 expected:
#   1. click the paint (brush) icon -> the panel shows physical colour chips
#      plus the mixed chip(s);
#   2. click a mixed chip -> paint the model -> the painted area matches the
#      mixed colour preview.
#
# macOS mapping (user-verified wide layout 1560x918):
#   select the model first, then the 3D-toolbar Color Painting icon at
#   (1240,90); without the selection the icon does not open the palette.
#   The palette is right-aligned and its left edge depends on the number of
#   filaments (5 physical + 1 mixed here), so the chip / tool / Erase
#   positions are detected from the captured frame instead of hard-coded.
#   The fixture's object is assigned to the mixed filament (extruder 6), so
#   the model base is already the mixed green and erasing paint cannot make
#   the mixed chip visible.  The test therefore strokes the same line twice:
#   first with physical chip 1 (PETG gold), then with the mixed chip 6.  The
#   second (mixed) stroke overwrites the first, so the colour change from
#   gold to green proves the mixed chip paints, and the final colour is
#   compared with the chip6/chip1 ratio (same face, same lighting).  The
#   viewport background must stay unchanged (the delta is paint, not a
#   camera rotation).
#
# Artifacts: artifacts/mac/pilot/m4e/{report.log,result.json,*.png}.

from __future__ import annotations

import argparse
import shutil
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parents[3]       # repo root
ENGINE = Path(__file__).resolve().parents[1]     # tests/engine
PILOTS = Path(__file__).resolve().parent         # tests/engine/macos_pilot
for path in (str(HERE), str(ENGINE), str(PILOTS)):
    if path not in sys.path:
        sys.path.insert(0, path)

import ApplicationServices as AS  # noqa: E402
import numpy as np  # noqa: E402
import Quartz  # noqa: E402

from harness.platform.base import Rect  # noqa: E402
from harness.platform.factory import get_driver  # noqa: E402
from harness.platform.macos import _ax_set  # noqa: E402
from harness.platform.macos_ocr import recognize_text  # noqa: E402
from mac_common import (  # noqa: E402
    ARTIFACTS, Reporter, close_app, launch_and_focus, wait_for_model,
)
from m8a_fit_view import _fit  # noqa: E402
from m8b_official_color import drag  # noqa: E402

OUT = ARTIFACTS / "pilot" / "m4e"
DEFAULT_MODEL = HERE / "fixtures" / "mixed_filament_test.3mf"

WIDE = (1560, 918)
PAINT_ICON = (1240, 90)        # 3D toolbar, wide layout
CHIP_BAND = (1145, 140, 1545, 175)
TOOL_BAND = (1145, 258, 1545, 278)
VIEWPORT = (880, 350, 1120, 600)
CHIP_Y = 155
TOOL_Y = 267


def tooltip_below(driver, win, x, y, dwell=1.6):
    driver.move(win.rect.x + x, win.rect.y + y)
    time.sleep(dwell)
    words = recognize_text(
        driver.capture_screen(),
        Rect(win.rect.x + x - 90, win.rect.y + y + 8, 300, 70))
    return " ".join(w.text for w in words).strip()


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


def _view(frame):
    return np.frombuffer(frame.data, np.uint8).reshape(
        frame.height, frame.width, 4)[:, :, :3].astype(int)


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


def runs_at(frame, band, min_width=5, gap=3):
    """Best row of non-background column runs inside band (x0,y0,x1,y1)."""
    arr = _view(frame)
    x0, y0, x1, y1 = band
    best = []
    for y in range(y0, y1):
        row = arr[y, x0:x1]
        bg = np.abs(row - 255).max(axis=1) <= 28
        xs = np.where(~bg)[0] + x0
        runs = []
        if len(xs):
            start = prev = xs[0]
            for x in xs[1:]:
                if x - prev > gap:
                    runs.append((int(start), int(prev)))
                    start = x
                prev = x
            runs.append((int(start), int(prev)))
        runs = [r for r in runs if r[1] - r[0] >= min_width]
        if len(runs) > len(best):
            best = runs
    return best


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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=None)
    ap.add_argument("--datadir", default=OUT / "profile", type=Path)
    ap.add_argument("--timeout", default=150.0, type=float)
    args = ap.parse_args()

    if args.datadir.exists():
        shutil.rmtree(args.datadir, ignore_errors=True)
    OUT.mkdir(parents=True, exist_ok=True)
    rep = Reporter(OUT)
    rep.log("=== m4e macOS Color Painting palette + mixed-chip paint ===")

    driver = None
    app = None
    win = None
    exit_code = 2
    try:
        driver = get_driver()
        rep.check("driver available", True, type(driver).__name__)
        app, win = launch_and_focus(
            driver, args.datadir, model=DEFAULT_MODEL,
            timeout_s=args.timeout, log_path=OUT / "app_launch.log")
        rep.check("launch", True, f"pid={app.pid} title={win.title!r}")
        ok, _f, frac, _seen = wait_for_model(
            driver, app, win, timeout_s=120.0, threshold=0.03)
        rep.check("multicolor project loads", ok, f"colored={frac:.4f}")
        if not ok:
            return rep.save({"stage": "load"})

        width, height = WIDE
        win = resize_window(driver, app, win, width, height)
        _fit(driver, win)
        time.sleep(1.5)
        frame = driver.capture(win)
        frame.save_png(OUT / "fit.png")
        rep.log(f"[INFO] wide window rect={win.rect.to_xywh()}")
        bbox = model_bbox(_view(frame))
        rep.check("model found in viewport", bbox is not None, str(bbox))
        if bbox is None:
            return rep.save({"stage": "model"})
        x0, y0, x1, y1 = bbox
        height = max(1, y1 - y0)
        cx = (x0 + x1) // 2
        pt = (cx, int(round(y0 + 0.25 * height)))

        driver.click(win.rect.x + pt[0], win.rect.y + pt[1])
        time.sleep(1.0)
        driver.click(win.rect.x + PAINT_ICON[0], win.rect.y + PAINT_ICON[1])
        time.sleep(2.0)
        driver.move(win.rect.x + pt[0], win.rect.y + pt[1])
        time.sleep(0.8)
        frame = driver.capture(win)
        frame.save_png(OUT / "palette.png")
        words = recognize_text(frame)
        text = " ".join(w.text for w in words).lower()
        rep.log(f"[INFO] palette OCR={text[-220:]!r}")
        rep.check("Color Painting gizmo activates (palette opens)",
                  "remap filaments" in text and "erase all painting" in text,
                  text[:140])
        mixed_entries = [w.text for w in words
                         if "%" in w.text and w.rect.x < 330]
        rep.check("sidebar shows the mixed color scheme",
                  bool(mixed_entries), f"entries={mixed_entries}")

        chips = runs_at(frame, CHIP_BAND)
        centers = [((a + b) // 2, CHIP_Y) for a, b in chips]
        rep.log(f"[INFO] chips={chips} centers={centers}")
        rep.check("palette shows physical + mixed chips (>=5)",
                  len(centers) >= 5, f"chips={len(centers)} {chips}")
        tools = runs_at(frame, TOOL_BAND)
        rep.log(f"[INFO] tools={tools}")
        if len(centers) < 5 or not tools:
            return rep.save({"stage": "palette"})

        erase = next((w for w in words
                      if "erase" in w.text.lower()
                      and "painting" in w.text.lower()), None)
        rep.check("Erase all painting control found", erase is not None,
                  f"@{erase.rect.to_xywh()}" if erase else "not found")
        if erase is None:
            return rep.save({"stage": "erase"})
        ex, ey = erase.rect.center
        t_start, t_end = tools[0]
        circle = ((t_start + t_end) // 2, TOOL_Y)

        driver.click(win.rect.x + ex, win.rect.y + ey)
        time.sleep(1.2)
        driver.click(win.rect.x + circle[0], win.rect.y + circle[1])
        time.sleep(0.7)
        before = driver.capture(win)
        before.save_png(OUT / "erased.png")
        arr_before = _view(before)

        row = int(round(y0 + 0.60 * height))
        first_x, first_y = centers[0]
        driver.click(win.rect.x + first_x, win.rect.y + first_y)
        time.sleep(0.6)
        drag(win.rect.x + x0 + 8, win.rect.y + row,
             win.rect.x + x1 - 8, win.rect.y + row, steps=16)
        time.sleep(0.8)
        mid = driver.capture(win)
        mid.save_png(OUT / "chip1_stroke.png")
        arr_mid = _view(mid)

        mixed_x, mixed_y = centers[-1]
        # 2.5.0: the first click after a stroke can be swallowed by the chip
        # hover tooltip; click again before stroking.
        driver.click(win.rect.x + mixed_x, win.rect.y + mixed_y)
        time.sleep(0.25)
        driver.click(win.rect.x + mixed_x, win.rect.y + mixed_y)
        time.sleep(0.8)
        drag(win.rect.x + x0 + 8, win.rect.y + row,
             win.rect.x + x1 - 8, win.rect.y + row, steps=16)
        time.sleep(1.0)
        after = driver.capture(win)
        after.save_png(OUT / "painted.png")
        arr_after = _view(after)

        m = _patch(arr_mid, cx, row)
        a = _patch(arr_after, cx, row)
        delta = _dist(m, a)
        bg = _dist(_patch(arr_before, 700, 200),
                   _patch(arr_after, 700, 200))
        rep.log(f"[INFO] chip1 stroke {m} -> mixed chip "
                f"@({mixed_x},{mixed_y}) {a} delta={delta} bg={bg}")
        rep.check("mixed chip overwrites the physical stroke "
                  "(colour changes)", delta >= 25, f"delta={delta}")

        chip_cols = {}
        for idx, (chx, chy) in enumerate(centers, start=1):
            if idx == 1:
                src, alt = arr_after, arr_mid
            elif idx == len(centers):
                src, alt = arr_mid, arr_after
            else:
                src, alt = arr_after, arr_mid
            c = chip_color(src, chx, chy)
            if c is None:
                c = chip_color(alt, chx, chy)
            chip_cols[idx] = c
        rep.log(f"[INFO] chip colours={chip_cols}")
        c1 = chip_cols.get(1)
        cmix = chip_cols.get(len(centers))
        nearest = expected = None
        if c1 is not None and cmix is not None:
            dists = {}
            for idx, c in chip_cols.items():
                if c is None:
                    continue
                dists[idx] = max(
                    abs(a[j] - m[j] * c[j] / c1[j])
                    for j in range(3) if c1[j] > 30)
            if dists:
                nearest = min(dists, key=dists.get)
                expected = dists.get(len(centers))
        rep.log(f"[INFO] mixed chip={len(centers)} nearest={nearest} "
                f"dist={expected}")
        rep.check("stroke colour matches the selected mixed chip",
                  nearest == len(centers) and expected is not None
                  and expected <= 40,
                  f"nearest={nearest} dist={expected}")
        rep.check("painting did not rotate the view (background unchanged)",
                  bg <= 6, f"bg={bg}")

        driver.click(win.rect.x + PAINT_ICON[0], win.rect.y + PAINT_ICON[1])
        time.sleep(1.5)
        after_text = " ".join(
            w.text for w in recognize_text(driver.capture(win))).lower()
        rep.check("gizmo 关闭（面板消失）", "remap filaments" not in after_text,
                  after_text[:120])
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
            "covered": ["#39"],
            "partial": ["#157 painted print/upload + device chain is manual"],
        })
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
