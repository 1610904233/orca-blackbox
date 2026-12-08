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
        tops = list(mixing_util.toplevel(session.pid))
        print(f"{LOG} tops after bed combo: {[(c, t, r) for c, t, r, _h in tops]}")
        pop = next(((c, t, r, h) for c, t, r, h in tops
                    if c == "wxWindowNR" and t == "panel"
                    and (r[2] - r[0]) > 200 and (r[3] - r[1]) > 50), None)
        print(f"{LOG} bed popup={pop and (pop[1], pop[2])}")
        if pop:
            pw, ph, pbgra = winutil.capture_window(pop[3])
            pimg = __import__("numpy").frombuffer(
                pbgra, __import__("numpy").uint8).reshape(ph, pw, 4)[:, :, :3]
            words = mdu.ocr_words_img(pimg, scale=3)
            print(f"{LOG} bed popup words: "
                  f"{[(w[0], w[1], w[2]) for w in words][:40]}")
            rows = {}
            for w in words:
                rows.setdefault(round(w[2] / 10) * 10, []).append(w)
            for ry, ws in sorted(rows.items()):
                print(f"{LOG} bed row y={ry}: "
                      f"{' '.join(x[0] for x in sorted(ws, key=lambda z: z[1]))}")
            pick = next((ry for ry, ws in sorted(rows.items())
                         if any(k in " ".join(x[0] for x in ws).lower()
                                for k in ("smooth", "graphic"))), None)
            if pick is None:
                print(f"{LOG} no alternate bed type row")
            else:
                bx = pop[2][0] + 100
                by = pop[2][1] + pick + 10
                print(f"{LOG} select alternate bed row y={pick} at ({bx},{by})")
                winutil.real_click_screen(bx, by)
                time.sleep(1.5)
                import cv2
                import numpy as np
                sw, sh, sbgra = winutil.capture_window(session.hwnd)
                simg = np.frombuffer(sbgra, np.uint8).reshape(sh, sw, 4)[:, :, :3]
                cv2.imwrite(str(HERE / "artifacts" / "probe237p_after_bed.png"),
                            simg)
                print(f"{LOG} snapped after_bed.png")

        # 2) dump the printer row and find the save button by tooltip
        cands = []
        for t, c, r, h, lx, ly in pp.kids(session):
            if not (120 <= ly <= 200 and lx > 250
                    and winutil.user32.IsWindowVisible(h)):
                continue
            print(f"{LOG} printer-row child {t!r} cls={c!r} "
                  f"rect={r} local=({lx},{ly})")
            w, hh = r[2] - r[0], r[3] - r[1]
            if 8 <= w <= 60 and 8 <= hh <= 40:
                cands.append((r, h))
        save = None
        for r, h in cands:
            tip = m5g.hover_tooltip(session, r)
            print(f"{LOG} after dirty btn {r} tip={tip!r}")
            if "save" in tip.lower():
                save = (r, h, tip)
                break
        if save is None:
            # Owner-drawn printer-row icons have no child HWND; hover a grid
            # around the preset row and read the app tooltip.
            for gx in range(280, 426, 20):
                for gy in range(135, 181, 12):
                    tip = m5g.hover_tooltip(
                        session, (gx, gy, gx + 18, gy + 18))
                    if tip:
                        print(f"{LOG} hover ({gx},{gy}) tip={tip!r}")
                    if "save" in (tip or "").lower():
                        save = ((gx, gy, gx + 18, gy + 18), 0, tip)
                        break
                if save:
                    break
        if save is None:
            # Open the Printer settings dialog via the measured pencil icon.
            winutil.real_click_screen(383, 158)
            time.sleep(1.8)
            tops = list(mixing_util.toplevel(session.pid))
            print(f"{LOG} tops after pencil: "
                  f"{[(c, t, r) for c, t, r, _h in tops]}")
            dlg = next((h for c, t, r, h in tops
                        if c == "#32770"
                        and "printer settings" in (t or "").lower()), None)
            print(f"{LOG} settings dialog={dlg}")
            if dlg:
                kids = list(mixing_util.children(dlg))
                for t, c, r, h in kids:
                    print(f"{LOG} settings child {t!r} cls={c!r} {r}")
                import cv2
                import numpy as np
                dw, dh, dbgra = winutil.capture_window(dlg)
                dimg = np.frombuffer(dbgra, np.uint8).reshape(
                    dh, dw, 4)[:, :, :3]
                cv2.imwrite(
                    str(HERE / "artifacts" / "probe237p_settings_dialog.png"),
                    dimg)
                for t, c, r, h in kids:
                    if not winutil.user32.IsWindowVisible(h):
                        continue
                    w, hh = r[2] - r[0], r[3] - r[1]
                    if 8 <= w <= 60 and 8 <= hh <= 40:
                        tip = m5g.hover_tooltip(session, r)
                        print(f"{LOG} settings ctl {t!r} {c!r} {r} "
                              f"tip={tip!r}")
                        if "save" in (tip or "").lower():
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
