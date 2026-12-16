#!/usr/bin/env python3
# probe_278_ctrl2.py — dump Support Raft group after support enabled +
# raft_layers=3, scanning the whole Support page.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p278c2]"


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


def find_row(session, matcher, max_down=40):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        return None, None, ""
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    f = pp.frect(session)
    for _ in range(max_down):
        rows = rows_now(session)
        for y, txt in rows:
            if matcher(txt.lower()):
                return y, y, txt
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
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
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        pp.ensure_advanced(session, want=True)
        print(f"{LOG} support_tab={pp.click_tab(session, 'Support', 'support')}")
        st, _ = c263.toggle_checkbox(session, lambda t: "enable support" in t)
        print(f"{LOG} enable_support={st}")
        time.sleep(2.5)
        _y, y_row, txt = find_row(session, lambda t: "raft layers" in t)
        print(f"{LOG} raft_layers row={txt!r} y={y_row}")
        hit = pp.option_edit_at(session, y_row) if y_row else None
        if hit:
            r, h = hit
            print(f"{LOG} old={mdu.edit_value(h)!r}")
            print(f"{LOG} new={pp.real_edit_set(session, r, h, '3')!r}")
            pp.neutralize_focus(session)
            time.sleep(2.5)
        vp = pp.options_viewport(session)
        if vp:
            pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
            time.sleep(0.8)
        for k in range(18):
            rows = rows_now(session)
            txtall = " ".join(t for _y, t in rows).lower()
            if "raft" in txtall:
                print(f"{LOG} k{k} rows={rows}")
            vp = pp.options_viewport(session)
            if not vp:
                break
            f = pp.frect(session)
            from harness import winutil
            winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
            time.sleep(0.1)
            pp.wheel_viewport(session, vp, 1, delta=-120)
            time.sleep(0.3)
        # edits near bottom with values
        edits = []
        for t, c, r, h, lx, ly in pp.kids(session):
            if c == "Edit" and pp.user32.IsWindowVisible(h):
                w, hh = r[2] - r[0], r[3] - r[1]
                if 30 <= w <= 160 and 10 <= hh <= 30 and 120 <= lx <= 380:
                    edits.append((round(ly), round(lx), mdu.edit_value(h)))
        print(f"{LOG} edits={edits[:25]}")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
