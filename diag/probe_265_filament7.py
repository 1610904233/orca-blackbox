#!/usr/bin/env python3
# probe_265_filament7.py — click the two remaining Filaments-header icons
# and dump the left options panel (OCR band + controls) to see whether an
# inline Filament/Cooling settings page opens.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe265g]"


def dump_panel(session, tag):
    from harness import process_panel as pp, winutil
    try:
        words = pp.ocr_band(session)
        print(f"{LOG} {tag} band: "
              f"{' '.join(w for w, *_ in words)[:220]!r}")
    except Exception as ex:
        print(f"{LOG} {tag} band err={ex!r}")
    cnt = 0
    for t, c, r, h, lx, ly in pp.kids(session):
        if not winutil.user32.IsWindowVisible(h):
            continue
        if ly < 500:
            continue
        if c in ("Static", "Edit", "ComboBox", "Button") or \
                (c == "wxWindowNR" and t.strip()):
            print(f"{LOG} {tag} {c!r} t={t!r} rect={r} lx={lx} ly={ly}")
            cnt += 1
            if cnt >= 40:
                break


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
        dump_panel(session, "before")
        for lx, ly in ((372, 379), (392, 379)):
            sx, sy = m7.client(session, lx, ly)
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.3)
            winutil.real_click_screen(sx, sy)
            time.sleep(2.5)
            print(f"{LOG} clicked ({lx},{ly})")
            dump_panel(session, f"after{lx}")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
