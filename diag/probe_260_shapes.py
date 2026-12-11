#!/usr/bin/env python3
# probe_260_shapes.py — list the plate menu's Add Primitive / Add Handy
# models submenu rows (needed to locate the Feishu #260 'text emboss' model).
# No interactions with models; opens each submenu, prints its HMENU labels,
# dismisses, and exits. diag-only (suite=None).
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe260]"


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_240_arrange_plate as c240
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        for label in ("Add Primitive", "Add Handy models"):
            menu = c240.open_plate_menu(session)
            if not menu:
                print(f"{LOG} {label}: plate menu did not open")
                continue
            hwnd, hmenu = menu
            print(f"{LOG} plate rows: {[l for _i, l in m7.list_menu(hmenu)]}")
            sub = m7.click_menu_row(session, hwnd, hmenu, label, nested=True)
            if not sub:
                print(f"{LOG} {label}: no submenu")
            else:
                _i, (shwnd, shmenu) = sub
                rows = [l for _j, l in m7.list_menu(shmenu)]
                print(f"{LOG} {label} rows ({len(rows)}): {rows}")
            m7.dismiss_menus(session)
            time.sleep(1.5)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
