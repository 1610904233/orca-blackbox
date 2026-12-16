#!/usr/bin/env python3
# probe_278_ctrl.py — dump Support page Raft group before/after enabling
# support and setting raft layers=3.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p278ctrl]"


def dump_band(session, tag):
    from harness import process_panel as pp, mix_dialog_util as mdu
    words = pp.ocr_band(session)
    rows = {}
    for w, x, y, ww, hh in words:
        rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
    out = []
    for _k, v in sorted(rows.items()):
        toks = sorted(v, key=lambda q: q[1])
        out.append((toks[0][2] + toks[0][4] // 2,
                    " ".join(t[0] for t in toks)))
    edits = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if c == "Edit" and pp.user32.IsWindowVisible(h):
            w, hh = r[2] - r[0], r[3] - r[1]
            if 30 <= w <= 160 and 10 <= hh <= 30 and 120 <= lx <= 380:
                edits.append((round(ly), round(lx), mdu.edit_value(h)))
    print(f"{LOG} {tag} rows={out} edits={edits[:18]}")


def find_row(session, matcher, max_down=36):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        return None, None, ""
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    f = pp.frect(session)
    for i in range(max_down):
        words = pp.ocr_band(session)
        rows = {}
        for w, x, y, ww, hh in words:
            rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
        for key in sorted(rows):
            toks = sorted(rows[key], key=lambda t: t[1])
            txt = " ".join(t[0] for t in toks)
            if matcher(txt.lower()):
                y_row = toks[0][2] + toks[0][4] // 2
                return toks[0], y_row, txt
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.12)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, None, ""


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_263_bridge_quality_combo as c263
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
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        pp.ensure_advanced(session, want=True)
        tab = pp.click_tab(session, "Support", "support")
        print(f"{LOG} support_tab={tab}")
        if not tab:
            return 1
        pp.neutralize_focus(session)
        vp = pp.options_viewport(session)
        print(f"{LOG} vp={vp}")
        # scroll to bottom and dump tabs
        if vp:
            pp.wheel_viewport(session, vp, 30, delta=-120)
            time.sleep(0.8)
        for k in range(4):
            dump_band(session, f"pre_bottom{k}")
            if vp:
                pp.wheel_viewport(session, vp, 1, delta=-120)
                time.sleep(0.35)
        st, _ = c263.toggle_checkbox(
            session, lambda t: "enable support" in t)
        print(f"{LOG} enable_support={st}")
        time.sleep(2.5)
        if vp:
            pp.wheel_viewport(session, vp, 30, delta=-120)
            time.sleep(0.8)
        for k in range(4):
            dump_band(session, f"en_bottom{k}")
            if vp:
                pp.wheel_viewport(session, vp, 1, delta=-120)
                time.sleep(0.35)
        # set Raft layers
        rect, y_row, txt = find_row(
            session, lambda t: "raft layers" in t)
        print(f"{LOG} raft_layers row={txt!r} y={y_row}")
        if y_row:
            hit = pp.option_edit_at(session, y_row)
            print(f"{LOG} raft_layers edit={hit}")
            if hit:
                r, h = hit
                print(f"{LOG} old={mdu.edit_value(h)!r}")
                new = pp.real_edit_set(session, r, h, "3")
                pp.neutralize_focus(session)
                print(f"{LOG} new={new!r}")
                time.sleep(2.5)
        if vp:
            pp.wheel_viewport(session, vp, 30, delta=-120)
            time.sleep(0.8)
        for k in range(5):
            dump_band(session, f"raft3_bottom{k}")
            if vp:
                pp.wheel_viewport(session, vp, 1, delta=-120)
                time.sleep(0.35)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
