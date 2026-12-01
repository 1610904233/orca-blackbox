#!/usr/bin/env python3
# m7t159_local.py — macOS local chain for Feishu #159 (PARTIAL by design).
# feishu: baseline#159
#
# Feishu #159:
#   登录→导入模型→更改打印机预设→耗材合并→切片→预打印更改耗材→上传本地打印
#   →暂停→恢复→退出登录→关闭软件
#
# This macOS local sandbox runs the automatable head of the chain in ONE
# session: launch/import -> switch print preset 0.40 -> 0.24 -> merge the
# mixed scheme into a physical filament -> slice/export -> close.  Login,
# pre-print filament replacement, upload/local print, pause/resume and
# logout/unbind are manual (account/device chain) and are NOT claimed.
#
# Reuses the verified #166 preset switch and #88 merge sequences.
#
# Artifacts: artifacts/mac/pilot/m7t159/{report.log,result.json,*.png,
#            work/*.gcode}.

from __future__ import annotations

import argparse
import re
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
from mac_common import (  # noqa: E402
    ARTIFACTS, Reporter, close_app, launch_and_focus, slice_and_export,
    wait_for_model,
)
import m3e_preset_switch as m3e  # noqa: E402
import m4d_mixing_filops as m4d  # noqa: E402

OUT = ARTIFACTS / "pilot" / "m7t159"
DEFAULT_MODEL = HERE / "fixtures" / "mixed_filament_test.3mf"


def layer_height(path: Path):
    text = path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"^; layer_height = ([0-9.]+)", text, re.M)
    return m.group(1) if m else None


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
    gcode = work / "m7t159.gcode"

    rep = Reporter(OUT)
    rep.log("=== m7t159 macOS local chain (preset -> merge -> slice) ===")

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

        # --- change the print preset 0.40 -> 0.24 (#166 recipe) ---
        rep.check("更改打印机/工艺预设 0.40 -> 0.24",
                  m3e.switch_to_024(driver, win, rep))
        time.sleep(1.2)

        # --- merge the mixed scheme into a physical filament (#88 recipe) ---
        rep.check("耗材合并前：5 个耗材 + 混色方案",
                  m4d.rows(driver, win) == 5
                  and m4d.scheme_present(driver, win),
                  f"rows={m4d.rows(driver, win)} "
                  f"scheme={m4d.scheme_present(driver, win)}")
        driver.click(win.rect.x + m4d.ENTRY_DOTS[0],
                     win.rect.y + m4d.ENTRY_DOTS[1])
        time.sleep(1.0)
        texts = [w.text.lower() for w in m4d.ocr_win(driver, win)]
        rep.check("混色条目菜单（Edit/Merge with/Delete）",
                  "edit" in texts and "merge with" in texts
                  and "delete" in texts, str(texts[:8]))
        driver.move(win.rect.x + 210, win.rect.y + 608)
        time.sleep(1.5)
        flyout = [w for w in m4d.ocr_win(driver, win)
                  if w.rect.x > 340 and 600 < w.rect.y < 730]
        rep.log(f"[INFO] Merge 目标={[(w.text, w.rect.to_xywh()) for w in flyout]}")
        rep.check("Merge with 子菜单列出物理耗材", len(flyout) >= 2,
                  f"targets={len(flyout)}")
        driver.click(win.rect.x + 400, win.rect.y + 615)
        time.sleep(2.0)
        rep.check("合并后混色条目消失、物理耗材不变",
                  not m4d.scheme_present(driver, win)
                  and m4d.rows(driver, win) == 5,
                  f"scheme={m4d.scheme_present(driver, win)} "
                  f"rows={m4d.rows(driver, win)}")
        driver.capture(win).save_png(OUT / "merged.png")

        # --- slice/export ---
        rep.check("切片并导出", slice_and_export(
            driver, win, rep, gcode,
            [work, OUT, ARTIFACTS / "pilot", HERE / "fixtures"]),
            f"size={gcode.stat().st_size if gcode.exists() else 0}")
        lh = layer_height(gcode) if gcode.exists() else None
        rep.log(f"[INFO] gcode layer_height={lh}")
        rep.check("gcode 跟随 0.24 预设", lh == "0.24", f"layer_height={lh}")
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
            "covered": ["#159 local head"],
            "partial": ["#159 login/pre-print filament change/upload print/"
                        "pause resume/logout unbind manual"],
        })
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
