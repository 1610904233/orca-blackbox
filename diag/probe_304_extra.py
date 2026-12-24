#!/usr/bin/env python3
# probe_304_extra.py — old 2.4.2: save user PROCESS + MACHINE presets;
# new 2.5.0 on same datadir: files + UI list discovery for all three kinds.
import sys, time, json, argparse
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests")); sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))
LOG = "[p304x]"
OLD_EXE = r"C:\coil\apps\orca242_latest\Snapmaker_Orca\snapmaker-orca.exe"
NEW_EXE = r"C:\coil\apps\orca250_1220_94d7c44\Snapmaker_Orca\snapmaker-orca.exe"
PROC_NAME = "Z304PROCESS"
MACH_NAME = "Z304MACHINE"


def patch_archiver(tag):
    from harness import shot_archive
    if not hasattr(shot_archive, "_orig_start_archiver"):
        shot_archive._orig_start_archiver = shot_archive.start_archiver
    orig = shot_archive._orig_start_archiver

    def named(session, name, interval=3.0, out_root=None):
        return orig(session, f"{name}_{tag}", interval=interval, out_root=out_root)
    shot_archive.start_archiver = named


def main():
    import cv2, numpy as np
    import m7_common as m7
    import m8_common as m8
    import m5g_preset_manage as m5g
    from harness import winutil, export_util, mix_dialog_util as mdu, process_panel as pp
    from m3_common import MIXED_3MF, boot_session, add_common_args

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    out_dir = Path(args.datadir).parent
    datadir = out_dir / "p304x_profile"
    args.datadir = datadir

    def shot(name=None):
        sw, sh, buf = winutil.screen_grab()
        img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4), cv2.COLOR_BGRA2BGR)
        if name:
            cv2.imwrite(str(out_dir / name), img)
        return img

    def click(x, y, hold=80, wait=0.8):
        winutil.user32.SetCursorPos(int(x), int(y)); time.sleep(0.2)
        winutil.real_click_screen(int(x), int(y), hold_ms=hold); time.sleep(wait)

    def pid_windows(session, skip=()):
        out = []
        for h, p in winutil.enum_windows():
            if p != session.pid or h in skip:
                continue
            out.append((h, winutil.window_class(h), winutil.window_title(h),
                        winutil.window_rect(h)))
        return out

    def child_exact_hwnd(hwnd, text):
        for t, r, h in export_util._children_texts(hwnd):
            if t.strip() == text and winutil.user32.IsWindowVisible(h):
                return r, h
        return None, None

    def handle_save_preset(session, cand, name):
        print(f"{LOG} save dlg title={cand[1]!r} rect={cand[2]}")
        for t2, r2, h2 in export_util._children_texts(cand[3]):
            print(f"{LOG}   child {winutil.window_class(h2)!r} {t2!r} {r2} "
                  f"vis={bool(winutil.user32.IsWindowVisible(h2))}")
        er, eh = None, None
        for t2, r2, h2 in export_util._children_texts(cand[3]):
            if winutil.window_class(h2) == "Edit" and winutil.user32.IsWindowVisible(h2):
                er, eh = r2, h2
                break
        print(f"{LOG} name edit={er} {eh} text={winutil.edit_text(eh) if eh else None!r}")
        if eh:
            winutil.force_set_foreground(cand[3]); time.sleep(0.3)
            click((er[0] + er[2]) // 2, (er[1] + er[3]) // 2, 80, 0.4)
            mdu._send_keys([(0x11, False), (0x41, False), (0x41, True), (0x11, True)])
            time.sleep(0.15)
            mdu._send_keys([(0x2E, False), (0x2E, True)])
            time.sleep(0.2)
            mdu._send_chars(name)
            time.sleep(0.4)
            print(f"{LOG} name typed={winutil.edit_text(eh)!r}")
        rr, _rh = child_exact_hwnd(cand[3], "User Preset")
        print(f"{LOG} User Preset={rr}")
        if rr:
            click((rr[0] + rr[2]) // 2, (rr[1] + rr[3]) // 2, 80, 0.5)
        okr, _okh = child_exact_hwnd(cand[3], "OK")
        print(f"{LOG} OK={okr}")
        if okr:
            click((okr[0] + okr[2]) // 2, (okr[1] + okr[3]) // 2, 80, 3.0)

    # ============ old 2.4.2 ============
    patch_archiver("old")
    args.exe = OLD_EXE
    session = boot_session(args, model=MIXED_3MF, fresh=True)
    try:
        m7.ensure_maximized(session); time.sleep(1.0)
        ok, frac = m8.wait_arrival(session)
        print(f"{LOG} [old] arrival={ok} frac={frac:.3f}")
        shot("p304x_old_main.png")
        print(f"{LOG} [old] process_row_y={pp.process_row_y(session)}")
        # --- dirty layer height 0.4 -> 0.3 ---
        try:
            pp.ensure_advanced(session, want=True)
            tab_ok = pp.click_tab(session, "Quality", "height")
            hit = pp.wait_float_edit(session)
            print(f"{LOG} [old] tab_ok={tab_ok} hit={hit}")
            if hit:
                r, h, old = hit
                new = pp.real_edit_set(session, r, h, "0.3")
                pp.neutralize_focus(session)
                print(f"{LOG} [old] layer height {old}->{new}")
        except Exception as exc:                                   # noqa: BLE001
            print(f"{LOG} [old] dirty exc={exc!r}")
        time.sleep(2.0)
        shot("p304x_old_dirty.png")
        # --- process save icon ---
        btns = m5g.preset_row_buttons(session)
        print(f"{LOG} [old] process row buttons={btns}")
        # try tooltip search for save button
        r, h, tip = m5g.find_button_by_tooltip(session, "save")
        print(f"{LOG} [old] save btn={r} hwnd={h} tip={tip!r}")
        if not r:
            # fallback: try each button until a dialog appears
            for rr, hh in btns:
                click((rr[0] + rr[2]) // 2, (rr[1] + rr[3]) // 2, 80, 1.6)
                nw = pid_windows(session, skip=(session.hwnd,))
                print(f"{LOG} [old] click btn {rr} -> new={nw}")
                if nw:
                    r = rr
                    break
                for t2, r2, h2 in export_util._children_texts(session.hwnd):
                    pass
                # dismiss any dialog? none if no new
        proc_saved = None
        if r:
            if not h or not tip:
                # click the save icon rect we found via tooltip/fallback
                pass
            else:
                click((r[0] + r[2]) // 2, (r[1] + r[3]) // 2, 80, 1.6)
            nw = pid_windows(session, skip=(session.hwnd,))
            print(f"{LOG} [old] after save click new={nw}")
            if nw:
                h2, cls2, title2, rect2 = nw[0]
                cand = (cls2, title2, rect2, h2)
                shot("p304x_old_proc_save_dialog.png")
                handle_save_preset(session, cand, PROC_NAME)
                proc_saved = cand
                print(f"{LOG} [old] proc dialog visible={bool(winutil.user32.IsWindowVisible(h2))}")
        pjson = datadir / "user" / "default" / "process" / f"{PROC_NAME}.json"
        print(f"{LOG} [old] process json exists={pjson.exists()}")
        if pjson.exists():
            print(f"{LOG} [old] process json={pjson.read_text(encoding='utf-8', errors='replace')[:500]}")
        print(f"{LOG} [old] process combo text={m5g.preset_row_text(session)!r}")
        shot("p304x_old_after_proc.png")

        # --- machine: pencil -> Printer settings -> edit Printable height -> save ---
        click(383, 158, 100, 1.8)
        pd = export_util.wait_toplevel(
            session.pid, lambda c, t, r2: c == "#32770" and "printer" in (t or "").lower(),
            timeout_s=5.0)
        print(f"{LOG} [old] printer settings dlg={pd}")
        shot("p304x_old_printer_dlg.png")
        if pd:
            img = shot(None)
            drect = pd[2]
            crop = img[drect[1]:drect[3], drect[0]:drect[2]]
            ws = mdu.ocr_words_img(crop, scale=2, psm=6)
            labs = [(w[0], drect[0] + w[1], drect[1] + w[2], w[3], w[4])
                    for w in ws if any(k in w[0].lower() for k in ("printable", "height", "width", "depth"))]
            print(f"{LOG} [old] printer dlg label words={labs[:20]}")
            kids = export_util._children_texts(pd[3])
            edits = [(r, h, winutil.edit_text(h)) for t, r, h in kids
                     if winutil.window_class(h) == "Edit" and winutil.user32.IsWindowVisible(h)]
            print(f"{LOG} [old] printer dlg edits={edits[:20]}")
            # choose Printable height label + nearest edit to the right
            lab = next((l for l in labs if "printable" in l[0].lower()), None)
            target = None
            if lab:
                lx, ly = lab[1], lab[2] + lab[4] // 2
                cands = sorted(edits, key=lambda e: abs(((e[0][1] + e[0][3]) // 2) - ly))
                print(f"{LOG} [old] printable label={lab} nearest edits={cands[:3]}")
                if cands and abs(((cands[0][0][1] + cands[0][0][3]) // 2) - ly) < 20:
                    target = cands[0]
            if target:
                er, eh, eold = target
                winutil.force_set_foreground(pd[3]); time.sleep(0.2)
                click((er[0] + er[2]) // 2, (er[1] + er[3]) // 2, 80, 0.4)
                mdu._send_keys([(0x11, False), (0x41, False), (0x41, True), (0x11, True)])
                time.sleep(0.15)
                mdu._send_keys([(0x2E, False), (0x2E, True)])
                time.sleep(0.2)
                mdu._send_chars("240")
                time.sleep(0.3)
                mdu._send_keys([(0x0D, False), (0x0D, True)])
                time.sleep(0.6)
                print(f"{LOG} [old] printable height {eold!r}->{winutil.edit_text(eh)!r}")
            else:
                print(f"{LOG} [old] printable height edit not matched")
            # find header save icon button
            icons = [(r, h) for t, r, h in kids
                     if winutil.window_class(h) == "Button"
                     and (r[2] - r[0]) in range(14, 20) and (r[3] - r[1]) in range(24, 30)
                     and r[1] < drect[1] + 110]
            print(f"{LOG} [old] printer dlg icons={[(r, bool(winutil.user32.IsWindowEnabled(h))) for r, h in icons]}")
            icons.sort(key=lambda c: (abs(((c[0][0] + c[0][2]) // 2) - 1184), -c[0][0]))
            mach_saved = None
            for rr, hh in icons:
                click((rr[0] + rr[2]) // 2, (rr[1] + rr[3]) // 2, 80, 1.8)
                nw = pid_windows(session, skip=(session.hwnd, pd[3]))
                print(f"{LOG} [old] machine icon click {rr} -> new={nw}")
                if nw:
                    h2, cls2, title2, rect2 = nw[0]
                    cand = (cls2, title2, rect2, h2)
                    shot("p304x_old_mach_save_dialog.png")
                    handle_save_preset(session, cand, MACH_NAME)
                    mach_saved = cand
                    break
            # close printer settings dialog
            cr, ch = child_exact_hwnd(pd[3], "Cancel")
            if cr:
                click((cr[0] + cr[2]) // 2, (cr[1] + cr[3]) // 2, 80, 1.2)
            else:
                winutil.close_window(pd[3]); time.sleep(1.0)
            print(f"{LOG} [old] printer dlg closed={not bool(winutil.user32.IsWindowVisible(pd[3]))}")
        mjson = datadir / "user" / "default" / "machine" / f"{MACH_NAME}.json"
        print(f"{LOG} [old] machine json exists={mjson.exists()}")
        if mjson.exists():
            print(f"{LOG} [old] machine json={mjson.read_text(encoding='utf-8', errors='replace')[:500]}")
        shot("p304x_old_after_machine.png")
        # list all user preset files
        for kind in ("filament", "process", "machine"):
            root = datadir / "user" / "default" / kind
            print(f"{LOG} [old] user/{kind}: {sorted(p.name for p in root.iterdir()) if root.exists() else None}")
    finally:
        session.close()
        print(f"{LOG} [old] closed")
    time.sleep(3.0)

    # ============ new 2.5.0 ============
    patch_archiver("new")
    args.exe = NEW_EXE
    session = boot_session(args, model=MIXED_3MF, fresh=False)
    try:
        m7.ensure_maximized(session); time.sleep(1.0)
        ok, frac = m8.wait_arrival(session)
        print(f"{LOG} [new] arrival={ok} frac={frac:.3f}")
        shot("p304x_new_main.png")
        for kind, nm in (("filament", "Z304USERFIL"), ("process", PROC_NAME), ("machine", MACH_NAME)):
            root = datadir / "user" / "default" / kind
            files = sorted(p.name for p in root.iterdir()) if root.exists() else None
            print(f"{LOG} [new] user/{kind} files={files}")
        # --- process list ---
        py = pp.process_row_y(session)
        print(f"{LOG} [new] process_row_y={py}")
        ptxt = None
        prec = None
        for t, c, r, h, lx, ly in pp.kids(session):
            if c == "wxWindowNR" and t.strip() and winutil.user32.IsWindowVisible(h) \
                    and py and py + 8 <= ly <= py + 70 and 20 <= lx <= 340 and (r[2] - r[0]) > 80:
                ptxt, prec, phwnd = t.strip(), r, h
                break
        print(f"{LOG} [new] process combo text={ptxt!r} rect={prec} hwnd={phwnd if prec else None}")
        if prec:
            click((prec[0] + prec[2]) // 2, (prec[1] + prec[3]) // 2, 100, 1.6)
            shot("p304x_new_proc1.png")
            for h, cls, t, rr in pid_windows(session):
                print(f"{LOG} [new] proc win cls={cls!r} title={t!r} rect={rr}")
            img = shot(None)
            ws = mdu.ocr_words_img(img, scale=2, psm=6)
            toks = [w[0] for w in ws]
            print(f"{LOG} [new] proc open hit={[t for t in toks if PROC_NAME.lower() in t.lower()]}")
            print(f"{LOG} [new] proc open kw={[t for t in toks if any(k in t.lower() for k in ('user','preset','z304','system'))][:50]}")
            winutil.user32.keybd_event(0x1B, 0, 0, 0); time.sleep(0.06)
            winutil.user32.keybd_event(0x1B, 0, 2, 0); time.sleep(0.5)
        # --- printer/machine list ---
        mtxt = None
        mrec = None
        for t, c, r, h, lx, ly in pp.kids(session):
            if c == "wxWindowNR" and t.strip() and winutil.user32.IsWindowVisible(h) \
                    and 130 <= ly <= 185 and lx < 360 and (r[2] - r[0]) > 60:
                mtxt, mrec = t.strip(), r
                break
        print(f"{LOG} [new] printer combo text={mtxt!r} rect={mrec}")
        if mrec:
            click((mrec[0] + mrec[2]) // 2, (mrec[1] + mrec[3]) // 2, 100, 1.6)
            shot("p304x_new_mach1.png")
            for h, cls, t, rr in pid_windows(session):
                print(f"{LOG} [new] mach win cls={cls!r} title={t!r} rect={rr}")
            img = shot(None)
            ws = mdu.ocr_words_img(img, scale=2, psm=6)
            toks = [w[0] for w in ws]
            print(f"{LOG} [new] mach open hit={[t for t in toks if MACH_NAME.lower() in t.lower()]}")
            print(f"{LOG} [new] mach open kw={[t for t in toks if any(k in t.lower() for k in ('user','preset','z304','snapmaker'))][:60]}")
            winutil.user32.keybd_event(0x1B, 0, 0, 0); time.sleep(0.06)
            winutil.user32.keybd_event(0x1B, 0, 2, 0); time.sleep(0.5)
    finally:
        session.close()
        print(f"{LOG} [new] closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
