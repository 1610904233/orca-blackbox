#!/usr/bin/env python3
# m3l_mixing_delta.py — macOS port: Feishu #91 recommended-filament area
# (sequence 1-4 / colour type / TD value, dropdown selection) plus the
# mapping-row Delta-E tooltip (#24/#22).
# feishu: baseline#91  (macOS port; corresponds to the enabled Windows
#         m3l_mixing_delta, registered in cases.MACOS_BASELINE)
#
# Windows assertions:
#   after a Manual match, hovering a Color Mapping swatch row raises a
#   tooltip "Color Difference: <grade> (AE=<value>)" (#24); the grade obeys
#   the source bands Good <= 4.0, Fair <= 8.0, Poor > 8.0 (#22).
#
# Feishu #91 assertions (recommended-filament area, Auto mode):
#   - Filament Setup shows four slots with sequence badges 1-4;
#   - hovering each slot shows its colour name and TD value
#     ("Snapmaker PLA Full Spectrum @U1 Semi-Translucent Cyan TD: 5.5");
#   - the slot's chevron opens a filament list (official Full Spectrum
#     colours); picking another row updates the slot's colour/TD.
#
# macOS mapping:
#   the same batch dialog as m3k (separate window 'Color Mixing Match').
#   Filament Setup is a 2x2 grid; the chevron sits ~47 px left of the label.
#   Sequence digits need upscaled OCR (Vision misses the single yellow "3");
#   a 2x fast pass reads "3 <name>" while the 6x accurate pass reads 1/2/4.
#   wx tooltips need a ~2.6 s dwell.  After #91 the same dialog switches to
#   Manual for the Delta-E row tooltip (window-relative 400,725).
#
# Artifacts: artifacts/mac/pilot/m3l/{report.log,result.json,*.png}.

from __future__ import annotations

import argparse
import re
import shutil
import sys
import time
import traceback
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parents[3]       # repo root
ENGINE = Path(__file__).resolve().parents[1]     # tests/engine
PILOTS = Path(__file__).resolve().parent         # tests/engine/macos_pilot
for path in (str(HERE), str(ENGINE), str(PILOTS)):
    if path not in sys.path:
        sys.path.insert(0, path)

from harness.platform.base import Frame, Rect  # noqa: E402
from harness.platform.factory import get_driver  # noqa: E402
from harness.platform.macos_ocr import recognize_text  # noqa: E402
from mac_common import (  # noqa: E402
    ARTIFACTS, Reporter, close_app, launch_and_focus, wait_for_model,
)
from m3k_mixing_match import make_04_project  # noqa: E402

OUT = ARTIFACTS / "pilot" / "m3l"
DEFAULT_MODEL = HERE / "fixtures" / "mixed_filament_test.3mf"
HOVER_XY = (400, 725)            # first mapping row, window-relative
SETUP_REGION = Rect(380, 195, 430, 100)   # four Filament Setup slots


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


def find(words, needle):
    for w in words:
        if needle in w.text.lower():
            return w
    return None


def click_word(driver, win, word):
    driver.click(win.rect.x + word.rect.center[0],
                 win.rect.y + word.rect.center[1])
    time.sleep(1.0)


def upscale(frame: Frame, scale: int) -> Frame:
    img = np.frombuffer(frame.data, dtype=np.uint8).reshape(
        frame.height, frame.width, 4)
    big = cv2.resize(img, None, fx=scale, fy=scale,
                     interpolation=cv2.INTER_CUBIC)
    return Frame(big.shape[1], big.shape[0], big.tobytes())


def hover_tip(driver, win, x, y, w=560, h=90) -> str:
    driver.move(win.rect.x + x, win.rect.y + y)
    time.sleep(2.6)
    words = recognize_text(
        driver.capture_screen(),
        Rect(win.rect.x + x - 60, win.rect.y + y - 30, w, h))
    return " ".join(w.text for w in words).strip()


def popup_window(driver, app, win, dlg):
    for w in driver.windows_for_pid(app.pid):
        if (w.on_screen and w.id not in (win.id, dlg.id)
                and w.layer > 0 and 800 < w.rect.area < 200000
                and w.rect.h > 100 and w.rect.w < 400):
            return w
    return None


def open_dropdown(driver, app, win, dlg, y):
    driver.click(win.rect.x + 395, win.rect.y + y)
    time.sleep(1.5)
    return popup_window(driver, app, win, dlg)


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
    model = OUT / "work" / "m3l_04.3mf"
    make_04_project(DEFAULT_MODEL, model)
    rep = Reporter(OUT)
    rep.log("=== m3l macOS #91 recommended filaments + Delta-E tooltip ===")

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
                  f"rect={win.rect.to_xywh()}")
        ok, frame, frac, _seen = wait_for_model(
            driver, app, win, timeout_s=120.0, threshold=0.03)
        rep.check("模型载入（0.4 mixed 夹具）", ok, f"colored={frac:.4f}")
        if not ok:
            return rep.save({"stage": "load"})

        entry = next((w for w in recognize_text(frame)
                      if "color mixing match" in w.text.lower()
                      and w.rect.x < 500), None)
        rep.check("混色入口（Color Mixing Match）", entry is not None)
        if entry is None:
            return rep.save({"stage": "entry"})
        click_word(driver, win, entry)
        time.sleep(1.5)
        dlg = mixing_window(driver, app, win)
        rep.check("混色对话框窗口", dlg is not None,
                  dlg.rect.to_xywh() if dlg else "")
        if dlg is None:
            return rep.save({"stage": "dialog"})
        ws = dlg_words(driver, win, dlg)
        rep.check("#91 默认 Match Mode = Auto（推荐耗材）",
                  find(ws, "auto") is not None,
                  f"mode={[w.text for w in ws if 100 < w.rect.y < 140]}")

        # ---------- #91: four slots, sequence 1-4, hover TD ----------
        names = [w for w in ws if "snapmaker pla" in w.text.lower()
                 and 130 < w.rect.y < 330]
        rep.check("#91 Filament Setup 展示 4 个推荐耗材槽位",
                  len(names) == 4,
                  f"rows={[n.rect.to_xywh() for n in names]}")
        if len(names) != 4:
            return rep.save({"stage": "rows"})
        driver.capture(win).save_png(OUT / "filament_setup.png")

        setup = driver.capture_screen().crop(win.rect).crop(SETUP_REGION)
        seq_text = " ".join([
            " ".join(w.text for w in recognize_text(
                upscale(setup, 2), level="fast")),
            " ".join(w.text for w in recognize_text(
                upscale(setup, 6), level="accurate")),
        ])
        digits = {d for d in "1234"
                  if re.search(rf"(?<!\d){d}(?!\d)", seq_text)}
        if digits != set("1234"):
            # The small yellow "3" badge is often missed by the combined
            # crop OCR; OCR each badge plus a slice of its label at 8x.
            for row in names:
                bx = row.rect.x - 45 - SETUP_REGION.x
                by = row.rect.y - 12 - SETUP_REGION.y
                if bx < 0 or by < 0:
                    continue
                badge = setup.crop(Rect(bx, by, 70, 36))
                if badge.width <= 0 or badge.height <= 0:
                    continue
                for scale in (4, 8, 10):
                    try:
                        bws = recognize_text(upscale(badge, scale),
                                             level="accurate")
                    except Exception:
                        continue
                    for w in bws:
                        for d in "1234":
                            if re.search(rf"(?<!\d){d}(?!\d)", w.text):
                                digits.add(d)
                    if digits == set("1234"):
                        break
                if digits == set("1234"):
                    break
        rep.check("#91 序号 1-4 可见", digits == set("1234"),
                  f"digits={sorted(digits)} ocr={seq_text!r}")

        tips = []
        for row in names:
            tip = hover_tip(driver, win, row.rect.x + 40,
                            row.rect.center[1])
            tips.append(tip)
            rep.log(f"[INFO] slot tooltip={tip!r}")
        parsed = []
        for tip in tips:
            m = re.search(r"TD\s*:\s*([0-9]+(?:\.[0-9]+)?)", tip, re.I)
            col = re.search(r"@U1\s+(.+?)\s+TD\s*:", tip, re.I)
            parsed.append((col.group(1).strip() if col else None,
                           float(m.group(1)) if m else None))
        rep.check("#91 四个槽位 hover 均展示颜色类型 + TD 值",
                  all(c and td is not None for c, td in parsed),
                  f"parsed={parsed}")
        driver.capture_screen().save_png(OUT / "tooltip_td.png")

        # ---------- #91: chevron dropdown selects another colour ----------
        before_tip = tips[0]
        before_color = parsed[0][0]
        y0 = names[0].rect.center[1]
        selected = None
        for attempt, idx in enumerate([1, -1, 2, 3]):
            popup = open_dropdown(driver, app, win, dlg, y0)
            if popup is None:
                rep.log(f"[INFO] dropdown attempt {attempt}: no popup")
                continue
            if attempt == 0:
                rep.check("#91 槽位下拉框打开", True,
                          popup.rect.to_xywh())
                driver.capture_screen().save_png(OUT / "dropdown.png")
                pw = recognize_text(
                    driver.capture_screen().crop(popup.rect))
                options = [w for w in pw if "snapmaker" in w.text.lower()]
                rep.check("#91 下拉框列出可选耗材颜色", len(options) >= 2,
                          f"options={len(options)} "
                          f"{[o.rect.to_xywh() for o in options]}")
            else:
                pw = recognize_text(
                    driver.capture_screen().crop(popup.rect))
                options = [w for w in pw if "snapmaker" in w.text.lower()]
            if not options:
                continue
            target = options[idx % len(options)]
            driver.click(popup.rect.x + target.rect.center[0],
                         popup.rect.y + target.rect.center[1])
            time.sleep(1.8)
            after_tip = hover_tip(driver, win, names[0].rect.x + 40, y0)
            m = re.search(r"@U1\s+(.+?)\s+TD\s*:", after_tip, re.I)
            after_color = m.group(1).strip() if m else None
            rep.log(f"[INFO] option {idx}: tip={after_tip!r}")
            if after_tip and after_tip != before_tip \
                    and after_color and after_color != before_color:
                selected = (idx, after_tip, after_color)
                break
        driver.capture_screen().save_png(OUT / "after_pick.png")
        rep.check("#91 下拉选择其他耗材颜色后槽位更新",
                  selected is not None,
                  (f"{before_color!r} -> {selected[2]!r}"
                   if selected else "no change"))

        # ---------- Delta-E tooltip after a Manual match ----------
        ws = dlg_words(driver, win, dlg)
        auto = find(ws, "auto")
        if auto is None:
            return rep.save({"stage": "auto"})
        click_word(driver, win, auto)
        ws = dlg_words(driver, win, dlg)
        manual = find(ws, "manual")
        rep.check("Manual 可选", manual is not None)
        if manual is None:
            return rep.save({"stage": "manual"})
        click_word(driver, win, manual)
        ws = dlg_words(driver, win, dlg)
        start = find(ws, "start matching")
        rep.check("Start Matching 可点击", start is not None)
        if start is None:
            return rep.save({"stage": "start"})
        click_word(driver, win, start)
        time.sleep(6.0)
        driver.capture(win).save_png(OUT / "matched.png")
        ws = dlg_words(driver, win, dlg)
        rep.check("匹配完成（Color Mapping 出现）",
                  find(ws, "color mapping") is not None
                  and find(ws, "confirm") is not None,
                  f"ocr={[w.text for w in ws][-10:]}")

        # Hover the first mapping row; wx tooltips need a real dwell.
        driver.move(win.rect.x + HOVER_XY[0], win.rect.y + HOVER_XY[1])
        time.sleep(2.5)
        words = recognize_text(
            driver.capture_screen(),
            Rect(win.rect.x + 380, win.rect.y + 710, 460, 80))
        text = " ".join(w.text for w in words).strip()
        rep.log(f"[INFO] tooltip OCR={text!r}")
        driver.capture_screen().save_png(OUT / "tooltip.png")
        m = re.search(r"color difference:\s*(good|fair|poor)\s*"
                      r"\(ae\s*=\s*([0-9.]+)\)", text, re.I)
        rep.check("#24 映射行悬停出现 Delta-E tooltip", m is not None, text)
        if m is None:
            return rep.save({"stage": "tooltip"})
        grade = m.group(1).lower()
        ae = float(m.group(2))
        expect = "good" if ae <= 4.0 else ("fair" if ae <= 8.0 else "poor")
        rep.check("#22 等级与 AE 带一致（Good<=4 / Fair<=8 / Poor>8）",
                  grade == expect, f"grade={grade} AE={ae} expected={expect}")
        rep.check("tooltip 含 Color Difference + AE=",
                  "color difference" in text.lower() and "ae=" in text.lower(),
                  text)

        # Cancel the dialog (tooltip assertions are complete).
        ws = dlg_words(driver, win, dlg)
        cancel = find(ws, "cancel")
        if cancel is not None:
            click_word(driver, win, cancel)
            time.sleep(1.5)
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
        exit_code = rep.save({"covered": ["#91"]})
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
