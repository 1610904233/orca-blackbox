#!/usr/bin/env python3
# probe_279_calib.py — calibrate #279 (Autodesk FDM Test; 2 filaments;
# Support page Support/raft base / Support/raft interface combos; G-code
# tool numbers, prime/wipe tower, retraction).
import math
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p279cal]"
KEYS = ("enable_support", "support_filament", "support_interface_filament",
        "support_type", "support_style", "support_threshold_angle",
        "support_on_build_plate_only", "support_critical_regions_only",
        "support_interface_pattern", "support_interface_loop_pattern",
        "support_top_z_distance", "support_bottom_z_distance",
        "support_object_xy_distance", "support_base_pattern",
        "layer_height", "enable_prime_tower", "prime_tower_width",
        "prime_volume", "filament_settings_id", "filament_colour",
        "filament_type", "print_settings_id")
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
    print(f"{LOG} initial row y={y} txt={txt!r}")
    f = pp.frect(session)
    for i in range(14):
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
    print(f"{LOG} mid row y={y} txt={txt!r}")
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


def add_autodesk(session):
    import m7_common as m7
    import m8x_240_arrange_plate as c240
    menu = c240.open_plate_menu(session)
    if not menu:
        return False
    sub = m7.click_menu_row(session, menu[0], menu[1], "Add Handy models",
                            nested=True)
    if not sub:
        m7.dismiss_menus(session)
        return False
    _idx, (shwnd, shmenu) = sub
    ok = m7.click_menu_row(session, shwnd, shmenu,
                           "Autodesk FDM Test") is not None
    m7.dismiss_menus(session)
    time.sleep(8.0)
    return ok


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
        if abs(cy - y0) <= 16 and 330 <= lx <= 420 and 10 <= w <= 24 and 12 <= hh <= 30:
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
    print(f"{LOG} start slots={slots}")
    for _ in range(4):
        if len(slots) <= 2:
            break
        slots = remove_last_filament(session)
    return slots


def set_enable_support(session, want=True):
    from harness import process_panel as pp
    y, txt = find_row(session, lambda t: "enable support" in t, max_down=12)
    print(f"{LOG} enable_support row y={y} txt={txt!r}")
    if y is None:
        return False, None, None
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
        print(f"{LOG} enable_support {before:.2f}->{after:.2f} state={state2}")
        return state2 == want, before, state2
    return False, None, None


def select_support_filament_row(session, matcher, row_index, tag):
    """Open the row's self-drawn value popup and pick row `row_index`
    (0=Default, 1=1 PLA, 2=2 PLA) by clicking the popup hwnd."""
    import numpy as np
    import cv2
    from harness import process_panel as pp, winutil, export_util
    from harness import mix_dialog_util as mdu
    y, txt = find_row_mid(session, matcher)
    if y is None:
        return {"ok": False, "reason": "row not found"}
    rc = row_controls(session, y)
    for c in rc:
        print(f"{LOG} [{tag}] ctl text={c['text']!r} cls={c['cls']!r} "
              f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']} "
              f"hwnd=0x{c['hwnd']:x}")
    cands = [c for c in rc if c["cls"] == "wxWindowNR" and c["lx"] > 200
             and c["w"] <= 200 and c["h"] >= 16]
    if not cands:
        return {"ok": False, "reason": "no value control"}
    ctl = min(cands, key=lambda z: z["w"] * z["h"])
    before_title = winutil.window_title(ctl["hwnd"])
    r = ctl["rect"]
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    print(f"{LOG} [{tag}] before row={txt!r} ctl_title={before_title!r} "
          f"rect={r} click=({cx},{cy})")
    popup = None
    for attempt in range(2):
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.25)
        winutil.real_click_screen(cx, cy, hold_ms=120)
        time.sleep(1.0)
        for _ in range(8):
            popup = export_util.wait_popup(session.pid, timeout_s=0.5)
            if popup:
                break
        print(f"{LOG} [{tag}] popup a{attempt}={popup}")
        if popup:
            break
        # re-read rect in case page shifted
        rc2 = row_controls(session, y)
        c2 = next((c for c in rc2 if c["cls"] == "wxWindowNR"
                   and c["lx"] > 200 and c["w"] <= 200), None)
        if c2:
            r = c2["rect"]
            cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    if not popup:
        return {"ok": False, "reason": "popup not open",
                "before": txt, "before_title": before_title}
    pr, ph = popup[2], popup[3]
    time.sleep(0.8)
    w, hgt, bgra = winutil.capture_window(ph)
    img = np.frombuffer(bgra, np.uint8).reshape(hgt, w, 4)[:, :, :3]
    pw, phh = pr[2] - pr[0], pr[3] - pr[1]
    ART = HERE / "artifacts"
    ART.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(ART / f"probe279_{tag}_popup.png"), img)
    ws = mdu.ocr_words_img(img, scale=3, psm=6)
    print(f"{LOG} [{tag}] popup size={pw}x{phh} words={[q[0] for q in ws]}")
    nrows = max(1, round(phh / 30))
    print(f"{LOG} [{tag}] nrows~{nrows} choose index={row_index}")
    if row_index >= nrows:
        mdu._send_keys([(0x1B, False), (0x1B, True)])
        time.sleep(0.5)
        return {"ok": False, "reason": "row_index out of range"}
    hx = pw // 2
    hy = 15 + 30 * row_index
    lp = ((hy & 0xFFFF) << 16) | (hx & 0xFFFF)
    winutil._send_msg(ph, 0x0201, 0x0001, lp)
    winutil._send_msg(ph, 0x0202, 0, lp)
    time.sleep(1.4)
    left = export_util.wait_popup(session.pid, timeout_s=0.2)
    if left:
        mdu._send_keys([(0x1B, False), (0x1B, True)])
        time.sleep(0.5)
    # verify: re-find row and read control title
    y2, txt2 = find_row(session, matcher, reset=False)
    title2 = None
    if y2 is not None:
        rc3 = row_controls(session, y2)
        c3 = next((c for c in rc3 if c["cls"] == "wxWindowNR"
                   and c["lx"] > 200 and c["w"] <= 200), None)
        if c3:
            title2 = winutil.window_title(c3["hwnd"])
    print(f"{LOG} [{tag}] after row y={y2} txt={txt2!r} "
          f"ctl_title={title2!r} popup_words={[q[0] for q in ws]}")
    return {"ok": True, "before": txt, "before_title": before_title,
            "after": txt2, "after_title": title2,
            "popup_words": [q[0] for q in ws], "popup_rect": pr}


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
    lines = txt.splitlines()
    cur_type = "Unknown"
    cur_tool = None
    type_set = set()
    tool_seq = []
    type_tool = defaultdict(lambda: defaultdict(float))
    type_len = defaultdict(float)
    retracts = []
    tower_lines = []
    discard_lines = []
    first_layer_line = None
    x = y = None
    for i, raw in enumerate(lines):
        s = raw.strip()
        if first_layer_line is None and s == ";LAYER_CHANGE":
            first_layer_line = i
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            type_set.add(cur_type)
            continue
        mt = re.match(r"^T(\d+)\b", s)
        if mt:
            cur_tool = int(mt.group(1))
            tool_seq.append((i, cur_tool))
            continue
        if re.search(r"tower", s, re.I) and len(tower_lines) < 40:
            tower_lines.append((i, s[:160]))
        if re.search(r"discard|purge|flush|wipe", s, re.I) and len(discard_lines) < 40:
            discard_lines.append((i, s[:160]))
        mg = re.match(r"^(G0|G1|G2|G3)\b(.*)$", s)
        if not mg:
            continue
        rest = mg.group(2)
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        if me:
            ev = float(me.group(1))
            if ev < 0 and len(retracts) < 30:
                retracts.append((i, ev, s[:110]))
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y) if x is not None and y is not None else 0.0
        if me and float(me.group(1)) > 0 and l > 1e-6:
            kt = cur_tool if cur_tool is not None else -1
            type_len[cur_type] += l
            type_tool[cur_type][kt] += l
        x, y = nx, ny
    # tool-change neighborhoods after print start
    start_line = 0
    for i, raw in enumerate(lines):
        if raw.strip() == ";LAYER_CHANGE":
            start_line = max(0, i - 30)
            break
    tc_info = []
    for idx, tool in tool_seq:
        if idx < start_line:
            continue
        pre = lines[max(0, idx - 18):idx]
        post = lines[idx + 1:min(len(lines), idx + 28)]
        neg_pre = [ln.strip() for ln in pre
                   if re.match(r"^G1\b", ln.strip())
                   and re.search(r"\bE-[0-9.]", ln)]
        pos_post = [ln.strip() for ln in post
                    if re.match(r"^G1\b", ln.strip())
                    and re.search(r"\bE[0-9.]", ln)]
        tc_info.append({"idx": idx, "tool": tool,
                        "pre": pre, "post": post,
                        "retract_before": len(neg_pre),
                        "neg_pre_tail": neg_pre[-3:],
                        "unretract_after": len(pos_post),
                        "pos_post_head": pos_post[:3]})
    used = None
    m = re.search(r"^;\s*filament used \[g\]\s*=\s*(.*)$", txt, re.M)
    used_raw = m.group(1).strip() if m else None
    if used_raw:
        vals = [float(v) for v in re.split(r"[, ]+", used_raw) if v]
        used = [i + 1 for i, v in enumerate(vals) if v > 0]
    return dict(echo=echo, echo_all=echo_all, type_set=sorted(type_set),
                type_tool={t: dict(v) for t, v in type_tool.items()},
                type_len={t: round(v, 1) for t, v in type_len.items()},
                tool_seq=tool_seq, first_layer_line=first_layer_line,
                retracts=retracts, tc_info=tc_info,
                tower_lines=tower_lines, discard_lines=discard_lines,
                used=used, used_raw=used_raw)


def report_gcode(txt, tag):
    g = parse_gcode(txt)
    print(f"{LOG} {tag} echo="
          f"{ {k: g['echo'].get(k) for k in KEYS} }")
    for k in ("change_filament_gcode", "retract_length_toolchange",
              "filament_retract_length_toolchange",
              "filament_toolchange_delay", "machine_tool_change_time",
              "tool_change_temprature_wait", "filament_retract_length",
              "retract_length", "retract_before_wipe", "z_hop"):
        v = g["echo_all"].get(k)
        if v is not None:
            print(f"{LOG} {tag} cfg {k} = {str(v)[:700]!r}")
    print(f"{LOG} {tag} types={g['type_set']}")
    print(f"{LOG} {tag} type_tools="
          f"{ {t: {k: round(v, 1) for k, v in d.items()} for t, d in g['type_tool'].items()} }")
    sup_types = {t: {k: round(v, 1) for k, v in d.items()}
                 for t, d in g["type_tool"].items() if "support" in t.lower()}
    print(f"{LOG} {tag} support_type_tools={sup_types}")
    model_types = {t: sorted(d.keys()) for t, d in g["type_tool"].items()
                   if "support" not in t.lower()}
    print(f"{LOG} {tag} model_type_tools={model_types}")
    print(f"{LOG} {tag} tool_seq total={len(g['tool_seq'])} "
          f"pre={[q for q in g['tool_seq'] if q[0] < 400][:10]} "
          f"post_n={len([q for q in g['tool_seq'] if q[0] >= 400])} "
          f"post_head={[q for q in g['tool_seq'] if q[0] >= 400][:14]}")
    print(f"{LOG} {tag} retract_sample_n={len(g['retracts'])} "
          f"sample={g['retracts'][:8]}")
    print(f"{LOG} {tag} tower_lines n={len(g['tower_lines'])} "
          f"sample={g['tower_lines'][:20]}")
    print(f"{LOG} {tag} discard_lines n={len(g['discard_lines'])} "
          f"sample={g['discard_lines'][:15]}")
    print(f"{LOG} {tag} used={g['used']} raw={g['used_raw']!r}")
    for tc in g["tc_info"][:3]:
        print(f"{LOG} {tag} --- TC T{tc['tool']} @line {tc['idx']} "
              f"retract_before={tc['retract_before']} "
              f"{tc['neg_pre_tail']} unretract_after={tc['unretract_after']} "
              f"{tc['pos_post_head']} ---")
        for ln in tc["pre"]:
            print(f"{LOG} {tag}   pre| {ln[:150]}")
        for ln in tc["post"]:
            print(f"{LOG} {tag}   post| {ln[:150]}")
    return g


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_277_support_enable_basic_combo as c277
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    work = Path(args.datadir).parent
    g0 = work / "probe279_g0.gcode"
    g1 = work / "probe279_g1.gcode"
    g2 = work / "probe279_g2.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_autodesk={add_autodesk(session)}")
        time.sleep(1.5)
        print(f"{LOG} final_slots={ensure_two_filaments(session)}")

        if slice_export(session, g0, "baseline"):
            report_gcode(g0.read_text(errors="replace"), "base")
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        pp.ensure_advanced(session, want=True)
        print(f"{LOG} support_tab={pp.click_tab(session, 'Support', 'support')}")
        time.sleep(1.0)
        ok_en, b_en, a_en = set_enable_support(session, True)
        print(f"{LOG} enable_support_ok={ok_en} {b_en}->{a_en}")
        time.sleep(2.0)
        base_matcher = lambda t: ("raft base" in t) or \
            ("support/raft" in t and "base" in t)
        iface_matcher = lambda t: ("raft interface" in t) or \
            ("support/raft" in t and "interface" in t)
        r_base = select_support_filament_row(session, base_matcher, 2, "base")
        print(f"{LOG} base result={r_base}")
        time.sleep(1.5)
        r_iface = select_support_filament_row(session, iface_matcher, 1, "iface")
        print(f"{LOG} iface result={r_iface}")
        time.sleep(1.5)

        ok_s = slice_export(session, g1, "combo1")
        if ok_s:
            report_gcode(g1.read_text(errors="replace"), "combo1")
        else:
            print(f"{LOG} combo1 slice FAILED -> try normal(auto)")
            c238.switch_to_prepare(session)
            time.sleep(1.5)
            pp.ensure_advanced(session, want=True)
            pp.click_tab(session, "Support", "support")
            time.sleep(1.5)
            okt, curt = c277.choose_normal_auto(session)
            print(f"{LOG} normal_auto ok={okt} cur={curt!r}")
            time.sleep(1.5)
            if slice_export(session, g2, "combo_normal"):
                report_gcode(g2.read_text(errors="replace"),
                             "combo_normal")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
