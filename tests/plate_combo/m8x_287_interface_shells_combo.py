#!/usr/bin/env python3
# m8x_287_interface_shells_combo.py — 飞书基线 #287（工艺参数组合, P1）
# feishu: baseline#287
# 行文: U1 0.4 + PLA + 0.20 标准预设；添加实用模型 > 欧特克FDM测试；
#       设置2种耗材（槽1/槽2 Generic PLA）；默认基准切片；
#       设 interface_shells=1（Multimaterial > Advanced 接触面外壳）、
#       enable_support=1 / support_filament=2 /
#       support_interface_filament=1 后重新切片。
# 预期（2.4.2 参照 287.gcode 已核对：interface_shells=1；
#       support_filament=2；support_interface_filament=1）:
#       1、组合参数写入正确，切片成功并产出G-code。
#       2、支撑接触面生成2层界面外壳。
#       3、主体工具1和界面工具0映射正确，模型外壳不变。
#
# 实测口径（12-18，最新包 orca250_1215_adb6e40，与用户 2.4.2 参考
#           287.gcode 的工具号/换料/擦料塔结构一致）：
#   - Multimaterial > Advanced 中 Interface shells 是复选框（开启→
#     G-code echo interface_shells=1）；需先点 Process 行 Advanced 开关；
#   - Support 页 Enable support=1，base 选 2 PLA（support_filament=2→T1），
#     interface 选 1 PLA（support_interface_filament=1→T0）；
#   - 组合 echo：interface_shells=1 / enable_support=1 /
#     support_filament=2 / support_interface_filament=1 /
#     support_interface_top_layers=2 / support_type=tree(auto) /
#     enable_prime_tower=1；filament_type=PLA;PLA；used=[1,2]；
#   - 支撑映射：Support T1、Support interface T0、Support transition T1；
#     模型本体全部 T0，外壳类类型（Outer/Inner wall、Top/Bottom surface、
#     Overhang wall、Gap infill、Bridge 等）用量不变；
#   - 换刀：打印段 248 次 T0/T1 交替，Prime tower T0/T1 双侧，
#     WIPE_TOWER_START/END、CP TOOLCHANGE WIPE、换刀前回抽/后回填完整。
#
# 录像: artifacts/shots/m8x_287_interface_shells_combo/m8x_287_interface_shells_combo_run.mp4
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

LOG = "[m8x287]"
KEYS = ("enable_support", "support_filament", "support_interface_filament",
        "interface_shells", "support_interface_top_layers",
        "support_type", "support_style", "support_threshold_angle",
        "support_interface_pattern", "support_top_z_distance",
        "support_bottom_z_distance", "support_object_xy_distance",
        "support_base_pattern", "layer_height", "enable_prime_tower",
        "prime_tower_width", "prime_volume", "filament_settings_id",
        "filament_colour", "filament_type", "print_settings_id")
ECHO_RE = re.compile(r"^;\s*([A-Za-z0-9_]+)\s*=\s*(.*)$")


def first_val(v):
    return str(v or "").split(",")[0].strip()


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
    for _ in range(14):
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
        if len(slots) <= 2:
            break
        slots = remove_last_filament(session)
    return slots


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


def click_advanced(session):
    from harness import process_panel as pp, winutil
    sw = pp.advanced_switch(session)
    print(f"{LOG} advanced switch={sw} on={pp.advanced_on(session)}")
    if not sw:
        return False
    r = sw[0]
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    winutil.user32.SetCursorPos(cx, cy)
    time.sleep(0.2)
    winutil.real_click_screen(cx, cy)
    time.sleep(1.5)
    print(f"{LOG} advanced clicked @({cx},{cy}) on={pp.advanced_on(session)}")
    return True


def set_interface_shells(session, want=True):
    from harness import process_panel as pp
    m = lambda t: "interface shell" in t.lower()
    y, txt = find_row(session, m, max_down=35)
    print(f"{LOG} interface_shells row y={y} txt={txt!r}")
    if y is None:
        return False, None, None, txt
    y2, txt2 = find_row_mid(session, m, target_y=850)
    print(f"{LOG} interface_shells mid y={y2} txt={txt2!r}")
    if y2 is None:
        return False, None, None, txt
    for dy in (0, 10, -10):
        cbs = pp.row_checkboxes(session, y2 + dy)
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
        print(f"{LOG} interface_shells {before:.2f}->{after:.2f} "
              f"state={state2}")
        return state2 == want, before, state2, txt2
    return False, None, None, txt2


def select_support_filament_row(session, matcher, row_index, tag):
    """Open the row's self-drawn value popup and pick row `row_index`
    (0=Default, 1=1 PLA, 2=2 PLA) by clicking the popup HWND."""
    from harness import process_panel as pp, winutil, export_util
    from harness import mix_dialog_util as mdu
    y, txt = find_row_mid(session, matcher)
    print(f"{LOG} [{tag}] row y={y} txt={txt!r}")
    if y is None:
        return {"ok": False, "reason": "row not found"}
    rc = row_controls(session, y)
    for c in rc:
        print(f"{LOG} [{tag}] ctl text={c['text']!r} cls={c['cls']!r} "
              f"lx={c['lx']} ly={c['ly']} w={c['w']} h={c['h']} "
              f"hwnd=0x{c['hwnd']:x}")
    cands = [c for c in rc if c["cls"] == "wxWindowNR" and c["lx"] > 200
             and c["w"] <= 200 and c["h"] >= 16]
    if not cands:
        return {"ok": False, "reason": "no value control", "row": txt}
    ctl = min(cands, key=lambda z: z["w"] * z["h"])
    before_title = winutil.window_title(ctl["hwnd"])
    r = ctl["rect"]
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    popup = None
    for attempt in range(2):
        winutil.user32.SetCursorPos(cx, cy)
        time.sleep(0.25)
        winutil.real_click_screen(cx, cy, hold_ms=120)
        time.sleep(1.0)
        for _ in range(8):
            popup = export_util.wait_popup(session.pid, timeout_s=0.5)
            if popup:
                break
        if popup:
            break
        rc2 = row_controls(session, y)
        c2 = next((c for c in rc2 if c["cls"] == "wxWindowNR"
                   and c["lx"] > 200 and c["w"] <= 200), None)
        if c2:
            r = c2["rect"]
            cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    if not popup:
        return {"ok": False, "reason": "popup not open",
                "before": txt, "before_title": before_title}
    pr, ph = popup[2], popup[3]
    time.sleep(0.8)
    pw, phh = pr[2] - pr[0], pr[3] - pr[1]
    nrows = max(1, round(phh / 30))
    print(f"{LOG} [{tag}] popup={popup[:3]} size={pw}x{phh} "
          f"nrows~{nrows} choose={row_index}")
    if row_index >= nrows:
        mdu._send_keys([(0x1B, False), (0x1B, True)])
        time.sleep(0.5)
        return {"ok": False, "reason": "row_index out of range"}
    hx = pw // 2
    hy = 15 + 30 * row_index
    lp = ((hy & 0xFFFF) << 16) | (hx & 0xFFFF)
    winutil._send_msg(ph, 0x0201, 0x0001, lp)
    winutil._send_msg(ph, 0x0202, 0, lp)
    time.sleep(1.4)
    left = export_util.wait_popup(session.pid, timeout_s=0.2)
    if left:
        mdu._send_keys([(0x1B, False), (0x1B, True)])
        time.sleep(0.5)
    y2, txt2 = find_row(session, matcher, reset=False)
    title2 = None
    if y2 is not None:
        rc3 = row_controls(session, y2)
        c3 = next((c for c in rc3 if c["cls"] == "wxWindowNR"
                   and c["lx"] > 200 and c["w"] <= 200), None)
        if c3:
            title2 = winutil.window_title(c3["hwnd"])
    ok = bool(title2 and "default" not in title2.lower()
              and "default" not in (txt2 or "").lower())
    print(f"{LOG} [{tag}] after y={y2} txt={txt2!r} "
          f"ctl_title={title2!r} ok={ok}")
    return {"ok": ok, "before": txt, "before_title": before_title,
            "after": txt2, "after_title": title2}


def parse_gcode(txt):
    echo_all = {}
    for raw in txt.splitlines():
        s = raw.strip()
        m = ECHO_RE.match(s)
        if m and m.group(1) not in echo_all:
            echo_all[m.group(1)] = m.group(2).strip()
    echo = {k: echo_all.get(k) for k in KEYS}
    lines = txt.splitlines()
    cur_type = "Unknown"
    cur_tool = None
    first_lc = None
    tool_seq = []
    type_tool = defaultdict(lambda: defaultdict(float))
    type_len = defaultdict(float)
    wipe_start = wipe_end = cp_tc = 0
    x = y = None
    for i, raw in enumerate(lines):
        s = raw.strip()
        if first_lc is None and s == ";LAYER_CHANGE":
            first_lc = i
        if s.startswith(";TYPE:"):
            cur_type = s[6:].strip()
            continue
        if s == "; WIPE_TOWER_START":
            wipe_start += 1
            continue
        if s == "; WIPE_TOWER_END":
            wipe_end += 1
            continue
        if s == "; CP TOOLCHANGE WIPE":
            cp_tc += 1
            continue
        mt = re.match(r"^T(\d+)\b", s)
        if mt:
            cur_tool = int(mt.group(1))
            tool_seq.append((i, cur_tool))
            continue
        mg = re.match(r"^(G0|G1|G2|G3)\b(.*)$", s)
        if not mg:
            continue
        rest = mg.group(2)
        mx = re.search(r"\bX(-?[0-9.]+)", rest)
        my = re.search(r"\bY(-?[0-9.]+)", rest)
        me = re.search(r"\bE(-?[0-9.]+)", rest)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        if nx is None or ny is None:
            x, y = nx, ny
            continue
        l = math.hypot(nx - x, ny - y) \
            if x is not None and y is not None else 0.0
        if me and float(me.group(1)) > 0 and l > 1e-6:
            kt = cur_tool if cur_tool is not None else -1
            type_len[cur_type] += l
            type_tool[cur_type][kt] += l
        x, y = nx, ny
    if first_lc is None:
        first_lc = -1
    post_tc = [(idx, t) for idx, t in tool_seq if idx > first_lc]
    retract_ok = 0
    unretract_ok = 0
    for idx, _t in post_tc:
        pre = lines[max(0, idx - 25):idx]
        neg = [ln for ln in pre
               if re.match(r"^G1\b", ln.strip())
               and re.search(r"\bE-[0-9.]", ln)]
        aft = lines[idx + 1:idx + 35]
        pos = [ln for ln in aft
               if re.match(r"^G1\b", ln.strip())
               and re.search(r"\bE[0-9.]", ln)]
        if neg:
            retract_ok += 1
        if pos:
            unretract_ok += 1
    used = None
    m = re.search(r"^;\s*filament used \[g\]\s*=\s*(.*)$", txt, re.M)
    used_raw = m.group(1).strip() if m else None
    if used_raw:
        vals = [float(v) for v in re.split(r"[, ]+", used_raw) if v]
        used = [i + 1 for i, v in enumerate(vals) if v > 0]
    return dict(echo=echo, type_tool={t: dict(v) for t, v in type_tool.items()},
                type_len={t: round(v, 1) for t, v in type_len.items()},
                type_set=sorted(type_tool), tool_seq=tool_seq,
                first_lc=first_lc, post_tc=post_tc,
                retract_ok=retract_ok, unretract_ok=unretract_ok,
                wipe_start=wipe_start, wipe_end=wipe_end, cp_tc=cp_tc,
                used=used, used_raw=used_raw)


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


def main() -> int:
    import argparse
    import m7_common as m7
    import m8x_238_export_gcode_gate as c238
    from harness import process_panel as pp
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    g0 = Path(args.datadir).parent / "m8x_287_g0.gcode"
    g1 = Path(args.datadir).parent / "m8x_287_g1.gcode"
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        ok_model = add_autodesk(session)
        info0 = m7.object_info_text(session)
        results["添加实用模型 欧特克FDM测试"] = (
            f"PASS (info={info0[:50]!r})"
            if ok_model and ("autodesk" in info0.lower()
                             or "fdm" in info0.lower())
            else f"FAIL (ok={ok_model}, info={info0[:60]!r})")
        if not results["添加实用模型 欧特克FDM测试"].startswith("PASS"):
            return m7.m7_verdict(results)

        slots = ensure_two_filaments(session)
        slang = [(n, t) for n, t in slots]
        results["设置2种耗材（槽1/槽2 Generic PLA）"] = (
            f"PASS (slots={slang})"
            if len(slots) == 2
            and all(t and "generic pla" in t.lower() for _n, t in slang)
            else f"FAIL (slots={slang})")
        if not results["设置2种耗材（槽1/槽2 Generic PLA）"].startswith("PASS"):
            return m7.m7_verdict(results)

        sliced0 = slice_export(session, g0, "baseline")
        ok0 = g0.exists() and g0.stat().st_size > 0
        txt0 = g0.read_text(errors="replace") if ok0 else ""
        a0 = parse_gcode(txt0) if txt0 else None
        if a0:
            print(f"{LOG} baseline echo={ {k: a0['echo'].get(k) for k in KEYS} }")
            print(f"{LOG} baseline type_tools={a0['type_tool']} "
                  f"used={a0['used']} tool_seq={len(a0['tool_seq'])}")
        base_sup = [t for t in (a0["type_tool"] if a0 else {})
                    if "support" in t.lower()]
        base_ok = (a0 is not None and first_val(
            a0["echo"].get("enable_support")) == "0"
            and first_val(a0["echo"].get("support_filament")) == "0"
            and first_val(a0["echo"].get(
                "support_interface_filament")) == "0"
            and first_val(a0["echo"].get("interface_shells")) == "0"
            and first_val(a0["echo"].get(
                "support_interface_top_layers")) == "2"
            and first_val(a0["echo"].get("enable_prime_tower")) == "0"
            and not base_sup and a0["used"] == [1])
        results["基准切片+导出"] = (
            f"PASS (echo enable_support=0/support_filament=0/"
            f"support_interface_filament=0/interface_shells=0/"
            f"top_interface_layers=2/prime_tower=0, used={a0['used']}, "
            f"types={len(a0['type_tool'])})"
            if sliced0 and base_ok else
            f"FAIL (slice={sliced0}, echo="
            f"{ {k: a0['echo'].get(k) for k in KEYS[:5]} if a0 else None}, "
            f"used={a0['used'] if a0 else None}, sup={base_sup})")
        if not results["基准切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        print(f"{LOG} switch prepare={c238.switch_to_prepare(session)}")
        time.sleep(2.0)
        adv_ok = click_advanced(session)
        tabmm = pp.click_tab(session, "Multimaterial", "tower")
        time.sleep(1.0)
        ok_sh, sh_b, sh_a, sh_txt = False, None, None, ""
        if tabmm:
            ok_sh, sh_b, sh_a, sh_txt = set_interface_shells(session, True)
        results["接触面外壳参数写入（interface_shells=1）"] = (
            f"PASS (adv={adv_ok}, row={sh_txt!r}, {sh_b:.2f}->{sh_a:.2f})"
            if adv_ok and tabmm and ok_sh and sh_b is not None else
            f"FAIL (adv={adv_ok}, tab={tabmm}, ok={ok_sh}, "
            f"before={sh_b}, after={sh_a}, row={sh_txt!r})")
        if not results["接触面外壳参数写入（interface_shells=1）"].startswith(
                "PASS"):
            return m7.m7_verdict(results)
        stab = pp.click_tab(session, "Support", "support")
        results["Support 参数页"] = "PASS" if stab else "FAIL"
        if not stab:
            return m7.m7_verdict(results)

        ok_en, b_en, a_en, _txt = set_enable_support(session, True)
        time.sleep(2.0)
        base_matcher = lambda t: ("raft base" in t) or \
            ("support/raft" in t and "base" in t)
        iface_matcher = lambda t: ("raft interface" in t) or \
            ("support/raft" in t and "interface" in t)
        r_base = select_support_filament_row(
            session, base_matcher, 2, "base")
        print(f"{LOG} base result={r_base}")
        time.sleep(1.2)
        r_iface = select_support_filament_row(
            session, iface_matcher, 1, "iface")
        print(f"{LOG} iface result={r_iface}")
        time.sleep(1.2)
        ui_ok = bool(ok_en and r_base.get("ok") and r_iface.get("ok"))
        results["组合参数写入（enable_support=1/base=2/interface=1）"] = (
            f"PASS (enable={a_en}, base={r_base.get('after_title')!r}, "
            f"iface={r_iface.get('after_title')!r})"
            if ui_ok else
            f"FAIL (enable={ok_en}/{a_en}, base={r_base}, iface={r_iface})")
        if not ui_ok:
            return m7.m7_verdict(results)

        sliced1 = slice_export(session, g1, "combo")
        ok1 = g1.exists() and g1.stat().st_size > 0
        txt1 = g1.read_text(errors="replace") if ok1 else ""
        a1 = parse_gcode(txt1) if txt1 else None
        if a1:
            print(f"{LOG} combo echo="
                  f"{ {k: a1['echo'].get(k) for k in KEYS} }")
            print(f"{LOG} combo type_tools={a1['type_tool']}")
            print(f"{LOG} combo tool_seq n={len(a1['tool_seq'])} "
                  f"post={len(a1['post_tc'])} used={a1['used']} "
                  f"wipe={a1['wipe_start']}/{a1['wipe_end']} "
                  f"cp_tc={a1['cp_tc']} "
                  f"retract={a1['retract_ok']} unretract={a1['unretract_ok']}")
        results["组合后切片+导出"] = (
            f"PASS (echo={len(a1['echo']) if a1 else 0} keys, "
            f"size={g1.stat().st_size if g1.exists() else 0})"
            if sliced1 and ok1 and a1 and a1["echo"]
            else "FAIL")
        if not results["组合后切片+导出"].startswith("PASS"):
            return m7.m7_verdict(results)

        want = {"enable_support": "1",
                "support_filament": "2",
                "support_interface_filament": "1",
                "interface_shells": "1",
                "support_interface_top_layers": "2",
                "support_type": "tree(auto)",
                "enable_prime_tower": "1",
                "filament_type": "PLA;PLA"}
        echo_bad = {k: first_val(a1["echo"].get(k))
                    for k, v in want.items()
                    if first_val(a1["echo"].get(k)) != v}
        fset = a1["echo"].get("filament_settings_id") or ""
        fset_ok = (fset.count("Generic PLA") == 2
                   and "PETG" not in fset.upper())
        used_ok = a1["used"] == [1, 2]
        results["G-code 回读组合参数"] = (
            f"PASS (echo={ {k: first_val(a1['echo'].get(k)) for k in want} }, "
            f"used={a1['used']})"
            if not echo_bad and fset_ok and used_ok else
            f"FAIL (bad={echo_bad}, filament_settings_id={fset!r}, "
            f"used={a1['used']})")

        tt = a1["type_tool"]
        sup = tt.get("Support")
        itf = tt.get("Support interface")
        trn = tt.get("Support transition")
        sup_tools = sorted(sup.keys()) if sup else []
        itf_tools = sorted(itf.keys()) if itf else []
        trn_tools = sorted(trn.keys()) if trn else []
        sup_len = sum(sup.values()) if sup else 0.0
        itf_len = sum(itf.values()) if itf else 0.0
        support_ok = (bool(sup and sup_tools == [1] and sup_len > 10000)
                      and bool(itf and itf_tools == [0] and itf_len > 1000)
                      and (not trn or trn_tools == [1]))
        results["支撑主体工具1/接触面工具0"] = (
            f"PASS (Support=T{sup_tools} {sup_len:.1f}mm, "
            f"Support interface=T{itf_tools} {itf_len:.1f}mm, "
            f"Support transition=T{trn_tools} "
            f"{sum(trn.values()) if trn else 0:.1f}mm)"
            if support_ok else
            f"FAIL (Support={sup}, Support interface={itf}, "
            f"Support transition={trn})")

        itf_shell = first_val(a1["echo"].get("interface_shells"))
        top_layers = first_val(
            a1["echo"].get("support_interface_top_layers"))
        shell_layers_ok = (itf_shell == "1" and top_layers == "2"
                           and bool(itf and itf_tools == [0]
                                    and itf_len > 1000))
        results["支撑接触面生成2层界面外壳"] = (
            f"PASS (interface_shells={itf_shell}, "
            f"top_interface_layers={top_layers}, "
            f"Support interface=T{itf_tools} {itf_len:.1f}mm)"
            if shell_layers_ok else
            f"FAIL (interface_shells={itf_shell}, "
            f"top_interface_layers={top_layers}, itf={itf})")

        def model_tools(g):
            return {t: sorted(d.keys()) for t, d in g["type_tool"].items()
                    if "support" not in t.lower() and t != "Prime tower"}

        def type_sums(g):
            return {t: sum(d.values()) for t, d in g["type_tool"].items()}

        shell_types = ("Outer wall", "Inner wall", "Gap infill", "Top surface",
                       "Bottom surface", "Overhang wall", "Bridge",
                       "Internal Bridge")
        ts0 = type_sums(a0)
        ts1 = type_sums(a1)
        shell_bad = {}
        for t in shell_types:
            v0 = ts0.get(t, 0.0)
            v1 = ts1.get(t, 0.0)
            if abs(v0 - v1) > 1.0:
                shell_bad[t] = (round(v0, 1), round(v1, 1))
        mt0 = model_tools(a0)
        mt1 = model_tools(a1)
        model_len0 = sum(v for t, d in a0["type_tool"].items()
                         for k, v in d.items()
                         if "support" not in t.lower() and t != "Prime tower")
        model_len1 = sum(v for t, d in a1["type_tool"].items()
                         for k, v in d.items()
                         if "support" not in t.lower() and t != "Prime tower")
        ratio = (model_len1 / model_len0) if model_len0 else 0.0
        model_ok = (mt0 and mt1
                    and all(v == [0] for v in mt0.values())
                    and all(v == [0] for v in mt1.values())
                    and abs(ratio - 1.0) <= 0.02
                    and not shell_bad)
        results["模型外壳不变（模型本体工具0）"] = (
            f"PASS (types={len(mt1)}, all_tools=[0], "
            f"len_ratio={ratio:.4f}, shell_types={len(shell_types)} unchanged)"
            if model_ok else
            f"FAIL (base={mt0}, combo={mt1}, ratio={ratio:.4f}, "
            f"shell_bad={shell_bad})")

        post_n = len(a1["post_tc"])
        tools_used = sorted(set(t for _i, t in a1["post_tc"]))
        tower = a1["type_tool"].get("Prime tower") or {}
        tower_len = {str(k): round(v, 1) for k, v in sorted(tower.items())}
        tower_ok = (sorted(tower.keys()) == [0, 1]
                    and all(v > 1000 for v in tower.values()))
        wipe_ok = (a1["wipe_start"] == a1["wipe_end"]
                   and a1["wipe_start"] >= post_n
                   and a1["cp_tc"] >= post_n)
        retract_all = (post_n > 0 and a1["retract_ok"] == post_n
                       and a1["unretract_ok"] == post_n)
        switch_ok = (post_n >= 100 and tools_used == [0, 1]
                     and tower_ok and wipe_ok and retract_all)
        results["切换工具时擦料塔和回抽完整"] = (
            f"PASS (post_toolchanges={post_n} T{tools_used}, "
            f"prime_tower={tower_len}, "
            f"wipe_tower_start/end={a1['wipe_start']}/{a1['wipe_end']}, "
            f"cp_toolchange_wipe={a1['cp_tc']}, "
            f"retract_before={a1['retract_ok']}/{post_n}, "
            f"unretract_after={a1['unretract_ok']}/{post_n})"
            if switch_ok else
            f"FAIL (post={post_n}, tools={tools_used}, tower={tower}, "
            f"wipe={a1['wipe_start']}/{a1['wipe_end']}, "
            f"cp_tc={a1['cp_tc']}, "
            f"retract={a1['retract_ok']}, unretract={a1['unretract_ok']})")

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
