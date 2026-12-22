#!/usr/bin/env python3
# m8x_198_plate_name.py — macOS port: Feishu #198 edit plate name.
# feishu: none  (macOS port; corresponds to the enabled Windows m8x_198,
#         registered in cases.MACOS_BASELINE)
#
# Windows assertions (2.4.2 baseline):
#   A) all-spaces name is accepted (dialog closes; no length/whitespace rule)
#   B) "B@#1" is accepted and the saved plater_name matches exactly
#   C) a 100-char name is accepted and saved with length 100
#
# macOS mapping:
#   entry     -> Plates tree: right-click the Plate 1 row -> "Edit Plate Name"
#                (2.5.0 dropped the plate rail / "Plate Settings" dialog)
#   dialog    -> "Edit Plate Name": one native text field; OK/Cancel are
#                drawn, so OK is located by OCR (Cancel/relative fallback)
#   readback  -> Metadata/model_settings.config plater_name values.
#
# Artifacts: artifacts/mac/pilot/m8x_198/{report.log,result.json,work/*.3mf}.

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
import AppKit  # noqa: E402

from harness.platform.factory import get_driver  # noqa: E402
from harness.platform.macos_ocr import recognize_text  # noqa: E402
from mac_common import (  # noqa: E402
    ARTIFACTS, Reporter, close_app, launch_and_focus,
)
import mac_3mf  # noqa: E402
import m8x_202_save_as as c202  # noqa: E402

OUT = ARTIFACTS / "pilot" / "m8x_198"
DEFAULT_MODEL = HERE / "fixtures" / "snapmates_nonmixed.3mf"


def _copy(elem, attr):
    err, value = AS.AXUIElementCopyAttributeValue(elem, attr, None)
    return value if err == 0 else None


def _role(elem):
    value = _copy(elem, AS.kAXRoleAttribute)
    return value if isinstance(value, str) else ""


_ROW_Y = None


def _plate_row(driver, win):
    """Locate the Plate 1 name control in the Plates tree (window-relative).

    OCR only supplies the row height; the click point is the centre of the
    nearest AX name control (the row's left text starts outside the editable
    area).  Closest-wins also keeps the search box (about 30 px above) from
    stealing the click when the name is blank.
    """
    global _ROW_Y
    words = recognize_text(driver.capture(win), timeout_s=20)
    row = next((w for w in words
                if "plate 1" in w.text.lower()
                and w.rect.x < 430 and w.rect.y > 500), None)
    if row is not None:
        _ROW_Y = row.rect.center[1]
    target = None if _ROW_Y is None else win.rect.y + _ROW_Y
    best = None
    for c in driver.controls(win, max_depth=14):
        if (c.role not in ("AXTextField", "AXStaticText")
                or c.rect is None or c.rect.w < 100 or c.rect.x > 700):
            continue
        # The search box sits above the tree (window-rel y≈592); the plate
        # name row starts at y≈614.  Never consider the search field.
        if c.rect.center[1] - win.rect.y < 603:
            continue
        value = c.value
        # wx custom-rendered controls share the row rect with the real name
        # field; never let them win a distance tie.
        textish = isinstance(value, str) and not value.startswith("<wx")
        if target is not None:
            distance = abs(c.rect.center[1] - target)
            if distance > 60:
                continue
            score = (0 if textish else 1, distance)
        else:
            score = ((0, 0) if textish and isinstance(value, str)
                     and value.strip() else (1, 0 if textish else 1))
        if best is None or score < best[0]:
            best = (score, c)
    if best is not None:
        c = best[1]
        _ROW_Y = c.rect.center[1] - win.rect.y
        return (c.rect.center[0] - win.rect.x,
                c.rect.center[1] - win.rect.y)
    if row is not None:
        return (row.rect.x + 40, row.rect.center[1])
    if _ROW_Y is not None:
        return (80, _ROW_Y)
    return None


def _paste(driver, text: str) -> None:
    pb = AppKit.NSPasteboard.generalPasteboard()
    old = pb.stringForType_(AppKit.NSPasteboardTypeString)
    pb.clearContents()
    pb.setString_forType_(text, AppKit.NSPasteboardTypeString)
    driver.send_key("v", modifiers=("cmd",))
    time.sleep(0.8)
    if old:
        pb.clearContents()
        pb.setString_forType_(old, AppKit.NSPasteboardTypeString)


def _dialog_by_title(driver, app, needle, timeout_s=6.0):
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        for w in driver.windows_for_pid(app.pid):
            if w.on_screen and needle in (w.title or "").lower():
                return w
        time.sleep(0.3)
    return None


def _dialog_word(driver, dlg, label, timeout_s=10):
    try:
        words = recognize_text(driver.capture_screen().crop(dlg.rect),
                               timeout_s=timeout_s)
    except Exception:
        return None
    return next((w for w in words
                 if w.text.strip().lower() == label.lower()), None)


def rename(driver, win, app, value):
    """Edit the plate name through the row's "Edit Plate Name" dialog.

    2.5.0 dropped the separate Plate Settings dialog.  The plate row's
    context menu exposes "Edit Plate Name", which opens a native dialog with
    a "Plate name" field and OK/Cancel buttons.
    """
    pos = _plate_row(driver, win)
    if pos is None:
        return None, False
    driver.set_foreground(win)
    time.sleep(0.3)
    x = win.rect.x + pos[0]
    y = win.rect.y + pos[1]
    app_el = AS.AXUIElementCreateApplication(app.pid)
    driver.click(x, y, button="right")
    time.sleep(1.0)
    words = recognize_text(driver.capture_screen(), timeout_s=20)
    item = next((w for w in words
                 if "edit plate name" in w.text.lower()), None)
    if item is None:
        return None, False
    driver.click(item.rect.center[0], item.rect.center[1])
    dlg = _dialog_by_title(driver, app, "edit plate name")
    if dlg is None:
        return None, False
    focused = _copy(app_el, AS.kAXFocusedUIElementAttribute)
    if focused is None or _role(focused) != "AXTextField":
        # Click the name field inside the dialog (label + value row).
        field = _dialog_word(driver, dlg, "plate name")
        if field is None:
            return None, False
        driver.click(dlg.rect.x + field.rect.x + 150,
                     dlg.rect.y + field.rect.center[1])
        time.sleep(0.5)
        focused = _copy(app_el, AS.kAXFocusedUIElementAttribute)
    if focused is None or _role(focused) != "AXTextField":
        return None, False
    driver.send_key("a", modifiers=("cmd",))
    time.sleep(0.2)
    driver.send_key("delete")
    time.sleep(0.3)
    _paste(driver, value)
    readback = _copy(focused, AS.kAXValueAttribute)
    readback = str(readback) if readback is not None else None
    # The dialog can resize while a long name is typed; refresh its rect
    # before locating the OK button.
    dlg = _dialog_by_title(driver, app, "edit plate name", timeout_s=2.0) or dlg
    ok = _dialog_word(driver, dlg, "ok")
    if ok is not None:
        driver.click(dlg.rect.x + ok.rect.center[0],
                     dlg.rect.y + ok.rect.center[1])
    else:
        # OCR sometimes misses the small green OK; it sits ~110px left of
        # Cancel (or at the dialog's 40%/84% point).
        cancel = _dialog_word(driver, dlg, "cancel")
        if cancel is not None:
            driver.click(dlg.rect.x + cancel.rect.center[0] - 110,
                         dlg.rect.y + cancel.rect.center[1])
        else:
            driver.click(dlg.rect.x + int(dlg.rect.w * 0.40),
                         dlg.rect.y + int(dlg.rect.h * 0.84))
    time.sleep(1.2)
    closed = _dialog_by_title(driver, app, "edit plate name",
                              timeout_s=1.0) is None
    return readback, closed


def save_project(driver, win, rep, path: Path) -> bool:
    if not c202.open_save_as(driver, win, rep):
        return False
    return driver.save_file_dialog(win, path, default_dir=path.parent)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=None)
    ap.add_argument("--datadir", default=OUT / "profile", type=Path)
    ap.add_argument("--model", default=DEFAULT_MODEL, type=Path)
    ap.add_argument("--timeout", default=150.0, type=float)
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()

    work = OUT / "work"
    for path in (args.datadir, work):
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)
    work.mkdir(parents=True)
    model = work / "m8x_198_model.3mf"
    shutil.copy2(args.model, model)

    rep = Reporter(OUT)
    rep.log("=== m8x_198 macOS edit plate name ===")
    rep.log(f"datadir={args.datadir} model={model}")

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
        rep.check("launch", True,
                  f"pid={app.pid} title={win.title!r} "
                  f"blockers={app.extra.get('blockers')}")
        time.sleep(3.0)

        row = _plate_row(driver, win)
        rep.log(f"[INFO] plate row={row}")
        rep.check("盘设置入口（Plate 1 行双击可编辑）",
                  row is not None, f"row={row}")

        # ---- A) all spaces accepted, dialog closes --------------------
        readback_a, closed_a = rename(driver, win, app, "   ")
        rep.check("全空格被接受（对话框关闭）", closed_a,
                  f"readback={readback_a!r} closed={closed_a}")
        pa = work / "m8x_198_a.3mf"
        rep.check("A 项目保存", save_project(driver, win, rep, pa)
                  and pa.exists())

        # ---- B) special characters preserved -------------------------
        readback_b, closed_b = rename(driver, win, app, "B@#1")
        pb = work / "m8x_198_b.3mf"
        rep.check("B 特殊字符输入", closed_b and readback_b == "B@#1",
                  f"readback={readback_b!r} closed={closed_b}")
        rep.check("B 项目保存", save_project(driver, win, rep, pb)
                  and pb.exists())
        names_b = mac_3mf.plate_names(pb) if pb.exists() else []
        rep.check("特殊字符盘名生效（3mf 回读一致）", "B@#1" in names_b,
                  f"names={names_b}")

        # ---- C) 100 characters accepted ------------------------------
        long_name = "X" * 100
        readback_c, closed_c = rename(driver, win, app, long_name)
        pc = work / "m8x_198_c.3mf"
        rep.check("C 100 字符输入",
                  closed_c and (readback_c or "").startswith("XXX"),
                  f"len={len(readback_c or '')} closed={closed_c}")
        rep.check("C 项目保存", save_project(driver, win, rep, pc)
                  and pc.exists())
        names_c = mac_3mf.plate_names(pc) if pc.exists() else []
        got = next((n for n in names_c if n.startswith("XXX")), "")
        rep.check("100 字符被接受（当前无限制，基线已更新）",
                  len(got) == 100, f"len={len(got)}")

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
        exit_code = rep.save({"covered": ["#198"]})
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
