#!/usr/bin/env python3
# probe_290_calib3.py — #290 fix draft shield selection + verify skirt
# height commit; slice and analyze skirt/draft geometry.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))
sys.path.insert(0, str(HERE / "diag"))

LOG = "[p290c]"


def main():
    import argparse
    import m7_common as m7
    import m8x_286_flush_destination_combo as c286
    import m8x_238_export_gcode_gate as c238
    import m8x_279_support_filament_combo as c279
    import probe_290_calib2 as p2
    from harness import process_panel as pp, winutil, mix_dialog_util as mdu
    from harness import mixing_util
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g1 = Path(args.datadir).parent / "probe290_g1c.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={c286.add_benchy(session)}")
        time.sleep(1.5)
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        sw = pp.advanced_switch(session)
        if sw:
            r = sw[0]
            cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
            winutil.user32.SetCursorPos(cx, cy)
            time.sleep(0.25)
            winutil.real_click_screen(cx, cy)
            time.sleep(1.5)
        print(f"{LOG} adv on={pp.advanced_on(session)}")
        print(f"{LOG} tab others={pp.click_tab(session, 'Others', 'skirt')}")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        print(f"{LOG} top rows={c279.rows_now(session)}")
        for tag, matcher, val in (
                ("skirt_loops", lambda t: "skirt loops" in t, "3"),
                ("skirt_height", lambda t: "skirt height" in t, "2"),
                ("skirt_distance", lambda t: "skirt distance" in t, "5")):
            ok, old, new, rtxt = c286.set_float_row(session, matcher, val, tag)
            print(f"{LOG} {tag} ok={ok} {old!r}->{new!r} row={rtxt!r}")
            yv, tv = c279.find_row(session, matcher, reset=False)
            print(f"{LOG} {tag} verify row y={yv} txt={tv!r}")
        y, txt = c279.find_row(session, lambda t: "draft shield" in t,
                               max_down=20)
        print(f"{LOG} draft row y={y} txt={txt!r}")
        if y is not None:
            rc = c279.row_controls(session, y)
            for c in rc:
                print(f"{LOG} draft ctl text={c['text']!r} cls={c['cls']!r} "
                      f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']}")
            cands = [c for c in rc if c["cls"] == "wxWindowNR"
                     and len(c["text"].strip()) > 0 and c["w"] >= 80]
            if cands:
                ctl = cands[0]
                print(f"{LOG} draft value ctl={ctl}")
                r = ctl["rect"]
                p2.click_rect(r)
                time.sleep(0.8)
                pops = [(cl, ti, re_, hw) for cl, ti, re_, hw in
                        mixing_util.toplevel(session.pid)
                        if cl == "wxWindowNR" and ti == "panel"]
                print(f"{LOG} pops={pops}")
                if pops:
                    pr = pops[-1][2]
                    import cv2
                    import numpy as np
                    sw2, sh2, buf = winutil.screen_grab()
                    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh2, sw2, 4),
                                       cv2.COLOR_BGRA2BGR)
                    crop = img[pr[1]:pr[3], pr[0]:pr[2]]
                    ws = mdu.ocr_words_img(crop, scale=2, psm=6)
                    print(f"{LOG} popup size={(pr[2]-pr[0],pr[3]-pr[1])} words={ws}")
                    hit = next((w for w in ws if "enabled" in w[0].lower()), None)
                    if hit:
                        t, xw, yw, ww, hh = hit
                        p2.click_rect((pr[0] + xw, pr[1] + yw,
                                       pr[0] + xw + ww, pr[1] + yw + hh))
                        time.sleep(1.0)
                    else:
                        mdu.popup_pick(session, pr, 1)
            y2, txt2 = c279.find_row(session, lambda t: "draft shield" in t,
                                     reset=False)
            print(f"{LOG} draft after y={y2} txt={txt2!r}")
        sliced = c286.slice_export(session, g1, "combo")
        print(f"{LOG} combo slice={sliced} size={g1.stat().st_size if g1.exists() else 0}")
        if g1.exists():
            p2.parse_gcode(g1)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
