#!/usr/bin/env python3
# probe_284_calib2.py — test 1-based mapping:
# support_filament=2 (2 PLA -> T1), support_interface_filament=1 (1 PLA -> T0),
# wipe_tower_filament default 0 vs forced 1; inspect Prime tower tool usage.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p284b]"


def select_combo_row2(session, matcher, row_index, tag):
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
              f"lx={c['lx']} w={c['w']} h={c['h']} "
              f"title={winutil.window_title(c['hwnd'])!r}")
    cands = [c for c in rc if c["cls"] == "wxWindowNR" and c["lx"] > 200
             and 40 <= c["w"] <= 200 and c["h"] >= 16]
    if not cands:
        return {"ok": False, "reason": "no combo ctl"}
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
    if not popup:
        return {"ok": False, "reason": "no popup"}
    pr, ph = popup[2], popup[3]
    time.sleep(0.8)
    pw, phh = pr[2] - pr[0], pr[3] - pr[1]
    nrows = max(1, round(phh / 30))
    print(f"{LOG} [{tag}] popup={popup[:3]} nrows={nrows} "
          f"choose={row_index}")
    if row_index >= nrows:
        mdu._send_keys([(0x1B, False), (0x1B, True)])
        return {"ok": False}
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
                   and c["lx"] > 200 and 40 <= c["w"] <= 200), None)
        if c3:
            title2 = winutil.window_title(c3["hwnd"])
    print(f"{LOG} [{tag}] before={before_title!r} after={title2!r} "
          f"txt2={txt2!r}")
    return {"ok": True, "before_title": before_title,
            "after_title": title2, "after": txt2}


def report(tag, path, c279):
    txt = path.read_text(errors="replace")
    a = c279.parse_gcode(txt)
    print(f"{LOG} {tag} echo="
          f"{ {k: a['echo'].get(k) for k in c279.KEYS} }")
    # also grab wipe_tower_filament separately
    import re
    m = re.search(r"^;\s*wipe_tower_filament\s*=\s*(.*)$", txt, re.M)
    print(f"{LOG} {tag} wipe_tower_filament={m.group(1) if m else None!r}")
    print(f"{LOG} {tag} type_tools={a['type_tool']}")
    print(f"{LOG} {tag} used={a['used']} tool_seq_n={len(a['tool_seq'])} "
          f"post={len(a['post_tc'])} "
          f"tools={sorted(set(t for _i, t in a['post_tc']))} "
          f"wipe={a['wipe_start']}/{a['wipe_end']} cp_tc={a['cp_tc']} "
          f"retract={a['retract_ok']}/{len(a['post_tc'])} "
          f"unretract={a['unretract_ok']}/{len(a['post_tc'])}")
    # inspect Prime tower tool use by block section (wall vs purge)
    cur_type = ""; cur_tool = None; sec = ""; x = y = None
    tower = {}
    for raw in txt.splitlines():
        s = raw.strip()
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            sec = ""
            continue
        mt = re.match(r"^T(\d+)\b", s)
        if mt:
            cur_tool = int(mt.group(1))
            continue
        if cur_type == "Prime tower":
            if s.startswith("; CP TOOLCHANGE WIPE"):
                sec = "purge"; continue
            if s.startswith("; WIPE_TOWER_START"):
                sec = "wall"; continue
            if s.startswith("; WIPE_TOWER_END"):
                sec = "done"; continue
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        rest = s[3:]
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        l = (abs(nx - x) + abs(ny - y)) if x is not None else 0
        e = float(me.group(1)) if me else 0
        if e > 0 and l > 1e-6 and cur_type == "Prime tower" and sec:
            key = (sec, cur_tool)
            tower[key] = tower.get(key, 0.0) + l
        x, y = nx, ny
    print(f"{LOG} {tag} tower_sec_tool_len="
          f"{ {str(k): round(v, 1) for k, v in sorted(tower.items())} }")


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_279_support_filament_combo as c279
    import probe_283_calib as c283
    import probe_284_calib as p284
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session
    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    w = Path(args.datadir).parent
    g1 = w / "probe284b_combo_g1.gcode"
    g2 = w / "probe284b_combo_g2.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add={c279.add_autodesk(session)}")
        time.sleep(1.5)
        info = m7.object_info_text(session)
        print(f"{LOG} info={info[:100]!r}")
        print(f"{LOG} slots={p284.ensure_two(session)}")
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        pp.ensure_advanced(session, want=True)
        print(f"{LOG} support_tab={pp.click_tab(session, 'Support', 'support')}")
        time.sleep(1.0)
        ok_en, b_en, a_en, etxt = c279.set_enable_support(session, True)
        print(f"{LOG} enable_support ok={ok_en} {b_en}->{a_en} row={etxt!r}")
        time.sleep(1.5)
        base_m = lambda t: ("raft base" in t) or \
            ("support/raft" in t and "base" in t)
        if_m = lambda t: ("raft interface" in t) or \
            ("support/raft" in t and "interface" in t)
        rb = p284.select_support_row(session, base_m, 2, "base_2")
        print(f"{LOG} base={rb}")
        time.sleep(1.2)
        ri = p284.select_support_row(session, if_m, 1, "iface_1")
        print(f"{LOG} iface={ri}")
        time.sleep(1.2)
        if c283.slice_export(session, g1, "combo1"):
            report("combo1", g1, c279)
        # now set wipe tower filament combo to row 1 (1 PLA)
        mt = pp.click_tab(session, "Multimaterial", "tower")
        print(f"{LOG} mm_tab={mt}")
        time.sleep(1.0)
        wt_m = lambda t: (t.strip().lower().startswith("wipe tower")
                          and "purge" not in t.lower()
                          and "width" not in t.lower()
                          and "brim" not in t.lower()
                          and "wall" not in t.lower())
        rw = select_combo_row2(session, wt_m, 1, "wipe_tower_1")
        print(f"{LOG} wipe_tower={rw}")
        time.sleep(1.0)
        if c283.slice_export(session, g2, "combo2"):
            report("combo2", g2, c279)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
