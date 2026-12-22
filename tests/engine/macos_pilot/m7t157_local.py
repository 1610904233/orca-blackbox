#!/usr/bin/env python3
# m7t157_local.py — macOS local chain for Feishu #157 (PARTIAL by design).
# feishu: baseline#157
#
# Feishu #157:
#   启动Orca→导入模型→涂色→耗材切换→切片→预打印更改耗材→上传本地文件打印→
#   局域网设备绑定→监控→解绑→关闭软件
#
# This macOS local sandbox runs the automatable head of the chain in ONE
# session: launch/import -> paint the model with the mixed chip -> change
# the filament (Change Filament -> Snapmaker PLA Silk) -> slice/export ->
# close.  Pre-print filament replacement, upload/local print, device
# binding/monitor/unbind are manual (device chain) and are NOT claimed.
#
# Reuses the verified #39 paint helpers (wide layout) and the #89 slice
# helper.  The painted model is the mixed_filament_test fixture (5 physical
# + 1 mixed chip); the same row is stroked first with physical chip 1 and
# then with the mixed chip so the mixed paint is visibly observable.
#
# Artifacts: artifacts/mac/pilot/m7t157/{report.log,result.json,*.png,
#            work/*.gcode}.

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

from harness.platform.factory import get_driver  # noqa: E402
from harness.platform.macos_ocr import recognize_text  # noqa: E402
from mac_common import (  # noqa: E402
    ARTIFACTS, Reporter, close_app, launch_and_focus, slice_and_export,
    wait_for_model,
)
from m4e_mixing_paint import (  # noqa: E402
    CHIP_BAND, CHIP_Y, PAINT_ICON, TOOL_BAND, TOOL_Y, WIDE, _dist, _patch,
    _view, chip_color, model_bbox, resize_window, runs_at,
)
from m8a_fit_view import _fit  # noqa: E402
from m8b_official_color import drag  # noqa: E402
import m8d_purifier_gcode as c8d  # noqa: E402

OUT = ARTIFACTS / "pilot" / "m7t157"
DEFAULT_MODEL = HERE / "fixtures" / "mixed_filament_test.3mf"
NORMAL = (1200, 800)
MODEL_POINT = (814, 396)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=None)
    ap.add_argument("--datadir", default=OUT / "profile", type=Path)
    ap.add_argument("--timeout", default=150.0, type=float)
    args = ap.parse_args()

    work = OUT / "work"
    for path in (args.datadir, work):
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)
    work.mkdir(parents=True)
    OUT.mkdir(parents=True, exist_ok=True)
    model = OUT / "source.3mf"
    shutil.copy2(DEFAULT_MODEL, model)
    gcode = work / "m7t157.gcode"

    rep = Reporter(OUT)
    rep.log("=== m7t157 macOS local chain (paint -> filament -> slice) ===")

    driver = None
    app = None
    win = None
    exit_code = 2
    try:
        driver = get_driver()
        rep.check("driver available", True, type(driver).__name__)
        app, win = launch_and_focus(
            driver, args.datadir, model=model,
            timeout_s=args.timeout, log_path=OUT / "app_launch.log")
        rep.check("启动 Orca 并导入模型", True,
                  f"pid={app.pid} title={win.title!r}")
        ok, frame, frac, _seen = wait_for_model(
            driver, app, win, timeout_s=120.0, threshold=0.03)
        frame.save_png(OUT / "loaded.png")
        rep.check("模型载入", ok, f"colored={frac:.4f}")
        if not ok:
            return rep.save({"stage": "load"})

        # --- paint the model (wide layout, as verified for #39) ---
        win = resize_window(driver, app, win, *WIDE)
        _fit(driver, win)
        time.sleep(1.5)
        frame = driver.capture(win)
        frame.save_png(OUT / "wide.png")
        bbox = model_bbox(_view(frame))
        rep.check("模型在视口中定位", bbox is not None, str(bbox))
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
        text = " ".join(w.text.lower() for w in words)
        rep.check("涂色调色板打开", "remap filaments" in text
                  and "erase all painting" in text, text[:140])
        chips = runs_at(frame, CHIP_BAND)
        centers = [((a + b) // 2, CHIP_Y) for a, b in chips]
        tools = runs_at(frame, TOOL_BAND)
        erase = next((w for w in words
                      if "erase" in w.text.lower()
                      and "painting" in w.text.lower()), None)
        rep.check("调色板含物理+混色 chips（>=5）", len(centers) >= 5,
                  f"chips={len(centers)} {chips}")
        rep.check("Circle 工具与 Erase 控件可定位",
                  bool(tools) and erase is not None,
                  f"tools={len(tools)} erase={erase is not None}")
        if len(centers) < 5 or not tools or erase is None:
            return rep.save({"stage": "palette"})

        ex, ey = erase.rect.center
        driver.click(win.rect.x + ex, win.rect.y + ey)
        time.sleep(1.2)
        t0, t1 = tools[0]
        driver.click(win.rect.x + (t0 + t1) // 2, win.rect.y + TOOL_Y)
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
        rep.check("测试自行涂色：混色 chip 覆盖物理笔迹",
                  delta >= 25, f"mid->mixed delta={delta}")
        rep.check("涂色未旋转视图（背景不变）", bg <= 6, f"bg={bg}")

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
        c1 = chip_cols.get(1)
        nearest = expected = None
        if c1 is not None:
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
        rep.check("笔迹颜色对应所选的混色 chip",
                  nearest == len(centers) and expected is not None
                  and expected <= 40,
                  f"nearest={nearest} dist={expected}")

        driver.click(win.rect.x + PAINT_ICON[0], win.rect.y + PAINT_ICON[1])
        time.sleep(1.0)

        # --- restore the normal layout, then switch filament ---
        win = resize_window(driver, app, win, *NORMAL)
        _fit(driver, win)
        time.sleep(1.2)
        driver.click(win.rect.x + MODEL_POINT[0],
                     win.rect.y + MODEL_POINT[1])
        time.sleep(0.8)
        res = c8d.change_filament_to_silk(driver, app, win, rep)
        rep.check("耗材切换（Change Filament -> Snapmaker PLA Silk）",
                  res == "ok", res)

        # --- slice/export ---
        rep.check("切片并导出", slice_and_export(
            driver, win, rep, gcode,
            [work, OUT, ARTIFACTS / "pilot", HERE / "fixtures"]),
            f"size={gcode.stat().st_size if gcode.exists() else 0}")
        text = gcode.read_text(errors="replace") if gcode.exists() else ""
        rep.check("gcode 反映耗材切换（含 Silk）",
                  "silk" in text.lower(), "silk in gcode header")
        rep.check("gcode 正常生成", gcode.exists()
                  and gcode.stat().st_size > 0,
                  f"size={gcode.stat().st_size if gcode.exists() else 0}")
        # Hold the result so the 5 fps recorder flushes the slice/export tail.
        time.sleep(25.0)
        try:
            from harness import macos_video
            macos_video.stop("hold")
        except Exception:
            pass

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
            "covered": ["#157 local head"],
            "partial": ["#157 pre-print filament change/upload/print/"
                        "device binding/monitor/unbind manual"],
        })
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
