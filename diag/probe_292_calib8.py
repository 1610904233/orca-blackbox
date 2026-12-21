#!/usr/bin/env python3
# probe_292_calib8.py — set radius=20 and height_to_rod=30 via direct
# message-level edit focus; legal by-object slice; then move close and
# verify collision toast + disabled Slice.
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

LOG = "[p292h]"


def parse_gcode(path):
    txt = path.read_text(errors="replace")
    echo = {}
    for raw in txt.splitlines():
        m = re.match(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$", raw.strip())
        if m and m.group(1) not in echo:
            echo[m.group(1)] = m.group(2).strip()
    print(f"{LOG} echo ps={echo.get('print_sequence')!r} "
          f"radius={echo.get('extruder_clearance_radius')!r} "
          f"height_rod={echo.get('extruder_clearance_height_to_rod')!r} "
          f"height_lid={echo.get('extruder_clearance_height_to_lid')!r} "
          f"dist_rod={echo.get('extruder_clearance_dist_to_rod')!r}")
    lines = txt.splitlines()
    cur_obj = "?"
    layer = -1
    layer_objs = defaultdict(list)
    objs = {}
    x = y = None
    for raw in lines:
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            layer += 1
            continue
        m = re.search(r"EXCLUDE_OBJECT_START NAME=([^\s]+)", s)
        if m:
            cur_obj = m.group(1)
            objs.setdefault(cur_obj, [1e9, -1e9, 1e9, -1e9, 0, set()])
            objs[cur_obj][5].add(layer)
            if cur_obj not in layer_objs[layer]:
                layer_objs[layer].append(cur_obj)
            continue
        if s.startswith("EXCLUDE_OBJECT_END"):
            cur_obj = "?"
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
        if e > 0 and cur_obj in objs:
            b = objs[cur_obj]
            b[0] = min(b[0], nx); b[1] = max(b[1], nx)
            b[2] = min(b[2], ny); b[3] = max(b[3], ny); b[4] += 1
        x, y = nx, ny
    print(f"{LOG} layers={layer+1} objects={len(objs)} "
          f"multi_obj_layers={sum(1 for v in layer_objs.values() if len(v)>1)}")
    for o, b in sorted(objs.items()):
        print(f"{LOG} obj {o} bbox=({b[0]:.2f},{b[1]:.2f},{b[2]:.2f},{b[3]:.2f}) "
              f"size=({b[1]-b[0]:.2f},{b[3]-b[2]:.2f}) moves={b[4]} "
              f"layers={len(b[5])} minL={min(b[5])} maxL={max(b[5])}")
    seq = []
    for l in sorted(layer_objs):
        for o in layer_objs[l]:
            if not seq or seq[-1] != o:
                seq.append(o)
    print(f"{LOG} object sequence blocks={len(seq)} first={seq[:8]}")
    return echo, objs, layer_objs


def dialog_dump(pd, tag, full=False):
    from harness import mix_dialog_util as mdu, winutil
    import material_settings_util as M
    words = M.capture_words(pd)
    rows = M.rows_of(words)
    print(f"{LOG} {tag} rows={len(rows)}")
    for y, t in rows:
        if full or any(q in t.lower() for q in
                       ("clearance", "radius", "rod", "lid")):
            print(f"{LOG} {tag} y={y} {t!r}")
    ox, oy = winutil.client_to_screen(pd, 0, 0)
    edits = []
    for k in M.all_children(pd):
        if winutil.window_class(k) != "Edit":
            continue
        r = winutil.window_rect(k)
        val = mdu.edit_value(k)
        edits.append(((r[1] + r[3]) // 2 - oy, (r[0] + r[2]) // 2 - ox,
                      val, k, r))
    edits.sort()
    print(f"{LOG} {tag} edits={[(y, x, v) for y, x, v, k, r in edits]}")
    return rows, edits


def wheel_at(x, y, notches, delta=-120):
    import ctypes
    from harness import winutil
    winutil.user32.SetCursorPos(x, y)
    time.sleep(0.2)
    for _ in range(notches):
        ev = winutil._INPUT()
        ev.type = 0
        ev.value.dx = 0
        ev.value.dy = 0
        ev.value.mouseData = delta & 0xFFFFFFFF
        ev.value.dwFlags = 0x0800
        winutil.user32.SendInput(1, ctypes.byref(ev),
                                 ctypes.sizeof(winutil._INPUT))
        time.sleep(0.12)
    time.sleep(0.5)


def focus_edit_msg(pd, k, tag):
    from harness import winutil, mix_dialog_util as mdu
    import material_settings_util as M
    rw = winutil.window_rect(k)
    cw, ch = rw[2] - rw[0], rw[3] - rw[1]
    lp = ((ch // 2) << 16) | ((cw // 2) & 0xFFFF)
    for attempt in range(2):
        winutil._send_msg(k, 0x0201, 0x0001, lp)
        winutil._send_msg(k, 0x0202, 0, lp)
        time.sleep(0.5)
        if M._focus_of(pd) == k:
            break
        if attempt == 0:
            M.strip_noactivate(pd)
    if M._focus_of(pd) != k:
        M._attach_focus(pd, k)
    focused = M._focus_of(pd) == k
    print(f"{LOG} {tag} msgfocus={focused} fg_dlg="
          f"{winutil.user32.GetForegroundWindow() == pd}")
    return focused


def set_edit_msg(pd, k, value, tag):
    from harness import mix_dialog_util as mdu
    old = mdu.edit_value(k)
    focus_edit_msg(pd, k, tag)
    mdu._send_keys([(0x11, False), (0x41, False), (0x41, True),
                    (0x11, True)])
    time.sleep(0.15)
    mdu._send_keys([(0x2E, False), (0x2E, True)])
    time.sleep(0.2)
    mdu._send_chars(str(value))
    time.sleep(0.4)
    mdu._send_keys([(0x0D, False), (0x0D, True)])
    time.sleep(0.9)
    live = mdu.edit_value(k)
    print(f"{LOG} {tag} old={old!r} live={live!r} ok={live.strip()==str(value)}")
    return live.strip() == str(value)


def select_by_object(session):
    from harness import process_panel as pp, winutil, mixing_util
    import m8x_290_skirt_draft_shield_combo as c290
    y, txt = c290.find_row(session, lambda t: "print sequence" in t,
                           max_down=30)
    print(f"{LOG} ps row initial y={y} txt={txt!r}")
    for step in range(10):
        vp = pp.options_viewport(session)
        if not vp:
            break
        rows = c290.rows_now(session)
        hit = next(((yy, tt) for yy, tt in rows
                    if "print sequence" in tt.lower()), None)
        if hit and hit[0] <= 800:
            y, txt = hit
            break
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.4)
        pp.neutralize_focus(session)
    print(f"{LOG} ps row moved y={y} txt={txt!r}")
    rc = c290.row_controls(session, y) if y is not None else []
    cands = [c for c in rc if c["cls"] == "wxWindowNR"
             and len(c["text"].strip()) > 0 and c["w"] >= 80]
    print(f"{LOG} ps cands={[(c['text'], c['rect']) for c in cands]}")
    if not cands:
        return False
    before = cands[0]["text"]
    if "object" in before.lower():
        return True
    c290.click_rect(cands[0]["rect"])
    time.sleep(0.8)
    winutil.user32.SetCursorPos(1000, 700)
    time.sleep(0.8)
    pops = [(cl, ti, re_, hw) for cl, ti, re_, hw in
            mixing_util.toplevel(session.pid)
            if cl == "wxWindowNR" and ti == "panel"]
    print(f"{LOG} pops={pops}")
    if pops:
        pr = pops[-1][2]
        lx = pr[0] + 30
        ly = pr[1] + int((pr[3] - pr[1]) * 0.78)
        winutil.real_click_screen(lx, ly)
        time.sleep(1.0)
        print(f"{LOG} clicked popup row2 @({lx},{ly})")
    pp.neutralize_focus(session)
    winutil.user32.SetCursorPos(1000, 700)
    time.sleep(0.5)
    rc2 = c290.row_controls(session, y)
    texts = [c["text"] for c in rc2 if c["cls"] == "wxWindowNR"
             and len(c["text"].strip()) > 0 and c["w"] >= 80]
    print(f"{LOG} ps rc after={[(c['text'], c['rect']) for c in rc2]} texts={texts}")
    return any("object" in t.lower() for t in texts)


def set_clearance_fields(session):
    from harness import winutil, mixing_util
    pd = next((h for c, t, r, h in mixing_util.toplevel(session.pid)
               if c == "#32770" and "printer" in (t or "").lower()), None)
    if not pd:
        return False
    winutil.force_set_foreground(pd)
    time.sleep(0.4)
    dl, dt, dr, db = winutil.window_rect(pd)
    rows, edits = dialog_dump(pd, "basic0")
    def find_edit(row_y, edits_now):
        return next(((k, r) for ey, ex, v, k, r in edits_now
                     if abs(ey - row_y) <= 20), None)
    def ensure_visible(rows_now, edits_now, dl, dt, target_word, tag):
        for step in range(14):
            hit = next(((y, t) for y, t in rows_now
                        if target_word in t.lower()
                        and "distance" not in t.lower()), None)
            if hit:
                before = find_edit(hit[0], edits_now)
                if before:
                    return rows_now, edits_now, hit[0], before
            wheel_at(dl + 60, dt + 180, 1, -120)
            rows_now, edits_now = dialog_dump(pd, f"{tag}{step+1}")
        return rows_now, edits_now, None, None
    ok_r = ok_h = False
    rows, edits, rad_y, tr = ensure_visible(rows, edits, dl, dt,
                                             "radius", "scroll_r")
    print(f"{LOG} rad_y={rad_y} tr_k={tr[0] if tr else None}")
    if tr:
        ok_r = set_edit_msg(pd, tr[0], "20", "radius")
    time.sleep(0.5)
    rows, edits = dialog_dump(pd, "after_radius")
    rows, edits, rod_y, tr = ensure_visible(rows, edits, dl, dt,
                                             "rod", "scroll_h")
    print(f"{LOG} rod_y={rod_y} tr_k={tr[0] if tr else None}")
    if tr:
        ok_h = set_edit_msg(pd, tr[0], "30", "height_rod")
    time.sleep(0.5)
    rows, edits = dialog_dump(pd, "after_rod")
    print(f"{LOG} ok_r={ok_r} ok_h={ok_h} "
          f"final_edits={[(y,v) for y,x,v,k,r in edits]}")
    winutil.close_window(pd)
    time.sleep(1.0)
    return ok_r and ok_h


def ocr_toast_region(out_dir, tag):
    import cv2
    import numpy as np
    from harness import winutil, mix_dialog_util as mdu
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    cv2.imwrite(str(out_dir / f"probe292_{tag}.png"), img)
    crop = img[750:970, 1450:1915]
    ws = mdu.ocr_words_img(crop, scale=3, psm=6)
    print(f"{LOG} {tag} toast words={ws}")
    return ws


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_273_travel_speed_combo as c273
    import m8x_283_wipe_tower_combo as c283
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp, winutil, mixing_util
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    out_dir = Path(args.datadir).parent
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_cube={c273.add_cube(session)}")
        time.sleep(1.0)
        ok_clone, n_obj = c273.clone_once(session)
        print(f"{LOG} clone={ok_clone} n_obj={n_obj}")
        print(f"{LOG} position before={c283.read_position(session)[0]}")
        ok_mv, cur_mv = c283.move_x(session, 40.0)
        print(f"{LOG} move_x ok={ok_mv} cur={cur_mv}")
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} scope global={c286.click_scope(session, 'Global')}")
        time.sleep(1.0)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        print(f"{LOG} tab others={pp.click_tab(session, 'Others', 'skirt', timeout_s=20.0)}")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        print(f"{LOG} select_by_object={select_by_object(session)}")
        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.3)
        winutil.real_click_screen(383, 158)
        time.sleep(2.0)
        print(f"{LOG} set_clearance={set_clearance_fields(session)}")
        # legal slice
        pp.neutralize_focus(session)
        g8 = out_dir / "probe292_g8.gcode"
        sliced = c290.slice_export(session, g8, "legal")
        print(f"{LOG} legal slice={sliced} "
              f"size={g8.stat().st_size if g8.exists() else 0}")
        if g8.exists() and g8.stat().st_size > 0:
            parse_gcode(g8)
        # move back close -> collision block
        print(f"{LOG} prepare2={c238.switch_to_prepare(session)}")
        time.sleep(1.2)
        print(f"{LOG} position before back={c283.read_position(session)[0]}")
        ok_mv2, cur_mv2 = c283.move_x(session, 121.0)
        print(f"{LOG} move-back ok={ok_mv2} cur={cur_mv2}")
        time.sleep(1.5)
        ocr_toast_region(out_dir, "collision_close8")
        import m2_slice_chain as m2
        started = m2.click_slice_start(session)
        print(f"{LOG} close slice click started={started}")
        # attempt export should fail (no slice output)
        from m3_common import export_and_check
        g8b = out_dir / "probe292_g8_blocked.gcode"
        ok_exp, _b = export_and_check(session, g8b, timeout_s=10)
        print(f"{LOG} blocked export={ok_exp} exists={g8b.exists()}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
