#!/usr/bin/env python3
# probe_288_calib.py — #288 UI exploration: Color Mixing Manage/+ dialogs,
# gradient controls, and mixing-related process rows.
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

LOG = "[p288]"


def dump_rows(dlg, tag):
    from harness import mix_dialog_util as mdu
    rect = mdu.dialog_rect(__import__("ctypes").windll.kernel32.GetCurrentProcessId(), dlg)
    words = mdu.ocr_words(dlg)
    items = sorted(words, key=lambda q: q[2] + q[4] / 2)
    groups = []
    for t, x, y, w, h in items:
        cy = y + h / 2
        if groups and abs(cy - groups[-1][0]) <= 8:
            groups[-1][1].append((t, x, y, w, h))
            groups[-1][0] = sum(q[2] + q[4] / 2
                                for q in groups[-1][1]) / len(groups[-1][1])
        else:
            groups.append([cy, [(t, x, y, w, h)]])
    rows = []
    for cy, v in groups:
        toks = sorted(v, key=lambda q: q[1])
        rows.append((int(cy), " ".join(q[0] for q in toks)))
    print(f"{LOG} [{tag}] OCR rows={rows}")
    return rows


def dump_children(dlg, tag, max_lines=80):
    from harness import mixing_util
    out = []
    for t, c, r, h in mixing_util.children(dlg):
        if t.strip() or c in ("Button", "CheckBox", "RadioButton"):
            out.append((c, t.strip()[:60], r))
    print(f"{LOG} [{tag}] children n={len(out)}")
    for row in out[:max_lines]:
        print(f"{LOG} [{tag}] child {row}")


def top_windows(pid):
    from harness import mixing_util
    return [(c, t, r, h) for c, t, r, h in mixing_util.toplevel(pid)]


def click_rect(rect, msg=False):
    from harness import winutil
    x, y = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
    winutil.user32.SetCursorPos(x, y)
    time.sleep(0.2)
    if msg:
        winutil.msg_click_screen(x, y)
    else:
        winutil.real_click_screen(x, y)
    time.sleep(0.8)


def main():
    import argparse
    import m7_common as m7
    import m8x_286_flush_destination_combo as c286
    from harness import mix_dialog_util as mdu, mixing_util
    from harness import process_panel as pp
    from harness import import_util
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_benchy={c286.add_benchy(session)}")
        time.sleep(1.5)
        print(f"{LOG} slots={c286.ensure_two_filaments(session)}")
        time.sleep(1.0)
        row = mdu._sidebar_title_row(session, "Color Mixing")
        print(f"{LOG} ColorMixing row={row}")
        if row and row[1]:
            # list any texted buttons around the row
            for t, c, r, h in mixing_util.children(session.hwnd):
                if c == "Button" and r[1] >= row[0][1] - 30 \
                        and r[3] <= row[0][3] + 30 and r[0] > 100:
                    print(f"{LOG} rowbtn text={t!r} rect={r}")
        # --- open Manage (text button) ---
        manage = None
        for t, c, r, h in mixing_util.children(session.hwnd):
            if t.strip().lower() == "manage":
                manage = (r, h)
                break
        print(f"{LOG} manage btn={manage}")
        if manage:
            import_util.hide_dim_overlays()
            click_rect(manage[0])
            time.sleep(1.2)
            print(f"{LOG} toplevel after Manage={top_windows(session.pid)}")
            md = None
            for c, t, r, h in top_windows(session.pid):
                if c == "#32770" and r[3] - r[1] > 200:
                    md = h
                    print(f"{LOG} Manage dialog cls={c} title={t!r} rect={r}")
                    break
            if md:
                dump_children(md, "manage")
                dump_rows(md, "manage")
                # cancel/close
                for txt in ("Cancel", "Close", "OK"):
                    btn = mdu.button_state(md, txt)
                    if btn:
                        click_rect(btn[0])
                        break
                else:
                    import winutil
                    winutil.close_window(md)
                time.sleep(1.0)
        # --- open Add Mix via + button ---
        import_util.hide_dim_overlays()
        dlg = mdu.open_add_mix_dialog(session)
        print(f"{LOG} add_mix dlg={hex(dlg) if dlg else None}")
        if dlg:
            title = mdu.dialog_title(session.pid, dlg)
            print(f"{LOG} add_mix title={title!r} rect={mdu.dialog_rect(session.pid, dlg)}")
            dump_children(dlg, "addmix")
            dump_rows(dlg, "addmix")
            print(f"{LOG} tabs active={mdu.active_tab(dlg)}")
            # switch to Gradient
            print(f"{LOG} click Gradient={mdu.click_tab(session, dlg, 'Gradient')} "
                  f"active={mdu.active_tab(dlg)}")
            time.sleep(0.8)
            dump_children(dlg, "grad")
            dump_rows(dlg, "grad")
            print(f"{LOG} combos={mdu.filament_combos(dlg)} legends={mdu.legend_pcts(dlg)}")
            # scroll content down and dump
            for i in range(3):
                panel = mdu.content_panel(dlg)
                if not panel:
                    break
                r, h = panel
                cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
                import ctypes
                lparam = (cy << 16) | (cx & 0xFFFF)
                mdu.user32.SendMessageW(h, 0x020A, (-360) << 16, lparam)
                time.sleep(0.4)
                dump_rows(dlg, f"grad_scroll{i}")
            mdu.click_button(session, dlg, "Cancel")
            time.sleep(1.0)
        # --- Process tabs search for mixing rows ---
        import m8x_238_export_gcode_gate as c238
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        sw = pp.advanced_switch(session)
        print(f"{LOG} advanced sw={sw} on={pp.advanced_on(session)}")
        if sw:
            click_rect(sw[0])
            time.sleep(1.2)
            print(f"{LOG} advanced after on={pp.advanced_on(session)}")
        for name, word in (("Multimaterial", "tower"), ("Others", "skirt")):
            ok = pp.click_tab(session, name, word)
            print(f"{LOG} tab {name}={ok}")
            if not ok:
                continue
            vp = pp.options_viewport(session)
            if vp:
                pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
                time.sleep(0.8)
            for i in range(18):
                hits = [t for t in pp.ocr_band(session)]
                # cluster quick
                txt = " ".join(w[0] for w in sorted(hits, key=lambda q: (q[2], q[1])))
                low = txt.lower()
                if any(k in low for k in ("bias", "cadence", "gradient", "dither",
                                          "subdivide", "local-z", "layer height a",
                                          "layer height b", "mixed")):
                    print(f"{LOG} [{name}][{i}] HIT {txt[:500]!r}")
                vp = pp.options_viewport(session)
                if not vp:
                    break
                pp.wheel_viewport(session, vp, 2, delta=-120)
                time.sleep(0.35)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
