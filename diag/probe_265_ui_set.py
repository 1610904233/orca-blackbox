#!/usr/bin/env python3
# probe_265_ui_set.py — set BOTH Cooling fields (threshold=10%, speed=80)
# through the Material settings UI in one dialog session, close, reopen and
# verify both persisted. diag-only.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe265uiset]"


def main() -> int:
    import argparse

    import m7_common as m7
    from harness import winutil
    from m3_common import add_common_args, boot_session
    import material_settings_util as M

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        res = M.configure_cooling(session, threshold="10", speed="80",
                                  keep_open_s=2.0)
        print(f"{LOG} set result={res}")
        if not res.get("opened"):
            return 1
        time.sleep(1.0)
        dlg2 = M.open_dialog(session)
        print(f"{LOG} reopen={hex(dlg2) if dlg2 else None}")
        if dlg2:
            M.click_cooling_tab(session, dlg2)
            texts = " ".join(t for _y, t in M.cooling_rows(dlg2)).lower()
            if "activation" not in texts:
                M.click_advanced_right(session, dlg2)
                M.click_cooling_tab(session, dlg2)
            M.wheel_dialog(dlg2, 3, -120)
            M.show_cooling_values("reopen", dlg2)
            rows = " | ".join(t for _y, t in M.cooling_rows(dlg2))
            print(f"{LOG} reopen threshold10={'10%' in rows or ' 10 ' in rows}"
                  f" speed80={'80' in rows}")
            winutil.close_window(dlg2)
            time.sleep(1.0)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
