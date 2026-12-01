#!/usr/bin/env python3
# m4b_batch_manual.py — macOS port: Feishu #92/#103/#104/#105 batch dialog
# filament cards, Auto CMYW defaults, match mapping and combo-change rematch.
# feishu: baseline#92 baseline#103 baseline#104 baseline#105  (macOS port;
#         corresponds to the enabled Windows m4b_batch_manual, registered in
#         cases.MACOS_BASELINE)
#
# Feishu assertions:
#   #92  Manual/custom card shows four main-filament selectors and defaults
#        to the first four local physical filaments (5 physicals -> 4 rows).
#        Constraint checkboxes are NOT present on this macOS build (partial).
#   #103 Auto mode is default and slots 1-4 are Cyan/Magenta/Yellow/White;
#        Gray is not selected; 4 slots; reopening keeps the same CMYW set.
#   #104 Start Matching in Auto/CMYW generates the Color Mapping list.
#   #105 Change slot 1 Cyan -> Gray, Rematch: still 4 slots, mapping is
#        recomputed and differs from the default-CMYW mapping.
#
# macOS mapping:
#   the batch dialog from m3k.  Filament Setup is a 2x2 grid; slot order is
#   row-major (1 top-left, 2 top-right, 3 bottom-left, 4 bottom-right).
#   Slot colour names come from the hover tooltip (m3l technique).  The
#   Color Mapping area is window-relative (380,630,470,150); a rematch with a
#   changed combo alters its pixels (measured ~1.7%).
#
# Artifacts: artifacts/mac/pilot/m4b/{report.log,result.json,*.png}.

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

from harness.platform.base import Rect  # noqa: E402
from harness.platform.factory import get_driver  # noqa: E402
from harness.platform.macos_ocr import recognize_text  # noqa: E402
from mac_common import (  # noqa: E402
    ARTIFACTS, Reporter, close_app, launch_and_focus, wait_for_model,
)
from m3k_mixing_match import make_04_project  # noqa: E402

OUT = ARTIFACTS / "pilot" / "m4b"
DEFAULT_MODEL = HERE / "fixtures" / "mixed_filament_test.3mf"
MAPPING_REGION = Rect(380, 630, 470, 150)
COLORS = ("Cyan", "Magenta", "Yellow", "White", "Gray", "Black", "Blue",
          "Red", "Green")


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


def click_word(driver, win, word, pause=1.0):
    driver.click(win.rect.x + word.rect.center[0],
                 win.rect.y + word.rect.center[1])
    time.sleep(pause)


def card_rows(driver, win, dlg) -> int:
    words = dlg_words(driver, win, dlg)
    return len([w for w in words if 190 < w.rect.y < 330
                and any(k in w.text.lower()
                        for k in ("petg", "pla", "silk", "full s",
                                  "spectrum"))])


def sidebar_rows(driver, win) -> int:
    words = recognize_text(driver.capture(win))
    return len([w for w in words if w.rect.x < 330 and 400 < w.rect.y < 500
                and any(k in w.text.lower()
                        for k in ("petg", "pla", "silk", "snapspeed"))])


def hover_tip(driver, win, x, y, w=560, h=90) -> str:
    driver.move(win.rect.x + x, win.rect.y + y)
    time.sleep(2.6)
    words = recognize_text(
        driver.capture_screen(),
        Rect(win.rect.x + x - 60, win.rect.y + y - 30, w, h))
    return " ".join(w.text for w in words).strip()


def tip_color(tip: str):
    low = (tip or "").lower()
    for c in COLORS:
        if c.lower() in low:
            return c
    m = re.search(r"@U1\s+(.+?)\s+TD\s*:", tip or "", re.I)
    return m.group(1).strip() if m else None


def slot_rows(driver, win, dlg):
    ws = dlg_words(driver, win, dlg)
    names = [w for w in ws if "snapmaker pla" in w.text.lower()
             and 130 < w.rect.y < 330]
    return sorted(names, key=lambda w: (int(w.rect.y // 10), w.rect.x))


def slot_colors(driver, win, dlg, rep=None, tag="", rows=None):
    if rows is None:
        rows = slot_rows(driver, win, dlg)
    colors = []
    for row in rows:
        tip = hover_tip(driver, win, row.rect.x + 40, row.rect.center[1])
        colors.append(tip_color(tip))
        if rep is not None:
            rep.log(f"[INFO] {tag} slot {row.rect.to_xywh()} -> {tip!r}")
        # Dismiss the tooltip before hovering the next row; otherwise it
        # overlaps the neighbouring slot and OCR drops a row.
        driver.move(win.rect.x + 1000, win.rect.y + 400)
        time.sleep(0.5)
    return rows, colors


def popup_window(driver, app, win, dlg):
    for w in driver.windows_for_pid(app.pid):
        if (w.on_screen and w.id not in (win.id, dlg.id)
                and w.layer > 0 and 800 < w.rect.area < 200000
                and w.rect.h > 100 and w.rect.w < 400):
            return w
    return None


def change_first_to_gray(driver, app, win, dlg, row, rep):
    """Open slot-1 chevron -> pick the Gray option -> verify tooltip."""
    y = row.rect.center[1]
    driver.click(win.rect.x + 395, win.rect.y + y)
    time.sleep(1.5)
    popup = popup_window(driver, app, win, dlg)
    rep.log(f"[INFO] slot-1 dropdown={popup.rect.to_xywh() if popup else None}")
    if popup is None:
        return None
    options = [w for w in recognize_text(
        driver.capture_screen().crop(popup.rect))
        if "snapmaker" in w.text.lower()]
    if len(options) < 2:
        return None
    # The probe measured option index 1 = Semi-Translucent Gray.
    driver.click(popup.rect.x + options[1].rect.center[0],
                 popup.rect.y + options[1].rect.center[1])
    time.sleep(1.8)
    tip = hover_tip(driver, win, row.rect.x + 40, y)
    rep.log(f"[INFO] slot-1 after pick={tip!r}")
    return tip_color(tip)


def wait_mapping(driver, win, dlg, timeout_s=90.0):
    deadline = time.time() + timeout_s
    words = []
    while time.time() < deadline:
        time.sleep(1.0)
        words = dlg_words(driver, win, dlg)
        if (find(words, "color mapping") is not None
                and find(words, "confirm") is not None
                and find(words, "→") is not None):
            return True, words
    return False, words


def mapping_frame(driver, win):
    return driver.capture(win).crop(MAPPING_REGION)


def frame_diff(a, b, threshold: int = 40) -> float:
    n = changed = 0
    for i in range(0, min(len(a.data), len(b.data)), 4):
        n += 1
        if max(abs(a.data[i + c] - b.data[i + c]) for c in range(3)) > threshold:
            changed += 1
    return changed / max(1, n)


def switch_mode(driver, win, dlg, target: str) -> bool:
    ws = dlg_words(driver, win, dlg)
    current = find(ws, "manual") if target.lower() == "auto" else find(ws, "auto")
    if current is None:
        return False
    click_word(driver, win, current, 1.5)
    for _attempt in range(2):
        ws = dlg_words(driver, win, dlg)
        opt = next((w for w in ws
                    if target.lower() in w.text.lower()
                    and w.rect.y > 145), None)
        if opt is None:
            break
        click_word(driver, win, opt, 1.8)
        ws = dlg_words(driver, win, dlg)
        if any(target.lower() in w.text.lower()
               and 100 < w.rect.y < 145 and w.rect.x > 350 for w in ws):
            return True
    return False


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
    model = OUT / "work" / "m4b_04.3mf"
    make_04_project(DEFAULT_MODEL, model)
    rep = Reporter(OUT)
    rep.log("=== m4b macOS batch cards / CMYW / combo change ===")
    partial: list[str] = []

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
            driver, app, win, timeout_s=120.0, threshold=0.03)
        rep.check("四色工程载入", ok, f"colored={frac:.4f}")
        if not ok:
            return rep.save({"stage": "load"})
        rows0 = sidebar_rows(driver, win)
        rep.log(f"[INFO] sidebar physical filaments={rows0}")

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

        # ---------- #92: Manual/custom card defaults to first 4 ----------
        ok_manual = switch_mode(driver, win, dlg, "Manual")
        rep.check("#92 切到 Manual/自定义耗材卡", ok_manual)
        if not ok_manual:
            dbg = dlg_words(driver, win, dlg)
            rep.log(f"[INFO] mode OCR={[(w.text, w.rect.to_xywh()) for w in dbg if 90 < w.rect.y < 200]}")
        manual_rows = card_rows(driver, win, dlg)
        rep.check("#92 展示 4 组主耗材选择控件", manual_rows == 4,
                  f"rows={manual_rows}")
        ws = dlg_words(driver, win, dlg)
        rep.check("#92 首行为本地第 1 个耗材（Generic PETG）",
                  find(ws, "generic petg") is not None,
                  f"ocr={[w.text for w in ws][:12]}")
        rep.check("#92 默认加载前 4 个物理耗材（本地共 5 个）",
                  rows0 >= 5 and manual_rows == 4,
                  f"sidebar={rows0} card={manual_rows}")
        ax_checks = [c for c in driver.controls(dlg)
                     if c.role == "AXCheckBox"]
        rep.log(f"[INFO] constraint checkboxes={len(ax_checks)}")
        if not ax_checks:
            partial.append("#92 约束勾选框在本 macOS 构建中不存在")
        driver.capture(win).save_png(OUT / "manual_card.png")
        cancel = find(ws, "cancel")
        if cancel is not None:
            click_word(driver, win, cancel, 1.2)

        # ---------- #103: Auto defaults CMYW + reopen persistence ----------
        entry = next((w for w in recognize_text(driver.capture(win))
                      if "color mixing match" in w.text.lower()
                      and w.rect.x < 500), None)
        click_word(driver, win, entry, 1.5)
        dlg = mixing_window(driver, app, win)
        rep.check("#103 重开默认 Match Mode = Auto",
                  find(dlg_words(driver, win, dlg), "auto") is not None)
        rows, colors = slot_colors(driver, win, dlg, rep, "#103")
        rep.check("#103 四个推荐槽位", len(rows) == 4,
                  f"rows={len(rows)}")
        rep.check("#103 默认 CMYW（Cyan/Magenta/Yellow/White）",
                  colors == ["Cyan", "Magenta", "Yellow", "White"],
                  f"colors={colors}")
        rep.check("#103 Gray 未选中", "Gray" not in colors,
                  f"colors={colors}")
        driver.capture(win).save_png(OUT / "auto_cmyw.png")

        ws = dlg_words(driver, win, dlg)
        cancel = find(ws, "cancel")
        if cancel is not None:
            click_word(driver, win, cancel, 1.2)
        entry = next((w for w in recognize_text(driver.capture(win))
                      if "color mixing match" in w.text.lower()
                      and w.rect.x < 500), None)
        click_word(driver, win, entry, 1.5)
        dlg = mixing_window(driver, app, win)
        rows2, colors2 = slot_colors(driver, win, dlg, rep, "#103 reopen")
        rep.check("#103 重开弹窗仍默认 CMYW", colors2 == colors,
                  f"{colors} -> {colors2}")
        rep.check("#103 重开后仍为 4 槽位", len(rows2) == 4,
                  f"rows={len(rows2)}")

        # ---------- #104: Auto CMYW match -> Color Mapping ----------
        ws = dlg_words(driver, win, dlg)
        start = find(ws, "start matching")
        rep.check("#104 Start Matching 可用（Auto）", start is not None)
        if start is None:
            return rep.save({"stage": "start"})
        click_word(driver, win, start, 0.2)
        done, ws = wait_mapping(driver, win, dlg)
        driver.capture(win).save_png(OUT / "auto_matched.png")
        rep.check("#104 匹配生成 Color Mapping 列表", done,
                  f"ocr={[w.text for w in ws][-12:]}")
        if not done:
            return rep.save({"stage": "match"})
        mapping_before = mapping_frame(driver, win)
        mapping_before.save_png(OUT / "mapping_before.png")

        # ---------- #105: slot 1 -> Gray, Rematch, mapping changes ----------
        gray = change_first_to_gray(driver, app, win, dlg, rows2[0], rep)
        rep.check("#105 槽位 1 已换为 Gray", gray == "Gray",
                  f"color={gray}")
        rows3, colors3 = slot_colors(driver, win, dlg, rep, "#105",
                                     rows=rows2)
        rep.check("#105 更换组合后仍为 4 槽位", len(rows3) == 4,
                  f"rows={len(rows3)}")
        rep.check("#105 新组合为 Gray/Magenta/Yellow/White",
                  colors3 == ["Gray", "Magenta", "Yellow", "White"],
                  f"colors={colors3}")
        ws = dlg_words(driver, win, dlg)
        rem = find(ws, "rematch")
        rep.check("#105 Rematch 可点击", rem is not None)
        if rem is None:
            return rep.save({"stage": "rematch"})
        click_word(driver, win, rem, 0.2)
        done2, ws2 = wait_mapping(driver, win, dlg)
        mapping_after = mapping_frame(driver, win)
        mapping_after.save_png(OUT / "mapping_after.png")
        changed = frame_diff(mapping_before, mapping_after)
        rep.check("#105 重匹配完成（Color Mapping 仍在）", done2,
                  f"ocr={[w.text for w in ws2][-12:]}")
        rep.check("#105 新组合映射与默认 CMYW 不同",
                  done2 and changed > 0.005, f"changed={changed:.4f}")
        driver.capture(win).save_png(OUT / "gray_rematched.png")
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
            "covered": ["#92", "#103", "#104", "#105"],
            "partial": partial,
        })
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
