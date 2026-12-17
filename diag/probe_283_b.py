#!/usr/bin/env python3
# probe_283_b.py — light probe: Prime tower on 3DBenchy with 2 filaments:
# enable state, Cone wall-type rows (Cone angle / No sparse layers), combo
# slice/export echo + tower geometry.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p283b]"
ART = HERE / "artifacts"


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import probe_283_calib as c283
    from harness import process_panel as pp, winutil
    from harness.anchors import capture_bgr
    from m3_common import add_common_args, boot_session
    import cv2

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g1 = Path(args.datadir).parent / "probe283_b_g1.gcode"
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
        ok_en, b_en, a_en, etxt = c283.set_checkbox(
            session, lambda t: t.strip().lower() == "enable", True,
            "enable")
        print(f"{LOG} enable ok={ok_en} {b_en}->{a_en} row={etxt!r}")
        time.sleep(1.5)
        # read wall type current
        yw, tw = c283.find_row_mid(session, lambda t: "wall type" in t)
        print(f"{LOG} wall_type row y={yw} txt={tw!r}")
        if yw is not None:
            for c in c283.row_controls(session, yw):
                print(f"{LOG}  ctl text={c['text']!r} cls={c['cls']!r} "
                      f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']} "
                      f"title={winutil.window_title(c['hwnd'])!r}")
        # switch to Cone and inspect new rows
        rcone = c283.set_combo_row(
            session, lambda t: "wall type" in t, "cone", "wall_cone")
        print(f"{LOG} wall_type->cone {rcone}")
        time.sleep(1.5)
        for tag, matcher in (
                ("cone_angle", lambda t: "cone" in t or
                 ("angle" in t and "tower" in t)),
                ("no_sparse", lambda t: "sparse" in t and "infill" not in t),
        ):
            y, txt = c283.find_row(session, matcher, max_down=18)
            print(f"{LOG} {tag} row y={y} txt={txt!r}")
            if y is not None:
                for c in c283.row_controls(session, y):
                    print(f"{LOG}  {tag} ctl text={c['text']!r} "
                          f"cls={c['cls']!r} lx={c['lx']} ly={c['ly']} "
                          f"w={c['w']} h={c['h']}")
        ART.mkdir(parents=True, exist_ok=True)
        try:
            cv2.imwrite(str(ART / "p283b_cone.png"),
                        capture_bgr(session))
            print(f"{LOG} wrote cone png")
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} png err {exc!r}")
        ok_ns, b_ns, a_ns, nstxt = c283.set_checkbox(
            session, lambda t: "sparse" in t and "infill" not in t,
            True, "no_sparse")
        print(f"{LOG} no_sparse ok={ok_ns} {b_ns}->{a_ns} row={nstxt!r}")
        time.sleep(1.5)
        ok_ca, old_ca, new_ca, catxt = c283.set_float_row(
            session, lambda t: "cone" in t or
            ("angle" in t and "tower" in t), "15", "cone_angle")
        print(f"{LOG} cone_angle {old_ca!r}->{new_ca!r} ok={ok_ca} "
              f"row={catxt!r}")
        time.sleep(1.5)
        # switch wall type back to Rib
        rrib = c283.set_combo_row(
            session, lambda t: "wall type" in t, "rib", "wall_rib")
        print(f"{LOG} wall_type->rib {rrib}")
        time.sleep(1.5)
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
