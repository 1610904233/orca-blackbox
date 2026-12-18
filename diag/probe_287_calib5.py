#!/usr/bin/env python3
# probe_287_calib5.py — candidate corrected #287 params:
# interface_shells(checkbox)=1, support_filament=2, support_interface_filament=1.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p287e]"


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_279_support_filament_combo as c279
    import m8x_286_flush_destination_combo as c286
    import probe_287_calib4 as p4
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g1 = Path(args.datadir).parent / "probe287_g1c.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        c279.add_autodesk(session)
        c279.ensure_two_filaments(session)
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        p4.click_advanced(session)
        print(f"{LOG} tab mm={pp.click_tab(session, 'Multimaterial', 'tower')}")
        time.sleep(1.0)
        sh = p4.set_interface_shells(session)
        print(f"{LOG} shells result={sh}")
        print(f"{LOG} tab support={pp.click_tab(session, 'Support', 'support')}")
        time.sleep(1.0)
        ok_en, b_en, a_en, txt_en = c279.set_enable_support(session, True)
        print(f"{LOG} enable_support ok={ok_en} {b_en}->{a_en}")
        time.sleep(1.5)
        base_matcher = lambda t: ("raft base" in t) or \
            ("support/raft" in t and "base" in t)
        iface_matcher = lambda t: ("raft interface" in t) or \
            ("support/raft" in t and "interface" in t)
        rb = c279.select_support_filament_row(
            session, base_matcher, 2, "base")
        print(f"{LOG} base result={rb}")
        time.sleep(1.0)
        ri = c279.select_support_filament_row(
            session, iface_matcher, 1, "iface")
        print(f"{LOG} iface result={ri}")
        time.sleep(1.5)
        sliced = c286.slice_export(session, g1, "combo")
        print(f"{LOG} combo slice={sliced} size={g1.stat().st_size if g1.exists() else 0}")
        if g1.exists():
            a = p4.parse_gcode_287(g1.read_text(errors="replace"))
            print(f"{LOG} combo echo={a['echo']}")
            print(f"{LOG} combo used={a['used']} raw={a['used_raw']!r} "
                  f"post_tc={len(a['post_tc'])}")
            print(f"{LOG} combo type_tool="
                  f"{ {k: {str(t): round(v,1) for t,v in sorted(d.items())} for k,d in sorted(a['type_tool'].items())} }")
            itf = a["itf_layers"]
            print(f"{LOG} itf layers={len(itf)} "
                  f"tot_moves={sum(s['moves'] for s in itf.values())} "
                  f"tot_len={sum(s['len'] for s in itf.values()):.1f}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
