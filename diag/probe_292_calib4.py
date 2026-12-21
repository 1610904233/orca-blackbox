#!/usr/bin/env python3
# probe_292_calib4.py — scroll Others to select print_sequence By object;
# scroll Basic information page to set extruder clearance radius=20 /
# height_to_rod=30; then slice close-spaced cubes to observe collision.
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

LOG = "[p292d]"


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


def crop_screen(rect):
    import cv2
    import numpy as np
    from harness import winutil
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    l, t, r, b = rect
    l = max(0, min(sw - 1, l)); r = max(l + 1, min(sw, r))
    t = max(0, min(sh - 1, t)); b = max(t + 1, min(sh, b))
    return img[t:b, l:r]


def dialog_dump(pd, tag, full=False):
    from harness import mix_dialog_util as mdu, winutil
    import material_settings_util as M
    words = M.capture_words(pd)
    rows = M.rows_of(words)
    print(f"{LOG} {tag} rows={len(rows)}")
    if full:
        for y, t in rows:
            print(f"{LOG} {tag} y={y} {t!r}")
    else:
        for y, t in rows:
            if any(q in t.lower() for q in
                   ("clearance", "radius", "rod", "lid", "height to",
                    "extruder")):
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
    import time as _t
    from harness import winutil
    winutil.user32.SetCursorPos(x, y)
    _t.sleep(0.2)
    for _ in range(notches):
        ev = winutil._INPUT()
        ev.type = 0
        ev.value.dx = 0
        ev.value.dy = 0
        ev.value.mouseData = delta & 0xFFFFFFFF
        ev.value.dwFlags = 0x0800
        winutil.user32.SendInput(1, ctypes.byref(ev),
                                 ctypes.sizeof(winutil._INPUT))
        _t.sleep(0.12)
    _t.sleep(0.5)


def set_edit_value(pd, k, r, value, tag):
    from harness import winutil, mix_dialog_util as mdu
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    old = mdu.edit_value(k)
    winutil.real_click_with_foreground(pd, cx, cy)
    time.sleep(0.5)
    mdu._send_keys([(0x11, False), (0x41, False), (0x41, True),
                    (0x11, True)])
    mdu._send_keys([(0x2E, False), (0x2E, True)])
    time.sleep(0.2)
    mdu._send_chars(str(value))
    time.sleep(0.4)
    mdu._send_keys([(0x0D, False), (0x0D, True)])
    time.sleep(0.8)
    live = mdu.edit_value(k)
    print(f"{LOG} {tag} old={old!r} live={live!r} ok={live.strip()==str(value)}")
    return live


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_273_travel_speed_combo as c273
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp, winutil, mixing_util
    import material_settings_util as M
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
        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} scope global={c286.click_scope(session, 'Global')}")
        time.sleep(1.0)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        print(f"{LOG} tab others={pp.click_tab(session, 'Others', 'skirt', timeout_s=20.0)}")
        time.sleep(1.0)
        pp.neutralize_focus(session)

        # Find print sequence row and scroll viewport a bit so it sits higher
        y, txt = c290.find_row(session, lambda t: "print sequence" in t,
                               max_down=30)
        print(f"{LOG} ps row initial y={y} txt={txt!r}")
        f = pp.frect(session)
        for step in range(8):
            rows = c290.rows_now(session)
            hit = next(((yy, tt) for yy, tt in rows
                        if "print sequence" in tt.lower()), None)
            if not hit:
                # scroll down a bit
                vp = pp.options_viewport(session)
                if not vp:
                    break
                wheel_at(f[0] + 1200, f[1] + 500, 1, -120)
                time.sleep(0.4)
                continue
            y, txt = hit
            if y <= 840:
                break
            vp = pp.options_viewport(session)
            if not vp:
                break
            wheel_at(f[0] + 1200, f[1] + 500, 1, -120)
            time.sleep(0.4)
        print(f"{LOG} ps row moved y={y} txt={txt!r}")
        rc = c290.row_controls(session, y) if y is not None else []
        for c in rc:
            print(f"{LOG} ps ctl text={c['text']!r} rect={c['rect']}")
        cands = [c for c in rc if c["cls"] == "wxWindowNR"
                 and len(c["text"].strip()) > 0 and c["w"] >= 80]
        if cands:
            ctl = cands[0]
            c290.click_rect(ctl["rect"])
            time.sleep(0.8)
            pops = [(cl, ti, re_, hw) for cl, ti, re_, hw in
                    mixing_util.toplevel(session.pid)
                    if cl == "wxWindowNR" and ti == "panel"]
            print(f"{LOG} pops={pops}")
            if pops:
                pr = pops[-1][2]
                wide = (max(0, pr[0] - 20), pr[1] - 10,
                        min(1920, pr[2] + 20), min(1080, pr[3] + 80))
                crop = crop_screen(wide)
                import cv2
                from harness import mix_dialog_util as mdu
                cv2.imwrite(str(out_dir / "probe292_ps_popup_wide.png"), crop)
                ws = mdu.ocr_words_img(crop, scale=3, psm=6)
                print(f"{LOG} popup rect={pr} size={(pr[2]-pr[0],pr[3]-pr[1])} "
                      f"wide={wide} words={[(w[0], w[1]+wide[0], w[2]+wide[1], w[3], w[4]) for w in ws]}")
                # find 'object' word, else click lower item using popup bounds
                hit = next((w for w in ws if "object" in w[0].lower()), None)
                if hit:
                    _t, xw, yw, ww, hh = hit
                    lx = wide[0] + xw + ww // 2
                    ly = wide[1] + yw + hh // 2
                else:
                    lx = (pr[0] + pr[2]) // 2
                    ly = pr[3] - 4
                winutil.real_click_screen(lx, ly)
                time.sleep(1.0)
                print(f"{LOG} clicked popup @({lx},{ly})")
        pp.neutralize_focus(session)
        rows2 = c290.rows_now(session)
        hit2 = next(((yy, tt) for yy, tt in rows2
                     if "print sequence" in tt.lower()), None)
        print(f"{LOG} ps after click={hit2}")
        if hit2 and "object" not in hit2[1].lower():
            # maybe popup still open or closed; try wheel down inside popup
            print(f"{LOG} ps selection still not object")

        # Printer settings Basic information page -> scroll to clearance
        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.3)
        winutil.real_click_screen(383, 158)
        time.sleep(2.0)
        pd = next((h for c, t, r, h in mixing_util.toplevel(session.pid)
                   if c == "#32770" and "printer" in (t or "").lower()), None)
        print(f"{LOG} printer dialog={pd} rect={winutil.window_rect(pd) if pd else None}")
        if pd:
            winutil.force_set_foreground(pd)
            time.sleep(0.4)
            rows, edits = dialog_dump(pd, "basic0")
            # print all visible rows once for orientation
            print(f"{LOG} basic0 all={rows}")
            dl, dt, dr, db = winutil.window_rect(pd)
            # scroll with wheel over left label margin
            for step in range(10):
                hits = [(y, t) for y, t in rows
                        if any(q in t.lower() for q in
                               ("clearance", "radius", "rod", "lid"))]
                if hits:
                    print(f"{LOG} basic hits step{step}={hits}")
                    break
                wheel_at(dl + 60, dt + 180, 2, -120)
                rows, edits = dialog_dump(pd, f"basic{step+1}")
                print(f"{LOG} basic{step+1} rows={rows[:40]}")
            # set radius and height_to_rod using edits aligned to rows
            def find_edit(row_y):
                return next(((k, r) for ey, ex, v, k, r in edits
                             if abs(ey - row_y) <= 18), None)
            rad_y = next((y for y, t in rows
                          if "radius" in t.lower()), None)
            rod_y = next((y for y, t in rows
                          if ("rod" in t.lower() and "height" in t.lower())
                          or ("to rod" in t.lower()
                              and "distance" not in t.lower())), None)
            print(f"{LOG} rad_y={rad_y} rod_y={rod_y}")
            if rad_y is not None:
                tr = find_edit(rad_y)
                print(f"{LOG} radius edit={tr[0] if tr else None} "
                      f"val={tr[0] if tr else ''}")
                if tr:
                    set_edit_value(pd, tr[0], tr[1], "20", "radius")
            if rod_y is not None:
                tr = find_edit(rod_y)
                print(f"{LOG} rod edit={tr[0] if tr else None}")
                if tr:
                    set_edit_value(pd, tr[0], tr[1], "30", "height_rod")
            try:
                rows, edits = dialog_dump(pd, "basic_after", full=True)
            except Exception as e:
                print(f"{LOG} basic_after dump failed: {e}")
            winutil.close_window(pd)
            time.sleep(1.0)

        # Slice with close spacing
        pp.neutralize_focus(session)
        import m2_slice_chain as m2
        started = m2.click_slice_start(session)
        print(f"{LOG} slice click started={started}")
        time.sleep(12.0)
        tops = [(c, t, r, h) for c, t, r, h in mixing_util.toplevel(session.pid)]
        print(f"{LOG} after slice toplevels={[(c, t) for c, t, r, h in tops]}")
        for c, t, r, h in tops:
            if c == "#32770":
                try:
                    ws = M.capture_words(h)
                    print(f"{LOG} dialog {t!r} words={ws[:80]}")
                    rows = M.rows_of(ws)
                    print(f"{LOG} dialog {t!r} rows={rows[:60]}")
                    # print children button texts
                    print(f"{LOG} dialog {t!r} kids="
                          f"{[(winutil.window_class(k), winutil.window_title(k)) for k in M.all_children(h)]}")
                except Exception as e:
                    print(f"{LOG} dialog capture failed: {e}")
        try:
            sw, sh, buf = winutil.screen_grab()
            import cv2
            import numpy as np
            img = np.frombuffer(buf, np.uint8).reshape(sh, sw, 4)[:, :, :3]
            cv2.imwrite(str(out_dir / "probe292_after_slice4.png"), img)
        except Exception as e:
            print(f"{LOG} screenshot failed: {e}")
        from m2_slice_chain import wait_slicing_done
        try:
            done, score = wait_slicing_done(session, timeout_s=25)
            print(f"{LOG} wait_slicing_done done={done} score={score}")
        except Exception as e:
            print(f"{LOG} wait_slicing_done err={e}")
            done = False
        if done:
            g4 = out_dir / "probe292_g4.gcode"
            from m3_common import export_and_check
            ok, _b = export_and_check(session, g4, timeout_s=60)
            print(f"{LOG} export={ok} size={g4.stat().st_size if g4.exists() else 0}")
            if ok and g4.exists():
                parse_gcode(g4)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
