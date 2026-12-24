#!/usr/bin/env python3
# probe_304_newlist.py — reuse p304_profile (Z304USERFIL saved by old 2.4.2),
# boot new 2.5.0, open slot1 filament picker, hover 'Custom' group, OCR right list.
import sys, time, argparse
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests")); sys.path.insert(0, str(HERE / "diag"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))
LOG = "[p304n]"
NEW_EXE = r"C:\coil\apps\orca250_1220_94d7c44\Snapmaker_Orca\snapmaker-orca.exe"
PRESET_NAME = "Z304USERFIL"


def main():
    import cv2, numpy as np
    import m7_common as m7
    import m8_common as m8
    from harness import winutil, mix_dialog_util as mdu
    from m3_common import MIXED_3MF, boot_session, add_common_args

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    out_dir = Path(args.datadir).parent
    args.datadir = out_dir / "p304_profile"
    args.exe = NEW_EXE

    def shot(name=None):
        sw, sh, buf = winutil.screen_grab()
        img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4), cv2.COLOR_BGRA2BGR)
        if name:
            cv2.imwrite(str(out_dir / name), img)
        return img

    def click(x, y, hold=100, wait=1.0):
        winutil.user32.SetCursorPos(int(x), int(y)); time.sleep(0.2)
        winutil.real_click_screen(int(x), int(y), hold_ms=hold); time.sleep(wait)

    session = boot_session(args, model=MIXED_3MF, fresh=False)
    try:
        m7.ensure_maximized(session); time.sleep(1.0)
        ok, frac = m8.wait_arrival(session)
        print(f"{LOG} arrival={ok} frac={frac:.3f}")
        slots = m8.wait_slots(session)
        hit = next((s for s in slots if s["slot"] == 1), None)
        r = hit["combo"][1]
        cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        print(f"{LOG} click combo ({cx},{cy})")
        click(cx, cy, 100, 1.8)
        img = shot("p304n_open.png")
        ws = mdu.ocr_words_img(img, scale=2, psm=6)
        print(f"{LOG} open tokens={[w[0] for w in ws if w[1] < 560 and 400 < w[2] < 900][:80]}")
        cust = [w for w in ws if w[0].lower() == "custom" and w[1] < 320]
        print(f"{LOG} custom word={cust}")
        if cust:
            t, x, y, w, h = cust[0]
            px, py = x + w // 2, y + h // 2
            # hover over Custom row (move a few px to trigger hover)
            winutil.user32.SetCursorPos(px - 10, py); time.sleep(0.2)
            winutil.user32.SetCursorPos(px, py); time.sleep(1.4)
            img2 = shot("p304n_hover_custom.png")
            ws2 = mdu.ocr_words_img(img2, scale=2, psm=6)
            right = [w for w in ws2 if w[1] > 305 and w[1] < 560 and 520 < w[2] < 900]
            left = [w for w in ws2 if w[1] < 320 and 430 < w[2] < 900]
            print(f"{LOG} hover custom right tokens={[w[0] for w in right][:80]}")
            print(f"{LOG} hover custom left tokens={[w[0] for w in left][:60]}")
            hits = [w[0] for w in ws2 if PRESET_NAME.lower() in w[0].lower()]
            print(f"{LOG} preset hits={hits}")
            # click Custom row if hover didn't change (optional, for evidence)
            if not hits:
                click(px, py, 100, 1.2)
                img3 = shot("p304n_click_custom.png")
                ws3 = mdu.ocr_words_img(img3, scale=2, psm=6)
                right3 = [w[0] for w in ws3 if w[1] > 305 and w[1] < 560 and 520 < w[2] < 900]
                print(f"{LOG} click custom right tokens={right3[:80]}")
                print(f"{LOG} preset hits after click={[w[0] for w in ws3 if PRESET_NAME.lower() in w[0].lower()]}")
            for k in (0x1B,):
                winutil.user32.keybd_event(k, 0, 0, 0); time.sleep(0.06)
                winutil.user32.keybd_event(k, 0, 2, 0); time.sleep(0.4)
    finally:
        session.close()
        print(f"{LOG} closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
