#!/usr/bin/env python3
# probe_277_ctrl.py — dump Support page rows/controls before and after
# enabling support (Support page layout for #277).
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p277ctrl]"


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
    print(f"{LOG} {tag} rows={out}")
    combos = []
    edits = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if not pp.user32.IsWindowVisible(h):
            continue
        if c in ("ComboBox", "wxWindowNR"):
            w, hh = r[2] - r[0], r[3] - r[1]
            if c == "ComboBox" and 50 <= w <= 300 and 14 <= hh <= 36:
                combos.append((round(ly), round(lx), t, round(w), round(hh)))
        if c == "Edit":
            w, hh = r[2] - r[0], r[3] - r[1]
            if 30 <= w <= 160 and 10 <= hh <= 30 and 120 <= lx <= 380:
                edits.append((round(ly), round(lx), mdu.edit_value(h)))
    print(f"{LOG} {tag} combos={combos} edits={edits}")


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_263_bridge_quality_combo as c263
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add={c263.add_autodesk(session)}")
        time.sleep(2.0)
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
        if vp:
            pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
            time.sleep(0.8)
        for k in range(10):
            dump_band(session, f"pre{k}")
            if vp:
                pp.wheel_viewport(session, vp, 1, delta=-120)
                time.sleep(0.35)
        st, txt = c263.toggle_checkbox(
            session, lambda t: "enable support" in t)
        print(f"{LOG} enable_support={st} row={txt!r}")
        time.sleep(2.5)
        if vp:
            pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
            time.sleep(0.8)
        for k in range(12):
            dump_band(session, f"post{k}")
            if vp:
                pp.wheel_viewport(session, vp, 1, delta=-120)
                time.sleep(0.35)
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
