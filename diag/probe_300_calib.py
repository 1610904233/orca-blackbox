#!/usr/bin/env python3
# probe_300_calib.py — #300 calibration: 3DBenchy + support, inspect
# object context menu 'Subdivision mesh(...)' state, execute subdivision,
# compare object info triangles and support G-code before/after.
import re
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

LOG = "[p300]"


def analyze(path):
    txt = path.read_text(errors="replace")
    lines = txt.splitlines()
    echo = {}
    for raw in lines:
        m = re.match(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$", raw.strip())
        if m and m.group(1) not in echo:
            echo[m.group(1)] = m.group(2).strip()
    type_moves = Counter()
    type_len = Counter()
    cur = "?"
    x = y = None
    layers = 0
    for raw in lines:
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            layers += 1
            continue
        if s.startswith(";TYPE:"):
            cur = s[6:].strip()
            continue
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        rest = s[3:]
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        e = float(me.group(1)) if me else 0.0
        if e > 0 and nx is not None and ny is not None:
            import math
            type_moves[cur] += 1
            type_len[cur] += math.hypot(nx - x, ny - y) if x is not None else 0
        x, y = nx, ny
    support_len = sum(v for k, v in type_len.items()
                      if "support" in k.lower())
    return {"echo": {k: echo.get(k) for k in
                     ("enable_support", "support_type",
                      "support_threshold_angle", "print_settings_id")},
            "layers": layers, "type_moves": dict(type_moves),
            "type_len": {k: round(v, 1) for k, v in type_len.items()},
            "support_len": round(support_len, 1)}


def full_menu(session, pt):
    import m7_common as m7
    import m8x_152 as c152
    from harness import winutil
    sx, sy = m7.client(session, pt[0], pt[1])
    winutil.force_set_foreground(session.hwnd)
    time.sleep(0.3)
    winutil.user32.SetCursorPos(sx, sy)
    time.sleep(0.25)
    winutil.real_click_screen(sx, sy)
    time.sleep(0.5)
    winutil.real_right_click_screen(sx, sy)
    got = c152._poll_menu_at(session, sx, sy, timeout_s=4.0)
    if not got:
        print(f"{LOG} no object menu @{pt}")
        return None, []
    items = m7.list_menu(got[1])
    labels = [(i, l) for i, l in items]
    print(f"{LOG} object menu labels={labels}")
    return got, labels


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_277_support_enable_basic_combo as c277
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp, mixing_util
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args(); args.model = None
    out_dir = Path(args.datadir).parent
    g0 = out_dir / "probe300_g0.gcode"
    g1 = out_dir / "probe300_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        ok_b = c290.add_benchy(session)
        print(f"{LOG} add_benchy={ok_b}")
        if not ok_b:
            return 0
        time.sleep(2.0)
        info0 = m7.object_info_text(session)
        print(f"{LOG} info0={info0[:200]!r}")
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.2)
        print(f"{LOG} scope global={c286.click_scope(session, 'Global')}")
        time.sleep(1.0)
        print(f"{LOG} adv={pp.ensure_advanced(session, want=True)}")
        stab = pp.click_tab(session, "Support", "support")
        print(f"{LOG} support tab={stab}")
        ok_en, b_en, a_en, etxt = c277.set_enable_support(session, True)
        print(f"{LOG} enable_support={ok_en} {b_en}->{a_en} row={etxt!r}")
        sliced0 = c290.slice_export(session, g0, "baseline")
        a0 = analyze(g0) if g0.exists() else None
        print(f"{LOG} baseline slice={sliced0} echo={a0['echo'] if a0 else None} "
              f"support_len={a0['support_len'] if a0 else None} "
              f"type_moves={a0['type_moves'] if a0 else None}")

        print(f"{LOG} prepare2={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        pt = m7.select_object_strict(session)
        print(f"{LOG} selected pt={pt} info={m7.object_info_text(session)[:160]!r}")
        if not pt:
            return 0
        got, labels = full_menu(session, pt)
        hit = next((l for l in labels if "subdiv" in l[1].lower()), None)
        print(f"{LOG} subdiv hit={hit}")
        if hit and got:
            idx = m7.click_menu_row(session, got[0], got[1], "Subdivision")
            print(f"{LOG} clicked subdiv idx={idx}")
            time.sleep(2.0)
            tops = [(c, t, r) for c, t, r, h in mixing_util.toplevel(session.pid)
                    if h != session.hwnd]
            print(f"{LOG} after subdiv toplevels={tops}")
            # if dialog appeared dump kids and try Enter/OK
            for c, t, r, h in mixing_util.toplevel(session.pid):
                if h != session.hwnd and c == "#32770":
                    from harness import export_util
                    kids = [(k.strip(), rr) for k, rr, _ch in
                            export_util._children_texts(h) if k.strip()]
                    print(f"{LOG} dialog {t!r} kids={kids}")
                    winutil = __import__("harness.winutil", fromlist=["winutil"])
                    for k, rr in kids:
                        if k.strip().lower() in ("ok", "yes", "apply", "confirm"):
                            cx, cy = (rr[0]+rr[2])//2, (rr[1]+rr[3])//2
                            winutil.user32.SetCursorPos(cx, cy)
                            time.sleep(0.2)
                            winutil.real_click_screen(cx, cy)
                            time.sleep(1.0)
                            print(f"{LOG} clicked dialog {k!r}")
                            break
            time.sleep(3.0)
        info1 = m7.object_info_text(session)
        print(f"{LOG} info1={info1[:200]!r}")
        sliced1 = c290.slice_export(session, g1, "after")
        a1 = analyze(g1) if g1.exists() else None
        print(f"{LOG} after slice={sliced1} echo={a1['echo'] if a1 else None} "
              f"support_len={a1['support_len'] if a1 else None} "
              f"type_moves={a1['type_moves'] if a1 else None}")
        if a0 and a1:
            diffs = {k: (a0["type_len"].get(k, 0), a1["type_len"].get(k, 0))
                     for k in sorted(set(a0["type_len"]) | set(a1["type_len"]))
                     if abs(a0["type_len"].get(k, 0) - a1["type_len"].get(k, 0)) > 1.0}
            print(f"{LOG} type_len diffs >1mm={diffs}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
