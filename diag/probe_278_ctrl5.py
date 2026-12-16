#!/usr/bin/env python3
# probe_278_ctrl5.py — screenshot Support page bottom + child controls.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p278c5]"


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_263_bridge_quality_combo as c263
    import m8x_277_support_enable_basic_combo as c277
    from harness import process_panel as pp, winutil
    from harness.anchors import capture_bgr
    from m3_common import add_common_args, boot_session
    import cv2

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_cube={m7.op_add_primitive(session, 'cube')}")
        time.sleep(1.5)
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        pp.ensure_advanced(session, want=True)
        pp.click_tab(session, "Support", "support")
        st, _ = c263.toggle_checkbox(session, lambda t: "enable support" in t)
        print(f"{LOG} enable_support={st}")
        time.sleep(2.0)
        okt, curt = c277.choose_normal_auto(session)
        print(f"{LOG} normal_auto={okt} {curt!r}")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        vp = pp.options_viewport(session)
        if vp:
            pp.wheel_viewport(session, vp, 20, delta=-120)
            time.sleep(0.8)
        img = capture_bgr(session)
        out = HERE / "artifacts" / "probe278_support_bottom.png"
        cv2.imwrite(str(out), img)
        print(f"{LOG} wrote {out} shape={img.shape}")
        f = pp.frect(session)
        for t, c, r, h, lx, ly in pp.kids(session):
            if not pp.user32.IsWindowVisible(h):
                continue
            if 600 <= ly <= 1040 and (lx < 430):
                if c in ("Button", "wxWindowNR", "Edit", "Static"):
                    print(f"{LOG} KID cls={c!r} txt={t[:30]!r} "
                          f"rect={r} local=({lx},{ly})")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
