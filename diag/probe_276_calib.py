#!/usr/bin/env python3
# probe_276_calib.py — calibrate #276 (Cube; Speed/Quality + filament
# volumetric 15 + machine max speed X 500):
# baseline slice/export, set 5 settings via UI, reslice and compare header echo,
# outer-wall F distribution, machine limit and path/E geometry.
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p276cal]"
KEYS = ("outer_wall_speed", "layer_height", "outer_wall_line_width",
        "filament_max_volumetric_speed", "machine_max_speed_x",
        "machine_max_speed_y", "outer_wall_acceleration",
        "outer_wall_speed", "inner_wall_speed", "sparse_infill_speed",
        "travel_speed", "filament_flow_ratio",
        "slow_down_layer_time", "slow_down_for_layer_cooling",
        "slow_down_min_speed")
OCR_BUDGET = 200
_ocr_used = [0]


def parse_echo(txt):
    out = {}
    for line in txt.splitlines():
        s = line.strip()
        for k in KEYS:
            pref = f"; {k} = "
            if s.startswith(pref):
                out[k] = s[len(pref):].strip()
    return out


def parse_gcode(txt):
    echo = parse_echo(txt)
    cur_z = 0.0
    cur_type = None
    x = y = None
    f_now = None
    outer_flen = defaultdict(float)
    outer_fcnt = Counter()
    outer_len_by_z = defaultdict(float)
    all_fmax = 0.0
    type_len = defaultdict(float)
    type_flen = defaultdict(lambda: defaultdict(float))
    bbox = [1e9, 1e9, -1e9, -1e9]
    ext_tot = 0.0
    trv_tot = 0.0
    body_speed_limits = []
    moves = 0
    for raw in txt.splitlines():
        s = raw.strip()
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            continue
        if s.startswith(";Z:"):
            try:
                cur_z = float(s[3:])
            except ValueError:
                pass
            continue
        if ("SET_VELOCITY_LIMIT" in s or "M204" in s
                or "M205" in s):
            if "VELOCITY_LIMIT" in s and "VELOCITY" in s:
                body_speed_limits.append(s[:120])
        mg = re.match(r"(G0|G1|G2|G3)\b(.*)$", s)
        if not mg:
            continue
        g = mg.group(1)
        rest = mg.group(2)
        mf = re.search(r"\bF(-?[0-9.]+)", rest)
        if mf:
            f_now = float(mf.group(1))
            all_fmax = max(all_fmax, f_now)
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y) if x is not None else 0.0
        epos = me is not None and float(me.group(1)) > 0
        moves += 1
        if epos and l > 0.5:
            z = round(cur_z, 3)
            f = round(f_now or 0)
            type_len[cur_type] += l
            type_flen[cur_type][f] += l
            ext_tot += l
            if cur_type != "Custom":
                bbox[0] = min(bbox[0], x, nx)
                bbox[1] = min(bbox[1], y, ny)
                bbox[2] = max(bbox[2], x, nx)
                bbox[3] = max(bbox[3], y, ny)
            if cur_type == "Outer wall":
                outer_flen[f] += l
                outer_fcnt[f] += 1
                outer_len_by_z[z] += l
        elif me is None and l > 0.5:
            trv_tot += l
        x, y = nx, ny
    type_dom = {t: max(d.items(), key=lambda kv: kv[1])[0]
                for t, d in type_flen.items() if type_len[t] > 50}
    return dict(echo=echo, outer_flen=dict(outer_flen),
                outer_fcnt=dict(outer_fcnt),
                outer_len_by_z=dict(outer_len_by_z),
                all_fmax=all_fmax, type_len=dict(type_len),
                type_dom=type_dom, bbox=bbox, ext_tot=ext_tot,
                trv_tot=trv_tot, moves=moves,
                body_speed_limits=body_speed_limits[:10])


def add_cube(session):
    import m7_common as m7
    import m8x_240_arrange_plate as c240
    menu = c240.open_plate_menu(session)
    if not menu:
        return False
    sub = m7.click_menu_row(session, menu[0], menu[1], "Add Primitive",
                            nested=True)
    if not sub:
        m7.dismiss_menus(session)
        return False
    _idx, (shwnd, shmenu) = sub
    ok = m7.click_menu_row(session, shwnd, shmenu, "Cube") is not None
    m7.dismiss_menus(session)
    time.sleep(2.0)
    return ok


def speed_viewport(session):
    from harness import process_panel as pp
    vp = pp.options_viewport(session)
    if vp:
        return vp
    cands = [(r, h) for t, c, r, h, lx, ly in pp.kids(session)
             if c == "wxWindowNR" and t.strip() == "panel"
             and 380 <= (r[2] - r[0]) <= 440
             and 50 <= (r[3] - r[1]) <= 600 and lx < 430]
    return max(cands, key=lambda rh: rh[0][1]) if cands else None


def find_speed_row(session, matcher, max_down=40):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = speed_viewport(session)
    if not vp:
        return None, None, ""
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    last_join = ""
    f = pp.frect(session)
    for i in range(max_down):
        _ocr_used[0] += 1
        if _ocr_used[0] > OCR_BUDGET:
            print(f"{LOG} OCR budget exceeded")
            return None, None, ""
        words = pp.ocr_band(session)
        rows = {}
        for w, x, y, ww, hh in words:
            rows.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
        for key in sorted(rows):
            toks = sorted(rows[key], key=lambda t: t[1])
            txt = " ".join(t[0] for t in toks)
            if matcher(txt.lower()):
                y_row = toks[0][2] + toks[0][4] // 2
                return toks[0], y_row, txt
        join = " ".join(w for w, *_ in words)
        if join != last_join:
            print(f"{LOG} scan[{i}] {join[:120]!r}")
            last_join = join
        vp = speed_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, None, ""


def set_speed_row(session, matcher, value, tag):
    from harness import mix_dialog_util as mdu
    from harness import process_panel as pp
    rect, y_row, txt = find_speed_row(session, matcher)
    print(f"{LOG} {tag} row={txt!r} y={y_row}")
    if not y_row:
        return False, None, None
    f = pp.frect(session)
    best = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "Edit" or not pp.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        if not (30 <= w <= 140 and 12 <= hh <= 26):
            continue
        cy = (r[1] + r[3]) // 2 - f[1]
        if abs(cy - y_row) <= 30 and 180 <= lx <= 340:
            if best is None or abs(cy - y_row) < best[0]:
                best = (abs(cy - y_row), r, h)
    if not best:
        print(f"{LOG} {tag} no edit near y={y_row}")
        return False, None, None
    r, h = best[1], best[2]
    old = mdu.edit_value(h)
    new = pp.real_edit_set(session, r, h, value)
    pp.neutralize_focus(session)
    return bool(new and new.startswith(value)), old, new


def set_material_volumetric(session, value="15"):
    from harness import winutil
    import material_settings_util as M
    dlg = M.open_dialog(session)
    print(f"{LOG} mat_dlg={dlg}")
    if not dlg:
        return False, None, None, None
    try:
        rows0 = M.rows_of(M.capture_words(dlg))
        top_txt = " ".join(t for y, t in rows0 if y < 120).lower()
        adv_on = ("multimaterial" in top_txt
                  and "dependencies" in top_txt)
        print(f"{LOG} mat_adv_on={adv_on}")
        if not adv_on:
            M.click_advanced_right(session, dlg)
            time.sleep(1.0)
        for _ in range(6):
            M.wheel_dialog(dlg, 3, -120)
            time.sleep(0.3)
        rows = M.rows_of(M.capture_words(dlg))
        print(f"{LOG} mat_bottom_rows={rows[-12:]}")
        hit = next((y for y, txt in rows
                    if "volumetric" in txt.lower()
                    and "max" in txt.lower()), None)
        if hit is None:
            hit = next((y for y, txt in rows
                        if "volumetric speed" in txt.lower()), None)
        print(f"{LOG} volumetric row_y={hit}")
        if hit is None:
            return False, None, None, dlg
        # read edit value
        ox, oy = winutil.client_to_screen(dlg, 0, 0)
        old = None
        for k in M.all_children(dlg):
            if winutil.window_class(k) != "Edit":
                continue
            r = winutil.window_rect(k)
            cy = (r[1] + r[3]) // 2 - oy
            if abs(cy - hit) <= 18:
                from harness import mix_dialog_util as mdu
                old = mdu.edit_value(k)
                break
        ok = M.set_speed_edit(session, dlg, hit, value)
        time.sleep(0.5)
        rows2 = M.rows_of(M.capture_words(dlg))
        row_after = next((txt for y, txt in rows2
                          if "volumetric" in txt.lower()
                          and "max" in txt.lower()), None)
        print(f"{LOG} mat volumetric old={old!r} ok={ok} "
              f"row_after={row_after!r}")
        return ok, old, row_after, dlg
    finally:
        pass


def open_printer_motion(session):
    from harness import winutil, mixing_util, mix_dialog_util as mdu
    winutil.real_click_screen(383, 158)
    time.sleep(1.8)
    tops = list(mixing_util.toplevel(session.pid))
    pdlg = next((h for c, t, r, h in tops
                 if c == "#32770"
                 and "printer settings" in (t or "").lower()), None)
    print(f"{LOG} printer_dlg={pdlg}")
    if not pdlg:
        return None
    winutil.force_set_foreground(pdlg)
    time.sleep(0.3)
    mdu._send_keys([(0x11, False), (0x09, False),
                    (0x09, True), (0x11, True)])
    time.sleep(0.9)
    # click Motion ability tab word near top
    import numpy as np
    from harness import mix_dialog_util as mdu2
    w, h, bgra = winutil.capture_window(pdlg)
    img = np.frombuffer(bgra, np.uint8).reshape(h, w, 4)[:, :, :3]
    words = mdu2.ocr_words_img(img, scale=3)
    print(f"{LOG} printer tab words="
          f"{[(wd, round(x), round(y)) for wd, x, y, ww, hh in words if 45 <= y <= 90]}")
    for wd, x, y, ww, hh in words:
        if 45 <= y <= 90 and ("motion" in wd.lower()
                              or wd.strip().upper() == "M"):
            sx, sy = winutil.client_to_screen(pdlg, x + ww // 2, y + hh // 2)
            winutil.real_click_screen(sx, sy)
            time.sleep(1.5)
            print(f"{LOG} clicked Motion tab word={wd!r} @({sx},{sy})")
            return pdlg
    return pdlg


def set_printer_max_speed_x(session, pdlg, value="500"):
    from harness import winutil
    import material_settings_util as M
    rows = M.rows_of(M.capture_words(pdlg))
    print(f"{LOG} motion_rows={rows[:18]}")
    hit = next((y for y, txt in rows
                if "speed x" in txt.lower()), None)
    print(f"{LOG} speed_x row_y={hit}")
    if hit is None:
        return False, None, None
    old = None
    target = None
    ox, oy = winutil.client_to_screen(pdlg, 0, 0)
    from harness import mix_dialog_util as mdu
    for k in M.all_children(pdlg):
        if winutil.window_class(k) != "Edit":
            continue
        r = winutil.window_rect(k)
        cy = (r[1] + r[3]) // 2 - oy
        if abs(cy - hit) <= 18:
            old = mdu.edit_value(k)
            target = (k, r)
            break
    if not target:
        return False, old, value
    k, r = target
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    winutil.real_click_with_foreground(pdlg, cx, cy)
    time.sleep(0.4)
    mdu._send_keys([(0x11, False), (0x41, False), (0x41, True),
                    (0x11, True)])
    mdu._send_keys([(0x2E, False), (0x2E, True)])
    time.sleep(0.2)
    mdu._send_chars(str(value))
    time.sleep(0.3)
    mdu._send_keys([(0x0D, False), (0x0D, True)])
    time.sleep(0.8)
    live = mdu.edit_value(k)
    ok = bool(live and live.strip() == str(value))
    print(f"{LOG} machine_max_speed_x old={old!r} live={live!r} ok={ok}")
    return ok, old, value


def main() -> int:
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp, winutil
    from m2_slice_chain import wait_slicing_done
    from m3_common import (add_common_args, boot_session, export_and_check,
                           slice_and_wait)
    import m8x_266_wall_loops_thin_wall_combo as c266
    import m8x_254_layer_height_combo as c254

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    g0 = Path(args.datadir).parent / "probe276_g0.gcode"
    g1 = Path(args.datadir).parent / "probe276_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_cube={add_cube(session)}")
        sliced0 = slice_and_wait(session, model_arrived=True, timeout_s=300)
        ok0, _b0 = export_and_check(session, g0, timeout_s=120)
        print(f"{LOG} baseline slice={sliced0} export={ok0}")
        a0 = parse_gcode(g0.read_text(errors="replace")) if ok0 else None
        if a0:
            print(f"{LOG} base echo="
                  f"{ {k: a0['echo'].get(k) for k in KEYS[:10]} }")
            print(f"{LOG} base outer_flen_top="
                  f"{sorted(a0['outer_flen'].items(), key=lambda kv: -kv[1])[:6]} "
                  f"all_fmax={a0['all_fmax']} moves={a0['moves']}")
            print(f"{LOG} base geom nz={len(a0['type_len'])} "
                  f"ext={a0['ext_tot']:.1f} bbox={[round(v,2) for v in a0['bbox']]} "
                  f"dom={a0['type_dom']}")

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        try:
            print(f"{LOG} back_to_global={c254.back_to_global(session)}")
        except Exception as ex:
            print(f"{LOG} back_to_global err={ex!r}")
        # Quality: layer height + outer wall line width
        pp.ensure_advanced(session, want=True)
        qtab = pp.click_tab(session, "Quality", "height")
        print(f"{LOG} quality_tab={qtab}")
        qres = {}
        if qtab:
            eds = pp.float_edits_in_view(session)
            print(f"{LOG} quality floats={[(e[2], round(e[0][1])) for e in eds[:3]]}")
            ok_lh = old_lh = new_lh = None
            if eds:
                old_lh = eds[0][2]
                new_lh = pp.real_edit_set(session, eds[0][0], eds[0][1],
                                          "0.20")
                pp.neutralize_focus(session)
                ok_lh = bool(new_lh and new_lh.startswith("0.2"))
            print(f"{LOG} layer_height {old_lh!r}->{new_lh!r} ok={ok_lh}")
            qres["layer_height"] = (bool(ok_lh), old_lh, new_lh)
            time.sleep(1.5)
            vp = pp.options_viewport(session)
            if vp:
                pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES,
                                  delta=120)
                time.sleep(0.6)
            ok_lw, old_lw, new_lw = pp.set_option_float(
                session, "Outer", "0.42", group_substr="Line")
            print(f"{LOG} outer_line_width {old_lw!r}->{new_lw!r} "
                  f"ok={ok_lw}")
            qres["outer_wall_line_width"] = (ok_lw, old_lw, new_lw)
            time.sleep(1.5)
        # Speed: outer wall speed 200 -> 700
        stab = pp.click_tab(session, "Speed", "first layer")
        print(f"{LOG} speed_tab={stab}")
        ok_ow, old_ow, new_ow = set_speed_row(
            session,
            lambda t: "outer wall" in t and "200" in t,
            "700", "outer_wall_speed")
        print(f"{LOG} outer_wall_speed {old_ow!r}->{new_ow!r} ok={ok_ow}")
        time.sleep(1.5)
        # Material dialog volumetric 15
        ok_mv, old_mv, row_mv, mdlg = set_material_volumetric(session, "15")
        if mdlg:
            winutil.close_window(mdlg)
            time.sleep(1.8)
        # Printer settings machine max speed X 500
        pdlg = open_printer_motion(session)
        ok_px = False
        old_px = None
        if pdlg:
            ok_px, old_px, _v = set_printer_max_speed_x(
                session, pdlg, "500")
            winutil.close_window(pdlg)
            time.sleep(1.8)
        print(f"{LOG} settings ok: lh={qres.get('layer_height')} "
              f"lw={qres.get('outer_wall_line_width')} "
              f"ow={ok_ow}/{new_ow} mv={ok_mv}/{old_mv}/{row_mv} "
              f"px={ok_px}/{old_px}")
        if not (ok_ow and ok_mv and ok_px):
            return 1
        time.sleep(2.0)
        state = m7.wait_slice_button_ready(session, timeout_s=120)
        print(f"{LOG} slice button state={state!r}")
        if state == "done":
            started = m7.click_slice_again(session)
            time.sleep(8.0)
            sliced1 = bool(started) and wait_slicing_done(
                session, timeout_s=300)[0]
            time.sleep(1.5)
        else:
            sliced1 = slice_and_wait(session, model_arrived=True,
                                     timeout_s=300)
        ok1, _b1 = export_and_check(session, g1, timeout_s=120)
        print(f"{LOG} combo slice={sliced1} export={ok1}")
        if ok1 and a0:
            a1 = parse_gcode(g1.read_text(errors="replace"))
            print(f"{LOG} combo echo="
                  f"{ {k: a1['echo'].get(k) for k in KEYS[:10]} }")
            print(f"{LOG} combo outer_flen_top="
                  f"{sorted(a1['outer_flen'].items(), key=lambda kv: -kv[1])[:6]} "
                  f"all_fmax={a1['all_fmax']} moves={a1['moves']}")
            print(f"{LOG} combo geom nz={len(a1['type_len'])} "
                  f"ext={a1['ext_tot']:.1f} bbox={[round(v,2) for v in a1['bbox']]} "
                  f"dom={a1['type_dom']}")
            print(f"{LOG} combo body_speed_limits={a1['body_speed_limits']}")
            # compare outer wall F length-weighted and per-layer length
            zs = sorted(set(a0["outer_len_by_z"]) | set(a1["outer_len_by_z"]))
            dif = [z for z in zs
                   if abs(a0["outer_len_by_z"].get(z, 0)
                          - a1["outer_len_by_z"].get(z, 0)) > 0.01]
            print(f"{LOG} outer_len_by_z diff layers={len(dif)} "
                  f"first={dif[:8]}")
            for t in sorted(set(a0["type_len"]) | set(a1["type_len"])):
                print(f"{LOG} typelen {t}: "
                      f"{a0['type_len'].get(t,0):.1f}->{a1['type_len'].get(t,0):.1f} "
                      f"domF {a0['type_dom'].get(t)}->{a1['type_dom'].get(t)}")
    finally:
        session.close()
        print(f"{LOG} app closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
