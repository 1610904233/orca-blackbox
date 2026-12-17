#!/usr/bin/env python3
# probe_283_c.py — test Enable checkbox toggling, Rectangle wall rows, and
# whether prime tower is generated with a single used filament.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p283c]"
ART = HERE / "artifacts"


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import probe_283_calib as c283
    from harness import process_panel as pp
    from harness.anchors import capture_bgr
    from m3_common import add_common_args, boot_session
    import cv2

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g1 = Path(args.datadir).parent / "probe283_c_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={c283.add_benchy(session)}")
        time.sleep(1.0)
        print(f"{LOG} slots={c283.ensure_two_filaments(session)}")
        c238.switch_to_prepare(session)
        time.sleep(1.2)
        pp.ensure_advanced(session, want=True)
        print(f"{LOG} tab={pp.click_tab(session, 'Multimaterial', 'tower')}")
        time.sleep(0.8)
        # inspect Enable checkbox state and toggle twice
        y, txt = c283.find_row_mid(
            session, lambda t: t.strip().lower() == "enable", target_y=900)
        print(f"{LOG} enable row y={y} txt={txt!r}")
        cbs = pp.row_checkboxes(session, y) if y else []
        if cbs:
            r, h = cbs[0]
            for step in range(3):
                st = pp.checked_state(session, r)
                print(f"{LOG} enable state{step}={st:.3f} "
                      f"checked={st > pp.CHECKED_FRACTION} rect={r}")
                if step < 2:
                    pp.real_click(r)
                    time.sleep(1.2)
        time.sleep(1.0)
        # wall type Rectangle
        rr = c283.set_combo_row(
            session, lambda t: "wall type" in t, "rectangle",
            "wall_rectangle")
        print(f"{LOG} wall->rectangle {rr}")
        time.sleep(1.2)
        for tag, matcher in (
                ("no_sparse", lambda t: "sparse" in t and "infill" not in t),
                ("cone_angle", lambda t: "cone" in t or
                 ("angle" in t and "tower" in t)),
        ):
            y2, txt2 = c283.find_row(session, matcher, max_down=18)
            print(f"{LOG} {tag} row y={y2} txt={txt2!r}")
            if y2 is not None:
                for c in c283.row_controls(session, y2):
                    print(f"{LOG}  {tag} ctl text={c['text']!r} "
                          f"cls={c['cls']!r} lx={c['lx']} ly={c['ly']} "
                          f"w={c['w']} h={c['h']}")
        ART.mkdir(parents=True, exist_ok=True)
        try:
            cv2.imwrite(str(ART / "p283c_rect.png"), capture_bgr(session))
            print(f"{LOG} wrote rect png")
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} png err {exc!r}")
        # back to Rib, set prime volume 40
        rrib = c283.set_combo_row(
            session, lambda t: "wall type" in t, "rib", "wall_rib")
        print(f"{LOG} wall->rib {rrib}")
        time.sleep(1.2)
        ok_pv, old_pv, new_pv, pvtxt = c283.set_float_row(
            session, lambda t: "prime volume" in t, "40", "prime_volume")
        print(f"{LOG} prime_volume {old_pv!r}->{new_pv!r} ok={ok_pv} "
              f"row={pvtxt!r}")
        time.sleep(1.5)
        if c283.slice_export(session, g1, "combo"):
            c283.report(g1.read_text(errors="replace"), "combo")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
