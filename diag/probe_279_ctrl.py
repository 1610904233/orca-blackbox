#!/usr/bin/env python3
# probe_279_ctrl.py — calibrate Support/raft base / interface dropdown:
# scroll row into mid viewport, click value control, dump popup options and
# selection result.
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p279ctrl]"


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


def find_row_mid(session, matcher, target_y=860):
    from harness import process_panel as pp, winutil
    y, txt = find_row(session, matcher, reset=True)
    print(f"{LOG} initial row y={y} txt={txt!r}")
    f = pp.frect(session)
    for i in range(10):
        if y is None:
            break
        if y <= target_y + 40:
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
        print(f"{LOG} wheel step{i} y={y} txt={txt!r}")
    return y, txt


def row_words(session, y_row, tol=12):
    from harness import process_panel as pp
    words = pp.ocr_band(session)
    return sorted([w for w in words
                   if abs((w[2] + w[4] / 2) - y_row) <= tol],
                  key=lambda q: q[1])


def row_controls(session, y_row, tol=16):
    from harness import process_panel as pp, winutil
    f = pp.frect(session)
    out = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if not winutil.user32.IsWindowVisible(h):
            continue
        cy = (r[1] + r[3]) / 2 - f[1]
        w, hh = r[2] - r[0], r[3] - r[1]
        if abs(cy - y_row) <= tol and w > 4 and hh > 4 and lx < 430:
            out.append({"text": t.strip(), "cls": c, "lx": lx, "ly": ly,
                        "w": w, "h": hh, "rect": r, "hwnd": h})
    out.sort(key=lambda z: z["lx"])
    return out


def tops(pid):
    from harness import mixing_util
    return mixing_util.toplevel(pid)


def dump_popups(session, before_hwnds, tag):
    import numpy as np
    from harness import winutil, mix_dialog_util as mdu, export_util
    new = [t for t in tops(session.pid) if t[3] not in before_hwnds
           and t[0] not in ("tooltips_class32", "SysShadow")]
    print(f"{LOG} {tag} new_tops={[(t[0], t[1], t[2]) for t in new]}")
    for cls, title, rect, hwnd in new:
        print(f"{LOG} {tag} top cls={cls!r} title={title!r} rect={rect}")
        kids = []
        for tx, r, ch in export_util._children_texts(hwnd):
            if tx.strip():
                kids.append((tx.strip()[:40], r))
        print(f"{LOG} {tag}  kids={kids[:25]}")
        try:
            w, hgt, bgra = winutil.capture_window(hwnd)
            img = np.frombuffer(bgra, np.uint8).reshape(hgt, w, 4)[:, :, :3]
            ws = mdu.ocr_words_img(img, scale=3)
            rr = {}
            for wq, x, y, ww, hh in ws:
                rr.setdefault(round((y + hh / 2) / 8), []).append((wq, x, y, ww, hh))
            rows = []
            for _k, v in sorted(rr.items()):
                toks = sorted(v, key=lambda q: q[1])
                rows.append((toks[0][2] + toks[0][4] // 2,
                             int((toks[0][1] + toks[-1][1] + toks[-1][3]) / 2),
                             " ".join(t[0] for t in toks)))
            print(f"{LOG} {tag}  ocr_rows={rows}")
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} {tag}  capture/ocr err {exc!r}")
    return new


def main():
    import argparse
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
        # enable support first (Filament for Supports may be enabled only then)
        ey, etxt = find_row(session, lambda t: "enable support" in t, max_down=10)
        print(f"{LOG} enable_support row y={ey} txt={etxt!r}")
        if ey is not None:
            for dy in (0, 10, -10):
                cbs = pp.row_checkboxes(session, ey + dy)
                if cbs:
                    r, h = cbs[0]
                    b = pp.checked_state(session, r)
                    print(f"{LOG} enable cb rect={r} before={b:.2f}")
                    if b <= pp.CHECKED_FRACTION:
                        pp.real_click(r)
                        time.sleep(1.5)
                    a = pp.checked_state(session, r)
                    print(f"{LOG} enable cb after={a:.2f} checked={a > pp.CHECKED_FRACTION}")
                    break
        time.sleep(2.0)
        matcher = lambda t: ("raft base" in t) or ("support/raft" in t and "base" in t)
        y, txt = find_row_mid(session, matcher)
        print(f"{LOG} base row mid y={y} txt={txt!r}")
        rw = row_words(session, y)
        print(f"{LOG} row_words={[(w[0], w[1], w[2], w[3], w[4]) for w in rw]}")
        rc = row_controls(session, y)
        for c in rc:
            print(f"{LOG} ctl text={c['text']!r} cls={c['cls']!r} "
                  f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']} "
                  f"hwnd=0x{c['hwnd']:x}")
        # pick value control = wxWindowNR with text Default near x>200
        ctls = [c for c in rc if c["text"] == "Default" and c["lx"] > 200]
        if not ctls:
            print(f"{LOG} no Default control")
            return 1
        ctl = ctls[-1]
        r = ctl["rect"]
        print(f"{LOG} chosen ctl hwnd=0x{ctl['hwnd']:x} rect={r} title="
              f"{winutil.window_title(ctl['hwnd'])!r}")
        for kind, px, py, mode in (
                ("center_real", (r[0] + r[2]) // 2, (r[1] + r[3]) // 2, "real"),
                ("right_real", r[2] - 10, (r[1] + r[3]) // 2, "real"),
                ("center_msg", (r[0] + r[2]) // 2, (r[1] + r[3]) // 2, "msg"),
        ):
            # re-read current control rect each try (page may rebuild)
            rc2 = row_controls(session, y)
            c2 = next((c for c in rc2 if c["cls"] == "wxWindowNR"
                       and c["text"] == "Default" and c["lx"] > 200), ctl)
            r2 = c2["rect"]
            px = (r2[0] + r2[2]) // 2 if kind == "center_real" else r2[2] - 10
            py = (r2[1] + r2[3]) // 2 if kind != "center_msg" else (r2[1] + r2[3]) // 2
            before = {t[3] for t in tops(session.pid)}
            before_kids = {k[3] for k in pp.kids(session)}
            print(f"{LOG} try {kind} @({px},{py}) mode={mode}")
            if mode == "real":
                winutil.user32.SetCursorPos(px, py)
                time.sleep(0.25)
                winutil.real_click_screen(px, py, hold_ms=120)
            else:
                winutil.msg_click_screen(px, py, session.hwnd)
            time.sleep(1.3)
            new = dump_popups(session, before, kind)
            newk = [(k[0], k[1], k[2], k[3], k[4], k[5]) for k in pp.kids(session)
                    if k[3] not in before_kids and winutil.user32.IsWindowVisible(k[3])]
            print(f"{LOG} {kind} new_main_kids={newk[:12]}")
            print(f"{LOG} {kind} title_after={winutil.window_title(ctl['hwnd'])!r}")
            if new:
                # try clicking option '1' if present
                for cls, title, rect, hwnd in new:
                    if cls == "wxWindowNR" and title == "panel":
                        import numpy as np
                        w, hgt, bgra = winutil.capture_window(hwnd)
                        img = np.frombuffer(bgra, np.uint8).reshape(hgt, w, 4)[:, :, :3]
                        ws = mdu.ocr_words_img(img, scale=3)
                        hit = next((q for q in ws if q[0].strip() == "1"), None)
                        print(f"{LOG} popup words={[q[0] for q in ws]} hit1={hit}")
                        if hit:
                            hx = rect[0] + hit[1] + hit[3] // 2
                            hy = rect[1] + hit[2] + hit[4] // 2
                            winutil.user32.SetCursorPos(hx, hy)
                            time.sleep(0.25)
                            winutil.real_click_screen(hx, hy, hold_ms=120)
                            time.sleep(1.5)
                            y3, txt3 = find_row(session, matcher, reset=False)
                            print(f"{LOG} after click option1 row y={y3} txt={txt3!r}")
                            title3 = winutil.window_title(ctl["hwnd"])
                            print(f"{LOG} ctl title now={title3!r}")
                            # reopen once to show updated options state
                            return 0
                mdu._send_keys([(0x1B, False), (0x1B, True)])
                time.sleep(0.5)
                mdu._send_keys([(0x1B, False), (0x1B, True)])
                time.sleep(0.5)
        print(f"{LOG} all open attempts failed")
        return 1
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
