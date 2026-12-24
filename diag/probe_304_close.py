#!/usr/bin/env python3
# probe_304_close.py — how to dismiss 2.5.0 picker popups (filament/process/machine).
import sys, time, argparse
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests")); sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))
LOG = "[p304c]"
NEW_EXE = r"C:\coil\apps\orca250_1220_94d7c44\Snapmaker_Orca\snapmaker-orca.exe"


def main():
    import cv2, numpy as np
    import m7_common as m7
    import m8_common as m8
    from harness import winutil, mix_dialog_util as mdu, process_panel as pp
    from m3_common import MIXED_3MF, boot_session, add_common_args

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    out_dir = Path(args.datadir).parent

    def shot(name=None):
        sw, sh, buf = winutil.screen_grab()
        img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4), cv2.COLOR_BGRA2BGR)
        if name:
            cv2.imwrite(str(out_dir / name), img)
        return img

    def click(x, y, hold=80, wait=0.8):
        winutil.user32.SetCursorPos(int(x), int(y)); time.sleep(0.2)
        winutil.real_click_screen(int(x), int(y), hold_ms=hold); time.sleep(wait)

    def panels(session):
        out = []
        for h, p in winutil.enum_windows():
            if p == session.pid and h != session.hwnd and winutil.window_class(h) == "wxWindowNR" \
                    and (winutil.window_title(h) or "").lower() == "panel":
                out.append((h, winutil.window_rect(h)))
        return out

    def show(tag, session):
        ps = panels(session)
        print(f"{LOG} {tag}: panels={[(hex(h), r) for h, r in ps]}")
        return ps

    def try_close(tag, session, combo_rect=None, row_text=None):
        show(tag + " before", session)
        # a) force foreground + real ESC
        winutil.force_set_foreground(session.hwnd); time.sleep(0.25)
        winutil.user32.keybd_event(0x1B, 0, 0, 0); time.sleep(0.08)
        winutil.user32.keybd_event(0x1B, 0, 2, 0); time.sleep(0.6)
        if not show(tag + " after_esc", session):
            return "esc"
        # b) click combo again
        if combo_rect:
            click((combo_rect[0] + combo_rect[2]) // 2, (combo_rect[1] + combo_rect[3]) // 2, 100, 1.0)
            if not show(tag + " after_combo_click", session):
                return "combo_click"
        # c) click a row in the popup (OCR match)
        ps = panels(session)
        if ps and row_text:
            xs0 = min(r[0] for _h, r in ps); ys0 = min(r[1] for _h, r in ps)
            xs1 = max(r[2] for _h, r in ps); ys1 = max(r[3] for _h, r in ps)
            img = shot(None)
            ws = mdu.ocr_words_img(img[max(0, ys0):ys1, max(0, xs0):xs1], scale=2, psm=6)
            cands = [(w[0], xs0 + w[1], ys0 + w[2], w[3], w[4]) for w in ws
                     if row_text.lower() in w[0].lower()]
            print(f"{LOG} {tag} row candidates={cands[:8]}")
            if cands:
                t, x, y, w, h = cands[0]
                click(x + w // 2, y + h // 2, 100, 1.2)
                if not show(tag + " after_row_click", session):
                    return f"row_click({t})"
                # second candidate maybe
                if len(cands) > 1:
                    t, x, y, w, h = cands[1]
                    click(x + w // 2, y + h // 2, 100, 1.2)
                    if not show(tag + " after_row_click2", session):
                        return f"row_click2({t})"
        # d) WM_KEYDOWN ESC to popup hwnd
        ps = panels(session)
        if ps:
            h = ps[0][0]
            winutil._send_msg(h, 0x0100, 0x1B, 1); time.sleep(0.05)
            winutil._send_msg(h, 0x0101, 0x1B, 0xC0000001); time.sleep(0.5)
            if not show(tag + " after_wm_esc", session):
                return "wm_esc"
        return None

    # ---- session A: filament picker ----
    args.datadir = out_dir / "p304_profile"
    args.exe = NEW_EXE
    session = boot_session(args, model=MIXED_3MF, fresh=False)
    try:
        m7.ensure_maximized(session); time.sleep(1.0)
        ok, frac = m8.wait_arrival(session)
        print(f"{LOG} A arrival={ok}")
        slots = m8.wait_slots(session)
        hit = next((s for s in slots if s["slot"] == 1), None)
        r = hit["combo"][1]
        click((r[0] + r[2]) // 2, (r[1] + r[3]) // 2, 100, 1.8)
        # hover Custom then attempt closes
        ws = mdu.ocr_words_img(shot(None), scale=2, psm=6)
        cust = [w for w in ws if w[0].lower() == "custom" and w[1] < 320]
        if cust:
            t, x, y, w, h = cust[0]
            winutil.user32.SetCursorPos(x + w // 2, y + h // 2); time.sleep(1.2)
        print(f"{LOG} A filament close strategy={try_close('fil', session, combo_rect=r, row_text='PETG')}")
        print(f"{LOG} A combo text after={m8.combo_text(hit['combo'][2])!r}")
    finally:
        session.close()
        print(f"{LOG} A closed")
    time.sleep(2.5)

    # ---- session B: process + machine pickers ----
    args.datadir = out_dir / "p304x_profile"
    session = boot_session(args, model=MIXED_3MF, fresh=False)
    try:
        m7.ensure_maximized(session); time.sleep(1.0)
        ok, frac = m8.wait_arrival(session)
        print(f"{LOG} B arrival={ok}")
        py = pp.process_row_y(session)
        prec = None; ptxt = None
        for t, c, r, h, lx, ly in pp.kids(session):
            if c == "wxWindowNR" and t.strip() and winutil.user32.IsWindowVisible(h) \
                    and py and py + 8 <= ly <= py + 70 and 20 <= lx <= 340 and (r[2] - r[0]) > 80:
                prec, ptxt = r, t.strip()
                break
        print(f"{LOG} B process combo={ptxt!r} rect={prec}")
        click((prec[0] + prec[2]) // 2, (prec[1] + prec[3]) // 2, 100, 1.6)
        shot("p304c_proc_open.png")
        print(f"{LOG} B process close strategy={try_close('proc', session, combo_rect=prec, row_text='Standard')}")
        # printer/machine picker
        cands = []
        for t, c, r, h, lx, ly in pp.kids(session):
            if c == "wxWindowNR" and winutil.user32.IsWindowVisible(h) \
                    and 130 <= ly <= 190 and lx < 360 and (r[2] - r[0]) > 60:
                cands.append((t.strip(), r))
        print(f"{LOG} B printer cands={cands[:4]}")
        pref = next((r for t, r in cands if "snapmaker" in t.lower() or "u1" in t.lower()), None) or cands[0][1]
        click((pref[0] + pref[2]) // 2, (pref[1] + pref[3]) // 2, 100, 1.6)
        shot("p304c_mach_open.png")
        print(f"{LOG} B machine close strategy={try_close('mach', session, combo_rect=pref, row_text='Snapmaker')}")
    finally:
        session.close()
        print(f"{LOG} B closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
