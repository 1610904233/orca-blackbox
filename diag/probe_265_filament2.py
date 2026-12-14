#!/usr/bin/env python3
# probe_265_filament2.py — locate the Filament settings entry precisely:
# OCR the Filaments header, dump controls near it, right-click a slot row
# for its popup, and try opening the settings panel/dialog. diag-only.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe265b]"


def vis_windows(pid):
    from harness import winutil
    out = []
    for h, p in winutil.enum_windows():
        if p != pid or not winutil.user32.IsWindowVisible(h):
            continue
        r = winutil.window_rect(h)
        if (r[2] - r[0]) > 150 and (r[3] - r[1]) > 100:
            out.append((h, winutil.window_class(h),
                        winutil.window_title(h), r))
    return out


def main() -> int:
    import argparse

    import m7_common as m7
    from harness import process_panel as pp, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        words = m7.words(session)
        for w in words:
            if w[0].lower().startswith(("filament", "generic")):
                print(f"{LOG} word {w[0]!r} ({w[1]},{w[2]}) "
                      f"w={w[3]} h={w[4]}")
        fil = next((w for w in words
                    if w[0].lower().startswith("filament")), None)
        if fil:
            fy = fil[2]
            print(f"{LOG} controls near y={fy}:")
            for t, c, r, h, lx, ly in pp.kids(session):
                if abs(ly - fy) <= 30 and winutil.user32.IsWindowVisible(h):
                    print(f"{LOG}  {c!r} t={t!r} rect={r} lx={lx} ly={ly}")
        # right-click the first Generic row
        gen = next((w for w in words
                    if w[0].lower().startswith("generic")), None)
        if gen:
            sx, sy = m7.client(session, gen[1] + 40, gen[2] + 5)
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.3)
            winutil.real_right_click_screen(sx, sy)
            time.sleep(1.0)
            from harness import topbar_util
            menus = topbar_util.wait_menu_popup(session.pid, timeout_s=3.0)
            print(f"{LOG} slot popup: {menus is not None}")
            if menus:
                hwnd = menus[0][4]
                hmenu = topbar_util.menu_hmenu(hwnd)
                print(f"{LOG} slot rows: {[l for _i, l in m7.list_menu(hmenu)]}")
            m7.dismiss_menus(session)
            time.sleep(1.0)
        # try clicking the icon candidates near the Filaments row
        cands = []
        if fil:
            fy = fil[2]
            for t, c, r, h, lx, ly in pp.kids(session):
                if abs(ly - fy) <= 25 and winutil.user32.IsWindowVisible(h) \
                        and c in ("Button", "wxWindowNR") \
                        and lx > fil[1] + 100 and lx < 430:
                    cands.append((lx, ly, r, h, c, t))
        print(f"{LOG} icon cands: "
              f"{[(c[0], c[1], c[4], c[5]) for c in cands]}")
        for lx, ly, r, h, c, t in cands:
            sx, sy = m7.client(session, lx + 9, ly + 9)
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.3)
            winutil.real_click_screen(sx, sy)
            time.sleep(2.5)
            wins = vis_windows(session.pid)
            print(f"{LOG} click ({lx},{ly}) {c!r} wins="
                  f"{[(hex(w[0]), w[1], w[2], w[3]) for w in wins]}")
            w2 = m7.words(session)
            head = [w[0] for w in w2[:25]]
            print(f"{LOG} left words after click: {head}")
            if len(wins) > 1:
                break
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
