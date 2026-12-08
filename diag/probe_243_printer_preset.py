#!/usr/bin/env python3
# probe_243_printer_preset.py — explore: change Bed type, save a USER printer
# preset, then check whether Printer presets(.zip) lists it. Not a baseline case.
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[probe237p]"
NAME = "m8x_237_printer"


def printer_row_buttons(session):
    from harness import process_panel as pp
    from harness import winutil
    out = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "Button" or t.strip() or not winutil.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        if 10 <= w <= 40 and 8 <= hh <= 32 and 120 <= ly <= 200 and lx > 250:
            out.append((r, h))
    out.sort(key=lambda rh: rh[0][0])
    return out


def main() -> int:
    import argparse

    import m7_common as m7
    import m5g_preset_manage as m5g
    from harness import mix_dialog_util as mdu
    from harness import mixing_util, process_panel as pp, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    datadir = Path(args.datadir)
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        time.sleep(2.0)
        btns = printer_row_buttons(session)
        print(f"{LOG} printer row buttons: {[r for r, _h in btns]}")
        tips = []
        for r, h in btns:
            tip = m5g.hover_tooltip(session, r)
            tips.append((r, tip))
            print(f"{LOG} btn {r} tip={tip!r}")

        # 1) change Bed type (sidebar combo at 190,209 in the maximized 1920
        #    layout; the screenshot-anchored position).
        winutil.real_click_screen(190, 209)
        time.sleep(1.2)
        print(f"{LOG} tops after bed combo: "
              f"{[(c, t, r) for c, t, r, _h in mixing_util.toplevel(session.pid)]}")
        img = m7.capture_bgr(session)
        words = mdu.ocr_words_img(img[190:520, 0:430], scale=3)
        print(f"{LOG} bed popup words: "
              f"{[(w[0], w[1], w[2] + 190) for w in words][:40]}")
        target = next((w for w in words
                       if any(k in w[0].lower()
                              for k in ("high temp", "cool", "engineering",
                                        "smooth"))), None)
        if target is None:
            print(f"{LOG} no alternate bed type found")
        else:
            bx = target[1] + target[3] // 2
            by = target[2] + 190 + target[4] // 2
            print(f"{LOG} select bed type {target[0]!r} at ({bx},{by})")
            winutil.real_click_screen(bx, by)
            time.sleep(1.5)

        # 2) find the printer-preset save button by tooltip
        save = None
        for r, h in printer_row_buttons(session):
            tip = m5g.hover_tooltip(session, r)
            print(f"{LOG} after dirty btn {r} tip={tip!r}")
            if "save" in tip.lower():
                save = (r, h, tip)
                break
        print(f"{LOG} save button={save}")
        if save:
            known = pp.top_dialog_set(session)
            m5g.real_click(save[0])
            dlg, title = m5g.wait_new_dialog(session, known)
            print(f"{LOG} save dialog={title!r} {dlg}")
            if dlg:
                er, eh = m5g.dialog_edit(dlg)
                print(f"{LOG} name edit={er} {eh}")
                if eh:
                    m5g.real_click(er)
                    time.sleep(0.3)
                    mdu._send_keys([(0x11, False), (0x41, False),
                                    (0x41, True), (0x11, True)])
                    mdu._send_keys([(0x2E, False), (0x2E, True)])
                    time.sleep(0.2)
                    mdu._send_chars(NAME)
                    time.sleep(0.4)
                rr, _rh = m5g.dialog_child_exact(dlg, "User Preset")
                if rr:
                    m5g.real_click(rr)
                    time.sleep(0.5)
                    print(f"{LOG} User Preset radio clicked")
                okr, _okh = m5g.dialog_child_exact(dlg, "OK")
                if okr:
                    m5g.real_click(okr)
                    time.sleep(2.5)

        # 3) verify the user machine preset json + the modified value
        mp = datadir / "user" / "default" / "machine" / f"{NAME}.json"
        print(f"{LOG} machine json={mp} exists={mp.exists()}")
        if mp.exists():
            data = json.loads(mp.read_text(encoding="utf-8",
                                            errors="replace"))
            print(f"{LOG} machine name={data.get('name')!r} "
                  f"curr_bed_type={data.get('curr_bed_type')!r}")
            print(f"{LOG} machine keys={sorted(data)[:40]}")

        # 4) does Printer presets(.zip) now list the user preset?
        import m8x_237_export_preset_bundle as c237
        from harness import export_util
        dlg2 = c237.open_export_dialog(session)
        print(f"{LOG} export dialog={dlg2}")
        if dlg2:
            kids = export_util._children_texts(dlg2)
            label = next(((t, r) for t, r, _h in kids
                          if "printer presets" in (t or "").lower()), None)
            print(f"{LOG} printer presets label={label}")
            if label:
                lr = label[1]
                winutil.real_click_screen(lr[0] - 14,
                                          (lr[1] + lr[3]) // 2)
                time.sleep(2.0)
                kids = export_util._children_texts(dlg2)
                print(f"{LOG} dialog after printer radio:")
                for t, r, h in kids:
                    print(f"{LOG}   {t!r} {winutil.window_class(h)!r} {r}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
