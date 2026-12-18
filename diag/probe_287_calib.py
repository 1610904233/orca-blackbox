#!/usr/bin/env python3
# probe_287_calib.py — #287 标定：interface_shells=2 + support_filament=1 +
# support_interface_filament=0 on Autodesk FDM Test with 2 filaments.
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

LOG = "[p287]"
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")
KEYS = ("enable_support", "support_filament", "support_interface_filament",
        "interface_shells", "support_interface_top_layers",
        "support_interface_pattern", "support_interface_spacing",
        "support_interface_loop_pattern", "support_type", "support_style",
        "support_interface_speed", "support_line_width",
        "support_interface_line_width", "enable_prime_tower",
        "prime_tower_width", "prime_volume", "filament_type",
        "different_settings_to_system")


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
    used_raw = None
    m = re.search(r"^;\s*filament used \[g\]\s*=\s*(.*)$", txt, re.M)
    if m:
        used_raw = m.group(1).strip()
    used = None
    if used_raw:
        vals = [float(v) for v in re.split(r"[, ]+", used_raw) if v]
        used = [i + 1 for i, v in enumerate(vals) if v > 0]
    first_lc = None
    tool_seq = []
    type_tool = defaultdict(lambda: defaultdict(float))
    # support interface path stats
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
                itf_layers[cur_layer_key]  # touch
            continue
        if s == "; WIPE_TOWER_START":
            finalize_path()
            continue
        if s in (";WIPE_START", ";WIPE_END") or s.startswith(";WIPE"):
            if cur_type == "Support interface" and cur_layer_key:
                if s == ";WIPE_START":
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


def scan_rows_keywords(session, tag, keys=("shell", "interface")):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        print(f"{LOG} scan[{tag}] no viewport")
        return
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    f = pp.frect(session)
    seen = set()
    for i in range(14):
        for y, t in __import__(
                "m8x_279_support_filament_combo",
                fromlist=["rows_now"]).rows_now(session):
            tl = t.lower()
            if any(k in tl for k in keys) and (y, t) not in seen:
                seen.add((y, t))
                print(f"{LOG} scan[{tag}][{i}] y={y} {t!r}")
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        vp = pp.options_viewport(session)
        if not vp:
            break
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.28)


def set_float_row(session, matcher, value, tag):
    from harness import process_panel as pp, mix_dialog_util as mdu
    import m8x_279_support_filament_combo as c279
    y, txt = c279.find_row_mid(session, matcher)
    print(f"{LOG} {tag} row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    rc = c279.row_controls(session, y)
    for c in rc:
        print(f"{LOG} {tag} ctl text={c['text']!r} cls={c['cls']!r} "
              f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']} "
              f"hwnd=0x{c['hwnd']:x}")
    hit = pp.option_edit_at(session, y)
    if not hit:
        for dy in (10, -10, 14, -14, 20, -20):
            hit = pp.option_edit_at(session, y + dy)
            if hit:
                break
    if not hit:
        return False, None, None, txt
    r, h = hit
    old = mdu.edit_value(h)
    if old is not None and old.strip() == str(value):
        print(f"{LOG} {tag} already {old!r}")
        return True, old, old, txt
    new = pp.real_edit_set(session, r, h, str(value))
    pp.neutralize_focus(session)
    print(f"{LOG} {tag} {old!r}->{new!r}")
    return bool(new and new.strip() == str(value)), old, new, txt


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_279_support_filament_combo as c279
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g1 = Path(args.datadir).parent / "probe287_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        ok_model = c279.add_autodesk(session)
        info = m7.object_info_text(session)
        print(f"{LOG} add_autodesk={ok_model} info={info[:90]!r}")
        slots = c279.ensure_two_filaments(session)
        print(f"{LOG} slots={slots}")
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} advanced={pp.ensure_advanced(session, want=True)}")
        print(f"{LOG} tab_support={pp.click_tab(session, 'Support', 'support')}")
        time.sleep(1.0)
        ok_en, b_en, a_en, txt_en = c279.set_enable_support(session, True)
        print(f"{LOG} enable_support ok={ok_en} b={b_en} a={a_en} row={txt_en!r}")
        time.sleep(1.5)
        # scan for interface shells row
        scan_rows_keywords(session, "support")
        shell_matcher = lambda t: ("interface shell" in t
                                   or ("shell" in t
                                       and "top/bottom" not in t
                                       and "vertical" not in t
                                       and "wall" not in t))
        ysh, txtsh = c279.find_row(session, shell_matcher, max_down=40)
        print(f"{LOG} shell row y={ysh} txt={txtsh!r}")
        ok_sh = False
        sh_old = sh_new = None
        if ysh is not None:
            ok_sh, sh_old, sh_new, _ = set_float_row(
                session, shell_matcher, "2", "interface_shells")
        print(f"{LOG} interface_shells ok={ok_sh} {sh_old!r}->{sh_new!r}")
        base_matcher = lambda t: ("raft base" in t) or \
            ("support/raft" in t and "base" in t)
        iface_matcher = lambda t: ("raft interface" in t) or \
            ("support/raft" in t and "interface" in t)
        r_base = c279.select_support_filament_row(
            session, base_matcher, 1, "base")
        print(f"{LOG} base result={r_base}")
        time.sleep(1.0)
        r_iface = c279.select_support_filament_row(
            session, iface_matcher, 0, "iface")
        print(f"{LOG} iface result={r_iface}")
        time.sleep(1.5)
        sliced = c279.slice_export(session, g1, "combo")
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
            for k in sorted(itf.keys())[:8]:
                st = itf[k]
                print(f"{LOG} itf layer={k} moves={st['moves']} "
                      f"paths={st['paths']} closed={st['closed']} "
                      f"wipe={st['wipe']} len={st['len']:.1f} "
                      f"lens={st['lens'][:10]}")
            tot_moves = sum(s["moves"] for s in itf.values())
            tot_paths = sum(s["paths"] for s in itf.values())
            tot_closed = sum(s["closed"] for s in itf.values())
            print(f"{LOG} itf totals moves={tot_moves} paths={tot_paths} "
                  f"closed={tot_closed} "
                  f"layers_closed={sum(1 for s in itf.values() if s['closed'])}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
