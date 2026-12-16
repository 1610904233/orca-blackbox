#!/usr/bin/env python3
# probe_269_deep.py — walk Strength page with single-notch wheel_viewport
# (proven deep scanner) to the true bottom, OCR every 3 notches. diag-only.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p269deep]"


def main() -> int:
    import argparse
    import m7_common as m7
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session
    import m8x_266_wall_loops_thin_wall_combo as c266

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} strength_open={c266.open_strength_page(session)}")
        pp.neutralize_focus(session)
        vp = pp.options_viewport(session)
        print(f"{LOG} vp={vp}")
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
        last = None
        same = 0
        for k in range(40):
            words = pp.ocr_band(session)
            rows = {}
            for w, x, y, ww, hh in words:
                rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
            rowlist = [" ".join(t[0] for t in sorted(v, key=lambda q: q[1]))
                       for _key, v in sorted(rows.items())]
            joined = " | ".join(rowlist)
            print(f"{LOG} [{k}] {joined[:500]}")
            if joined == last:
                same += 1
                if same >= 2:
                    print(f"{LOG} bottom at {k}")
                    break
            else:
                same = 0
                last = joined
            pp.wheel_viewport(session, vp, 3, delta=-120)
            time.sleep(0.35)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
