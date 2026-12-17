#!/usr/bin/env python3
# probe_282_calib.py — calibrate #282 (Stanford Bunny; Support advanced tree:
# support_type=tree(auto) / tree_support_branch_angle=40 /
# tree_support_branch_diameter=2 / tree_support_adaptive_layer_height=1 /
# tree_support_wall_count=1 / max_bridge_length=30).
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

LOG = "[p282cal]"
KEYS = ("enable_support", "support_type", "support_style",
        "support_threshold_angle", "support_top_z_distance",
        "support_bottom_z_distance", "support_object_xy_distance",
        "tree_support_branch_angle", "tree_support_branch_diameter",
        "tree_support_branch_diameter_angle",
        "tree_support_branch_distance",
        "tree_support_adaptive_layer_height",
        "tree_support_wall_count", "tree_support_auto_brim",
        "tree_support_brim_width", "support_wall_count",
        "max_bridge_length", "support_on_build_plate_only",
        "support_critical_regions_only", "support_interface_top_layers",
        "support_interface_spacing", "support_interface_pattern",
        "support_ironing", "layer_height", "initial_layer_height",
        "print_settings_id")
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")


def first_val(v):
    return str(v or "").split(",")[0].strip()


def rows_now(session):
    from harness import process_panel as pp
    words = pp.ocr_band(session)
    items = sorted(words, key=lambda q: q[2] + q[4] / 2)
    groups = []
    for w, x, y, ww, hh in items:
        cy = y + hh / 2
        if groups and abs(cy - groups[-1][0]) <= 9:
            groups[-1][1].append((w, x, y, ww, hh))
            toks = groups[-1][1]
            groups[-1][0] = sum(t[2] + t[4] / 2 for t in toks) / len(toks)
        else:
            groups.append([cy, [(w, x, y, ww, hh)]])
    out = []
    for cy, v in groups:
        toks = sorted(v, key=lambda q: q[1])
        out.append((int(cy), " ".join(t[0] for t in toks)))
    return out


def find_row(session, matcher, max_down=45, reset=True):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        return None, ""
    if reset:
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
    f = pp.frect(session)
    for _ in range(max_down):
        for y, txt in rows_now(session):
            if matcher(txt.lower()):
                return y, txt
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, ""


def find_row_mid(session, matcher, target_y=890):
    from harness import process_panel as pp, winutil
    y, txt = find_row(session, matcher, reset=True)
    f = pp.frect(session)
    for _ in range(16):
        if y is None or y <= target_y:
            break
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
        hit = None
        for yy, t in rows_now(session):
            if matcher(t.lower()):
                hit = (yy, t)
                break
        if hit:
            y, txt = hit
    return y, txt


def row_controls(session, y_row, tol=16):
    from harness import process_panel as pp, winutil
    f = pp.frect(session)
    out = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if not winutil.user32.IsWindowVisible(h):
            continue
        cy = (r[1] + r[3]) / 2 - f[1]
        if abs(cy - y_row) <= tol and (r[2] - r[0]) > 4:
            out.append({"text": t.strip(), "cls": c, "lx": lx, "ly": ly,
                        "w": r[2] - r[0], "h": r[3] - r[1],
                        "rect": r, "hwnd": h})
    out.sort(key=lambda z: z["lx"])
    return out


def dump_rows_matching(session, tag, needles, max_down=34):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        return []
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.8)
    f = pp.frect(session)
    hits = []
    seen = set()
    for i in range(max_down):
        for y, t in rows_now(session):
            tl = t.lower()
            if any(n in tl for n in needles) and t not in seen:
                seen.add(t)
                hits.append((i, y, t))
                print(f"{LOG} {tag} row p{i} y={y} {t!r}")
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return hits


def set_checkbox(session, matcher, want, tag):
    from harness import process_panel as pp
    y, txt = find_row_mid(session, matcher, target_y=900)
    print(f"{LOG} {tag} row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    for dy in (0, 10, -10):
        cbs = pp.row_checkboxes(session, y + dy)
        if not cbs:
            continue
        r, h = cbs[0]
        before = pp.checked_state(session, r)
        state = before > pp.CHECKED_FRACTION
        if state != want:
            pp.real_click(r)
            time.sleep(1.2)
        after = pp.checked_state(session, r)
        state2 = after > pp.CHECKED_FRACTION
        print(f"{LOG} {tag} {before:.2f}->{after:.2f} state={state2}")
        return state2 == want, before, state2, txt
    return False, None, None, txt


def set_float_row(session, matcher, value, tag):
    from harness import process_panel as pp, mix_dialog_util as mdu
    y, txt = find_row_mid(session, matcher)
    print(f"{LOG} {tag} float row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    for c in row_controls(session, y):
        print(f"{LOG} {tag} ctl text={c['text']!r} cls={c['cls']!r} "
              f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']}")
    hit = pp.option_edit_at(session, y)
    if not hit:
        for dy in (10, -10, 14, -14):
            hit = pp.option_edit_at(session, y + dy)
            if hit:
                break
    if not hit:
        return False, None, None, txt
    r, h = hit
    old = mdu.edit_value(h)
    new = pp.real_edit_set(session, r, h, value)
    pp.neutralize_focus(session)
    print(f"{LOG} {tag} {old!r}->{new!r}")
    return bool(new and new.startswith(value)), old, new, txt


def dump_support_type(session):
    from harness import process_panel as pp, winutil
    y, txt = find_row_mid(session, lambda t: "tree (auto)" in t
                          or ("type" in t and "tree" in t))
    print(f"{LOG} type row y={y} txt={txt!r}")
    if y is not None:
        for c in row_controls(session, y):
            print(f"{LOG} type ctl text={c['text']!r} cls={c['cls']!r} "
                  f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']} "
                  f"title={winutil.window_title(c['hwnd'])!r}")
    return txt


def add_bunny(session):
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
    rows = [lbl for _i, lbl in m7.list_menu(shmenu)]
    print(f"{LOG} handy_menu_rows={rows}")
    target = None
    for lbl in rows:
        low = lbl.lower()
        if "stanford" in low or "bunny" in low or "rabbit" in low:
            target = lbl
            break
    if target is None:
        m7.dismiss_menus(session)
        return False, rows
    ok = m7.click_menu_row(session, shwnd, shmenu, target) is not None
    print(f"{LOG} pick handy row={target!r} ok={ok}")
    m7.dismiss_menus(session)
    time.sleep(8.0)
    return ok, rows


def dismiss_memory_warning(session, tag=""):
    from harness import export_util, winutil, mixing_util
    for cls, title, rect, hwnd in mixing_util.toplevel(session.pid):
        if cls == "#32770" and "memory usage warning" in (title or "").lower():
            kids = export_util._children_texts(hwnd)
            print(f"{LOG} {tag} memory_warning kids="
                  f"{[k[0] for k in kids]}")
            for t, r, _ch in kids:
                if "yes, continue" in t.strip().lower():
                    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
                    winutil.user32.SetCursorPos(cx, cy)
                    time.sleep(0.2)
                    winutil.real_click_screen(cx, cy)
                    time.sleep(1.2)
                    print(f"{LOG} {tag} dismissed Memory Usage Warning")
                    return True
            return False
    return False


def slice_export(session, path, tag):
    import m7_common as m7
    from m2_slice_chain import wait_slicing_done
    from m3_common import export_and_check, slice_and_wait
    state = m7.wait_slice_button_ready(session, timeout_s=120)
    print(f"{LOG} {tag} slice state={state!r}")
    if state == "done":
        started = m7.click_slice_again(session)
        time.sleep(8.0)
        sliced = bool(started) and wait_slicing_done(
            session, timeout_s=300)[0]
        time.sleep(1.5)
    else:
        sliced = slice_and_wait(session, model_arrived=True, timeout_s=300)
    if not sliced:
        if dismiss_memory_warning(session, tag + "/slice"):
            time.sleep(2.0)
            sliced = wait_slicing_done(session, timeout_s=300)[0]
    dismiss_memory_warning(session, tag)
    time.sleep(0.5)
    ok, _b = export_and_check(session, path, timeout_s=120)
    if not ok:
        if dismiss_memory_warning(session, tag + "/export"):
            time.sleep(0.8)
            ok, _b = export_and_check(session, path, timeout_s=120)
    print(f"{LOG} {tag} slice={sliced} export={ok} size="
          f"{path.stat().st_size if path.exists() else 0}")
    return sliced and ok


def parse_gcode(txt):
    echo_all = {}
    for raw in txt.splitlines():
        s = raw.strip()
        m = ECHO_RE.match(s)
        if m and m.group(1) not in echo_all:
            echo_all[m.group(1)] = m.group(2).strip()
    echo = {k: echo_all.get(k) for k in KEYS}
    cur_type = "Unknown"
    cur_z = 0.0
    x = y = None
    types = defaultdict(float)
    sup_z = defaultdict(lambda: [0, 0.0])
    heights = Counter()
    for raw in txt.splitlines():
        s = raw.strip()
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            continue
        if s.startswith(";Z:"):
            try:
                cur_z = round(float(s[3:]), 3)
            except ValueError:
                pass
            continue
        if s.startswith(";HEIGHT:"):
            try:
                heights[(round(cur_z, 3), float(s[8:]))] += 1
            except ValueError:
                pass
            continue
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        rest = s[3:]
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y) \
            if x is not None and y is not None else 0.0
        e = float(me.group(1)) if me else None
        if e is not None and e > 0 and l > 1e-6:
            types[cur_type] += l
            if "support" in cur_type.lower():
                rec = sup_z[round(cur_z, 3)]
                rec[0] += 1
                rec[1] += l
        x, y = nx, ny
    return dict(echo=echo, echo_all=echo_all,
                types={t: round(v, 1) for t, v in types.items()},
                sup_z={z: (n, round(l, 1)) for z, (n, l) in sup_z.items()},
                heights=dict(heights))


def report(txt, tag):
    g = parse_gcode(txt)
    print(f"{LOG} {tag} echo="
          f"{ {k: g['echo'].get(k) for k in KEYS} }")
    extra = {k: v for k, v in g["echo_all"].items()
             if "tree" in k.lower() or "bridge" in k.lower()
             or "support_wall" in k.lower()}
    print(f"{LOG} {tag} echo_extra={extra}")
    print(f"{LOG} {tag} types={g['types']}")
    zs = sorted(g["sup_z"])
    print(f"{LOG} {tag} sup_z_n={len(zs)} head={zs[:8]} tail={zs[-8:]}")
    if zs:
        print(f"{LOG} {tag} sup_z_len_head="
              f"{[(z, g['sup_z'][z]) for z in zs[:12]]}")
        # layer z deltas
        deltas = Counter(round(b - a, 3) for a, b in zip(zs, zs[1:]))
        print(f"{LOG} {tag} sup_z_deltas={deltas.most_common(12)}")
    # support heights from ;HEIGHT comments at support layers
    sh = Counter()
    for (z, h), n in g["heights"].items():
        if z in g["sup_z"]:
            sh[round(h, 4)] += n
    print(f"{LOG} {tag} support_heights={sh.most_common(10)}")
    return g


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    work = Path(args.datadir).parent
    g0 = work / "probe282_g0.gcode"
    g1 = work / "probe282_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        okm, rows = add_bunny(session)
        info = m7.object_info_text(session)
        print(f"{LOG} add_bunny={okm} info={info[:120]!r}")
        time.sleep(1.5)
        if slice_export(session, g0, "baseline"):
            report(g0.read_text(errors="replace"), "base")
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        pp.ensure_advanced(session, want=True)
        stab = pp.click_tab(session, "Support", "support")
        print(f"{LOG} support_tab={stab}")
        if not stab:
            return 1
        time.sleep(1.0)
        ok_en, b_en, a_en, etxt = set_checkbox(
            session, lambda t: "enable support" in t, True, "enable_support")
        print(f"{LOG} enable_support ok={ok_en} {b_en}->{a_en} row={etxt!r}")
        time.sleep(2.0)
        dump_support_type(session)
        dump_rows_matching(
            session, "tree",
            ("tree", "branch", "adaptive", "diameter", "bridge", "wall"))
        res = {}
        for tag, matcher, val in (
                ("branch_angle",
                 lambda t: "branch angle" in t, "40"),
                ("branch_diam",
                 lambda t: "branch diameter" in t
                 and "angle" not in t, "2"),
        ):
            ok, old, new, txt = set_float_row(session, matcher, val, tag)
            print(f"{LOG} {tag} {old!r}->{new!r} ok={ok} row={txt!r}")
            res[tag] = (ok, old, new, txt)
            time.sleep(1.8)
        ok_ad, b_ad, a_ad, atxt = set_checkbox(
            session, lambda t: "adaptive" in t and "layer" in t, True,
            "adaptive_lh")
        print(f"{LOG} adaptive ok={ok_ad} {b_ad}->{a_ad} row={atxt!r}")
        res["adaptive"] = (ok_ad, b_ad, a_ad, atxt)
        time.sleep(1.8)
        ok_w, old_w, new_w, wtxt = set_float_row(
            session, lambda t: ("wall loops" in t or "wall count" in t),
            "1", "wall_count")
        print(f"{LOG} wall_count {old_w!r}->{new_w!r} ok={ok_w} "
              f"row={wtxt!r}")
        res["wall_count"] = (ok_w, old_w, new_w, wtxt)
        time.sleep(1.8)
        ok_mb, old_mb, new_mb, mbtxt = set_float_row(
            session, lambda t: "max bridge length" in t, "30",
            "max_bridge_length")
        print(f"{LOG} max_bridge_length {old_mb!r}->{new_mb!r} ok={ok_mb} "
              f"row={mbtxt!r}")
        res["max_bridge_length"] = (ok_mb, old_mb, new_mb, mbtxt)
        time.sleep(2.0)
        print(f"{LOG} ui_res={res}")
        if slice_export(session, g1, "combo"):
            report(g1.read_text(errors="replace"), "combo")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
