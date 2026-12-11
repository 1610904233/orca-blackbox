#!/usr/bin/env python3
# probe_260_combo.py — diagnose the Wall generator combo popup geometry:
# the row sits at the viewport bottom (y~1022), the 2-row popup opens
# overlapping/clipped, and row clicks do not commit. Save popup images at
# the bottom position and after scrolling up 2 notches, then try a real
# click on the mid-position popup. diag-only.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe260combo]"


def band_row(session, matcher):
    from harness import process_panel as pp
    words = pp.ocr_band(session)
    rows = {}
    for w, x, y, ww, hh in words:
        rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
    for key in sorted(rows):
        toks = sorted(rows[key], key=lambda t: t[1])
        txt = " ".join(t[0] for t in toks)
        if matcher(txt.lower()):
            y_row = toks[0][2] + toks[0][4] // 2
            rect = (toks[0][1], toks[0][2],
                    toks[-1][1] + toks[-1][3],
                    toks[-1][2] + toks[-1][4])
            return rect, y_row, txt
    return None, None, ""


def open_popup_and_dump(session, combo_rect, tag):
    import cv2
    import numpy as np
    from harness import export_util, mix_dialog_util as mdu, winutil
    cx, cy = (combo_rect[0] + combo_rect[2]) // 2, \
             (combo_rect[1] + combo_rect[3]) // 2
    winutil.msg_click_screen(cx, cy, session.hwnd)
    popup = None
    for _ in range(20):
        popup = export_util.wait_popup(session.pid, timeout_s=0.5)
        if popup:
            break
    print(f"{LOG} [{tag}] combo={combo_rect} popup={popup}")
    if not popup:
        return None
    pr, ph = popup[2], popup[3]
    time.sleep(0.8)
    w, hgt, bgra = winutil.capture_window(ph)
    img = np.frombuffer(bgra, np.uint8).reshape(hgt, w, 4)[:, :, :3]
    out = f"C:\\coil\\orca-blackbox\\artifacts\\probe_260_popup_{tag}.png"
    cv2.imwrite(out, img)
    print(f"{LOG} [{tag}] image={out} size={w}x{hgt}")
    words = mdu.ocr_words_img(img, scale=3)
    for t, x, y, ww, hh in words:
        print(f"{LOG} [{tag}] word {t!r} x={x} y={y} w={ww} h={hh}")
    return popup, words


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_260_arachne_wall_combo as c260
    from harness import process_panel as pp, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} advanced={pp.ensure_advanced(session, want=True)}")
        print(f"{LOG} quality={pp.click_tab(session, 'Quality', 'height')}")
        time.sleep(2.0)
        matcher = (lambda t: "wall generator" in t
                   and ("classic" in t or "arachne" in t))
        rect, y, txt = c260.find_row(session, matcher,
                                     stop_matcher=c260._after_wall_gen)
        print(f"{LOG} row={txt!r} rect={rect} y={y} band={pp.view_band(session)}")
        if not y:
            return 1
        f = pp.frect(session)
        sx = f[0] + max(rect[0] + 180, rect[2] - 30)
        sy = f[1] + y
        h = winutil.window_from_screen_point(sx, sy)
        print(f"{LOG} hwnd=0x{h:x} class={winutil.window_class(h)!r} "
              f"text={winutil.window_title(h)!r} rect={winutil.window_rect(h)}")
        open_popup_and_dump(session, winutil.window_rect(h), "bottom")
        # dismiss popup
        pp.neutralize_focus(session)
        time.sleep(1.0)
        # scroll up 2 notches and re-locate in the band
        vp = pp.options_viewport(session)
        pp.wheel_viewport(session, vp, 2, delta=120)
        time.sleep(1.0)
        rect2, y2, txt2 = band_row(session, matcher)
        print(f"{LOG} after up2: row={txt2!r} rect={rect2} y={y2} "
              f"band={pp.view_band(session)}")
        if not y2:
            return 1
        sx2 = f[0] + max(rect2[0] + 180, rect2[2] - 30)
        sy2 = f[1] + y2
        h2 = winutil.window_from_screen_point(sx2, sy2)
        r2 = winutil.window_rect(h2)
        print(f"{LOG} hwnd2=0x{h2:x} rect={r2}")
        res = open_popup_and_dump(session, r2, "mid")
        if res:
            popup, words = res
            pr = popup[2]
            for t, x, y, ww, hh in words:
                if t.lower() == "arachne":
                    click_x = pr[0] + x + ww // 2
                    click_y = pr[1] + y + hh // 2
                    print(f"{LOG} real click Arachne @({click_x},{click_y})")
                    winutil.real_click_screen(click_x, click_y)
                    break
            time.sleep(3.0)
            rect3, y3, txt3 = c260.find_row(session, matcher,
                                            stop_matcher=c260._after_wall_gen)
            print(f"{LOG} after mid click: {txt3!r}")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
