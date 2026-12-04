#!/usr/bin/env python3
# m3r_mixing_progress.py — macOS port: Feishu #96 matching-in-progress state.
# feishu: baseline#96  (macOS port; corresponds to the enabled Windows
#         m3r_mixing_progress, registered in cases.MACOS_BASELINE)
#
# Windows assertions:
#   while the match runs, a progress bar and a Stop button appear; afterwards
#   the mapping renders and Stop is gone.
#
# Feishu #96 expected:
#   1. both previews show a loading animation while matching;
#   2. all action buttons are disabled;
#   3. a progress bar updates live and Stop Matching is available;
#   4. matching covers all plates at once; switching plates does not rematch.
#
# macOS mapping (3-plate fixture, Auto mode):
#   the macOS dialog has no progress bar / Stop control; the match is
#   synchronous (~0.44 s on the 3-plate project) and the Matched preview shows
#   a loading placeholder.  The test captures a frame ~0.12 s after Start and
#   asserts, in that frame: Matched preview grey (sat<0.05), Confirm and
#   Rematch grey/disabled (teal<0.10), and no Color Mapping yet.  Completion:
#   Matched preview coloured, Confirm and Rematch teal/enabled, Color Mapping
#   rows present.  Plate 01->02->03 via the right arrow keeps the mapping and
#   enabled Confirm, i.e. switching does not restart the match.
#   Items 1 (Original preview), 3 (progress bar/Stop) are NOT present on this
#   build — recorded as partial coverage instead of a fabricated assertion.
#
# Artifacts: artifacts/mac/pilot/m3r/{report.log,result.json,*.png}.

from __future__ import annotations

import argparse
import json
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

from harness.platform.base import Rect  # noqa: E402
from harness.platform.factory import get_driver  # noqa: E402
from harness.platform.macos_ocr import recognize_text  # noqa: E402
from mac_common import (  # noqa: E402
    ARTIFACTS, Reporter, close_app, launch_and_focus, teal_fraction,
    wait_for_model,
)

OUT = ARTIFACTS / "pilot" / "m3r"
DEFAULT_MODEL = HERE / "fixtures" / "snapmates_nonmixed.3mf"
PREVIEW = Rect(585, 345, 195, 160)      # Matched preview, window-relative
CONFIRM = Rect(600, 750, 230, 32)       # bottom Confirm button
REMATCH = Rect(740, 108, 90, 32)        # top Rematch button
PLATE_RIGHT = (550, 578)                # right arrow of the plate selector
FULL = "Snapmaker PLA Full Spectrum @U1 0.4 nozzle"


def make_multi_04(src: Path, dst: Path) -> None:
    """Switch the 3-plate fixture to U1 0.4 + 4-colour Full Spectrum."""
    with zipfile.ZipFile(src) as zin, \
            zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for entry in zin.infolist():
            data = zin.read(entry.filename)
            if entry.filename == "Metadata/project_settings.config":
                cfg = json.loads(data.decode("utf-8"))
                cfg["printer_settings_id"] = "Snapmaker U1 (0.4 nozzle)"
                cfg["printer_variant"] = "0.4"
                cfg["nozzle_diameter"] = ["0.4"] * 4
                cfg["print_compatible_printers"] = [
                    "Snapmaker U1 (0.4 nozzle)"]
                cfg["print_settings_id"] = (
                    "0.24mm Standard @Snapmaker U1 (0.4 nozzle)")
                cfg["default_print_profile"] = cfg["print_settings_id"]
                n = len(cfg["filament_settings_id"])
                cfg["filament_settings_id"] = [FULL] * n
                cfg["filament_ids"] = ["1195313935011"] * n
                cfg["filament_vendor"] = ["Snapmaker"] * n
                cfg["filament_type"] = ["PLA"] * n
                data = json.dumps(cfg, indent=4).encode("utf-8")
            zout.writestr(entry, data)


def mixing_window(driver, app, win):
    for w in driver.windows_for_pid(app.pid):
        if (w.on_screen and w.id != win.id and w.layer != 0
                and "color mixing match" in (w.title or "").lower()):
            return w
    return None


def dlg_words(driver, win, dlg):
    return recognize_text(
        driver.capture_screen().crop(win.rect),
        Rect(dlg.rect.x - win.rect.x, dlg.rect.y - win.rect.y,
             dlg.rect.w, dlg.rect.h))


def text_of(words) -> str:
    return " ".join(w.text for w in words).lower()


def find(words, needle):
    for w in words:
        if needle in w.text.lower():
            return w
    return None


def click_word(driver, win, word, pause=0.8):
    driver.click(win.rect.x + word.rect.center[0],
                 win.rect.y + word.rect.center[1])
    time.sleep(pause)


def preview_sat(frame) -> float:
    n = hit = 0
    for y in range(int(PREVIEW.y), int(PREVIEW.bottom), 2):
        for x in range(int(PREVIEW.x), int(PREVIEW.right), 2):
            if y >= frame.height or x >= frame.width:
                continue
            i = (y * frame.width + x) * 4
            b, g, r = frame.data[i], frame.data[i + 1], frame.data[i + 2]
            mx, mn = max(r, g, b), min(r, g, b)
            n += 1
            if mx > 60 and mx - mn > 25:
                hit += 1
    return hit / max(1, n)


def plate_value(words):
    m = re.search(r"\b0([1-9])\b", text_of(words))
    return f"0{m.group(1)}" if m else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=None)
    ap.add_argument("--datadir", default=OUT / "profile", type=Path)
    ap.add_argument("--timeout", default=150.0, type=float)
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()

    for d in (args.datadir, OUT / "work"):
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "work").mkdir()
    model = OUT / "work" / "m3r_multi_04.3mf"
    make_multi_04(DEFAULT_MODEL, model)
    rep = Reporter(OUT)
    rep.log("=== m3r macOS matching-in-progress (#96) ===")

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
                  f"pid={app.pid} title={win.title!r}")
        ok, frame, frac, _seen = wait_for_model(
            driver, app, win, timeout_s=120.0, threshold=0.02)
        rep.check("多盘工程载入", ok, f"colored={frac:.4f}")
        if not ok:
            return rep.save({"stage": "load"})

        entry = next((w for w in recognize_text(frame)
                      if "color mixing match" in w.text.lower()
                      and w.rect.x < 500), None)
        rep.check("混色入口", entry is not None)
        if entry is None:
            return rep.save({"stage": "entry"})
        click_word(driver, win, entry, 1.5)
        dlg = mixing_window(driver, app, win)
        rep.check("混色对话框窗口", dlg is not None,
                  dlg.rect.to_xywh() if dlg else "")
        if dlg is None:
            return rep.save({"stage": "dialog"})
        ws = dlg_words(driver, win, dlg)
        rep.check("默认 Auto（推荐模式）", find(ws, "auto") is not None)
        rep.check("多盘 Plate 选择器（01）", plate_value(ws) == "01",
                  f"plate={plate_value(ws)}")

        start = find(ws, "start matching")
        rep.check("Start Matching 可点击", start is not None)
        if start is None:
            return rep.save({"stage": "start"})
        # 2.5.0 finishes the match in ~0.5-1 s, so do not pause after the
        # click: the immediate frame still shows the uncoloured Matched
        # placeholder and the greyed Confirm/Rematch (probed 2026-12-04).
        driver.click(win.rect.x + start.rect.center[0],
                     win.rect.y + start.rect.center[1])
        mid = driver.capture(win)
        mid.save_png(OUT / "in_progress.png")
        mid_ws = recognize_text(mid.crop(Rect(
            dlg.rect.x - win.rect.x, dlg.rect.y - win.rect.y,
            dlg.rect.w, dlg.rect.h)))
        mid_text = text_of(mid_ws)
        mid_sat = preview_sat(mid)
        mid_confirm = teal_fraction(mid, CONFIRM)
        mid_rematch = teal_fraction(mid, REMATCH)
        rep.log(f"[INFO] in-progress sat={mid_sat:.3f} "
                f"confirm_teal={mid_confirm:.3f} "
                f"rematch_teal={mid_rematch:.3f} text={mid_text[:120]!r}")
        rep.check("#96 匹配中 Matched 预览加载态（未着色）",
                  mid_sat < 0.05, f"sat={mid_sat:.3f}")
        rep.check("#96 匹配中 Color Mapping 尚未生成",
                  find(mid_ws, "color mapping") is None
                  or "→" not in mid_text, mid_text[:120])
        rep.check("#96 匹配中 Confirm/Rematch 置灰不可用",
                  mid_confirm < 0.10 and mid_rematch < 0.10,
                  f"confirm={mid_confirm:.3f} rematch={mid_rematch:.3f}")
        rep.log("[INFO] macOS 无 Stop/进度条控件；进行态由 Matched 预览加载"
                "占位与按钮置灰呈现（部分覆盖）")

        done = False
        text = ""
        deadline = time.monotonic() + 90.0
        while time.monotonic() < deadline:
            ws = dlg_words(driver, win, dlg)
            text = text_of(ws)
            if ("color mapping" in text and "confirm" in text
                    and find(ws, "rematch") is not None):
                done = True
                break
            time.sleep(0.5)
        after = driver.capture(win)
        after_sat = preview_sat(after)
        after_confirm = teal_fraction(after, CONFIRM)
        after_rematch = teal_fraction(after, REMATCH)
        # The Color Mapping rows can paint a beat before the Matched preview
        # colour and the button states settle; poll briefly for the active
        # state instead of sampling the first frame.
        settle = time.monotonic() + 10.0
        while (time.monotonic() < settle
               and not (after_sat > 0.08 and after_confirm > 0.5
                        and after_rematch > 0.5)):
            time.sleep(0.5)
            after = driver.capture(win)
            after_sat = preview_sat(after)
            after_confirm = teal_fraction(after, CONFIRM)
            after_rematch = teal_fraction(after, REMATCH)
        after.save_png(OUT / "matched.png")
        rep.log(f"[INFO] matched sat={after_sat:.3f} "
                f"confirm_teal={after_confirm:.3f} "
                f"rematch_teal={after_rematch:.3f}")
        rep.check("#96 匹配完成（Color Mapping 渲染）", done, text[:160])
        rep.check("#96 完成后 Matched 预览着色", after_sat > 0.08,
                  f"sat={after_sat:.3f}")
        rep.check("#96 完成后 Confirm/Rematch 恢复可用",
                  after_confirm > 0.5 and after_rematch > 0.5,
                  f"confirm={after_confirm:.3f} rematch={after_rematch:.3f}")

        # Plate switching must not restart the match.
        for expected in ("02", "03"):
            driver.click(win.rect.x + PLATE_RIGHT[0],
                         win.rect.y + PLATE_RIGHT[1])
            time.sleep(1.5)
            ws2 = dlg_words(driver, win, dlg)
            val = plate_value(ws2)
            frame2 = driver.capture(win)
            frame2.save_png(OUT / f"plate_{expected}.png")
            conf2 = teal_fraction(frame2, CONFIRM)
            rep.check(f"#96 切换到 Plate {expected}", val == expected,
                      f"plate={val}")
            rep.check(f"#96 Plate {expected} 不触发重新匹配",
                      find(ws2, "color mapping") is not None
                      and conf2 > 0.5,
                      f"mapping={find(ws2, 'color mapping') is not None} "
                      f"confirm={conf2:.3f}")

        cancel = find(dlg_words(driver, win, dlg), "cancel")
        if cancel is not None:
            click_word(driver, win, cancel, 1.2)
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
        if app is not None and not args.keep:
            try:
                rep.check("close", close_app(driver, app, win))
            except Exception as exc:  # noqa: BLE001
                rep.check("close", False, f"{type(exc).__name__}: {exc}")
        exit_code = rep.save({
            "covered": ["#96"],
            "partial": ["#96 progress bar/Stop and both-preview loading are "
                        "not present on this macOS build"],
        })
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
