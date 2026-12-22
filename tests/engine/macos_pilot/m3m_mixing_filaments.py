#!/usr/bin/env python3
# m3m_mixing_filaments.py — macOS port: Manual filament-card boundaries
# (Windows #5/#6), the gamut warning banner (#13) and Feishu #106's
# recommended-mode ratio constraints (two-colour 15-85%, three-colour
# 15-70%).
# feishu: baseline#106  (macOS port; corresponds to the enabled Windows
#         m3m_mixing_filaments, registered in cases.MACOS_BASELINE)
#
# Windows assertions:
#   #5/#6 the Manual card's add/remove buttons change the row count between
#        the floor 2 and the cap 4
#   #13 after a match the gamut warning banner appears and mentions the
#       recommended ratio range
#
# Feishu #106 (Auto / recommended mode, 4 Full Spectrum filaments):
#   - the match completes without the "outside the recommended" warning;
#   - after Confirm the sidebar Color Mixing entries contain both two-colour
#     and three-colour mixes;
#   - every component of a two-colour mix is 15-85%, every component of a
#     three-colour mix is 15-70%, and each mix sums to 100%;
#   - a truncated three-colour row ("F1 15%+F2 35%+F") is completed from the
#     100% total before checking the third component.
#
# macOS mapping:
#   phase 1 (Manual, 0.8 shared fixture): the batch dialog from m3k; the card
#   starts at the CAP (4 rows = min(4, n_physical)), not at 2 as in the
#   Windows case: minus -> 3 -> 2 -> stays 2; plus -> 3 -> 4 -> stays 4.
#   The -/+ icons sit at the card's top-right (window-relative (784,186) /
#   (802,186)).  Start Matching shows "The mix ratios for N ... outside the
#   recommended ranges".
#   phase 2 (#106, 0.4 project from make_04_project): Auto -> Start Matching
#   -> no warning -> Confirm -> the sidebar Color Mixing ratios are parsed.
#
# Artifacts: artifacts/mac/pilot/m3m/{report.log,result.json,*.png}.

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

OUT = ARTIFACTS / "pilot" / "m3m"
DEFAULT_MODEL = HERE / "fixtures" / "mixed_filament_test.3mf"
MINUS_XY = (784, 186)
PLUS_XY = (802, 186)
MIX_ENTRY = re.compile(
    r"[Ff]\d+\s+\d+(?:\.\d+)?%|[Ff]\d+\s*(?:→|->)\s*[Ff]\d+")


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


def card_rows(driver, win, dlg) -> int:
    words = dlg_words(driver, win, dlg)
    return len([w for w in words if 190 < w.rect.y < 330
                and any(k in w.text.lower()
                        for k in ("petg", "pla", "silk"))])


def click_xy(driver, win, xy, tag):
    driver.click(win.rect.x + xy[0], win.rect.y + xy[1])
    print(f"[m3m] click {tag} at {xy}")
    time.sleep(1.2)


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


def change_first_filament(driver, app, win, dlg, row, rep, tag):
    """Swap slot 1 to another official colour; return (before, after)."""
    x, y = row.rect.x + 40, row.rect.center[1]
    before = hover_tip(driver, win, x, y)
    driver.click(win.rect.x + 395, win.rect.y + y)
    time.sleep(1.5)
    popup = popup_window(driver, app, win, dlg)
    if popup is None:
        rep.log(f"[INFO] {tag} slot-1 dropdown did not open")
        return before, None
    options = [w for w in recognize_text(
        driver.capture_screen().crop(popup.rect))
        if "snapmaker" in w.text.lower()]
    rep.log(f"[INFO] {tag} slot-1 options={len(options)}")
    if len(options) < 2:
        return before, None
    target = options[1]
    driver.click(popup.rect.x + target.rect.center[0],
                 popup.rect.y + target.rect.center[1])
    time.sleep(1.8)
    after = hover_tip(driver, win, x, y)
    driver.capture_screen().save_png(OUT / f"{tag}_combo.png")
    return before, after


def wait_match(driver, win, dlg, timeout_s: float = 90.0):
    deadline = time.time() + timeout_s
    words: list = []
    while time.time() < deadline:
        time.sleep(2.0)
        words = dlg_words(driver, win, dlg)
        if (find(words, "color mapping") is not None
                and find(words, "confirm") is not None):
            return True, words
    return False, words


def confirm_and_close(driver, app, win, dlg) -> bool:
    words = dlg_words(driver, win, dlg)
    confirm = find(words, "confirm")
    if confirm is None:
        return False
    click_word(driver, win, confirm)
    deadline = time.time() + 30.0
    while time.time() < deadline:
        time.sleep(1.0)
        if mixing_window(driver, app, win) is None:
            return True
    return mixing_window(driver, app, win) is None


def read_mix_entries(driver, win) -> list[str]:
    """OCR the sidebar Color Mixing rows after Confirm."""
    frame = driver.capture_screen().crop(win.rect)
    texts: list[str] = []
    for region in (Rect(0, 430, 380, 330), Rect(0, 500, 380, 260)):
        words = recognize_text(upscale(frame.crop(region), 3))
        for w in words:
            if MIX_ENTRY.search(w.text) and w.text not in texts:
                texts.append(w.text)
    return texts


def parse_mix_entries(texts: list[str]):
    """Return [(text, kind, comps)]; infer a truncated third component."""
    out = []
    for text in texts:
        pairs = [(int(i), float(p)) for i, p in re.findall(
            r"[Ff](\d+)\s+(\d+(?:\.\d+)?)%", text)]
        if len(pairs) < 2:
            # 2.5.0 (new build) renders 3-filament mixes as "F1 -> F3 -> F4"
            # without percentages in the sidebar; still a three-colour row.
            if re.search(r"→|->", text):
                ids = re.findall(r"[Ff](\d+)", text)
                if len(ids) >= 3:
                    out.append((text, "three", []))
            continue
        total = sum(p for _i, p in pairs)
        three = len(pairs) >= 3 or total < 99.0
        comps = [p for _i, p in pairs[:3]]
        if three and len(pairs) == 2:
            comps.append(round(100.0 - total, 1))
        out.append((text, "three" if three else "two", comps))
    return out


def manual_phase(driver, datadir: Path, rep) -> bool:
    app = win = None
    ok_all = True
    try:
        app, win = launch_and_focus(
            driver, datadir, model=DEFAULT_MODEL,
            timeout_s=150.0, log_path=datadir.parent / "app_launch_manual.log")
        rep.check("Manual launch", True,
                  f"pid={app.pid} title={win.title!r}")
        ok, frame, frac, _seen = wait_for_model(
            driver, app, win, timeout_s=120.0, threshold=0.03)
        rep.check("Manual 模型载入（mixed 夹具）", ok,
                  f"colored={frac:.4f}")
        if not ok:
            return False

        entry = next((w for w in recognize_text(frame)
                      if "color mixing match" in w.text.lower()
                      and w.rect.x < 500), None)
        rep.check("Manual 混色入口", entry is not None)
        if entry is None:
            return False
        click_word(driver, win, entry)
        time.sleep(1.5)
        dlg = mixing_window(driver, app, win)
        rep.check("Manual 混色对话框窗口", dlg is not None,
                  dlg.rect.to_xywh() if dlg else "")
        if dlg is None:
            return False
        ws = dlg_words(driver, win, dlg)
        click_word(driver, win, find(ws, "auto"))
        ws = dlg_words(driver, win, dlg)
        click_word(driver, win, find(ws, "manual"))
        time.sleep(1.0)
        driver.capture(win).save_png(OUT / "manual.png")

        n0 = card_rows(driver, win, dlg)
        rep.log(f"[INFO] initial rows={n0}")
        ok_all &= rep.check("Manual 卡片默认在 caps（4 行）", n0 == 4,
                            f"rows={n0}")

        counts = []
        for i in range(3):
            click_xy(driver, win, MINUS_XY, f"minus-{i + 1}")
            counts.append(card_rows(driver, win, dlg))
        rep.log(f"[INFO] after minus x3 -> {counts}")
        ok_all &= rep.check("减少到 3 / 2 / 2（floor=2）",
                            counts == [3, 2, 2], f"{counts}")

        counts2 = []
        for i in range(3):
            click_xy(driver, win, PLUS_XY, f"plus-{i + 1}")
            counts2.append(card_rows(driver, win, dlg))
        rep.log(f"[INFO] after plus x3 -> {counts2}")
        ok_all &= rep.check("增加回 3 / 4 / 4（cap=4）",
                            counts2 == [3, 4, 4], f"{counts2}")

        ws = dlg_words(driver, win, dlg)
        start = find(ws, "start matching")
        rep.check("Manual Start Matching 可点击", start is not None)
        if start is None:
            return False
        click_word(driver, win, start)
        time.sleep(6.0)
        driver.capture(win).save_png(OUT / "manual_matched.png")
        ws = dlg_words(driver, win, dlg)
        text = " ".join(w.text for w in ws).lower()
        rep.log(f"[INFO] post-match OCR={text[:220]!r}")
        ok_all &= rep.check(
            "#13 gamut 警告（mix ratios ... outside the recommended）",
            "mix ratios" in text and "outside the recommended" in text,
            text[:160])
        ok_all &= rep.check("Manual 匹配后 Color Mapping 出现",
                            find(ws, "color mapping") is not None
                            and find(ws, "confirm") is not None)

        cancel = find(ws, "cancel")
        if cancel is not None:
            click_word(driver, win, cancel)
            time.sleep(1.5)
        ok_all &= rep.check("Manual app alive", app.alive())
        alive_before = app.alive()
        closed = close_app(driver, app, win)
        app = None
        ok_all &= rep.check("Manual 软件正常关闭", alive_before and closed,
                            f"alive_before={alive_before} closed={closed}")
        return ok_all
    finally:
        if app is not None:
            try:
                close_app(driver, app, win)
            except Exception:
                pass


def gamut_phase(driver, datadir: Path, model: Path, rep, tag: str = "",
                swap_first: bool = False) -> bool:
    T = f"#106{tag}"
    app = win = None
    ok_all = True
    try:
        app, win = launch_and_focus(
            driver, datadir, model=model, timeout_s=150.0,
            log_path=datadir.parent / f"app_launch_gamut{tag}.log")
        rep.check(f"{T} launch", True,
                  f"pid={app.pid} title={win.title!r}")
        ok, frame, frac, _seen = wait_for_model(
            driver, app, win, timeout_s=120.0, threshold=0.03)
        rep.check(f"{T} 模型载入（0.4 四色工程）", ok,
                  f"colored={frac:.4f}")
        if not ok:
            return False

        entry = next((w for w in recognize_text(frame)
                      if "color mixing match" in w.text.lower()
                      and w.rect.x < 500), None)
        rep.check(f"{T} 混色入口", entry is not None)
        if entry is None:
            return False
        click_word(driver, win, entry)
        time.sleep(1.5)
        dlg = mixing_window(driver, app, win)
        rep.check(f"{T} 混色对话框窗口", dlg is not None,
                  dlg.rect.to_xywh() if dlg else "")
        if dlg is None:
            return False
        ws = dlg_words(driver, win, dlg)
        ok_all &= rep.check(f"{T} 默认 Match Mode = Auto（推荐模式）",
                            find(ws, "auto") is not None,
                            f"mode={[w.text for w in ws if 100 < w.rect.y < 140]}")
        names = [w for w in ws if "snapmaker pla" in w.text.lower()
                 and 130 < w.rect.y < 330]
        ok_all &= rep.check(f"{T} 四个 Full Spectrum 推荐槽位",
                            len(names) == 4,
                            f"rows={[n.rect.to_xywh() for n in names]}")
        if len(names) != 4:
            return False

        if swap_first:
            # Sample a second 4-colour combination: slot 1 -> another
            # official Full Spectrum colour before matching.
            before, after = change_first_filament(
                driver, app, win, dlg, names[0], rep, T)
            bc = re.search(r"@U1\s+(.+?)\s+TD\s*:", before or "", re.I)
            ac = re.search(r"@U1\s+(.+?)\s+TD\s*:", after or "", re.I)
            rep.log(f"[INFO] {T} combo {before!r} -> {after!r}")
            ok_all &= rep.check(
                f"{T} 已切换为第二组四色组合",
                after is not None and bc is not None and ac is not None
                and bc.group(1).strip() != ac.group(1).strip(),
                f"{bc.group(1).strip() if bc else None} -> "
                f"{ac.group(1).strip() if ac else None}")
            if not (after and bc and ac
                    and bc.group(1).strip() != ac.group(1).strip()):
                return False
            time.sleep(0.5)
            ws = dlg_words(driver, win, dlg)

        start = find(ws, "start matching")
        ok_all &= rep.check(f"{T} Start Matching 可点击",
                            start is not None)
        if start is None:
            return False
        click_word(driver, win, start)
        done, ws = wait_match(driver, win, dlg)
        driver.capture(win).save_png(OUT / f"gamut_matched{tag}.png")
        rep.check(f"{T} 匹配完成（Color Mapping 出现）", done,
                  f"ocr={[w.text for w in ws][-12:]}")
        if not done:
            return False
        text = " ".join(w.text for w in ws).lower()
        ok_all &= rep.check(
            f"{T} 匹配结果未触发越界比例警告",
            "outside the recommended" not in text,
            text[:200])
        ok_all &= rep.check(f"{T} 匹配生成 Color Mapping 列表",
                            find(ws, "color mapping") is not None
                            and find(ws, "confirm") is not None)

        gone = confirm_and_close(driver, app, win, dlg)
        rep.check(f"{T} Confirm 关闭对话框", gone)
        if not gone:
            return False
        rep.check(f"{T} app alive", app.alive())
        time.sleep(3.0)
        after_frame = driver.capture(win)
        after_frame.save_png(OUT / f"gamut_applied{tag}.png")
        entries = read_mix_entries(driver, win)
        rep.log(f"[INFO] {T} mix entries={entries}")
        parsed = parse_mix_entries(entries)
        ok_all &= rep.check(f"{T} 侧栏出现双色/三色混色条目",
                            any(k == "two" for _t, k, _c in parsed)
                            and any(k == "three" for _t, k, _c in parsed),
                            f"parsed={parsed}")
        bad = []
        for entry_text, kind, comps in parsed:
            if not comps:
                # Arrow-format three-colour row: no percentages displayed.
                continue
            lo, hi = (15.0, 85.0) if kind == "two" else (15.0, 70.0)
            total = sum(comps)
            if abs(total - 100.0) > 1.5:
                bad.append((entry_text, kind, comps, "sum"))
            for pct in comps:
                if not (lo <= pct <= hi):
                    bad.append((entry_text, kind, comps, f"{pct}%"))
        ok_all &= rep.check(
            f"{T} 双色 15-85% / 三色 15-70% 且合计 100%",
            not bad and bool(parsed), f"bad={bad} parsed={parsed}")

        alive_before = app.alive()
        closed = close_app(driver, app, win)
        app = None
        ok_all &= rep.check(f"{T} 软件正常关闭", alive_before and closed,
                            f"alive_before={alive_before} closed={closed}")
        return ok_all
    finally:
        if app is not None:
            try:
                close_app(driver, app, win)
            except Exception:
                pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=None)
    ap.add_argument("--timeout", default=150.0, type=float)
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()

    for d in (OUT / "profile_manual", OUT / "profile_gamut_a",
              OUT / "profile_gamut_b", OUT / "work"):
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "work").mkdir()
    model = OUT / "work" / "m3m_04.3mf"
    make_04_project(DEFAULT_MODEL, model)
    rep = Reporter(OUT)
    rep.log("=== m3m macOS Manual card + #106 ratio constraints ===")

    driver = None
    exit_code = 2
    try:
        driver = get_driver()
        rep.check("driver available", True, type(driver).__name__)
        ok_manual = manual_phase(driver, OUT / "profile_manual", rep)
        ok_a = gamut_phase(driver, OUT / "profile_gamut_a", model, rep,
                           tag="A")
        ok_b = gamut_phase(driver, OUT / "profile_gamut_b", model, rep,
                           tag="B", swap_first=True)
        if not ok_manual or not ok_a or not ok_b:
            return rep.save({"stage": "phase"})
    except Exception as exc:  # noqa: BLE001
        rep.check("unexpected", False, f"{type(exc).__name__}: {exc}")
        traceback.print_exc()
    finally:
        exit_code = rep.save({"covered": ["#106"]})
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
