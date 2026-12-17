#!/usr/bin/env python3
# probe_283_ribdep.py — is Extra rib length=0 under No sparse layers a
# reversible dependency lock (intended UI rule) or a sticky side effect?
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p283dep]"


def read_extra_rib(session):
    import m7_common as m7
    import probe_283_calib as c283
    from harness import process_panel as pp, mix_dialog_util as mdu
    y, txt = c283.find_row_mid(session, lambda t: "rib length" in t)
    print(f"{LOG} extra_rib row y={y} txt={txt!r}")
    hit = pp.option_edit_at(session, y) if y is not None else None
    if not hit:
        for dy in (10, -10, 14, -14, 20, -20):
            if y is not None:
                hit = pp.option_edit_at(session, y + dy)
                if hit:
                    break
    val = mdu.edit_value(hit[1]) if hit else None
    print(f"{LOG} extra_rib edit={val!r}")
    # check whether it can take focus via a real click
    from harness import winutil
    import harness.process_panel as hpp
    if hit:
        r, h = hit
        cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.2)
        winutil.real_click_screen(cx, cy)
        time.sleep(0.5)
        print(f"{LOG} focus={hpp.focus_hwnd(h)} want={h}")
    return val, txt


def main():
    import argparse
    import m7_common as m7
    import probe_283_calib as c283
    import probe_283_combo as pc
    from m3_common import add_common_args, boot_session
    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_cube={m7.op_add_primitive(session, 'cube')}")
        time.sleep(1.0)
        ok_dev = pc.enable_developer_mode(session)
        print(f"{LOG} dev={ok_dev}")
        if not ok_dev:
            return 1
        v1, t1 = read_extra_rib(session)
        ok_on, b1, a1, r1 = c283.set_checkbox(
            session, lambda t: "sparse" in t and "infill" not in t,
            True, "ns_on1")
        print(f"{LOG} ns_on1 ok={ok_on} row={r1!r}")
        time.sleep(1.0)
        v2, t2 = read_extra_rib(session)
        ok_off, b2, a2, r2 = c283.set_checkbox(
            session, lambda t: "sparse" in t and "infill" not in t,
            False, "ns_off")
        print(f"{LOG} ns_off ok={ok_off} row={r2!r}")
        time.sleep(1.0)
        v3, t3 = read_extra_rib(session)
        ok_on2, b3, a3, r3 = c283.set_checkbox(
            session, lambda t: "sparse" in t and "infill" not in t,
            True, "ns_on2")
        print(f"{LOG} ns_on2 ok={ok_on2} row={r3!r}")
        time.sleep(1.0)
        v4, t4 = read_extra_rib(session)
        print(f"{LOG} VALUES default={v1!r} after_on={v2!r} "
              f"after_off={v3!r} after_on2={v4!r}")
        try:
            from harness.anchors import capture_bgr
            import cv2
            cv2.imwrite(str(HERE / "artifacts" / "p283dep_end.png"),
                        capture_bgr(session))
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} shot err {exc!r}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
