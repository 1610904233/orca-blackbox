#!/usr/bin/env python3
# probe_288_calib20.py — with developer mode ON, scan all process tabs
# (not just Multimaterial) for mixing/dither/bias options.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p288t]"


def ocr_rows(session):
    from harness import process_panel as pp
    items = sorted(pp.ocr_band(session), key=lambda q: q[2] + q[4] / 2)
    groups = []
    for w, x, y, ww, hh in items:
        cy = y + hh / 2
        if groups and abs(cy - groups[-1][0]) <= 9:
            groups[-1][1].append((w, x, y, ww, hh))
            groups[-1][0] = sum(t[2] + t[4] / 2
                                for t in groups[-1][1]) / len(groups[-1][1])
        else:
            groups.append([cy, [(w, x, y, ww, hh)]])
    out = []
    for cy, v in groups:
        toks = sorted(v, key=lambda q: q[1])
        out.append((int(cy), " ".join(t[0] for t in toks)))
    return out


def main():
    import argparse
    import m7_common as m7
    import m8x_286_flush_destination_combo as c286
    import m8x_283_wipe_tower_combo as c283
    from harness import mix_dialog_util as mdu, import_util, process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        c286.add_benchy(session)
        time.sleep(1.5)
        c286.ensure_two_filaments(session)
        time.sleep(1.0)
        import_util.hide_dim_overlays()
        dlg = mdu.open_add_mix_dialog(session)
        if dlg:
            mdu.click_tab(session, dlg, "Gradient")
            time.sleep(0.8)
            mdu.click_button(session, dlg, "OK")
            time.sleep(2.0)
        print(f"{LOG} devmode={c283.enable_developer_mode(session)}")
        time.sleep(1.5)
        print(f"{LOG} entries={[(a, b) for a, b, _ in mdu.mix_entry_labels(session)]}")
        keys = ("dither", "cadence", "bias", "gradient", "layer height a",
                "layer height b", "mixed", "local-z", "subdiv", "pointil")
        tabs = [("Quality", "height"), ("Strength", "wall loops"),
                ("Speed", "speed"), ("Support", "support"),
                ("Others", "skirt")]
        for name, word in tabs:
            ok = pp.click_tab(session, name, word, timeout_s=20.0)
            print(f"{LOG} [{name}] clicked={ok}")
            if not ok:
                continue
            pp.neutralize_focus(session)
            vp = pp.options_viewport(session)
            if not vp:
                continue
            pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
            time.sleep(0.8)
            seen = []
            prev = None
            stable = 0
            for i in range(12):
                rows = ocr_rows(session)
                sig = tuple(t for _y, t in rows)
                for y, t in rows:
                    if any(k in t.lower() for k in keys) and t not in seen:
                        seen.append(t)
                if sig == prev:
                    stable += 1
                else:
                    stable = 0
                prev = sig
                if stable >= 2:
                    break
                vp = pp.options_viewport(session)
                if not vp:
                    break
                pp.wheel_viewport(session, vp, 3, delta=-120)
                time.sleep(0.3)
            print(f"{LOG} [{name}] hits={seen}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
