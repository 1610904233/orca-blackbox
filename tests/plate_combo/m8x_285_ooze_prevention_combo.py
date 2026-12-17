#!/usr/bin/env python3
# m8x_285_ooze_prevention_combo.py — 飞书基线 #285（工艺参数组合, P0）
# feishu: baseline#285
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > Orca拉丝地狱；
#       设置2种颜色/耗材（涂色工具涂第二色）；默认基准切片；
#       设 ooze_prevention=1 / standby_temperature_delta=-100℃ /
#       preheat_steps=2 / preheat_time=15s 后重新切片。
# 预期（用户 12-17 依 2.4.2 参照 285.gcode 更新）:
#       1、组合参数写入正确，切片成功并产出 G-code。
#       2、非活动工具进入待机温度，活动工具温度不变。
#       3、换料前按2步预热（共2条220℃预热指令，preheat_time=15s），
#          换回后恢复打印温度。
#
# 实测口径（12-18，最新包 orca250_1215_adb6e40，与用户 2.4.2 参照
#           285.gcode 一致）：
#   - Add Handy models > Orca String Hell（40x40x40.6mm，6100 三角面）；
#     模型单体单色，只加载 2 耗材时不产生换刀；用 Color Painting 工具
#     slot2 色瓦片 (1483,160) 对可见轮廓逐行蛇形涂布后 used=[1,2]，
#     基准/组合切片均产生大量 T0/T1 换刀（本例 177 次，2.4.2 涂色参照
#     为 122 次，取决于涂色覆盖面积）；
#   - Filaments 表头 trash 按钮点击后可能弹 Yes/No 确认框，需点 Yes；
#   - 2.5.0 preheat_steps 为开发者选项（comDevelop），默认隐藏：
#     Preferences > Developer mode 后 Multimaterial 页才出现 Preheat steps；
#   - 基准（涂色后默认）：echo ooze_prevention=1 /
#     standby_temperature_delta=-150 / preheat_steps=1 / preheat_time=30；
#     used=[1,2]；每换刀 1 条 preheat 指令（time≈30s）；
#   - Multimaterial > Ooze prevention：Temperature variation -150→-100；
#     Preheat time 30→15；Preheat steps 1→2；
#   - 组合 echo：ooze_prevention=1 / standby_temperature_delta=-100 /
#     preheat_steps=2 / preheat_time=15 / idle_temperature=0,0 /
#     single_extruder_multi_material=0 / nozzle_temperature=220,220；
#   - 待机温度：每次换刀前非活动（旧）工具 M104 S120 T<old> ;
#     set nozzle temperature ;cooldown（220-100=120），本例 177/177 个
#     换刀段全部 1 条；换刀后 M109 S220 T<new> 恢复打印温度 220，
#     活动工具温度不变；
#   - 预热：每个换刀段前恰有 2 条 M104 S220 T<new> ; preheat T<new>
#     time: Xs（preheat_time=15 按 2 步回溯：一条 time=15s，另一条
#     约 8-12s；2.4.2 参照同样一条 15s / 一条 8-11s）；
#   - 组合切片后可能弹 Memory Usage Warning，点 Yes, Continue 后导出。
#
# 录像: artifacts/shots/m8x_285_ooze_prevention_combo/m8x_285_ooze_prevention_combo_run.mp4
import math
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x285]"
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")
KEYS = ("ooze_prevention", "standby_temperature_delta", "preheat_steps",
        "preheat_time", "preheat_delta_temperature", "idle_temperature",
        "single_extruder_multi_material", "nozzle_temperature",
        "nozzle_temperature_initial_layer", "filament_settings_id",
        "filament_colour", "filament_type", "print_settings_id",
        "layer_height", "enable_prime_tower")


def first_val(v):
    return str(v or "").split(",")[0].strip()


# --- sidebar rows / controls --------------------------------------------------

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


def find_row_mid(session, matcher, target_y=890):
    from harness import process_panel as pp, winutil
    y, txt = find_row(session, matcher, reset=True)
    f = pp.frect(session)
    for _ in range(16):
        if y is None or y <= target_y:
            break
        vp = pp.options_viewport(session)
        if not vp:
            break
        winutil.user32.SetCursorPos(f[0] + 1200, f[1] + 500)
        time.sleep(0.1)
        pp.wheel_viewport(session, vp, 1, delta=-120)
        time.sleep(0.3)
        hit = None
        for yy, t in rows_now(session):
            if matcher(t.lower()):
                hit = (yy, t)
                break
        if hit:
            y, txt = hit
        else:
            break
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
                        "w": r[2] - r[0], "h": r[3] - r[1],
                        "rect": r, "hwnd": h})
    out.sort(key=lambda z: z["lx"])
    return out


def set_float_row(session, matcher, value, tag):
    from harness import process_panel as pp, mix_dialog_util as mdu
    y, txt = find_row_mid(session, matcher)
    print(f"{LOG} {tag} row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    hit = pp.option_edit_at(session, y)
    if not hit:
        for dy in (10, -10, 14, -14, 20, -20):
            hit = pp.option_edit_at(session, y + dy)
            if hit:
                break
    if not hit:
        return False, None, None, txt
    r, h = hit
    old = mdu.edit_value(h)
    if old is not None and old.strip().startswith(value):
        print(f"{LOG} {tag} already {old!r}")
        return True, old, old, txt
    new = pp.real_edit_set(session, r, h, value)
    pp.neutralize_focus(session)
    print(f"{LOG} {tag} {old!r}->{new!r}")
    return bool(new and new.startswith(value)), old, new, txt


def set_signed_float_row(session, matcher, value, tag):
    """Set a negative spin value: wx SpinCtrl text filters typed '-';
    WM_SETTEXT updates it directly, Enter commits; fallback spin arrows."""
    import ctypes
    from harness import process_panel as pp, winutil
    from harness import mix_dialog_util as mdu
    y, txt = find_row_mid(session, matcher)
    print(f"{LOG} {tag} row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    hit = pp.option_edit_at(session, y)
    if not hit:
        for dy in (10, -10, 14, -14, 20, -20):
            hit = pp.option_edit_at(session, y + dy)
            if hit:
                break
    if not hit:
        return False, None, None, txt
    r, h = hit
    old = mdu.edit_value(h)
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    ok_focus = False
    for _ in range(4):
        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.3)
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.15)
        winutil.real_click_screen(cx, cy)
        time.sleep(0.5)
        if pp.focus_hwnd(h) == h:
            ok_focus = True
            break
    if not ok_focus:
        print(f"{LOG} {tag} focus failed")
        return False, old, None, txt
    u = ctypes.WinDLL("user32")
    u.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                               ctypes.c_void_p, ctypes.c_wchar_p]
    u.SendMessageW.restype = ctypes.c_longlong
    u.SendMessageW(h, 0x000C, None, value)
    time.sleep(0.35)
    pre = mdu.edit_value(h)
    print(f"{LOG} {tag} after WM_SETTEXT value={pre!r}")
    if pre.startswith(value):
        mdu._send_keys([(mdu.VK_RETURN, False), (mdu.VK_RETURN, True)])
        time.sleep(0.6)
        new = mdu.edit_value(h)
        print(f"{LOG} {tag} {old!r}->{new!r}")
        if new and new.startswith(value):
            return True, old, new, txt
    # fallback: spin arrows
    rc = row_controls(session, y)
    arrows = [c for c in rc if c["cls"] == "wxWindowNR"
              and 10 <= c["w"] <= 20 and 8 <= c["h"] <= 16]
    if arrows:
        arrows.sort(key=lambda c: c["ly"])
        target_f = float(value)
        try:
            cur = float(mdu.edit_value(h))
        except (TypeError, ValueError):
            cur = None
        if cur is not None:
            for ai in (0, len(arrows) - 1):
                c = arrows[ai]
                ar = c["rect"]
                ax, ay = (ar[0] + ar[2]) // 2, (ar[1] + ar[3]) // 2
                winutil.user32.SetCursorPos(ax, ay)
                time.sleep(0.1)
                winutil.real_click_screen(ax, ay)
                time.sleep(0.25)
                try:
                    nv = float(mdu.edit_value(h))
                except (TypeError, ValueError):
                    continue
                if (nv > cur and target_f > cur) or (nv < cur and target_f < cur):
                    cur = nv
                    for _ in range(180):
                        if abs(cur - target_f) < 1e-6:
                            break
                        winutil.real_click_screen(ax, ay)
                        time.sleep(0.06)
                        try:
                            cur = float(mdu.edit_value(h))
                        except (TypeError, ValueError):
                            break
                    break
            mdu._send_keys([(mdu.VK_RETURN, False), (mdu.VK_RETURN, True)])
            time.sleep(0.6)
    new = mdu.edit_value(h)
    print(f"{LOG} {tag} {old!r}->{new!r}")
    return bool(new and new.startswith(value)), old, new, txt


# --- Developer mode -----------------------------------------------------------

def screen_box_mean(x0, y0, x1, y1):
    import cv2
    import numpy as np
    from harness import winutil
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    patch = img[max(0, y0):y1, max(0, x0):x1]
    if not patch.size:
        return None
    return tuple(int(v) for v in patch.reshape(-1, 3).mean(axis=0))


def enable_developer_mode(session):
    import m8x_238_export_gcode_gate as c238
    from harness import winutil, export_util, topbar_util, process_panel as pp
    from m7_common import _menu_item_rect
    menu = topbar_util.open_dropdown_menu(session)
    if not menu:
        print(f"{LOG} devmode: no dropdown")
        return False
    _rect, mhwnd, hmenu = menu
    rows = [(x[0], x[1]) for x in topbar_util.menu_items(hmenu)]
    print(f"{LOG} devmode dropdown={rows}")
    idx = next((i for i, l in rows if "preference" in l.lower()), None)
    if idx is None:
        return False
    mr = _menu_item_rect(mhwnd, hmenu, idx)
    x, y = (mr[0] + mr[2]) // 2, (mr[1] + mr[3]) // 2
    winutil.user32.SetCursorPos(x, y)
    time.sleep(0.2)
    winutil.real_click_screen(x, y)
    time.sleep(1.5)
    dlg = export_util.wait_toplevel(
        session.pid, lambda c, t, r: c == "#32770", timeout_s=8.0)
    print(f"{LOG} devmode prefs={dlg[:3] if dlg else None}")
    if not dlg:
        return False
    dhwnd, drect = dlg[3], dlg[2]

    def dev_labels():
        return [r for t, r, ch in export_util._children_texts(dhwnd)
                if t.strip().lower() == "developer mode"]

    cx = (drect[0] + drect[2]) // 2
    cy = (drect[1] + drect[3]) // 2
    labs = []
    for i in range(90):
        labs = dev_labels()
        if labs and any(drect[1] + 30 < (r[1] + r[3]) // 2 <
                        drect[3] - 25 for r in labs):
            print(f"{LOG} devmode scroll stop i={i} labs={labs}")
            break
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.08)
        winutil.user32.mouse_event(0x0800, 0, 0, -120, 0)
        time.sleep(0.25)
    labs = dev_labels()
    if not labs:
        winutil.close_window(dhwnd)
        return False
    lab = max(labs, key=lambda r: r[0])
    px, py = lab[0] - 24, (lab[1] + lab[3]) // 2
    before = screen_box_mean(px - 9, py - 9, px + 9, py + 9)
    winutil.user32.SetCursorPos(px, py)
    time.sleep(0.2)
    winutil.real_click_screen(px, py)
    time.sleep(1.2)
    after = screen_box_mean(px - 9, py - 9, px + 9, py + 9)
    print(f"{LOG} devmode check @({px},{py}) before={before} "
          f"after={after} lab={lab}")
    toggled = bool(before and after and sum(before) - sum(after) > 40)
    winutil.close_window(dhwnd)
    time.sleep(1.2)
    for h2, p2 in winutil.enum_windows():
        if p2 == session.pid and h2 != session.hwnd and \
                winutil.window_class(h2) == "#32770" and \
                winutil.user32.IsWindowVisible(h2):
            winutil.close_window(h2)
            time.sleep(0.6)
    winutil.force_set_foreground(session.hwnd)
    time.sleep(0.5)
    c238.switch_to_prepare(session)
    time.sleep(1.2)
    print(f"{LOG} devmode advanced="
          f"{pp.ensure_advanced(session, want=True)} "
          f"st={pp.advanced_on(session)}")
    print(f"{LOG} devmode tab="
          f"{pp.click_tab(session, 'Multimaterial', 'tower')}")
    time.sleep(1.0)
    return toggled


# --- model / filaments / paint -------------------------------------------------

def add_stringhell(session):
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
                           "Orca String Hell") is not None
    m7.dismiss_menus(session)
    time.sleep(8.0)
    return ok


def slot_summary(session):
    import m8_common as m8
    slots = m8.wait_slots(session, timeout_s=10.0)
    out = []
    for s in slots:
        combo = s.get("combo")
        txt = m8.combo_text(combo[2]) if combo and combo[2] else None
        out.append((s["slot"], txt))
    return out


def active_slots(session):
    return [s for s in slot_summary(session) if s[1]]


def dismiss_yes_warning(session):
    from harness import mixing_util, winutil
    warn = mixing_util.wait_warning_dialog(session.pid, 0, timeout_s=1.2)
    if not warn:
        return False
    kids = list(mixing_util.children(warn))
    print(f"{LOG} warning dialog texts={[t for t, c, r, h in kids][:12]}")
    yes = next(((r, h) for t, c, r, h in kids
                if t.strip().lower() == "yes"), None)
    if yes:
        r, h = yes
        cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.2)
        winutil.real_click_screen(cx, cy)
        time.sleep(1.2)
    else:
        mixing_util.dismiss_dialog(session.pid, warn)
        time.sleep(1.0)
    return True


def remove_one_filament(session):
    from harness import process_panel as pp, winutil
    before = active_slots(session)
    if len(before) <= 1:
        return before
    f = pp.frect(session)
    y0 = None
    for t, c, r, h, lx, ly in pp.kids(session):
        if c == "Static" and t.strip() == "Filaments" \
                and winutil.user32.IsWindowVisible(h):
            y0 = (r[1] + r[3]) / 2 - f[1]
            break
    if y0 is None:
        return before
    btns = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if c != "Button" or not winutil.user32.IsWindowVisible(h):
            continue
        w, hh = r[2] - r[0], r[3] - r[1]
        cy = (r[1] + r[3]) / 2 - f[1]
        if abs(cy - y0) <= 16 and 330 <= lx <= 420 \
                and 10 <= w <= 24 and 12 <= hh <= 30:
            btns.append((lx, r, h))
    btns.sort()
    if len(btns) < 2:
        return before
    r = btns[-2][1]  # middle = trash (sync, del, add)
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    for attempt in range(3):
        winutil.force_set_foreground(session.hwnd)
        time.sleep(0.25)
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.25)
        winutil.real_click_screen(cx, cy, hold_ms=150)
        time.sleep(1.0)
        dismiss_yes_warning(session)
        time.sleep(1.0)
        after = active_slots(session)
        print(f"{LOG} remove_last_filament attempt={attempt} "
              f"{len(before)}->{len(after)} slots={after}")
        if len(after) < len(before):
            return after
    return active_slots(session)


def ensure_two_filaments(session):
    slots = active_slots(session)
    for _ in range(8):
        if len(slots) <= 2:
            break
        slots = remove_one_filament(session)
    return slots


def paint_serpentine(session, blob, tile_pt):
    import numpy as np
    import m4e_mixing_paint as m4e
    from harness import winutil
    img = m4e.viewport_img(session)
    h, w = img.shape[:2]
    cx, cy, bw, bh = blob
    bx0 = max(430, cx - bw // 2 - 8)
    bx1 = min(w - 8, cx + bw // 2 + 8)
    by0 = max(70, cy - bh // 2 - 8)
    by1 = min(h - 8, cy + bh // 2 + 8)
    sub = img[by0:by1, bx0:bx1].astype(int)
    spread = sub.max(axis=2) - sub.min(axis=2)
    mask = spread > 30
    row_bounds = {}
    for yy in range(by0, by1):
        cols = np.where(mask[yy - by0, :])[0]
        if len(cols):
            row_bounds[yy] = (int(cols.min()) + bx0,
                              int(cols.max()) + bx0)
    if not row_bounds:
        print(f"{LOG} paint mask empty")
        return False
    ymin, ymax = min(row_bounds), max(row_bounds)
    rows = []
    prev = None
    for yy in range(ymin, ymax + 1):
        if yy in row_bounds:
            prev = row_bounds[yy]
            edges = (prev[0] + 1, prev[1] - 1)
            if edges[1] < edges[0]:
                mid = (prev[0] + prev[1]) // 2
                edges = (mid, mid)
            rows.append((yy, edges[0], edges[1]))
        elif prev is not None:
            edges = (prev[0] + 1, prev[1] - 1)
            if edges[1] < edges[0]:
                mid = (prev[0] + prev[1]) // 2
                edges = (mid, mid)
            rows.append((yy, edges[0], edges[1]))
    si = max(range(len(rows)), key=lambda i: (rows[i][2] - rows[i][1],
                                              -abs(rows[i][0] - cy)))
    ystart, xa0, xb0 = rows[si]
    xmid = (xa0 + xb0) // 2
    rowmask = mask[ystart - by0, :]
    for off in range(0, max(2, (xb0 - xa0) // 2), 1):
        found = False
        for cand in (xmid, xmid - off, xmid + off):
            if 0 <= cand - bx0 < len(rowmask) and rowmask[cand - bx0]:
                xmid = cand
                found = True
                break
        if found:
            break
    print(f"{LOG} paint rows={len(rows)} y={ymin}..{ymax} "
          f"start=({xmid},{ystart}) si={si}")

    def seg_xs(i):
        _yy, a, b = rows[i]
        xs = list(range(a, b + 1, 2))
        if not xs or xs[-1] != b:
            xs.append(b)
        return xs

    up = [(xmid, ystart)]
    up.extend((x, ystart) for x in seg_xs(si) if x > xmid)
    side = 1
    for i in range(si - 1, -1, -1):
        xs = seg_xs(i)
        if side == 1:
            xs = list(reversed(xs))
        up.extend((x, rows[i][0]) for x in xs)
        side = -side
    down = [(xmid, ystart)]
    xs = [x for x in seg_xs(si) if x < xmid]
    xs.reverse()
    down.extend((x, ystart) for x in xs)
    side = -1
    for i in range(si + 1, len(rows)):
        xs = seg_xs(i)
        if side == 1:
            xs = list(reversed(xs))
        down.extend((x, rows[i][0]) for x in xs)
        side = -side

    def run_drag(pts, label):
        sx, sy = m4e.client(session, *pts[0])
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(1.0)
        winutil.user32.mouse_event(0x0002, 0, 0, 0, 0)
        time.sleep(0.12)
        t0 = time.monotonic()
        for x, yy in pts:
            sx, sy = m4e.client(session, x, yy)
            winutil.user32.SetCursorPos(sx, sy)
            time.sleep(0.03)
        time.sleep(0.10)
        winutil.user32.mouse_event(0x0004, 0, 0, 0, 0)
        time.sleep(0.8)
        print(f"{LOG} paint {label} pts={len(pts)} "
              f"in {time.monotonic() - t0:.1f}s")

    t1, t2 = m4e.client(session, *tile_pt)
    winutil.user32.SetCursorPos(t1, t2)
    time.sleep(0.25)
    winutil.real_click_screen(t1, t2)
    time.sleep(1.0)
    run_drag(up, "up")
    run_drag(down, "down")
    return True


# --- slice / export -----------------------------------------------------------

def dismiss_memory_warning(session, tag=""):
    from harness import export_util, winutil, mixing_util
    changed = False
    for attempt in range(6):
        hit = None
        for cls, title, rect, hwnd in mixing_util.toplevel(session.pid):
            if cls == "#32770" and "memory usage warning" in (title or "").lower():
                hit = (rect, hwnd)
                break
        if not hit:
            break
        rect, hwnd = hit
        kids = export_util._children_texts(hwnd)
        print(f"{LOG} {tag} memory_warning attempt={attempt} kids="
              f"{[k[0] for k in kids]}")
        target = None
        for t, r, ch in kids:
            if "yes, continue" in t.strip().lower():
                target = (r, ch)
                break
        if not target:
            break
        r, ch = target
        cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        if attempt < 2:
            winutil.user32.SetCursorPos(cx, cy)
            time.sleep(0.2)
            winutil.real_click_screen(cx, cy)
        elif attempt < 4:
            winutil.msg_click_screen(cx, cy)
        else:
            winutil.msg_click_screen(cx, cy, ch)
        time.sleep(1.0)
        changed = True
    still = any(cls == "#32770" and
                "memory usage warning" in (title or "").lower()
                for cls, title, rect, hwnd in mixing_util.toplevel(session.pid))
    print(f"{LOG} {tag} memory_warning changed={changed} still={still}")
    return changed and not still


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
    if not sliced:
        if dismiss_memory_warning(session, tag + "/slice"):
            time.sleep(2.0)
            sliced = wait_slicing_done(session, timeout_s=300)[0]
    dismiss_memory_warning(session, tag)
    time.sleep(0.5)
    ok, _b = export_and_check(session, path, timeout_s=120)
    if not ok:
        if dismiss_memory_warning(session, tag + "/export"):
            time.sleep(0.8)
            ok, _b = export_and_check(session, path, timeout_s=120)
    print(f"{LOG} {tag} slice={sliced} export={ok} size="
          f"{path.stat().st_size if path.exists() else 0}")
    return sliced and ok


# --- G-code parsing -----------------------------------------------------------

def parse_gcode(txt):
    echo_all = {}
    for raw in txt.splitlines():
        s = raw.strip()
        m = ECHO_RE.match(s)
        if m and m.group(1) not in echo_all:
            echo_all[m.group(1)] = m.group(2).strip()
    echo = {k: echo_all.get(k) for k in KEYS}
    lines = txt.splitlines()
    first_lc = None
    tool_seq = []
    preheat = []
    cooldown = []
    m109 = []
    for i, raw in enumerate(lines):
        s = raw.strip()
        if first_lc is None and s == ";LAYER_CHANGE":
            first_lc = i
        mt = re.match(r"^T(\d+)\b", s)
        if mt:
            tool_seq.append((i, int(mt.group(1))))
            continue
        if "preheat T" in s:
            m2 = re.search(r"preheat T(\d+) time: (\d+)s", s)
            m3 = re.search(r"\bS(\d+)", s)
            m4 = re.search(r"\bT(\d+)\b", s)
            if m2 and m3:
                preheat.append(dict(idx=i, tool=int(m4.group(1)) if m4
                                    else int(m2.group(1)),
                                    ptime=int(m2.group(2)),
                                    temp=int(m3.group(1)), raw=s))
            continue
        if ";cooldown" in s:
            m3 = re.search(r"\bS(\d+)", s)
            m4 = re.search(r"\bT(\d+)\b", s)
            if m3 and m4:
                cooldown.append(dict(idx=i, tool=int(m4.group(1)),
                                     temp=int(m3.group(1)), raw=s))
            continue
        if re.match(r"^M109\b", s):
            m3 = re.search(r"\bS(\d+)", s)
            m4 = re.search(r"\bT(\d+)\b", s)
            if m3 and m4:
                m109.append(dict(idx=i, tool=int(m4.group(1)),
                                 temp=int(m3.group(1)), raw=s))
    post = [(i, t) for i, t in tool_seq
            if first_lc is not None and i > first_lc]
    used_raw = None
    m = re.search(r"^;\s*filament used \[g\]\s*=\s*(.*)$", txt, re.M)
    if m:
        used_raw = m.group(1).strip()
    used = None
    if used_raw:
        vals = [float(v) for v in re.split(r"[, ]+", used_raw) if v]
        used = [i + 1 for i, v in enumerate(vals) if v > 0]
    return dict(echo=echo, lines=lines, first_lc=first_lc,
                tool_seq=tool_seq, post_tc=post, preheat=preheat,
                cooldown=cooldown, m109=m109, used=used,
                used_raw=used_raw)


def analyze_changes(g):
    """Per post-toolchange: old/new tool, cooldown (standby) temp,
    restore temp, and the two preheat lines for the incoming tool."""
    import bisect
    lines = g["lines"]
    post = g["post_tc"]
    if not post:
        return dict(post_n=0, segs=[], bad=[])
    lc = g["first_lc"] if g["first_lc"] is not None else 0
    pre_idx = [q["idx"] for q in g["preheat"]]
    segs = []
    bad = []
    for k, (ti, new_tool) in enumerate(post):
        lo = post[k - 1][0] if k > 0 else lc
        old_tool = None
        for j in range(ti - 1, max(lo - 1, ti - 200), -1):
            m = re.search(r";\s*Change Tool(\d+) -> Tool(\d+)", lines[j])
            if m:
                old_tool = int(m.group(1))
                break
        if old_tool is None:
            old_tool = post[k - 1][1] if k > 0 else 0
        cool = [q for q in g["cooldown"] if lo < q["idx"] < ti]
        pre = [q for q in g["preheat"]
               if lo < q["idx"] < ti and q["tool"] == new_tool]
        nxt = post[k + 1][0] if k + 1 < len(post) else min(len(lines),
                                                          ti + 120)
        rest = [q for q in g["m109"]
                if ti < q["idx"] < min(nxt, ti + 80)
                and q["tool"] == new_tool]
        seg = dict(k=k, ti=ti, old=old_tool, new=new_tool,
                   cool=cool, pre=pre, rest=rest)
        segs.append(seg)
        if len(cool) != 1 or cool[0]["tool"] != old_tool:
            bad.append((k, "cool", cool[:2], old_tool))
        if len(pre) != 2:
            bad.append((k, "pre_n", len(pre), new_tool))
        else:
            pts = sorted(q["ptime"] for q in pre)
            if not (abs(pts[-1] - 15) <= 1 and 5 <= pts[0] < pts[-1]):
                bad.append((k, "pre_times", pts))
            if any(q["temp"] != 220 for q in pre):
                bad.append((k, "pre_temp", [q["temp"] for q in pre]))
        if not rest or rest[0]["temp"] != 220:
            bad.append((k, "restore", rest[:1]))
    return dict(post_n=len(post), segs=segs, bad=bad)


def main():
    import argparse
    import m7_common as m7
    import m8x_193
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    work = Path(args.datadir).parent
    g0 = work / "m8x_285_g0.gcode"
    g1 = work / "m8x_285_g1.gcode"
    results = {}
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = add_stringhell(session)
        info0 = m7.object_info_text(session)
        results["添加实用模型 Orca拉丝地狱"] = (
            f"PASS (info={info0[:60]!r})"
            if ok_model and ("string" in info0.lower())
            else f"FAIL (ok={ok_model}, info={info0[:60]!r})")
        if not results["添加实用模型 Orca拉丝地狱"].startswith("PASS"):
            return m7.m7_verdict(results)

        slots = ensure_two_filaments(session)
        results["设置2种耗材（槽1/槽2 Generic PLA）"] = (
            f"PASS (slots={slots})"
            if len(slots) == 2
            and all(t and "generic pla" in t.lower() for _n, t in slots)
            else f"FAIL (slots={slots})")
        if not results["设置2种耗材（槽1/槽2 Generic PLA）"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 涂第二色（使模型实际使用双工具换刀）
        pt = m7.select_object_strict(session)
        pal_ok, px = m8x_193.open_paint_gizmo(session) if pt else (False, None)
        print(f"{LOG} selected={pt} pal_ok={pal_ok}")
        if not pal_ok:
            results["涂色工具双色涂布"] = f"FAIL (selected={pt}, pal={pal_ok})"
            return m7.m7_verdict(results)
        tiles = m8x_193.palette_tile_points(session)
        target_bgr = (174, 193, 0)
        best = None
        for tpt in tiles:
            col = m8x_193.region_rgb(session, tpt, r=3)
            d = m8x_193.rgb_dist(col, target_bgr) if col else 1e9
            print(f"{LOG} tile {tpt} rgb={col} dist={d:.1f}")
            if best is None or d < best[1]:
                best = (tpt, d, col)
        if best is None:
            results["涂色工具双色涂布"] = "FAIL (no palette tiles)"
            return m7.m7_verdict(results)
        blob = m8x_193.blob_at(session, pt)
        print(f"{LOG} blob={blob} tile={best[0]}")
        painted = paint_serpentine(session, blob, best[0])
        m8x_193.close_paint_gizmo(session, px)
        time.sleep(1.0)
        results["涂色工具双色涂布"] = (
            f"PASS (painted={painted}, blob={blob})"
            if painted else "FAIL (paint failed)")
        if not results["涂色工具双色涂布"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 默认基准切片（涂色后、修改 Ooze 参数前）
        sliced0 = slice_export(session, g0, "baseline")
        ok0 = g0.exists() and g0.stat().st_size > 0
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        a0 = parse_gcode(txt0) if txt0 else None
        if a0:
            print(f"{LOG} baseline echo="
                  f"{ {k: a0['echo'].get(k) for k in KEYS} }")
            print(f"{LOG} baseline used={a0['used']} "
                  f"post={len(a0['post_tc'])} "
                  f"preheat_total={len(a0['preheat'])} "
                  f"preheat_temps={dict(Counter(q['temp'] for q in a0['preheat']))} "
                  f"preheat_times="
                  f"{Counter(q['ptime'] for q in a0['preheat']).most_common(6)} "
                  f"cooldown={len(a0['cooldown'])}")
        base_pre = len(a0["preheat"]) if a0 else 0
        base_ok = (a0 is not None
                   and first_val(a0["echo"].get("ooze_prevention")) == "1"
                   and first_val(a0["echo"].get(
                       "standby_temperature_delta")) == "-150"
                   and first_val(a0["echo"].get("preheat_steps")) == "1"
                   and first_val(a0["echo"].get("preheat_time")) == "30"
                   and a0["used"] == [1, 2]
                   and len(a0["post_tc"]) >= 50
                   and base_pre == len(a0["post_tc"])
                   and all(q["temp"] == 220 for q in a0["preheat"]))
        results["默认基准切片+导出（涂色后默认Ooze参数）"] = (
            f"PASS (echo ooze=1/delta=-150/steps=1/time=30, "
            f"used={a0['used']}, toolchanges={len(a0['post_tc'])}, "
            f"preheat={base_pre}/{len(a0['post_tc'])} (1 per toolchange), "
            f"S220)"
            if sliced0 and ok0 and base_ok else
            f"FAIL (slice={sliced0}, ok={ok0}, used="
            f"{a0['used'] if a0 else None}, "
            f"post={len(a0['post_tc']) if a0 else 0}, "
            f"preheat={base_pre}, "
            f"echo={ {k: a0['echo'].get(k) for k in KEYS[:4]} if a0 else None})")
        if not results["默认基准切片+导出（涂色后默认Ooze参数）"].startswith("PASS"):
            return m7.m7_verdict(results)

        # Developer mode → Preheat steps 行可见
        ok_dev = enable_developer_mode(session)
        print(f"{LOG} devmode={ok_dev}")
        if not ok_dev:
            results["Developer mode解锁Preheat steps"] = "FAIL"
            return m7.m7_verdict(results)
        ok_d, old_d, new_d, drow = set_signed_float_row(
            session, lambda t: "temperature variation" in t
            or "standby" in t, "-100", "standby_delta")
        print(f"{LOG} delta {old_d!r}->{new_d!r} ok={ok_d} row={drow!r}")
        time.sleep(1.0)
        ok_pt, old_pt, new_pt, prow = set_float_row(
            session, lambda t: "preheat time" in t, "15", "preheat_time")
        print(f"{LOG} preheat_time {old_pt!r}->{new_pt!r} ok={ok_pt} "
              f"row={prow!r}")
        time.sleep(1.0)
        ok_ps, old_ps, new_ps, srow = set_float_row(
            session, lambda t: "preheat steps" in t, "2", "preheat_steps")
        print(f"{LOG} preheat_steps {old_ps!r}->{new_ps!r} ok={ok_ps} "
              f"row={srow!r}")
        time.sleep(1.0)
        results["Developer mode+Ooze参数写入"] = (
            f"PASS (dev={ok_dev}, delta={new_d!r}, time={new_pt!r}, "
            f"steps={new_ps!r})"
            if ok_dev and ok_d and ok_pt and ok_ps else
            f"FAIL (dev={ok_dev}, delta={ok_d}:{old_d!r}->{new_d!r}, "
            f"time={ok_pt}:{old_pt!r}->{new_pt!r}, "
            f"steps={ok_ps}:{old_ps!r}->{new_ps!r})")
        if not results["Developer mode+Ooze参数写入"].startswith("PASS"):
            return m7.m7_verdict(results)

        sliced1 = slice_export(session, g1, "combo")
        ok1 = g1.exists() and g1.stat().st_size > 0
        txt1 = g1.read_text(errors="replace") if ok1 else ""
        a1 = parse_gcode(txt1) if txt1 else None
        results["组合后切片+导出"] = (
            f"PASS (size={g1.stat().st_size if g1.exists() else 0}, "
            f"used={a1['used'] if a1 else None})"
            if sliced1 and ok1 and a1 and a1["echo"] else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        print(f"{LOG} combo echo={a1['echo']}")
        want = {"ooze_prevention": "1",
                "standby_temperature_delta": "-100",
                "preheat_steps": "2",
                "preheat_time": "15",
                "single_extruder_multi_material": "0",
                "idle_temperature": "0,0",
                "nozzle_temperature": "220,220"}
        echo_bad = {k: first_val(a1["echo"].get(k))
                    for k, v in want.items()
                    if first_val(a1["echo"].get(k)) != v}
        if a1["used"] != [1, 2]:
            echo_bad["used"] = a1["used"]
        results["G-code回读组合参数"] = (
            f"PASS (echo={ {k: first_val(a1['echo'].get(k)) for k in want} }, "
            f"used={a1['used']})"
            if not echo_bad else f"FAIL (bad={echo_bad})")

        b1 = analyze_changes(a1)
        post_n = b1["post_n"]
        segs = b1["segs"]
        cool_n = sum(len(s["cool"]) for s in segs)
        cool_temps = Counter(q["temp"] for s in segs for q in s["cool"])
        pre_n = sum(len(s["pre"]) for s in segs)
        pre_times = Counter(q["ptime"] for s in segs
                            for q in s["pre"])
        restore_n = sum(1 for s in segs if s["rest"]
                        and s["rest"][0]["temp"] == 220)
        print(f"{LOG} combo post={post_n} cooldown_n={cool_n} "
              f"cool_temps={dict(cool_temps)} preheat_n={pre_n} "
              f"preheat_times={pre_times.most_common(8)} "
              f"restore={restore_n} bad={b1['bad'][:5]} "
              f"baseline_post={len(a0['post_tc']) if a0 else 0}")

        standby_ok = (post_n >= 50 and len(a1["post_tc"]) == len(a0["post_tc"])
                      and cool_n == post_n
                      and set(cool_temps) == {120}
                      and restore_n == post_n
                      and not any(b[1] in ("cool", "restore")
                                  for b in b1["bad"]))
        results["非活动工具待机温度120+活动工具温度220不变"] = (
            f"PASS (nozzle=220, standby=220-100=120, toolchanges={post_n}, "
            f"cooldown T<old> S120={cool_n}/{post_n}, "
            f"M109 S220 T<new> restore={restore_n}/{post_n})"
            if standby_ok else
            f"FAIL (post={post_n}, cooldown={cool_n}, "
            f"temps={dict(cool_temps)}, restore={restore_n}, "
            f"bad={b1['bad'][:5]})")

        preheat_ok = (post_n >= 50
                      and pre_n == 2 * post_n
                      and all(q["temp"] == 220 for s in segs
                              for q in s["pre"])
                      and not any(b[1] == "pre" or b[1] == "pre_n"
                                  or b[1] == "pre_times"
                                  or b[1] == "pre_temp"
                                  for b in b1["bad"])
                      and set(pre_times) != set())
        results["换料前2步预热（2条220℃指令/15s）+换回恢复温度"] = (
            f"PASS (preheat={pre_n}/{2 * post_n} "
            f"(2 per toolchange), temps=S220, times={dict(pre_times)}, "
            f"restore={restore_n}/{post_n})"
            if preheat_ok else
            f"FAIL (post={post_n}, preheat={pre_n}, "
            f"times={dict(pre_times)}, bad={b1['bad'][:5]})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
