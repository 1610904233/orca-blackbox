#!/usr/bin/env python3
# probe_265_after_dialog.py — diagnose the process tab strip after closing
# the Material settings dialog: dump Process anchor, tab children, viewport,
# toplevel windows and main-frame enabled/rect. diag-only.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe265after]"


def dump(tag, session):
    from harness import process_panel as pp, winutil
    py = pp.process_row_y(session)
    vp = pp.options_viewport(session)
    f = pp.frect(session)
    print(f"{LOG} {tag} main_rect={f} en={bool(winutil.user32.IsWindowEnabled(session.hwnd))} "
          f"vis={bool(winutil.user32.IsWindowVisible(session.hwnd))} "
          f"process_row_y={py} vp={vp}")
    for t, c, r, h, lx, ly in pp.kids(session):
        if c == "wxWindowNR" and t.strip() in (
                "Speed", "Quality", "Strength", "Others", "Process",
                "Filament", "Advanced"):
            print(f"{LOG} {tag} kid {t!r} rect={r} local=({lx},{ly}) "
                  f"vis={bool(winutil.user32.IsWindowVisible(h))} "
                  f"en={bool(winutil.user32.IsWindowEnabled(h))}")
    for name in ("Speed", "Quality", "Others"):
        print(f"{LOG} {tag} tab_button({name!r})="
              f"{pp.tab_button(session, name)[0] if pp.tab_button(session, name) else None}")
    for t, c, r, h, lx, ly in pp.kids(session):
        if c == "Static" and t.strip() == "Process":
            print(f"{LOG} {tag} Process static rect={r} local=({lx},{ly}) "
                  f"vis={bool(winutil.user32.IsWindowVisible(h))}")
    for cls, txt, rect, hwnd in __import__("harness.mixing_util",
                                           fromlist=["toplevel"]).toplevel(session.pid):
        print(f"{LOG} {tag} top cls={cls!r} t={txt[:40]!r} rect={rect} "
              f"vis={bool(winutil.user32.IsWindowVisible(hwnd))}")


def main() -> int:
    import argparse

    import m7_common as m7
    from harness import winutil
    from m3_common import add_common_args, boot_session
    import material_settings_util as M
    import m8x_265_overhang_fan_curl_combo as c265
    from harness import process_panel as pp

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_model={c265.add_model(session)}")
        dump("post_model", session)
        ui = M.configure_cooling(session, threshold="10", speed="80",
                                 keep_open_s=1.0)
        print(f"{LOG} ui={ui}")
        dump("post_dialog", session)
        time.sleep(2.0)
        dump("post_dialog_2s", session)
        print(f"{LOG} ensure_advanced={pp.ensure_advanced(session, want=True)}")
        dump("post_advanced", session)
        ok = pp.click_tab(session, "Speed", "first layer")
        print(f"{LOG} click_tab_speed={ok}")
        dump("post_tab", session)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
