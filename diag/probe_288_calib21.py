#!/usr/bin/env python3
# probe_288_calib21.py — devmode Edit Mix dialog check + Objects scope
# Multimaterial rows check.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p288u]"


def ocr_rows_dlg(dlg):
    from harness import mix_dialog_util as mdu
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
    return rows


def ocr_rows(session):
    from harness import process_panel as pp
    items = sorted(pp.ocr_band(session), key=lambda q: q[2] + q[4] / 2)
    groups = []
    for w, x, y, ww, hh in items:
        cy = y + hh / 2
        if groups and abs(cy - groups[-1][0]) <= 9:
            groups[-1][1].append((w, x, y, ww, hh))
            groups[-1][0] = sum(t[2] + t[4] / 2
                                for t in groups[-1][1]) / len(groups[-1][1])
        else:
            groups.append([cy, [(w, x, y, ww, hh)]])
    out = []
    for cy, v in groups:
        toks = sorted(v, key=lambda q: q[1])
        out.append((int(cy), " ".join(t[0] for t in toks)))
    return out


def click_rect(rect):
    from harness import winutil
    x, y = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
    winutil.user32.SetCursorPos(x, y)
    time.sleep(0.2)
    winutil.real_click_screen(x, y)
    time.sleep(0.8)


def main():
    import argparse
    import m7_common as m7
    import m8x_286_flush_destination_combo as c286
    import m8x_283_wipe_tower_combo as c283
    from harness import mix_dialog_util as mdu, import_util, process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        c286.add_benchy(session)
        time.sleep(1.5)
        c286.ensure_two_filaments(session)
        time.sleep(1.0)
        import_util.hide_dim_overlays()
        dlg = mdu.open_add_mix_dialog(session)
        if dlg:
            mdu.click_tab(session, dlg, "Gradient")
            time.sleep(0.8)
            mdu.click_button(session, dlg, "OK")
            time.sleep(2.0)
        print(f"{LOG} devmode={c283.enable_developer_mode(session)}")
        time.sleep(1.5)
        ents = mdu.mix_entry_labels(session)
        print(f"{LOG} entries={[(a, b) for a, b, _ in ents]}")
        # Edit Mix dialog under devmode
        if ents:
            import_util.hide_dim_overlays()
            click_rect(ents[0][1])
            time.sleep(1.0)
            ed = mdu.find_mix_dialog(session.pid, timeout_s=4.0)
            print(f"{LOG} edit={hex(ed) if ed else None} "
                  f"title={mdu.dialog_title(session.pid, ed) if ed else None}")
            if ed:
                print(f"{LOG} edit grad ocr={ocr_rows_dlg(ed)}")
                mdu.click_tab(session, ed, "Ratio")
                time.sleep(0.8)
                print(f"{LOG} edit ratio ocr={ocr_rows_dlg(ed)}")
                mdu.click_button(session, ed, "Cancel")
                time.sleep(1.0)
        # Objects scope
        print(f"{LOG} tab mm={pp.click_tab(session, 'Multimaterial', 'tower')}")
        time.sleep(1.0)
        # click Objects pill via OCR
        words = mdu.ocr_words_img(__import__("harness.process_panel", fromlist=["capture_bgr"]).capture_bgr(session), scale=3)
        obj = mdu.word_rect(words, "Objects", y_max=580)
        print(f"{LOG} Objects word={obj}")
        if obj:
            x, y, w, h = obj
            from harness import winutil
            sx, sy = winutil.client_to_screen(session.hwnd, x + w // 2, y + h // 2)
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.2)
            winutil.real_click_screen(sx, sy)
            time.sleep(1.0)
        print(f"{LOG} tab mm objects={pp.click_tab(session, 'Multimaterial', 'tower', timeout_s=20.0)}")
        time.sleep(1.0)
        pp.neutralize_focus(session)
        vp = pp.options_viewport(session)
        if vp:
            pp.wheel_viewport(session, vp, 80, delta=-120)
            time.sleep(1.2)
        print(f"{LOG} objects mm bottom={ocr_rows(session)}")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
