#!/usr/bin/env python3
# probe_287_calib4.py — Multimaterial > Advanced: inspect/set Interface shells;
# set support_filament=1 + support_interface_filament=0; slice & inspect.
import math
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p287d]"
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")
KEYS = ("enable_support", "support_filament", "support_interface_filament",
        "interface_shells", "support_interface_top_layers",
        "support_interface_pattern", "support_interface_spacing",
        "support_type", "support_style", "support_interface_speed",
        "enable_prime_tower", "prime_tower_width", "prime_volume",
        "filament_type", "different_settings_to_system")


def parse_gcode_287(txt):
    echo_all = {}
    for raw in txt.splitlines():
        m = ECHO_RE.match(raw.strip())
        if m and m.group(1) not in echo_all:
            echo_all[m.group(1)] = m.group(2).strip()
    echo = {k: echo_all.get(k) for k in KEYS}
    lines = txt.splitlines()
    cur_type = "Unknown"
    cur_tool = None
    cur_layer = -1
    cur_z = None
    x = y = None
    m = re.search(r"^;\s*filament used \[g\]\s*=\s*(.*)$", txt, re.M)
    used_raw = m.group(1).strip() if m else None
    used = None
    if used_raw:
        vals = [float(v) for v in re.split(r"[, ]+", used_raw) if v]
        used = [i + 1 for i, v in enumerate(vals) if v > 0]
    first_lc = None
    tool_seq = []
    type_tool = defaultdict(lambda: defaultdict(float))
    itf_layers = defaultdict(lambda: {
        "moves": 0, "paths": 0, "closed": 0, "wipe": 0,
        "len": 0.0, "lens": []})
    cur_path = None
    cur_path_len = 0.0
    cur_layer_key = None

    def finalize_path():
        nonlocal cur_path, cur_path_len
        if cur_path and cur_layer_key is not None:
            st = itf_layers[cur_layer_key]
            st["paths"] += 1
            st["lens"].append(round(cur_path_len, 1))
            if (abs(cur_path[0][0] - cur_path[-1][0]) < 0.8
                    and abs(cur_path[0][1] - cur_path[-1][1]) < 0.8
                    and cur_path_len > 5.0):
                st["closed"] += 1
        cur_path = None
        cur_path_len = 0.0

    for i, raw in enumerate(lines):
        s = raw.strip()
        if first_lc is None and s == ";LAYER_CHANGE":
            first_lc = i
        if s == ";LAYER_CHANGE":
            finalize_path()
            cur_layer += 1
            cur_layer_key = None
            continue
        if s.startswith(";Z:"):
            try:
                cur_z = float(s[3:].strip())
            except ValueError:
                pass
            continue
        if s.startswith(";TYPE:"):
            finalize_path()
            cur_type = s[6:].strip()
            if cur_type == "Support interface":
                cur_layer_key = (cur_layer, round(cur_z or -1, 3))
                itf_layers[cur_layer_key]
            continue
        if s == "; WIPE_TOWER_START":
            finalize_path()
            continue
        if s.startswith(";WIPE"):
            if cur_type == "Support interface" and cur_layer_key \
                    and s == ";WIPE_START":
                itf_layers[cur_layer_key]["wipe"] += 1
            finalize_path()
            continue
        mt = re.match(r"^T(\d+)\b", s)
        if mt:
            cur_tool = int(mt.group(1))
            tool_seq.append((i, cur_tool))
            finalize_path()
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
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y) \
            if x is not None and y is not None else 0.0
        if e > 0 and l > 1e-6:
            kt = cur_tool if cur_tool is not None else -1
            type_tool[cur_type][kt] += l
            if cur_type == "Support interface" and cur_layer_key:
                st = itf_layers[cur_layer_key]
                st["moves"] += 1
                st["len"] += l
                if cur_path is None:
                    cur_path = [(nx, ny)]
                else:
                    cur_path.append((nx, ny))
                cur_path_len += l
        elif e <= 0 or s.startswith("G0 "):
            if cur_type == "Support interface" and cur_layer_key:
                finalize_path()
            elif s.startswith("G0 "):
                finalize_path()
        x, y = nx, ny
    finalize_path()
    post_tc = [(idx, t) for idx, t in tool_seq
               if first_lc is not None and idx > first_lc]
    return dict(echo=echo, used=used, used_raw=used_raw,
                type_tool={k: dict(v) for k, v in type_tool.items()},
                tool_seq=tool_seq, post_tc=post_tc,
                itf_layers={k: dict(v) for k, v in itf_layers.items()})


def click_advanced(session):
    from harness import process_panel as pp, winutil
    sw = pp.advanced_switch(session)
    print(f"{LOG} advanced switch={sw}")
    if not sw:
        return False
    r = sw[0]
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.2)
    winutil.real_click_screen(cx, cy)
    time.sleep(1.5)
    print(f"{LOG} advanced clicked @({cx},{cy}) on={pp.advanced_on(session)}")
    return True


def set_interface_shells(session):
    import m8x_279_support_filament_combo as c279
    from harness import process_panel as pp
    m = lambda t: "interface shell" in t.lower()
    y, txt = c279.find_row(session, m, max_down=35)
    print(f"{LOG} shells find_row y={y} txt={txt!r}")
    if y is None:
        return {"ok": False, "reason": "row not found"}
    y2, txt2 = c279.find_row_mid(session, m, target_y=850)
    print(f"{LOG} shells mid y={y2} txt={txt2!r}")
    if y2 is None:
        return {"ok": False, "reason": "row not mid"}
    rc = c279.row_controls(session, y2)
    for c in rc:
        print(f"{LOG} shells ctl text={c['text']!r} cls={c['cls']!r} "
              f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']} "
              f"hwnd=0x{c['hwnd']:x}")
    edit = pp.option_edit_at(session, y2)
    print(f"{LOG} shells option_edit_at={edit}")
    cbs = pp.row_checkboxes(session, y2)
    print(f"{LOG} shells row_checkboxes={cbs}")
    if edit:
        r, h = edit
        import mix_dialog_util as mdu
        old = mdu.edit_value(h)
        new = pp.real_edit_set(session, r, h, "2")
        pp.neutralize_focus(session)
        print(f"{LOG} shells edit {old!r}->{new!r}")
        return {"ok": bool(new and new.strip() == "2"), "kind": "edit",
                "old": old, "new": new}
    if cbs:
        r, h = cbs[0]
        before = pp.checked_state(session, r)
        state = before > pp.CHECKED_FRACTION
        if not state:
            pp.real_click(r)
            time.sleep(1.2)
        after = pp.checked_state(session, r)
        print(f"{LOG} shells checkbox {before:.2f}->{after:.2f} "
              f"state={after > pp.CHECKED_FRACTION}")
        return {"ok": True, "kind": "checkbox", "before": before,
                "after": after}
    return {"ok": False, "reason": "neither edit nor checkbox"}


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_279_support_filament_combo as c279
    import m8x_286_flush_destination_combo as c286
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g1 = Path(args.datadir).parent / "probe287_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        c279.add_autodesk(session)
        c279.ensure_two_filaments(session)
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        click_advanced(session)
        print(f"{LOG} tab mm={pp.click_tab(session, 'Multimaterial', 'tower')}")
        time.sleep(1.0)
        sh = set_interface_shells(session)
        print(f"{LOG} shells result={sh}")
        print(f"{LOG} tab support={pp.click_tab(session, 'Support', 'support')}")
        time.sleep(1.0)
        ok_en, b_en, a_en, txt_en = c279.set_enable_support(session, True)
        print(f"{LOG} enable_support ok={ok_en} {b_en}->{a_en}")
        time.sleep(1.5)
        base_matcher = lambda t: ("raft base" in t) or \
            ("support/raft" in t and "base" in t)
        iface_matcher = lambda t: ("raft interface" in t) or \
            ("support/raft" in t and "interface" in t)
        rb = c279.select_support_filament_row(
            session, base_matcher, 1, "base")
        print(f"{LOG} base result={rb}")
        time.sleep(1.0)
        ri = c279.select_support_filament_row(
            session, iface_matcher, 0, "iface")
        print(f"{LOG} iface result={ri}")
        time.sleep(1.5)
        sliced = c286.slice_export(session, g1, "combo")
        print(f"{LOG} combo slice={sliced} size={g1.stat().st_size if g1.exists() else 0}")
        if g1.exists():
            a = parse_gcode_287(g1.read_text(errors="replace"))
            print(f"{LOG} combo echo={a['echo']}")
            print(f"{LOG} combo used={a['used']} raw={a['used_raw']!r} "
                  f"post_tc={len(a['post_tc'])}")
            print(f"{LOG} combo type_tool="
                  f"{ {k: {str(t): round(v,1) for t,v in sorted(d.items())} for k,d in sorted(a['type_tool'].items())} }")
            itf = a["itf_layers"]
            print(f"{LOG} itf layers={len(itf)}")
            for k in sorted(itf.keys())[:6]:
                st = itf[k]
                print(f"{LOG} itf layer={k} moves={st['moves']} "
                      f"paths={st['paths']} closed={st['closed']} "
                      f"wipe={st['wipe']} len={st['len']:.1f} "
                      f"lens={st['lens'][:8]}")
            for k in sorted(itf.keys())[-3:]:
                st = itf[k]
                print(f"{LOG} itf tail layer={k} moves={st['moves']} "
                      f"paths={st['paths']} closed={st['closed']} "
                      f"wipe={st['wipe']} len={st['len']:.1f} "
                      f"lens={st['lens'][:8]}")
            print(f"{LOG} itf totals moves={sum(s['moves'] for s in itf.values())} "
                  f"paths={sum(s['paths'] for s in itf.values())} "
                  f"closed={sum(s['closed'] for s in itf.values())} "
                  f"layers_closed={sum(1 for s in itf.values() if s['closed'])}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
