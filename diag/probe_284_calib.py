#!/usr/bin/env python3
# probe_284_calib.py — #284 feature-filament mapping calibration:
# 2 filaments + Autodesk FDM Test; Support/raft base=1 PLA (support_filament=1)
# / interface=Default (support_interface_filament=0); wipe_tower_filament=0.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p284]"


def active_slots(session):
    slots = [(s["slot"], (s.get("combo") and
                         __import__("m8_common").combo_text(s["combo"][2]))
              or None) for s in __import__("m8_common").filament_slots(session)]
    return [s for s in slots if s[1]]


def ensure_two(session):
    import m8x_279_support_filament_combo as c279
    import m8_common as m8
    slots = m8.filament_slots(session)
    for _ in range(4):
        act = [s for s in slots if s.get("combo") and s["combo"][2]]
        if len(act) <= 2:
            break
        c279.remove_last_filament(session)
        slots = m8.filament_slots(session)
    out = []
    for s in slots:
        combo = s.get("combo")
        txt = m8.combo_text(combo[2]) if combo and combo[2] else None
        if txt:
            out.append((s["slot"], txt))
    return out


def select_support_row(session, matcher, row_index, tag):
    """Popup picker from #279, but ok check accepts Default for row_index 0."""
    import math
    from harness import process_panel as pp, winutil, export_util
    from harness import mix_dialog_util as mdu
    import m8x_279_support_filament_combo as c279
    y, txt = c279.find_row_mid(session, matcher)
    print(f"{LOG} [{tag}] row y={y} txt={txt!r}")
    if y is None:
        return {"ok": False, "reason": "row not found"}
    rc = c279.row_controls(session, y)
    for c in rc:
        print(f"{LOG} [{tag}] ctl text={c['text']!r} cls={c['cls']!r} "
              f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']}")
    cands = [c for c in rc if c["cls"] == "wxWindowNR" and c["lx"] > 200
             and c["w"] <= 200 and c["h"] >= 16]
    if not cands:
        return {"ok": False, "reason": "no value control", "row": txt}
    ctl = min(cands, key=lambda z: z["w"] * z["h"])
    before_title = winutil.window_title(ctl["hwnd"])
    r = ctl["rect"]
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    popup = None
    for _ in range(2):
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.25)
        winutil.real_click_screen(cx, cy, hold_ms=120)
        time.sleep(1.0)
        for _ in range(8):
            popup = export_util.wait_popup(session.pid, timeout_s=0.5)
            if popup:
                break
        if popup:
            break
        rc2 = c279.row_controls(session, y)
        c2 = next((c for c in rc2 if c["cls"] == "wxWindowNR"
                   and c["lx"] > 200 and c["w"] <= 200), None)
        if c2:
            r = c2["rect"]
            cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    if not popup:
        return {"ok": False, "reason": "popup not open",
                "before": txt, "before_title": before_title}
    pr, ph = popup[2], popup[3]
    time.sleep(0.8)
    pw, phh = pr[2] - pr[0], pr[3] - pr[1]
    nrows = max(1, round(phh / 30))
    print(f"{LOG} [{tag}] popup size={pw}x{phh} nrows~{nrows} "
          f"choose={row_index}")
    if row_index >= nrows:
        mdu._send_keys([(0x1B, False), (0x1B, True)])
        time.sleep(0.5)
        return {"ok": False, "reason": "row_index out of range"}
    hx = pw // 2
    hy = 15 + 30 * row_index
    lp = ((hy & 0xFFFF) << 16) | (hx & 0xFFFF)
    winutil._send_msg(ph, 0x0201, 0x0001, lp)
    winutil._send_msg(ph, 0x0202, 0, lp)
    time.sleep(1.4)
    left = export_util.wait_popup(session.pid, timeout_s=0.2)
    if left:
        mdu._send_keys([(0x1B, False), (0x1B, True)])
        time.sleep(0.5)
    y2, txt2 = c279.find_row(session, matcher, reset=False)
    title2 = None
    if y2 is not None:
        rc3 = c279.row_controls(session, y2)
        c3 = next((c for c in rc3 if c["cls"] == "wxWindowNR"
                   and c["lx"] > 200 and c["w"] <= 200), None)
        if c3:
            title2 = winutil.window_title(c3["hwnd"])
    if row_index == 0:
        ok = bool(title2 and "default" in title2.lower())
    else:
        ok = bool(title2 and "default" not in title2.lower())
    print(f"{LOG} [{tag}] after y={y2} txt={txt2!r} "
          f"ctl_title={title2!r} ok={ok}")
    return {"ok": ok, "before": txt, "before_title": before_title,
            "after": txt2, "after_title": title2}


def main():
    import argparse
    import m7_common as m7
    import m8_common as m8
    import m8x_238_export_gcode_gate as c238
    import m8x_279_support_filament_combo as c279
    import probe_283_calib as c283
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session
    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g = Path(args.datadir).parent / "probe284_combo_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add={c279.add_autodesk(session)}")
        time.sleep(1.5)
        info = m7.object_info_text(session)
        print(f"{LOG} info={info[:120]!r}")
        slots = ensure_two(session)
        print(f"{LOG} slots={slots}")
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} advanced={pp.ensure_advanced(session, want=True)}")
        stab = pp.click_tab(session, "Support", "support")
        print(f"{LOG} support_tab={stab}")
        if not stab:
            return 1
        time.sleep(1.0)
        ok_en, b_en, a_en, etxt = c279.set_enable_support(session, True)
        print(f"{LOG} enable_support ok={ok_en} {b_en}->{a_en} row={etxt!r}")
        time.sleep(1.5)
        base_m = lambda t: ("raft base" in t) or \
            ("support/raft" in t and "base" in t)
        if_m = lambda t: ("raft interface" in t) or \
            ("support/raft" in t and "interface" in t)
        rb = select_support_row(session, base_m, 1, "base_1")
        print(f"{LOG} base={rb}")
        time.sleep(1.2)
        ri = select_support_row(session, if_m, 0, "iface_default")
        print(f"{LOG} iface={ri}")
        time.sleep(1.2)
        # inspect Multimaterial wipe tower filament row UI value
        mt = pp.click_tab(session, "Multimaterial", "tower")
        print(f"{LOG} mm_tab={mt}")
        time.sleep(1.0)
        try:
            wy, wtxt = c279.find_row_mid(session, lambda t: "wipe tower" in t)
            print(f"{LOG} wipe_tower_row y={wy} txt={wtxt!r}")
            if wy is not None:
                rc = c279.row_controls(session, wy)
                for c in rc:
                    print(f"{LOG} wipe_tower ctl cls={c['cls']!r} "
                          f"lx={c['lx']} text={c['text']!r} "
                          f"title={__import__('harness.winutil',
                                              fromlist=['window_title']).window_title(c['hwnd'])!r}")
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} wipe_tower row err {exc!r}")
        # slice combo
        if c283.slice_export(session, g, "combo"):
            txt = g.read_text(errors="replace")
            a = c279.parse_gcode(txt)
            print(f"{LOG} echo={ {k: a['echo'].get(k) for k in c279.KEYS} }")
            print(f"{LOG} type_tools={a['type_tool']}")
            print(f"{LOG} type_len={a['type_len']}")
            print(f"{LOG} used={a['used']} raw={a['used_raw']!r}")
            print(f"{LOG} tool_seq_n={len(a['tool_seq'])} "
                  f"post={len(a['post_tc'])} "
                  f"tools={sorted(set(t for _i, t in a['post_tc']))} "
                  f"wipe={a['wipe_start']}/{a['wipe_end']} "
                  f"cp_tc={a['cp_tc']} "
                  f"retract={a['retract_ok']} unretract={a['unretract_ok']}")
            print(f"{LOG} used_filaments={m8.used_filaments(g.read_bytes())}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
