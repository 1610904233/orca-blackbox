#!/usr/bin/env python3
# m8x_301_subdivide_boolean_smoke.py — 飞书基线 #301（冒烟, P0）
# feishu: baseline#301
# 行文: 软件已启动，场景中有两个可拼接模型；对其中一个模型执行细分；对细分
#       后的模型和另一个模型进行合并/布尔运算；观察运算结果。
# 预期:
#       1、细分后的模型可正常参与布尔运算。
#       2、运算结果正确，无网格异常。
#
# 实测口径（12-22，最新包 orca250_1220_94d7c44）：
#   - 模型 = Add Primitive > Cube + Clone（默认自动排列，中心 150/121,136）；
#     选中左侧 Cube 用 Move Position X 121→135（Move 面板回车后取整 135），
#     两 Cube 中心 150/135、尺寸 27³、部分重叠 12mm，Assembly 前整体
#     bbox 42×27×27；
#   - 右键左侧 Cube > Subdivision mesh(Lost color) 子菜单 [Global
#     Subdivision, Local Subdivision]，点击 Global Subdivision 直接细分：
#     该 Cube Triangles 12→48、Volume 19683→9854.31、Size 27×27×27；
#   - Objects 树 Shift 多选两 Cube → 右键重叠处 > Assemble → 组合体
#     Assembly：Size 42×27×27 / Volume 29537.3 / Triangles 60；
#   - 顶部工具栏 Mesh Boolean（slot x~1240）面板（英文）：页签
#     Union / Difference / Intersection；Part 1 / Part 2 的 Select 按钮
#     (1381,166)/(1381,197)，选择左 Cube(1170,527) / 右 Cube(1198,527)；
#     面板按钮为画布内 gizmo，需按住 150ms 真实点击；Union 结果按钮在
#     (1270,228)，Difference/Intersection 因多出 Delete input 复选框，结果
#     按钮下移至 y≈259（按 OCR 找到底部操作名按钮点击）；
#   - 三种运算（含已细分的模型，Delete input 默认不勾，父 Assembly
#     信息面板含结果/残留输入合计）：
#       Union（原重叠 12mm，中心 135/150）：Size 42×27×27
#         Volume 25411.9 Triangles 80；
#     随后 Ctrl+Z 撤销结果与 Assemble 回到独立 Cube，将普通 Cube X 150→155
#     （两 Cube 中心 135/155、重叠 7mm），重新 Assemble 得 Size 47×27×27：
#       Difference（移动后）：Size 47×27×27 Volume 27830 Triangles 78；
#       Intersection（移动后）：Size 27×27×27 Volume 21390.3 Triangles 62；
#     交集后 Objects 树出现子项 `Cube - intersection`；
#   - 结果后点击 Objects 树子部件高亮校验（Delete input 不勾）：
#       Difference 树显示 `Cube` + `Cube - difference`；点击原 Cube
#       = 27×27×27 / 19683 / Tri12，点击结果 = 13.51×25.95×25.83 /
#       3103.89 / Tri78；Intersection 树显示 `Cube` + `Cube - intersection`；
#       点击结果 = 17.0×27.0×27.0 / 6750.42 / Tri94；两者几何明显不同，
#       证明差集/交集确实作用到网格；
#   - Union/Difference 后先 Esc 关闭残留布尔面板再 Ctrl+Z 撤销，组合体恢复
#     Triangles 60（Union 后 42×27×27，Difference 后 37×27×27）；三次运算
#     均无报错/异常；移动部件（显示 Move 面板 X=145 并停顿）后结果体积/
#     三角形/外包尺寸均随重叠量变化，证明差集与交集真实生效。
#
# 录像: artifacts/shots/m8x_301_subdivide_boolean_smoke/m8x_301_subdivide_boolean_smoke_run.mp4
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tests"))
for _g in sorted((HERE / "tests").iterdir()):
    if _g.is_dir() and not _g.name.startswith("__"):
        sys.path.insert(0, str(_g))

LOG = "[m8x301]"
INFO_RE = {
    "size": re.compile(r"Size:\s*([\d.]+)\s*x\s*([\d.]+)\s*x\s*([\d.]+)"),
    "vol": re.compile(r"Volume:\s*([\d.]+)"),
    "tri": re.compile(r"Triangles:\s*(\d+)"),
}
# screen geometry after maximize (1920x1080, en_US)
TAB_X = {"union": 1287, "difference": 1363, "intersection": 1438}
CUBE_L = (1170, 527)   # subdivided cube (world X=135)
CUBE_R = (1198, 527)   # plain cube (world X=150)
PART1_SEL = (1381, 166)
PART2_SEL = (1381, 197)


def hold_click(x, y, tag="", hold=150, pre=0.2, post=0.9):
    from harness import winutil
    winutil.user32.SetCursorPos(x, y)
    time.sleep(pre)
    winutil.real_click_screen(x, y, hold_ms=hold)
    time.sleep(post)
    print(f"{LOG} click {tag} @({x},{y})")


def info_fields(session):
    import m7_common as m7
    txt = m7.object_info_text(session)
    out = {"text": txt, "tri": None, "vol": None, "size": None}
    m = INFO_RE["tri"].search(txt or "")
    if m:
        out["tri"] = int(m.group(1))
    m = INFO_RE["vol"].search(txt or "")
    if m:
        out["vol"] = float(m.group(1))
    m = INFO_RE["size"].search(txt or "")
    if m:
        out["size"] = tuple(float(m.group(i)) for i in (1, 2, 3))
    return out


def press_key(vk):
    from harness import winutil
    winutil.user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.1)
    winutil.user32.keybd_event(vk, 0, 2, 0)
    time.sleep(0.3)


def undo(session):
    from harness import winutil
    winutil.user32.keybd_event(0x11, 0, 0, 0)
    time.sleep(0.1)
    winutil.user32.keybd_event(0x5A, 0, 0, 0)
    time.sleep(0.12)
    winutil.user32.keybd_event(0x5A, 0, 2, 0)
    time.sleep(0.1)
    winutil.user32.keybd_event(0x11, 0, 2, 0)
    time.sleep(2.0)


def panel_words(session):
    """OCR the floating Mesh Boolean panel (top-right region)."""
    from harness import winutil, mix_dialog_util as mdu
    import cv2
    import numpy as np
    sw, sh, buf = winutil.screen_grab()
    img = cv2.cvtColor(np.frombuffer(buf, np.uint8).reshape(sh, sw, 4),
                       cv2.COLOR_BGRA2BGR)
    crop = img[100:320, 1210:1540]
    ws = mdu.ocr_words_img(crop, scale=2, psm=6)
    return [(w[0], w[1] + 1210, w[2] + 100, w[3], w[4]) for w in ws]


def panel_visible(session):
    words = [w[0].lower() for w in panel_words(session)]
    return any(("union" in w or "difference" in w or "intersection" in w
                or w.startswith("part")) for w in words)


def setup_two_cubes(session):
    import m7_common as m7
    import m8x_152 as c152
    import m8x_273_travel_speed_combo as c273
    import m8x_283_wipe_tower_combo as c283
    import m8x_286_flush_destination_combo as c286
    from harness import winutil
    out = {}
    out["add_cube"] = c273.add_cube(session)
    time.sleep(1.5)
    out["clone"], out["n_obj"] = c273.clone_once(session)
    cur, _boxes = c283.read_position(session)
    out["orig_x"] = cur
    out["move_ok"], out["moved_x"] = c283.move_x(session, 135.5)
    time.sleep(1.0)
    print(f"{LOG} setup add={out['add_cube']} clone={out['clone']} "
          f"n={out['n_obj']} orig_x={cur} move={out['move_ok']}/"
          f"{out['moved_x']}")
    return out


def subdivide_left_cube(session):
    import m7_common as m7
    import m8x_152 as c152
    from harness import winutil
    before = info_fields(session)
    winutil.force_set_foreground(session.hwnd)
    time.sleep(0.3)
    winutil.user32.SetCursorPos(*CUBE_L)
    time.sleep(0.25)
    winutil.real_right_click_screen(*CUBE_L)
    got = c152._poll_menu_at(session, CUBE_L[0], CUBE_L[1], timeout_s=3.0)
    labels = [(i, l) for i, l in m7.list_menu(got[1])] if got else []
    print(f"{LOG} subdiv menu labels={labels[:8]}")
    if not got or not any("subdiv" in l.lower() for _i, l in labels):
        m7.dismiss_menus(session)
        return {"ok": False, "before": before, "labels": labels}
    nested = m7.click_menu_row(session, got[0], got[1], "Subdivision",
                               nested=True)
    subs = []
    if nested:
        _i, (shwnd, shmenu) = nested
        subs = [(i, l) for i, l in m7.list_menu(shmenu)]
        print(f"{LOG} subdiv submenu={subs}")
        pick = next((p for p in subs
                     if "global subdivision" in p[1].lower()), None)
        if pick:
            from m7_common import _menu_item_rect
            mr = _menu_item_rect(shwnd, shmenu, pick[0])
            if mr:
                cx, cy = (mr[0] + mr[2]) // 2, (mr[1] + mr[3]) // 2
                winutil.user32.SetCursorPos(cx, cy)
                time.sleep(0.3)
                winutil.real_click_screen(cx, cy)
                time.sleep(2.0)
    # wait for Subdivision finished / triangles change
    after = before
    deadline = time.monotonic() + 12.0
    while time.monotonic() < deadline:
        after = info_fields(session)
        if before["tri"] and after["tri"] and \
                after["tri"] >= before["tri"] * 2:
            break
        time.sleep(0.6)
    print(f"{LOG} subdiv before={before} after={after}")
    return {"ok": bool(before["tri"] and after["tri"]
                       and after["tri"] >= before["tri"] * 2
                       and subs), "before": before, "after": after,
            "labels": labels, "subs": subs}


def assemble(session):
    import m7_common as m7
    import m8x_152 as c152
    import m8x_286_flush_destination_combo as c286
    from harness import winutil
    rows = c286.ocr_rows_band(session, 550, 720, x0=0, x1x=430, scale=3)
    cubes = [y for y, t in rows if "cube" in t.lower()]
    print(f"{LOG} tree rows={rows} cubes={cubes}")
    if len(cubes) < 2:
        return False, "", rows
    winutil.user32.SetCursorPos(60, cubes[0])
    time.sleep(0.25)
    winutil.real_click_screen(60, cubes[0])
    time.sleep(0.4)
    winutil.user32.keybd_event(0x10, 0, 0, 0)
    time.sleep(0.1)
    winutil.user32.SetCursorPos(60, cubes[1])
    time.sleep(0.25)
    winutil.real_click_screen(60, cubes[1])
    time.sleep(0.4)
    winutil.user32.keybd_event(0x10, 0, 2, 0)
    time.sleep(0.4)
    winutil.force_set_foreground(session.hwnd)
    time.sleep(0.3)
    winutil.user32.SetCursorPos(1185, 527)
    time.sleep(0.25)
    winutil.real_right_click_screen(1185, 527)
    got = c152._poll_menu_at(session, 1185, 527, timeout_s=3.0)
    labels = [(i, l) for i, l in m7.list_menu(got[1])] if got else []
    print(f"{LOG} assemble menu={labels[:6]}")
    ok = False
    if got and any("assemble" in l.lower() for _i, l in labels):
        m7.click_menu_row(session, got[0], got[1], "Assemble")
        time.sleep(1.8)
        ok = True
    return ok, labels, rows


def do_boolean(session, op, cube_l=None, cube_r=None):
    import m7_common as m7
    cube_l = cube_l or CUBE_L
    cube_r = cube_r or CUBE_R
    tab_x = TAB_X[op]
    bx, btip = m7.find_slot(session, lambda t: "mesh boolean" in t)
    print(f"{LOG} {op} slot={bx} {btip!r}")
    if bx:
        m7.click_slot(session, bx)
        time.sleep(1.5)
    hold_click(tab_x, 135, f"{op}_tab")
    hold_click(*PART1_SEL, f"{op}_p1sel")
    hold_click(*cube_l, f"{op}_cubeL")
    hold_click(*PART2_SEL, f"{op}_p2sel")
    hold_click(*cube_r, f"{op}_cubeR")
    time.sleep(0.4)
    words = panel_words(session)
    print(f"{LOG} {op} panel words={words}")
    cands = [q for q in words
             if q[2] > 195
             and (op[:4] in q[0].lower() or q[3] > 40)]
    pick = max(cands, key=lambda q: q[2]) if cands else None
    if pick:
        cx = pick[1] + pick[3] // 2
        cy = pick[2] + pick[4] // 2
        hold_click(cx, cy, f"{op}_result", post=0.5)
        time.sleep(3.0)
    info = info_fields(session)
    print(f"{LOG} {op} result info={info}")
    return {"slot": bx, "words": words, "result_word": pick,
            "info": info}


def move_plain_to(session, target):
    """Undo assemble expected done by caller; select plain Cube (X=150) and move."""
    import m8x_283_wipe_tower_combo as c283
    import m8x_286_flush_destination_combo as c286
    from harness import winutil
    rows = c286.ocr_rows_band(session, 550, 720, x0=0, x1x=430, scale=3)
    cubes = [y for y, t in rows if "cube" in t.lower()]
    print(f"{LOG} move_plain rows={rows} cubes={cubes}")
    found = None
    for y in cubes:
        winutil.real_click_screen(60, y)
        time.sleep(0.8)
        cur, boxes = c283.read_position(session)
        print(f"{LOG} click tree y={y} cur={cur}")
        if cur is not None and abs(cur - 150.0) <= 2.0:
            found = cur
            break
    if found is None:
        return False, None, rows
    ok, newx = c283.move_x(session, target)
    print(f"{LOG} move plain {found}->{newx} ok={ok}")
    time.sleep(2.5)
    return ok, newx, rows


def inspect_children(session, op):
    """After a boolean op: click Objects-tree input Cube and result child to
    highlight each part, read their individual mesh info to prove effect."""
    import m8x_286_flush_destination_combo as c286
    from harness import winutil
    rows = c286.ocr_rows_band(session, 580, 720, x0=0, x1x=430, scale=3)
    print(f"{LOG} {op} tree rows={rows}")
    orig_y = None
    res_y = None
    res_txt = ""
    for y, txt in rows:
        low = txt.lower()
        if orig_y is None and low.strip(" @]|") == "cube":
            orig_y = y
        if res_y is None and f"- {op}" in low:
            res_y = y
            res_txt = txt
    print(f"{LOG} {op} tree rows orig_y={orig_y} res_y={res_y} {res_txt!r}")
    if orig_y is None or res_y is None:
        return False, None, None, rows
    winutil.real_click_screen(60, orig_y)
    time.sleep(0.9)
    io = info_fields(session)
    print(f"{LOG} {op} highlight original child: {io}")
    winutil.real_click_screen(60, res_y)
    time.sleep(0.9)
    ir = info_fields(session)
    print(f"{LOG} {op} highlight result child: {ir}")
    time.sleep(1.0)
    return True, io, ir, rows


def close_panel(session):
    for _ in range(3):
        if panel_visible(session):
            press_key(0x1B)
            time.sleep(0.5)
        else:
            break


def main() -> int:
    import argparse
    import m7_common as m7
    from m8x_286_flush_destination_combo import ocr_rows_band
    from m3_common import add_common_args, boot_session

    ap = add_common_args(argparse.ArgumentParser(), default_model=None)
    args = ap.parse_args()
    args.model = None
    results = {}
    session = boot_session(args, model=None)
    try:
        m7.ensure_maximized(session)
        frac0 = m7.model_colored_frac(session)
        results["空盘启动"] = (
            "PASS" if frac0 < m7.EMPTY_BED_FLOOR else f"FAIL ({frac0:.3%})")

        su = setup_two_cubes(session)
        results["添加2个Cube并移动至部分重叠"] = (
            f"PASS (clone={su['n_obj']} objects, X {su['orig_x']}→"
            f"{su['moved_x']}, 中心 150/135, 重叠12mm)"
            if su["add_cube"] and su["clone"] and su["n_obj"] == 2
            and su["move_ok"] else f"FAIL ({su})")
        if not results["添加2个Cube并移动至部分重叠"].startswith("PASS"):
            return m7.m7_verdict(results)

        sd = subdivide_left_cube(session)
        b, a = sd.get("before", {}), sd.get("after", {})
        results["对其中一个Cube执行全局细分"] = (
            f"PASS (Triangles {b.get('tri')}→{a.get('tri')}, "
            f"Volume {b.get('vol')}→{a.get('vol')}, "
            f"Size {a.get('size')}, submenu={sd.get('subs')})"
            if sd.get("ok") else
            f"FAIL (before={b}, after={a}, labels={sd.get('labels')}, "
            f"subs={sd.get('subs')})")
        if not results["对其中一个Cube执行全局细分"].startswith("PASS"):
            return m7.m7_verdict(results)

        asm_ok, asm_labels, _rows = assemble(session)
        asm = info_fields(session)
        results["Assemble组合两个Cube"] = (
            f"PASS (Assembly Size={asm.get('size')} "
            f"Volume={asm.get('vol')} Triangles={asm.get('tri')}, "
            f"menu={asm_labels[:3]})"
            if asm_ok and asm.get("size") and asm.get("tri") == 60
            else f"FAIL (ok={asm_ok}, info={asm}, menu={asm_labels[:5]})")
        if not results["Assemble组合两个Cube"].startswith("PASS"):
            return m7.m7_verdict(results)

        # --- Union on original overlap (centers 135 / 150) ---
        expects = {
            "union": {"size": (42.0, 27.0, 27.0), "vol": 25411.9,
                      "tri": 80},
            "difference": {"size": (37.0, 27.0, 27.0), "vol": 22786.9,
                           "tri": 90},
            "intersection": {"size": (27.0, 27.0, 27.0), "vol": 26433.4,
                             "tri": 106},
        }
        def check_op(op, cube_l=None, cube_r=None):
            res = do_boolean(session, op, cube_l=cube_l, cube_r=cube_r)
            inf = res["info"]
            exp = expects[op]
            sz = inf.get("size")
            ok = bool(
                inf.get("tri") == exp["tri"]
                and inf.get("vol") is not None
                and abs(inf["vol"] - exp["vol"]) <= 50.0
                and sz is not None
                and all(abs(x - y) <= 1.0 for x, y in zip(sz, exp["size"])))
            results[f"布尔{op}（细分Cube+普通Cube）"] = (
                f"PASS (Size={inf.get('size')} Volume={inf.get('vol')} "
                f"Triangles={inf.get('tri')}, result_button="
                f"{res['result_word'][0] if res['result_word'] else None!r})"
                if ok else
                f"FAIL (info={inf}, expect={exp}, panel={res['words']})")
            return ok, res, inf

        ok_u, _ru, _iu = check_op("union")
        close_panel(session)
        undo(session)
        close_panel(session)
        restored = info_fields(session)
        results["union后撤销恢复组合体"] = (
            f"PASS (Assembly Size={restored.get('size')} "
            f"Volume={restored.get('vol')} Triangles={restored.get('tri')})"
            if restored.get("tri") == 60 else
            f"FAIL (info={restored})")

        # --- Undo Assemble, move plain Cube 150->145, reassemble (Size 37) ---
        undo(session)
        time.sleep(0.8)
        mv_ok, mv_x, _rows = move_plain_to(session, 145.0)
        asm2_ok, asm2_labels, _r2 = assemble(session)
        asm2 = info_fields(session)
        moved_ok = bool(mv_ok and asm2_ok and asm2.get("size")
                        and abs(asm2["size"][0] - 37.0) <= 1.0
                        and asm2.get("tri") == 60
                        and abs((asm2.get("vol") or 0) - 29537.3) <= 50)
        results["做差集/交集前移动一个部件（普通Cube 150→145）"] = (
            f"PASS (X={mv_x}, 重组 Assembly Size={asm2.get('size')} "
            f"Volume={asm2.get('vol')} Triangles={asm2.get('tri')}, "
            f"重叠17mm)"
            if moved_ok else
            f"FAIL (mv_ok={mv_ok}, mv_x={mv_x}, asm2={asm2}, "
            f"asm2_ok={asm2_ok}, menu={asm2_labels[:4]})")

        time.sleep(2.0)
        # --- Difference on moved pair (135/145) ---
        ok_d, _rd, _id = check_op("difference", (1160, 527), (1198, 527))
        insp_ok_d, io_d, ir_d, _rows_d = inspect_children(session, "difference")
        diff_child_ok = bool(
            insp_ok_d and io_d and ir_d
            and io_d.get("tri") == 12
            and abs((io_d.get("vol") or 0) - 19683.0) <= 20.0
            and ir_d.get("tri") == 78
            and ir_d.get("vol") is not None
            and abs(ir_d["vol"] - 3103.89) <= 20.0
            and ir_d.get("size") is not None
            and all(abs(x - y) <= 0.3 for x, y in zip(
                ir_d["size"], (13.5147, 25.9513, 25.8347))))
        results["difference后点击部件高亮/结果网格"] = (
            f"PASS (原Cube: {io_d.get('size')}/{io_d.get('vol')}/"
            f"Tri{io_d.get('tri')}; 结果 Cube - difference: "
            f"{ir_d.get('size')}/{ir_d.get('vol')}/Tri{ir_d.get('tri')}, "
            f"已点击高亮两部件)"
            if diff_child_ok else
            f"FAIL (ok={insp_ok_d}, orig={io_d}, result={ir_d}, "
            f"rows={_rows_d})")
        close_panel(session)
        undo(session)
        close_panel(session)
        restored_d = info_fields(session)
        results["difference后撤销恢复移动后组合体"] = (
            f"PASS (Assembly Size={restored_d.get('size')} "
            f"Volume={restored_d.get('vol')} Triangles={restored_d.get('tri')})"
            if restored_d.get("tri") == 60 and restored_d.get("size")
            and abs(restored_d["size"][0] - 37.0) <= 1.0 else
            f"FAIL (info={restored_d})")

        # --- Intersection on same moved pair (135/145) ---
        ok_i, _ri, _ii = check_op("intersection", (1160, 527), (1198, 527))
        insp_ok_i, io_i, ir_i, _rows_i = inspect_children(session, "intersection")
        inter_child_ok = bool(
            insp_ok_i and io_i and ir_i
            and io_i.get("tri") == 12
            and abs((io_i.get("vol") or 0) - 19683.0) <= 20.0
            and ir_i.get("tri") == 94
            and ir_i.get("vol") is not None
            and abs(ir_i["vol"] - 6750.42) <= 30.0
            and ir_i.get("size") is not None
            and all(abs(x - y) <= 0.3 for x, y in zip(
                ir_i["size"], (16.9958, 26.9956, 26.9975))))
        results["intersection后点击部件高亮/结果网格"] = (
            f"PASS (原Cube: {io_i.get('size')}/{io_i.get('vol')}/"
            f"Tri{io_i.get('tri')}; 结果 Cube - intersection: "
            f"{ir_i.get('size')}/{ir_i.get('vol')}/Tri{ir_i.get('tri')}, "
            f"已点击高亮两部件)"
            if inter_child_ok else
            f"FAIL (ok={insp_ok_i}, orig={io_i}, result={ir_i}, "
            f"rows={_rows_i})")
        close_panel(session)

        results["app alive"] = "PASS" if session.alive() else "FAIL"
        return m7.m7_verdict(results)
    finally:
        session.close()
        print(f"{LOG} app closed")


if __name__ == "__main__":
    raise SystemExit(main())
