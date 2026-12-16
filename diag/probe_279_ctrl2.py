#!/usr/bin/env python3
# probe_279_ctrl2.py — with enable_support ON and 2 filaments, open the
# Support/raft base dropdown, save popup screenshot, OCR psm6/11, and test
# selecting row index 1 by geometry (message click to popup hwnd).
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p279ctrl2]"
ART = HERE / "artifacts"


def rows_now(session):
    from harness import process_panel as pp
    words = pp.ocr_band(session)
    items = sorted(words, key=lambda q: q[2] + q[4] / 2)
    groups = []
    for w, x, y, ww, hh in items:
        cy = y + hh / 2
        if groups and abs(cy - groups[-1][0]) <= 9:
            groups[-1][1].append((w, x, y, ww, hh))
            toks = groups[-1][1]
            groups[-1][0] = sum(t[2] + t[4] / 2 for t in toks) / len(toks)
        else:
            groups.append([cy, [(w, x, y, ww, hh)]])
    out = []
    for cy, v in groups:
        toks = sorted(v, key=lambda q: q[1])
        out.append((int(cy), " ".join(t[0] for t in toks)))
    return out


def find_row(session, matcher, max_down=45, reset=True):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        return None, ""
    if reset:
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
    f = pp.frect(session)
    for _ in range(max_down):
        for y, txt in rows_now(session):
            if matcher(txt.lower()):
                return y, txt
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
    return None, ""


def find_row_mid(session, matcher, target_y=880):
    from harness import process_panel as pp, winutil
    y, txt = find_row(session, matcher, reset=True)
    print(f"{LOG} initial row y={y} txt={txt!r}")
    f = pp.frect(session)
    for i in range(12):
        if y is None or y <= target_y:
            break
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.35)
        hit = None
        for yy, t in rows_now(session):
            if matcher(t.lower()):
                hit = (yy, t)
                break
        if hit:
            y, txt = hit
        print(f"{LOG} wheel {i} y={y} txt={txt!r}")
    return y, txt


def row_controls(session, y_row, tol=16):
    from harness import process_panel as pp, winutil
    f = pp.frect(session)
    out = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if not winutil.user32.IsWindowVisible(h):
            continue
        cy = (r[1] + r[3]) / 2 - f[1]
        if abs(cy - y_row) <= tol and (r[2] - r[0]) > 4:
            out.append({"text": t.strip(), "cls": c, "lx": lx, "ly": ly,
                        "rect": r, "hwnd": h})
    out.sort(key=lambda z: z["lx"])
    return out


def remove_last_filament(session):
    from harness import process_panel as pp, winutil
    f = pp.frect(session)
    y0 = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c == "Static" and t.strip() == "Filaments" \
                and winutil.user32.IsWindowVisible(h):
            y0 = (r[1] + r[3]) / 2 - f[1]
            break
    if y0 is None:
        return False
    btns = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "Button" or not winutil.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        cy = (r[1] + r[3]) / 2 - f[1]
        if abs(cy - y0) <= 16 and 330 <= lx <= 420 and 10 <= w <= 24 and 12 <= hh <= 30:
            btns.append((lx, r, h))
    btns.sort()
    if len(btns) < 2:
        return False
    r = btns[1][1]
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.2)
    winutil.real_click_screen(cx, cy, hold_ms=120)
    time.sleep(1.2)
    import m8_common as m8
    return len(m8.filament_slots(session))


def main():
    import argparse
    import numpy as np
    import cv2
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp, winutil, mix_dialog_util as mdu
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_cube={m7.op_add_primitive(session, 'cube')}")
        time.sleep(1.5)
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        pp.ensure_advanced(session, want=True)
        print(f"{LOG} support_tab={pp.click_tab(session, 'Support', 'support')}")
        time.sleep(1.0)
        ey, etxt = find_row(session, lambda t: "enable support" in t, max_down=10)
        print(f"{LOG} enable row y={ey} txt={etxt!r}")
        if ey is not None:
            for dy in (0, 10, -10):
                cbs = pp.row_checkboxes(session, ey + dy)
                if cbs:
                    r, h = cbs[0]
                    b = pp.checked_state(session, r)
                    if b <= pp.CHECKED_FRACTION:
                        pp.real_click(r)
                        time.sleep(1.5)
                    a = pp.checked_state(session, r)
                    print(f"{LOG} enable cb {b:.2f}->{a:.2f}")
                    break
        time.sleep(2.0)
        for i in range(2):
            n = remove_last_filament(session)
            print(f"{LOG} remove filament step{i} n_slots={n}")
            if not isinstance(n, int) or n <= 2:
                break
        time.sleep(1.0)

        matcher = lambda t: ("raft base" in t) or ("support/raft" in t and "base" in t)
        y, txt = find_row_mid(session, matcher)
        print(f"{LOG} base row mid y={y} txt={txt!r}")
        rc = row_controls(session, y)
        for c in rc:
            print(f"{LOG} ctl text={c['text']!r} cls={c['cls']!r} "
                  f"lx={c['lx']} ly={c['ly']} rect={c['rect']} hwnd=0x{c['hwnd']:x}")
        ctls = [c for c in rc if c["text"] == "Default" and c["lx"] > 200]
        if not ctls:
            print(f"{LOG} no Default ctl")
            return 1
        ctl = ctls[-1]
        r = ctl["rect"]
        cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        print(f"{LOG} click ctl @({cx},{cy}) rect={r}")
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.25)
        winutil.real_click_screen(cx, cy, hold_ms=120)
        time.sleep(1.2)
        from harness import export_util
        popup = None
        for _ in range(8):
            popup = export_util.wait_popup(session.pid, timeout_s=0.5)
            if popup:
                break
        print(f"{LOG} popup={popup}")
        if not popup:
            return 1
        pr, ph = popup[2], popup[3]
        time.sleep(0.8)
        w, hgt, bgra = winutil.capture_window(ph)
        img = np.frombuffer(bgra, np.uint8).reshape(hgt, w, 4)[:, :, :3]
        ART.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(ART / "probe279_popup2.png"), img)
        for sc, psm in ((3, 6), (3, 11), (4, 6)):
            ws = mdu.ocr_words_img(img, scale=sc, psm=psm)
            print(f"{LOG} popup ocr scale={sc} psm={psm}: {[q[0] for q in ws]}")
        # also full screen crop around popup
        sw, sh, sbuf = winutil.screen_grab()
        simg = cv2.cvtColor(np.frombuffer(sbuf, np.uint8).reshape(sh, sw, 4),
                            cv2.COLOR_BGRA2BGR)
        crop = simg[max(0, pr[1] - 4):pr[3] + 4, max(0, pr[0] - 4):pr[2] + 4]
        cv2.imwrite(str(ART / "probe279_popup2_screen.png"), crop)
        ws = mdu.ocr_words_img(crop, scale=4, psm=6)
        print(f"{LOG} screen crop ocr: {[q[0] for q in ws]}")
        # geometry: rows in 30px pitch. Try selecting second row (index 1)
        print(f"{LOG} popup rect={pr} size={pr[2]-pr[0]}x{pr[3]-pr[1]}")
        pw, phh = pr[2] - pr[0], pr[3] - pr[1]
        nrows = max(1, round(phh / 30))
        print(f"{LOG} nrows~{nrows} centers={[int(15 + 30*i) for i in range(nrows)]}")
        # message click second row center on popup hwnd
        hx = pw // 2
        hy = 15 + 30
        lp = ((hy & 0xFFFF) << 16) | (hx & 0xFFFF)
        winutil._send_msg(ph, 0x0201, 0x0001, lp)
        winutil._send_msg(ph, 0x0202, 0, lp)
        time.sleep(1.5)
        left = export_util.wait_popup(session.pid, timeout_s=0.3)
        if left:
            mdu._send_keys([(0x1B, False), (0x1B, True)])
            time.sleep(0.5)
        print(f"{LOG} after click row1: ctl title="
              f"{winutil.window_title(ctl['hwnd'])!r}")
        y2, txt2 = find_row(session, matcher, reset=False)
        print(f"{LOG} row after={txt2!r} y={y2}")
        # reopen and capture to see current mark
        r2 = ctl["rect"]
        cx2, cy2 = (r2[0] + r2[2]) // 2, (r2[1] + r2[3]) // 2
        winutil.user32.SetCursorPos(cx2, cy2)
        time.sleep(0.25)
        winutil.real_click_screen(cx2, cy2, hold_ms=120)
        time.sleep(1.2)
        popup2 = None
        for _ in range(8):
            popup2 = export_util.wait_popup(session.pid, timeout_s=0.5)
            if popup2:
                break
        print(f"{LOG} popup2={popup2}")
        if popup2:
            ph2 = popup2[3]
            time.sleep(0.6)
            w2, h2, b2 = winutil.capture_window(ph2)
            img2 = np.frombuffer(b2, np.uint8).reshape(h2, w2, 4)[:, :, :3]
            cv2.imwrite(str(ART / "probe279_popup2_after.png"), img2)
            mdu._send_keys([(0x1B, False), (0x1B, True)])
            time.sleep(0.5)
        # also dump popup rect print now and whether title changed
        print(f"{LOG} final ctl title={winutil.window_title(ctl['hwnd'])!r}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
