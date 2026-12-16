#!/usr/bin/env python3
# probe_269_where3.py — full scan of Quality / Support pages with
# blank-margin wheel; look for Internal bridge support thickness. diag-only.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p269w3]"


def scan(session, tab, expect, max_bands=26):
    from harness import process_panel as pp
    ok = pp.click_tab(session, tab, expect)
    print(f"{LOG} tab[{tab}]={ok}")
    if not ok:
        return
    pp.neutralize_focus(session)
    for _ in range(45):
        pp.real_wheel(session, 405, 800, 1, delta=120)
    time.sleep(1.0)
    last = None
    same = 0
    for k in range(max_bands):
        words = pp.ocr_band(session)
        rows = {}
        for w, x, y, ww, hh in words:
            rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
        rowlist = [" ".join(t[0] for t in sorted(v, key=lambda q: q[1]))
                   for _key, v in sorted(rows.items())]
        joined = " | ".join(rowlist)
        print(f"{LOG} {tab}[{k}] {joined[:460]}")
        if joined == last:
            same += 1
            if same >= 2:
                print(f"{LOG} {tab} bottom reached at {k}")
                break
        else:
            same = 0
            last = joined
        pp.real_wheel(session, 405, 800, 4, delta=-120)
        time.sleep(0.45)


def main() -> int:
    import argparse
    import m7_common as m7
    from m3_common import add_common_args, boot_session
    import m8x_266_wall_loops_thin_wall_combo as c266

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} strength_open={c266.open_strength_page(session)}")
        scan(session, "Quality", "height")
        scan(session, "Support", "support")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
