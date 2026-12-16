#!/usr/bin/env python3
# probe_278_ctrl3.py — check Raft rows under Support Type Normal(auto).
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p278c3]"


def rows_now(session):
    from harness import process_panel as pp
    words = pp.ocr_band(session)
    rr = {}
    for w, x, y, ww, hh in words:
        rr.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
    out = []
    for _k, v in sorted(rr.items()):
        toks = sorted(v, key=lambda q: q[1])
        out.append((toks[0][2] + toks[0][4] // 2,
                    " ".join(t[0] for t in toks)))
    return out


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_263_bridge_quality_combo as c263
    import m8x_277_support_enable_basic_combo as c277
    from harness import process_panel as pp, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session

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
        print(f"{LOG} support_tab={pp.click_tab(session, 'Support', 'support')}")
        st, _ = c263.toggle_checkbox(session, lambda t: "enable support" in t)
        print(f"{LOG} enable_support={st}")
        time.sleep(2.5)
        okt, curt = c277.choose_normal_auto(session)
        print(f"{LOG} normal_auto={okt} cur={curt!r}")
        time.sleep(1.5)
        # find raft layers
        vp = pp.options_viewport(session)
        if vp:
            pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
            time.sleep(0.8)
        f = pp.frect(session)
        from harness import winutil
        found = None
        for _ in range(40):
            rows = rows_now(session)
            for y, txt in rows:
                if "raft layers" in txt.lower():
                    found = (y, txt)
                    break
            if found:
                break
            vp = pp.options_viewport(session)
            if not vp:
                break
            winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
            time.sleep(0.1)
            pp.wheel_viewport(session, vp, 1, delta=-120)
            time.sleep(0.3)
        print(f"{LOG} raft_layers={found}")
        if found:
            hit = pp.option_edit_at(session, found[0])
            if hit:
                r, h = hit
                print(f"{LOG} raft old={mdu.edit_value(h)!r}")
                print(f"{LOG} raft new={pp.real_edit_set(session, r, h, '3')!r}")
                pp.neutralize_focus(session)
                time.sleep(2.5)
        if vp:
            pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
            time.sleep(0.8)
        for k in range(20):
            rows = rows_now(session)
            txtall = " ".join(t for _y, t in rows).lower()
            if "raft" in txtall:
                print(f"{LOG} k{k} rows={rows}")
            vp = pp.options_viewport(session)
            if not vp:
                break
            winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
            time.sleep(0.1)
            pp.wheel_viewport(session, vp, 1, delta=-120)
            time.sleep(0.3)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
