#!/usr/bin/env python3
# probe_263_support_rows.py — check whether 'Max bridge length' needs
# 'Enable support' on, and where it sits on the Support page. diag-only.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe263s]"


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_263_bridge_quality_combo as c263
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    c263.LOG = LOG
    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} advanced={pp.ensure_advanced(session, want=True)}")
        print(f"{LOG} support_tab={pp.click_tab(session, 'Support', 'support')}")
        time.sleep(2.0)
        st, txt = c263.toggle_checkbox(
            session, lambda t: "enable support" in t)
        print(f"{LOG} enable support -> {st} ({txt!r})")
        time.sleep(3.0)
        rect, y, txt = c263.find_row(
            session, lambda t: "max bridge length" in t, max_down=52)
        print(f"{LOG} max bridge length row: {txt!r} rect={rect} y={y}")
        if y:
            hit = pp.option_edit_at(session, y)
            if not hit:
                for dy in (10, -10):
                    hit = pp.option_edit_at(session, y + dy)
                    if hit:
                        break
            print(f"{LOG} edit={hit}")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
