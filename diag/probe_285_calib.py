#!/usr/bin/env python3
# probe_285_calib.py — #285 ooze prevention calibration:
# discover Orca Stringhell handy model label, baseline vs ooze_prevention=1 /
# standby_temperature_delta=-100 / preheat_steps=2 / preheat_time=15.
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p285]"
KEYS = ("ooze_prevention", "standby_temperature_delta", "preheat_steps",
        "preheat_time", "preheat_delta_temperature", "enable_support",
        "enable_prime_tower", "filament_settings_id", "filament_type",
        "print_settings_id", "layer_height", "nozzle_temperature",
        "nozzle_temperature_initial_layer", "temperature_vitrification")


def add_stringhell(session):
    import m7_common as m7
    import m8x_240_arrange_plate as c240
    menu = c240.open_plate_menu(session)
    if not menu:
        return False, []
    sub = m7.click_menu_row(session, menu[0], menu[1], "Add Handy models",
                            nested=True)
    if not sub:
        m7.dismiss_menus(session)
        return False, []
    _idx, (shwnd, shmenu) = sub
    rows = m7.list_menu(shmenu)
    print(f"{LOG} handy_rows={rows}")
    label = None
    for _i, lbl in rows:
        low = lbl.lower()
        if "string" in low or "stringhell" in low or "拉丝" in lbl:
            label = lbl
            break
    if label is None:
        m7.dismiss_menus(session)
        return False, rows
    ok = m7.click_menu_row(session, shwnd, shmenu, label) is not None
    m7.dismiss_menus(session)
    time.sleep(8.0)
    return ok, rows


def slot_summary(session):
    import m8_common as m8
    slots = m8.wait_slots(session, timeout_s=10.0)
    out = []
    for s in slots:
        combo = s.get("combo")
        txt = m8.combo_text(combo[2]) if combo and combo[2] else None
        out.append((s["slot"], txt))
    return out


def remove_last_filament(session):
    from harness import process_panel as pp, winutil
    before = slot_summary(session)
    f = pp.frect(session)
    y0 = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c == "Static" and t.strip() == "Filaments" \
                and winutil.user32.IsWindowVisible(h):
            y0 = (r[1] + r[3]) / 2 - f[1]
            break
    if y0 is None:
        return before
    btns = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "Button" or not winutil.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        cy = (r[1] + r[3]) / 2 - f[1]
        if abs(cy - y0) <= 16 and 330 <= lx <= 420 \
                and 10 <= w <= 24 and 12 <= hh <= 30:
            btns.append((lx, r, h))
    btns.sort()
    if len(btns) < 2:
        return before
    r = btns[1][1]
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.2)
    winutil.real_click_screen(cx, cy, hold_ms=120)
    time.sleep(1.3)
    after = slot_summary(session)
    print(f"{LOG} remove_last_filament {len(before)}->{len(after)} "
          f"slots={after}")
    return after


def ensure_two_filaments(session):
    slots = slot_summary(session)
    for _ in range(4):
        active = [s for s in slots if s[1]]
        if len(active) <= 2:
            break
        slots = remove_last_filament(session)
    return [s for s in slots if s[1]]


def parse(txt):
    echo_all = {}
    for raw in txt.splitlines():
        s = raw.strip()
        m = re.match(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$", s)
        if m and m.group(1) not in echo_all:
            echo_all[m.group(1)] = m.group(2).strip()
    echo = {k: echo_all.get(k) for k in KEYS}
    lines = txt.splitlines()
    cur_tool = None
    first_lc = None
    tool_seq = []
    temp_lines = []
    for i, raw in enumerate(lines):
        s = raw.strip()
        if first_lc is None and s == ";LAYER_CHANGE":
            first_lc = i
        mt = re.match(r"^T(\d+)\b", s)
        if mt:
            cur_tool = int(mt.group(1))
            tool_seq.append((i, cur_tool))
            continue
        if re.match(r"^M(104|109)\b", s):
            temp_lines.append((i, s, cur_tool))
    used_raw = None
    m = re.search(r"^;\s*filament used \[g\]\s*=\s*(.*)$", txt, re.M)
    if m:
        used_raw = m.group(1).strip()
    used = None
    if used_raw:
        vals = [float(v) for v in re.split(r"[, ]+", used_raw) if v]
        used = [i + 1 for i, v in enumerate(vals) if v > 0]
    return dict(echo=echo, tool_seq=tool_seq, first_lc=first_lc,
                temp_lines=temp_lines, used=used, used_raw=used_raw)


def report(tag, path):
    txt = path.read_text(errors="replace")
    a = parse(txt)
    print(f"{LOG} {tag} echo={a['echo']}")
    print(f"{LOG} {tag} used={a['used']} raw={a['used_raw']!r} "
          f"tool_seq={len(a['tool_seq'])} "
          f"post={len([1 for i,t in a['tool_seq'] if a['first_lc'] is not None and i>a['first_lc']])}")
    print(f"{LOG} {tag} tool_head={a['tool_seq'][:8]}")
    tl = a["temp_lines"]
    print(f"{LOG} {tag} temp_n={len(tl)} "
          f"vals={Counter(s for _i,s,_t in tl).most_common(12)}")
    print(f"{LOG} {tag} temp_head={tl[:20]}")
    return a


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import probe_283_calib as c283
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session
    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    w = Path(args.datadir).parent
    g0 = w / "probe285_g0.gcode"
    g1 = w / "probe285_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        ok, rows = add_stringhell(session)
        info = m7.object_info_text(session)
        print(f"{LOG} add ok={ok} info={info[:140]!r}")
        slots = ensure_two_filaments(session)
        print(f"{LOG} slots={slots}")
        if not ok:
            return 1
        if c283.slice_export(session, g0, "baseline"):
            report("baseline", g0)
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} advanced={pp.ensure_advanced(session, want=True)}")
        print(f"{LOG} mm_tab={pp.click_tab(session, 'Multimaterial', 'tower')}")
        time.sleep(1.0)
        # dump rows matching ooze/preheat/temp
        for tag, matcher in (
                ("ooze_enable", lambda t: "ooze" in t or
                 (t.strip().lower() == "enable")),
                ("temperature_variation", lambda t: "temperature variation" in t
                 or "standby" in t),
                ("preheat_steps", lambda t: "preheat steps" in t),
                ("preheat_time", lambda t: "preheat time" in t),
                ("preheat_delta", lambda t: "preheat delta" in t),
        ):
            y, txt = c283.find_row_mid(session, matcher)
            print(f"{LOG} row {tag} y={y} txt={txt!r}")
        # set enable ooze true (check existing state)
        ok_en, b_en, a_en, etxt = c283.set_checkbox(
            session, lambda t: "ooze" in t or t.strip().lower() == "enable",
            True, "ooze")
        print(f"{LOG} ooze enable ok={ok_en} {b_en}->{a_en} row={etxt!r}")
        time.sleep(1.0)
        ok_d, od, nd, dtxt = c283.set_float_row(
            session, lambda t: "temperature variation" in t
            or "standby" in t, "-100", "standby_delta")
        print(f"{LOG} standby {od!r}->{nd!r} ok={ok_d} row={dtxt!r}")
        time.sleep(1.0)
        ok_ps, ops, nps, pstxt = c283.set_float_row(
            session, lambda t: "preheat steps" in t, "2", "preheat_steps")
        print(f"{LOG} preheat_steps {ops!r}->{nps!r} ok={ok_ps} "
              f"row={pstxt!r}")
        time.sleep(1.0)
        ok_pt, opt, npt, pttxt = c283.set_float_row(
            session, lambda t: "preheat time" in t, "15", "preheat_time")
        print(f"{LOG} preheat_time {opt!r}->{npt!r} ok={ok_pt} "
              f"row={pttxt!r}")
        time.sleep(1.0)
        try:
            from harness.anchors import capture_bgr
            import cv2
            cv2.imwrite(str(HERE / "artifacts" / "p285_ooze.png"),
                        capture_bgr(session))
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} shot err {exc!r}")
        if c283.slice_export(session, g1, "combo"):
            report("combo", g1)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
