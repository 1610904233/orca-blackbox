#!/usr/bin/env python3
# probe_285_calib2.py — paint 2nd color on Orca Stringhell so tool changes
# exist; enable Developer mode; set temperature variation -100 / preheat time
# 15 / preheat steps 2; inspect G-code temperature/ooze/preheat sequences.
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

LOG = "[p285b]"
KEYS = ("ooze_prevention", "standby_temperature_delta", "preheat_steps",
        "preheat_time", "preheat_delta_temperature", "idle_temperature",
        "single_extruder_multi_material", "filament_settings_id",
        "filament_type", "nozzle_temperature",
        "nozzle_temperature_initial_layer")


def dismiss_warning(session):
    from harness import mixing_util, winutil
    warn = mixing_util.wait_warning_dialog(session.pid, 0, timeout_s=1.5)
    if not warn:
        return False
    kids = list(mixing_util.children(warn))
    print(f"{LOG} warning dialog texts={[t for t, c, r, h in kids][:12]}")
    yes = None
    for t, c, r, h in kids:
        if t.strip().lower() == "yes":
            yes = (r, h)
            break
    if yes:
        r, h = yes
        cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.2)
        winutil.real_click_screen(cx, cy)
        time.sleep(1.2)
    else:
        mixing_util.dismiss_dialog(session.pid, warn)
        time.sleep(1.0)
    return True


def set_signed_float_row(session, matcher, value, tag):
    import m7_common as m7
    from harness import process_panel as pp, winutil
    from harness import mix_dialog_util as mdu
    y, txt = m7.find_row_mid(session, matcher) if hasattr(m7, "find_row_mid") else (None, "")
    if y is None:
        import probe_283_calib as c283
        y, txt = c283.find_row_mid(session, matcher)
    print(f"{LOG} {tag} row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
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
    # focus with real click loop
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    ok_focus = False
    for _ in range(4):
        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.3)
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.15)
        winutil.real_click_screen(cx, cy)
        time.sleep(0.5)
        if pp.focus_hwnd(h) == h:
            ok_focus = True
            break
    if not ok_focus:
        print(f"{LOG} {tag} focus failed")
        return False, old, None, txt
    mdu._send_keys([(mdu.VK_CONTROL, False), (mdu.VK_A, False),
                    (mdu.VK_A, True), (mdu.VK_CONTROL, True)])
    time.sleep(0.15)
    mdu._send_keys([(mdu.VK_DELETE, False), (mdu.VK_DELETE, True)])
    time.sleep(0.2)
    neg = value.startswith("-")
    body = value[1:] if neg else value
    # try direct WM_SETTEXT first (wx SpinCtrl text may filter typed '-')
    import ctypes
    u = ctypes.WinDLL("user32")
    u.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                               ctypes.c_void_p, ctypes.c_wchar_p]
    u.SendMessageW.restype = ctypes.c_longlong
    u.SendMessageW(h, 0x000C, None, value)
    time.sleep(0.35)
    pre = mdu.edit_value(h)
    print(f"{LOG} {tag} after WM_SETTEXT value={pre!r}")
    if pre.startswith(value):
        mdu._send_keys([(mdu.VK_RETURN, False), (mdu.VK_RETURN, True)])
        time.sleep(0.6)
        new = mdu.edit_value(h)
        print(f"{LOG} {tag} {old!r}->{new!r}")
        if new and new.startswith(value):
            return True, old, new, txt
    # fallback: click spin up/down arrows until target reached
    import probe_283_calib as c283
    rc = c283.row_controls(session, y)
    arrows = [c for c in rc if c["cls"] == "wxWindowNR"
              and 10 <= c["w"] <= 20 and 8 <= c["h"] <= 16]
    print(f"{LOG} {tag} arrows={[(c['lx'], c['ly'], c['rect']) for c in arrows]}")
    if arrows:
        arrows.sort(key=lambda c: c["ly"])
        target_f = float(value)
        cur = float(mdu.edit_value(h) or "nan") if mdu.edit_value(h) not in (None, "") else None
        if cur is not None:
            # pick direction: try first arrow
            for ai in (0, len(arrows) - 1):
                c = arrows[ai]
                r = c["rect"]
                cx2, cy2 = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
                winutil.user32.SetCursorPos(cx2, cy2)
                time.sleep(0.1)
                winutil.real_click_screen(cx2, cy2)
                time.sleep(0.25)
                nv = mdu.edit_value(h)
                print(f"{LOG} {tag} arrow{ai} click -> {nv!r}")
                try:
                    nvf = float(nv)
                except (TypeError, ValueError):
                    continue
                if (nvf > cur and target_f > cur) or (nvf < cur and target_f < cur):
                    cur = nvf
                    for _ in range(180):
                        if abs(cur - target_f) < 1e-6:
                            break
                        winutil.real_click_screen(cx2, cy2)
                        time.sleep(0.06)
                        try:
                            cur = float(mdu.edit_value(h))
                        except (TypeError, ValueError):
                            break
                    break
            print(f"{LOG} {tag} after arrow clicks value={mdu.edit_value(h)!r}")
            mdu._send_keys([(mdu.VK_RETURN, False), (mdu.VK_RETURN, True)])
            time.sleep(0.6)
    new = mdu.edit_value(h)
    print(f"{LOG} {tag} {old!r}->{new!r}")
    return bool(new and new.startswith(value)), old, new, txt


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
        if re.match(r"^M(104|109|104\.1)\b", s):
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
                temp_lines=temp_lines, used=used, used_raw=used_raw,
                lines=lines)


def report(tag, path):
    txt = path.read_text(errors="replace")
    a = parse(txt)
    post = [(i, t) for i, t in a["tool_seq"]
            if a["first_lc"] is not None and i > a["first_lc"]]
    print(f"{LOG} {tag} echo={a['echo']}")
    print(f"{LOG} {tag} used={a['used']} raw={a['used_raw']!r} "
          f"tool_seq={len(a['tool_seq'])} post={len(post)} "
          f"tools={sorted(set(t for _i,t in post))}")
    tl = a["temp_lines"]
    print(f"{LOG} {tag} temp_n={len(tl)}")
    print(f"{LOG} {tag} temp_counter="
          f"{Counter(s for _i,s,_t in tl).most_common(20)}")
    # print first 3 toolchange contexts with temps/comments
    lines = a["lines"]
    shown = 0
    for idx, t in post:
        if t == 0:
            continue
        shown += 1
        if shown > 2:
            break
        print(f"{LOG} {tag} --- toolchange to T{t} at line {idx} ---")
        lo = max(0, idx - 60)
        hi = min(len(lines), idx + 60)
        for j in range(lo, hi):
            s = lines[j].strip()
            if (s.startswith("T") or s.startswith("M104") or
                    s.startswith("M109") or "cooldown" in s or
                    "preheat" in s.lower() or "Change Tool" in s or
                    s.startswith("G4 ")):
                print(f"{LOG} {tag} {j}: {s[:140]}")
    # count standby / cooldown temps
    cool = [s for _i, s, _t in tl if "cooldown" in s.lower()]
    preheat = [s for _i, s, _t in tl if "preheat" in s.lower()
               or "M104.1" in s]
    print(f"{LOG} {tag} cooldown_lines={len(cool)} head={cool[:8]}")
    print(f"{LOG} {tag} preheat_lines={len(preheat)} head={preheat[:12]}")
    return a


def main():
    import argparse
    import m7_common as m7
    import m8x_193
    import probe_283_calib as c283
    import probe_283_combo as pc
    from harness import process_panel as pp, winutil
    from m3_common import add_common_args, boot_session
    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    w = Path(args.datadir).parent
    g0 = w / "probe285b_g0.gcode"
    g1 = w / "probe285b_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        # add model via known label
        import m8x_240_arrange_plate as c240
        menu = c240.open_plate_menu(session)
        ok = False
        if menu:
            sub = m7.click_menu_row(session, menu[0], menu[1],
                                    "Add Handy models", nested=True)
            if sub:
                _i, (sh, shm) = sub
                ok = m7.click_menu_row(session, sh, shm,
                                       "Orca String Hell") is not None
                m7.dismiss_menus(session)
        time.sleep(8.0)
        info = m7.object_info_text(session)
        print(f"{LOG} add={ok} info={info[:120]!r}")
        # remove filaments with foreground ensure
        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.5)
        for _ in range(4):
            ss = pc.slot_summary(session) if hasattr(pc, "slot_summary") else None
            break
        # local slot summary via m8
        import m8_common as m8
        def act_slots():
            out = []
            for s in m8.wait_slots(session, timeout_s=10.0):
                combo = s.get("combo")
                txt = m8.combo_text(combo[2]) if combo and combo[2] else None
                if txt:
                    out.append((s["slot"], txt))
            return out
        def remove_last_local():
            from harness import process_panel as pp2
            f = pp2.frect(session)
            y0 = None
            for t, c, r, h, lx, ly in pp2.kids(session):
                if c == "Static" and t.strip() == "Filaments" \
                        and winutil.user32.IsWindowVisible(h):
                    y0 = (r[1] + r[3]) / 2 - f[1]
                    break
            if y0 is None:
                print(f"{LOG} no Filaments header")
                return
            btns = []
            for t, c, r, h, lx, ly in pp2.kids(session):
                if c != "Button" or not winutil.user32.IsWindowVisible(h):
                    continue
                ww, hh = r[2] - r[0], r[3] - r[1]
                cy = (r[1] + r[3]) / 2 - f[1]
                if abs(cy - y0) <= 16 and 330 <= lx <= 420 \
                        and 10 <= ww <= 24 and 12 <= hh <= 30:
                    btns.append((lx, r, h))
            btns.sort()
            print(f"{LOG} remove btns={[(x, r) for x, r, _h in btns]} "
                  f"y0={y0}")
            if len(btns) < 2:
                return
            r = btns[1][1]
            cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
            winutil.force_set_foreground(session.hwnd)
            time.sleep(0.3)
            winutil.user32.SetCursorPos(cx, cy)
            time.sleep(0.3)
            winutil.real_click_screen(cx, cy, hold_ms=150)
            time.sleep(1.5)
        for _ in range(4):
            ss = act_slots()
            print(f"{LOG} slots now {ss}")
            if len(ss) <= 2:
                break
            remove_last_local()
            time.sleep(1.0)
            ss2 = act_slots()
            if len(ss2) >= len(ss):
                if dismiss_warning(session):
                    time.sleep(1.0)
                    ss2 = act_slots()
                else:
                    print(f"{LOG} no warning dialog after trash click")
            print(f"{LOG} slots after remove {ss2}")
        print(f"{LOG} final slots={act_slots()}")
        # paint second color via color painting serpentine
        pt = m7.select_object_strict(session)
        print(f"{LOG} selected={pt}")
        pal_ok, px = m8x_193.open_paint_gizmo(session) if pt else (False, None)
        print(f"{LOG} pal_ok={pal_ok}")
        if pal_ok:
            tiles = m8x_193.palette_tile_points(session)
            target = (174, 193, 0)
            best = None
            for tpt in tiles:
                col = m8x_193.region_rgb(session, tpt, r=3)
                d = m8x_193.rgb_dist(col, target) if col else 1e9
                print(f"{LOG} tile {tpt} col={col} d={d:.1f}")
                if best is None or d < best[1]:
                    best = (tpt, d)
            blob = m8x_193.blob_at(session, pt)
            print(f"{LOG} blob={blob} best={best}")
            if best:
                pc.paint_serpentine(session, blob, best[0])
            m8x_193.close_paint_gizmo(session, px)
            time.sleep(1.0)
        # baseline with painted 2 colors (default ooze settings)
        if c283.slice_export(session, g0, "baseline"):
            report("baseline", g0)
        # devmode to expose Preheat steps
        ok_dev = pc.enable_developer_mode(session)
        print(f"{LOG} devmode={ok_dev}")
        time.sleep(0.5)
        # temperature variation -150 -> -100
        ok_d, old_d, new_d, drow = set_signed_float_row(
            session, lambda t: "temperature variation" in t
            or "standby" in t, "-100", "standby_delta")
        print(f"{LOG} delta {old_d!r}->{new_d!r} ok={ok_d} row={drow!r}")
        time.sleep(1.0)
        ok_pt, old_pt, new_pt, prow = c283.set_float_row(
            session, lambda t: "preheat time" in t, "15", "preheat_time")
        print(f"{LOG} preheat_time {old_pt!r}->{new_pt!r} ok={ok_pt} "
              f"row={prow!r}")
        time.sleep(1.0)
        ok_ps, old_ps, new_ps, srow = c283.set_float_row(
            session, lambda t: "preheat steps" in t, "2", "preheat_steps")
        print(f"{LOG} preheat_steps {old_ps!r}->{new_ps!r} ok={ok_ps} "
              f"row={srow!r}")
        time.sleep(1.0)
        try:
            from harness.anchors import capture_bgr
            import cv2
            cv2.imwrite(str(HERE / "artifacts" / "p285b_ooze.png"),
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
