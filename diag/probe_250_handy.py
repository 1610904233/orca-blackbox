#!/usr/bin/env python3
# probe_250_handy.py — list the plate menu's 'Add Handy models' submenu
# (Feishu #257 wants 实用模型 > Orca误差测试).
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p250handy]"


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
        menu = c240.open_plate_menu(session)
        if not menu:
            print(f"{LOG} no plate menu")
            return 1
        sub = m7.click_menu_row(session, menu[0], menu[1],
                                "Add Handy models", nested=True)
        if not sub:
            print(f"{LOG} Add Handy models submenu did not open")
            m7.dismiss_menus(session)
            return 1
        _idx, (shwnd, shmenu) = sub
        rows = [l for _i, l in m7.list_menu(shmenu)]
        print(f"{LOG} handy models rows={rows}")
        m7.dismiss_menus(session)
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
