#!/usr/bin/env python3
# probe_292_calib3.py — select print_sequence By object (inspect popup),
# open Printer settings Motion ability tab, find/set extruder clearance
# fields, then slice with close spacing to observe collision handling.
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

LOG = "[p292c]"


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
    crop = img[t:b, l:r]
    return crop


def dump_dialog_words(pd, tag, out_dir, full=False):
    import cv2
    from harness import mix_dialog_util as mdu
    import material_settings_util as M
    words = M.capture_words(pd)
    rows = M.rows_of(words)
    print(f"{LOG} {tag} rows={len(rows)}")
    for y, t in rows:
        if full or any(q in t.lower() for q in
                       ("clearance", "radius", "rod", "lid", "motion",
                        "speed", "accel", "jerk")):
            print(f"{LOG} {tag} row y={y} {t!r}")
    # edits with values and positions
    from harness import winutil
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
    return words, rows, edits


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


def click_dialog_word(pd, matcher, tag):
    import material_settings_util as M
    from harness import winutil
    words = M.capture_words(pd)
    hits = [w for w in words if 40 <= w[2] <= 100 and matcher(w[0])]
    print(f"{LOG} {tag} tab hits={hits}")
    if not hits:
        return None
    # prefer rightmost matching word in tab strip
    t, x, y, w, h = max(hits, key=lambda q: q[1])
    sx, sy = winutil.client_to_screen(pd, x + w // 2, y + h // 2)
    winutil.real_click_screen(sx, sy)
    time.sleep(1.5)
    print(f"{LOG} {tag} clicked {t!r} @({sx},{sy})")
    return t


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
    g3 = out_dir / "probe292_g3.gcode"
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
        y, txt = c290.find_row(session, lambda t: "print sequence" in t,
                               max_down=30)
        print(f"{LOG} ps row y={y} txt={txt!r}")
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
                crop = crop_screen(pr)
                import cv2
                from harness import mix_dialog_util as mdu
                cv2.imwrite(str(out_dir / "probe292_ps_popup.png"), crop)
                ws = mdu.ocr_words_img(crop, scale=3, psm=6)
                print(f"{LOG} popup rect={pr} size={(pr[2]-pr[0],pr[3]-pr[1])} "
                      f"words={ws}")
                # try direct lower row click (second option)
                lx = (pr[0] + pr[2]) // 2
                ly = pr[1] + int((pr[3] - pr[1]) * 0.75)
                winutil.real_click_screen(lx, ly)
                time.sleep(1.0)
                print(f"{LOG} clicked popup lower @({lx},{ly})")
        pp.neutralize_focus(session)
        y2, txt2 = c290.find_row(session, lambda t: "print sequence" in t,
                                 max_down=30)
        print(f"{LOG} ps after popup click y={y2} txt={txt2!r}")
        if txt2 and "object" not in txt2.lower():
            # keyboard fallback: open and Down/Enter
            if cands:
                c290.click_rect(cands[0]["rect"])
                time.sleep(0.6)
                from harness import mix_dialog_util as mdu
                mdu._send_keys([(0x28, False), (0x28, True)])
                time.sleep(0.3)
                mdu._send_keys([(0x0D, False), (0x0D, True)])
                time.sleep(1.0)
                y2, txt2 = c290.find_row(session, lambda t: "print sequence" in t,
                                         max_down=30)
                print(f"{LOG} ps after keyboard y={y2} txt={txt2!r}")

        # Printer settings dialog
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
            w0, rows0, edits0 = dump_dialog_words(pd, "initial", out_dir)
            print(f"{LOG} initial top rows={rows0[:12]}")
            # click Motion ability tab: exact M token in tab strip, else Motion
            cb = click_dialog_word(
                pd, lambda s: s.strip().upper() == "M" or "motion" in s.lower(),
                "motion")
            if cb is None:
                # fallback: click word in OCR psm3 row containing 'Extruder4 M'
                words = M.capture_words(pd)
                for t, x, y, w, h in words:
                    if 45 <= y <= 100 and "extruder4" in t.lower():
                        sx, sy = winutil.client_to_screen(pd, x + w - 8, y + h // 2)
                        winutil.real_click_screen(sx, sy)
                        time.sleep(1.5)
                        print(f"{LOG} clicked fallback tab tail @({sx},{sy})")
                        break
            w1, rows1, edits1 = dump_dialog_words(pd, "motion", out_dir)
            print(f"{LOG} motion top rows={rows1[:30]}")
            # scroll down up to 6 notches and collect clearance-related rows
            all_rows = list(rows1)
            for k in range(6):
                hit = [t for _, t in all_rows
                       if "clearance" in t.lower() or "rod" in t.lower()]
                if hit:
                    break
                M.wheel_dialog(pd, 3, -120)
                time.sleep(0.5)
                _w, rr, ee = dump_dialog_words(pd, f"scroll{k+1}", out_dir)
                all_rows.extend(rr)
                if k == 0:
                    print(f"{LOG} scroll{k+1} rows={rr[:30]}")
            print(f"{LOG} clearance hits="
                  f"{sorted(set(t for _, t in all_rows if any(q in t.lower() for q in ('clearance','rod','radius','lid'))))}")
            # attempt set radius=20 and height_to_rod=30 from current view
            _w, rows_now, edits_now = dump_dialog_words(pd, "final", out_dir)
            def find_edit(row_y):
                return next(((k, r) for ey, ex, v, k, r in edits_now
                             if abs(ey - row_y) <= 18), None)
            rad_y = next((y for y, t in rows_now
                          if "clearance" in t.lower() and "radius" in t.lower()
                          and "extruder clearance" in t.lower()), None)
            if rad_y is None:
                rad_y = next((y for y, t in rows_now
                              if "radius" in t.lower()), None)
            rod_y = next((y for y, t in rows_now
                          if "height" in t.lower() and "rod" in t.lower()),
                         None)
            if rod_y is None:
                rod_y = next((y for y, t in rows_now
                              if "to rod" in t.lower()
                              and "distance" not in t.lower()), None)
            print(f"{LOG} rad_y={rad_y} rod_y={rod_y}")
            if rad_y is not None:
                tr = find_edit(rad_y)
                print(f"{LOG} radius edit={tr[0] if tr else None}")
                if tr:
                    set_edit_value(pd, tr[0], tr[1], "20", "radius")
            if rod_y is not None:
                tr = find_edit(rod_y)
                print(f"{LOG} rod edit={tr[0] if tr else None}")
                if tr:
                    set_edit_value(pd, tr[0], tr[1], "30", "height_rod")
            # dump values again
            try:
                _w, rr, ee = dump_dialog_words(pd, "after_set", out_dir)
            except Exception as e:
                print(f"{LOG} after_set dump failed: {e}")
            winutil.close_window(pd)
            time.sleep(1.0)

        # Try slice with close spacing (gap 2.42mm) to observe collision result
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
                except Exception as e:
                    print(f"{LOG} dialog capture failed: {e}")
        # save desktop screenshot for inspection
        try:
            sw, sh, buf = winutil.screen_grab()
            import cv2
            import numpy as np
            img = np.frombuffer(buf, np.uint8).reshape(sh, sw, 4)[:, :, :3]
            cv2.imwrite(str(out_dir / "probe292_after_slice.png"), img)
        except Exception as e:
            print(f"{LOG} screenshot failed: {e}")
        # wait a bit and check done state / export
        from m2_slice_chain import wait_slicing_done
        try:
            done, score = wait_slicing_done(session, timeout_s=25)
            print(f"{LOG} wait_slicing_done done={done} score={score}")
        except Exception as e:
            print(f"{LOG} wait_slicing_done err={e}")
            done = False
        if done:
            from m3_common import export_and_check
            ok, _b = export_and_check(session, g3, timeout_s=60)
            print(f"{LOG} export={ok} size={g3.stat().st_size if g3.exists() else 0}")
            if ok and g3.exists():
                parse_gcode(g3)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
