#!/usr/bin/env python3
# m8x_286_flush_destination_combo.py — 飞书基线 #286（工艺参数组合, P0）
# feishu: baseline#286
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 小船，设置2种颜色/耗材
#       （涂色工具涂第二色）；再添加一个对象（Cube）作为冲刷目标，并开启
#       Enable support=1；默认基准切片；设 enable_support=1 /
#       flush_into_infill=1 / flush_into_objects=1（仅第二个对象）/
#       flush_into_support=1 / prime_volume=40mm³ 后重新切片。
# 预期（用户 12-18 依 2.4.2 参照 286.gcode 更新）:
#       1、组合参数写入正确，切片成功并产出 G-code。
#       2、冲刷废料按目标导入填充、对象和支撑。
#       3、擦料塔废料减少，冲刷体积≈40mm³，模型外形不变。
#
# 实测口径（12-18，最新包 orca250_1215_adb6e40，与用户 2.4.2 参照
#           286.gcode 一致）：
#   - 3DBenchy（60x31x48mm）涂色第二色后，Add Primitive > Cube（27mm）作为
#     第二个对象；基准（默认）：enable_support=0 / flush_into_infill=0 /
#     flush_into_objects=0 / flush_into_support=1 / prime_volume=45；
#     used=[1,2]，239 次换刀（T0/T1=119/120）；无 Support；Cube 全 T0；
#     Prime tower 总挤出长 155354.0mm / 总体积 14679.60mm³；
#     每换刀层 CP TOOLCHANGE WIPE 体积中位数≈47.09mm³；
#   - Support 页勾 Enable support；Multimaterial 页勾 Flush into objects'
#     infill、Prime volume 45→40；Process 切 Objects，左侧对象树点选 Cube，
#     Multimaterial 页勾 Flush into this object（仅 Cube）；注意
#     flush_into_objects 为对象级设置，G-code 头只输出全局值 0，
#     实际效果体现在 Cube 的 T0/T1 混色挤出；
#   - 组合 echo：enable_support=1 / flush_into_infill=1 /
#     flush_into_support=1 / prime_volume=40 / flush_into_objects=0(全局头)；
#     used=[1,2]，239 次换刀不变（T0/T1=119/120）；
#   - 冲刷去向（2.5.0 vs 基准实测，逐段长度）：
#     * 填充：3DBenchy Sparse infill T0 13104.6→7733.6（-5371.0mm），
#       T1 2147.6→7518.6（+5371.0mm），总长不变；
#     * 对象：Cube 基准仅 T0 76390.7mm；组合变为 T0 39649.5 / T1 36741.2
#       （混色冲刷），总长不变；G-code 中对象名 Cube_id_1_copy_0；
#     * 支撑：组合生成 Support（T0 9145.3 / T1 7884.4）与
#       Support interface（T0 483.3 / T1 475.2），两工具混合冲刷；
#   - 擦料塔废料减少：总挤出长 155354.0→143077.2mm（-12276.8mm），
#     总体积 14679.60→13530.60mm³（-1149.0mm³）；每换刀层 CP TOOLCHANGE
#     WIPE 体积中位数≈42.96mm³（≈40mm³，prime_volume=40）；
#   - 模型外形不变：3DBenchy（不含新增 Support/Interface）与 Cube 各类型
#     挤出总长与基准逐项一致（差<1mm；冲刷只改变挤出工具号，不改刀路）。
#
# 录像: artifacts/shots/m8x_286_flush_destination_combo/m8x_286_flush_destination_combo_run.mp4
import math
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x286]"
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")
KEYS = ("enable_support", "support_type", "support_filament",
        "support_interface_filament", "flush_into_infill",
        "flush_into_objects", "flush_into_support", "prime_volume",
        "enable_prime_tower", "prime_tower_width", "wipe_tower_wall_type",
        "filament_settings_id", "filament_colour", "filament_type",
        "layer_height", "print_settings_id", "different_settings_to_system")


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


def set_float_row(session, matcher, value, tag):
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


def set_enable_support(session, want=True):
    from harness import process_panel as pp
    y, txt = find_row(session, lambda t: "enable support" in t, max_down=12)
    print(f"{LOG} enable_support row y={y} txt={txt!r}")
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
        print(f"{LOG} enable_support {before:.2f}->{after:.2f} "
              f"state={state2}")
        return state2 == want, before, state2, txt
    return False, None, None, txt


# --- model / filaments / paint / second object ---------------------------------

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


def add_cube(session):
    import m7_common as m7
    import m8x_240_arrange_plate as c240
    menu = c240.open_plate_menu(session)
    if not menu:
        return False
    sub = m7.click_menu_row(session, menu[0], menu[1], "Add Primitive",
                            nested=True)
    if not sub:
        m7.dismiss_menus(session)
        return False
    _i, (sh, shm) = sub
    rows = [l for _j, l in m7.list_menu(shm)]
    print(f"{LOG} primitive rows={rows}")
    ok = m7.click_menu_row(session, sh, shm, "Cube") is not None
    m7.dismiss_menus(session)
    time.sleep(1.5)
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
    r = btns[-2][1]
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


# --- Objects scope / object row flush option ----------------------------------

def ocr_rows_band(session, y0, y1, x0=0, x1x=430, scale=4):
    from harness import mix_dialog_util as mdu
    from harness.anchors import capture_bgr
    img = capture_bgr(session)
    crop = img[y0:y1, x0:x1x]
    if crop.size == 0:
        return []
    words = mdu.ocr_words_img(crop, scale=scale)
    items = sorted([(w, x + x0, y + y0, ww, hh)
                    for w, x, y, ww, hh in words],
                   key=lambda q: q[2] + q[4] / 2)
    groups = []
    for w, x, y, ww, hh in items:
        cy = y + hh / 2
        if groups and abs(cy - groups[-1][0]) <= 9:
            groups[-1][1].append((w, x, y, ww, hh))
            groups[-1][0] = sum(t[2] + t[4] / 2
                                for t in groups[-1][1]) / len(groups[-1][1])
        else:
            groups.append([cy, [(w, x, y, ww, hh)]])
    return [(int(cy), " ".join(t[0] for t in sorted(v, key=lambda q: q[1])))
            for cy, v in groups]


def click_scope(session, label):
    from harness import export_util, winutil
    rows = export_util._children_texts(session.hwnd)
    proc = next(((t, r) for t, r, h in rows if t.strip() == "Process"), None)
    if not proc:
        return False
    band = ocr_rows_band(session, proc[1][1] - 8, proc[1][3] + 8,
                         x0=0, x1x=430, scale=3)
    # band rows are grouped; need word positions -> raw OCR again
    from harness import mix_dialog_util as mdu
    from harness.anchors import capture_bgr
    img = capture_bgr(session)
    crop = img[proc[1][1] - 8:proc[1][3] + 8, 0:430]
    ws = mdu.ocr_words_img(crop, scale=3)
    hit = None
    for w, x, y, ww, hh in ws:
        if w.lower().startswith(label.lower()):
            hit = (w, x, y + proc[1][1] - 8, ww, hh)
            break
    print(f"{LOG} scope OCR={[q[0] for q in ws]}")
    if not hit:
        return False
    w, x, y, ww, hh = hit
    cx, cy = x + ww // 2, y + hh // 2
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.25)
    winutil.real_click_screen(cx, cy)
    time.sleep(1.5)
    print(f"{LOG} clicked scope {label} @({cx},{cy})")
    return True


def click_tree_cube(session):
    from harness import winutil
    import m7_common as m7
    rows = ocr_rows_band(session, 520, 680)
    print(f"{LOG} tree rows={rows}")
    hit = next(((y, t) for y, t in rows
                if "cube" in t.lower() or "立方" in t), None)
    if hit:
        cx, cy = 60, hit[0]
    else:
        print(f"{LOG} Cube row OCR missed; use second object row y=593")
        cx, cy = 60, 593
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.25)
    winutil.real_click_screen(cx, cy)
    time.sleep(1.0)
    info = m7.object_info_text(session)
    print(f"{LOG} tree click @({cx},{cy}) info={info[:90]!r}")
    ok = "cube" in info.lower() or "立方" in info
    if not ok and hit is None:
        # try neighboring row
        winutil.user32.SetCursorPos(60, 572)
        time.sleep(0.2)
        winutil.real_click_screen(60, 572)
        time.sleep(1.0)
        info = m7.object_info_text(session)
        print(f"{LOG} tree retry @(60,572) info={info[:90]!r}")
        ok = "cube" in info.lower() or "立方" in info
    return ok


def click_obj_mm_tab(session):
    from harness import winutil, mix_dialog_util as mdu
    from harness.anchors import capture_bgr
    img = capture_bgr(session)
    crop = img[690:760, 0:430]
    ws = mdu.ocr_words_img(crop, scale=3)
    hit = None
    for w, x, y, ww, hh in ws:
        low = w.lower()
        if low.startswith("multima") or "multim" in low:
            hit = (x, y + 690, ww, hh)
            break
    print(f"{LOG} obj tabs={[q[0] for q in ws]}")
    if not hit:
        return False
    x, y, ww, hh = hit
    cx, cy = x + ww // 2, y + hh // 2
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.25)
    winutil.real_click_screen(cx, cy)
    time.sleep(1.5)
    print(f"{LOG} clicked obj Multimaterial tab @({cx},{cy})")
    return True


def set_obj_flush_checkbox(session, want=True):
    from harness import process_panel as pp, winutil
    # scroll top then find row in visible object options band
    pp.real_wheel(session, 200, 880, 30, delta=120)
    time.sleep(0.8)
    row = None
    for i in range(20):
        rows = ocr_rows_band(session, 735, 1040, scale=3)
        for y, t in rows:
            if "flush" in t.lower() and "this object" in t.lower():
                row = (y, t)
                break
        if row:
            break
        pp.real_wheel(session, 200, 880, 1, delta=-120)
        time.sleep(0.4)
    print(f"{LOG} flush_this_object row={row}")
    if not row:
        return False, None, None, ""
    y, txt = row
    for dy in (0, 10, -10, 16, -16):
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
        print(f"{LOG} flush_this_object {before:.2f}->{after:.2f} "
              f"state={state2}")
        return state2 == want, before, state2, txt
    return False, None, None, txt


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
    cur_obj = "?"
    cur_type = "Unknown"
    cur_z = 0.0
    section = ""
    tool = None
    x = y = None
    first_lc = None
    obj_type_tool = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    obj_tool = defaultdict(lambda: defaultdict(float))
    support = defaultdict(lambda: defaultdict(float))
    tower_vol = defaultdict(float)
    tower_len = 0.0
    purge_vol = defaultdict(float)
    tool_seq = []
    for i, raw in enumerate(txt.splitlines()):
        s = raw.strip()
        if first_lc is None and s == ";LAYER_CHANGE":
            first_lc = i
        if s.startswith(";Z:"):
            try:
                cur_z = round(float(s[3:]), 3)
            except ValueError:
                pass
            section = ""
            continue
        m = re.search(r"EXCLUDE_OBJECT_START NAME=([^\s]+)", s)
        if m:
            cur_obj = m.group(1)
            continue
        if s.startswith("EXCLUDE_OBJECT_END"):
            cur_obj = "?"
            continue
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            if cur_type != "Prime tower":
                section = ""
            continue
        if cur_type == "Prime tower":
            if s.startswith("; CP TOOLCHANGE WIPE"):
                section = "purge"
                continue
            if s.startswith("; CP TOOLCHANGE END"):
                section = "aftertc"
                continue
            if s.startswith("; WIPE_TOWER_START"):
                section = "wall" if section in ("aftertc", "") else "pre"
                continue
            if s.startswith("; WIPE_TOWER_END"):
                section = "done"
                continue
        mt = re.match(r"^T(\d+)\b", s)
        if mt:
            tool = int(mt.group(1))
            tool_seq.append((i, tool))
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
        l = math.hypot(nx - x, ny - y) \
            if x is not None and y is not None else 0
        e = float(me.group(1)) if me else 0
        if e > 0 and l > 1e-6:
            kt = tool if tool is not None else -1
            obj_type_tool[cur_obj][cur_type][kt] += l
            obj_tool[cur_obj][kt] += l
            if cur_type == "Prime tower":
                tower_len += l
                tower_vol[kt] += e * 2.40528
                if section == "purge":
                    purge_vol[cur_z] += e * 2.40528
            if "support" in cur_type.lower():
                support[cur_type][kt] += l
        x, y = nx, ny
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
    pv = [v for _z, v in sorted(purge_vol.items()) if v > 0]
    support_types = sorted(t for t in obj_type_tool["?"]
                           if "support" in t.lower())
    # also collect support types from Benchy object
    for obj in obj_type_tool:
        for t in obj_type_tool[obj]:
            if "support" in t.lower() and t not in support_types:
                support_types.append(t)
    return dict(echo=echo, echo_all=echo_all, used=used,
                used_raw=used_raw,
                obj_type_tool={o: {t: dict(d) for t, d in v.items()}
                               for o, v in obj_type_tool.items()},
                obj_tool={o: dict(v) for o, v in obj_tool.items()},
                support={t: dict(v) for t, v in support.items()},
                support_types=sorted(support_types),
                tower_len=tower_len,
                tower_vol=dict(tower_vol),
                purge_median=(statistics.median(pv) if pv else 0.0),
                post_n=len(post),
                post_tools=dict(Counter(t for _i, t in post)))


def find_obj(g, substr):
    for k in g["obj_type_tool"]:
        if substr.lower() in k.lower():
            return k
    return None


def obj_type_totals(g, obj):
    out = {}
    for t, d in g["obj_type_tool"].get(obj, {}).items():
        out[t] = round(sum(d.values()), 2)
    return out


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
    g0 = work / "m8x_286_g0.gcode"
    g1 = work / "m8x_286_g1.gcode"
    results = {}
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = add_benchy(session)
        time.sleep(1.5)
        info0 = m7.object_info_text(session)
        slots = ensure_two_filaments(session)
        results["添加小船+2耗材"] = (
            f"PASS (info={info0[:55]!r}, slots={slots})"
            if ok_model and ("benchy" in info0.lower())
            and len(slots) == 2
            and all(t and "generic pla" in t.lower() for _n, t in slots)
            else f"FAIL (ok={ok_model}, info={info0[:60]!r}, slots={slots})")
        if not results["添加小船+2耗材"].startswith("PASS"):
            return m7.m7_verdict(results)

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
        ok_cube = add_cube(session)
        info_cube = m7.object_info_text(session)
        results["涂色第二色+添加Cube冲刷对象"] = (
            f"PASS (painted={painted}, cube_info={info_cube[:60]!r})"
            if painted and ok_cube and "cube" in info_cube.lower()
            else f"FAIL (painted={painted}, ok_cube={ok_cube}, "
                 f"info={info_cube[:60]!r})")
        if not results["涂色第二色+添加Cube冲刷对象"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 默认基准切片（add cube 后、改参数前）
        sliced0 = slice_export(session, g0, "baseline")
        ok0 = g0.exists() and g0.stat().st_size > 0
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        a0 = parse_gcode(txt0) if txt0 else None
        ben0 = find_obj(a0, "3DBenchy") if a0 else None
        cube0 = find_obj(a0, "Cube") if a0 else None
        base_ok = (a0 is not None and ben0 and cube0
                   and first_val(a0["echo"].get("enable_support")) == "0"
                   and first_val(a0["echo"].get("flush_into_infill")) == "0"
                   and first_val(a0["echo"].get("flush_into_objects")) == "0"
                   and first_val(a0["echo"].get("flush_into_support")) == "1"
                   and first_val(a0["echo"].get("prime_volume")) == "45"
                   and a0["used"] == [1, 2]
                   and a0["post_n"] >= 100
                   and not a0["support_types"]
                   and set(a0["obj_tool"].get(cube0, {}).keys()) == {0})
        if a0:
            print(f"{LOG} baseline echo="
                  f"{ {k: a0['echo'].get(k) for k in KEYS[:9]} }")
            print(f"{LOG} baseline used={a0['used']} post={a0['post_n']} "
                  f"tools={a0['post_tools']} support={a0['support_types']} "
                  f"tower_len={a0['tower_len']:.1f} "
                  f"tower_vol={a0['tower_vol']} "
                  f"purge_median={a0['purge_median']:.2f}")
            print(f"{LOG} baseline ben_types={obj_type_totals(a0, ben0)}")
            print(f"{LOG} baseline cube_tools={a0['obj_tool'].get(cube0)}")
        results["默认基准切片+导出（两对象/默认冲刷参数）"] = (
            f"PASS (used={a0['used']}, toolchanges={a0['post_n']}, "
            f"no_support=True, Cube_tools={a0['obj_tool'].get(cube0)}, "
            f"tower_len={a0['tower_len']:.1f}, "
            f"purge_median={a0['purge_median']:.2f})"
            if sliced0 and ok0 and base_ok else
            f"FAIL (slice={sliced0}, ok={ok0}, used="
            f"{a0['used'] if a0 else None}, post="
            f"{a0['post_n'] if a0 else 0}, support="
            f"{a0['support_types'] if a0 else None}, "
            f"cube={a0['obj_tool'].get(cube0) if a0 else None})")
        if not results["默认基准切片+导出（两对象/默认冲刷参数）"].startswith("PASS"):
            return m7.m7_verdict(results)

        # 组合设置：Support enable；Global Flush infill + prime volume；
        # Objects scope 选 Cube 勾 Flush into this object
        c238.switch_to_prepare(session)
        time.sleep(1.5)
        pp.ensure_advanced(session, want=True)
        stab = pp.click_tab(session, "Support", "support")
        ok_en, b_en, a_en, etxt = (False, None, None, "")
        if stab:
            time.sleep(0.8)
            ok_en, b_en, a_en, etxt = set_enable_support(session, True)
        print(f"{LOG} enable_support tab={stab} ok={ok_en} "
              f"{b_en}->{a_en} row={etxt!r}")
        time.sleep(1.0)
        mt = pp.click_tab(session, "Multimaterial", "tower")
        if not mt:
            results["Multimaterial参数页"] = "FAIL"
            return m7.m7_verdict(results)
        ok_if, b_if, a_if, iftxt = set_checkbox(
            session, lambda t: "flush" in t and "infill" in t, True,
            "flush_into_infill")
        print(f"{LOG} flush_infill ok={ok_if} {b_if}->{a_if} "
              f"row={iftxt!r}")
        time.sleep(0.8)
        ok_pv, old_pv, new_pv, pvtxt = set_float_row(
            session, lambda t: "prime volume" in t, "40", "prime_volume")
        print(f"{LOG} prime_volume {old_pv!r}->{new_pv!r} ok={ok_pv} "
              f"row={pvtxt!r}")
        time.sleep(0.8)
        sc_ok = click_scope(session, "Objects")
        print(f"{LOG} scope Objects={sc_ok}")
        cube_sel = click_tree_cube(session) if sc_ok else False
        print(f"{LOG} cube_select={cube_sel}")
        tab_obj = click_obj_mm_tab(session) if cube_sel else False
        print(f"{LOG} obj Multimaterial tab={tab_obj}")
        time.sleep(0.8)
        ok_ob, b_ob, a_ob, obtxt = (False, None, None, "")
        if tab_obj:
            ok_ob, b_ob, a_ob, obtxt = set_obj_flush_checkbox(
                session, True)
        print(f"{LOG} flush_into_objects(Cube) ok={ok_ob} "
              f"{b_ob}->{a_ob} row={obtxt!r}")
        ui_ok = bool(ok_en and ok_if and ok_pv and sc_ok and cube_sel
                     and tab_obj and ok_ob)
        results["组合参数写入（support=1/填充冲刷/40/Cube对象冲刷）"] = (
            f"PASS (enable_support={a_en}, flush_infill={a_if}, "
            f"prime_volume={new_pv!r}, Cube flush_into_objects={a_ob})"
            if ui_ok else
            f"FAIL (support={ok_en}:{b_en}->{a_en}, infill={ok_if}, "
            f"pv={ok_pv}:{old_pv!r}->{new_pv!r}, scope={sc_ok}, "
            f"cube_sel={cube_sel}, objtab={tab_obj}, "
            f"obj_flush={ok_ob}:{b_ob}->{a_ob}, row={obtxt!r})")
        if not ui_ok:
            return m7.m7_verdict(results)

        sliced1 = slice_export(session, g1, "combo")
        ok1 = g1.exists() and g1.stat().st_size > 0
        txt1 = g1.read_text(errors="replace") if ok1 else ""
        a1 = parse_gcode(txt1) if txt1 else None
        results["组合后切片+导出G-code"] = (
            f"PASS (size={g1.stat().st_size if g1.exists() else 0}, "
            f"used={a1['used'] if a1 else None})"
            if sliced1 and ok1 and a1 and a1["echo"] else "FAIL")
        if not results["组合后切片+导出G-code"].startswith("PASS"):
            return m7.m7_verdict(results)

        print(f"{LOG} combo echo="
              f"{ {k: a1['echo'].get(k) for k in KEYS} }")
        print(f"{LOG} combo used={a1['used']} post={a1['post_n']} "
              f"tools={a1['post_tools']} support={a1['support_types']} "
              f"tower_len={a1['tower_len']:.1f} "
              f"tower_vol={a1['tower_vol']} "
              f"purge_median={a1['purge_median']:.2f}")
        ben1 = find_obj(a1, "3DBenchy")
        cube1 = find_obj(a1, "Cube")
        print(f"{LOG} combo ben_types={obj_type_totals(a1, ben1)}")
        print(f"{LOG} combo cube_tools={a1['obj_tool'].get(cube1)}")
        print(f"{LOG} combo support_types={a1['support_types']} "
              f"support={a1['support']}")
        want = {"enable_support": "1",
                "flush_into_infill": "1",
                "flush_into_objects": "0",  # global header; object-level on Cube
                "flush_into_support": "1",
                "prime_volume": "40",
                "enable_prime_tower": "1"}
        echo_bad = {k: a1["echo"].get(k)
                    for k, v in want.items()
                    if (a1["echo"].get(k) or "").strip() != v}
        if a1["used"] != [1, 2]:
            echo_bad["used"] = a1["used"]
        if a1["post_n"] != a0["post_n"]:
            echo_bad["toolchanges"] = (a0["post_n"], a1["post_n"])
        results["G-code回读组合参数"] = (
            f"PASS (echo={ {k: a1['echo'].get(k) for k in want} }, "
            f"used={a1['used']}, toolchanges={a1['post_n']}, "
            f"flush_into_objects=对象级Cube) "
            if not echo_bad else f"FAIL (bad={echo_bad})")

        # A) 冲刷到填充 / B) 冲刷到对象 / C) 冲刷到支撑
        bt0 = a0["obj_type_tool"].get(ben0, {})
        bt1 = a1["obj_type_tool"].get(ben1, {})
        sp0 = bt0.get("Sparse infill", {})
        sp1 = bt1.get("Sparse infill", {})
        sp_t0_d = sp1.get(0, 0.0) - sp0.get(0, 0.0)
        sp_t1_d = sp1.get(1, 0.0) - sp0.get(1, 0.0)
        sp_tot_d = (sum(sp1.values()) - sum(sp0.values()))
        infill_ok = (sp_t1_d >= 1000.0 and sp_t0_d <= -1000.0
                     and abs(sp_tot_d) <= 2.0)
        cube_tools0 = a0["obj_tool"].get(cube0, {})
        cube_tools1 = a1["obj_tool"].get(cube1, {})
        cube_tot_d = abs(sum(cube_tools1.values())
                         - sum(cube_tools0.values()))
        cube_ok = (set(cube_tools0.keys()) == {0}
                   and cube_tools1.get(0, 0.0) > 5000
                   and cube_tools1.get(1, 0.0) > 5000
                   and cube_tot_d <= 2.0)
        sup = a1["support"]
        sup_ok = ("Support" in sup and "Support interface" in sup
                  and sup["Support"].get(0, 0.0) > 2000
                  and sup["Support"].get(1, 0.0) > 2000
                  and sup["Support interface"].get(0, 0.0) > 200
                  and sup["Support interface"].get(1, 0.0) > 200
                  and not a0["support_types"])
        results["冲刷废料导入填充+第二个对象+支撑"] = (
            f"PASS (SparseInfill T1 {sp0.get(1,0):.1f}->"
            f"{sp1.get(1,0):.1f}mm (Δ{sp_t1_d:+.1f}), total Δ"
            f"{sp_tot_d:+.2f}mm; Cube {cube_tools0}->{cube_tools1}; "
            f"Support={ {k: {str(t): round(v,1) for t,v in sorted(d.items())} for k,d in sup.items()} })"
            if infill_ok and cube_ok and sup_ok else
            f"FAIL (infill={infill_ok}: T0Δ{sp_t0_d:.1f}/T1Δ{sp_t1_d:.1f}"
            f"/totΔ{sp_tot_d:.2f}; cube={cube_ok}:{cube_tools0}->"
            f"{cube_tools1} totΔ{cube_tot_d:.2f}; sup={sup_ok}:{sup})")

        # 擦料塔废料减少 + 冲刷体积≈40 + 模型外形不变
        base_tower_vol = sum(a0["tower_vol"].values())
        combo_tower_vol = sum(a1["tower_vol"].values())
        tower_ok = (a1["tower_len"] < a0["tower_len"] - 5000.0
                    and combo_tower_vol < base_tower_vol - 500.0
                    and 35.0 <= a1["purge_median"] <= 48.0
                    and first_val(a1["echo"].get("prime_volume")) == "40")
        # 模型外形不变：各对象去掉新增 Support/Interface 后逐类型总长一致
        geom_bad = []
        for obj0, obj1, g0map, g1map in (
                (ben0, ben1, bt0, bt1),
                (cube0, cube1, a0["obj_type_tool"].get(cube0, {}),
                 a1["obj_type_tool"].get(cube1, {}))):
            types = (set(g0map) | set(g1map)) - \
                {"Support", "Support interface", "Support transition"}
            for t in sorted(types):
                v0 = sum(g0map.get(t, {}).values())
                v1 = sum(g1map.get(t, {}).values())
                if abs(v1 - v0) > 1.0:
                    geom_bad.append((obj1, t, round(v0, 2), round(v1, 2)))
        geom_ok = not geom_bad
        results["擦料塔废料减少+冲刷体积≈40mm³+模型外形不变"] = (
            f"PASS (tower_len {a0['tower_len']:.1f}->"
            f"{a1['tower_len']:.1f}mm (Δ"
            f"{a1['tower_len'] - a0['tower_len']:+.1f}), "
            f"tower_vol {base_tower_vol:.2f}->{combo_tower_vol:.2f}mm³, "
            f"purge_median={a1['purge_median']:.2f}mm³ (≈40), "
            f"geometry_types_unchanged={len(types) if False else 'all'})"
            if tower_ok and geom_ok else
            f"FAIL (tower_ok={tower_ok}: len {a0['tower_len']:.1f}->"
            f"{a1['tower_len']:.1f}, vol {base_tower_vol:.2f}->"
            f"{combo_tower_vol:.2f}, purge={a1['purge_median']:.2f}, "
            f"pv={a1['echo'].get('prime_volume')}; geom_bad={geom_bad[:8]})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
