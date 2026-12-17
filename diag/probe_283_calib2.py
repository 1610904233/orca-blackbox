#!/usr/bin/env python3
# probe_283_calib2.py — light probe: Multimaterial Prime tower settings +
# combo slice with 2 filaments on 3DBenchy; captures scroll screenshots.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p283c2]"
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
    work = Path(args.datadir).parent
    g1 = work / "probe283_c2_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={c283.add_benchy(session)}")
        time.sleep(1.5)
        print(f"{LOG} slots={c283.ensure_two_filaments(session)}")
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        pp.ensure_advanced(session, want=True)
        stab = pp.click_tab(session, "Multimaterial", "tower")
        print(f"{LOG} tab={stab}")
        if not stab:
            return 1
        time.sleep(1.0)
        ART.mkdir(parents=True, exist_ok=True)
        vp = pp.options_viewport(session)
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
        cv2.imwrite(str(ART / "p283c2_s0.png"), capture_bgr(session))
        for n in (3, 6, 9):
            while getattr(main, "_scrolled", 0) < n:
                pp.wheel_viewport(session, vp, 1, delta=-120)
                main._scrolled = getattr(main, "_scrolled", 0) + 1
                time.sleep(0.25)
            time.sleep(0.4)
            cv2.imwrite(str(ART / f"p283c2_s{n}.png"),
                        capture_bgr(session))
        print(f"{LOG} screenshots saved")
        # enable prime tower checkbox
        ok_en, b_en, a_en, etxt = c283.set_checkbox(
            session, lambda t: t.strip().lower() == "enable" or
            ("enable" in t and "tower" in t), True, "enable")
        print(f"{LOG} enable ok={ok_en} {b_en}->{a_en} row={etxt!r}")
        time.sleep(1.8)
        ok_wd, old_wd, new_wd, wdtxt = c283.set_float_row(
            session, lambda t: t.strip().lower().startswith("width")
            and "brim" not in t, "30", "width")
        print(f"{LOG} width {old_wd!r}->{new_wd!r} ok={ok_wd} row={wdtxt!r}")
        time.sleep(1.5)
        ok_pv, old_pv, new_pv, pvtxt = c283.set_float_row(
            session, lambda t: "prime volume" in t, "40", "prime_volume")
        print(f"{LOG} prime_volume {old_pv!r}->{new_pv!r} ok={ok_pv} "
              f"row={pvtxt!r}")
        time.sleep(1.5)
        ok_bw, old_bw, new_bw, bwtxt = c283.set_float_row(
            session, lambda t: "brim width" in t, "5", "brim_width")
        print(f"{LOG} brim_width {old_bw!r}->{new_bw!r} ok={ok_bw} "
              f"row={bwtxt!r}")
        time.sleep(1.5)
        rw = c283.set_combo_row(
            session, lambda t: "wall type" in t, "rib", "wall_type")
        print(f"{LOG} wall_type={rw}")
        time.sleep(1.5)
        ok_ns, b_ns, a_ns, nstxt = c283.set_checkbox(
            session, lambda t: "sparse" in t and "infill" not in t,
            True, "no_sparse")
        print(f"{LOG} no_sparse ok={ok_ns} {b_ns}->{a_ns} row={nstxt!r}")
        time.sleep(1.5)
        ok_ca, old_ca, new_ca, catxt = c283.set_float_row(
            session, lambda t: "cone" in t or
            ("tower" in t and "angle" in t), "15", "cone_angle")
        print(f"{LOG} cone {old_ca!r}->{new_ca!r} ok={ok_ca} row={catxt!r}")
        time.sleep(1.5)
        # inspect Wipe tower filament row (do not change; target default 0)
        yf, tf = c283.find_row_mid(
            session, lambda t: "wipe tower" in t and "purge" not in t
            and "spacing" not in t and "default" in t)
        print(f"{LOG} wipe_tower_filament row y={yf} txt={tf!r}")
        if yf is not None:
            for c in c283.row_controls(session, yf):
                print(f"{LOG}  ctl text={c['text']!r} cls={c['cls']!r} "
                      f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']}")
        time.sleep(1.0)
        if c283.slice_export(session, g1, "combo"):
            c283.report(g1.read_text(errors="replace"), "combo")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
