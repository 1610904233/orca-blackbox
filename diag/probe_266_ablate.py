#!/usr/bin/env python3
# probe_266_ablate.py — isolate detect_thin_wall on 3DBenchy: slice with
# wall_loops=4 + detect_thin_wall=0, then toggle Detect thin walls=1 and
# slice again. Prints narrow-wall/type/loop diffs. diag-only.
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p266ablate]"


def narrow_walls(layers):
    out = Counter()
    segs = []
    for z, ev in layers.items():
        for kind, *rest in ev:
            if kind != "ext":
                continue
            s = rest[0]
            if s["t"] in ("Outer wall", "Inner wall", "Overhang wall") \
                    and s["w"] is not None and s["w"] < 0.40:
                out[(round(s["w"], 3), round(z, 2))] += 1
                segs.append((z, s["t"], round(s["w"], 3),
                             round(s["l"], 3)))
    return out, segs


def summarize(tag, txt, P):
    echo, layers = P.parse_gcode(txt)
    a = P.analyze(txt)
    nw, nws = narrow_walls(layers)
    print(f"{LOG} {tag} echo={echo}")
    print(f"{LOG} {tag} types={[(t, round(v, 1), a['type_n'][t]) for t, v in a['type_len'].most_common()]}")
    print(f"{LOG} {tag} narrow_wall(<0.40)={sum(nw.values())} {nw.most_common(12)}")
    if nws:
        print(f"{LOG} {tag} narrow_sample={nws[:10]}")
    print(f"{LOG} {tag} outer_bbox={a['obox']} layers={a['layers']} zmax={a['zmax']}")
    for t, d in a["tot"].items():
        print(f"{LOG} {tag} {t} comps={d['comp']}/{d['closed']} len={d['len']:.1f}")
    return a


def main() -> int:
    import argparse

    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp
    from m2_slice_chain import wait_slicing_done
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)
    import probe_266_calib as P

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g_l4 = Path(args.datadir).parent / "probe266_l4.gcode"
    g_l4t = Path(args.datadir).parent / "probe266_l4t.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} model={P.add_benchy(session)}")
        pp.ensure_advanced(session, want=True)
        tab = pp.click_tab(session, "Strength", "loop")
        print(f"{LOG} Strength tab={tab}")
        if not tab:
            return 1
        ok_loops, old_l, new_l = P.set_row_float(
            session, lambda t: "wall loops" in t, "4")
        print(f"{LOG} wall_loops {old_l!r}->{new_l!r} ok={ok_loops}")
        time.sleep(2.0)
        if not ok_loops:
            return 1
        # thin walls untouched (default 0): slice loops=4 only
        sliced = slice_and_wait(session, model_arrived=True, timeout_s=300)
        ok0, _ = export_and_check(session, g_l4, timeout_s=120)
        print(f"{LOG} loops4-only slice={sliced} export={ok0}")
        if not (sliced and ok0):
            return 1
        summarize("l4", g_l4.read_text(errors="replace"), P)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        print(f"{LOG} ensure_advanced={pp.ensure_advanced(session, want=True)}")
        tab = pp.click_tab(session, "Strength", "loop")
        print(f"{LOG} Strength tab2={tab}")
        if not tab:
            return 1
        st_thin, txt_thin = P.toggle_checkbox(
            session, lambda t: "thin wall" in t or "thin walls" in t)
        print(f"{LOG} detect_thin_wall={st_thin} row={txt_thin!r}")
        time.sleep(2.5)
        if not st_thin:
            return 1
        state = m7.wait_slice_button_ready(session, timeout_s=120)
        print(f"{LOG} slice button state={state!r}")
        if state == "done":
            started = m7.click_slice_again(session)
            time.sleep(8.0)
            sliced1 = bool(started) and wait_slicing_done(
                session, timeout_s=300)[0]
            time.sleep(1.5)
        else:
            sliced1 = slice_and_wait(session, model_arrived=True,
                                     timeout_s=300)
        ok1, _ = export_and_check(session, g_l4t, timeout_s=120)
        print(f"{LOG} loops4+thin slice={sliced1} export={ok1}")
        if sliced1 and ok1:
            summarize("l4t", g_l4t.read_text(errors="replace"), P)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
