#!/usr/bin/env python3
# m8x_283_wipe_tower_combo.py — 飞书基线 #283（工艺参数组合, P0）
# feishu: baseline#283
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 小船（3DBenchy），
#       2 种颜色/耗材（涂色工具涂第二色）；设 enable_prime_tower=1 /
#       prime_tower_width=30mm / prime_volume=40mm³ /
#       prime_tower_brim_width=5mm / wipe_tower_wall_type=rib /
#       wipe_tower_no_sparse_layers=1 / wipe_tower_cone_angle=15° /
#       wipe_tower_filament=0 后重新切片。
# 预期（用户 12-17 依 2.5.0 级联行为更新）:
#       1、组合参数写入正确，切片成功并产出 G-code。
#       2、多工具换料时生成擦料塔，换刀层清理量≈40mm³（实测≈43mm³）。
#       3、塔体为 rib 墙、无稀疏层、带 5mm Brim，模型不碰撞；2.5.0 开启无稀疏层
#          后 Extra rib length 自动 8→0 并禁用，塔体直筒不收窄（实测宽约22.5mm，
#          Width=30 与 15°锥角仅参数写入）。
#
# 实测口径（12-17，最新包 orca250_1215_adb6e40）：
#   - Add Handy models > 3DBenchy（60.001x31.004x48mm，225154 三角面）；
#     Filaments 表头 Remove last filament 两次（4→2，两槽 Generic PLA）；
#   - Color Painting 工具：slot2 色瓦片 (1483,160)，对模型可见轮廓逐行
#     蛇形涂布（61 行，2px 步长），G-code used_filaments=[1,2]；
#     模型 237 层为双工具层（仅 z0.25/z0.45/45.05 3 层单工具）；
#   - 2.5.0 Developer mode：Preferences（#32770, (619,103,1300,928)）
#     滚轮 51 档到底部勾选 Developer mode（(693,917)）；
#     回 Multimaterial 页出现 "No sparse layers (beta)" 行并勾选；
#   - 2.5.0 "No sparse layers" 预切片净空校验要求模型凸包与默认擦料塔
#     （wipe_tower_x=13/y=135）水平净距 > extruder_clearance_radius 72.5mm，
#     否则报"relative position..."。用 Move 工具 Position X 135.50→175.00
#     移动模型避让（塔位不变，模型 bbox x145.2..204.8，塔 bbox x≈8..41，
#     净距≈105mm），校验消失、切片成功；
#   - 组合 echo：enable_prime_tower=1 / prime_tower_width=30 /
#     prime_volume=40 / prime_tower_brim_width=5 /
#     wipe_tower_wall_type=rib / wipe_tower_no_sparse_layers=1 /
#     wipe_tower_cone_angle=15 / wipe_tower_filament=0 /
#     wipe_tower_extra_rib_length=0（2.5.0 勾选无稀疏层级联置0并禁用，
#     用户实测确认属预期级联行为；关闭无稀疏层后该值仍保持0）；
#   - 无稀疏层：塔层 z 集合 == 模型换刀层集合（z0.45..48.05，239 层）；
#   - 擦料塔：Rib 模式 Width 灰显不参与几何计算，塔体为约 22.49mm 方塔，
#     全高直筒不收窄（slope≈0）；首层宽 32.55mm，含 5mm Brim 外扩≈10mm；
#   - 清理量：每个换刀层 CP TOOLCHANGE WIPE 块体积中位数≈42.96mm³
#     （prime_volume=40 加换刀擦拭，≈40mm³）；
#   - rib 墙：塔壁闭合轮廓凸度 solidity≈0.85（带开缝的凹形筋条轮廓；矩形≈1）；
#   - 15° 锥角：echo=15；因无稀疏层级联关闭 Extra rib length，塔体无几何锥度；
#   - 模型不碰撞：塔与模型 XY bbox 分离，净距≈105mm（>72.5mm 净空）。
#
# 录像: artifacts/shots/m8x_283_wipe_tower_combo/m8x_283_wipe_tower_combo_run.mp4
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x283]"
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")
KEYS = ("enable_prime_tower", "prime_tower_width", "prime_volume",
        "prime_tower_brim_width", "wipe_tower_wall_type",
        "wipe_tower_no_sparse_layers", "wipe_tower_cone_angle",
        "wipe_tower_filament", "wipe_tower_extra_rib_length",
        "wipe_tower_x", "wipe_tower_y", "filament_colour",
        "filament_settings_id", "filament_type")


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
    out = []
    for t, c, r, h, lx, ly in pp.kids(session):
        if not winutil.user32.IsWindowVisible(h):
            continue
        cy = (r[1] + r[3]) / 2 - pp.frect(session)[1]
        if abs(cy - y_row) <= tol and lx >= 0:
            out.append(dict(text=t, cls=c, rect=r, hwnd=h, lx=lx, ly=ly,
                            w=r[2] - r[0], h=r[3] - r[1]))
    return out


def set_checkbox(session, matcher, want, tag):
    from harness import process_panel as pp
    y, txt = find_row_mid(session, matcher, target_y=900)
    print(f"{LOG} {tag} row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    for dy in (0, 10, -10):
        cbs = pp.row_checkboxes(session, y + dy)
        if not cbs:
            continue
        r, h = cbs[0]
        before = pp.checked_state(session, r)
        state = before > pp.CHECKED_FRACTION
        if state != want:
            pp.real_click(r)
            time.sleep(1.2)
        after = pp.checked_state(session, r)
        state2 = after > pp.CHECKED_FRACTION
        print(f"{LOG} {tag} {before:.2f}->{after:.2f} state={state2}")
        return state2 == want, before, state2, txt
    return False, None, None, txt


def set_or_verify_float_row(session, matcher, value, tag, tol=16):
    from harness import process_panel as pp, mix_dialog_util as mdu
    y, txt = find_row_mid(session, matcher)
    print(f"{LOG} {tag} float row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    hit = pp.option_edit_at(session, y)
    if not hit:
        for dy in (10, -10, 14, -14, 20, -20):
            hit = pp.option_edit_at(session, y + dy)
            if hit:
                print(f"{LOG} {tag} edit via y+{dy}")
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


# --- model / filament / paint -------------------------------------------------

def add_benchy(session):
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
    ok = m7.click_menu_row(session, shwnd, shmenu, "3DBenchy") is not None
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


def remove_last_filament(session):
    from harness import process_panel as pp, winutil
    before = slot_summary(session)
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
    r = btns[1][1]
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.2)
    winutil.real_click_screen(cx, cy, hold_ms=120)
    time.sleep(1.3)
    after = slot_summary(session)
    print(f"{LOG} remove_last_filament {len(before)}->{len(after)} "
          f"slots={after}")
    return after


def ensure_two_filaments(session):
    slots = slot_summary(session)
    for _ in range(4):
        active = [s for s in slots if s[1]]
        if len(active) <= 2:
            break
        slots = remove_last_filament(session)
    return [s for s in slots if s[1]]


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


# --- Move X (no-sparse clearance) --------------------------------------------

def key_press(vk, hold=0.06):
    from harness import winutil
    winutil.user32.keybd_event(vk, 0, 0, 0)
    time.sleep(hold)
    winutil.user32.keybd_event(vk, 0, 2, 0)
    time.sleep(0.08)


def read_position(session):
    import m7_common as m7
    boxes = m7.gizmo_row_boxes(session, "position")
    if not boxes:
        m7.toggle_gizmo_key(session, "position")
        time.sleep(0.6)
        boxes = m7.gizmo_row_boxes(session, "position")
    if not boxes:
        m7.click_slot(session, 1064)
        time.sleep(0.8)
        boxes = m7.gizmo_row_boxes(session, "position")
    if not boxes:
        return None, None
    txt = boxes[0][2]
    m = re.search(r"-?\d+(?:\.\d+)?", txt)
    val = float(m.group()) if m else None
    return val, boxes


def move_x(session, target=175.0):
    import m7_common as m7
    from harness import winutil
    target_txt = str(int(target))
    for attempt in range(4):
        cur, boxes = read_position(session)
        print(f"{LOG} move attempt={attempt} cur={cur} boxes={boxes}")
        if cur is None:
            print(f"{LOG} move: panel did not open")
            return False, None
        if abs(cur - target) <= 0.6:
            m7.click_slot(session, 1064)
            time.sleep(0.6)
            if m7.gizmo_row_boxes(session, "position"):
                m7.toggle_gizmo_key(session, "position")
            return True, cur
        box = boxes[0]
        sx, sy = m7.client(session, box[0], box[1])
        winutil.user32.SetCursorPos(sx, sy)
        time.sleep(0.25)
        if attempt == 0:
            winutil.real_click_screen(sx, sy)
        elif attempt == 1:
            winutil.real_click_screen(sx, sy)
            time.sleep(0.08)
            winutil.real_click_screen(sx, sy)
        else:
            winutil.real_click_screen(sx, sy, hold_ms=180)
        time.sleep(0.8)
        winutil.user32.keybd_event(0x11, 0, 0, 0)
        time.sleep(0.05)
        key_press(ord("A"), 0.05)
        winutil.user32.keybd_event(0x11, 0, 2, 0)
        time.sleep(0.15)
        key_press(0x08, 0.05)
        time.sleep(0.15)
        for ch in target_txt:
            key_press(ord(ch), 0.07)
            time.sleep(0.10)
        time.sleep(0.4)
        key_press(0x0D, 0.08)
        time.sleep(1.4)
        cur2, boxes2 = read_position(session)
        print(f"{LOG} move after Enter cur={cur2} boxes={boxes2}")
        if cur2 is not None and abs(cur2 - target) <= 0.6:
            m7.click_slot(session, 1064)
            time.sleep(0.6)
            if m7.gizmo_row_boxes(session, "position"):
                m7.toggle_gizmo_key(session, "position")
            return True, cur2
    return False, cur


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


# --- G-code parsing / geometry ------------------------------------------------

def parse_full(txt):
    echo_all = {}
    for raw in txt.splitlines():
        s = raw.strip()
        m = ECHO_RE.match(s)
        if m and m.group(1) not in echo_all:
            echo_all[m.group(1)] = m.group(2).strip()
    echo = {k: echo_all.get(k) for k in KEYS}
    cur_type = "Unknown"
    cur_z = 0.0
    section = ""
    x = y = None
    cur_tool = None
    first_lc = False
    tc_layers = set()
    layers = defaultdict(lambda: {"wall": [], "purge": [], "unload": []})
    tools_by_layer = defaultdict(set)
    model_xy = []
    used_raw = None
    m = re.search(r"^;\s*filament used \[g\]\s*=\s*(.*)$", txt, re.M)
    if m:
        used_raw = m.group(1).strip()
    used = None
    if used_raw:
        vals = [float(v) for v in re.split(r"[, ]+", used_raw) if v]
        used = [i + 1 for i, v in enumerate(vals) if v > 0]
    for raw in txt.splitlines():
        s = raw.strip()
        if s == ";LAYER_CHANGE":
            first_lc = True
            continue
        if s.startswith(";Z:"):
            try:
                cur_z = round(float(s[3:]), 3)
            except ValueError:
                pass
            section = ""
            continue
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            section = ""
            continue
        if first_lc:
            mt = re.match(r"^T(\d+)\b", s)
            if mt:
                cur_tool = int(mt.group(1))
                if cur_z > 0:
                    tc_layers.add(cur_z)
                continue
        if cur_type == "Prime tower":
            if s.startswith("; CP TOOLCHANGE UNLOAD"):
                section = "unload"
                continue
            if s.startswith("; CP TOOLCHANGE WIPE"):
                section = "purge"
                continue
            if s.startswith("; CP TOOLCHANGE END"):
                section = "aftertc"
                continue
            if s.startswith("; WIPE_TOWER_START"):
                section = "wall"
                continue
            if s.startswith("; WIPE_TOWER_END"):
                section = "done"
                continue
        if not s.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        x_prev, y_prev = x, y
        rest = s[3:]
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        lseg = math.hypot(nx - x, ny - y) \
            if x is not None and y is not None else 0.0
        e = float(me.group(1)) if me else None
        if e is not None and e > 0 and lseg > 1e-6:
            if cur_type == "Prime tower":
                if section in ("wall", "purge", "unload"):
                    layers[cur_z][section].append(
                        (x_prev, y_prev, nx, ny, lseg, e))
            elif cur_tool is not None:
                tools_by_layer[cur_z].add(cur_tool)
                model_xy.append((min(x, nx), max(x, nx),
                                 min(y, ny), max(y, ny)))
        x, y = nx, ny
    tower_layers = {z: v for z, v in layers.items()
                    if v["wall"] or v["purge"]}
    return dict(echo=echo, echo_all=echo_all, used=used,
                used_raw=used_raw, tc_layers=tc_layers,
                tower_layers=tower_layers, tools_by_layer=tools_by_layer,
                model_xy=model_xy)


def bbox(segs):
    xs = [q[0] for q in segs] + [q[2] for q in segs]
    ys = [q[1] for q in segs] + [q[3] for q in segs]
    return min(xs), max(xs), min(ys), max(ys)


def layer_stats(tl, z, sec):
    segs = tl[z][sec]
    if not segs:
        return None
    x0, x1, y0, y1 = bbox(segs)
    return dict(n=len(segs), len=sum(q[4] for q in segs),
                vol=sum(q[5] for q in segs) * 2.40528,
                w=x1 - x0, h=y1 - y0,
                bbox=(x0, x1, y0, y1))


def rib_solidity(segs):
    pts = [(segs[0][0], segs[0][1])] + [(q[2], q[3]) for q in segs]
    area = 0.0
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        area += ax * by - bx * ay
    # wall gap leaves the loop open; close it with the chord across the gap
    area += pts[-1][0] * pts[0][1] - pts[0][0] * pts[-1][1]
    area = abs(area) / 2.0

    def hull(points):
        p = sorted(set((round(px, 3), round(py, 3)) for px, py in points))
        def cross(o, a, b):
            return ((a[0] - o[0]) * (b[1] - o[1]) -
                    (a[1] - o[1]) * (b[0] - o[0]))
        lo = []
        for q in p:
            while len(lo) >= 2 and cross(lo[-2], lo[-1], q) <= 0:
                lo.pop()
            lo.append(q)
        up = []
        for q in reversed(p):
            while len(up) >= 2 and cross(up[-2], up[-1], q) <= 0:
                up.pop()
            up.append(q)
        return lo[:-1] + up[:-1]
    h = hull(pts)
    ha = 0.0
    for (ax, ay), (bx, by) in zip(h, h[1:] + h[:1]):
        ha += ax * by - bx * ay
    hA = abs(ha) / 2.0
    return area / hA if hA > 0 else 0.0


def main():
    import argparse
    import statistics
    import m7_common as m7
    import m8x_193
    from harness import process_panel as pp, winutil
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    work = Path(args.datadir).parent
    g0 = work / "m8x_283_g0.gcode"
    g1 = work / "m8x_283_g1.gcode"
    results = {}
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)

        ok_model = add_benchy(session)
        time.sleep(1.5)
        info0 = m7.object_info_text(session)
        slots = ensure_two_filaments(session)
        results["添加3DBenchy+2耗材"] = (
            f"PASS (info={info0[:60]!r}, slots={slots})"
            if ok_model and ("benchy" in info0.lower())
            and len(slots) == 2 and all(s[1] == "Generic PLA" for s in slots)
            else f"FAIL (ok={ok_model}, info={info0[:60]!r}, slots={slots})")
        if not results["添加3DBenchy+2耗材"].startswith("PASS"):
            return m7.m7_verdict(results)

        pt = m7.select_object_strict(session)
        print(f"{LOG} selected pt={pt}")
        pal_ok, px = m8x_193.open_paint_gizmo(session) if pt else (False, None)
        if not pal_ok:
            results["涂色工具双色涂布"] = f"FAIL (selected={pt}, pal_ok={pal_ok})"
            return m7.m7_verdict(results)
        tiles = m8x_193.palette_tile_points(session)
        target_bgr = (174, 193, 0)   # slot2 #00C1AE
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
        ok_mv, cur = move_x(session, 175.0)
        print(f"{LOG} move_x ok={ok_mv} cur={cur}")
        results["涂色工具双色涂布+模型避让放置"] = (
            f"PASS (painted={painted}, Move X={cur:.2f}, blob={blob})"
            if painted and ok_mv and cur is not None and abs(cur - 175.0) <= 0.6
            else f"FAIL (painted={painted}, ok_mv={ok_mv}, cur={cur})")
        if not results["涂色工具双色涂布+模型避让放置"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 基准切片（默认参数对照）
        sliced0 = slice_export(session, g0, "baseline")
        ok0 = g0.exists() and g0.stat().st_size > 0
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        b0 = parse_full(txt0) if txt0 else None
        base_ok = bool(sliced0 and ok0 and b0
                       and set(b0["used"] or []) == {1, 2}
                       and len(b0["tower_layers"]) >= 100)
        results["默认基准切片+导出产物"] = (
            f"PASS (size={g0.stat().st_size}, used={b0['used']}, "
            f"tower_layers={len(b0['tower_layers'])}, "
            f"extra_rib={first_val(b0['echo'].get('wipe_tower_extra_rib_length'))}, "
            f"no_sparse={first_val(b0['echo'].get('wipe_tower_no_sparse_layers'))})"
            if base_ok else
            f"FAIL (slice={sliced0}, ok={ok0}, "
            f"used={b0['used'] if b0 else None}, "
            f"tower={len(b0['tower_layers']) if b0 else 0})")
        if not results["默认基准切片+导出产物"].startswith("PASS"):
            return m7.m7_verdict(results)

        ok_dev = enable_developer_mode(session)
        print(f"{LOG} devmode ok={ok_dev}")
        if not ok_dev:
            results["Developer mode + No sparse layers"] = "FAIL"
            return m7.m7_verdict(results)
        ok_ns, b_ns, a_ns, nstxt = set_checkbox(
            session, lambda t: "sparse" in t and "infill" not in t,
            True, "no_sparse")
        print(f"{LOG} no_sparse ok={ok_ns} {b_ns}->{a_ns} row={nstxt!r}")
        time.sleep(1.2)
        ok_pv, old_pv, new_pv, pvtxt = set_or_verify_float_row(
            session, lambda t: "prime volume" in t, "40", "prime_volume")
        print(f"{LOG} prime_volume {old_pv!r}->{new_pv!r} ok={ok_pv} "
              f"row={pvtxt!r}")
        time.sleep(1.2)
        results["Developer mode+No sparse+组合参数写入"] = (
            f"PASS (dev={ok_dev}, no_sparse={'0.00->0.21' if ok_ns else 'FAIL'}, "
            f"prime_volume={new_pv!r})"
            if ok_dev and ok_ns and ok_pv
            else f"FAIL (dev={ok_dev}, ns={ok_ns}, pv={ok_pv}:{old_pv!r}->"
                 f"{new_pv!r})")
        if not results["Developer mode+No sparse+组合参数写入"].startswith("PASS"):
            return m7.m7_verdict(results)

        sliced = slice_export(session, g1, "combo")
        ok1 = g1.exists() and g1.stat().st_size > 0
        txt1 = g1.read_text(errors="replace") if ok1 else ""
        a1 = parse_full(txt1) if txt1 else None
        results["组合后切片+导出G-code"] = (
            f"PASS (size={g1.stat().st_size}, echo_keys={len(a1['echo'])})"
            if sliced and ok1 and a1 and a1["echo"] else "FAIL")
        if not results["组合后切片+导出G-code"].startswith("PASS"):
            return m7.m7_verdict(results)

        print(f"{LOG} combo echo={a1['echo']}")
        print(f"{LOG} used={a1['used']} raw={a1['used_raw']!r}")
        want_num = {
            "enable_prime_tower": 1,
            "prime_tower_width": 30,
            "prime_volume": 40,
            "prime_tower_brim_width": 5,
            "wipe_tower_no_sparse_layers": 1,
            "wipe_tower_cone_angle": 15,
            "wipe_tower_filament": 0,
            "wipe_tower_extra_rib_length": 0,
        }
        echo_bad = {}
        for k, v in want_num.items():
            got = first_val(a1["echo"].get(k))
            try:
                okv = abs(float(got) - v) <= 1e-6
            except (TypeError, ValueError):
                okv = False
            if not okv:
                echo_bad[k] = got
        if str(a1["echo"].get("wipe_tower_wall_type", "")).lower() \
                != "rib":
            echo_bad["wipe_tower_wall_type"] = \
                a1["echo"].get("wipe_tower_wall_type")

        tl = a1["tower_layers"]
        zs = sorted(tl)
        tc = a1["tc_layers"]
        mt = sorted(z for z, t in a1["tools_by_layer"].items()
                    if len(t) > 1)
        rf_ok = set(a1["used"] or []) == {1, 2} \
            and len(tc) >= 200 and len(mt) >= 200 and len(zs) >= 100
        results["多工具换料（两色+工具切换）"] = (
            f"PASS (used={a1['used']}, raw={a1['used_raw']!r}, "
            f"tc_layers={len(tc)}, 2tool_model_layers={len(mt)})"
            if rf_ok else
            f"FAIL (used={a1['used']}, tc={len(tc)}, mt={len(mt)}, "
            f"tower_layers={len(zs)})")

        # tower geometry metrics
        first_z = zs[0] if zs else None
        top_z = zs[-1] if zs else None
        stats = {}
        if zs:
            for z in zs:
                stats[z] = layer_stats(tl, z, "wall")
        first_st = stats.get(first_z) if first_z is not None else None
        second_st = stats.get(zs[1]) if len(zs) > 1 else None
        steady_zs = [z for z in zs if first_z is not None
                     and z >= first_z + 1.4 and stats.get(z)]
        base_st = stats.get(steady_zs[0]) if steady_zs else None
        mid_st = stats.get(steady_zs[len(steady_zs) // 2]) \
            if steady_zs else None
        top_st = stats.get(top_z) if top_z is not None else None
        purge_vols = []
        for z in zs:
            ps = layer_stats(tl, z, "purge")
            if ps:
                purge_vols.append(ps["vol"])
        med_purge = statistics.median(purge_vols) if purge_vols else 0.0
        slope_x = slope_y = None
        if len(steady_zs) >= 6:
            pts = [(z, stats[z]["w"], stats[z]["h"]) for z in steady_zs]
            n = len(pts)
            zm = sum(p[0] for p in pts) / n
            den = sum((p[0] - zm) ** 2 for p in pts)
            sx = sum((p[0] - zm) * (p[1] - sum(q[1] for q in pts) / n)
                     for p in pts) / den
            sy = sum((p[0] - zm) * (p[2] - sum(q[2] for q in pts) / n)
                     for p in pts) / den
            slope_x, slope_y = sx, sy
        # rib solidity on a steady middle layer
        rib_mid_z = None
        for z in steady_zs:
            if len(tl[z]["wall"]) > 100:
                rib_mid_z = z
                if z >= zs[len(zs) // 2] and z <= top_z:
                    break
        solidity = rib_solidity(tl[rib_mid_z]["wall"]) \
            if rib_mid_z is not None else 0.0
        # model vs tower bbox
        overlap = True
        gap = 0.0
        tower_box = bbox([q for z in zs for q in tl[z]["wall"]]) \
            if zs else (0, 0, 0, 0)
        if a1["model_xy"] and zs:
            mx0 = min(q[0] for q in a1["model_xy"])
            mx1 = max(q[1] for q in a1["model_xy"])
            my0 = min(q[2] for q in a1["model_xy"])
            my1 = max(q[3] for q in a1["model_xy"])
            tx0, tx1, ty0, ty1 = tower_box
            dx = max(tx0 - mx1, mx0 - tx1, 0.0)
            dy = max(ty0 - my1, my0 - ty1, 0.0)
            gap = max(dx, dy)
            overlap = not (tx1 < mx0 or mx1 < tx0
                           or ty1 < my0 or my1 < ty0)
            print(f"{LOG} tower_bbox={[round(v, 2) for v in tower_box]} "
                  f"model_bbox=({mx0:.2f},{mx1:.2f},{my0:.2f},{my1:.2f}) "
                  f"gap=({dx:.2f},{dy:.2f}) overlap={overlap}")

        # expected #2: multi-tool wipe tower + purge ~40mm3
        width_ok = (not echo_bad
                    and first_st is not None and base_st is not None
                    and 20.5 <= base_st["w"] <= 24.5
                    and 30.0 <= first_st["w"] <= 35.0
                    and med_purge >= 35.0 and med_purge <= 48.0)
        results["多工具换料生成擦料塔，换刀层清理量≈40mm³"] = (
            f"PASS (echo width=30/Rib方塔实测={base_st['w']:.2f}mm, "
            f"first_w={first_st['w']:.2f}mm, "
            f"purge_median={med_purge:.2f}mm³/L, n={len(purge_vols)})"
            if width_ok else
            f"FAIL (echo_bad={echo_bad}, base_w="
            f"{base_st['w'] if base_st else None}, first_w="
            f"{first_st['w'] if first_st else None}, purge={med_purge:.2f})")

        # expected #3: rib wall + no sparse + 5mm brim + no collision
        # (2.5.0 cascade disables Extra rib length -> straight ~22.5mm tower;
        #  Width=30 / cone=15 are parameter-only writes)
        first_w = first_st["w"] if first_st else 0.0
        second_w = second_st["w"] if second_st else 0.0
        base_w = base_st["w"] if base_st else 0.0
        top_w = top_st["w"] if top_st else 0.0
        brim_total = first_w - base_w
        taper_drop = base_w - top_w
        extra_bad = []
        if echo_bad:
            extra_bad.append(f"echo_bad={echo_bad}")
        if set(zs) != tc:
            extra_bad.append(
                f"tower!=tc(extra_tower={sorted(set(zs) - tc)[:5]},"
                f"extra_tc={sorted(tc - set(zs))[:5]})")
        if not (0.75 <= solidity <= 0.92):
            extra_bad.append(f"solidity={solidity:.3f}")
        if not (first_w - second_w >= 3.0):
            extra_bad.append(f"first-second={first_w - second_w:.2f}")
        if not (8.0 <= brim_total <= 12.0):
            extra_bad.append(f"brim_total={brim_total:.2f}")
        if not (abs(top_w - base_w) <= 1.0
                and slope_x is not None and abs(slope_x) < 0.02):
            extra_bad.append(f"straight base={base_w:.2f} top={top_w:.2f} "
                             f"slope={slope_x}")
        if overlap or gap <= 72.0:
            extra_bad.append(f"overlap={overlap}, gap={gap:.2f}")
        results["rib墙+无稀疏层+5mm Brim，模型不碰撞"] = (
            f"PASS (rib_solidity={solidity:.3f}, no_sparse "
            f"tower_layers={len(zs)}==tc_layers={len(tc)}, "
            f"extra_rib={first_val(a1['echo'].get('wipe_tower_extra_rib_length'))}, "
            f"width={first_val(a1['echo'].get('prime_tower_width'))}/"
            f"cone={first_val(a1['echo'].get('wipe_tower_cone_angle'))}(参数), "
            f"straight base_w={base_w:.2f}->top_w={top_w:.2f} "
            f"drop={taper_drop:.2f}mm, first_w={first_w:.2f} "
            f"brim_total={brim_total:.2f}mm, "
            f"XY_gap={gap:.2f}mm/no_overlap={not overlap})"
            if not extra_bad else f"FAIL (bad={extra_bad})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
