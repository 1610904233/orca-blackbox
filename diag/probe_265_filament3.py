#!/usr/bin/env python3
# probe_265_filament3.py — dump controls on the Filaments header row and a
# slot row, click the icon candidates, and report any dialog/panel opened.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe265c]"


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
        print(f"{LOG} controls 355..440:")
        cands = []
        for t, c, r, h, lx, ly in pp.kids(session):
            if 355 <= ly <= 440 and winutil.user32.IsWindowVisible(h):
                print(f"{LOG}  {c!r} t={t!r} rect={r} lx={lx} ly={ly}")
                if c in ("Button", "wxWindowNR") and "Generic" not in t:
                    cands.append((lx, ly, r, h, c, t))
        # click candidates right of x=300 on the Filaments header row
        for lx, ly, r, h, c, t in cands:
            if lx < 300:
                continue
            sx, sy = m7.client(session, lx + 9, ly + 9)
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.3)
            winutil.real_click_screen(sx, sy)
            time.sleep(2.5)
            wins = vis_windows(session.pid)
            print(f"{LOG} click ({lx},{ly}) {c!r} nwin={len(wins)} "
                  f"{[(hex(w[0]), w[1], w[2]) for w in wins]}")
            if len(wins) > 1:
                break
        # also try right-click slot popup and print child texts
        words = m7.words(session)
        gen = next((w for w in words
                    if w[0].lower().startswith("generic")), None)
        if gen:
            sx, sy = m7.client(session, gen[1] + 40, gen[2] + 5)
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.3)
            winutil.real_right_click_screen(sx, sy)
            time.sleep(1.2)
            from harness import topbar_util, export_util
            menus = topbar_util.wait_menu_popup(session.pid, timeout_s=3.0)
            print(f"{LOG} slot popup menus={menus}")
            if menus:
                hwnd = menus[0][4]
                try:
                    texts = [x[0] for x in export_util._children_texts(hwnd)]
                    print(f"{LOG} popup child texts={texts}")
                except Exception as ex:
                    print(f"{LOG} popup child dump err={ex!r}")
                try:
                    tup = export_util.wait_toplevel(
                        session.pid, lambda c, t, r: "menu" in t.lower()
                        or c == "#32768", timeout_s=1.0)
                    print(f"{LOG} popup toplevel={tup[:2] if tup else None}")
                except Exception as ex:
                    print(f"{LOG} popup toplevel err={ex!r}")
            m7.dismiss_menus(session)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
