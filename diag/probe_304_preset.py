#!/usr/bin/env python3
# probe_304_preset.py — old 2.4.2: create custom user filament preset; close;
# new 2.5.0 on same datadir: check preset persistence in files + filament list.
import sys, time, json, argparse
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests")); sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))
LOG = "[p304]"
OLD_EXE = r"C:\coil\apps\orca242_latest\Snapmaker_Orca\snapmaker-orca.exe"
NEW_EXE = r"C:\coil\apps\orca250_1220_94d7c44\Snapmaker_Orca\snapmaker-orca.exe"
PRESET_NAME = "Z304USERFIL"


def patch_archiver(tag):
    from harness import shot_archive
    orig = shot_archive.start_archiver

    def named(session, name, interval=3.0, out_root=None):
        return orig(session, f"{name}_{tag}", interval=interval, out_root=out_root)
    shot_archive.start_archiver = named


def main():
    import cv2, numpy as np
    import m7_common as m7
    import m8_common as m8
    import m8x_123_softening_temp as c123
    import m5g_preset_manage as m5g
    from harness import winutil, export_util, mix_dialog_util as mdu
    from m3_common import MIXED_3MF, boot_session, add_common_args

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    out_dir = Path(args.datadir).parent
    datadir = out_dir / "p304_profile"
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

    def dump_dir(tag):
        root = datadir / "user" / "default" / "filament"
        files = sorted(root.rglob("*")) if root.exists() else []
        print(f"{LOG} [{tag}] filament user dir exists={root.exists()} n={len(files)}")
        for p in files:
            if p.is_file():
                print(f"{LOG} [{tag}]   {p.name} size={p.stat().st_size}")
        return files

    def list_pid_windows(session, skip=()):
        out = []
        for h, p in winutil.enum_windows():
            if p != session.pid or h in skip:
                continue
            out.append((h, winutil.window_class(h), winutil.window_title(h),
                        winutil.window_rect(h)))
        return out

    def open_editor(session, slot):
        slots = m8.wait_slots(session)
        print(f"{LOG} slots={[(s['slot'], (s['combo'][0] if s.get('combo') else None), s.get('picker')) for s in slots]}")
        hit = next((s for s in slots if s["slot"] == slot), None)
        if not hit or not hit.get("picker"):
            return None, slots
        r = hit["picker"]
        cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        print(f"{LOG} slot{slot} picker rect={r} center=({cx},{cy})")
        click(cx, cy, 100, 1.2)
        menu = export_util.wait_toplevel(session.pid, lambda c, t, r2: c == "#32768", timeout_s=2.5)
        print(f"{LOG} picker click menu={menu}")
        if menu:
            mr = menu[2]
            click(mr[0] + 20, mr[1] + 12, 80, 1.5)
            dlg = export_util.wait_toplevel(
                session.pid,
                lambda c, t, r2: c == "#32770" and "material" in (t or "").lower(),
                timeout_s=6.0)
            print(f"{LOG} editor dialog={dlg}")
            return dlg, slots
        m7.dismiss_menus(session)
        return None, slots

    def find_edit_child(hwnd):
        for t, r, h in export_util._children_texts(hwnd):
            if winutil.window_class(h) == "Edit" and winutil.user32.IsWindowVisible(h):
                return r, h
        return None, None

    def handle_save_dialog(session, cand, name):
        for t2, r2, h2 in export_util._children_texts(cand[3]):
            print(f"{LOG}   child {winutil.window_class(h2)!r} {t2!r} {r2} "
                  f"vis={bool(winutil.user32.IsWindowVisible(h2))}")
        er, eh = find_edit_child(cand[3])
        print(f"{LOG} name edit rect={er} hwnd={eh} text={winutil.edit_text(eh) if eh else None!r}")
        if eh:
            winutil.force_set_foreground(cand[3]); time.sleep(0.3)
            click((er[0] + er[2]) // 2, (er[1] + er[3]) // 2, 80, 0.4)
            mdu._send_keys([(0x11, False), (0x41, False), (0x41, True), (0x11, True)])
            time.sleep(0.15)
            mdu._send_keys([(0x2E, False), (0x2E, True)])
            time.sleep(0.2)
            mdu._send_chars(name)
            time.sleep(0.4)
            print(f"{LOG} name edit after typing={winutil.edit_text(eh)!r}")
        def child_exact(hwnd, text):
            for t2, r2, h2 in export_util._children_texts(hwnd):
                if t2.strip() == text and winutil.user32.IsWindowVisible(h2):
                    return r2, h2
            return None, None
        rr, _rh = child_exact(cand[3], "User Preset")
        print(f"{LOG} User Preset radio={rr}")
        if rr:
            click((rr[0] + rr[2]) // 2, (rr[1] + rr[3]) // 2, 80, 0.5)
        okr, _okh = child_exact(cand[3], "OK")
        print(f"{LOG} OK={okr}")
        if okr:
            click((okr[0] + okr[2]) // 2, (okr[1] + okr[3]) // 2, 80, 3.0)

    def save_filament_as(session, dlg, name):
        kids = export_util._children_texts(dlg[3])
        icons = [(r, h) for t, r, h in kids
                 if winutil.window_class(h) == "Button"
                 and (r[2] - r[0]) in range(14, 20) and (r[3] - r[1]) in range(24, 30)
                 and r[1] < dlg[2][1] + 90]
        print(f"{LOG} editor icon buttons={[(r, bool(winutil.user32.IsWindowEnabled(h))) for r, h in icons]}")
        # prefer floppy (around x=1184) then others right-to-left
        icons.sort(key=lambda c: (abs(((c[0][0] + c[0][2]) // 2) - 1184), -c[0][0]))
        for r, h in icons:
            cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
            print(f"{LOG} click editor icon at ({cx},{cy}) rect={r}")
            click(cx, cy, 80, 1.8)
            newwins = list_pid_windows(session, skip=(session.hwnd, dlg[3]))
            print(f"{LOG} after icon click new_windows={newwins}")
            if newwins:
                shot("p304_old_save_dialog.png")
                h2, cls2, title2, rect2 = newwins[0]
                cand = (cls2, title2, rect2, h2)
                ctxt = " ".join(t.strip().lower() for t, _r, _h in export_util._children_texts(h2))
                print(f"{LOG} candidate dlg title={title2!r} ctxt={ctxt[:200]!r}")
                handle_save_dialog(session, cand, name)
                print(f"{LOG} save dialog visible after OK={bool(winutil.user32.IsWindowVisible(h2))}")
                return cand
        return None

    # ---------- old 2.4.2: create custom user filament preset ----------
    patch_archiver("old")
    args.exe = OLD_EXE
    session = boot_session(args, model=MIXED_3MF, fresh=True)
    try:
        m7.ensure_maximized(session); time.sleep(1.0)
        ok, frac = m8.wait_arrival(session)
        print(f"{LOG} [old] model arrival={ok} frac={frac:.3f}")
        shot("p304_old_main.png")
        dump_dir("old-before")
        dlg, slots = open_editor(session, 1)
        shot("p304_old_editor.png")
        if not dlg:
            dlg, slots = open_editor(session, 2)
        if dlg:
            lab, box = c123.softening_box(dlg)
            print(f"{LOG} [old] softening label={lab} box={box}")
            before = c123.read_field(dlg, lab) if lab else None
            print(f"{LOG} [old] field before={before}")
            if before and box:
                c123.type_into(before[0], before[1], "80")
                after = c123.read_field(dlg, lab)
                print(f"{LOG} [old] field after={after}")
            saved = save_filament_as(session, dlg, PRESET_NAME)
            print(f"{LOG} [old] saved dlg={saved}")
            shot("p304_old_after_save.png")
            c123.close_editor(dlg)
            time.sleep(1.0)
        else:
            print(f"{LOG} [old] editor not opened")
        shot("p304_old_after_close_editor.png")
        slots2 = m8.wait_slots(session)
        print(f"{LOG} [old] slots after={[(s['slot'], (s['combo'][0] if s.get('combo') else None)) for s in slots2]}")
        dump_dir("old-after")
    finally:
        session.close()
        print(f"{LOG} [old] session closed")
    time.sleep(3.0)

    # ---------- new 2.5.0: same datadir, check persisted preset ----------
    patch_archiver("new")
    args.exe = NEW_EXE
    session = boot_session(args, model=MIXED_3MF, fresh=False)
    try:
        m7.ensure_maximized(session); time.sleep(1.0)
        ok, frac = m8.wait_arrival(session)
        print(f"{LOG} [new] model arrival={ok} frac={frac:.3f}")
        shot("p304_new_main.png")
        dump_dir("new-boot")
        slots = m8.wait_slots(session)
        print(f"{LOG} [new] slots={[(s['slot'], (s['combo'][0] if s.get('combo') else None), s.get('combo')) for s in slots]}")
        hit = next((s for s in slots if s["slot"] == 1), None)
        if hit and hit.get("combo"):
            r = hit["combo"][1]
            cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
            print(f"{LOG} [new] click slot1 combo at ({cx},{cy}) rect={r}")
            click(cx, cy, 100, 1.8)
            shot("p304_new_combo1.png")
            for h, cls, t, rr in list_pid_windows(session):
                print(f"{LOG} [new] win cls={cls!r} title={t!r} rect={rr}")
            img = shot(None)
            ws = mdu.ocr_words_img(img, scale=2, psm=6)
            toks = [w[0] for w in ws]
            print(f"{LOG} [new] ocr hit={[t for t in toks if PRESET_NAME.lower() in t.lower()]}")
            print(f"{LOG} [new] ocr kw={[t for t in toks if any(k in t.lower() for k in ('user','custom','preset','z304'))][:80]}")
            left = [(w[0], w[1], w[2]) for w in ws if w[1] < 520 and 300 < w[2] < 800]
            print(f"{LOG} [new] left tokens={[t for t, _x, _y in left][:80]}")
            # scroll the left column down and look for user presets
            winutil.user32.SetCursorPos(150, 650); time.sleep(0.2)
            for step in range(4):
                winutil.real_wheel_screen(150, 650, -3); time.sleep(0.6)
                im2 = shot(f"p304_new_combo_scroll{step + 1}.png")
                ws2 = mdu.ocr_words_img(im2, scale=2, psm=6)
                toks2 = [w[0] for w in ws2]
                hit2 = [t for t in toks2 if PRESET_NAME.lower() in t.lower()]
                kw2 = [t for t in toks2 if any(k in t.lower() for k in ('user','custom','z304'))]
                print(f"{LOG} [new] scroll{step + 1} hit={hit2} kw={kw2[:20]}")
            winutil.user32.keybd_event(0x1B, 0, 0, 0); time.sleep(0.06)
            winutil.user32.keybd_event(0x1B, 0, 2, 0); time.sleep(0.5)
        else:
            print(f"{LOG} [new] slot1 combo not found")
    finally:
        session.close()
        print(f"{LOG} [new] session closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
