#!/usr/bin/env python3
# probe_288_calib6.py — after creating gradient mix, inspect Manage dialog,
# Edit Mix dialog and sidebar entry options for cadence/bias/gradient controls.
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p288f]"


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


def visible_texts(dlg):
    from harness import mixing_util, mix_dialog_util as mdu
    out = []
    for t, c, r, h in mixing_util.children(dlg):
        if t.strip() and mdu.user32.IsWindowVisible(h) \
                and r[2] - r[0] > 0 and r[3] - r[1] > 0:
            out.append((c, t.strip()[:70], r))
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
    from harness import mix_dialog_util as mdu, mixing_util, import_util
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
        ents = mdu.mix_entry_labels(session)
        print(f"{LOG} entries={[(a, b) for a, b, _ in ents]}")
        # --- Manage dialog ---
        manage = None
        for t, c, r, h in mixing_util.children(session.hwnd):
            if t.strip().lower() == "manage":
                manage = (r, h)
                break
        print(f"{LOG} manage={manage}")
        if manage:
            import_util.hide_dim_overlays()
            click_rect(manage[0])
            time.sleep(1.2)
            md = None
            for c, t, r, h in mixing_util.toplevel(session.pid):
                if c == "#32770" and "Manage" in t:
                    md = h
                    print(f"{LOG} manage dlg title={t!r} rect={r}")
                    break
            if md:
                print(f"{LOG} manage visible texts={visible_texts(md)}")
                print(f"{LOG} manage ocr={ocr_rows_dlg(md)}")
                btn = mdu.button_state(md, "Cancel")
                if btn:
                    click_rect(btn[0])
                time.sleep(1.0)
        # --- Edit Mix dialog ---
        ents = mdu.mix_entry_labels(session)
        if ents:
            r = ents[0][1]
            import_util.hide_dim_overlays()
            click_rect(r)
            time.sleep(1.2)
            ed = mdu.find_mix_dialog(session.pid, timeout_s=4.0)
            print(f"{LOG} edit dlg={hex(ed) if ed else None} "
                  f"title={mdu.dialog_title(session.pid, ed) if ed else None}")
            if ed:
                print(f"{LOG} edit visible texts={visible_texts(ed)}")
                print(f"{LOG} edit ocr={ocr_rows_dlg(ed)}")
                # switch to Ratio and inspect
                mdu.click_tab(session, ed, "Ratio")
                time.sleep(0.8)
                print(f"{LOG} edit ratio ocr={ocr_rows_dlg(ed)}")
                mdu.click_tab(session, ed, "Cycle")
                time.sleep(0.8)
                print(f"{LOG} edit cycle ocr={ocr_rows_dlg(ed)}")
                mdu.click_button(session, ed, "Cancel")
                time.sleep(1.0)
        # --- entry options menu ---
        ents = mdu.mix_entry_labels(session)
        if ents:
            mb = mdu.entry_menu_button(session, ents[0][1])
            print(f"{LOG} entry menu btn={mb}")
            if mb:
                click_rect(mb[0])
                time.sleep(0.8)
                # dump top-level menus
                for t in mixing_util.toplevel(session.pid):
                    print(f"{LOG} top after menu={t[:3]}")
                import ctypes
                user32 = ctypes.WinDLL("user32")
                def menu_items(hmenu):
                    n = user32.GetMenuItemCount(ctypes.c_void_p(hmenu))
                    out = []
                    for i in range(max(0, n)):
                        buf = ctypes.create_unicode_buffer(128)
                        user32.GetMenuStringW(ctypes.c_void_p(hmenu), i, buf, 128, 0x400)
                        if buf.value:
                            out.append(buf.value)
                    return out
                for c, t, r, h in mixing_util.toplevel(session.pid):
                    if c == "#32768":
                        print(f"{LOG} menu hwnd=0x{h:x} items={menu_items(h)}")
                # esc close
                mdu._send_keys([(0x1B, False), (0x1B, True)])
                time.sleep(0.5)
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
