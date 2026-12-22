#!/usr/bin/env python3
# probe_296_calib.py — #296 G-code output calibration: baseline echo/labels/
# save-dialog default filename; dump G-code output UI rows; toggle verbose/
# line numbers/label objects, set filename_format, slice combo and compare
# non-comment motion instructions.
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

LOG = "[p296]"
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")


def export_observe(session, out_path, tag):
    from harness import export_util, winutil, mix_dialog_util as mdu
    out_path = Path(out_path)
    try:
        out_path.unlink(missing_ok=True)
    except OSError:
        pass
    export_util._dismiss_stale_prompts(session)
    mode = export_util.switch_to_export_mode(session)
    _, main = export_util.find_print_buttons(session.hwnd)
    print(f"{LOG} {tag} export mode={mode} main={main[0] if main else None}")
    if not main:
        return False, None
    export_util._click_center(session, main[1])
    dlg = export_util.wait_save_dialog(session.pid, timeout_s=8.0)
    if not dlg:
        rect = main[1]
        sx, sy = winutil.client_to_screen(
            session.hwnd, (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2)
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(0.25)
        winutil.real_click_screen(sx, sy)
        dlg = export_util.wait_save_dialog(session.pid, timeout_s=15.0)
    if not dlg:
        print(f"{LOG} {tag} NO save dialog")
        return False, None
    edit = export_util.find_edit(dlg[3])
    kids = [(t.strip(), r) for t, r, _h in export_util._children_texts(dlg[3])
            if t.strip()]
    default = mdu.edit_value(edit) if edit else None
    print(f"{LOG} {tag} savedlg title={dlg[1]!r} rect={dlg[2]} edit={edit}")
    print(f"{LOG} {tag} default_filename={default!r} kids={kids[:12]}")
    if edit is None:
        return False, default
    winutil.select_all(edit)
    winutil.msg_text(edit, str(out_path))
    winutil._send_msg(dlg[3], 0x0111, 1, 0)
    ok = export_util.wait_file(out_path, timeout_s=120)
    print(f"{LOG} {tag} export_ok={ok} size="
          f"{out_path.stat().st_size if out_path.exists() else 0}")
    return ok, default


def summarize(path, tag):
    txt = path.read_text(errors="replace")
    lines = txt.splitlines()
    echo = {}
    for raw in lines:
        m = ECHO_RE.match(raw.strip())
        if m and m.group(1) not in echo:
            echo[m.group(1)] = m.group(2).strip()
    keys = ("gcode_comments", "gcode_add_line_number", "gcode_label_objects",
            "filename_format", "exclude_object", "verbose_gcode",
            "reduce_infill_retraction", "different_settings_to_system",
            "print_settings_id", "layer_height", "wall_loops")
    picked = {k: echo.get(k) for k in keys if k in echo}
    comments = [l for l in lines if l.strip().startswith(";")]
    blank = [l for l in lines if not l.strip()]
    motion = [l.strip() for l in lines
              if re.match(r"^(G0|G1|G2|G3|G28|G90|G92)\b", l.strip())]
    labels = [l.strip() for l in lines
              if "EXCLUDE_OBJECT" in l or "printing object" in l.lower()]
    print(f"{LOG} {tag} echo={picked}")
    print(f"{LOG} {tag} total_lines={len(lines)} comments={len(comments)} "
          f"blank={len(blank)} motion={len(motion)} labels={len(labels)}")
    print(f"{LOG} {tag} first15_lines={lines[:15]}")
    print(f"{LOG} {tag} sample_motion={motion[:4]} ... {motion[-2:]}")
    print(f"{LOG} {tag} label_samples={labels[:8]}")
    print(f"{LOG} {tag} line_number_samples="
          f"{[l.strip() for l in lines if 'line' in l.lower() and l.strip().startswith(';')][:12]}")
    return {"echo": echo, "lines": lines, "motion": motion,
            "labels": labels, "comments": comments}


def dump_rows(session):
    from harness import process_panel as pp
    import m8x_290_skirt_draft_shield_combo as c290
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        print(f"{LOG} no options viewport")
        return
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.6)
    seen = {}
    last = None
    for i in range(40):
        rows = c290.rows_now(session)
        key = tuple(rows)
        if key == last and i > 2:
            break
        last = key
        for y, txt in rows:
            low = txt.lower()
            if any(q in low for q in (
                    "g-code output", "verbose", "label objects", "exclude",
                    "filename", "file name", "line number", "line no",
                    "comment", "reduce infill", "fuzzy skin")):
                if txt not in seen:
                    seen[txt] = y
                    ctrls = c290.row_controls(session, y)
                    print(f"{LOG} row{i} y={y} txt={txt!r} "
                          f"ctrls={[(c['text'], c['cls'], c['rect'], c['w'], c['h']) for c in ctrls]}")
        vp = pp.options_viewport(session)
        if not vp:
            break
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.25)
    time.sleep(0.3)
    print(f"{LOG} final_rows={c290.rows_now(session)}")
    pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
    time.sleep(0.5)


def set_check(session, matcher, tag, want=True):
    from harness import process_panel as pp
    import m8x_290_skirt_draft_shield_combo as c290
    y, txt = c290.find_row(session, matcher, max_down=45)
    print(f"{LOG} {tag} row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    ctrls = c290.row_controls(session, y)
    print(f"{LOG} {tag} ctrls={[(c['text'], c['cls'], c['w'], c['h']) for c in ctrls]}")
    cbs = pp.row_checkboxes(session, y)
    print(f"{LOG} {tag} checkboxes={cbs}")
    if not cbs:
        for dy in (10, -10, 14, -14):
            cbs = pp.row_checkboxes(session, y + dy)
            if cbs:
                print(f"{LOG} {tag} via dy={dy}")
                break
    if not cbs:
        return False, None, None, txt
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


def set_filename_format(session, value):
    import cv2
    import numpy as np
    from harness import process_panel as pp, winutil, mixing_util
    from harness import mix_dialog_util as mdu
    import m8x_290_skirt_draft_shield_combo as c290
    y, txt = c290.find_row(
        session, lambda t: "filename format" in t or "file name format" in t,
        max_down=45)
    print(f"{LOG} filename row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    rc = c290.row_controls(session, y)
    print(f"{LOG} filename ctrls="
          f"{[(c['text'], c['cls'], c['rect'], c['w'], c['h']) for c in rc]}")
    edits = [c for c in rc if c["cls"] == "Edit"]
    if edits:
        ctl = edits[0]
        old = mdu.edit_value(ctl["hwnd"])
        new = pp.real_edit_set(session, ctl["rect"], ctl["hwnd"], value)
        time.sleep(0.5)
        y2, txt2 = c290.find_row(
            session, lambda t: "filename format" in t or "file name format" in t,
            max_down=45, reset=False)
        val = None
        if y2 is not None:
            rc2 = c290.row_controls(session, y2)
            e2 = [c for c in rc2 if c["cls"] == "Edit"]
            if e2:
                val = mdu.edit_value(e2[0]["hwnd"])
        print(f"{LOG} filename edit old={old!r} new={new!r} "
              f"readback={val!r} row={txt2!r}")
        return (val == value), old, val, txt2 or txt
    # fallback: maybe wxWindowNR combo; click and inspect popup
    cands = [c for c in rc if c["cls"] == "wxWindowNR"
             and len(c["text"].strip()) > 0 and c["w"] >= 80]
    if not cands:
        return False, None, None, txt
    ctl = cands[0]
    old = ctl["text"].strip()
    c290.click_rect(ctl["rect"])
    time.sleep(0.8)
    pops = [(cl, ti, re_, hw) for cl, ti, re_, hw in
            mixing_util.toplevel(session.pid)
            if cl == "wxWindowNR" and ti == "panel"]
    print(f"{LOG} filename combo old={old!r} pops={pops}")
    if pops:
        pr = pops[-1][2]
        sw, sh, buf = winutil.screen_grab()
        img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                           cv2.COLOR_BGRA2BGR)
        crop = img[pr[1]:pr[3], pr[0]:pr[2]]
        ws = mdu.ocr_words_img(crop, scale=2, psm=6)
        print(f"{LOG} filename popup words={ws}")
        hit = next((w for w in ws if "input_filename" in w[0] or
                    "plate_name" in w[0]), None)
        if hit:
            _t, xw, yw, ww, hh = hit
            c290.click_rect((pr[0] + xw, pr[1] + yw,
                             pr[0] + xw + ww, pr[1] + yw + hh))
            time.sleep(1.0)
    y2, txt2 = c290.find_row(
        session, lambda t: "filename format" in t or "file name format" in t,
        max_down=45, reset=False)
    rc2 = c290.row_controls(session, y2) if y2 is not None else []
    vals = [c["text"].strip() for c in rc2
            if c["cls"] == "wxWindowNR" and c["text"].strip()]
    print(f"{LOG} filename combo after vals={vals} row={txt2!r}")
    return (value in vals or value in (txt2 or "")), old, (vals or [txt2]), txt2 or txt


def norm_cmd(line):
    s = line.strip()
    if ";" in s:
        s = s.split(";")[0].strip()
    s = re.sub(r"^N\d+\s*", "", s)
    s = re.sub(r"^G1\s+", "G1 ", s)
    return " ".join(s.split())


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_273_travel_speed_combo as c273
    import m8x_286_flush_destination_combo as c286
    import m8x_290_skirt_draft_shield_combo as c290
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session, slice_and_wait

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args(); args.model = None
    out_dir = Path(args.datadir).parent
    g0 = out_dir / "probe296_g0.gcode"
    g1 = out_dir / "probe296_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        ok_cube = c273.add_cube(session)
        time.sleep(1.5)
        info0 = m7.object_info_text(session)
        ok_clone, n_obj = c273.clone_once(session)
        print(f"{LOG} add_cube={ok_cube} info={info0[:60]!r} "
              f"clone={ok_clone} n_obj={n_obj}")
        # baseline
        st0 = slice_and_wait(session, model_arrived=True, timeout_s=180)
        ok0, def0 = export_observe(session, g0, "baseline")
        print(f"{LOG} baseline slice={st0} export={ok0} default={def0!r}")
        b0 = summarize(g0, "baseline") if g0.exists() else None

        print(f"{LOG} prepare={c238.switch_to_prepare(session)}")
        time.sleep(1.5)
        print(f"{LOG} scope global={c286.click_scope(session, 'Global')}")
        time.sleep(1.0)
        print(f"{LOG} adv={c290.enable_advanced(session)}")
        tab_ok = pp.click_tab(session, "Others", "skirt", timeout_s=20.0)
        print(f"{LOG} others={tab_ok}")
        time.sleep(1.0)
        dump_rows(session)

        ok_v, b_v, a_v, t_v = set_check(
            session, lambda t: "verbose g-code" in t, "verbose", True)
        ok_ln, b_ln, a_ln, t_ln = set_check(
            session, lambda t: ("line number" in t and "line" in t)
            or t.startswith("add line"), "linenum", True)
        ok_lb, b_lb, a_lb, t_lb = set_check(
            session, lambda t: "label objects" in t, "labelobj", True)
        ok_fn, old_fn, new_fn, row_fn = set_filename_format(
            session, "{input_filename}_{plate_name}.gcode")
        print(f"{LOG} toggles verbose={ok_v}({t_v!r}) "
              f"linenum={ok_ln}({t_ln!r}) label={ok_lb}({t_lb!r}) "
              f"filename={ok_fn}({old_fn!r}->{new_fn!r}, {row_fn!r})")

        st1 = slice_and_wait(session, model_arrived=False, timeout_s=180)
        ok1, def1 = export_observe(session, g1, "combo")
        print(f"{LOG} combo slice={st1} export={ok1} default={def1!r}")
        b1 = summarize(g1, "combo") if g1.exists() else None
        if b0 and b1:
            mb = [norm_cmd(l) for l in b0["lines"]
                  if re.match(r"^(G0|G1|G2|G3)\b", l.strip())]
            mc = [norm_cmd(l) for l in b1["lines"]
                  if re.match(r"^(G0|G1|G2|G3)\b", l.strip())]
            diffs = sum(1 for x, y in zip(mb, mc) if x != y)
            print(f"{LOG} motion_norm baseline={len(mb)} combo={len(mc)} "
                  f"equal={mb == mc} prefix_diff={diffs} "
                  f"len_diff={len(mc)-len(mb)}")
            if mb != mc:
                for i, (x, y) in enumerate(zip(mb, mc)):
                    if x != y:
                        print(f"{LOG} first_motion_diff idx={i} b={x!r} c={y!r}")
                        break
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
