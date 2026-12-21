#!/usr/bin/env python3
# probe_292_calib6.py — select print_sequence By object (dismiss tooltip,
# click row2), scroll Basic info enough to safely set radius=20 and
# height_to_rod=30, then slice close-spaced cubes to observe collision.
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p292f]"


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
        if cands:
            c290.click_rect(cands[0]["rect"])
            time.sleep(0.8)
            # move cursor away so tooltip dismisses
            winutil.user32.SetCursorPos(1000, 700)
            time.sleep(0.8)
            pops = [(cl, ti, re_, hw) for cl, ti, re_, hw in
                    mixing_util.toplevel(session.pid)
                    if cl == "wxWindowNR" and ti == "panel"]
            print(f"{LOG} pops={pops}")
            if pops:
                pr = pops[-1][2]
                wide = (max(0, pr[0] - 20), max(0, pr[1] - 10),
                        min(1920, pr[2] + 120), min(1080, pr[3] + 60))
                crop = crop_screen(wide)
                import cv2
                from harness import mix_dialog_util as mdu
                cv2.imwrite(str(out_dir / "probe292_ps_popup6.png"), crop)
                ws = mdu.ocr_words_img(crop, scale=3, psm=6)
                print(f"{LOG} popup rect={pr} size={(pr[2]-pr[0],pr[3]-pr[1])} "
                      f"words={[(w[0], w[1]+wide[0], w[2]+wide[1], w[3], w[4]) for w in ws]}")
                lx = pr[0] + 30
                ly = pr[1] + int((pr[3] - pr[1]) * 0.78)
                winutil.real_click_screen(lx, ly)
                time.sleep(1.0)
                print(f"{LOG} clicked popup row2 @({lx},{ly})")
        pp.neutralize_focus(session)
        winutil.user32.SetCursorPos(1000, 700)
        time.sleep(0.5)
        rows2 = c290.rows_now(session)
        print(f"{LOG} rows after ps select="
              f"{[r for r in rows2 if 700 <= r[0] <= 900]}")
        rc2 = c290.row_controls(session, 796)
        print(f"{LOG} ps rc after={[(c['text'], c['rect']) for c in rc2]}")

        # Printer settings Basic information page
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
            dl, dt, dr, db = winutil.window_rect(pd)
            rows, edits = dialog_dump(pd, "basic0")
            # scroll 6 notches, checking rows; aim for rod row y <= 400
            for step in range(12):
                rod_hit = [(y, t) for y, t in rows if "rod" in t.lower()]
                rad_hit = [(y, t) for y, t in rows if "radius" in t.lower()]
                print(f"{LOG} check step{step} rad={rad_hit} rod={rod_hit}")
                if rod_hit and rod_hit[0][0] <= 400:
                    break
                wheel_at(dl + 60, dt + 180, 1, -120)
                rows, edits = dialog_dump(pd, f"basic{step+1}")
            def find_edit(row_y):
                return next(((k, r) for ey, ex, v, k, r in edits
                             if abs(ey - row_y) <= 18), None)
            rad_y = next((y for y, t in rows if "radius" in t.lower()), None)
            rod_y = next((y for y, t in rows
                          if "rod" in t.lower() and "distance" not in t.lower()), None)
            print(f"{LOG} rad_y={rad_y} rod_y={rod_y}")
            if rad_y is not None:
                tr = find_edit(rad_y)
                print(f"{LOG} radius edit={tr[0] if tr else None}")
                if tr:
                    set_edit_value(pd, tr[0], tr[1], "20", "radius")
                    time.sleep(0.5)
                    rows, edits = dialog_dump(pd, "after_radius")
            if rod_y is not None:
                tr = find_edit(rod_y)
                print(f"{LOG} rod edit={tr[0] if tr else None}")
                if tr:
                    set_edit_value(pd, tr[0], tr[1], "30", "height_rod")
                    time.sleep(0.5)
                    rows, edits = dialog_dump(pd, "after_rod")
            print(f"{LOG} final edits={[(y,v) for y,x,v,k,r in edits]}")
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
                    rows = M.rows_of(ws)
                    print(f"{LOG} dialog {t!r} rows={rows[:60]}")
                    print(f"{LOG} dialog {t!r} kids="
                          f"{[(winutil.window_class(k), winutil.window_title(k)) for k in M.all_children(h)]}")
                except Exception as e:
                    print(f"{LOG} dialog capture failed: {e}")
        try:
            sw, sh, buf = winutil.screen_grab()
            import cv2
            import numpy as np
            img = np.frombuffer(buf, np.uint8).reshape(sh, sw, 4)[:, :, :3]
            cv2.imwrite(str(out_dir / "probe292_after_slice6.png"), img)
        except Exception as e:
            print(f"{LOG} screenshot failed: {e}")
        # if a dialog exists, dismiss it via WM_CLOSE
        for c, t, r, h in tops:
            if c == "#32770":
                print(f"{LOG} closing dialog {t!r}")
                winutil.close_window(h)
                time.sleep(1.0)
        from m2_slice_chain import wait_slicing_done
        try:
            done, score = wait_slicing_done(session, timeout_s=25)
            print(f"{LOG} wait_slicing_done done={done} score={score}")
        except Exception as e:
            print(f"{LOG} wait_slicing_done err={e}")
            done = False
        if done:
            g6 = out_dir / "probe292_g6.gcode"
            from m3_common import export_and_check
            ok, _b = export_and_check(session, g6, timeout_s=60)
            print(f"{LOG} export={ok} size={g6.stat().st_size if g6.exists() else 0}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
