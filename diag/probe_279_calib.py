#!/usr/bin/env python3
# probe_279_calib.py — calibrate #279 (Autodesk FDM Test; 2 filaments;
# Support page Support/raft base / Support/raft interface combos; G-code
# tool numbers, prime/wipe tower, retraction).
import ctypes
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[p279cal]"
KEYS = ("enable_support", "support_filament", "support_interface_filament",
        "support_type", "support_style", "support_threshold_angle",
        "support_on_build_plate_only", "support_critical_regions_only",
        "support_interface_pattern", "support_interface_loop_pattern",
        "support_top_z_distance", "support_bottom_z_distance",
        "support_object_xy_distance", "support_base_pattern",
        "layer_height", "enable_prime_tower", "wipe_tower",
        "prime_tower_width", "prime_volume", "filament_settings_id",
        "filament_colour", "filament_type", "print_settings_id")
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")


def first_val(v):
    return str(v or "").split(",")[0].strip()


def capture_ocr(session, x0, y0, x1, y1, psm=6):
    from harness import mix_dialog_util as mdu
    from harness.anchors import capture_bgr
    img = capture_bgr(session)
    crop = img[max(0, y0):y1, max(0, x0):x1]
    if crop.size == 0:
        return []
    words = mdu.ocr_words_img(crop, scale=3, psm=psm)
    return [(w, x + x0, y + y0, ww, hh) for w, x, y, ww, hh in words]


def rows_from_words(words, tol=8):
    rr = {}
    for w, x, y, ww, hh in words:
        rr.setdefault(round((y + hh / 2) / tol), []).append((w, x, y, ww, hh))
    out = []
    for _k, v in sorted(rr.items()):
        toks = sorted(v, key=lambda q: q[1])
        cy = int(sum(t[2] + t[4] / 2 for t in toks) / len(toks))
        out.append((cy, " ".join(t[0] for t in toks), toks))
    return out


def toplevels(pid):
    from harness import mixing_util
    return mixing_util.toplevel(pid)


def child_dump(hwnd, limit=30):
    from harness import export_util
    out = []
    for t, r, ch in export_util._children_texts(hwnd):
        s = t.strip()
        out.append((s[:40], r))
    return out[:limit]


def add_autodesk(session):
    import m7_common as m7
    import m8x_240_arrange_plate as c240
    menu = c240.open_plate_menu(session)
    if not menu:
        return False
    sub = m7.click_menu_row(session, menu[0], menu[1], "Add Handy models",
                            nested=True)
    if not sub:
        m7.dismiss_menus(session)
        return False
    _idx, (shwnd, shmenu) = sub
    ok = m7.click_menu_row(session, shwnd, shmenu,
                           "Autodesk FDM Test") is not None
    m7.dismiss_menus(session)
    time.sleep(8.0)
    return ok


def slot_summary(session):
    import m8_common as m8
    try:
        slots = m8.wait_slots(session, timeout_s=10.0)
    except Exception as exc:  # noqa: BLE001
        return f"ERR {exc!r}"
    out = []
    for s in slots:
        combo = s.get("combo")
        txt = m8.combo_text(combo[2]) if combo and combo[2] else None
        out.append({"slot": s["slot"], "combo": txt,
                    "combo_rect": combo[1] if combo else None,
                    "swatch": s.get("swatch"), "picker": s.get("picker")})
    return out


def dump_sidebar(session, tag):
    import m8_common as m8
    from harness import process_panel as pp, winutil
    slots = slot_summary(session)
    print(f"{LOG} {tag} slots({len(slots)})={slots}")
    words = capture_ocr(session, 0, 250, 430, 560, psm=6)
    rows = rows_from_words(words)
    print(f"{LOG} {tag} sidebar_rows={[(y, t) for y, t, _ in rows]}")
    f = pp.frect(session)
    kk = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if not winutil.user32.IsWindowVisible(h):
            continue
        if lx < 0 or lx > 440:
            continue
        if ly < 250 or ly > 560:
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        if w <= 0 or hh <= 0:
            continue
        kk.append((t.strip()[:28], c, lx, ly, w, hh, h))
    kk.sort(key=lambda z: (z[3], z[2]))
    for row in kk:
        print(f"{LOG} {tag} kid {row[:6]} hwnd=0x{row[6]:x}")
    return slots, rows, kk


def hover_tip(session, sx, sy):
    from harness import winutil
    winutil.user32.SetCursorPos(int(sx), int(sy))
    time.sleep(1.5)
    tips = []
    for cls, title, rect, hwnd in toplevels(session.pid):
        if "tooltip" in cls.lower():
            tips.append((cls, title, rect))
            try:
                img_words = capture_ocr(session, 0, 0, 1920, 1080)  # fallback
            except Exception:  # noqa: BLE001
                pass
    # also screen-grab crop around cursor
    try:
        import cv2
        import numpy as np
        from harness import mix_dialog_util as mdu
        sw, sh, buf = winutil.screen_grab()
        img = np.frombuffer(buf, np.uint8).reshape(sh, sw, 4)
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
        crop = img[max(0, sy - 30):min(sh, sy + 90),
                   max(0, sx - 40):min(sw, sx + 360)]
        ws = mdu.ocr_words_img(crop, scale=3, psm=6)
        txt = " ".join(w for w, *_ in ws)
    except Exception as exc:  # noqa: BLE001
        txt = f"<ocr err {exc!r}>"
    return txt, tips


def dump_new_toplevels(session, before_hwnds, tag):
    new = [t for t in toplevels(session.pid)
           if t[3] not in before_hwnds
           and t[0] not in ("tooltips_class32", "SysShadow")]
    for cls, title, rect, hwnd in new:
        print(f"{LOG} {tag} NEWTOP cls={cls!r} title={title!r} rect={rect}")
        kids = child_dump(hwnd)
        print(f"{LOG} {tag}  kids={kids}")
        try:
            print(f"{LOG} {tag}  ocr={[t for _y, t, _w in rows_from_words(capture_ocr(session, rect[0], rect[1], rect[2], rect[3], psm=6))][:20]}")
        except Exception as exc:  # noqa: BLE001
            print(f"{LOG} {tag}  ocr err {exc!r}")
    return new


def dismiss_popup(session):
    from harness import mix_dialog_util as mdu
    mdu._send_keys([(0x1B, False), (0x1B, True)])
    time.sleep(0.4)
    mdu._send_keys([(0x1B, False), (0x1B, True)])
    time.sleep(0.4)


def try_filament_header_controls(session):
    """Probe header icons near 'Filaments' row: hover tooltip then click and
    observe slot count / new toplevels."""
    import m8_common as m8
    from harness import winutil
    slots, rows, kk = dump_sidebar(session, "pre")
    fil_rows = [(y, t) for y, t, _ in rows if "filament" in t.lower()]
    print(f"{LOG} filament_rows={fil_rows}")
    # candidate small buttons near Filaments header row
    header_ys = [y for y, t in fil_rows]
    cands = []
    for t, c, lx, ly, w, hh, h in kk:
        if c != "Button":
            continue
        if not (12 <= w <= 36 and 12 <= hh <= 36):
            continue
        if any(abs(ly + hh / 2 - y) <= 24 for y in header_ys) and lx >= 250:
            cands.append((lx, ly, w, hh, t, h))
    cands.sort()
    print(f"{LOG} header_button_cands={cands}")
    f = winutil.window_rect(session.hwnd)
    for lx, ly, w, hh, t, h in cands:
        sx, sy = f[0] + lx + w // 2, f[1] + ly + hh // 2
        tip, tips = hover_tip(session, sx, sy)
        print(f"{LOG} hover header btn ({lx},{ly},{w},{hh}) t={t!r} "
              f"tip={tip[:120]!r} tips={tips[:3]}")
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.3)
    # now try clicks in order; keep any removal (reduces slot count) and stop
    # testing once slots == 2. Other effects are documented and dismissed.
    for lx, ly, w, hh, t, h in cands:
        cur = slot_summary(session)
        n_before = len(cur)
        if n_before <= 2:
            break
        sx, sy = f[0] + lx + w // 2, f[1] + ly + hh // 2
        before_tops = {q[3] for q in toplevels(session.pid)}
        print(f"{LOG} click header btn ({lx},{ly},{w},{hh}) n_before={n_before}")
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(0.25)
        winutil.real_click_screen(sx, sy, hold_ms=120)
        time.sleep(1.5)
        new = dump_new_toplevels(session, before_tops,
                                 f"hdr_{lx}_{ly}")
        after = slot_summary(session)
        print(f"{LOG} after header btn ({lx},{ly}) slots={after}")
        if new or len(after) != n_before:
            # close dialogs/popups; keep slot count change if it decreased
            for cls, title, rect, hwnd in new:
                try:
                    winutil.close_window(hwnd)
                except Exception:  # noqa: BLE001
                    pass
            dismiss_popup(session)
            time.sleep(0.6)
        if len(after) < n_before:
            print(f"{LOG} header btn removed filament: {n_before}->{len(after)}")
    return slot_summary(session)


def find_slot_dots(session, slot):
    import m8_common as m8
    from harness import mixing_util, winutil
    hit = next((s for s in m8.wait_slots(session, timeout_s=8.0)
                if s["slot"] == slot), None)
    if not hit or not hit.get("swatch"):
        return None
    ch = hit["swatch"]
    cy = (ch[1] + ch[3]) // 2
    combo_x2 = hit["combo"][1][2] if hit.get("combo") else ch[2] + 120
    cands = []
    for _t, c, r, h in mixing_util.children(session.hwnd):
        if c != "Button" or not winutil.user32.IsWindowVisible(h):
            continue
        if r[2] > 560:
            continue
        ry = (r[1] + r[3]) / 2
        if abs(ry - cy) > 12:
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        if w < 6 or hh < 6:
            continue
        cands.append((r[0], r, h, w, hh))
    cands.sort()
    print(f"{LOG} slot{slot} row buttons={[(r[0], r, w, hh, m8.combo_text(h)) for _x, r, h, w, hh in cands]}")
    # choose rightmost small button to the right of chip (the "..." menu)
    good = [(x, r, h, w, hh) for x, r, h, w, hh in cands
            if x > ch[2] + 40 and w <= 34 and hh <= 34]
    if not good:
        return None
    return good[-1][1], good[-1][2]


def delete_slot_via_menu(session, slot):
    import m7_common as m7
    from harness import topbar_util, winutil, export_util
    got = find_slot_dots(session, slot)
    if not got:
        print(f"{LOG} delete slot{slot}: dots button not found")
        return False
    rect, hwnd = got
    cx, cy = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
    print(f"{LOG} delete slot{slot}: dots rect={rect}")
    for attempt in range(3):
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.3)
        winutil.real_click_screen(cx, cy)
        time.sleep(1.0)
        menus = topbar_util.wait_menu_popup(session.pid, timeout_s=3.0)
        if menus:
            break
        print(f"{LOG} delete slot{slot}: menu attempt {attempt + 1} empty")
    else:
        return False
    mh = menus[0][4]
    mhmenu = topbar_util.menu_hmenu(mh)
    rows = m7.list_menu(mhmenu)
    print(f"{LOG} slot{slot} menu rows={rows}")
    idx = next((i for i, l in rows if l.strip().lower() == "delete"), None)
    if idx is None:
        idx = next((i for i, l in rows if "delete" in l.lower()), None)
    if idx is None:
        m7.dismiss_menus(session)
        return False
    mrect = m7._menu_item_rect(mh, mhmenu, idx)
    if not mrect:
        m7.dismiss_menus(session)
        return False
    px, py = (mrect[0] + mrect[2]) // 2, (mrect[1] + mrect[3]) // 2
    winutil.user32.SetCursorPos(px, py)
    time.sleep(0.3)
    winutil.real_click_screen(px, py)
    time.sleep(1.5)
    # possible confirmation dialog
    for t in toplevels(session.pid):
        cls, title, rect, hwnd2 = t
        if cls == "#32770":
            print(f"{LOG} slot{slot} delete confirm dialog={title!r} "
                  f"kids={child_dump(hwnd2)}")
            kids = [k for k in child_dump(hwnd2, 50) if k[0]]
            # click OK/Yes/Delete button if present
            for want in ("ok", "yes", "delete"):
                hit = next((k for k in kids if want in k[0].lower()), None)
                if hit:
                    bx = (hit[1][0] + hit[1][2]) // 2
                    by = (hit[1][1] + hit[1][3]) // 2
                    winutil.real_click_screen(bx, by)
                    time.sleep(1.2)
                    break
            break
    time.sleep(0.8)
    return True


def find_filaments_header_btns(session):
    from harness import process_panel as pp, winutil
    y0 = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c == "Static" and t.strip() == "Filaments" \
                and winutil.user32.IsWindowVisible(h):
            y0 = (r[1] + r[3]) / 2 - pp.frect(session)[1]
            break
    if y0 is None:
        return []
    btns = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "Button" or not winutil.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        cy = (r[1] + r[3]) / 2 - pp.frect(session)[1]
        if abs(cy - y0) <= 16 and 330 <= lx <= 420 \
                and 10 <= w <= 24 and 12 <= hh <= 30:
            btns.append((lx, r, h))
    btns.sort()
    print(f"{LOG} filaments_header_btns={[(x, r) for x, r, _h in btns]}")
    return btns


def remove_last_filament(session):
    from harness import winutil
    before = slot_summary(session)
    n = len(before)
    if n <= 1:
        return False
    btns = find_filaments_header_btns(session)
    chosen = None
    for lx, r, h in btns:
        cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        tip, _tips = hover_tip(session, cx, cy)
        print(f"{LOG} filaments hdr lx={lx} tip={tip[:90]!r}")
        winutil.user32.SetCursorPos(pp_frect_right(session), pp_frect_bottom(session))
        time.sleep(0.2)
        if "remove" in tip.lower():
            chosen = (r, h)
    if chosen is None and len(btns) >= 2:
        chosen = (btns[1][1], btns[1][2])
    if chosen is None:
        return False
    r, h = chosen
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.2)
    winutil.real_click_screen(cx, cy, hold_ms=120)
    time.sleep(1.3)
    after = slot_summary(session)
    print(f"{LOG} remove_last_filament {n}->{len(after)} chosen={r}")
    return len(after) < n


def pp_frect_right(session):
    from harness import process_panel as pp
    f = pp.frect(session)
    return f[0] + 1200


def pp_frect_bottom(session):
    from harness import process_panel as pp
    f = pp.frect(session)
    return f[1] + 500


def ensure_two_filaments(session):
    slots = slot_summary(session)
    print(f"{LOG} ensure_two_filaments start slots={[s['slot'] for s in slots]}")
    for _ in range(4):
        slots = slot_summary(session)
        if len(slots) <= 2:
            break
        if remove_last_filament(session):
            continue
        victim = max(s["slot"] for s in slots)
        print(f"{LOG} fallback: deleting slot {victim} via '...' menu")
        ok = delete_slot_via_menu(session, victim)
        time.sleep(1.5)
        slots = slot_summary(session)
        print(f"{LOG} after delete ok={ok} slots={slots}")
        if not ok:
            break
    return slot_summary(session)


def rows_now(session):
    from harness import process_panel as pp
    words = pp.ocr_band(session)
    rr = {}
    for w, x, y, ww, hh in words:
        rr.setdefault(round(y / 8), []).append((w, x, y, ww, hh))
    out = []
    for _k, v in sorted(rr.items()):
        toks = sorted(v, key=lambda q: q[1])
        out.append((toks[0][2] + toks[0][4] // 2,
                    " ".join(t[0] for t in toks)))
    return out


def find_row(session, matcher, max_down=40, reset=True):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if not vp:
        return None, ""
    if reset:
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
    f = pp.frect(session)
    for i in range(max_down):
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


def scan_all_rows(session, max_pages=40):
    from harness import process_panel as pp, winutil
    pp.neutralize_focus(session)
    vp = pp.options_viewport(session)
    if vp:
        pp.wheel_viewport(session, vp, pp.RESET_WHEEL_NOTCHES, delta=120)
        time.sleep(0.8)
    f = pp.frect(session)
    seen = []
    last_sig = None
    same = 0
    for i in range(max_pages):
        rr = rows_now(session)
        sig = "|".join(t for _y, t in rr)
        for y, t in rr:
            if not seen or all(t != s[1] or abs(y - s[0]) > 2 for s in seen[-30:]):
                seen.append((i, y, t))
        if sig == last_sig:
            same += 1
            if same >= 2:
                break
        else:
            same = 0
        last_sig = sig
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 2, delta=-120)
        time.sleep(0.3)
    print(f"{LOG} scan rows total={len(seen)}")
    for i, y, t in seen:
        print(f"{LOG} row p{i} y={y} {t!r}")
    return seen


def row_words(session, y_row, tol=12):
    from harness import process_panel as pp
    words = pp.ocr_band(session)
    return sorted([w for w in words if abs((w[2] + w[4] / 2) - y_row) <= tol],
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


def choose_row_combo(session, matcher, target, tag, allow_skip_current=True):
    """Find option row, inspect its value control, open the popup, dump
    options, select `target` (text match), verify."""
    import numpy as np
    from harness import process_panel as pp, winutil, export_util
    from harness import mix_dialog_util as mdu
    y, txt = find_row(session, matcher)
    print(f"{LOG} [{tag}] row y={y} txt={txt!r}")
    if y is None:
        return {"ok": False, "reason": "row not found"}
    rw = row_words(session, y)
    print(f"{LOG} [{tag}] row_words={[(w[0], w[1], w[2], w[3], w[4]) for w in rw]}")
    rc = row_controls(session, y)
    for c in rc:
        print(f"{LOG} [{tag}] row_ctl text={c['text']!r} cls={c['cls']!r} "
              f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']} "
              f"hwnd=0x{c['hwnd']:x}")
    # choose value control: prefer WindowFromPoint at right-side value word
    f = pp.frect(session)
    ctl = None
    val_words = [w for w in rw if w[1] >= 150]
    print(f"{LOG} [{tag}] val_words={[(w[0], w[1], w[2]) for w in val_words]}")
    for vw in reversed(val_words):
        sx = f[0] + vw[1] + vw[3] // 2
        sy = f[1] + vw[2] + vw[4] // 2
        hwnd = winutil.window_from_screen_point(sx, sy)
        # resolve to deepest child inside main hwnd whose rect contains point
        best = None
        for c in rc:
            r = c["rect"]
            if r[0] <= sx < r[2] and r[1] <= sy < r[3]:
                if best is None or (c["w"] * c["h"]) < (best["w"] * best["h"]):
                    best = c
        if best:
            ctl = best
            break
    if ctl is None:
        cands = [c for c in rc if c["cls"] in ("wxWindowNR", "ComboBox")
                 and c["w"] >= 30 and c["h"] >= 12]
        if cands:
            ctl = min(cands, key=lambda z: z["w"] * z["h"])
    if ctl is None:
        print(f"{LOG} [{tag}] no value control resolved")
        return {"ok": False, "reason": "no control", "row_txt": txt}
    cur_title = winutil.window_title(ctl["hwnd"])
    print(f"{LOG} [{tag}] picked ctl text={ctl['text']!r} "
          f"cls={ctl['cls']!r} win_title={cur_title!r} rect={ctl['rect']}")
    # target already current?
    cur_blob = (txt + " " + cur_title).lower()
    if allow_skip_current and target.lower() in cur_blob and target.lower() == "default":
        # still open popup once to dump option list, then ESC
        pass
    cr = ctl["rect"]
    cx, cy = (cr[0] + cr[2]) // 2, (cr[1] + cr[3]) // 2
    popup = None
    popup_rows_txt = []
    for attempt in range(3):
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.2)
        winutil.real_click_screen(cx, cy, hold_ms=120)
        time.sleep(1.0)
        for _ in range(8):
            popup = export_util.wait_popup(session.pid, timeout_s=0.5)
            if popup:
                break
        print(f"{LOG} [{tag}] popup attempt{attempt}={popup}")
        if not popup:
            continue
        pr, ph = popup[2], popup[3]
        time.sleep(0.8)
        w, hgt, bgra = winutil.capture_window(ph)
        img = np.frombuffer(bgra, np.uint8).reshape(hgt, w, 4)[:, :, :3]
        ws = mdu.ocr_words_img(img, scale=3)
        popup_rows_txt = rows_from_words(ws)
        print(f"{LOG} [{tag}] popup words={[(t, yw) for yw, t, _ in popup_rows_txt]}")
        print(f"{LOG} [{tag}] popup raw={[(wq[0], wq[1], wq[2], wq[3], wq[4]) for wq in ws]}")
        hit = None
        for ymid, ptxt, toks in popup_rows_txt:
            low = ptxt.lower().strip()
            if target.lower() == "default":
                if "default" in low:
                    x = int((toks[0][1] + toks[-1][1] + toks[-1][3]) / 2)
                    hit = (ymid, x, ptxt)
                    break
            else:
                # exact numeric token match ("1" / "2")
                if re.search(r"(^|\s)" + re.escape(target) + r"(\s|$)", ptxt):
                    x = int((toks[0][1] + toks[-1][1] + toks[-1][3]) / 2)
                    hit = (ymid, x, ptxt)
                    break
        print(f"{LOG} [{tag}] popup hit={hit}")
        if hit is None:
            # blind by index: Default=0, "1"=1, "2"=2
            idx = 0 if target.lower() == "default" else int(target)
            hy = 14 + idx * 28
            hx = (pr[2] - pr[0]) // 2
            htxt = f"blind{idx}"
        else:
            hy, hx, htxt = hit
        if attempt == 0:
            lp = ((hy & 0xFFFF) << 16) | (hx & 0xFFFF)
            winutil._send_msg(ph, 0x0201, 0x0001, lp)
            winutil._send_msg(ph, 0x0202, 0, lp)
        elif attempt == 1:
            sx2, sy2 = pr[0] + hx, pr[1] + hy
            winutil.user32.SetCursorPos(sx2, sy2)
            time.sleep(0.25)
            winutil.real_click_screen(sx2, sy2, hold_ms=150)
        else:
            sx2, sy2 = pr[0] + hx, pr[1] + hy
            winutil.user32.SetCursorPos(sx2, sy2)
            time.sleep(0.25)
            winutil.msg_click_screen(sx2, sy2)
        time.sleep(1.3)
        left = export_util.wait_popup(session.pid, timeout_s=0.2)
        if left:
            dismiss_popup(session)
        # verify by re-finding row
        y2, txt2 = find_row(session, matcher)
        title2 = winutil.window_title(ctl["hwnd"])
        ok = (target.lower() in (txt2 or "").lower()) or \
             (target.lower() in (title2 or "").lower())
        print(f"{LOG} [{tag}] after attempt{attempt}: y={y2} "
              f"row_txt={txt2!r} win_title={title2!r} ok={ok}")
        if ok:
            return {"ok": True, "before": txt, "before_title": cur_title,
                    "after": txt2, "after_title": title2,
                    "popup": [t for _y, t, _ in popup_rows_txt],
                    "hit": htxt}
    return {"ok": False, "before": txt, "before_title": cur_title,
            "popup": [t for _y, t, _ in popup_rows_txt]}


def set_checkbox(session, matcher, want):
    from harness import process_panel as pp
    y, txt = find_row(session, matcher)
    print(f"{LOG} checkbox row y={y} txt={txt!r} want={want}")
    if y is None:
        return False, None, None, txt
    for dy in (0, 10, -10):
        cbs = pp.row_checkboxes(session, y + dy)
        if not cbs:
            continue
        r, h = cbs[0]
        before = pp.checked_state(session, r)
        state = before > pp.CHECKED_FRACTION
        if state == want:
            return True, before, state, txt
        pp.real_click(r)
        time.sleep(0.8)
        after = pp.checked_state(session, r)
        state2 = after > pp.CHECKED_FRACTION
        print(f"{LOG} {txt!r} {before:.2f}->{after:.2f}")
        if state2 == want:
            return True, before, state2, txt
    return False, None, None, txt


def slice_export(session, path, tag):
    import m7_common as m7
    from m2_slice_chain import wait_slicing_done
    from m3_common import export_and_check, slice_and_wait
    state = m7.wait_slice_button_ready(session, timeout_s=120)
    print(f"{LOG} {tag} slice state={state!r}")
    if state == "done":
        started = m7.click_slice_again(session)
        time.sleep(8.0)
        sliced = bool(started) and wait_slicing_done(
            session, timeout_s=300)[0]
        time.sleep(1.5)
    else:
        sliced = slice_and_wait(session, model_arrived=True, timeout_s=300)
    ok, _b = export_and_check(session, path, timeout_s=120)
    print(f"{LOG} {tag} slice={sliced} export={ok} size="
          f"{path.stat().st_size if path.exists() else 0}")
    return sliced and ok


def parse_gcode(txt):
    echo_all = {}
    for raw in txt.splitlines():
        s = raw.strip()
        m = ECHO_RE.match(s)
        if m and m.group(1) not in echo_all:
            echo_all[m.group(1)] = m.group(2).strip()
    echo = {k: echo_all.get(k) for k in KEYS}
    cur_tool = None
    cur_type = "Unknown"
    tool_seq = []
    type_set = set()
    type_len = defaultdict(float)
    type_tool = defaultdict(lambda: defaultdict(float))
    retracts = []
    tool_lines = []
    tower_hits = []
    lines = txt.splitlines()
    for i, raw in enumerate(lines):
        s = raw.strip()
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            type_set.add(cur_type)
            continue
        mt = re.match(r"^T(\d+)\b", s)
        if mt:
            cur_tool = int(mt.group(1))
            tool_seq.append((i, cur_tool))
            tool_lines.append((i, s))
            continue
        if re.search(r"tower|wipe|purge|flush", s, re.I) and len(tower_hits) < 25:
            tower_hits.append((i, s[:160]))
        mg = re.match(r"^(G0|G1|G2|G3)\b(.*)$", s)
        if not mg:
            continue
        rest = mg.group(2)
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        if me:
            ev = float(me.group(1))
            if ev < 0:
                retracts.append((i, ev, s[:120]))
        if mx and my and me and float(me.group(1)) > 0:
            # approximate move length from previous coords: parse statefully
            pass
    # second stateful pass for segment lengths by (type, tool)
    x = y = None
    cur_tool = None
    cur_type = "Unknown"
    for raw in lines:
        s = raw.strip()
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            continue
        mt = re.match(r"^T(\d+)\b", s)
        if mt:
            cur_tool = int(mt.group(1))
            continue
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        rest = s[3:]
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y) if x is not None and y is not None else 0.0
        if me and float(me.group(1)) > 0 and l > 1e-6:
            key_tool = cur_tool if cur_tool is not None else -1
            type_len[cur_type] += l
            type_tool[cur_type][key_tool] += l
        x, y = nx, ny
    # tool change neighborhoods
    neigh = {}
    for idx, tool in tool_seq[:4]:
        before = [lines[j] for j in range(max(0, idx - 12), idx + 1)]
        after = [lines[j] for j in range(idx + 1, min(len(lines), idx + 25))]
        neigh[idx] = {"tool": tool, "before": before, "after": after}
    # retract/unretract near tool changes
    tc_retract = []
    for idx, tool in tool_seq:
        win = lines[max(0, idx - 15):idx]
        neg = [ln.strip() for ln in win
               if re.match(r"^G1\b", ln.strip())
               and re.search(r"\bE-[0-9.]", ln)]
        tc_retract.append((idx, tool, len(neg), neg[-2:]))
    used = None
    m = re.search(r"^;\s*filament used \[g\]\s*=\s*(.*)$", txt, re.M)
    used_raw = m.group(1).strip() if m else None
    if used_raw:
        vals = [float(v) for v in re.split(r"[, ]+", used_raw) if v]
        used = [i + 1 for i, v in enumerate(vals) if v > 0]
    return dict(echo=echo, echo_all=echo_all, type_set=sorted(type_set),
                type_tool={t: dict(v) for t, v in type_tool.items()},
                tool_seq=tool_seq, tool_lines=tool_lines,
                retract_count=len(retracts), retracts=retracts[:20],
                tower_hits=tower_hits, neigh=neigh,
                tc_retract=tc_retract, used=used, used_raw=used_raw)


def report_gcode(txt, tag):
    g = parse_gcode(txt)
    print(f"{LOG} {tag} echo="
          f"{ {k: g['echo'].get(k) for k in KEYS} }")
    extra = {k: v for k, v in g["echo_all"].items()
             if any(q in k.lower() for q in
                    ("support_filament", "support_interface_filament",
                     "tower", "wipe", "prime", "flush"))}
    print(f"{LOG} {tag} echo_extra={extra}")
    print(f"{LOG} {tag} types={g['type_set']}")
    print(f"{LOG} {tag} type_tools="
          f"{ {t: {k: round(v, 1) for k, v in d.items()} for t, d in g['type_tool'].items()} }")
    print(f"{LOG} {tag} tool_seq={g['tool_seq'][:24]} n={len(g['tool_seq'])}")
    print(f"{LOG} {tag} tool_lines={g['tool_lines'][:12]}")
    print(f"{LOG} {tag} retract_count={g['retract_count']} "
          f"sample={g['retracts'][:10]}")
    print(f"{LOG} {tag} tc_retract={g['tc_retract'][:8]}")
    print(f"{LOG} {tag} tower_hits={g['tower_hits'][:20]}")
    print(f"{LOG} {tag} used={g['used']} raw={g['used_raw']!r}")
    for idx, d in g["neigh"].items():
        print(f"{LOG} {tag} --- around T{d['tool']} @line {idx} ---")
        for ln in d["before"]:
            print(f"{LOG} {tag}   pre| {ln[:160]}")
        for ln in d["after"]:
            print(f"{LOG} {tag}   post| {ln[:160]}")
    return g


def main():
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    import m8x_277_support_enable_basic_combo as c277
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    work = Path(args.datadir).parent
    g0 = work / "probe279_g0.gcode"
    g1 = work / "probe279_g1.gcode"
    g2 = work / "probe279_g2.gcode"
    g3 = work / "probe279_g3.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        print(f"{LOG} add_autodesk={add_autodesk(session)}")
        time.sleep(1.5)

        # ---- phase 1: sidebar / 2 filaments --------------------------------
        final_slots = ensure_two_filaments(session)
        print(f"{LOG} final_slots={final_slots}")
        dump_sidebar(session, "after_filaments")

        # ---- phase 2: baseline slice/export -------------------------------
        if slice_export(session, g0, "baseline"):
            txt0 = g0.read_text(errors="replace")
            g0p = report_gcode(txt0, "base")
        else:
            g0p = None
        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        pp.ensure_advanced(session, want=True)
        stab = pp.click_tab(session, "Support", "support")
        print(f"{LOG} support_tab={stab}")
        if not stab:
            return 1
        scan_all_rows(session)

        # baseline echo config values decide target for interface
        base_echo = (g0p or {}).get("echo") or {}
        iface_cfg = first_val(base_echo.get("support_interface_filament"))
        base_cfg = first_val(base_echo.get("support_filament"))
        print(f"{LOG} baseline support_filament={base_cfg!r} "
              f"support_interface_filament={iface_cfg!r} "
              f"enable_support={base_echo.get('enable_support')!r}")
        iface_target = "Default" if iface_cfg in ("0", "", "None") else "Default"
        print(f"{LOG} chosen UI targets: base='1' interface={iface_target!r}")

        res_base = choose_row_combo(
            session,
            lambda t: ("raft base" in t) or
            ("support/raft" in t and "base" in t),
            "1", "base")
        print(f"{LOG} base result={res_base}")
        time.sleep(1.5)
        res_iface = choose_row_combo(
            session,
            lambda t: ("raft interface" in t) or
            ("support/raft" in t and "interface" in t),
            iface_target, "interface")
        print(f"{LOG} interface result={res_iface}")
        time.sleep(1.5)

        # ---- phase 3: slice with support still off (echo tool-change) -----
        if slice_export(session, g1, "support_params_off"):
            report_gcode(g1.read_text(errors="replace"),
                         "base1_iface0_support_off")

        # ---- phase 4: enable support -> slice ------------------------------
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        pp.ensure_advanced(session, want=True)
        pp.click_tab(session, "Support", "support")
        time.sleep(1.5)
        ok_en, before_en, state_en, txt_en = set_checkbox(
            session, lambda t: "enable support" in t, True)
        print(f"{LOG} enable_support ok={ok_en} {before_en}->{state_en} "
              f"row={txt_en!r}")
        time.sleep(2.5)
        ok2 = slice_export(session, g2, "support_on_default_type")
        if ok2:
            g2p = report_gcode(g2.read_text(errors="replace"),
                               "base1_iface0_support_on")
            print(f"{LOG} g2 slice ok, done")
        else:
            print(f"{LOG} g2 slice FAILED -> try normal(auto)")
            c238.switch_to_prepare(session)
            time.sleep(1.5)
            pp.ensure_advanced(session, want=True)
            pp.click_tab(session, "Support", "support")
            time.sleep(1.5)
            okt, curt = c277.choose_normal_auto(session)
            print(f"{LOG} normal_auto ok={okt} cur={curt!r}")
            time.sleep(1.5)
            if slice_export(session, g3, "support_on_normal_auto"):
                report_gcode(g3.read_text(errors="replace"),
                             "base1_iface0_support_on_normal")
        print(f"{LOG} app alive={session.alive()}")
        return 0
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
