#!/usr/bin/env python3
# probe_270_ctrl.py — dump Speed page controls near first-layer speed rows.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p270ctrl]"


def main() -> int:
    import argparse
    import m7_common as m7
    from harness import process_panel as pp, winutil
    from m3_common import add_common_args, boot_session
    import m8x_266_wall_loops_thin_wall_combo as c266

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} adv={c266.open_strength_page(session)}")
        tab = pp.click_tab(session, "Speed", "first layer")
        print(f"{LOG} tab={tab}")
        pp.neutralize_focus(session)
        time.sleep(1.0)
        f = pp.frect(session)
        words = pp.ocr_band(session)
        print(f"{LOG} band words rows: " +
              " | ".join(t for t, *_ in words)[:400])
        rows = {}
        for w, x, y, ww, hh in words:
            rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
        for key in sorted(rows):
            toks = sorted(rows[key], key=lambda t: t[1])
            txt = " ".join(t[0] for t in toks)
            y_row = toks[0][2] + toks[0][4] // 2
            if any(s in txt.lower() for s in ("first layer", "initial layer")):
                print(f"{LOG} ROW y={y_row} {txt!r}")
                for t, c, r, h, lx, ly in pp.kids(session):
                    if not pp.user32.IsWindowVisible(h):
                        continue
                    cy = (r[1] + r[3]) // 2 - f[1]
                    if abs(cy - y_row) <= 20 and lx < 430:
                        buf = __import__("ctypes").create_unicode_buffer(128)
                        winutil.user32.GetWindowTextW(h, buf, 128)
                        print(f"{LOG}   kid c={c!r} t={t[:30]!r} "
                              f"title={buf.value!r} rect={r} "
                              f"local=({lx},{ly}) h=0x{h:x} "
                              f"en={bool(pp.user32.IsWindowEnabled(h))}")
                h = pp.user32.WindowFromPoint if False else None
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
