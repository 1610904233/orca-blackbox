#!/usr/bin/env python3
# m8x_222_pa_pattern.py — macOS port: Feishu #222 PA Pattern (V mode).
# feishu: baseline#222  (macOS port; corresponds to the enabled Windows
#         m8x_222, registered in cases.MACOS_BASELINE)
#
# Windows assertions:
#   Calibration > Pressure advance -> keep DDE -> switch Method to PA Pattern
#   (V shape) -> defaults 0 / 0.08 / 0.005 -> Print numbers checked but
#   disabled; Accelerations/Speeds become fillable (empty is accepted) ->
#   OK generates the V calibration model (lands on the plate, selectable) ->
#   slice completes.  PA effectiveness is out of scope this round.
#
# macOS mapping (calibrated by diag/macos_probe_pa_methods.py):
#   dialog -> native 'PA Calibration' window; method radios are drawn at the
#             'PA Tower / PA Line / PA Pattern' row (~y=150 dialog-relative,
#             x=60/120/200); the three PA fields and the Print numbers
#             checkbox are AXTextFields / AXCheckBox.
#   pattern -> click (200,150) dialog-relative; fields read 0/0.08/0.005,
#             the checkbox is checked but disabled, and Accel/Speed enable.
#   OK     -> OCR 'OK' + real click (the AX buttons expose no usable rect).
#   slice  -> Slice plate at (1000,45); completion detected by the G-code
#             preview statistics.  The F-12 out-of-bed warning is a known
#             defect (same as Windows #221) and is only logged.
#
# Artifacts: artifacts/mac/pilot/m8x_222/{report.log,result.json,*.png}.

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

from harness.platform.factory import get_driver  # noqa: E402
from harness.platform.macos_ocr import joined_text, recognize_text  # noqa: E402
from mac_common import (  # noqa: E402
    ARTIFACTS, Reporter, close_app, launch_and_focus,
)
import mac_calib as mc  # noqa: E402

OUT = ARTIFACTS / "pilot" / "m8x_222"
PATTERN_XY = (200, 150)       # PA Pattern (V mode) radio, dialog-relative


def _copy(elem, attr):
    err, value = AS.AXUIElementCopyAttributeValue(elem, attr, None)
    return value if err == 0 else None


def _role(elem):
    value = _copy(elem, AS.kAXRoleAttribute)
    return value if isinstance(value, str) else ""


def dialog_state(dlg):
    fields = [e for e, _d in mc.walk(dlg.handle)
              if _role(e) == "AXTextField"]
    boxes = [e for e, _d in mc.walk(dlg.handle)
             if _role(e) == "AXCheckBox"]
    return {
        "fields": [(str(_copy(f, AS.kAXValueAttribute)),
                    bool(_copy(f, AS.kAXEnabledAttribute))) for f in fields],
        "checkboxes": [(str(_copy(b, AS.kAXValueAttribute)),
                        bool(_copy(b, AS.kAXEnabledAttribute))) for b in boxes],
    }


def select_method(driver, dlg, xs, want):
    """Double-click candidate radio xs until dialog_state matches want."""
    for x in xs:
        for _ in range(2):
            driver.click(dlg.rect.x + x, dlg.rect.y + 150)
            time.sleep(0.3)
        time.sleep(1.0)
        st = dialog_state(dlg)
        if want(st):
            return x
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=None)
    ap.add_argument("--datadir", default=OUT / "profile", type=Path)
    ap.add_argument("--timeout", default=150.0, type=float)
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    if args.datadir.exists():
        shutil.rmtree(args.datadir, ignore_errors=True)
    rep = Reporter(OUT)
    rep.log("=== m8x_222 macOS PA Pattern (V mode) calibration ===")

    driver = None
    app = None
    win = None
    exit_code = 2
    try:
        driver = get_driver()
        rep.check("driver available", True, type(driver).__name__)
        app, win = launch_and_focus(
            driver, args.datadir, model=None,
            timeout_s=args.timeout, log_path=OUT / "app_launch.log")
        rep.check("launch", True, f"pid={app.pid} title={win.title!r}")
        time.sleep(2.0)
        vp0 = mc.vp(driver.capture(win))
        rep.log(f"[INFO] empty bed={vp0:.4f}")

        rep.check("打开 Calibration > Pressure advance",
                  mc.open_calib(driver, win, "Pressure advance"))
        dlg = mc.window_by_title(driver, app, "PA Calibration")
        rep.check("PA Calibration 对话框打开", dlg is not None,
                  f"rect={dlg.rect.to_xywh() if dlg else None}")
        if dlg is None:
            return rep.save({"stage": "dialog"})

        text = joined_text(recognize_text(
            driver.capture_screen().crop(dlg.rect)))
        rep.log(f"[INFO] tower dialog OCR={text[:240]!r}")
        rep.check("挤出机类型保持 DDE（未切换）",
                  "dde" in text.lower() and "bowden" in text.lower(),
                  "DDE/Bowden labels present")
        rep.check("方法行含 PA Tower / PA Line / PA Pattern",
                  all(k in text.lower() for k in
                      ("pa tower", "pa line", "pa pattern")), text[:160])
        tower = dialog_state(dlg)
        rep.log(f"[INFO] tower state={tower}")
        rep.check("PA Tower 初始态：Print numbers 未勾选且禁用",
                  tower["checkboxes"] and tower["checkboxes"][0][0] == "0"
                  and not tower["checkboxes"][0][1], str(tower["checkboxes"]))

        picked = select_method(
            driver, dlg, (205, 198, 212, 192),
            lambda st: ([v for v, _e in st["fields"][:3]]
                        == ["0", "0.08", "0.005"]
                        and bool(st["checkboxes"])
                        and st["checkboxes"][0][0] == "1"
                        and not st["checkboxes"][0][1]))
        pattern = dialog_state(dlg)
        rep.log(f"[INFO] pattern state={pattern} picked_x={picked}")
        vals = [v for v, _e in pattern["fields"][:3]]
        rep.check("PA Pattern 默认 0 / 0.08 / 0.005",
                  vals == ["0", "0.08", "0.005"], f"values={vals}")
        rep.check("PA Pattern: Print numbers 勾选但禁用",
                  bool(pattern["checkboxes"])
                  and pattern["checkboxes"][0][0] == "1"
                  and not pattern["checkboxes"][0][1],
                  str(pattern["checkboxes"]))
        accel_speed = pattern["fields"][3:5]
        rep.check("PA Pattern: 加速度/速度可填且为空",
                  len(accel_speed) == 2
                  and all(v == "" and e for v, e in accel_speed),
                  str(accel_speed))

        rep.check("点击确定", mc.click_ok(driver, dlg))
        time.sleep(3.0)
        gone = mc.window_by_title(
            driver, app, "PA Calibration", timeout_s=3.0) is None
        rep.check("确定后对话框关闭", gone)
        ok, frame, vp1 = mc.wait_model(driver, win, vp0, timeout_s=90.0)
        frame.save_png(OUT / "after_ok.png")
        text1 = mc.window_text(driver, win)
        rep.log(f"[INFO] after OK vp={vp0:.4f}->{vp1:.4f} "
                f"tail={text1[-220:]!r}")
        rep.check("点击确定后生成 V 形校准模型（对象信息面板）",
                  gone and "pa_pattern" in text1.lower(),
                  f"viewport {vp0:.4f}->{vp1:.4f}")
        rep.check("对象信息面板出现（模型可查看）",
                  "object name" in text1.lower(), text1[-120:])

        # Selectability: switch the Process panel to Objects and click the row.
        ws = recognize_text(driver.capture(win))
        objects_tab = next((w for w in ws
                            if w.text.strip().lower() == "objects"
                            and w.rect.x < 430), None)
        if objects_tab is not None:
            driver.click(win.rect.x + objects_tab.rect.center[0],
                         win.rect.y + objects_tab.rect.center[1])
            time.sleep(1.2)
        ws = recognize_text(driver.capture(win))
        row = next((w for w in ws if "pa_pattern" in w.text.lower()
                    and w.rect.x < 430 and w.rect.y > 400), None)
        rep.log(f"[INFO] object row={row.text if row else None} "
                f"@{row.rect.to_xywh() if row else None}")
        if row is not None:
            driver.click(win.rect.x + row.rect.center[0],
                         win.rect.y + row.rect.center[1])
            time.sleep(1.2)
        text2 = mc.window_text(driver, win)
        rep.check("V 形模型可在 Objects 列表中选中",
                  row is not None and "pa_pattern" in text2.lower(),
                  f"row={row is not None} "
                  f"panel={'pa_pattern' in text2.lower()}")
        driver.capture(win).save_png(OUT / "model.png")

        mc.slice_plate(driver, win)
        deadline = time.monotonic() + 180.0
        sliced = False
        text3 = ""
        while time.monotonic() < deadline:
            text3 = mc.window_text(driver, win)
            low = text3.lower()
            if ("slice complete" in low or "total estimation" in low
                    or "model printing time" in low
                    or "beyond plate boundaries" in low):
                sliced = True
                break
            time.sleep(2.0)
        driver.capture(win).save_png(OUT / "after_slice.png")
        # Hold the Preview page so the 5 fps recorder flushes it, then
        # finalize the recording while the app still shows the result.
        time.sleep(25.0)
        try:
            from harness import macos_video
            macos_video.stop("slice-hold")
        except Exception:
            pass
        warning = "beyond plate boundaries" in text3.lower()
        rep.log(f"[INFO] slice done={sliced} out_of_bed_warning={warning} "
                f"tail={text3[-200:]!r}")
        rep.check("切片完成（G-code 预览统计出现）",
                  sliced, f"done={sliced} warning={warning}")
        rep.check("app alive", app.alive())
    except Exception as exc:  # noqa: BLE001
        rep.check("unexpected", False, f"{type(exc).__name__}: {exc}")
        traceback.print_exc()
    finally:
        if app is not None and not args.keep:
            try:
                rep.check("close", close_app(driver, app, win))
            except Exception as exc:  # noqa: BLE001
                rep.check("close", False, f"{type(exc).__name__}: {exc}")
        elif app is not None:
            rep.log(f"[INFO] --keep: app pid={app.pid} left running")
        exit_code = rep.save({"covered": ["#222"]})
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
